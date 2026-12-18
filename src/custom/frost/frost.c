/* Frost: latch, moment, and auto capture with glide morphing. */
#include <stdint.h>
#include "zvis.h"
#include "frost_art.h"

extern unsigned int _Fx_DLY_Frost_Info[];

#define MAGIC 0x50494643u
#define FXID 470u
#define SR 44100.0f
#define RING_LEN 16384u
#define RING_MASK (RING_LEN - 1u)
#define OUTPUT_CEILING 0.95f

typedef struct {
    unsigned magic, frozen, capture_len, capture_pos, ring_pos;
    unsigned manual_switch, auto_armed;
    float sustain_gain, filtered, ring_env, limit_gain, draw_level;
    float gliss_morph, gliss_from, gliss_to;
    float ring[RING_LEN];
    ZvState z;
} FrostState;

ZV_INLINE(recip_approx_pos)
static inline float recip_approx_pos(float x)
{
    union { float f; uint32_t u; } conv;
    conv.f = x;
    conv.u = 0x7EF311C3u - conv.u;
    {
        float y = conv.f;
        y = y * (2.0f - x * y);
        y = y * (2.0f - x * y);
        return y * (2.0f - x * y);
    }
}

ZV_INLINE(clamp01)
static inline float clamp01(float x)
{
    if (!(x > 0.0f)) return 0.0f;
    return x > 1.0f ? 1.0f : x;
}

ZV_INLINE(level_from_knob)
static inline float level_from_knob(float raw)
{
    return 2.0f * zoom_param_norm01(raw, 0.5f);
}

ZV_INLINE(time_coeff)
static inline float time_coeff(float seconds)
{
    return recip_approx_pos(1.0f + SR * seconds);
}

ZV_INLINE(mode_label)
static inline int mode_label(unsigned value, char *out)
{
    const char *label = value == 0u ? "Latch" :
                        value == 1u ? "Mmnt" : "Auto";
    unsigned i;
    for (i = 0u; i < 5u && label[i]; ++i) out[i] = label[i];
    out[i] = 0;
    return (int)i;
}

ZV_INLINE(toggle_label)
static inline int toggle_label(unsigned value, char *out)
{
    const char *label = value ? "Atk" : "Dcy";
    unsigned i;
    for (i = 0u; i < 4u && label[i]; ++i) out[i] = label[i];
    out[i] = 0;
    return (int)i;
}

ZV_INLINE(frost_label)
static inline int frost_label(unsigned value, char *out)
{
    const char *label = value ? "On" : "Off";
    out[0] = label[0]; out[1] = label[1]; out[2] = 0;
    return 2;
}

ZV_INLINE(draw_frost)
static inline void draw_frost(FrostState *st)
{
    int i, bars, x;
    zv_copy(&st->z, FROST_BG);
    bars = (int)(st->draw_level * 40.0f + 0.5f);
    if (bars > 40) bars = 40;
    for (i = 0; i < bars; ++i) {
        x = 44 + i * 2;
        zv_fill(&st->z, x, 52 - (i / 2), x, 58, 1);
    }
    if (st->frozen) {
        for (i = 0; i < 4; ++i)
            zv_fill(&st->z, 20 + i * 22, 24, 34 + i * 22, 38, 1);
    } else {
        zv_fill(&st->z, 20, 38, 108, 40, 1);
    }
    zv_submit(&st->z);
}

#pragma CODE_SECTION(Fx_DLY_Frost, ".audio")
void Fx_DLY_Frost(uintptr_t *ctx)
{
    float *params = (float *)ctx[1];
    float *fx = (float *)ctx[5];
    uintptr_t *desc = (uintptr_t *)ctx[3];
    unsigned int *magic_src = (unsigned int *)ctx[12];
    unsigned int *magic_dst = *(unsigned int **)ctx[11];
    unsigned int *info = _Fx_DLY_Frost_Info;
    uintptr_t base, end;
    FrostState *st;
    float dry_level, effect_level, speed, gliss, sens, attack_coeff, release_coeff;
    float gliss_coeff, input, peak, filtered_target, capture_fade;
    unsigned i, manual, mode, ad_mode, capture_len;
    int visible;

    *magic_dst = *magic_src;
    if (!desc) return;
    base = desc[0];
    end = desc[1];
    if (!base || end <= base) return;
    base += (8u - (base & 7u)) & 7u;
    if (end - base < sizeof(FrostState)) return;
    st = (FrostState *)base;
    if (st->magic != MAGIC) {
        st->magic = MAGIC;
        st->frozen = 0u;
        st->capture_len = RING_LEN;
        st->capture_pos = 0u;
        st->ring_pos = 0u;
        st->manual_switch = 0u;
        st->auto_armed = 1u;
        st->sustain_gain = 0.0f;
        st->filtered = 0.0f;
        st->ring_env = 0.0f;
        st->limit_gain = 1.0f;
        st->draw_level = 0.0f;
        st->gliss_morph = 1.0f;
        st->gliss_from = 0.0f;
        st->gliss_to = 0.0f;
        for (i = 0u; i < RING_LEN; ++i) st->ring[i] = 0.0f;
        zv_init(&st->z, FXID, info);
    }

    visible = zv_visible(&st->z, ctx);
    zv_service(&st->z, info, visible);
    zv_hide_knob_boxes(&st->z, info);
    if (params[0] < 0.5f) return;

    dry_level = level_from_knob(params[5]);
    effect_level = level_from_knob(params[6]);
    mode = (unsigned)(int)(clamp01(zoom_param_norm01(params[7], 0.0f)) * 2.0f + 0.5f);
    if (mode > 2u) mode = 2u;
    speed = zoom_param_norm01(params[8], 0.50f);
    gliss = zoom_param_norm01(params[9], 0.0f);
    ad_mode = zoom_param_norm01(params[10], 0.0f) >= 0.5f ? 1u : 0u;
    manual = zoom_param_norm01(params[11], 0.0f) >= 0.5f ? 1u : 0u;
    sens = zoom_param_norm01(params[12], 0.0f);
    capture_len = 1024u + (unsigned)(int)(zoom_param_norm01(params[13], 0.50f) *
                                      (float)(RING_LEN - 1024u));
    if (capture_len > RING_LEN) capture_len = RING_LEN;

    capture_fade = 0.005f + speed * 0.495f;
    attack_coeff = time_coeff(capture_fade);
    release_coeff = time_coeff(0.05f + speed * 1.45f);
    gliss_coeff = gliss <= 0.001f ? 1.0f :
                  time_coeff(0.02f + gliss * gliss * 2.0f);

    if (manual != st->manual_switch) {
        st->manual_switch = manual;
        if (manual) {
            unsigned was_frozen = st->frozen;
            if (!st->frozen) {
                st->gliss_from = (float)st->capture_pos;
            } else {
                st->gliss_from = st->gliss_to;
            }
            st->gliss_to = (float)((st->ring_pos - capture_len) & RING_MASK);
            st->capture_len = capture_len;
            st->capture_pos = (unsigned)(int)st->gliss_to;
            if (was_frozen && mode == 0u && gliss <= 0.001f) {
                st->gliss_morph = speed;
            } else {
                st->gliss_morph = gliss <= 0.001f ? 1.0f : 0.0f;
            }
            st->frozen = 1u;
            st->sustain_gain = 0.0f;
            st->auto_armed = 1u;
        } else if (mode == 1u) {
            st->frozen = 0u;
        }
    }

    for (i = 0u; i < 8u; ++i) {
        float left = fx[i], right = fx[i + 8u];
        float mono = 0.5f * (left + right);
        float abs_mono = mono < 0.0f ? -mono : mono;
        float wet, target, sample, from_sample, to_sample;

        st->ring_env += (abs_mono > st->ring_env ? 0.35f : 0.002f) *
                        (abs_mono - st->ring_env);
        st->ring[st->ring_pos] = mono;
        st->ring_pos = (st->ring_pos + 1u) & RING_MASK;

        if (mode == 2u && sens >= 0.05f && manual == 0u) {
            float threshold = 0.08f + (1.0f - sens) * 0.72f;
            if (st->auto_armed && st->ring_env > threshold) {
                st->gliss_from = st->gliss_to;
                st->gliss_to = (float)((st->ring_pos - capture_len) & RING_MASK);
                st->capture_len = capture_len;
                st->capture_pos = (unsigned)(int)st->gliss_to;
                st->gliss_morph = gliss <= 0.001f ? 1.0f : 0.0f;
                st->frozen = 1u;
                st->sustain_gain = 0.0f;
                st->auto_armed = 0u;
            }
            if (st->ring_env < threshold * 0.35f) st->auto_armed = 1u;
        }

        if (st->frozen) {
            unsigned pos;
            if (gliss <= 0.001f && st->gliss_morph >= 1.0f) {
                sample = st->ring[(unsigned)(int)st->gliss_to & RING_MASK];
            } else if (gliss <= 0.001f) {
                pos = (unsigned)(int)st->gliss_from & RING_MASK;
                from_sample = st->ring[pos];
                pos = (unsigned)(int)st->gliss_to & RING_MASK;
                to_sample = st->ring[pos];
                sample = to_sample + st->gliss_morph * (from_sample - to_sample);
            } else {
                st->gliss_morph += gliss_coeff * (1.0f - st->gliss_morph);
                pos = (unsigned)(int)st->gliss_from & RING_MASK;
                from_sample = st->ring[pos];
                pos = (unsigned)(int)st->gliss_to & RING_MASK;
                to_sample = st->ring[pos];
                sample = from_sample + st->gliss_morph * (to_sample - from_sample);
            }

            target = 1.0f;
            if (mode == 1u) {
                st->sustain_gain += (manual ? attack_coeff : release_coeff) *
                                    (manual ? target - st->sustain_gain :
                                              0.0f - st->sustain_gain);
            } else if (mode == 2u) {
                if (ad_mode) {
                    st->sustain_gain += attack_coeff *
                                        (target - st->sustain_gain);
                } else {
                    st->sustain_gain += release_coeff *
                                        (target - st->sustain_gain);
                }
            } else {
                st->sustain_gain += attack_coeff *
                                    (target - st->sustain_gain);
            }
            wet = sample * st->sustain_gain;

            filtered_target = wet;
            st->filtered += gliss_coeff * (filtered_target - st->filtered);
            wet = st->filtered;
        } else {
            wet = 0.0f;
            st->sustain_gain += release_coeff * (0.0f - st->sustain_gain);
        }

        fx[i] = left * dry_level + wet * effect_level;
        fx[i + 8u] = right * dry_level + wet * effect_level;

        peak = fx[i] < 0.0f ? -fx[i] : fx[i];
        {
            float right_peak = fx[i + 8u] < 0.0f ? -fx[i + 8u] : fx[i + 8u];
            if (right_peak > peak) peak = right_peak;
        }
        if (peak > OUTPUT_CEILING) {
            float required = OUTPUT_CEILING * recip_approx_pos(peak);
            if (required < st->limit_gain) st->limit_gain = required;
        } else {
            st->limit_gain += 0.0045f * (1.0f - st->limit_gain);
        }
        fx[i] *= st->limit_gain;
        fx[i + 8u] *= st->limit_gain;
    }

    st->draw_level = st->frozen ? 1.0f : st->ring_env;
    if (!visible) return;
    if (st->z.phase != ZV_IDLE || st->z.since < ZV_GAP) return;
    draw_frost(st);
}

int ZDL_GetLabel_2(unsigned int value, char *out)
{
    return mode_label(value, out);
}

int ZDL_GetLabel_5(unsigned int value, char *out)
{
    return toggle_label(value, out);
}

int ZDL_GetLabel_6(unsigned int value, char *out)
{
    return frost_label(value, out);
}
