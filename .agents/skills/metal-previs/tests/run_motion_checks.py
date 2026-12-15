"""Compile the template's real camera and QA helpers with synthetic points only."""
from pathlib import Path
import subprocess
import tempfile

metal = Path(__file__).resolve().parents[1] / "assets/metal"
prefix, marker, _ = (metal / "render.mm").read_text().partition('#include "scene.h"')
assert marker
tests = r'''
#include "motion_checks.h"
#include "motion.h"
#include <cassert>
int main() {
    using namespace motion;
    auto close = [](float a, float b) { assert(std::abs(a-b) < 1.e-5f); };
    V o = {};
    close(capsuleGap(o,o,1, 3*X,3*X,1), 1);                 // spheres
    close(capsuleGap(up,up,.5f, -X,X,.5f), 0);             // sphere on capsule
    close(capsuleGap(-X,X,.5f, up,up,.5f), 0);
    close(capsuleGap(o,X,.25f, 3*X,2*X,.25f), .5f);       // disjoint ends
    close(capsuleGap(o,2*X,.6f, X+up,3*X+up,.6f), -.2f);  // parallel overlap
    close(capsuleGap(-X,X,.1f, -up,up,.2f), -.3f);         // interior crossing
    close(capsuleGap(-X,X,.1f, Z-up,Z+up,.2f), .7f);       // skew
    close(capsuleGap(-X,X,.1f, -X-.0001f*up,X+.0001f*up,.2f), -.3f);

    auto c = camera(up, up-Z, 90, 2);
    auto p = [&](V delta){ return projectPoint(c,c.eye+delta); };
    auto q = p(-2*Z+2*X+up);
    assert(q.inFrame && q.inFront);
    close(q.u,.75f); close(q.v,.25f); close(q.depth,2);
    assert(p(-Z+2*X).inFrame && !p(-Z+2.1f*X).inFrame);
    assert(p(-Z-1.1f*up).v>1 && !p(-Z-1.1f*up).inFrame);
    assert(!p(o).inFront && !p(Z).inFrame && std::isnan(p(Z).u));
    assert(p(-.01f*Z).inFront && !p(-.01f*Z).inFrame && !p(-600*Z).inFrame);
    c.mirrored=1;
    close(p(-4*Z).v,.75f);
    c=camera(up,up+X,60,16.f/9);
    close(p(X).u,.5f); close(p(X).v,.5f); assert(p(X).inFrame);
    auto clock=[](float t, float speed=.25f){return actionTime(t,1,2,3,4,speed);};
    close(clock(.9f),.9f);
    close(clock(2),1.625f);
    close(clock(3)-clock(2),.25f);
    close(clock(2.1f,0),clock(2.9f,0));
    close(clock(4),2.5f);
    close(clock(6)-clock(4),2);
    for(int i=0;i<500;++i) {
        float t=i*.01f;
        close(clock(t,1),t);
        assert(clock(t+.01f)>=clock(t));
    }
    puts("capsuleGap, projectPoint and actionTime numeric checks passed");
}
'''
with tempfile.TemporaryDirectory() as folder:
    exe = Path(folder) / "test"
    subprocess.run(["clang++", "-std=c++17", "-O2", "-fobjc-arc", "-I", str(metal),
                    "-x", "objective-c++", "-", "-framework", "Foundation", "-framework",
                    "Metal", "-o", str(exe)], cwd=folder, check=True, input=prefix + tests, text=True)
    subprocess.run([str(exe)], cwd=folder, check=True)
