#define PREVIS_DUAL_STYLE 1
#include <cstdlib>
#include "timeline.h"
#include "geometry.h"
#include "motion.h"

// Synthetic stage. Replace this choreography and timeline together for each new scene.
const V4 chalk=mat(.94f,.915f,.83f), ink=mat(.025f,.043f,.08f);
const V4 trim=mat(.047f,.215f,.25f), brass=mat(.84f,.365f,.07f);
bool spaceOnly=true;
void initWorld() {
    const char *style=std::getenv("PREVIS_STYLE");
    require(!style || !strcmp(style,"L1") || !strcmp(style,"L2"), "PREVIS_STYLE must be L1 or L2");
    spaceOnly=!style || !strcmp(style,"L1");
}

void arcade() {
    V4 clay=mat(.72f,.645f,.535f);
    for (int i=-3;i<=3;++i) {
        float x=3.f*i-1.5f;
        block(vec(x,1.03f,-3.4f),vec(.19f,1.03f,.35f),.05f,clay);
        if(spaceOnly) {
            // Carry the opening up to the same clear height as the arch.
            block(vec(x,2.70f,-3.4f),vec(.19f,.64f,.35f),.01f,clay);
            continue;
        }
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
    if(spaceOnly) {
        block(vec(-1.5f,3.53f,-3.4f),vec(10.7f,.19f,.35f),.01f,clay);
        return;
    }
    for(int i=-6;i<7;i++) {
        float h=.23f+.21f*R(i+21);
        block(vec(1.6f*i,h,-8.9f),vec(.74f,h,.8f),.075f,mat(.16f,.275f,.294f));
    }
}

// L1 is a single closed right circular cylinder and a sphere, nothing else.
void marker(V head) {
    constexpr int sides=48;
    constexpr float bodyRadius=.183f, headRadius=.163f;
    V top=up*(head.y-headRadius), foot=vec(0,0,0);
    auto circle=[](float a){return bodyRadius*vec(cosf(a),0,sinf(a));};
    shell(sides,1,trim,[&](float a,float u){return mixx(foot,top,u)+circle(a);});
    for(int k=0;k<sides;k++) {
        V a=circle(tau*k/sides), b=circle(tau*(k+1)/sides);
        flat(top,top+b,top+a,trim);
        flat(foot,foot+a,foot+b,trim);
    }
    oval(head,vec(headRadius,headRadius,headRadius),chalk,0,sides);
}

// L2 retains the figure's identity and sleeves, with one continuous lower body.
void figure(V head,float yaw,float pitch,V shoulder,V target) {
    auto local=[](V v){return turn(v,.45f);};
    auto face=[&](V v) { return head+turn(rot(v,X,pitch),yaw); };
    shell(72,38,chalk,[&](float a,float u) {
        float r=.167f+.067f*(1-sm(.51f,.86f,u))+.035f*bell(u,.86f,.119f);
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
    arm(shoulder,target,local(vec(.54f,-1,.1f)),.289f,.26f,chalk,trim);
    arm(local(vec(-.188f,1.15f,0)),local(vec(-.315f,.65f,.09f)),
        local(vec(-.42f,0,-.35f)),.289f,.26f,chalk,trim);
}

// A continuous world-space performance. Both the camera and the butterfly use these anchors.
struct Pose { V face, cuff, butterfly; };
Pose actor(float film) {
    using namespace previs_cue;
    auto world=[](float s) {
        return motion::actionTime(s,T_OPEN,T_RELEASE,T_LOWER,T_LOWER+.25f,.42f);
    };
    float t=world(film);
    float lift=sm(world(T_LIFT),1.76f,t), send=sm(1.45f,2.35f,t);
    float fly=sm(world(T_RELEASE),world(5.45f),t), rest=sm(world(T_LOWER),world(4.73f),t);
    float yaw=.48f+.32f*fly, pitch=.31f-.12f*lift-.58f*sm(2.87f,4.42f,t);
    auto local=[&](V v) { return turn(v,.45f); };
    V head=vec(0,1.493f+.021f*lift,.042f-.055f*fly);
    V extended=local(vec(.289f,1.18f,.476f));
    V desired=extended-local(vec(.089f*(1-send),.225f*(1-lift)+.14f*rest,.186f*(1-send)));
    V shoulder=local(vec(.188f,1.15f,0)), ray=desired-shoulder;
    float reach=simd_length(ray);
    require(reach>=.030f && reach<=.548f,"Sleeve target out of reach");
    // Keep the projected anchor identical even when the sleeve is not drawn.
    V wrist=shoulder+norm3(ray)*reach;
    if(spaceOnly) marker(head);
    else figure(head,yaw,pitch,shoulder,desired);
    // The contact anchor stays on the reachable sleeve. No separate palm mesh.
    V rim=local(vec(0,.044f,.023f)), cuff=wrist+rim;
    float wing=sm(world(T_OPEN),world(2.84f),t);
    V off=vec(1.23f*fly,.026f+fly*1.31f+.045f*wing*sinf(t*9)*fly,-.73f*fly);
    // Once airborne, the butterfly no longer follows the lowering arm.
    V launch=extended+rim;
    V b=(film<T_RELEASE?cuff:launch)+off;
    float flap=.44f+.55f*cosf(24*t);
    if(spaceOnly) {
        // A simple moving object marks the independent butterfly, never a limb.
        block(b,vec(.034f+.056f*wing,.026f,.021f),.003f,brass);
        return {head,cuff,b};
    }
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
    // Index-stable particles at the launch point.
    for (int i=0;i<65;i++) {
        V u=rnd(31+i);
        float age=t-(2.18f+.97f*u.x);
        if (age<=0 || age>=1.21f) continue;
        V p=launch+vec(.4f*cosf(tau*u.y),.29f+.41f*u.z,.4f*sinf(tau*u.y))*age;
        float r=.005f*sinf(PIv*age/1.21f);
        oval(p,vec(r,r,r),mat(1,.584f,.13f,2.5f),0,8);
    }
    return {head,cuff,b};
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
        V look=mixx(p.face,p.cuff,.49f+.065f*q)+.074f*up;
        V eye=look+vec(.59f-.48f*q,.184f,1.36f-.14f*q)*(1.f+.59f*portrait);
        V focus=mixx(p.face,p.butterfly,sm(1.48f,2.29f,t));
        return camera(eye,look,33-2*q+portrait*9,aspect,simd_length(eye-focus),.17f);
    }
    V look=mixx(p.face,p.butterfly,.45f+.24f*q)-up*(.32f-.32f*q);
    V eye=look+vec(.17f-1.03f*q,-.16f-.58f*q,2.78f+.25f*q)*(1.f+.56f*portrait);
    return camera(eye,look,39+portrait*9,aspect,simd_length(eye-p.butterfly),.28f);
}
