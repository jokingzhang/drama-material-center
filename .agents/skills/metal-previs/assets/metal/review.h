#pragma once
// Screen-space time/place notes for the review copy only. Object lettering stays in the scene.
#ifdef PREVIS_HAS_LABELS
#include "lettering.h"
struct ReviewLabel : LetterMask {
    int start=-1;
    void draw(vector<uint8_t>& pixels,int w,int h,int f) {
        for (const auto& l:REVIEW_LABELS) {
            if (f<l.start || f>=l.stop) continue;
            if (start!=l.start) {
                prepare(l.text,max(12.,min(w,h)*.05),int(w*.94),int(h*.94));
                start=l.start;
            }
            int x0=w-width-w/32, y0=h-height-h/32;
            int delta=max(1,min(w,h)/450);
            for (int y=0;y<height;y++) for (int x=0;x<width;x++) {
                const int i=y*width+x;
                const float a=mask[i]/255.f;
                const float shadow=(x>=delta && y>=delta) ? mask[i-delta*(width+1)]/255.f : 0;
                if (a==0 && shadow==0) continue;
                uint8_t *dst=&pixels[4*((y0+y)*w+x0+x)];
                for (int c=0;c<3;c++) dst[c]=uint8_t(mixx(dst[c]*(1-.83f*shadow),255.f,a));
            }
            break;
        }
    }
};
#endif
