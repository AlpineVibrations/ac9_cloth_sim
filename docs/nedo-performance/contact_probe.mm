// SPDX-License-Identifier: GPL-3.0-or-later
// Offline comparison using the samples from contact_samples.py. No Blender hooks.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <simd/simd.h>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <fstream>
#include <vector>

using namespace std;

struct Box { simd_float4 lo, hi; };
struct Params { uint32_t cloth, body, capacity; float radius; };
static_assert(sizeof(Box) == 32 && sizeof(Params) == 16);
constexpr unsigned block = 32;

static const char *source = R"metal(
#include <metal_stdlib>
using namespace metal;
struct Box { float4 lo, hi; };
struct Params { uint cloth, body, capacity; float radius; };

inline bool near(Box a, Box b, float r) {
    float3 d = max(max(a.lo.xyz - b.hi.xyz, b.lo.xyz - a.hi.xyz), 0.0f);
    return dot(d, d) <= r*r;
}

kernel void candidates(const device Box *cloth [[buffer(0)]],
                       const device Box *body [[buffer(1)]],
                       const device Box *blocks [[buffer(2)]],
                       device uint2 *pairs [[buffer(3)]],
                       device atomic_uint &count [[buffer(4)]],
                       constant Params &p [[buffer(5)]],
                       uint2 id [[thread_position_in_grid]]) {
    uint first = id.x * 32;
    Box a = cloth[id.y];
    if (!near(a, blocks[id.x], p.radius)) return;
    for (uint j = first; j < min(first+32, p.body); ++j) {
        if (near(a, body[j], p.radius)) {
            uint slot = atomic_fetch_add_explicit(&count, 1u, memory_order_relaxed);
            if (slot < p.capacity) pairs[slot] = uint2(id.y, j);
        }
    }
}
)metal";

static void require(bool ok, const char *message) {
    if (!ok) { fprintf(stderr, "%s\n", message); exit(1); }
}

static bool near(Box a, Box b, float r) {
    auto d = simd_max(simd_max(a.lo - b.hi, b.lo - a.hi), simd_make_float4(0.f));
    return simd_dot(d, d) <= r*r;
}

// Use the same block partition and pair predicate for both implementations.
static unsigned cpu(Params p, Box *cloth, Box *body, Box *blocks, uint64_t *out) {
    atomic_uint count{0};
    auto counter = &count;
    dispatch_apply((p.cloth+7)/8, dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^(size_t task) {
        for (unsigned i = 8*task; i < min(p.cloth, unsigned(8*task+8)); i++) {
            for (unsigned k = 0; k < p.body; k += block) {
                if (!near(cloth[i], blocks[k/block], p.radius)) continue;
                for (unsigned j = k; j < min(k+block, p.body); j++) {
                    if (near(cloth[i], body[j], p.radius)) {
                        unsigned slot = counter->fetch_add(1, memory_order_relaxed);
                        if (slot < p.capacity) out[slot] = (uint64_t(j) << 32) | i;
                    }
                }
            }
        }
    });
    return count.load();
}

template<class F> static double measure(F run, uint64_t *out, const vector<uint64_t> &expected) {
    vector<double> samples;
    for (int rep = 0; rep < 8; ++rep) {
        auto start = chrono::steady_clock::now();
        unsigned n = run();
        auto elapsed = chrono::duration<double, milli>(chrono::steady_clock::now() - start).count();
        require(n == expected.size(), "Candidate count differs from NeDO");
        sort(out, out+n);
        require(equal(expected.begin(), expected.end(), out), "Candidate IDs differ from NeDO");
        if (rep) samples.push_back(elapsed);
    }
    sort(samples.begin(), samples.end());
    return samples[samples.size()/2];
}

int main(int argc, char **argv) {
  @autoreleasepool {
    require(argc == 2, "Expected the binary file from contact_samples.py");
    ifstream input(argv[1], ios::binary);
    require(input.good(), "Unable to read samples");
    id<MTLDevice> device = MTLCreateSystemDefaultDevice();
    require(device != nil, "Metal unavailable");
    auto queue = [device newCommandQueue];
    NSError *error = nil;
    MTLCompileOptions *options = [MTLCompileOptions new];
    if (@available(macOS 15.0, *)) options.mathMode = MTLMathModeSafe;
    else options.fastMathEnabled = NO;
    auto library = [device newLibraryWithSource:[NSString stringWithUTF8String:source] options:options error:&error];
    if (!library) { NSLog(@"%@", error); return 1; }
    auto pipeline = [device newComputePipelineStateWithFunction:[library newFunctionWithName:@"candidates"] error:&error];
    if (!pipeline) { NSLog(@"%@", error); return 1; }
    printf("%s, per-frame sum of three median dispatch times (ms)\n", device.name.UTF8String);
    unsigned cases = 0;
    uint64_t checked = 0;
    double totalCpu = 0, totalMetal = 0;
    while (input.peek() != EOF) {
      @autoreleasepool {
        Params p = {};
        input.read((char *)&p, sizeof(p));
        require(input.good() && p.cloth && p.cloth <= 100000 && p.body && p.body <= 200000
                && p.capacity && p.capacity <= 4000000 && p.radius > 0, "Invalid capture header");
        auto alloc = [&](size_t n) {
            auto b = [device newBufferWithLength:n options:MTLResourceStorageModeShared];
            require(b != nil, "Unable to allocate shared buffer");
            return b;
        };
        unsigned nb = (p.body+block-1)/block;
        auto a = alloc(p.cloth*sizeof(Box)), b = alloc(p.body*sizeof(Box)), bins = alloc(nb*sizeof(Box));
        auto pairs = alloc(p.capacity*sizeof(uint64_t)), count = alloc(sizeof(uint32_t));
        vector<uint64_t> expected(p.capacity);
        input.read((char *)a.contents, a.length);
        input.read((char *)b.contents, b.length);
        input.read((char *)expected.data(), pairs.length);
        require(input.good(), "Truncated capture");
        sort(expected.begin(), expected.end());
        Box *body = (Box *)b.contents, *blocks = (Box *)bins.contents;
        for (unsigned j = 0; j < p.body; ++j) {
            Box &box = blocks[j/block];
            if (j%block == 0) box = body[j];
            box.lo = simd_min(box.lo, body[j].lo);
            box.hi = simd_max(box.hi, body[j].hi);
        }
        uint64_t *out = (uint64_t *)pairs.contents;
        totalCpu += measure([&] { return cpu(p, (Box *)a.contents, body, blocks, out); }, out, expected);
        totalMetal += measure([&] {
            *(uint32_t *)count.contents = 0;
            auto cmd = [queue commandBuffer];
            auto encoder = [cmd computeCommandEncoder];
            [encoder setComputePipelineState:pipeline];
            [encoder setBuffer:a offset:0 atIndex:0];
            [encoder setBuffer:b offset:0 atIndex:1];
            [encoder setBuffer:bins offset:0 atIndex:2];
            [encoder setBuffer:pairs offset:0 atIndex:3];
            [encoder setBuffer:count offset:0 atIndex:4];
            [encoder setBytes:&p length:sizeof(p) atIndex:5];
            [encoder dispatchThreads:MTLSizeMake(nb, p.cloth, 1) threadsPerThreadgroup:MTLSizeMake(32, 4, 1)];
            [encoder endEncoding];
            [cmd commit];
            [cmd waitUntilCompleted];
            require(cmd.status == MTLCommandBufferStatusCompleted, "Metal dispatch failed");
            return *(uint32_t *)count.contents;
        }, out, expected);
        checked += expected.size();
        if (++cases % 3 == 0) {
            printf("Snapshot %u   GCD %.3f   Metal %.3f\n", cases/3, totalCpu, totalMetal);
            totalCpu = totalMetal = 0;
        }
      }
    }
    require(cases && cases % 3 == 0, "Incomplete set of queries");
    printf("Matched %llu cloth/body candidate pairs across %u queries\n", checked, cases);
  }
}
