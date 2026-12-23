#pragma once
// Metres, Y up, local +Z forward. Wrapped seams, open ends.
template<class Point>
void shell(int sides, int rings, V4 m, Point point) {
    const int count = sides*(rings+1);
    vector<V> p(count), n(count);
    auto at = [&](int x, int y) { return (x+sides)%sides + clamp(y,0,rings)*sides; };
    for (int y=0; y<=rings; ++y)
        for (int x=0; x<sides; ++x)
            p[at(x,y)] = point(tau*x/sides, float(y)/rings);
    for (int y=0; y<=rings; ++y) {
        for (int x=0; x<sides; ++x) {
            V a = p[at(x+1,y)]-p[at(x-1,y)], b = p[at(x,y+1)]-p[at(x,y-1)];
            n[at(x,y)] = norm3(cross3(b,a));
        }
    }
    auto face = [&](int a, int b, int c) { tri(p[a],p[b],p[c],n[a],n[b],n[c],m); };
    for (int y=0; y<rings; ++y) {
        for (int x=0; x<sides; ++x) {
            int a=at(x,y), b=at(x+1,y);
            face(a,a+sides,b);
            face(b,a+sides,b+sides);
        }
    }
}

void oval(V center, V radius, V4 m, float yaw=0, int sides=32) {
    shell(sides, sides/2, m, [&](float a, float t) {
        float v = (t-.5f)*(PIv-.0001f);
        return center+turn(radius*vec(cosf(a)*cosf(v),sinf(v),sinf(a)*cosf(v)),yaw);
    });
}

// Bevelled box with an orthonormal local frame. All extents are half sizes.
void block(V center, V half, float radius, V4 m, V x=X, V y=up, V z=Z) {
    radius = min(radius,simd_reduce_min(half));
    if (radius<=0) return;
    const int steps=7;
    V axes[]={x,y,z};
    for(int axis=0; axis<3; ++axis) for (float sign : {-1.f,1.f}) {
        V p[steps+1][steps+1], n[steps+1][steps+1];
        int a=(axis+1)%3, b=(axis+2)%3;
        auto edge=[&](int j, int k) {
            float inset=radius*min(j,steps-j)/float(steps/2);
            return (j<=steps/2?-1.f:1.f)*(half[k]-inset);
        };
        for(int i=0; i<=steps; ++i) for(int j=0; j<=steps; ++j) {
            V q={}; q[axis]=sign*half[axis]; q[a]=edge(i,a); q[b]=edge(j,b);
            V base=simd_clamp(q,-half+radius,half-radius), dir=norm3(q-base);
            q=base+dir*radius;
            p[i][j]=center+axes[0]*q.x+axes[1]*q.y+axes[2]*q.z;
            n[i][j]=axes[0]*dir.x+axes[1]*dir.y+axes[2]*dir.z;
        }
        for(int i=0; i<steps; ++i) for(int j=0; j<steps; ++j) {
            tri(p[i][j],p[i+1][j],p[i][j+1],n[i][j],n[i+1][j],n[i][j+1],m);
            tri(p[i+1][j+1],p[i][j+1],p[i+1][j],n[i+1][j+1],n[i][j+1],n[i+1][j],m);
        }
    }
}

void linkBlock(V a, V b, float radius, V4 m) {
    V axis=norm3(b-a);
    V right=norm3(cross3(axis, fabsf(axis.z)<.93f ? Z : X));
    block((a+b)*.5f,vec(radius,simd_length(b-a)*.5f+.45f*radius,radius),
          .61f*radius,m,right,axis,cross3(right,axis));
}

// The pole selects the elbow side. Return the reachable wrist for prop attachment.
V arm(V shoulder, V desired, V pole, float upper, float lower, V4 sleeve, V4 trim) {
    V ray=desired-shoulder, dir=norm3(ray);
    float d=clamp(simd_length(ray),fabsf(upper-lower)+.001f,upper+lower-.001f);
    V bend=norm3(pole-dir*dot3(pole,dir));
    require(simd_length(bend)>.99f && simd_length(dir)>.99f,"Invalid arm target or pole");
    float along=(d*d+upper*upper-lower*lower)/(2*d);
    V elbow=shoulder+along*dir+sqrtf(max(0.f,upper*upper-along*along))*bend;
    V wrist=shoulder+dir*d;
    linkBlock(shoulder,elbow,.075f,sleeve);
    linkBlock(elbow,wrist,.064f,sleeve);
    linkBlock(mixx(elbow,wrist,.81f),mixx(elbow,wrist,.84f),.065f,trim);
    return wrist;
}

V palmBlock(V wrist, V forward, V normal, float closed, V4 color) {
    V z=norm3(forward), x=norm3(cross3(normal,z)), y=cross3(z,x);
    require(simd_length(x)>.99f,"Palm normal and direction must differ");
    float q=sat(closed);
    V half=vec(.07f,.036f+.029f*q,.102f-.038f*q);
    V p=wrist+z*(half.z-.009f)+y*(.02f*q);
    block(p,half,.025f+.024f*q,color,x,y,z);
    return p+y*half.y;
}

// L2 only. Attach to arm()'s reachable wrist. thumbSide points towards the actor's thumb.
V pointingHand(V wrist, V direction, V thumbSide, float extension, V4 color) {
    V z=norm3(direction), y=norm3(cross3(z,thumbSide)), x=cross3(y,z);
    require(simd_length(x)>.99f,"Choose distinct pointing and thumb directions");
    V palm=wrist+.048f*z;
    block(palm,vec(.048f,.035f,.054f),.021f,color,x,y,z);
    V joint=palm+.027f*x+.033f*z, tip=joint+z*(.016f+.085f*sat(extension));
    linkBlock(joint,tip,.012f,color);
    oval(tip,vec(.012f,.012f,.012f),color,0,12);
    return tip;
}
