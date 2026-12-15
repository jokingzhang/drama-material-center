// Coordinates in screen heights, Y up. Radiance stays linear through the bloom pass.
constant float2 screen = float2(1920, 1080);
constant float aspect = 16.f/9.f;
constant float3 amber = float3(1.f,.478f,.109f);
constant float3 azure = float3(.069f,.293f,1.f);
constant float3 ivory = float3(1.f,.85f,.55f);
inline float sq(float a) { return a*a; }
inline float gauss(float a) { return exp(-a*a); }
inline float hash1(uint x) {
    x ^= x>>16; x *= 0x7feb352du; x ^= x>>15; x *= 0x846ca68bu; x ^= x>>16;
    return float(x) * 2.3283064e-10f;
}
inline float2 rotate2(float2 v, float a) {
    float s=sin(a), c=cos(a);
    return float2(c*v.x-s*v.y, s*v.x+c*v.y);
}
struct Grain {
    float4 position [[position]];
    float size [[point_size]];
    float3 radiance;
    float blur;
};

// Two sheets of suspended grain. Keep each point's seed fixed in world space.
vertex Grain dustVS(uint id [[vertex_id]], constant float &t [[buffer(0)]]) {
    float u=hash1(5*id), v=hash1(5*id+1), w=hash1(5*id+2);
    float j=hash1(5*id+3), k=hash1(5*id+4);
    bool warm=(id&1)==0;
    float section = warm ? 0.f : 1.f;
    float collapse=smoothstep(1.68f,3.4f,t);
    float end=smoothstep(4.4f,6.4f,t);
    float travel=t*.56f+collapse*.72f;
    float z=.48f+5.f*fract(v-travel*.064f);
    float x=(u-.5f)*9.f+.3f*sin(2.f*z+t)+.3f*section;
    float phase=1.8f*z+1.2f*t-2.f*section;
    float drift=x+travel*(warm ? 1.f : -.76f);
    float h=.259f*sin(1.43f*drift+.83f*phase)+.115f*cos(2.4f*x-phase)
           +.059f*sin(4.9f*drift+.28f*phase)+.019f*cos(12.f*x+phase+1.1f*t);
    float haze=powr(j,8.f);
    float y=(h+(.31f*haze+.012f)*(w-.5f))*(1.f-.47f*collapse)
            +(.34f-.42f*section)*(.44f+.56f*sin(x*.7f+.5f*phase))-.22f*collapse;
    // Slowly floating flecks outside the dense caustics.
    bool spray=id%37==0;
    if(spray) y=(w-.5f)*3.f+.15f*sin(t+x);
    float2 p=rotate2(float2(x,y)/z, -.25f+.38f*collapse+.10f*sin(t*.8f));
    p.y-=.08f+.17f*end;
    float focusZ=2.13f+.69f*sin(.8f*t);
    float blur=abs(1.f/z-1.f/focusZ);
    float core=(.61f+1.43f*powr(k,9.f)+float(spray)*1.27f)*min(2.f,1.8f/z+.38f);
    float diameter=clamp(core*1.8f+blur*(spray ? 23.f : 11.f),1.4f,60.f);
    float sheen=.57f+.43f*cos(5.f*h+phase+1.2f*x);
    float energy=(.15f+2.8f*powr(k,6.f))*(.18f+sheen*sheen*1.65f);
    energy*=sq(core/diameter)*4.f*smoothstep(.48f,1.15f,z)*(1.f-smoothstep(3.4f,5.48f,z));
    energy*=.69f+.31f*sin(t*(1.f+5.f*w)+j*14.f);
    energy*=1.f-.83f*collapse-.07f*end;
    energy*=.09f+1.69f*gauss((z-focusZ)*1.36f)+.31f*float(spray);
    float3 col=warm ? mix(float3(1,.22f,.042f),ivory,sq(sheen)*.73f)
                    : mix(azure,float3(.25f,.75f,1),sheen*.8f);
    return {float4(2.f*p.x/aspect,2.f*p.y,0,1),diameter,col*energy,saturate(blur*1.2f)};
}
fragment float4 dustFS(Grain g [[stage_in]], float2 xy [[point_coord]]) {
    float2 d=2.f*xy-1.f;
    float r2=dot(d,d);
    float a=mix(exp(-4.4f*r2),(.53f+.59f*gauss((r2-.7f)*6.f))*(1.f-smoothstep(.68f,1.f,r2)),g.blur);
    return float4(g.radiance*a,1);
}

struct Celluloid {
    float4 position [[position]];
    float2 uv;
    float3 normal;
    float3 view;
    float opacity;
};
inline float3 curve(float s,float t) {
    float k=t-3.6f;
    return float3(s,.41f*sin(1.01f*s-1.14f*k)+.126f*sin(1.63f*s+.71f*k)+.088f,
                  3.07f+.68f*cos(1.04f*s+.95f*k)+.61f*sin(.59f*s-1.44f*k));
}
vertex Celluloid stripVS(uint id [[vertex_id]], constant float &t [[buffer(0)]]) {
    float u=float(id/2)/800.f, v=float(id&1);
    float s=(u-.5f)*16.f;
    float3 center=curve(s,t);
    float3 tangent=normalize(curve(s+.001f,t)-curve(s-.001f,t));
    float twist=.56f*sin(s*1.09f-1.37f*t)+.042f;
    float3 across=normalize(cross(float3(0,sin(twist),-cos(twist)),tangent));
    float3 normal=normalize(cross(tangent,across));
    float3 pos=center+(v-.5f)*1.02f*across;
    float enter=smoothstep(2.04f,2.99f,t);
    float exit=smoothstep(4.32f,5.64f,t);
    pos.z+=2.6f*(1.f-enter)-.75f*exit;
    pos.y+=1.75f*(1.f-enter)-2.45f*exit;
    pos.xy=rotate2(pos.xy,-.28f+.415f*enter-.49f*exit);
    float slide=1.52f*(t-3.25f)+1.16f*exit;
    float visible=smoothstep(2.04f,2.56f,t)*(1.f-smoothstep(4.8f,5.58f,t));
    // Perspective-correct interpolation keeps each image attached to the moving film.
    return {float4(2.f*pos.x/aspect,2.f*pos.y,0,pos.z),
            float2((s+slide)/1.38f+.5f,v),normal,normalize(-pos),visible};
}
inline float roundedBox(float2 p, float2 halfSize, float r) {
    float2 d=abs(p)-halfSize+r;
    return length(max(d,0.f))+min(max(d.x,d.y),0.f)-r;
}
fragment float4 stripFS(Celluloid f [[stage_in]], constant float &t [[buffer(0)]],
                        texture2d<float> atlas [[texture(0)]]) {
    constexpr sampler smp(coord::normalized,address::clamp_to_edge,filter::linear);
    float2 uv=f.uv;
    float2 cell=float2(fract(uv.x),uv.y);
    float2 xy=cell-.5f;
    float edge=.5f-abs(xy.y);
    float aa=clamp(fwidth(uv.y),.001f,.04f);
    float d=roundedBox(xy*float2(1.38f,1),float2(.668f,.373f),.016f);
    float hole=roundedBox(float2((fract(uv.x*7.f)-.5f)*.197f,edge-.065f),float2(.051f,.031f),.009f);
    float glass=smoothstep(-aa,aa,-d);
    int idx=(int(floor(uv.x))+80)%8;
    float2 srcUV=clamp(xy/float2(.966f,.744f)+.5f,.003f,.997f);
    float2 tile=(float2(idx%4,idx/4)+srcUV)/float2(4,2);
    float3 still=powr(atlas.sample(smp,tile).rgb,float3(2.2f));
    float3 reflection=reflect(-normalize(f.view),normalize(f.normal));
    float roll=reflection.x+.31f*reflection.y;
    float glint=.9f*gauss(4.3f*(roll-.22f))+.8f*gauss((roll+.73f)*11.f);
    float flare=gauss((uv.x-2.27f*(t-3.55f)+.3f*uv.y)*4.8f);
    float fresnel=powr(saturate(1.f-abs(dot(normalize(f.normal),normalize(f.view)))),3.f);
    float border=gauss((edge-.012f)*198.f)+.64f*gauss((edge-.112f)*306.f);
    float3 stock=amber*(.15f+glint*.55f+.21f*flare)+float3(.046f,.012f,.008f);
    stock+=ivory*(border*(1.f+glint*1.95f+2.2f*flare)+.88f*gauss(hole*160.f)+.54f*gauss(d*177.f));
    stock+=azure*fresnel*.86f;
    float3 image=still*float3(1.3f,1.15f,1.07f)+.002f*amber;
    image+=amber*(.032f*glint+.042f*flare)+.07f*fresnel*azure;
    float3 color=mix(stock,image,glass);
    color+=amber*flare*(.13f+2.5f*gauss((edge-.09f)*7.f));
    float alpha=smoothstep(-aa,aa,hole)*smoothstep(0.f,aa,edge)*f.opacity;
    return float4(color,alpha);
}

inline float3 spark(float2 p,float width) {
    float r=length(p);
    return amber*(.11f*gauss(r*4.f)+.9f*gauss(r*18.f)+.86f*gauss(p.y*510.f)*gauss(p.x/width))
         + ivory*(3.2f*gauss(r*69.f)+6.f*gauss(r*217.f));
}

// The red channel is the large type, green carries the fine gilt engraving.
inline float3 letterpress(texture2d<float> lettering,float2 p,float t,float3 base) {
    constexpr sampler smp(coord::normalized,address::clamp_to_zero,filter::linear);
    float enter=smoothstep(5.14f,5.99f,t);
    float2 pos=p-float2(-.315f,.046f);
    float angle=(1.f-enter)*.49f;
    pos*=1.f/(.93f+.07f*enter+.012f*(t-6.f));
    pos/=max(.3f,cos(angle)+pos.x*sin(angle));
    float2 tex=(pos+float2(-.315f,.046f))*float2(1.f/aspect,-1.f)+.5f;
    float2 pixel=1.f/screen;
    float2 type=lettering.sample(smp,tex).rg;
    float shadow=0.f;
    for(int i=1;i<=5;++i)
        shadow=max(shadow,lettering.sample(smp,tex+float2(-.52f,-1.f)*float(i)*pixel).r);
    float bevel=lettering.sample(smp,tex+pixel*1.2f).r-lettering.sample(smp,tex-pixel*1.2f).r;
    float shine=gauss((pos.x+.82f-1.06f*(t-5.41f)+.3f*pos.y)*11.f);
    float3 ink=mix(float3(1.19f,.58f,.16f),float3(2.4f,2.14f,1.64f),smoothstep(-.088f,.081f,pos.y));
    ink*=1.f+.045f*sin(1210.f*pos.y);
    ink+=shine*ivory*2.f;
    float3 color=mix(base,float3(.235f,.094f,.025f),shadow);
    color=mix(color,ink*clamp(1.f+.75f*bevel,.15f,2.f),type.r);
    color=mix(color,amber*(1.39f+shine*1.8f),type.g);
    return mix(base,color,enter);
}

kernel void composeScene(texture2d<float,access::read> stage [[texture(0)]],
                         texture2d<float> lettering [[texture(1)]],
                         texture2d<float,access::write> hdr [[texture(2)]],
                         constant float &t [[buffer(0)]],uint2 gid [[thread_position_in_grid]]) {
    if(any(gid>=uint2(screen))) return;
    float2 p=(float2(gid)+.5f-screen*.5f)/float2(1080,-1080);
    float2 lamp=float2(.479f,.035f);
    float end=smoothstep(4.92f,5.75f,t);
    float reveal=smoothstep(7.76f,8.1f,t);
    float3 col=stage.read(gid).rgb;
    float3 sky=float3(.0013f,.0032f,.009f);
    sky+=azure*(.023f*gauss(length(p+float2(.45f,.19f))*2.2f)+.026f*gauss(length(p-lamp)*2.7f));
    sky+=amber*(.018f*gauss(length(p-float2(.5f,.22f))*3.61f));
    col+=sky*mix(1.f,.27f,smoothstep(2.1f,2.7f,t)*(1.f-end));
    float lead=smoothstep(.07f,2.76f,t);
    float2 star=float2(-.74f+1.46f*lead,.10f*sin(lead*5.8f)-.01f+.16f*lead);
    col+=spark(p-star,.32f)*(1.f-smoothstep(2.49f,3.f,t))*(.54f+gauss((t-2.49f)*8.f));
    col+=spark(p-float2(.39f,.185f),.49f)*1.7f*gauss((t-4.4f)*10.f);
    if(t>4.92f) {
        float radius=.265f+.016f*(1.f-end)+.008f*(t-6.f)+.026f*reveal;
        float2 q=(p-lamp)/radius;
        col*=1.f-.6f*end;
        col+=amber*end*.24f*gauss(length(q-float2(-.7f,.55f))*1.72f);
        col+=azure*end*.19f*gauss(length(q-float2(.7f,-.42f))*1.97f);
        float4 lens=projectorLens(q,t);
        col=mix(col,lens.rgb,lens.a*end);
        if(p.x<.3f && abs(p.y)<.34f && t<8.08f)
            col=mix(letterpress(lettering,p,t,col),col,smoothstep(7.81f,8.08f,t));
        col+=spark(p-lamp,.68f)*4.f*reveal;
        col+=float3(1.f,.8f,.56f)*smoothstep(7.92f,8.17f,t)*3.2f*gauss(length(p-lamp)*1.12f);
    }
    // Leave the persistent credit and 108px subtitle strip quiet even during the projection flash.
    col=mix(col,float3(.001f,.002f,.006f),1.f-smoothstep(-.359f,-.219f,p.y));
    hdr.write(float4(col,1),gid);
}

kernel void develop(texture2d<float,access::read> hdr [[texture(0)]],
                    texture2d<float,access::read> halo [[texture(1)]],
                    texture2d<float,access::write> output [[texture(2)]],
                    constant float &t [[buffer(0)]],uint2 gid [[thread_position_in_grid]]) {
    if(any(gid>=uint2(screen))) return;
    float2 q=(float2(gid)+.5f)/screen-.5f;
    float3 light=hdr.read(gid).rgb+mix(.295f,.082f,smoothstep(4.71f,5.53f,t))*halo.read(gid).rgb;
    light*=1.f-.83f*dot(q,q);
    float3 film=powr(saturate(1.f-exp(-light*1.23f)),float3(1.f/2.2f));
    float noise=hash1(gid.y*1920+gid.x+uint(t*30.f)*2073600u)-.5f;
    film=(film+noise*.014f)*(.11f+.89f*smoothstep(0.f,.55f,t));
    output.write(float4(film,1.f),gid);
}
