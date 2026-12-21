// Read-only M1 Max bandwidth and FP16 throughput probes. No special privileges.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <MetalPerformanceShaders/MetalPerformanceShaders.h>
#include <stdlib.h>

static void report(id<MTLCommandBuffer> cmd, const char *kind, int i,
                   uint64_t work, BOOL correct) {
    double secs = cmd.GPUEndTime - cmd.GPUStartTime;
    if (cmd.status != MTLCommandBufferStatusCompleted || secs <= 0 || !correct) {
        fprintf(stderr, "Metal check failed for %s.\n", kind);
        exit(1);
    }
    printf("{\"kind\":\"%s\",\"warmup\":%s,\"ops\":%llu,\"gpu_seconds\":%.9f,\"correct\":true}\n",
           kind, i == 0 ? "true" : "false", work, secs);
}

static void copy_probe(id<MTLDevice> dev, id<MTLCommandQueue> queue) {
    const NSUInteger n = 256ULL << 20;
    id<MTLBuffer> a = [dev newBufferWithLength:n options:MTLResourceStorageModeShared];
    id<MTLBuffer> b = [dev newBufferWithLength:n options:MTLResourceStorageModeShared];
    if (!a || !b) exit(2);
    uint32_t *src = a.contents, *dst = b.contents;
    for (NSUInteger j=0; j<n/4; ++j) src[j] = (uint32_t)j * 2654435761u;
    memset(dst, 0, n);
    for (int i=0; i<8; ++i) @autoreleasepool {
        src[n/4-1] = i+1;
        id<MTLCommandBuffer> cmd = [queue commandBuffer];
        id<MTLBlitCommandEncoder> enc = [cmd blitCommandEncoder];
        for (int j=0; j<4; ++j) [enc copyFromBuffer:a sourceOffset:0 toBuffer:b destinationOffset:0 size:n];
        [enc endEncoding]; [cmd commit]; [cmd waitUntilCompleted];
        report(cmd, "blit", i, 2*n*4, dst[n/4-1]==src[n/4-1] && dst[n/8+1]==src[n/8+1]);
    }
}

static void gemm(id<MTLDevice> dev, id<MTLCommandQueue> queue, NSUInteger n) {
    MPSMatrixDescriptor *desc = [MPSMatrixDescriptor matrixDescriptorWithRows:n columns:n
        rowBytes:n*2 dataType:MPSDataTypeFloat16];
    MPSMatrix *m[3];
    for (int i=0;i<3;++i) {
        id<MTLBuffer> buf = [dev newBufferWithLength:n*n*2 options:MTLResourceStorageModeShared];
        if (!buf) exit(2);
        m[i]=[[MPSMatrix alloc] initWithBuffer:buf descriptor:desc];
        memset(buf.contents,0,n*n*2);
    }
    // Known output: each dot product contains a positive term every 8 positions.
    __fp16 *a = m[0].data.contents, *b = m[1].data.contents, *out = m[2].data.contents;
    for (NSUInteger i=0;i<n*n;++i) {a[i]=(i%8==0)?0.125f:0; b[i]=0.125f;}
    MPSMatrixMultiplication *mm = [[MPSMatrixMultiplication alloc] initWithDevice:dev
        transposeLeft:NO transposeRight:NO resultRows:n resultColumns:n interiorColumns:n alpha:1 beta:0];
    for (int i=0;i<8;++i) @autoreleasepool {
        id<MTLCommandBuffer> cmd=[queue commandBuffer];
        [mm encodeToCommandBuffer:cmd leftMatrix:m[0] rightMatrix:m[1] resultMatrix:m[2]];
        [cmd commit]; [cmd waitUntilCompleted];
        report(cmd, n==4096?"gemm4096":"gemm8192",i,2*n*n*n,
               out[0]==(float)n/512 && out[n*n-1]==(float)n/512);
    }
}

int main(void) {
    @autoreleasepool {
        id<MTLDevice> d=MTLCreateSystemDefaultDevice();
        id<MTLCommandQueue> q=[d newCommandQueue];
        if (!d || !q || !d.hasUnifiedMemory) return 3;
        printf("{\"working_set_bytes\":%llu}\n", (uint64_t)d.recommendedMaxWorkingSetSize);
        @autoreleasepool { copy_probe(d,q); }
        @autoreleasepool { gemm(d,q,4096); }
        @autoreleasepool { gemm(d,q,8192); }
    }
    return 0;
}
