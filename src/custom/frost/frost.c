/* Frost: latch, moment, and auto capture with glide morphing. */
#include <stdint.h>
#include "zvis.h"
#include "frost_art.h"

extern unsigned int _Fx_DLY_Frost_Info[];

#define MAGIC 0x50494644u
#define FXID 470u
#define SR 44100.0f
#define RING_LEN 16384u
#define RING_MASK (RING_LEN - 1u)
#define NO_RING 3u
#define OUTPUT_CEILING 0.95f

typedef struct {
    unsigned start, length, pos;
} FrostCapture;

typedef struct {
    unsigned magic, frozen, live_ring, live_pos, live_count;
    unsigned held_ring, old_ring, manual_switch, auto_armed, switch_on;
    FrostCapture capture[3];
    float sustain_gain, filtered, ring_env, limit_gain, draw_level;
    float gliss_morph;
    float ring[3][RING_LEN];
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

ZV_INLINE(start_capture)
static inline void start_capture(FrostState *st, unsigned length, float gliss,
                                 float speed, unsigned mode, unsigned ad_mode)
{
    unsigned previous, captured;
    FrostCapture *c;
    if (!st->live_count) return;
    if (length > st->live_count) length = st->live_count;
    previous = st->frozen ? st->held_ring : NO_RING;
    captured = st->live_ring;
    c = &st->capture[captured];
    c->start = (st->live_pos - length) & RING_MASK;
    c->length = length;
    c->pos = 0u;
    st->old_ring = previous;
    st->held_ring = captured;
    /* Keep both captured rings intact while the remaining ring records. */
    st->live_ring = previous == NO_RING ? (captured == 0u ? 1u : 0u) :
                    3u - captured - previous;
    st->live_pos = 0u;
    st->live_count = 0u;
    st->gliss_morph = previous == NO_RING ? 1.0f :
                      gliss > 0.001f ? 0.0f : mode == 0u ? speed : 1.0f;
    st->frozen = 1u;
    st->sustain_gain = mode == 2u && !ad_mode ? 1.0f : 0.0f;
    if (mode == 2u) st->auto_armed = 0u;
}

ZV_INLINE(read_capture)
static inline float read_capture(FrostState *st, unsigned index)
{
    FrostCapture *c = &st->capture[index];
    float sample = st->ring[index][(c->start + c->pos) & RING_MASK];
    if (++c->pos >= c->length) c->pos = 0u;
    return sample;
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
    float gliss_coeff, peak, filtered_target, capture_fade;
    unsigned i, manual, mode, ad_mode, capture_len, switch_on;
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
        st->live_ring = 0u;
        st->live_pos = 0u;
        st->live_count = 0u;
        st->held_ring = NO_RING;
        st->old_ring = NO_RING;
        st->manual_switch = 0u;
        st->auto_armed = 1u;
        st->switch_on = params[0] >= 0.5f ? 1u : 0u;
        st->sustain_gain = 0.0f;
        st->filtered = 0.0f;
        st->ring_env = 0.0f;
        st->limit_gain = 1.0f;
        st->draw_level = 0.0f;
        st->gliss_morph = 1.0f;
        zv_init(&st->z, FXID, info);
    }

    visible = zv_visible(&st->z, ctx);
    zv_service(&st->z, info, visible);
    zv_hide_knob_boxes(&st->z, info);
    dry_level = level_from_knob(params[5]);
    effect_level = level_from_knob(params[6]);
    mode = (unsigned)(int)(zoom_param_norm01(params[7], 0.0f) * 100.0f + 0.5f);
    if (mode > 2u) mode = 2u;
    speed = zoom_param_norm01(params[8], 0.50f);
    gliss = zoom_param_norm01(params[9], 0.0f);
    ad_mode = zoom_param_norm01(params[10], 0.0f) >= 0.005f ? 1u : 0u;
    manual = zoom_param_norm01(params[11], 0.0f) >= 0.005f ? 1u : 0u;
    sens = zoom_param_norm01(params[12], 0.0f);
    capture_len = 1024u + (unsigned)(int)(zoom_param_norm01(params[13], 0.50f) *
                                      (float)(RING_LEN - 1024u));
    if (capture_len > RING_LEN) capture_len = RING_LEN;

    capture_fade = 0.005f + speed * 0.495f;
    attack_coeff = time_coeff(capture_fade);
    release_coeff = time_coeff(0.05f + speed * 1.45f);
    gliss_coeff = gliss <= 0.001f ? 1.0f :
                  time_coeff(0.02f + gliss * gliss * 2.0f);

    switch_on = params[0] >= 0.75f ? 1u :
                params[0] <= 0.25f ? 0u : st->switch_on;
    if (switch_on != st->switch_on) {
        st->switch_on = switch_on;
        if (st->frozen) st->frozen = 0u;
        else start_capture(st, capture_len, gliss, speed, mode, ad_mode);
    }

    if (manual != st->manual_switch) {
        st->manual_switch = manual;
        if (manual && mode != 2u) {
            start_capture(st, capture_len, gliss, speed, mode, ad_mode);
        } else if (!manual && mode == 1u) {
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
        st->ring[st->live_ring][st->live_pos] = mono;
        st->live_pos = (st->live_pos + 1u) & RING_MASK;
        if (st->live_count < RING_LEN) ++st->live_count;

        if (mode == 2u && sens >= 0.05f && manual == 0u) {
            float threshold = 0.08f + (1.0f - sens) * 0.72f;
            if (st->auto_armed && st->ring_env > threshold) {
                start_capture(st, capture_len, gliss, speed, mode, ad_mode);
                st->auto_armed = 0u;
            }
            if (st->ring_env < threshold * 0.35f) st->auto_armed = 1u;
        }

        if (st->frozen || (st->held_ring != NO_RING && st->sustain_gain > 0.0001f)) {
            to_sample = read_capture(st, st->held_ring);
            if (st->old_ring == NO_RING ||
                (gliss > 0.001f && st->gliss_morph >= 1.0f)) {
                sample = to_sample;
            } else if (gliss <= 0.001f) {
                from_sample = read_capture(st, st->old_ring);
                sample = to_sample + st->gliss_morph * (from_sample - to_sample);
            } else {
                st->gliss_morph += gliss_coeff * (1.0f - st->gliss_morph);
                from_sample = read_capture(st, st->old_ring);
                sample = from_sample + st->gliss_morph * (to_sample - from_sample);
            }

            target = 1.0f;
            if (!st->frozen) {
                st->sustain_gain -= release_coeff * st->sustain_gain;
            } else if (mode == 2u) {
                if (ad_mode) {
                    st->sustain_gain += attack_coeff *
                                        (target - st->sustain_gain);
                } else {
                    st->sustain_gain -= release_coeff * st->sustain_gain;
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
