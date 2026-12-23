// Build with clang++ -std=c++17 -O3 -fobjc-arc render.mm -framework Foundation -framework Metal -framework CoreText -framework CoreGraphics -o render
// Run from the scene directory. Only tightly packed RGBA8 frames go to stdout.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <simd/simd.h>
#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <functional>
#include <stdexcept>
#include <vector>
using namespace std;

using V = simd_float3;
using V4 = simd_float4;
constexpr float PIv = 3.14159265359f, tau = 2 * PIv;
constexpr V X = {1,0,0}, up = {0,1,0}, Z = {0,0,1};
V vec(float x, float y, float z) { return V{x,y,z}; }
V norm3(V a) { return a / max(.000001f, simd_length(a)); }
float dot3(V a, V b) { return simd_dot(a,b); }
V cross3(V a, V b) { return simd_cross(a,b); }
float sat(float x) { return clamp(x, 0.f, 1.f); }
float sm(float a, float b, float t) {
    if (a == b) return t >= b ? 1.f : 0.f;
    float q = sat((t-a)/(b-a));
    return q*q*(3-2*q);
}
float bell(float x, float center, float sigma) {
    float q = (x-center)/sigma;
    return expf(-q*q);
}
template<class T> T mixx(T a, T b, float t) { return a+(b-a)*t; }
V rot(V p, V axis, float angle) {
    float c = cosf(angle);
    return p*c + cross3(axis,p)*sinf(angle) + axis*dot3(axis,p)*(1-c);
}
V turn(V p, float angle) { return rot(p,up,angle); }
// Index-based randomness keeps independently rendered ranges identical.
float R(unsigned k) {
    k = (k ^ 0xdb44353bu) * 0x85ebca6bu;
    k = (k ^ (k >> 16)) * 0x7feb352du;
    return float(k ^ (k >> 13)) * 2.3283064e-10f;
}
V rnd(unsigned k) { return vec(R(k*23), R(k*23+1), R(k*23+2)); }

// The structs on both sides of the GPU boundary use 16-byte lanes.
struct Vertex { V p, n; V4 info; };
struct Params {
    V eye, right, high, forward, target;
    V4 lens; // tan(vertical FOV / 2), aspect, focus in metres (0 disables), floor reflectivity
    int mirrored;
};
static_assert(sizeof(Vertex) == 48 && sizeof(Params) == 112);
vector<Vertex> vs;
V4 mat(float r, float g, float b, float emission=0) { return V4{r,g,b,emission}; }
void tri(V a, V b, V c, V na, V nb, V nc, V4 m) {
    vs.push_back({a,na,m});
    vs.push_back({b,nb,m});
    vs.push_back({c,nc,m});
}
void flat(V a, V b, V c, V4 m) {
    V n = norm3(cross3(b-a,c-a));
    tri(a,b,c,n,n,n,m);
}

static void require(bool ok, const char *message) {
    if (!ok) throw runtime_error(message);
}
static bool finite3(V p) { return isfinite(p.x) && isfinite(p.y) && isfinite(p.z); }
Params camera(V eye, V target, float verticalFovDegrees, float aspect,
              float focusDistance=0.f, float reflection=.24f) {
    require(finite3(eye) && finite3(target) && eye.y > 0, "Camera must be above the floor and finite");
    require(verticalFovDegrees > 0 && verticalFovDegrees < 179 && aspect > 0 && isfinite(aspect),
            "Bad camera field of view or aspect");
    require(focusDistance >= 0 && isfinite(focusDistance) && reflection >= 0 && reflection <= 1,
            "Bad focus distance or floor reflectivity");
    V fwd = norm3(target-eye);
    require(simd_length(fwd) > .999f, "Camera eye and target coincide");
    V right = cross3(fwd, up);
    right = simd_length(right) < .0001f ? X : norm3(right);
    V4 lens = {tanf(verticalFovDegrees*PIv/360.f), aspect, focusDistance, reflection};
    return {eye, right, norm3(cross3(right, fwd)), fwd, target, lens, 0};
}

#include "scene.h"
#include "timeline.h"
#include "review.h"

static void metalCheck(bool ok, NSError *error, const char *message) {
    if (!ok) throw runtime_error(error ? error.localizedDescription.UTF8String : message);
}
static int number(const char *s) {
    int value = 0;
    const char *end = s + strlen(s);
    auto result = from_chars(s,end,value);
    require(result.ec == errc{} && result.ptr == end && value >= 0, "Expected a non-negative integer");
    return value;
}

static void render(int w, int h, int fps, int first, int stop, int samples) {
    auto device = MTLCreateSystemDefaultDevice();
    require(device && [device supportsTextureSampleCount:samples], "Metal device or requested MSAA unavailable");
    auto queue = [device newCommandQueue];
    require(queue != nil, "Cannot allocate Metal queue");
    NSError *error = nil;
    auto source = [NSString stringWithContentsOfFile:@"stage.metal" encoding:NSUTF8StringEncoding error:&error];
    metalCheck(source != nil, error, "Missing stage.metal");
    auto lib = [device newLibraryWithSource:source options:nil error:&error];
    metalCheck(lib != nil, error, "Cannot compile stage.metal");

    auto pipeline = [&](NSString *vertex, NSString *fragment, int sampleCount) {
        auto d = [MTLRenderPipelineDescriptor new];
        d.vertexFunction = [lib newFunctionWithName:vertex];
        if (fragment) {
            d.fragmentFunction = [lib newFunctionWithName:fragment];
            d.colorAttachments[0].pixelFormat = MTLPixelFormatRGBA16Float;
        }
        d.depthAttachmentPixelFormat = MTLPixelFormatDepth32Float;
        d.rasterSampleCount = sampleCount;
        NSError *err = nil;
        auto pipe = [device newRenderPipelineStateWithDescriptor:d error:&err];
        metalCheck(pipe != nil, err, "Cannot create render pipeline");
        return pipe;
    };
    auto shadowPipe = pipeline(@"sunPass", nil, 1);
    auto reflectionPipe = pipeline(@"model", @"clay", 1);
    auto background = pipeline(@"fullScreen", @"stage", samples);
    auto geometry = pipeline(@"model", @"clay", samples);
    auto post = [device newComputePipelineStateWithFunction:[lib newFunctionWithName:@"finish"] error:&error];
    metalCheck(post != nil, error, "Cannot create post-processing pipeline");

    auto texture = [&](int width, int height, MTLPixelFormat format, int aa=1, bool output=false) {
        auto d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format width:width height:height mipmapped:NO];
        d.usage = output ? MTLTextureUsageShaderWrite : MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
        d.storageMode = output ? MTLStorageModeShared : MTLStorageModePrivate;
        d.sampleCount = aa;
        if (aa > 1) d.textureType = MTLTextureType2DMultisample;
        auto result = [device newTextureWithDescriptor:d];
        require(result != nil, "Cannot allocate texture. Try a smaller render or lower sample count");
        return result;
    };
    constexpr auto hdr = MTLPixelFormatRGBA16Float, z32 = MTLPixelFormatDepth32Float;
    auto color = texture(w,h,hdr);
    auto msaa = samples == 1 ? color : texture(w,h,hdr,samples);
    auto depth = texture(w,h,z32,samples);
    auto mirror = texture((w+1)/2,(h+1)/2,hdr);
    auto mirrorDepth = texture((w+1)/2,(h+1)/2,z32);
    auto shadow = texture(2048,2048,z32);
    auto output = texture(w,h,MTLPixelFormatRGBA8Unorm,1,true);
    auto state = [MTLDepthStencilDescriptor new];
    state.depthCompareFunction = MTLCompareFunctionLessEqual;
    state.depthWriteEnabled = YES;
    auto depthState = [device newDepthStencilStateWithDescriptor:state];

    vector<uint8_t> pixels(size_t(w)*h*4);
#ifdef PREVIS_HAS_LABELS
    ReviewLabel review;
    bool showLabels=!getenv("MOTION_ONLY");
#endif
    bool trace=getenv("PREVIS_CAMERA_TRACE")!=nullptr;
    id<MTLBuffer> mesh = nil;
    initWorld();
    for (int f=first; f<stop; ++f) @autoreleasepool {
        vs.clear();
        Params u = scene(f, float(f)/fps, float(w)/h);
        require(finite3(u.eye) && finite3(u.target) && simd_length(u.forward) > .999f &&
                u.lens.x > 0 && u.lens.y > 0 && u.eye.y > 0, "Scene returned an invalid camera");
        require(vs.size()%3 == 0, "Incomplete mesh triangle");
        if (trace)
            fprintf(stderr,"CAM %d %.9g %.9g %.9g %.9g %.9g %.9g %.9g %.9g\n",
                    f,u.eye.x,u.eye.y,u.eye.z,u.forward.x,u.forward.y,u.forward.z,u.lens.x,u.lens.z);
        size_t bytes = vs.size()*sizeof(Vertex);
        if (bytes) {
            if (!mesh || mesh.length < bytes)
                mesh = [device newBufferWithLength:bytes+bytes/4 options:MTLResourceStorageModeShared];
            require(mesh != nil, "Cannot allocate mesh");
            memcpy(mesh.contents, vs.data(), bytes);
        }
        if (f == first || f%fps == 0 || f == stop-1)
            fprintf(stderr, "frame %d: %zu triangles, camera %.3f %.3f %.3f, target %.3f %.3f %.3f\n",
                    f, vs.size()/3, u.eye.x, u.eye.y, u.eye.z, u.target.x, u.target.y, u.target.z);

        auto cmd = [queue commandBuffer];
        require(cmd != nil, "Cannot allocate Metal command buffer");
        auto draw = [&](id<MTLRenderCommandEncoder> enc, id<MTLRenderPipelineState> pipe) {
            if (vs.empty()) return;
            [enc setRenderPipelineState:pipe];
            [enc setVertexBuffer:mesh offset:0 atIndex:0];
            [enc setVertexBytes:&u length:sizeof(u) atIndex:1];
            [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:vs.size()];
        };

        // Directional light depth map.
        auto sun = [MTLRenderPassDescriptor renderPassDescriptor];
        sun.depthAttachment.texture = shadow;
        sun.depthAttachment.clearDepth = 1;
        sun.depthAttachment.loadAction = MTLLoadActionClear;
        sun.depthAttachment.storeAction = MTLStoreActionStore;
        auto light = [cmd renderCommandEncoderWithDescriptor:sun];
        [light setDepthStencilState:depthState];
        [light setDepthBias:0.00005 slopeScale:1.2 clamp:0.001];
        draw(light, shadowPipe);
        [light endEncoding];

        // Reflection layer first, then the visible stage and all actors.
        for (int reflected=1; reflected>=0; --reflected) {
            u.mirrored = reflected;
            auto pass = [MTLRenderPassDescriptor renderPassDescriptor];
            auto target = pass.colorAttachments[0];
            target.texture = reflected ? mirror : msaa;
            target.loadAction = MTLLoadActionClear;
            target.clearColor = MTLClearColorMake(0,0,0,0);
            target.storeAction = MTLStoreActionStore;
            if (!reflected && samples > 1) {
                target.resolveTexture = color;
                target.storeAction = MTLStoreActionMultisampleResolve;
            }
            pass.depthAttachment.texture = reflected ? mirrorDepth : depth;
            pass.depthAttachment.clearDepth = 1;
            pass.depthAttachment.loadAction = MTLLoadActionClear;
            pass.depthAttachment.storeAction = MTLStoreActionDontCare;
            auto enc = [cmd renderCommandEncoderWithDescriptor:pass];
            [enc setDepthStencilState:depthState];
            [enc setFragmentTexture:shadow atIndex:2];
            [enc setFragmentBytes:&u length:sizeof(u) atIndex:1];
            if (!reflected) {
                [enc setRenderPipelineState:background];
                [enc setFragmentTexture:mirror atIndex:0];
                [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
            }
            if (!reflected || u.lens.w > 0) draw(enc, reflected ? reflectionPipe : geometry);
            [enc endEncoding];
        }
        auto enc = [cmd computeCommandEncoder];
        [enc setComputePipelineState:post];
        [enc setTexture:color atIndex:0];
        [enc setTexture:output atIndex:1];
        [enc setBytes:&u length:sizeof(u) atIndex:1];
        [enc dispatchThreads:MTLSizeMake(w,h,1) threadsPerThreadgroup:MTLSizeMake(16,16,1)];
        [enc endEncoding];
        [cmd commit];
        [cmd waitUntilCompleted];
        metalCheck(cmd.status == MTLCommandBufferStatusCompleted, cmd.error, "GPU render failed");
        [output getBytes:pixels.data() bytesPerRow:size_t(w)*4 fromRegion:MTLRegionMake2D(0,0,w,h) mipmapLevel:0];
#ifdef PREVIS_HAS_LABELS
        if (showLabels) review.draw(pixels,w,h,f);
#endif
        require(fwrite(pixels.data(),1,pixels.size(),stdout) == pixels.size(), "Error writing RGBA stream");
    }
    require(fflush(stdout) == 0, "Cannot flush RGBA stream");
}

int main(int argc, char **argv) {
    @autoreleasepool {
        try {
            require(argc == 7, "Usage: ./render WIDTH HEIGHT FPS FIRST STOP SAMPLES");
            int w=number(argv[1]), h=number(argv[2]), fps=number(argv[3]);
            int first=number(argv[4]), stop=number(argv[5]), samples=number(argv[6]);
            require(w > 0 && w <= 16384 && h > 0 && h <= 16384, "Invalid Metal dimensions");
            require(fps > 0 && stop > first && (samples == 1 || samples == 4), "Bad FPS, frame range or MSAA");
            render(w,h,fps,first,stop,samples);
            return 0;
        } catch (const exception &e) {
            fprintf(stderr, "render: %s\n", e.what());
            return 1;
        }
    }
}
