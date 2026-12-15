// NV12 video-range stdin -> planar I420 stdout at 2x, no container or audio.
// Build with clang++ -std=c++17 -O3 -fobjc-arc and the Apple media frameworks.
#import <Foundation/Foundation.h>
#import <VideoToolbox/VideoToolbox.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

using std::clamp;
using std::max;
using std::min;
using std::vector;

// Resolve the low-latency APIs at runtime so an older macOS SDK can build this.
@interface NSObject (LowLatencyScaler)
- (id)initWithFrameWidth:(NSInteger)w frameHeight:(NSInteger)h scaleFactor:(float)scale;
- (NSDictionary *)sourcePixelBufferAttributes;
- (NSDictionary *)destinationPixelBufferAttributes;
- (id)initWithSourceFrame:(VTFrameProcessorFrame *)a destinationFrame:(VTFrameProcessorFrame *)b;
@end

[[noreturn]] static void fail(const char *message) {
    fprintf(stderr, "upscale: %s\n", message);
    exit(1);
}

static int number(const char *arg, long limit) {
    char *end;
    long n = strtol(arg, &end, 10);
    if (*end || n < 1 || n > limit) fail("invalid dimension or frame rate");
    return int(n);
}

static float unitFloat(const char *arg) {
    char *end;
    float n = strtof(arg, &end);
    if (end == arg || *end || !std::isfinite(n) || n < 0 || n > 1)
        fail("strength and mix must be in [0,1]");
    return n;
}

static CVPixelBufferRef buffer(NSDictionary *attrs, int w, int h) {
    NSMutableDictionary *spec = [attrs mutableCopy];
    id format = spec[@"PixelFormatType"];
    if ([format isKindOfClass:NSArray.class]) format = [format firstObject];
    spec[@"PixelFormatType"] = format;
    if ([format unsignedIntValue] != kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange ||
        [spec[@"Width"] intValue] != w || [spec[@"Height"] intValue] != h)
        fail("the scaler requires an unsupported pixel format or size");
    CVPixelBufferRef b = nullptr;
    if (CVPixelBufferCreate(nullptr, w, h, [format unsignedIntValue], (__bridge CFDictionaryRef)spec, &b))
        fail("cannot allocate a video pixel buffer");
    CVBufferSetAttachment(b, kCVImageBufferColorPrimariesKey, kCVImageBufferColorPrimaries_ITU_R_709_2,
                          kCVAttachmentMode_ShouldPropagate);
    CVBufferSetAttachment(b, kCVImageBufferTransferFunctionKey, kCVImageBufferTransferFunction_ITU_R_709_2,
                          kCVAttachmentMode_ShouldPropagate);
    CVBufferSetAttachment(b, kCVImageBufferYCbCrMatrixKey, kCVImageBufferYCbCrMatrix_ITU_R_709_2,
                          kCVAttachmentMode_ShouldPropagate);
    return b;
}

// A tile always starts on an even coordinate, so it also aligns with NV12 chroma.
// The two tiles share at least 256 input pixels. Only blend the interior half.
struct Layout {
    int w, h, tw, th, count;

    static int tileSize(int size) {
        return size <= 960 ? size : ((size / 2 + 128 + 31) / 32) * 32;
    }
    Layout(int w, int h) : w(w), h(h), tw(tileSize(w)), th(tileSize(h)),
                           count((tw < w || th < h) ? 2 : 1) {}

    void load(CVPixelBufferRef b, const uint8_t *frame, int tile) const {
        if (CVPixelBufferLockBaseAddress(b, 0)) fail("cannot lock input");
        for (int p = 0; p < 2; ++p) {
            const int x = tile * (w - tw), y = tile * ((h - th) >> p);
            auto src = frame + p * w * h + y * w + x;
            auto dst = static_cast<uint8_t *>(CVPixelBufferGetBaseAddressOfPlane(b, p));
            const int stride = int(CVPixelBufferGetBytesPerRowOfPlane(b, p));
            for (int r = 0; r < (th >> p); ++r, dst += stride) {
                memcpy(dst, src + r * w, tw);
                for (int k = tw; k < stride; ++k) dst[k] = dst[k - 1 - p];
            }
        }
        if (CVPixelBufferUnlockBaseAddress(b, 0)) fail("cannot unlock input");
    }

    double merge(CVPixelBufferRef b, uint8_t *frame, int tile) const {
        const auto read = kCVPixelBufferLock_ReadOnly;
        if (CVPixelBufferLockBaseAddress(b, read)) fail("cannot lock output");
        auto src = static_cast<const uint8_t *>(CVPixelBufferGetBaseAddressOfPlane(b, 0));
        const size_t stride = CVPixelBufferGetBytesPerRowOfPlane(b, 0);
        const bool vertical = th < h;
        const int overlap = 2 * (vertical ? 2 * th - h : 2 * tw - w);
        const int start = overlap / 4, end = overlap - start;
        const int xOffset = 2 * tile * (w - tw), yOffset = 2 * tile * (h - th);
        long long gap = 0;
        for (int y = 0; y < 2 * th; ++y, src += stride) {
            auto dst = frame + (yOffset + y) * 2 * w + xOffset;
            if (!tile || (vertical && y >= end)) {
                memcpy(dst, src, 2 * tw);
                continue;
            }
            if (vertical && y < start) continue;
            for (int x = vertical ? 0 : start; x < (vertical ? 2 * tw : end); ++x) {
                float f = float((vertical ? y : x) - start) / (end - start);
                f = f * f * (3 - 2 * f);
                gap += std::abs(dst[x] - src[x]);
                dst[x] = uint8_t(dst[x] * (1 - f) + src[x] * f + 0.5f);
            }
            if (!vertical) memcpy(dst + end, src + end, 2 * tw - end);
        }
        if (CVPixelBufferUnlockBaseAddress(b, read)) fail("cannot unlock output");
        return double(gap) / ((end - start) * 2 * (vertical ? tw : th));
    }
};

// Six-tap Lanczos3 reconstructs the source baseline and both chroma channels.
// Chroma is left-sited horizontally and centered vertically.
struct Tap {
    int index[6];
    float weight[6];
};

static double sinc(double x) {
    return x == 0 ? 1 : sin(M_PI * x) / (M_PI * x);
}

static vector<Tap> weights(int n, double offset = 0) {
    vector<Tap> taps(n * 2);
    for (int i = 0; i < n * 2; ++i) {
        double center = i * 0.5 - 0.25 + offset;
        double sum = 0;
        for (int k = 0; k < 6; ++k) {
            int j = int(floor(center)) - 2 + k;
            double d = center - j;
            double coeff = sinc(d) * sinc(d / 3);
            taps[i].index[k] = clamp(j, 0, n - 1);
            taps[i].weight[k] = float(coeff);
            sum += coeff;
        }
        for (float &coeff : taps[i].weight) coeff /= sum;
    }
    return taps;
}

struct Lanczos2x {
    int width, height;
    vector<Tap> cols, rows;
    vector<float> scratch;

    Lanczos2x(int w, int h, bool chroma = false)
        : width(w * 2), height(h * 2), cols(weights(w, chroma ? 0.125 : 0)),
          rows(weights(h)), scratch(width * h) {}

    void run(const uint8_t *src, int stride, int step, uint8_t *dst) {
        auto queue = dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0);
        dispatch_apply(height / 2, queue, ^(size_t y) {
            const uint8_t *row = src + y * stride;
            for (int x = 0; x < width; ++x) {
                float sum = 0;
                for (int k = 0; k < 6; ++k)
                    sum += row[cols[x].index[k] * step] * cols[x].weight[k];
                scratch[y * width + x] = sum;
            }
        });
        dispatch_apply(height, queue, ^(size_t y) {
            const Tap &t = rows[y];
            for (int x = 0; x < width; ++x) {
                float sum = 0;
                for (int k = 0; k < 6; ++k)
                    sum += scratch[t.index[k] * width + x] * t.weight[k];
                dst[y * width + x] = uint8_t(clamp(sum + 0.5f, 0.f, 255.f));
            }
        });
    }
};

// Bound added detail at hard contours and preserve the original coarse brightness.
static void finish(const uint8_t *scaled, const uint8_t *baseline, uint8_t *out,
                   int w, int h, float strength, float mix) {
    dispatch_apply(h, dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^(size_t y) {
        for (int x = 0; x < w; ++x) {
            const size_t i = y * w + x;
            const uint8_t *p = scaled + i;
            float value = *p;
            if (strength > 0 && y >= 2 && y + 2 < size_t(h) && x >= 2 && x < w - 2) {
                float l = p[-2], r = p[2], u = p[-2 * w], d = p[2 * w];
                float low = min(min(l, r), min(u, d)), high = max(max(l, r), max(u, d));
                float detail = 0.65f * (value - 0.25f * (l + r + u + d))
                             + 0.35f * (value - 0.25f * (p[-1] + p[1] + p[-w] + p[w]));
                float scale = strength * clamp((high - low - 1.5f) * 0.18f, 0.f, 1.f)
                              / (1.f + 0.018f * (high - low));
                float add = clamp(detail * scale, -5.5f, 5.5f);
                value = clamp(value + add, min(low - 1.5f, value), max(high + 1.5f, value));
            }
            float delta = int(clamp(value + 0.5f, 0.f, 255.f)) - baseline[i];
            float limited = delta / (1.f + fabsf(delta) * 0.009f);
            out[i] = uint8_t(clamp(baseline[i] + mix * limited + 0.5f, 0.f, 255.f));
        }
    });
}

static int run(char **argv) {
    const float strength = unitFloat(argv[1]), mix = unitFloat(argv[2]);
    const int w = number(argv[3], 1664), h = number(argv[4], 1664);
    const int fpsNum = number(argv[5], INT32_MAX / 2), fpsDen = number(argv[6], INT32_MAX);
    if (min(w, h) < 32 || min(w, h) > 960 || ((w | h) & 1))
        fail("expected even dimensions, short side 32..960 and long side up to 1664");
    const Layout tiles(w, h);

    Class config = NSClassFromString(@"VTLowLatencySuperResolutionScalerConfiguration");
    Class params = NSClassFromString(@"VTLowLatencySuperResolutionScalerParameters");
    if (!config || !params) fail("Apple low-latency super resolution is unavailable");
    id spec = [[config alloc] initWithFrameWidth:tiles.tw frameHeight:tiles.th scaleFactor:2.0f];
    if (!spec) fail("unsupported scaler configuration");
    VTFrameProcessor *processor = [[VTFrameProcessor alloc] init];
    NSError *error = nil;
    if (![processor startSessionWithConfiguration:spec error:&error]) {
        NSLog(@"Cannot start Apple super resolution: %@", error);
        return 2;
    }
    auto src = buffer([spec sourcePixelBufferAttributes], tiles.tw, tiles.th);
    auto dst = buffer([spec destinationPixelBufferAttributes], 2 * tiles.tw, 2 * tiles.th);

    Lanczos2x luma(w, h), chroma(w / 2, h / 2, true);
    const int pixels = w * h;
    vector<uint8_t> input(pixels * 3 / 2), output(pixels * 6);
    vector<uint8_t> scaled(pixels * 4), baseline(pixels * 4);
    double worst = 0;
    int64_t frames = 0;
    while (true) {
        size_t n = fread(input.data(), 1, input.size(), stdin);
        if (ferror(stdin)) fail("input read failed");
        if (!n) break;
        if (n != input.size()) fail("truncated NV12 input frame");

        for (int t = 0; t < tiles.count; ++t) @autoreleasepool {
            tiles.load(src, input.data(), t);
            CMTime pts = CMTimeMake((frames * tiles.count + t) * fpsDen, fpsNum * tiles.count);
            auto a = [[VTFrameProcessorFrame alloc] initWithBuffer:src presentationTimeStamp:pts];
            auto b = [[VTFrameProcessorFrame alloc] initWithBuffer:dst presentationTimeStamp:pts];
            id request = [[params alloc] initWithSourceFrame:a destinationFrame:b];
            if (!request || ![processor processWithParameters:request error:&error]) {
                NSLog(@"Super resolution failed at frame %lld tile %d: %@", frames, t, error);
                return 3;
            }
            worst = max(worst, tiles.merge(dst, scaled.data(), t));
        }

        luma.run(input.data(), w, 1, baseline.data());
        finish(scaled.data(), baseline.data(), output.data(), 2 * w, 2 * h, strength, mix);
        for (int c = 0; c < 2; ++c)
            chroma.run(input.data() + pixels + c, w, 2, output.data() + (4 + c) * pixels);
        if (fwrite(output.data(), 1, output.size(), stdout) != output.size())
            fail("output write failed");
        if (++frames % 48 == 0) fprintf(stderr, "Processed %lld frames\n", frames);
    }

    [processor endSession];
    CVPixelBufferRelease(src);
    CVPixelBufferRelease(dst);
    if (!frames) fail("no input frames");
    if (fflush(stdout)) fail("output flush failed");
    fprintf(stderr, "Worst overlap luma MAE %.5f on 8 bit scale\n", worst);
    fprintf(stderr, "Completed %lld frames\n", frames);
    return 0;
}

int main(int argc, char **argv) {
    if (argc != 7) fail("usage: upscale strength mix width height fps_num fps_den");
    @autoreleasepool {
        return run(argv);
    }
}
