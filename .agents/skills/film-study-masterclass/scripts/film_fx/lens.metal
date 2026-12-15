// Projector objective. The local optical axis is +Z, with the iris behind the front element.
namespace DouOptics {
constant float tau = 6.28318530718f;
constant float3 brass = float3(1.00f, .58f, .225f);
constant float3 chrome = float3(.68f, .79f, 1.f);
constant float3 cobalt = float3(.072f, .258f, 1.f);

inline float bell(float x) { return exp(-x*x); }
inline float2 turn(float2 p, float a) {
    float s = sin(a), c = cos(a);
    return float2(c*p.x - s*p.y, s*p.x + c*p.y);
}
inline float3 orient(float3 p, float a, float b) {
    p.xz = turn(p.xz, a);
    p.yz = turn(p.yz, b);
    return p;
}
inline float pulse(float x, float w) { return 1.f-smoothstep(w*.5f, w, abs(x)); }

// Reflected studio strips in direction space. The two large softboxes are offset in depth.
inline float3 lights(float3 v, float t) {
    float2 xy = turn(v.xy, .41f + .052f*(t-6.f));
    float3 c = float3(.009f,.017f,.039f) * (.55f + .45f*v.y);
    float ramp = .46f + .055f*sin(t*1.6f);
    float left = bell((xy.x+.34f)*1.86f);
    float right = bell((xy.x-.48f)*2.1f);
    c += brass * left * (.28f*bell((xy.y-ramp)*5.f) + 3.7f*pulse(xy.y-ramp,.036f)
                        + .92f*pulse(xy.y-ramp-.081f,.009f));
    c += cobalt * right * (.56f*bell((xy.y+.44f)*4.9f) + 3.4f*pulse(xy.y+.47f,.046f)
                          + 1.9f*pulse(xy.y+.38f,.014f));
    c += chrome * (1.22f*pulse(xy.x+.78f,.024f) * bell(xy.y*3.1f)
                   + .5f*pulse(xy.x-.66f,.17f)*bell((xy.y-.28f)*3.8f));
    return c;
}

inline float3 metalFace(float2 p, float3 ray, float t) {
    float r = max(length(p),.001f);
    float2 u = p/r;
    float phi = atan2(p.y,p.x) + (t-6.4f)*.051f;
    float3 n = float3(0,0,1);
    float3 tint = chrome * .16f;
    float slope = 0.f;
    // Machined annular lands with rounded shoulders, the black anodized scale and a fluted rim.
    if (r>.948f) {
        float tooth = cos(180.f*phi);
        slope = .61f + .43f*tooth + 1.14f*smoothstep(.978f,1.f,r);
        tint = mix(chrome*.09f, brass*.89f, smoothstep(-.53f,.26f,tooth));
    } else if (r>.903f) {
        slope = clamp((r-.924f)*53.f,-.89f,1.3f);
        tint = brass*.91f;
    } else if (r>.80f) {
        slope = (r-.85f)*1.4f;
        tint = float3(.052f,.076f,.112f);
    } else if (r>.765f) {
        slope = clamp((r-.787f)*63.f,-1.21f,.74f);
        tint = brass;
    } else {
        slope = -.38f + .33f*sin(307.f*r);
        tint = float3(.065f,.085f,.115f);
    }
    n = normalize(float3(u*slope,1.f));
    float3 refl = reflect(ray,n);
    float3 env = lights(refl,t);
    float k = dot(u,normalize(float2(-.55f,.85f)));
    float side = dot(u,normalize(float2(.86f,.54f)));
    float fresnel = powr(max(0.f,1.f+dot(ray,n)),4.f);
    float brush = 1.f+.13f*sin(r*1030.f+sin(phi*11.f))+.07f*sin(r*447.f);
    float3 outc = tint * ((.24f+.57f*max(k,0.f)+.13f*side)*brush+env*1.45f
                     + 1.78f*powr(abs(k),26.f) + fresnel);
    outc += .16f*cobalt*max(0.f,-k)*max(.12f,abs(slope));
    // Inlaid brass index lines with major, half and minor divisions.
    float sector = phi/tau*120.f;
    float major = 1.f-step(.5f,abs(round(sector)-10.f*round(sector/10.f)));
    float halfMark = 1.f-step(.5f,abs(round(sector)-5.f*round(sector/5.f)));
    float tick = pulse(sector-round(sector),.09f+.043f*major);
    float ink = tick*smoothstep(.847f-.018f*halfMark-.015f*major,.851f-.018f*halfMark-.015f*major,r)
               *(1.f-smoothstep(.873f,.878f,r));
    outc += ink*mix(chrome,brass,halfMark)*(.37f+.65f*major+.36f*max(k,0.f));
    float rings = pulse(r-.894f,.0036f)+pulse(r-.804f,.004f)+pulse(r-.731f,.005f)+pulse(r-.701f,.004f);
    outc += brass*rings*(.35f+1.1f*powr(abs(k),7.f));
    outc *= 1.f-.86f*(pulse(r-.946f,.0055f)+pulse(r-.908f,.005f)+pulse(r-.768f,.0055f));
    return outc;
}

inline float3 diaphragm(float2 p, float t, float ignition) {
    float r = max(length(p),.0001f);
    float open = .82f - .71f*smoothstep(4.96f,6.8f,t) + .89f*smoothstep(6.88f,8.15f,t);
    float stop = .072f+.285f*open;
    float spin = -.32f + .56f*open + .16f*(t-5.f);
    float angle = atan2(p.y,p.x)-spin;
    float stepAngle = tau/9.f;
    float local = angle-stepAngle*round(angle/stepAngle);
    float edge = r*cos(local)-stop;
    // Each tangent starts at a vertex of the polygon and sweeps into the adjacent leaf.
    float phase = (angle-acos(clamp(stop/r,0.f,1.f)))/stepAngle;
    float leaf = floor(phase);
    float f = fract(phase);
    float seam = min(f,1.f-f)*r*stepAngle;
    float3 plane = normalize(float3(turn(float2(.65f,0.f),spin+leaf*stepAngle),1.f));
    float l = .5f+.5f*dot(plane.xy,float2(-1.25f,1.23f));
    float3 color = mix(float3(.024f,.038f,.063f),float3(.30f,.36f,.45f),l*l);
    color *= (.3f+.7f*smoothstep(.002f,.135f,f))*(.74f+.26f*(1.f-f));
    color *= .96f+.04f*sin(r*754.f+leaf);
    color *= 1.f-.79f*smoothstep(.39f,.76f,r);
    color += mix(cobalt,brass,l)*(.22f+.42f*l)*bell((seam-.0035f)*330.f)*step(.5f,f);
    color += brass*(.4f+1.3f*l)*bell(edge*215.f);
    float3 bore = float3(.002f,.005f,.013f) + cobalt*.059f*bell((edge+.017f)*143.f);
    bore += brass*(.008f+ignition*1.27f)*bell(r*5.2f);
    bore += float3(1.f,.86f,.62f)*ignition*(5.7f*bell(r*16.f)+.25f);
    return mix(bore,color,smoothstep(-.002f,.002f,edge));
}

inline float3 glass(float3 eye, float3 ray, float t) {
    // Spherical convex front element, clear aperture .69, crown glass IOR 1.52.
    float3 center = float3(0,0,-1.31f);
    float3 offset = eye-center;
    float b = dot(ray,offset);
    float3 hit = eye+ray*(-b-sqrt(max(b*b-dot(offset,offset)+1.47f*1.47f,0.f)));
    float3 normal = normalize(hit-center);
    float3 incident = refract(ray,normal,1.f/1.52f);
    float2 irisXY = hit.xy + incident.xy*((-.205f-hit.z)/incident.z);
    float ignition = smoothstep(7.74f,7.97f,t);
    float3 core = diaphragm(irisXY,t,ignition);
    float radius = length(irisXY);
    float3 rear = float3(.008f,.021f,.056f)+.17f*cobalt*bell((radius-.625f)*90.f);
    rear += brass*.22f*pulse(radius-.58f,.005f);
    core = mix(core,rear,smoothstep(.548f,.565f,radius));
    float3 reflected = reflect(ray,normal);
    float f = .041f+.959f*powr(max(0.f,1.f+dot(normal,ray)),5.f);
    float3 coat = lights(reflected,t) * (.074f+1.72f*f);
    float3 inner = reflect(incident,normalize(float3(-irisXY*.82f,1.f)));
    coat += lights(inner,t)*float3(.039f,.064f,.124f);
    float radiusFront = length(hit.xy);
    float rim = smoothstep(.42f,.69f,radiusFront);
    float3 result = core*(1.f-f)*float3(.82f,.89f,1.f)+coat;
    result += cobalt*(.04f+.14f*rim)*(.59f-.44f*normal.y);
    result += brass*.38f*bell((radiusFront-.634f)*96.f)*smoothstep(.08f,.34f,normal.y);
    result += cobalt*.54f*bell((radiusFront-.606f)*172.f)*smoothstep(.05f,.41f,-normal.y);
    result += brass*ignition*(.49f*bell(radius*3.f)+.56f*bell(irisXY.y*140.f)*bell(irisXY.x*2.f));
    return result*(1.f-.78f*smoothstep(.646f,.694f,radiusFront));
}
} // namespace DouOptics

inline float4 projectorLens(float2 uv, float t) {
    using namespace DouOptics;
    if (dot(uv,uv)>1.2f) return float4(0.f);
    float a = .355f-.418f*smoothstep(4.75f,8.24f,t);
    float b = -.14f+.134f*smoothstep(4.97f,7.9f,t);
    float3 eye = orient(float3(0,0,5.65f),a,b);
    float3 ray = orient(normalize(float3(uv,-5.65f)),a,b);
    float2 p = eye.xy-ray.xy*(eye.z/ray.z);
    float r = length(p);
    // Project the visible half of the barrel, including the lip and rear flange.
    float2 d = ray.xy/ray.z;
    float depth = clamp(-dot(p,d)/max(dot(d,d),.00001f),-.49f,0.f);
    float radius = length(p+d*depth);
    float alpha = 1.f-smoothstep(.9977f,1.0023f,radius);
    if (alpha<=0.f) return float4(0.f);
    float3 col;
    if (r<.696f) {
        col = glass(eye,ray,t);
        if (r>.687f) col=mix(col,metalFace(p,ray,t),smoothstep(.687f,.696f,r));
    } else {
        col = metalFace(p,ray,t);
    }
    if (r>.997f) {
        float dd = max(dot(d,d),.00001f);
        float pd = dot(p,d);
        float z = (sqrt(max(pd*pd-dd*(r*r-1.f),0.f))-pd)/dd;
        float2 surface = p+z*d;
        float3 n = normalize(float3(surface,0.f));
        float3 wall = (.055f+lights(reflect(ray,n),t))*(chrome*.3f+brass*pulse(z+.28f,.023f));
        wall *= (.86f+.14f*cos(140.f*z))*(.65f+.35f*max(n.y,0.f));
        col = mix(col,wall,smoothstep(.997f,1.003f,r));
    }
    return float4(col,alpha);
}
