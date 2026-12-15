#pragma once
// Optional CPU helpers. Include from scene.h, after render.mm defines V and Params.
namespace motion {

// Metres between two finite capsule axes minus their radii. Zero means contact.
// Coincident endpoints describe a sphere. This measures one instant only.
inline float capsuleGap(V a, V b, float ra, V c, V d, float rb) {
    require(finite3(a) && finite3(b) && finite3(c) && finite3(d) &&
            std::isfinite(ra) && std::isfinite(rb) && ra >= 0 && rb >= 0,
            "Expected finite capsule endpoints and nonnegative radii");
    using D = simd_double3;
    auto lift = [](V p) { return D{p.x, p.y, p.z}; };
    D u = lift(b)-lift(a), v = lift(d)-lift(c), w = lift(c)-lift(a);
    auto edge = [](D p, D axis) {
        double l2 = simd_length_squared(axis);
        double s = l2 > 0 ? std::clamp(simd_dot(p, axis)/l2, 0., 1.) : 0.;
        return simd_length_squared(p-axis*s);
    };
    // Boundary minima cover parallel axes, endpoints and collapsed segments.
    double best = std::min({edge(w,u), edge(w+v,u), edge(-w,v), edge(u-w,v)});
    D normal = simd_cross(u,v);
    double n2 = simd_length_squared(normal);
    if (n2 > 0) {
        // Also test the interior minimum. The cross product avoids subtracting
        // two nearly equal squared dot products for a shallow crossing.
        double s = simd_dot(simd_cross(w,v),normal)/n2;
        double t = simd_dot(simd_cross(w,u),normal)/n2;
        if (s >= 0 && s <= 1 && t >= 0 && t <= 1)
            best = std::min(best, simd_length_squared(u*s-v*t-w));
    }
    return float(std::sqrt(best)-ra-rb);
}

struct Projection {
    float u, v;       // Unclamped, top left (0,0), bottom right (1,1). NaN behind the eye.
    float depth;      // Signed metres along camera forward.
    bool inFront;     // Positive depth, including points closer than the near plane.
    bool inFrame;     // Frustum only. Ignores occlusion, materials and ground clipping.
};

inline Projection projectPoint(const Params &cam, V world) {
    require(finite3(world) && std::isfinite(cam.lens.x) && std::isfinite(cam.lens.y) &&
            cam.lens.x > 0 && cam.lens.y > 0, "Invalid projection input");
    // Match stage.metal model(), including reflected geometry and Metal depth [0,w].
    if (cam.mirrored) world.y = -world.y;
    V p = world-cam.eye;
    float z = dot3(p,cam.forward);
    if (!(z > 0)) return {NAN, NAN, z, false, false};
    float x = dot3(p,cam.right)/cam.lens.y/cam.lens.x;
    float y = dot3(p,cam.high)/cam.lens.x;
    float clipZ = z*1.00005f-.025f;
    bool inside = std::abs(x)<=z && std::abs(y)<=z && clipZ>=0 && clipZ<=z;
    return {.5f*(1+x/z), .5f*(1-y/z), z, true, inside};
}

} // namespace motion
