// Masked F16 Flash Attention on 2 KV heads x 16 queries per head. Synthetic, not a model score.
#include "ggml.h"
#include "ggml-backend.h"
#include "ggml-alloc.h"
#include "ggml-metal.h"
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <dlfcn.h>
#include <filesystem>
#include <numeric>
#include <random>
#include <stdexcept>
#include <vector>

static constexpr int D=128, H=32, KV=2;
using Clock=std::chrono::steady_clock;
using Set=void(*)(int,int);
using Clear=void(*)();
static void require(bool ok) {
    if (!ok) throw std::runtime_error("operator_check_failed");
}

static void set_half(ggml_tensor * tensor,std::vector<float>& values) {
    std::vector<ggml_fp16_t> data(values.size());
    ggml_fp32_to_fp16_row(values.data(),data.data(),data.size());
    ggml_backend_tensor_set(tensor,data.data(),0,data.size()*sizeof(ggml_fp16_t));
    ggml_fp16_to_fp32_row(data.data(),values.data(),data.size());
}

struct Point {
    int offset;
    double value;
};

// Independently compute all channels at queries straddling both KV groups and causal-mask edges.
static std::vector<Point> reference(int n,int b,const std::vector<float>& q,const std::vector<float>& k,
                                    const std::vector<float>& v,float scale) {
    std::vector<Point> result;
    for (int h:{0,15,16,31}) for (int t:{0,b-1}) {
        int used=n-b+1+t;
        int base=(h/(H/KV))*n*D;
        std::vector<double> weights(used);
        for (int j=0;j<used;++j) {
            const float * a=q.data()+D*(h*b+t);
            const float * z=k.data()+base+D*j;
            double dot=0;
            for (int c=0;c<D;++c) dot+=double(a[c])*z[c];
            weights[j]=scale*dot;
        }
        double high=*std::max_element(weights.begin(),weights.end()),den=0;
        std::array<double,D> ref{};
        for (int j=0;j<used;++j) {
            const double w=std::exp(weights[j]-high);
            den+=w;
            const float * value=v.data()+base+D*j;
            for (int c=0;c<D;++c) ref[c]+=w*value[c];
        }
        for (int c=0;c<D;++c) result.push_back({D*(t*H+h)+c,ref[c]/den});
    }
    return result;
}

struct Case {
    int group,ne;
    std::vector<double> times;
    std::vector<float> out;
    Case(int g,int e,int batch): group(g),ne(e),out(batch*H*D) {}
};

static void sweep(ggml_backend_t dev,Set set,Clear clear,int n,int b) {
    auto * ctx=ggml_init({4u<<20,nullptr,true});
    require(ctx!=nullptr);
    auto * query=ggml_new_tensor_4d(ctx,GGML_TYPE_F32,D,b,H,1);
    auto * key=ggml_new_tensor_4d(ctx,GGML_TYPE_F16,D,n,KV,1);
    auto * value=ggml_new_tensor_4d(ctx,GGML_TYPE_F16,D,n,KV,1);
    auto * mask=ggml_new_tensor_4d(ctx,GGML_TYPE_F16,n,b,1,1);
    const float scale=1.0f/std::sqrt(float(D));
    auto * result=ggml_flash_attn_ext(ctx,query,key,value,mask,scale,0,0);
    ggml_prec_set_acc(result,GGML_PREC_F32);
    require(result->ne[0]==D && result->ne[1]==H && result->ne[2]==b && result->type==GGML_TYPE_F32);
    auto * graph=ggml_new_graph(ctx);
    ggml_build_forward_expand(graph,result);
    auto buffer=ggml_backend_alloc_ctx_tensors(ctx,dev);
    require(buffer!=nullptr);
    std::mt19937 rng(1709+n+17*b);
    auto random=[&rng]() {return (int(rng()%20001)-10000)/10000.0f;};
    std::vector<float> q(D*b*H),k(D*n*KV),v(D*n*KV),m(n*b);
    for (auto * vec:{&q,&k,&v}) std::generate(vec->begin(),vec->end(),random);
    for (int t=0;t<b;++t) for (int j=n-b+t+1;j<n;++j) m[t*n+j]=-INFINITY;
    ggml_backend_tensor_set(query,q.data(),0,q.size()*sizeof(float));
    set_half(key,k);
    set_half(value,v);
    set_half(mask,m);
    const auto ref=reference(n,b,q,k,v,scale);
    std::vector<Case> cases;
    cases.emplace_back(0,0,b);
    for (int g:{1,2,4}) for (int ne:{1,2,4}) cases.emplace_back(g,ne,b);
    std::vector<int> order(cases.size());
    std::iota(order.begin(),order.end(),0);
    for (int rep=-2;rep<13;++rep) {
        std::shuffle(order.begin(),order.end(),rng);
        for (int index:order) {
            auto & test=cases[index];
            if (test.group) set(test.group,test.ne); else clear();
            const auto start=Clock::now();
            require(ggml_backend_graph_compute(dev,graph)==GGML_STATUS_SUCCESS);
            ggml_backend_synchronize(dev);
            double ms=std::chrono::duration<double,std::milli>(Clock::now()-start).count();
            if (rep>=0) test.times.push_back(ms);
            if (rep==12) ggml_backend_tensor_get(result,test.out.data(),0,test.out.size()*sizeof(float));
        }
    }
    clear();
    for (const auto & test:cases) {
        double largest=0,norm=0,delta=0;
        for (float x:test.out) require(std::isfinite(x));
        for (auto point:ref) {
            double diff=point.value-test.out[point.offset];
            largest=std::max(largest,std::abs(diff));
            norm+=point.value*point.value;
            delta+=diff*diff;
        }
        require(norm>0);
        std::printf("{\"kv\":%d,\"batch\":%d,\"q\":%d,\"ne\":%d,\"checked\":%zu,\"max_error\":%.9g,\"rms\":%.9g,\"finite\":true,\"times\":[",
                    n,b,test.group,test.ne,ref.size(),largest,std::sqrt(delta/norm));
        for (size_t j=0;j<test.times.size();j++) std::printf("%s%.7f",j?",":"",test.times[j]);
        std::printf("]}\n");
        require(std::fwrite(test.out.data(),sizeof(float),test.out.size(),stdout)==test.out.size());
    }
    ggml_backend_buffer_free(buffer);
    ggml_free(ctx);
}

int main(int argc,char **argv) {
    require(argc==2);
    Dl_info location{};
    require(dladdr((const void *)&ggml_backend_metal_init,&location)!=0);
    require(std::filesystem::equivalent(location.dli_fname,argv[1]));
    auto dev=ggml_backend_metal_init();
    require(dev!=nullptr && ggml_backend_is_metal(dev));
    auto reg=ggml_backend_dev_backend_reg(ggml_backend_get_device(dev));
    auto set=(Set)ggml_backend_reg_get_proc_address(reg,"ggml_backend_metal_tuning_set_fa_vec_override");
    auto clear=(Clear)ggml_backend_reg_get_proc_address(reg,"ggml_backend_metal_tuning_clear_fa_vec_override");
    require(set!=nullptr && clear!=nullptr);
    for (int n:{2048,3072,8192,32768}) for (int b:{4,8,12,16}) sweep(dev,set,clear,n,b);
    ggml_backend_free(dev);
    return 0;
}
