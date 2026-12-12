#include <metal_stdlib>
using namespace metal;

struct Vertex { float3 p, n; float4 info; };
struct Params {
    float3 eye, right, high, forward, target;
    float4 lens;
    int mirrored;
};
struct Surface { float4 pos [[position]]; float3 p, n; float4 material; };
struct Screen { float4 pos [[position]]; float2 uv; };
constexpr sampler linearClamp(coord::normalized, address::clamp_to_edge, filter::linear);

float3 sunDirection() { return normalize(float3(-.55, .42, -.71)); }
float3 sunCoord(float3 p, constant Params &u) {
    float3 sun = sunDirection();
    float3 x = normalize(cross(float3(0,1,0),sun)), y = cross(sun,x);
    // Anchor the shadow frustum to whole texels while the target tracks an actor.
    float2 origin = float2(dot(u.target,x), dot(u.target,y));
    float2 uv = float2(dot(p,x),dot(p,y))/16. - round(origin*64.)/1024.;
    return float3(uv,.5-dot(p-u.target,sun)/96.);
}
vertex float4 sunPass(uint i [[vertex_id]], const device Vertex *v [[buffer(0)]],
                      constant Params &u [[buffer(1)]]) {
    return float4(sunCoord(v[i].p,u),1.);
}
float visibility(float3 p, constant Params &u, depth2d<float> map) {
    constexpr sampler s(coord::normalized, filter::linear, address::clamp_to_edge, compare_func::less_equal);
    float3 q = sunCoord(p,u);
    float edge = max(abs(q.x),abs(q.y));
    if (edge>=1. || q.z<0. || q.z>1.) return 1.;
    float2 uv = .5 + q.xy*float2(.5,-.5);
    float value = 0.;
    for (int i=0;i<12;i++) {
        float angle = 2.4*i;
        float2 step = float2(cos(angle),sin(angle))*sqrt(float(i))*.00036;
        value += map.sample_compare(s,uv+step,q.z-.00023);
    }
    return mix(value/12.,1.,smoothstep(.84,1.,edge));
}
float3 air(float3 d) {
    float h = pow(saturate(d.y*1.55),.65);
    float3 c = mix(float3(.74,.87,1.03), float3(.031,.094,.21), h);
    float l = saturate(dot(d,sunDirection()));
    return c + float3(1.35,.83,.42)*(.72*pow(l,9.) + 1.43*pow(l,217.) + 5.*pow(l,1750.));
}
vertex Surface model(uint i [[vertex_id]], const device Vertex *v [[buffer(0)]],
                     constant Params &u [[buffer(1)]]) {
    Vertex g = v[i];
    float3 world = g.p;
    if (u.mirrored) world.y = -world.y;
    float3 p = world-u.eye;
    float z = dot(p,u.forward);
    float2 xy = float2(dot(p,u.right)/u.lens.y,dot(p,u.high))/u.lens.x;
    return {float4(xy, z*1.00005-.025, z),g.p,g.n,g.info};
}
fragment float4 clay(Surface g [[stage_in]], depth2d<float> shadow [[texture(2)]],
                     constant Params &u [[buffer(1)]]) {
    if (g.p.y < 0.) discard_fragment();
    float3 eye = u.eye;
    if (u.mirrored) eye.y = -eye.y;
    float3 v = normalize(eye-g.p);
    float3 n = dot(g.n,g.n)>1e-10 ? normalize(g.n) : v;
    if (dot(v,n)<0) n=-n;
    float3 l = sunDirection();
    float vis = visibility(g.p,u,shadow);
    float diffuse = saturate(dot(n,l));
    float rim = pow(1.-saturate(dot(n,v)),3.);
    float fill = saturate(dot(n,normalize(float3(.65,.3,.68))));
    float3 bounce = mix(float3(.11,.14,.18),float3(.47,.60,.78),.5+.5*n.y);
    float3 key = float3(1.45,1.18,.81)*diffuse*vis;
    float3 base = max(g.material.rgb,0.);
    float3 color = base*(bounce + key + float3(.41,.36,.30)*fill)*(.76+.24*smoothstep(0.,.46,g.p.y));
    float3 bisector = l+v;
    float spec = saturate(dot(n,bisector)*rsqrt(max(.000001,dot(bisector,bisector))));
    color += float3(1.,.91,.82)*vis*.47*pow(spec,54.);
    color += float3(.67,.85,1.)*rim*.13 + float3(1.,.91,.8)*rim*diffuse*vis*1.1;
    color += base*max(g.material.w,0.);
    float z = length(eye-g.p);
    color = mix(color,float3(.57,.74,.9),1.-exp(-.0045*max(0.,z-4.)));
    return float4(color,u.mirrored ? 1. : z);
}

vertex Screen fullScreen(uint i [[vertex_id]]) {
    float2 uv = float2(i==1 ? 2. : 0.,i==2 ? 2. : 0.);
    return {float4(uv.x*2.-1., 1.-2.*uv.y, 1., 1.),uv};
}
fragment float4 stage(Screen s [[stage_in]], constant Params &u [[buffer(1)]],
                      texture2d<float> mirror [[texture(0)]], depth2d<float> shadow [[texture(2)]]) {
    float2 uv = s.uv;
    float3 d = normalize(u.forward+u.lens.x*((uv.x*2.-1.)*u.lens.y*u.right+(1.-2.*uv.y)*u.high));
    float3 sky = air(d);
    if (d.y >= -1e-6) return float4(sky,500.);
    float z = -u.eye.y/d.y;
    if (z >= 160.) return float4(sky,500.);
    float3 p = u.eye+z*d;
    float vis = visibility(p,u,shadow);
    // A neutral satin floor. The reflection is already premultiplied over transparent black.
    float2 radius = .77/float2(mirror.get_width(),mirror.get_height());
    float4 reflected = .25*(mirror.sample(linearClamp,uv+radius) + mirror.sample(linearClamp,uv-radius)
                          + mirror.sample(linearClamp,uv+radius*float2(1,-1)) + mirror.sample(linearClamp,uv+radius*float2(-1,1)));
    float3 horizon = air(float3(d.x,-d.y,d.z));
    float3 image = reflected.rgb+(1.-reflected.a)*horizon;
    float fresnel = .61+.39*pow(1.+d.y,3.);
    float3 floor = float3(.344,.412,.482)*(.36+.64*vis);
    float3 color = mix(floor,image,u.lens.w*fresnel);
    return float4(mix(color,sky,smoothstep(20.,160.,z)),z);
}

kernel void finish(texture2d<float,access::sample> src [[texture(0)]],
                   texture2d<float,access::write> dst [[texture(1)]],
                   constant Params &u [[buffer(1)]], uint2 id [[thread_position_in_grid]]) {
    float2 uv = (float2(id)+.5)/float2(dst.get_width(),dst.get_height());
    float4 pixel = src.sample(linearClamp,uv);
    float3 color = pixel.rgb, glow = 0.;
    float z = pixel.a, ao = 0.;
    float2 scale = float2(1./u.lens.y,1.);
    if (u.lens.z>0.) {
        float radius = min(.014,abs(u.lens.z/max(z,.05)-1.)*.016);
        if (radius>.0005) {
            float4 sum = float4(color,1.);
            for (int i=0;i<30;i++) {
                float a = 2.4*i;
                float2 off = radius*sqrt((i+.5)/30.)*float2(cos(a),sin(a))*scale;
                float4 tap = src.sample(linearClamp,uv+off);
                if (tap.a>=z-.1) sum += float4(tap.rgb,1.);
            }
            color = sum.rgb/sum.w;
        }
    }
    for (int i=0;i<12;i++) {
        float a = 2.4*i;
        float2 delta = float2(cos(a),sin(a))*scale*(float(i)+.5);
        glow += max(src.sample(linearClamp,uv+.0012*delta).rgb-1.12,0.);
        if (z<50.) {
            float2 off = delta*(.007/max(1.,z));
            float d1 = src.sample(linearClamp,uv+off).a, d2 = src.sample(linearClamp,uv-off).a;
            float d = z-.5*(d1+d2);
            ao += smoothstep(.002,.06,d)*(1.-smoothstep(.14,.67,d));
        }
    }
    color = color*(1.-.032*ao) + .026*glow;
    float3 x = max(0.,color-.008)*.73*(1.-.31*dot(uv-.5,uv-.5));
    float3 film = saturate(x*(2.51*x+.03)/(x*(2.43*x+.59)+.14));
    float dither = fract(52.982*fract(dot(float2(id),float2(.06711,.00584))))-.5;
    dst.write(float4(pow(film,float3(.46))+dither/255.,1.),id);
}
