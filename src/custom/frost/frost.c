/* Frost: latch, moment, and auto capture with glide morphing. */
#include <stdint.h>
#include "zvis.h"
#include "zoom_params.h"

#define MAGIC 0x50494649u
#define SR 44100.0f
#define FXID 470u
#define RING_LEN 16384u
#define RING_MASK (RING_LEN - 1u)
#define NO_RING 3u
#define OUTPUT_CEILING 0.95f
#define DOUBLE_TAP_SAMPLES 13230u
/* Cover the firmware's up-to-16 ms delayed release flag. */
#define RELEASE_GUARD_BLOCKS 128u

typedef struct {
    unsigned start, length, pos;
} FrostCapture;

typedef struct {
    unsigned magic, frozen, live_ring, live_pos, live_count;
    unsigned held_ring, old_ring, manual_switch, auto_armed, switch_on;
    unsigned auto_pending, auto_length, led_tick;
    unsigned physical_down, physical_mode, release_guard, tap_age;
    unsigned hide_knobs;
    FrostCapture capture[3];
    float sustain_gain, filtered, ring_env, limit_gain;
    float gliss_morph, layer_gain;
    float ring[3][RING_LEN];
} FrostState;

extern unsigned int _Fx_DLY_Frost_Info[];

#ifdef ZV_HOST
extern volatile uintptr_t *frost_host_services;
extern volatile uintptr_t *frost_host_transport;
#define FROST_SERVICES frost_host_services
#define FROST_TRANSPORT frost_host_transport
#else
#define FROST_SERVICES ((volatile uintptr_t *)0xC00F3000u)
#define FROST_TRANSPORT ((volatile uintptr_t *)0x1181FF00u)
#endif

ZOOM_ALWAYS_INLINE(frost_led)
static inline void frost_led(FrostState *st, const float *params, unsigned mode, float sens)
{
    volatile uintptr_t *sv = FROST_SERVICES;
    uintptr_t on, off;
    unsigned level;
    if (!sv || sv[0] != 0x5A4C5301u || sv[31] != 0x5A4C53FFu ||
        sv[22] != (uintptr_t)params || sv[15] != 1u) return;
    on = sv[13];
    off = sv[14];
    if (!off || (off & 3u) || on != off + 4u) return;
    ++st->led_tick;
    if (st->frozen || st->sustain_gain > 0.0001f) {
        float gain = st->sustain_gain;
        if (!(gain >= 0.0f)) gain = 0.0f;
        if (gain > 1.0f) gain = 1.0f;
        level = (unsigned)(int)(gain * 32.0f);
    } else {
        level = mode == 2u && sens >= 0.05f && (st->led_tick & 1024u) ? 32u : 0u;
    }
    *(volatile uint32_t *)((st->led_tick & 31u) < level ? on : off) = 1u;
}

ZOOM_ALWAYS_INLINE(recip_approx_pos)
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

ZOOM_ALWAYS_INLINE(level_from_knob)
static inline float level_from_knob(float raw)
{
    return 2.0f * zoom_param_norm01(raw, 0.5f);
}

ZOOM_ALWAYS_INLINE(time_coeff)
static inline float time_coeff(float seconds)
{
    return recip_approx_pos(1.0f + SR * seconds);
}

ZOOM_ALWAYS_INLINE(start_capture)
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
    st->gliss_morph = previous != NO_RING && gliss > 0.001f ? 0.0f : 1.0f;
    st->layer_gain = previous != NO_RING && mode == 0u ? speed : 0.0f;
    st->frozen = 1u;
    st->sustain_gain = mode == 2u && !ad_mode ? 1.0f : 0.0f;
    if (mode == 2u) st->auto_armed = 0u;
}

ZOOM_ALWAYS_INLINE(read_capture)
static inline float read_capture(FrostState *st, unsigned index)
{
    FrostCapture *c = &st->capture[index];
    float sample = st->ring[index][(c->start + c->pos) & RING_MASK];
    if (++c->pos >= c->length) c->pos = 0u;
    return sample;
}

ZOOM_ALWAYS_INLINE(latch_stomp)
static inline void latch_stomp(FrostState *st, unsigned length, float gliss, float speed,
                               unsigned ad_mode)
{
    if (st->frozen && st->tap_age <= DOUBLE_TAP_SAMPLES) {
        st->frozen = 0u;
        st->tap_age = DOUBLE_TAP_SAMPLES + 1u;
    } else if (st->live_count) {
        start_capture(st, length, gliss, speed, 0u, ad_mode);
        st->tap_age = 0u;
    }
}

ZOOM_ALWAYS_INLINE(mode_label)
static inline int mode_label(unsigned value, char *out)
{
    const char *label = value == 0u ? "Latch" :
                        value == 1u ? "Mmnt" : "Auto";
    unsigned i;
    for (i = 0u; i < 5u && label[i]; ++i) out[i] = label[i];
    out[i] = 0;
    return (int)i;
}

ZOOM_ALWAYS_INLINE(toggle_label)
static inline int toggle_label(unsigned value, char *out)
{
    const char *label = value ? "Atk" : "Dcy";
    unsigned i;
    for (i = 0u; i < 4u && label[i]; ++i) out[i] = label[i];
    out[i] = 0;
    return (int)i;
}

ZOOM_ALWAYS_INLINE(frost_label)
static inline int frost_label(unsigned value, char *out)
{
    const char *label = value ? "On" : "Off";
    out[0] = label[0]; out[1] = label[1]; out[2] = 0;
    return 2;
}

#pragma CODE_SECTION(Fx_DLY_Frost, ".audio")
void Fx_DLY_Frost(uintptr_t *ctx)
{
    float *params = (float *)ctx[1];
    float *fx = (float *)ctx[5];
    uintptr_t *desc = (uintptr_t *)ctx[3];
    unsigned int *magic_src = (unsigned int *)ctx[12];
    unsigned int *magic_dst = *(unsigned int **)ctx[11];
    uintptr_t base, end;
    FrostState *st;
    unsigned int *info = _Fx_DLY_Frost_Info;
    float dry_level, effect_level, speed, gliss, sens, attack_coeff, release_coeff;
    float gliss_coeff, peak, filtered_target, capture_fade;
    unsigned i, manual, mode, ad_mode, capture_len, switch_on, physical, auto_hold;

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
        st->auto_pending = 0u;
        st->auto_length = 0u;
        st->led_tick = 0u;
        st->physical_down = 0u;
        st->physical_mode = 0u;
        st->release_guard = 0u;
        st->tap_age = DOUBLE_TAP_SAMPLES + 1u;
        st->switch_on = params[0] >= 0.5f ? 1u : 0u;
        st->sustain_gain = 0.0f;
        st->filtered = 0.0f;
        st->ring_env = 0.0f;
        st->limit_gain = 1.0f;
        st->gliss_morph = 1.0f;
        st->layer_gain = 0.0f;
        st->hide_knobs = info[3] == 128u && info[4] == 64u && zv_fw_ok();
    }
    zv_hide_knob_boxes_if_supported(st->hide_knobs, (const uintptr_t *)info);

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
    if (st->tap_age <= DOUBLE_TAP_SAMPLES) st->tap_age += 8u;
    if (mode != 0u) st->tap_age = DOUBLE_TAP_SAMPLES + 1u;
    if (st->release_guard) --st->release_guard;
    physical = 0u;
    {
        volatile uintptr_t *sv = FROST_SERVICES;
        if (sv && sv[0] == 0x5A4C5301u && sv[31] == 0x5A4C53FFu &&
            sv[22] == (uintptr_t)params) {
            volatile uintptr_t *transport = FROST_TRANSPORT;
            if (transport && transport[0] == 0x5A4D5401u && transport[6] == 1u)
                physical = 1u;
        }
    }
    if (switch_on != st->switch_on) {
        st->switch_on = switch_on;
        if (!st->physical_down) {
            if (physical) {
                st->physical_down = 1u;
                st->physical_mode = mode;
                st->release_guard = 0u;
                if (mode == 0u) latch_stomp(st, capture_len, gliss, speed, ad_mode);
                else if (mode == 1u) start_capture(st, capture_len, gliss, speed, mode, ad_mode);
            } else if (!st->release_guard) {
                if (mode == 0u) latch_stomp(st, capture_len, gliss, speed, ad_mode);
                else if (st->frozen) st->frozen = 0u;
                else start_capture(st, capture_len, gliss, speed, mode, ad_mode);
            }
        }
    }
    if (st->physical_down && !physical) {
        if (st->physical_mode == 1u && !manual) st->frozen = 0u;
        st->physical_down = 0u;
        st->release_guard = RELEASE_GUARD_BLOCKS;
    }

    if (manual != st->manual_switch) {
        st->manual_switch = manual;
        if (manual && mode != 2u) {
            start_capture(st, capture_len, gliss, speed, mode, ad_mode);
        } else if (!manual && mode == 1u &&
                   !(st->physical_down && st->physical_mode == 1u)) {
            st->frozen = 0u;
        }
    }
    auto_hold = manual || (st->physical_down && st->physical_mode == 2u);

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

        if (mode == 2u && sens >= 0.05f && !auto_hold) {
            float threshold = 0.08f + (1.0f - sens) * 0.72f;
            if (st->auto_armed && st->ring_env > threshold) {
                /* Fill the capture window after onset, not with pre-note silence. */
                st->auto_length = capture_len;
                st->auto_pending = capture_len;
                st->auto_armed = 0u;
            }
            if (st->auto_pending && --st->auto_pending == 0u)
                start_capture(st, st->auto_length, gliss, speed, mode, ad_mode);
            if (st->ring_env < threshold * 0.35f) st->auto_armed = 1u;
        } else {
            st->auto_pending = 0u;
        }

        if (st->frozen || (st->held_ring != NO_RING && st->sustain_gain > 0.0001f)) {
            to_sample = read_capture(st, st->held_ring);
            if (st->old_ring == NO_RING) {
                sample = to_sample;
            } else {
                from_sample = read_capture(st, st->old_ring);
                if (gliss <= 0.001f) st->gliss_morph = 1.0f;
                else st->gliss_morph += gliss_coeff * (1.0f - st->gliss_morph);
                sample = from_sample + st->gliss_morph *
                         (to_sample + st->layer_gain * from_sample - from_sample);
            }

            target = 1.0f;
            if (!st->frozen) {
                st->sustain_gain -= release_coeff * st->sustain_gain;
            } else if (mode == 2u) {
                if (ad_mode) {
                    st->sustain_gain += attack_coeff *
                                        (target - st->sustain_gain);
                } else if (!auto_hold && speed < 1.0f) {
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
    frost_led(st, params, mode, sens);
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
