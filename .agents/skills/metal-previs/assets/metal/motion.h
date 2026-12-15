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
} // namespace motion
