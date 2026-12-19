/* Original gated fuzz approximation; 44.1 kHz, stereo processing. */
#include <stdint.h>
#include "zoom_params.h"
#include "zvis.h"

#define MAGIC 0x50465332u
#define CEILING 0.94f

extern unsigned int _Fx_DLY_PissFactory_Info[];

typedef struct {
    float input_lp, env, gate, dc_in, dc_out;
} Channel;

typedef struct {
    unsigned magic, ui_ok;
    Channel ch[2];
    float phase, limit_gain;
} PissState;

ZOOM_ALWAYS_INLINE(limit_sample)
static inline float limit_sample(float x, float bound)
{
    if (!(x >= -bound)) return x < 0.0f ? -bound : 0.0f;
    return x > bound ? bound : x;
}

ZOOM_ALWAYS_INLINE(soft_clip)
static inline float soft_clip(float x)
{
    x = limit_sample(x, 1.0f);
    return x * (1.5f - 0.5f * x * x);
}

ZOOM_ALWAYS_INLINE(recip_pos)
static inline float recip_pos(float x)
{
    union { float f; uint32_t u; } bits;
    float y;
    bits.f = x;
    bits.u = 0x7EF311C3u - bits.u;
    y = bits.f;
    y *= 2.0f - x * y;
    y *= 2.0f - x * y;
    return y * (2.0f - x * y);
}

ZOOM_ALWAYS_INLINE(fuzz_channel)
static inline float fuzz_channel(Channel *s, float input, float threshold,
                                 float gain, float comp, float osc, float bass)
{
    float mag, target, shaped, out;
    input = limit_sample(input, 4.0f);
    s->input_lp += 0.008f * (input - s->input_lp);
    mag = input < 0.0f ? -input : input;
    s->env += (mag > s->env ? 0.20f : 0.0015f) * (mag - s->env);
    target = s->env > threshold ? 1.0f : 0.0f;
    s->gate += (target > s->gate ? 0.20f : 0.035f) * (target - s->gate);
    shaped = soft_clip((input + bass * s->input_lp + osc + 0.035f * comp) * gain);
    shaped = soft_clip(shaped * (1.0f + 2.0f * comp)) * s->gate;
    out = shaped - s->dc_in + 0.995f * s->dc_out;
    s->dc_in = shaped;
    s->dc_out = out;
    return out;
}

#pragma CODE_SECTION(Fx_DLY_PissFactory, ".audio")
void Fx_DLY_PissFactory(uintptr_t *ctx)
{
    float *params = (float *)ctx[1], *fx = (float *)ctx[5];
    uintptr_t *desc = (uintptr_t *)ctx[3];
    unsigned *magic_src = (unsigned *)ctx[12];
    unsigned *magic_dst = *(unsigned **)ctx[11];
    uintptr_t base, end;
    PissState *s;
    float gate, comp, drive, stab, level, dry, piss, threshold, gain, bass, depth, step;
    unsigned voice, mono, i, channel;
    *magic_dst = *magic_src;
    if (!desc) return;
    base = desc[0]; end = desc[1];
    if (!base || end <= base) return;
    base += (8u - (base & 7u)) & 7u;
    if (base > end || end - base < sizeof(PissState)) return;
    s = (PissState *)base;
    if (s->magic != MAGIC) {
        s->magic = MAGIC;
        for (channel = 0; channel < 2; ++channel) {
            s->ch[channel].input_lp = 0.0f;
            s->ch[channel].env = 0.0f;
            s->ch[channel].gate = 0.0f;
            s->ch[channel].dc_in = 0.0f;
            s->ch[channel].dc_out = 0.0f;
        }
        s->phase = 0.0f;
        s->limit_gain = 1.0f;
        s->ui_ok = _Fx_DLY_PissFactory_Info[3] == 128u &&
                   _Fx_DLY_PissFactory_Info[4] == 64u && zv_fw_ok();
    }
    zv_hide_knob_boxes_if_ok(s->ui_ok, _Fx_DLY_PissFactory_Info);
    if (params[0] < 0.5f) return;

    gate = zoom_param_norm01(params[5], 0.2f);
    comp = zoom_param_norm01(params[6], 0.5f);
    drive = zoom_param_norm01(params[7], 0.65f);
    stab = zoom_param_norm01(params[8], 1.0f);
    voice = (unsigned)(int)(zoom_param_norm01(params[9], 0.0f) * 100.0f + 0.5f);
    if (voice > 4u) voice = 0u;
    level = zoom_param_norm01(params[10], 0.3f);
    level = 2.0f * level * level;
    dry = zoom_param_norm01(params[11], 0.0f);
    piss = zoom_param_norm01(params[12], 1.0f);
    mono = zoom_param_norm01(params[13], 0.0f) >= 0.005f;
    threshold = gate < 0.01f ? 0.0f : 0.001f + 0.20f * gate * gate;
    gain = 2.0f + 38.0f * drive * drive;
    bass = voice == 1u ? 0.65f : (voice == 4u ? 1.15f : -0.80f);
    depth = stab < 0.55f ? (0.55f - stab) * 0.16f : 0.0f;
    step = voice == 1u ? 0.0012f + stab * 0.005f :
           voice == 4u ? 0.0007f + stab * 0.0025f :
                         0.0040f + stab * 0.022f;
    if (voice == 2u) {
        gain *= 0.68f;
        comp *= 0.70f;
    } else if (voice == 3u) {
        gain *= 1.35f;
    }

    for (i = 0; i < 8u; ++i) {
        float tri, osc, left, right, peak, required;
        s->phase += step;
        if (s->phase >= 1.0f) s->phase -= 1.0f;
        tri = s->phase < 0.5f ? 4.0f * s->phase - 1.0f :
                               3.0f - 4.0f * s->phase;
        osc = tri * depth;
        /* With Gate at zero, low Stab is allowed to self-oscillate in silence. */
        if (threshold == 0.0f && depth > 0.0f) {
            s->ch[0].gate = 1.0f;
            s->ch[1].gate = 1.0f;
        }
        left = fuzz_channel(&s->ch[0], fx[i], threshold, gain, comp, osc, bass)
               * level * piss + limit_sample(fx[i], 4.0f) * dry;
        right = fuzz_channel(&s->ch[1], fx[i + 8u], threshold, gain, comp, osc, bass)
                * level * piss + limit_sample(fx[i + 8u], 4.0f) * dry;
        if (mono) {
            left = 0.5f * (left + right);
            right = left;
        }
        peak = left < 0.0f ? -left : left;
        required = right < 0.0f ? -right : right;
        if (required > peak) peak = required;
        if (peak > CEILING) {
            required = CEILING * recip_pos(peak);
            if (required < s->limit_gain) s->limit_gain = required;
        } else {
            s->limit_gain += 0.002f * (1.0f - s->limit_gain);
        }
        fx[i] = limit_sample(left * s->limit_gain, CEILING);
        fx[i + 8u] = limit_sample(right * s->limit_gain, CEILING);
    }
}

int ZDL_GetLabel_4(unsigned value, char *out)
{
    const char *label = value == 1u ? "Fat" :
                        value == 2u ? "Rev" :
                        value == 3u ? "Sil" :
                        value == 4u ? "FatLo" : "Norm";
    unsigned i;
    for (i = 0; label[i]; ++i) out[i] = label[i];
    out[i] = 0;
    return (int)i;
}

int ZDL_GetLabel_8(unsigned value, char *out)
{
    const char *label = value ? "Mono" : "Stereo";
    unsigned i;
    for (i = 0; label[i]; ++i) out[i] = label[i];
    out[i] = 0;
    return (int)i;
}
