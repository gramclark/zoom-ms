/* Original stereo vinyl-style compressor; 44.1 kHz. */
#include <stdint.h>
#include "zoom_params.h"
#include "vinyl.h"

#define MAGIC 0x56434f31u
#define CEILING 0.95f

typedef struct {
    unsigned magic;
    float env, gain, limiter;
    float in_gain, comp, wow, lofi, out_gain, mix;
    VinylChannel ch[2];
    VinylClock clock;
} VulfState;

ZOOM_ALWAYS_INLINE(vulf_recip)
static inline float vulf_recip(float x)
{
    union { float f; uint32_t u; } v;
    float y;
    v.f = x;
    v.u = 0x7EF311C3u - v.u;
    y = v.f;
    y *= 2.0f - x * y;
    y *= 2.0f - x * y;
    return y * (2.0f - x * y);
}

ZOOM_ALWAYS_INLINE(vulf_bound)
static inline float vulf_bound(float x, float bound)
{
    if (!(x >= -bound)) return x < 0.0f ? -bound : 0.0f;
    return x > bound ? bound : x;
}

#pragma CODE_SECTION(Fx_DLY_Vulf, ".audio")
void Fx_DLY_Vulf(uintptr_t *ctx)
{
    float *p = (float *)ctx[1], *fx = (float *)ctx[5];
    uintptr_t *desc = (uintptr_t *)ctx[3], base, end;
    unsigned *src = (unsigned *)ctx[12], *dst = *(unsigned **)ctx[11];
    VulfState *s;
    float in_gain, comp, wow, lofi, out_gain, mix;
    unsigned i;
    *dst = *src;
    if (p[0] < 0.5f || !desc) return;
    base = desc[0]; end = desc[1];
    if (!base || end <= base) return;
    base += (8u - (base & 7u)) & 7u;
    if (base > end || end - base < sizeof(VulfState)) return;
    s = (VulfState *)base;
    in_gain = 2.0f * zoom_param_norm01(p[5], 0.5f);
    comp = zoom_param_norm01(p[6], 0.5f);
    wow = zoom_param_norm01(p[7], 0.15f);
    lofi = zoom_param_norm01(p[8], 0.5f);
    out_gain = 2.0f * zoom_param_norm01(p[9], 0.5f);
    mix = zoom_param_norm01(p[10], 1.0f);
    if (s->magic != MAGIC) {
        s->magic = MAGIC;
        s->env = 0.0f; s->gain = 1.0f; s->limiter = 1.0f;
        s->in_gain = in_gain; s->comp = comp; s->wow = wow;
        s->lofi = lofi; s->out_gain = out_gain; s->mix = mix;
        vinyl_init_channel(&s->ch[0]); vinyl_init_channel(&s->ch[1]);
        vinyl_init_clock(&s->clock);
    }
    for (i = 0; i < 8u; ++i) {
        float left, right, level, target, delay, noise, wet_l, wet_r, peak;
        s->in_gain += 0.002f * (in_gain - s->in_gain);
        s->comp += 0.002f * (comp - s->comp);
        s->wow += 0.002f * (wow - s->wow);
        s->lofi += 0.002f * (lofi - s->lofi);
        s->out_gain += 0.002f * (out_gain - s->out_gain);
        s->mix += 0.002f * (mix - s->mix);
        left = vulf_bound(fx[i], 4.0f) * s->in_gain;
        right = vulf_bound(fx[i + 8u], 4.0f) * s->in_gain;
        level = left < 0.0f ? -left : left;
        peak = right < 0.0f ? -right : right;
        if (peak > level) level = peak;
        s->env += (level > s->env ? 0.0045f : 0.00018f) * (level - s->env);
        target = vulf_recip(1.0f + (1.0f + 6.0f * s->comp) * s->env);
        s->gain += (target < s->gain ? 0.002f : 0.0003f) * (target - s->gain);
        delay = vinyl_advance(&s->clock, s->wow);
        noise = vinyl_noise(&s->clock);
        wet_l = vinyl_sample(&s->ch[0], s->clock.pos, left * s->gain, delay, s->lofi, noise);
        wet_r = vinyl_sample(&s->ch[1], s->clock.pos, right * s->gain, delay, s->lofi, -noise);
        vinyl_tick(&s->clock);
        left = (left + s->mix * (wet_l - left)) * s->out_gain;
        right = (right + s->mix * (wet_r - right)) * s->out_gain;
        peak = left < 0.0f ? -left : left;
        level = right < 0.0f ? -right : right;
        if (level > peak) peak = level;
        if (peak > CEILING) {
            target = CEILING * vulf_recip(peak);
            if (target < s->limiter) s->limiter = target;
        } else {
            s->limiter += 0.00045f * (1.0f - s->limiter);
        }
        fx[i] = vulf_bound(left * s->limiter, CEILING);
        fx[i + 8u] = vulf_bound(right * s->limiter, CEILING);
    }
}
