/* Frost: latch, moment, and auto capture with glide morphing. */
#include <stdint.h>
#include "zvis.h"
#include "zoom_params.h"

#define MAGIC 0x50494650u
#define SR 44100.0f
#define FXID 470u
#define RING_LEN 32768u
#define HISTORY_LEN (RING_LEN / 2u)
#define RING_MASK (HISTORY_LEN - 1u)
#define NO_RING 3u
#define OUTPUT_CEILING 0.95f
#define DOUBLE_TAP_SAMPLES 13230u
/* Cover the firmware's up-to-16 ms delayed release flag. */
#define RELEASE_GUARD_BLOCKS 128u
/* About 46 ms of early reflections; must remain a power of two. */
#define ER_LEN 2048u
#define ER_MASK (ER_LEN - 1u)

typedef struct {
    unsigned start, length, pos, overlap;
    float overlap_scale, layer_gain;
} FrostCapture;

typedef struct {
    unsigned magic, frozen, live_ring, live_pos, live_count;
    unsigned held_ring, old_ring, auto_armed, switch_on;
    unsigned auto_pending, auto_length, led_tick;
    unsigned physical_down, physical_mode, release_guard, tap_age;
    unsigned hide_knobs, transition_pending;
    unsigned scan_ring, scan_next, scan_best;
    float scan_best_error;
    FrostCapture capture[3];
    float sustain_gain, ring_env, limit_gain;
    float gliss_morph, last_wet, transition_offset;
    float verb;
    unsigned er_pos, er_count;
    uint16_t ring[3][RING_LEN];
    float er[ER_LEN];
} FrostState;

/* Half-precision storage doubles the history without increasing ring memory. */
ZOOM_ALWAYS_INLINE(encode_sample)
static inline uint16_t encode_sample(float x)
{
    union { float f; uint32_t u; } v;
    uint32_t a, exp, sign, mant, shift, rounded;
    v.f = x;
    sign = (v.u >> 16) & 0x8000u;
    a = v.u & 0x7fffffffu;
    exp = a >> 23;
    if (exp >= 143u) return (uint16_t)(sign | 0x7bffu);
    if (exp >= 113u) {
        rounded = ((a + 0x1000u) >> 13) - 0x1c000u;
        if (rounded > 0x7bffu) rounded = 0x7bffu;
        return (uint16_t)(sign | rounded);
    }
    if (exp < 102u) return (uint16_t)sign;
    mant = (a & 0x7fffffu) | 0x800000u;
    shift = 126u - exp;
    return (uint16_t)(sign | ((mant + (1u << (shift - 1u))) >> shift));
}

ZOOM_ALWAYS_INLINE(decode_sample)
static inline float decode_sample(uint16_t x)
{
    union { float f; uint32_t u; } v;
    uint32_t exp = (x >> 10) & 31u;
    if (!exp) {
        float result = (float)(x & 1023u) * (1.0f / 16777216.0f);
        return x & 0x8000u ? -result : result;
    }
    v.u = ((uint32_t)(x & 0x8000u) << 16) |
          ((exp + 112u) << 23) | ((uint32_t)(x & 1023u) << 13);
    return v.f;
}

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
static inline void start_capture(FrostState *st, unsigned length, float speed,
                                 unsigned mode, unsigned ad_mode)
{
    unsigned previous, captured, was_frozen = st->frozen;
    FrostCapture *c;
    if (!st->live_count) return;
    length /= 2u;
    if (length > st->live_count) length = st->live_count;
    previous = st->held_ring != NO_RING &&
               (was_frozen || st->sustain_gain > 0.0001f) ? st->held_ring : NO_RING;
    if (previous != NO_RING && st->old_ring != NO_RING && st->gliss_morph < 0.999f)
        st->transition_pending = 1u;
    captured = st->live_ring;
    c = &st->capture[captured];
    c->start = (st->live_pos - length) & RING_MASK;
    c->length = length;
    c->pos = length > 8192u ? length - 8192u : 0u;
    c->overlap = length >= 16u ? length / 4u : 0u;
    c->overlap_scale = c->overlap ? recip_approx_pos((float)c->overlap) : 0.0f;
    c->layer_gain = was_frozen && previous != NO_RING && mode == 0u ? speed : 0.0f;
    st->scan_ring = length >= 4096u ? captured : NO_RING;
    st->scan_next = 0u;
    st->scan_best = c->overlap;
    st->scan_best_error = 1.0e30f;
    st->old_ring = previous;
    st->held_ring = captured;
    /* Keep both captured rings intact while the remaining ring records. */
    st->live_ring = previous == NO_RING ? (captured == 0u ? 1u : 0u) :
                    3u - captured - previous;
    st->live_pos = 0u;
    st->live_count = 0u;
    st->gliss_morph = previous != NO_RING ? 0.0f : 1.0f;
    st->frozen = 1u;
    if (previous == NO_RING || mode == 2u)
        st->sustain_gain = mode == 2u && !ad_mode ? 1.0f : 0.0f;
    if (mode == 2u) st->auto_armed = 0u;
}

ZOOM_ALWAYS_INLINE(refine_overlap)
static inline void refine_overlap(FrostState *st)
{
    /* Spread the phase-match search across callbacks before playback reaches the fade. */
    unsigned candidate, k, index = st->scan_ring;
    float error = 0.0f;
    FrostCapture *c;
    if (index == NO_RING) return;
    c = &st->capture[index];
    if (c->pos >= c->length - (c->length / 4u + 512u)) {
        st->scan_ring = NO_RING;
        return;
    }
    candidate = c->length / 4u - 512u + st->scan_next * 16u;
    for (k = 0u; k < 32u; ++k) {
        unsigned offset = (candidate * k) >> 5;
        unsigned a = (c->start + offset) & RING_MASK;
        unsigned b = (c->start + c->length - candidate + offset) & RING_MASK;
        float difference = decode_sample(st->ring[index][a]) - decode_sample(st->ring[index][b]);
        if (c->layer_gain > 0.0f)
            difference += c->layer_gain *
                          (decode_sample(st->ring[index][HISTORY_LEN + a]) -
                           decode_sample(st->ring[index][HISTORY_LEN + b]));
        error += difference * difference;
    }
    if (error < st->scan_best_error) {
        st->scan_best_error = error;
        st->scan_best = candidate;
    }
    if (++st->scan_next == 65u) {
        c->overlap = st->scan_best;
        c->overlap_scale = recip_approx_pos((float)c->overlap);
        st->scan_ring = NO_RING;
    }
}

ZOOM_ALWAYS_INLINE(read_capture)
static inline float read_capture(FrostState *st, unsigned index)
{
    FrostCapture *c = &st->capture[index];
    unsigned at = (c->start + c->pos) & RING_MASK;
    float sample = decode_sample(st->ring[index][at]);
    unsigned fade_start = c->length - c->overlap;
    if (c->layer_gain > 0.0f)
        sample += c->layer_gain * decode_sample(st->ring[index][HISTORY_LEN + at]);
    if (c->overlap && c->pos >= fade_start) {
        unsigned offset = c->pos - fade_start;
        unsigned next_at = (c->start + offset) & RING_MASK;
        float next = decode_sample(st->ring[index][next_at]);
        float blend = (float)offset * c->overlap_scale;
        if (c->layer_gain > 0.0f)
            next += c->layer_gain * decode_sample(st->ring[index][HISTORY_LEN + next_at]);
        sample += blend * (next - sample);
    }
    if (++c->pos >= c->length) c->pos = c->overlap;
    return sample;
}

/* Feed-forward reflections of the retained layer: no feedback, so the tail is
 * bounded and ends within ER_LEN samples. Left and right use different taps. */
ZOOM_ALWAYS_INLINE(early_reflections)
static inline void early_reflections(FrostState *st, float wet,
                                     float *left, float *right)
{
    const float *d = st->er;
    unsigned p = st->er_pos;
    float amount = st->verb;
    st->er[p] = wet;
    st->er_pos = (p + 1u) & ER_MASK;
    *left = wet;
    *right = wet;
    /* State memory is not zeroed; wait until the whole line has been written. */
    if (st->er_count < ER_LEN) {
        ++st->er_count;
    } else if (amount > 0.0f) {
        /* Tap gains sum below 0.7, so no held pitch can cancel out. */
        *left = wet + amount * (0.24f * d[(p - 331u) & ER_MASK]
                              - 0.19f * d[(p - 787u) & ER_MASK]
                              + 0.15f * d[(p - 1259u) & ER_MASK]
                              - 0.12f * d[(p - 1831u) & ER_MASK]);
        *right = wet + amount * (0.23f * d[(p - 449u) & ER_MASK]
                               + 0.18f * d[(p - 919u) & ER_MASK]
                               - 0.15f * d[(p - 1433u) & ER_MASK]
                               - 0.11f * d[(p - 1999u) & ER_MASK]);
    }
}

ZOOM_ALWAYS_INLINE(latch_stomp)
static inline void latch_stomp(FrostState *st, unsigned length, float speed,
                               unsigned ad_mode)
{
    if (st->frozen && st->tap_age <= DOUBLE_TAP_SAMPLES) {
        st->frozen = 0u;
        st->tap_age = DOUBLE_TAP_SAMPLES + 1u;
    } else if (st->live_count) {
        start_capture(st, length, speed, 0u, ad_mode);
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
    float gliss_coeff, peak, capture_fade, verb_target;
    unsigned i, mode, ad_mode, capture_len, switch_on, physical, auto_hold;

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
        st->ring_env = 0.0f;
        st->limit_gain = 1.0f;
        st->gliss_morph = 1.0f;
        st->last_wet = 0.0f;
        st->transition_offset = 0.0f;
        st->transition_pending = 0u;
        st->hide_knobs = info[3] == 128u && info[4] == 64u && zv_fw_ok();
        st->scan_ring = NO_RING;
        st->verb = zoom_param_norm01(params[11], 0.0f);
        st->er_pos = 0u;
        st->er_count = 0u;
    }
    zv_hide_knob_boxes_if_supported(st->hide_knobs, (const uintptr_t *)info);

    dry_level = level_from_knob(params[5]);
    effect_level = level_from_knob(params[6]);
    mode = (unsigned)(int)(zoom_param_norm01(params[7], 0.0f) * 100.0f + 0.5f);
    if (mode > 2u) mode = 2u;
    speed = zoom_param_norm01(params[8], 0.50f);
    gliss = zoom_param_norm01(params[9], 0.0f);
    ad_mode = zoom_param_norm01(params[10], 0.0f) >= 0.005f ? 1u : 0u;
    verb_target = zoom_param_norm01(params[11], 0.0f);
    sens = zoom_param_norm01(params[12], 0.0f);
    {
        float length_knob = zoom_param_norm01(params[13], 0.50f);
        if (length_knob >= 1.0f)
            capture_len = RING_LEN;
        else if (length_knob <= 0.8f)
            capture_len = 1024u + (unsigned)(int)(length_knob * 15360.0f);
        else
            capture_len = 13312u + (unsigned)(int)((length_knob - 0.8f) * 97280.0f);
    }
    if (capture_len > RING_LEN) capture_len = RING_LEN;

    capture_fade = mode == 0u ? 0.010f : 0.010f + speed * 0.490f;
    attack_coeff = time_coeff(capture_fade);
    release_coeff = time_coeff(0.05f + speed * 1.45f);
    gliss_coeff = gliss <= 0.001f ? time_coeff(0.005f) :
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
                if (mode == 0u) latch_stomp(st, capture_len, speed, ad_mode);
                else if (mode == 1u) start_capture(st, capture_len, speed, mode, ad_mode);
            } else if (!st->release_guard) {
                if (mode == 0u) latch_stomp(st, capture_len, speed, ad_mode);
                else if (st->frozen) st->frozen = 0u;
                else start_capture(st, capture_len, speed, mode, ad_mode);
            }
        }
    }
    if (st->physical_down && !physical) {
        if (st->physical_mode == 1u) st->frozen = 0u;
        st->physical_down = 0u;
        st->release_guard = RELEASE_GUARD_BLOCKS;
    }
    auto_hold = st->physical_down && st->physical_mode == 2u;

    refine_overlap(st);
    for (i = 0u; i < 8u; ++i) {
        float left = fx[i], right = fx[i + 8u];
        float mono = 0.5f * (left + right);
        float abs_mono = mono < 0.0f ? -mono : mono;
        float wet, wet_left, wet_right, target, sample = 0.0f, from_sample, to_sample;
        unsigned record_ring = st->live_ring, record_pos = st->live_pos;

        st->ring_env += (abs_mono > st->ring_env ? 0.35f : 0.002f) *
                        (abs_mono - st->ring_env);
        st->ring[st->live_ring][st->live_pos] = encode_sample(mono);
        st->live_pos = (st->live_pos + 1u) & RING_MASK;
        if (st->live_count < HISTORY_LEN) ++st->live_count;

        if (mode == 2u && sens >= 0.05f && !auto_hold) {
            float threshold = 0.012f + (1.0f - sens) * 0.34f;
            if (st->auto_armed && st->ring_env > threshold) {
                /* Fill the capture window after onset, not with pre-note silence. */
                st->auto_length = capture_len;
                st->auto_pending = capture_len;
                st->auto_armed = 0u;
            }
            if (st->auto_pending && --st->auto_pending == 0u)
                start_capture(st, st->auto_length, speed, mode, ad_mode);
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
                st->gliss_morph += gliss_coeff * (1.0f - st->gliss_morph);
                sample = from_sample + st->gliss_morph * (to_sample - from_sample);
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
        } else {
            wet = 0.0f;
            st->sustain_gain += release_coeff * (0.0f - st->sustain_gain);
        }

        /* An interrupted morph discards a ring; decay its last-sample correction. */
        if (st->transition_pending) {
            st->transition_offset = st->last_wet - wet;
            st->transition_pending = 0u;
        }
        wet += st->transition_offset;
        st->transition_offset *= 0.9954853f;
        if (st->transition_offset > -0.0000001f && st->transition_offset < 0.0000001f)
            st->transition_offset = 0.0f;
        st->last_wet = wet;

        /* Record the internal sustained layer, never the routed effect output. */
        if (sample > 1.0f) sample = 1.0f;
        if (sample < -1.0f) sample = -1.0f;
        st->ring[record_ring][HISTORY_LEN + record_pos] = encode_sample(sample);

        st->verb += 0.002f * (verb_target - st->verb);
        if (verb_target <= 0.0f && st->verb < 0.0001f) st->verb = 0.0f;
        early_reflections(st, wet, &wet_left, &wet_right);

        fx[i] = left * dry_level + wet_left * effect_level;
        fx[i + 8u] = right * dry_level + wet_right * effect_level;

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
