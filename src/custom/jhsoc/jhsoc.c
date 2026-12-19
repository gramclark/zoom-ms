/* Original Hyperion-inspired stereo fuzz approximation at 44.1 kHz. */
#include <stdint.h>
#include "zoom_params.h"

#define MAGIC 0x4A484F31u
#define CEILING 0.94f

typedef struct {
    float input_lp, env, gate, tone_lp, dc_in, dc_out;
} Channel;

typedef struct {
    unsigned magic;
    Channel ch[2];
} JhsState;

ZOOM_ALWAYS_INLINE(bound)
static inline float bound(float x, float limit)
{
    if (!(x >= -limit)) return x < 0.0f ? -limit : 0.0f;
    return x > limit ? limit : x;
}

ZOOM_ALWAYS_INLINE(clip)
static inline float clip(float x)
{
    x = bound(x, 1.0f);
    return x * (1.5f - 0.5f * x * x);
}

ZOOM_ALWAYS_INLINE(process)
static inline float process(Channel *s, float in, float ctrl, float tone, float level)
{
    float mag, target, high, shaped, out;
    in = bound(in, 4.0f);
    s->input_lp += 0.0064f * (in - s->input_lp);
    high = in - s->input_lp;
    mag = high < 0.0f ? -high : high;
    s->env += (mag > s->env ? 0.12f : 0.0007f) * (mag - s->env);
    target = s->env > 0.0025f ? 1.0f : 0.0f;
    s->gate += (target > s->gate ? 0.08f : 0.003f) * (target - s->gate);
    shaped = clip(high * (4.0f + 36.0f * ctrl * ctrl));
    shaped = clip(shaped * (1.4f + 1.6f * ctrl));
    s->tone_lp += (0.035f + 0.36f * tone) * (shaped - s->tone_lp);
    shaped = (s->tone_lp + (shaped - s->tone_lp) * (0.1f + 0.45f * ctrl))
             * s->gate;
    out = shaped - s->dc_in + 0.995f * s->dc_out;
    s->dc_in = shaped;
    s->dc_out = out;
    return bound(out * level, CEILING);
}

#pragma CODE_SECTION(Fx_DRV_JHSOC, ".audio")
void Fx_DRV_JHSOC(uintptr_t *ctx)
{
    float *params = (float *)ctx[1], *fx = (float *)ctx[5];
    uintptr_t *desc = (uintptr_t *)ctx[3];
    unsigned *magic_src = (unsigned *)ctx[12];
    unsigned *magic_dst = *(unsigned **)ctx[11];
    uintptr_t base, end;
    JhsState *s;
    float ctrl, tone, level, mix;
    unsigned i, channel;
    *magic_dst = *magic_src;
    if (!desc) return;
    base = desc[0]; end = desc[1];
    if (!base || end <= base) return;
    base += (8u - (base & 7u)) & 7u;
    if (base > end || end - base < sizeof(JhsState)) return;
    s = (JhsState *)base;
    if (s->magic != MAGIC) {
        s->magic = MAGIC;
        for (channel = 0; channel < 2; ++channel) {
            s->ch[channel].input_lp = 0.0f;
            s->ch[channel].env = 0.0f;
            s->ch[channel].gate = 0.0f;
            s->ch[channel].tone_lp = 0.0f;
            s->ch[channel].dc_in = 0.0f;
            s->ch[channel].dc_out = 0.0f;
        }
    }
    if (params[0] < 0.5f) return;
    ctrl = zoom_param_norm01(params[5], 0.5f);
    tone = zoom_param_norm01(params[6], 0.5f);
    level = zoom_param_norm01(params[7], 0.3f);
    level = 2.0f * level * level;
    mix = zoom_param_norm01(params[8], 1.0f);
    for (i = 0; i < 8u; ++i) {
        float left = fx[i], right = fx[i + 8u];
        float wet_l = process(&s->ch[0], left, ctrl, tone, level);
        float wet_r = process(&s->ch[1], right, ctrl, tone, level);
        fx[i] = bound((1.0f - mix) * bound(left, CEILING) + mix * wet_l, CEILING);
        fx[i + 8u] = bound((1.0f - mix) * bound(right, CEILING) + mix * wet_r, CEILING);
    }
}
