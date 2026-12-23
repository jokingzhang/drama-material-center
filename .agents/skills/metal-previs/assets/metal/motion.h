#pragma once
namespace motion {
// Integrated smoothstep velocity. Film time keeps advancing, including at a freeze.
// After recovery the world resumes at 1x without jumping to catch up.
inline float actionTime(float film, float enter, float hold, float release, float exit, float rate) {
    require(enter < hold && hold <= release && release < exit && rate >= 0 &&
            std::isfinite(rate), "Invalid speed ramp");
    auto integral = [film](float a, float b) {
        if (film <= a) return 0.f;
        if (film >= b) return film - .5f*(a+b);
        float u = (film-a)/(b-a);
        return (b-a)*u*u*u*(1.f-.5f*u);
    };
    if (film <= enter) return film;
    if (film >= exit) return film + (rate-1.f)*.5f*((exit-hold)+(release-enter));
    if (film >= hold && film <= release)
        return hold + (rate-1.f)*.5f*(hold-enter) + rate*(film-hold);
    return film + (rate-1.f)*(integral(enter,hold)-integral(release,exit));
}

struct RewindTime {
    float camera, world;  // seconds
    float turn;           // optional local rotation weight on top of the world pose
    bool frozen;
};

// Cue frames are absolute. Sample the original world trajectory (including particles)
// backward, then continue forward from target. No dependence on the previous frame.
inline RewindTime freezeRewind(int frame, int fps, int freeze, int turn, int rewind,
                               int end, int target = 0) {
    require(frame >= 0 && fps > 0 && 0 <= target && target < freeze &&
            freeze <= turn && turn < rewind && rewind < end, "Invalid freeze/rewind cues");
    double world = frame;
    if (frame >= end) world = target + (frame-end);
    else if (frame >= rewind) world = target + double(freeze-target)*(end-frame)/(end-rewind);
    else if (frame >= freeze) world = freeze;

    float u = 0;
    if (frame > turn && frame < end)
        u = frame < rewind ? float(frame-turn)/(rewind-turn) : float(end-frame)/(end-rewind);
    return {float(frame)/fps, float(world/fps), u*u*(3-2*u), frame >= freeze && frame <= rewind};
}
} // namespace motion
