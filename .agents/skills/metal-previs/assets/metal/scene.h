#include "timeline.h"
#include "geometry.h"

// Synthetic stage. Replace this choreography and timeline together for each new scene.
const V4 chalk=mat(.94f,.915f,.83f), ink=mat(.025f,.043f,.08f);
const V4 trim=mat(.047f,.215f,.25f), brass=mat(.84f,.365f,.07f);
void initWorld() {}

void arcade() {
    V4 clay=mat(.72f,.645f,.535f);
    for (int i=-3;i<=3;++i) {
        float x=3.f*i-1.5f;
        block(vec(x,1.03f,-3.4f),vec(.19f,1.03f,.35f),.05f,clay);
        for(float y:{.105f,2.01f})
            block(vec(x,y,-3.4f),vec(.26f,.105f,.43f),.024f,chalk);
        auto rim=[&](int k,float r,float z) {
            float a=PIv*k/48;
            return vec(x+1.5f+r*cosf(a),2.03f+r*sinf(a),z-3.4f);
        };
        for(int j=0;j<48;j++) {
            auto quad=[&](V a,V b,V c,V d) { flat(a,b,c,clay); flat(c,d,a,clay); };
            for (float z:{.35f,-.35f})
                quad(rim(j,1.31f,z),rim(j,1.69f,z),rim(j+1,1.69f,z),rim(j+1,1.31f,z));
            for (float r:{1.31f,1.69f})
                quad(rim(j,r,.35f),rim(j,r,-.35f),rim(j+1,r,-.35f),rim(j+1,r,.35f));
        }
    }
    for(int i=-6;i<7;i++) {
        float h=.23f+.21f*R(i+21);
        block(vec(1.6f*i,h,-8.9f),vec(.74f,h,.8f),.075f,mat(.16f,.275f,.294f));
    }
}

// A continuous world-space performance. Both the camera and the butterfly use these anchors.
struct Pose { V face, hand, butterfly; };
Pose actor(float t) {
    float lift=sm(.35f,1.76f,t), send=sm(1.45f,2.35f,t), release=sm(2.f,2.48f,t);
    float fly=sm(2.78f,5.45f,t), rest=sm(3.24f,4.73f,t);
    float yaw=.48f+.32f*fly, pitch=.31f-.12f*lift-.58f*sm(2.87f,4.42f,t);
    auto local=[&](V v) { return turn(v,.45f); };
    V head=vec(0,1.493f+.021f*lift,.042f-.055f*fly);
    auto face=[&](V v) { return head+turn(rot(v,X,pitch),yaw); };
    shell(72,38,chalk,[&](float a,float u) {
        float r=.167f+.175f*powf(1-u,1.37f)+.035f*bell(u,.86f,.119f);
        r+=.017f*cosf(11*a+.4f*u)*(1-.85f*u);
        return local(vec(r*cosf(a),.01f+1.32f*u,.85f*r*sinf(a)-.065f*powf(1-u,3)));
    });
    oval(vec(0,1.28f,0),vec(.244f,.084f,.231f),trim);
    oval(local(vec(0,1.239f,.226f)),vec(.034f,.046f,.012f),brass,.45f);
    oval(head,vec(.229f,.245f,.222f),chalk,yaw,56);
    // Crown and angled fringe reveal the gaze even in silhouette.
    V4 hair=ink;
    shell(72,30,hair,[&](float a,float u) {
        float front=sm(.08f,.78f,sinf(a));
        float bottom=-.50f+front*(.93f+.12f*cosf(a*6.f+.6f));
        float angle=mixx(bottom,PIv/2-.001f,u);
        return face(vec(.253f*cosf(a)*cosf(angle),.274f*sinf(angle),.246f*sinf(a)*cosf(angle)));
    });
    oval(face(vec(0,.164f,-.205f)),vec(.14f,.143f,.142f),hair);
    oval(face(vec(-.207f,.109f,.109f)),vec(.039f,.039f,.038f),brass);
    for (float side:{-1.f,1.f}) {
        V p=face(vec(.085f*side,-.006f,.204f));
        oval(p,vec(.018f,.031f,.011f),ink,yaw,24);
        oval(p+turn(vec(-.003f,.010f,.011f),yaw),vec(.0048f,.0048f,.0048f),chalk,0,10);
    }
    V extended=local(vec(.289f,1.18f,.476f));
    V desired=extended-local(vec(.089f*(1-send),.225f*(1-lift)+.14f*rest,.186f*(1-send)));
    V wrist=arm(local(vec(.188f,1.15f,0)),desired,local(vec(.54f,-1,.1f)),.289f,.26f,chalk,trim);
    float tilt=.82f*(1-release)-.13f*rest;
    V hand=palmBlock(wrist,local(rot(Z,X,-tilt)),local(rot(up,X,-tilt)),1-release,chalk);
    float wing=sm(2.27f,2.84f,t);
    V off=vec(1.23f*fly,.026f+fly*1.31f+.045f*wing*sinf(t*9)*fly,-.73f*fly);
    // Once airborne, the butterfly no longer follows the lowering arm.
    V launch=extended+local(vec(0,.036f,.093f));
    V b=(t<2.78f?hand:launch)+off;
    float flap=.44f+.55f*cosf(24*t);
    V4 gold=mat(1.f,.358f,.032f,.36f+.98f*wing);
    oval(b,vec(.049f,.014f,.016f),gold,0,20);
    for (float side:{-1.f,1.f}) {
        float f=mixx(1.44f,flap,wing);
        V tip=up*sinf(f)+side*Z*cosf(f);
        tip=rot(tip,X,.42f);
        V a=b+.04f*X, c=b-.04f*X, d=b+.087f*X+.135f*tip, e=b-.046f*X+.085f*tip;
        V mid=b+tip*.063f;
        flat(a,c,mid,brass);
        flat(a,mid,d,gold);
        flat(mid,e,d,mat(1,.712f,.213f,1.1f));
        flat(mid,c,e,gold);
        flat(c,e,b-.103f*X+.086f*tip,brass);
    }
    // Index-stable particles. Each short-lived mote starts on the real hand.
    for (int i=0;i<65;i++) {
        V u=rnd(31+i);
        float age=t-(2.18f+.97f*u.x);
        if (age<=0 || age>=1.21f) continue;
        V p=launch+vec(.4f*cosf(tau*u.y),.29f+.41f*u.z,.4f*sinf(tau*u.y))*age;
        float r=.005f*sinf(PIv*age/1.21f);
        oval(p,vec(r,r,r),mat(1,.584f,.13f,2.5f),0,8);
    }
    return {head,hand,b};
}

Params scene(int frame, float t, float aspect) {
    arcade();
    Pose p=actor(t);
    int i=shotAt(frame);
    float q=sm(CUT[i],CUT[i+1]-1,frame);
    float portrait=sm(1.28f,.55f,aspect);
    if(i==0) {
        V eye=vec(-.62f+.55f*q,.82f+.427f*q,3.77f-1.33f*q);
        V look=vec(.105f,.93f+.29f*q,.09f);
        return camera(eye,look,34-3*q+portrait*8,aspect,simd_length(eye-look));
    }
    if(i==1) {
        V look=mixx(p.face,p.hand,.49f+.065f*q)+.074f*up;
        V eye=look+vec(.59f-.48f*q,.184f,1.36f-.14f*q)*(1.f+.59f*portrait);
        V focus=mixx(p.face,p.butterfly,sm(1.48f,2.29f,t));
        return camera(eye,look,33-2*q+portrait*9,aspect,simd_length(eye-focus),.17f);
    }
    V look=mixx(p.face,p.butterfly,.45f+.24f*q)-up*(.32f-.32f*q);
    V eye=look+vec(.17f-1.03f*q,-.16f-.58f*q,2.78f+.25f*q)*(1.f+.56f*portrait);
    return camera(eye,look,39+portrait*9,aspect,simd_length(eye-p.butterfly),.28f);
}
