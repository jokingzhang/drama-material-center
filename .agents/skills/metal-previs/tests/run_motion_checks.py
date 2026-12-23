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

    // The same integer cues work for a full render or a single frame, in any order.
    auto timeAt=[](int f){ return freezeRewind(f,60,90,102,126,156,30); };
    close(timeAt(156).world,.5f);
    close(timeAt(89).world,89.f/60);
    close(timeAt(157).world,31.f/60);
    close(timeAt(141).world,1);
    assert(!timeAt(89).frozen && !timeAt(127).frozen);
    for(int f=90;f<=126;++f) {
        auto t=timeAt(f);
        assert(t.frozen && t.world==timeAt(90).world);
        close(t.camera,f/60.f);
        if(f<=102) close(t.turn,0);
    }
    close(timeAt(114).turn,.5f);
    close(timeAt(126).turn,1);
    close(timeAt(141).turn,.5f);
    close(timeAt(156).turn,0);
    for(int f=127;f<=156;++f) {
        auto t=timeAt(f);
        close(t.world,timeAt(90-2*(f-126)).world); // original trajectory in reverse at 2x
        assert(t.turn<timeAt(f-1).turn && t.camera>timeAt(f-1).camera);
    }
    close(freezeRewind(31,24,7,7,12,31).world,0); // default target
    auto rejects=[](auto operation){
        try { operation(); }
        catch (const std::runtime_error&) { return; }
        assert(false && "invalid input accepted");
    };
    rejects([]{ freezeRewind(-1,60,90,102,126,156); });
    rejects([]{ freezeRewind(0,0,90,102,126,156); });
    rejects([]{ freezeRewind(0,60,90,89,126,156); });
    rejects([]{ freezeRewind(0,60,90,126,126,156); });
    rejects([]{ freezeRewind(0,60,90,102,126,126); });
    rejects([]{ freezeRewind(0,60,90,102,126,156,-1); });
    rejects([]{ freezeRewind(0,60,90,102,126,156,90); });

    // Stable background, a rotating triangle and a frozen particle. Camera moves
    // between checks: screen positions change even with fixed world coordinates.
    flat(o,X,up,{});
    size_t first=vs.size();
    flat(-Z,X-Z,up-Z,{});
    VertexRange prop{first,vs.size()};
    flat(-2*Z,X-2*Z,up-2*Z,{});
    FreezeCheck hold;
    hold.verify(vs,prop);
    auto changed=vs;
    for(size_t i=prop.first;i<prop.past;++i)
        changed[i].p=turn(vs[i].p,.75f*timeAt(114).turn);
    rejects([&]{ hold.verify(changed,prop); });
    hold.verify(changed,prop,true);
    auto eyeAt=[&](int f){
        V eye=up+X*timeAt(f).camera+Z;
        return projectPoint(camera(eye,eye-Z,60,1),vs.back().p);
    };
    assert(eyeAt(114).u<eyeAt(90).u);
    changed[0].info=mat(1,.2,.1);
    changed[0].p.x=.7e-6f;
    hold.verify(changed,prop,true);
    changed[0].p.x=1.4e-6f; // cumulative drift, still <1 micron since previous sample
    rejects([&]{ hold.verify(changed,prop,true); });
    changed=vs;
    changed[prop.past].p+=up;
    rejects([&]{ hold.verify(changed,prop,true); });
    changed=vs;
    changed[first].p.x=NAN;
    rejects([&]{ hold.verify(changed,prop,true); });
    rejects([&]{ FreezeCheck{}.verify(changed); });
    changed.resize(6);
    rejects([&]{ hold.verify(changed,prop,true); });
    rejects([&]{ hold.verify(vs,{0,3},true); });
    rejects([&]{ FreezeCheck{}.verify({}); });
    rejects([&]{ FreezeCheck{}.verify(vs,{},true); });
    rejects([&]{ FreezeCheck{}.verify(vs,{0,9},true); });
    rejects([&]{ FreezeCheck{}.verify(vs,{3,12},true); });
    rejects([&]{ FreezeCheck{}.verify(vs,{4,6},true); });
    rejects([&]{ FreezeCheck{}.verify(vs,{6,3},true); });
    FreezeCheck all;
    all.verify(vs);
    all.verify(vs);
    puts("capsuleGap, projectPoint, actionTime, freezeRewind and FreezeCheck passed");
}
'''
with tempfile.TemporaryDirectory() as folder:
    exe = Path(folder) / "test"
    subprocess.run(["clang++", "-std=c++17", "-O2", "-fobjc-arc", "-I", str(metal),
                    "-x", "objective-c++", "-", "-framework", "Foundation", "-framework",
                    "Metal", "-o", str(exe)], cwd=folder, check=True, input=prefix + tests, text=True)
    subprocess.run([str(exe)], cwd=folder, check=True)
