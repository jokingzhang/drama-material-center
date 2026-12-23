#pragma once
#import <CoreText/CoreText.h>
#import <CoreGraphics/CoreGraphics.h>

// Rasterize a line once. Screen captions and lettering fixed to a moving plane
// use different drawing paths and cannot switch places at export.
struct LetterMask {
    int width=0, height=0;
    vector<unsigned char> mask;
    void prepare(const char *utf8, CGFloat size, int maxWidth, int maxHeight) {
        CTFontRef font=CTFontCreateWithName(CFSTR("PingFangSC-Semibold"),size,nullptr);
        NSAttributedString *str=[[NSAttributedString alloc]
            initWithString:[NSString stringWithUTF8String:utf8]
            attributes:@{(__bridge NSString *)kCTFontAttributeName:(__bridge id)font,
                         (__bridge NSString *)kCTForegroundColorFromContextAttributeName:@YES}];
        CFRelease(font);
        CTLineRef line=CTLineCreateWithAttributedString((__bridge CFAttributedStringRef)str);
        CGFloat ascent=0,descent=0;
        width=int(ceil(CTLineGetTypographicBounds(line,&ascent,&descent,nullptr)+size));
        height=int(ceil(ascent+descent+size));
        if (width>maxWidth || height>maxHeight) {
            CFRelease(line);
            throw runtime_error("Text exceeds safe area. Shorten the line.");
        }
        mask.assign(size_t(width)*height,0);
        CGColorSpaceRef gray=CGColorSpaceCreateDeviceGray();
        CGContextRef ctx=CGBitmapContextCreate(mask.data(),width,height,8,width,gray,kCGImageAlphaNone);
        CGColorSpaceRelease(gray);
        if (!ctx) { CFRelease(line); throw runtime_error("Unable to draw review label"); }
        CGContextSetGrayFillColor(ctx,1,1);
        CGContextSetTextPosition(ctx,size*.5,size*.5+descent);
        CTLineDraw(line,ctx);
        CGContextRelease(ctx);
        CFRelease(line);
        require(*max_element(mask.begin(),mask.end())>0,"Empty line of text");
    }
};

// Draft type for a physical plane. Cache horizontal runs as local quads.
// Both axes must be the prop's axes, never the camera axes.
class SurfaceText {
    vector<array<float,3>> runs;
    float row;
public:
    explicit SurfaceText(const char *utf8) {
        LetterMask glyph;
        glyph.prepare(utf8,96,8192,512);
        row=1.f/glyph.width;
        for(int y=0;y<glyph.height;y++) {
            auto lit=[&](int x){return glyph.mask[y*glyph.width+x]>=128;};
            for(int x=0;x<glyph.width;) {
                if (!lit(x)) { ++x; continue; }
                int start=x++;
                while(x<glyph.width && lit(x)) ++x;
                runs.push_back({start*row-.5f,x*row-.5f,(glyph.height*.5f-y)*row});
            }
        }
        require(!runs.empty(),"No visible strokes");
    }
    void draw(V center, V right, V vertical, float width, V4 ink) const {
        V x=norm3(right), y=norm3(vertical);
        require(width>0 && simd_length(cross3(x,y))>.999f,"Use orthogonal surface axes");
        x*=width; y*=width;
        for (const auto &r:runs) {
            V a=center+x*r[0]+y*r[2], b=center+x*r[1]+y*r[2], v=y*row;
            flat(a,a-v,b,ink);
            flat(b,a-v,b-v,ink);
        }
    }
};
