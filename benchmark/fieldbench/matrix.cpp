// Fixed-data Q4_K microbenchmark. No model weights. stdout: JSON line, then raw float output per shape.
#include "ggml.h"
#include "ggml-backend.h"
#include "ggml-metal.h"
#include "ggml-alloc.h"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <dlfcn.h>
#include <filesystem>
#include <random>
#include <stdexcept>
#include <vector>

using clock_type=std::chrono::steady_clock;

static void check(bool ok) {
    if (!ok) throw std::runtime_error("operator_check_failed");
}

static void run(ggml_backend_t backend, int width, int rows, int batch) {
    constexpr int patterns=37;
    ggml_context * ctx=ggml_init({4u<<20,nullptr,true});
    check(ctx!=nullptr);
    ggml_tensor * quant=ggml_new_tensor_2d(ctx,GGML_TYPE_Q4_K,width,rows);
    ggml_tensor * data=ggml_new_tensor_2d(ctx,GGML_TYPE_F32,width,batch);
    auto result=ggml_mul_mat(ctx,quant,data);
    auto graph=ggml_new_graph(ctx);
    ggml_build_forward_expand(graph,result);
    auto mem=ggml_backend_alloc_ctx_tensors(ctx,backend);
    check(mem!=nullptr && result->type==GGML_TYPE_F32);
    const auto stride=ggml_row_size(GGML_TYPE_Q4_K,width);
    std::vector<unsigned char> packed(stride*rows);
    std::vector<float> samples(width*patterns), inputs(width*batch), outputs(rows*batch);
    std::mt19937 gen(314159+width+rows+batch);
    auto random_value=[&gen]() { return ((int)(gen()%20001)-10000)/10000.0f; };
    for (float & x:samples) x=random_value()/std::sqrt((float)width);
    for (float & x:inputs) x=random_value();
    check(ggml_quantize_chunk(GGML_TYPE_Q4_K,samples.data(),packed.data(),0,patterns,width,nullptr)==stride*patterns);
    for (int row=patterns;row<rows;row+=patterns) {
        std::memcpy(packed.data()+stride*row,packed.data(),stride*std::min(patterns,rows-row));
    }
    ggml_get_type_traits(GGML_TYPE_Q4_K)->to_float(packed.data(),samples.data(),width*patterns);
    // Model the shipped high-nibble scale exactly: xb->d / 16.h rounds *before* promotion.
    // Keep a separate ordinary FP32 dequantization error, including on tiny, subnormal scales.
    std::vector<unsigned char> rounded(packed.begin(),packed.begin()+stride*patterns);
    std::vector<float> shader_values(samples.size());
    check(stride==(size_t)(width/256)*144);
    for (size_t k=0;k<rounded.size();k+=144) {
        ggml_fp16_t bits;
        std::memcpy(&bits,rounded.data()+k,2);
        float d=ggml_fp16_to_fp32(bits);
        bits=ggml_fp32_to_fp16(16.0f*ggml_fp16_to_fp32(ggml_fp32_to_fp16(d/16.0f)));
        std::memcpy(rounded.data()+k,&bits,2);
    }
    ggml_get_type_traits(GGML_TYPE_Q4_K)->to_float(rounded.data(),shader_values.data(),width*patterns);
    for (size_t k=0;k<samples.size();k++) if (k%64<32) shader_values[k]=samples[k];
    ggml_backend_tensor_set(quant,packed.data(),0,packed.size());
    ggml_backend_tensor_set(data,inputs.data(),0,inputs.size()*sizeof(float));
    std::vector<double> times;
    for (int i=-2;i<11;i++) {
        const auto start=clock_type::now();
        check(ggml_backend_graph_compute(backend,graph)==GGML_STATUS_SUCCESS);
        ggml_backend_synchronize(backend);
        if (i>=0) times.push_back(std::chrono::duration<double,std::milli>(clock_type::now()-start).count());
    }
    ggml_backend_tensor_get(result,outputs.data(),0,outputs.size()*sizeof(float));
    double err_max=0,err_sq=0,ref_sq=0,ideal_max=0,ideal_sq=0,ideal_ref=0;
    for (int j=0;j<batch;j++) {
        for (int p=0;p<patterns;p++) {
            double ref=0,ideal=0;
            for (int k=0;k<width;k++) {
                ref+=(double)shader_values[p*width+k]*inputs[j*width+k];
                ideal+=(double)samples[p*width+k]*inputs[j*width+k];
            }
            for (int r=p;r<rows;r+=patterns) {
                double val=outputs[j*rows+r];
                check(std::isfinite(val));
                const double err=std::abs(val-ref);
                err_max=std::max(err,err_max);
                err_sq+=err*err;
                ref_sq+=ref*ref;
                ideal_max=std::max(ideal_max,std::abs(val-ideal));
                ideal_sq+=(val-ideal)*(val-ideal);
                ideal_ref+=ideal*ideal;
            }
        }
    }
    check(ref_sq>0 && ideal_ref>0);
    std::printf("{\"shape\":[%d,%d,%d],\"identity\":true,\"finite\":true,\"max_error\":%.9g,\"rms_fraction\":%.9g,\"fp32_max_error\":%.9g,\"fp32_rms_fraction\":%.9g,\"ms\":[",
                width,rows,batch,err_max,std::sqrt(err_sq/ref_sq),ideal_max,std::sqrt(ideal_sq/ideal_ref));
    for (size_t i=0;i<times.size();i++) std::printf("%s%.7f",i?",":"",times[i]);
    std::printf("]}\n");
    check(std::fwrite(outputs.data(),sizeof(float),outputs.size(),stdout)==outputs.size());
    ggml_backend_buffer_free(mem);
    ggml_free(ctx);
}

int main(int argc,char ** argv) {
    check(argc==2);
    Dl_info info{};
    check(dladdr((const void *)&ggml_backend_metal_init,&info)!=0);
    check(std::filesystem::equivalent(info.dli_fname,argv[1]));
    auto backend=ggml_backend_metal_init();
    check(backend!=nullptr && ggml_backend_is_metal(backend));
    for (int n:{4,5,6,7,8,9}) run(backend,6656,131,n);
    run(backend,6656,256,8);
    run(backend,6656,4096,8);
    run(backend,4096,6656,8);
    run(backend,6656,19968,8);
    run(backend,19968,6656,8);
    run(backend,6656,202048,8);
    ggml_backend_free(backend);
    return 0;
}
