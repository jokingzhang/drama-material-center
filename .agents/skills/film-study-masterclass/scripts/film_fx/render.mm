// Offline 1080p / 30 fps Metal renderer. Only raw RGBA bytes go to stdout.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <MetalPerformanceShaders/MetalPerformanceShaders.h>
#include <charconv>
#include <cstdio>
#include <cstdlib>
#include <cstring>

constexpr NSUInteger W = 1920, H = 1080, rowBytes = 4 * W, frameBytes = rowBytes * H;
constexpr MTLPixelFormat hdrFormat = MTLPixelFormatRGBA16Float;
constexpr MTLPixelFormat rgba = MTLPixelFormatRGBA8Unorm;

[[noreturn]] static void fail(NSString *reason) {
    fprintf(stderr, "film_fx: %s\n", reason.UTF8String);
    exit(EXIT_FAILURE);
}

static unsigned frameArg(const char *s) {
    unsigned n = 0;
    const char *end = s + strlen(s);
    auto result = std::from_chars(s, end, n);
    if (result.ec != std::errc{} || result.ptr != end) fail(@"Expected nonnegative frame indices");
    return n;
}

static id<MTLLibrary> shaderLibrary(id<MTLDevice> device, NSString *dir) {
    NSMutableString *source = [NSMutableString stringWithString:
        @"#include <metal_stdlib>\nusing namespace metal;\n"];
    NSError *error = nil;
    for (NSString *file in @[@"lens.metal", @"ident.metal"]) {
        NSString *path = [dir stringByAppendingPathComponent:file];
        NSString *code = [NSString stringWithContentsOfFile:path encoding:NSUTF8StringEncoding error:&error];
        if (!code) fail(error.localizedDescription);
        [source appendFormat:@"\n#line 1 \"%@\"\n%@\n", file, code];
    }
    auto lib = [device newLibraryWithSource:source options:nil error:&error];
    if (!lib) fail(error.localizedDescription);
    return lib;
}

static id<MTLFunction> shader(id<MTLLibrary> lib, NSString *name) {
    auto function = [lib newFunctionWithName:name];
    if (!function) fail([@"Missing shader " stringByAppendingString:name]);
    return function;
}

static id<MTLRenderPipelineState> drawPipeline(id<MTLLibrary> lib, NSString *name, bool additive) {
    auto desc = [MTLRenderPipelineDescriptor new];
    desc.vertexFunction = shader(lib, [name stringByAppendingString:@"VS"]);
    desc.fragmentFunction = shader(lib, [name stringByAppendingString:@"FS"]);
    auto a = desc.colorAttachments[0];
    a.pixelFormat = hdrFormat;
    a.blendingEnabled = YES;
    a.sourceRGBBlendFactor = additive ? MTLBlendFactorOne : MTLBlendFactorSourceAlpha;
    a.sourceAlphaBlendFactor = MTLBlendFactorOne;
    a.destinationRGBBlendFactor = a.destinationAlphaBlendFactor =
        additive ? MTLBlendFactorOne : MTLBlendFactorOneMinusSourceAlpha;
    NSError *error = nil;
    auto pipeline = [lib.device newRenderPipelineStateWithDescriptor:desc error:&error];
    if (!pipeline) fail(error.localizedDescription);
    return pipeline;
}

static id<MTLComputePipelineState> kernel(id<MTLLibrary> lib, NSString *name) {
    NSError *error = nil;
    auto pipeline = [lib.device newComputePipelineStateWithFunction:shader(lib, name) error:&error];
    if (!pipeline) fail(error.localizedDescription);
    return pipeline;
}

static void dispatch(id<MTLCommandBuffer> cmd, id<MTLComputePipelineState> pipeline, float t,
                     id<MTLTexture> a, id<MTLTexture> b, id<MTLTexture> target) {
    auto enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:pipeline];
    [enc setBytes:&t length:sizeof(t) atIndex:0];
    [enc setTexture:a atIndex:0];
    [enc setTexture:b atIndex:1];
    [enc setTexture:target atIndex:2];
    [enc dispatchThreads:MTLSizeMake(W,H,1) threadsPerThreadgroup:MTLSizeMake(16,16,1)];
    [enc endEncoding];
}

static id<MTLTexture> texture(id<MTLDevice> device, MTLPixelFormat format,
                              MTLTextureUsage usage, NSUInteger width = W, NSUInteger height = H) {
    auto desc = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format
                                    width:width height:height mipmapped:NO];
    desc.usage = usage;
    desc.storageMode = usage == MTLTextureUsageShaderRead ? MTLStorageModeShared : MTLStorageModePrivate;
    auto result = [device newTextureWithDescriptor:desc];
    if (!result) fail(@"Could not allocate texture");
    return result;
}

static id<MTLTexture> image(id<MTLDevice> device, NSString *path, NSUInteger w, NSUInteger h) {
    NSData *data = [NSData dataWithContentsOfFile:path];
    if (data.length != w*h*4) fail([@"Missing or invalid RGBA8 input: " stringByAppendingString:path]);
    auto tex = texture(device, rgba, MTLTextureUsageShaderRead, w, h);
    [tex replaceRegion:MTLRegionMake2D(0,0,w,h) mipmapLevel:0 withBytes:data.bytes bytesPerRow:4*w];
    return tex;
}

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc != 6) fail(@"usage: render shader-dir atlas.raw type.raw first-frame count");
        const unsigned first = frameArg(argv[4]), count = frameArg(argv[5]);
        auto device = MTLCreateSystemDefaultDevice();
        if (!device || !MPSSupportsMTLDevice(device)) fail(@"Metal Performance Shaders unavailable");
        auto queue = [device newCommandQueue];
        if (!queue) fail(@"Could not create Metal queue");
        auto lib = shaderLibrary(device, @(argv[1]));
        auto dust = drawPipeline(lib, @"dust", true);
        auto strip = drawPipeline(lib, @"strip", false);
        auto compose = kernel(lib, @"composeScene");
        auto develop = kernel(lib, @"develop");
        auto blur = [[MPSImageGaussianBlur alloc] initWithDevice:device sigma:9.f];
        blur.edgeMode = MPSImageEdgeModeClamp;
        auto atlas = image(device, @(argv[2]), 2560, 720);
        auto type = image(device, @(argv[3]), W, H);
        auto hdr = texture(device, hdrFormat, MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead);
        auto scene = texture(device, hdrFormat, MTLTextureUsageShaderWrite | MTLTextureUsageShaderRead);
        auto bloom = texture(device, hdrFormat, MTLTextureUsageShaderWrite | MTLTextureUsageShaderRead);
        auto output = texture(device, rgba, MTLTextureUsageShaderWrite);
        auto pass = [MTLRenderPassDescriptor renderPassDescriptor];
        auto attachment = pass.colorAttachments[0];
        attachment.texture = hdr;
        attachment.loadAction = MTLLoadActionClear;
        attachment.clearColor = MTLClearColorMake(0,0,0,0);
        attachment.storeAction = MTLStoreActionStore;

        // One serial queue keeps the HDR surfaces reusable. Overlap stdout with the next GPU frame.
        id<MTLBuffer> readback[2];
        for (auto &buffer : readback) {
            buffer = [device newBufferWithLength:frameBytes options:MTLResourceStorageModeShared];
            if (!buffer) fail(@"Could not allocate RGBA readback buffer");
        }
        id<MTLCommandBuffer> pending = nil;
        for (uint64_t i = 0; i <= count; ++i) @autoreleasepool {
            id<MTLCommandBuffer> cmd = nil;
            if (i < count) {
                const float t = float(first + i) / 30.f;
                cmd = [queue commandBuffer];
                auto draw = [cmd renderCommandEncoderWithDescriptor:pass];
                [draw setVertexBytes:&t length:sizeof(t) atIndex:0];
                [draw setFragmentBytes:&t length:sizeof(t) atIndex:0];
                [draw setRenderPipelineState:dust];
                [draw drawPrimitives:MTLPrimitiveTypePoint vertexStart:0 vertexCount:320000];
                [draw setRenderPipelineState:strip];
                [draw setFragmentTexture:atlas atIndex:0];
                [draw drawPrimitives:MTLPrimitiveTypeTriangleStrip vertexStart:0 vertexCount:1602];
                [draw endEncoding];
                dispatch(cmd, compose, t, hdr, type, scene);
                [blur encodeToCommandBuffer:cmd sourceTexture:scene destinationTexture:bloom];
                dispatch(cmd, develop, t, scene, bloom, output);
                auto copy = [cmd blitCommandEncoder];
                [copy copyFromTexture:output sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(0,0,0)
                           sourceSize:MTLSizeMake(W,H,1) toBuffer:readback[i%2] destinationOffset:0
                   destinationBytesPerRow:rowBytes destinationBytesPerImage:frameBytes];
                [copy endEncoding];
                [cmd commit];
            }
            if (pending) {
                [pending waitUntilCompleted];
                if (pending.status != MTLCommandBufferStatusCompleted) fail(pending.error.localizedDescription);
                if (fwrite(readback[(i-1)%2].contents, 1, frameBytes, stdout) != frameBytes)
                    fail(@"Error writing frame");
            }
            pending = cmd;
        }
        if (fflush(stdout)) fail(@"Error flushing frame stream");
    }
}
