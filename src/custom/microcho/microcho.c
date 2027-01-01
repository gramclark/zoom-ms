/* MrCho: Micro Chorus-inspired stereo chorus and pan. */
#include <stdint.h>
#include "zoom_params.h"
#include "zmt.h"

#define MC_MAGIC 0x4D434835u
#define MC_LEN   1024u /* Largest table delay plus Hermite taps is under 321 samples. */
#define MC_MASK  (MC_LEN - 1u)
#define MC_CLEAR_LEN 2048u
#define MC_LOFI_LEN 512u
#define MC_LOFI_MASK (MC_LOFI_LEN - 1u)

#define MC_DRY_GAIN 1.0f
#define MC_WET_GAIN 1.058f
#define MC_SR     44100.0f
#define MC_SR_INV 0.000022675737f
#define MC_BEAT_INV 0.016666667f
#define MC_BPM_120_INV 0.008333333333f

#define MC_TRUE  0u
#define MC_DUAL  1u
#define MC_WIDE  2u
#define MC_SPLIT 3u

typedef struct {
    float phase;
    float bq1_z1, bq1_z2, bq2_z1, bq2_z2;
    float output_z;
    float lofi_z;
    float buf[MC_LEN];
    float lofi_buf[MC_LOFI_LEN];
} McVoice;

typedef struct {
    unsigned int magic, clear, write;
    McVoice l, r;
    ZtSync zt;
    float beat_epoch, last_beats, pan_depth, mix;
    float derived_rate, derived_knob;
    unsigned int pan_phase;
    unsigned int wow_phase, flutter_phase;
    float lofi, envelope;
} McState;

ZOOM_ALWAYS_INLINE(mc_fraction)
static inline float mc_fraction(float x)
{
    int whole = (int)x;
    return x - (float)whole;
}

/* Reference rate curve, interpolated at 0.01 knob increments. */
ZOOM_ALWAYS_INLINE(mc_rate_hz)
static inline float mc_rate_hz(float n)
{
    static const float rates[101] = {
        0.264000f, 0.265105f, 0.266215f, 0.267329f, 0.268448f,
        0.269571f, 0.270699f, 0.271832f, 0.272970f, 0.274113f,
        0.275260f, 0.276412f, 0.277569f, 0.278731f, 0.279897f,
        0.281069f, 0.282245f, 0.283426f, 0.284613f, 0.285804f,
        0.287000f, 0.299775f, 0.313120f, 0.327058f, 0.341616f,
        0.356823f, 0.372706f, 0.389297f, 0.406626f, 0.424726f,
        0.443632f, 0.463380f, 0.484007f, 0.505552f, 0.528056f,
        0.551561f, 0.576113f, 0.601758f, 0.628545f, 0.656524f,
        0.685748f, 0.716273f, 0.748157f, 0.781460f, 0.816246f,
        0.852580f, 0.890532f, 0.930172f, 0.971578f, 1.014826f,
        1.060000f, 1.089573f, 1.119970f, 1.151216f, 1.183333f,
        1.216347f, 1.250281f, 1.285163f, 1.321017f, 1.357872f,
        1.395754f, 1.434694f, 1.474720f, 1.515863f, 1.558154f,
        1.601624f, 1.646307f, 1.692237f, 1.739448f, 1.787977f,
        1.837859f, 1.889133f, 1.941837f, 1.996012f, 2.051698f,
        2.108938f, 2.167774f, 2.228253f, 2.290418f, 2.354318f,
        2.420000f, 2.567473f, 2.723934f, 2.889929f, 3.066039f,
        3.252882f, 3.451111f, 3.661419f, 3.884544f, 4.121266f,
        4.372414f, 4.638866f, 4.921556f, 5.221472f, 5.539666f,
        5.877250f, 6.235406f, 6.615388f, 7.018526f, 7.446231f,
        7.900000f
    };
    float p = zoom_clamp01(n) * 100.0f;
    int i = (int)p;
    float f;
    if (i >= 100) return rates[100];
    f = p - (float)i;
    return rates[i] + f * (rates[i + 1] - rates[i]);
}

/* Full-cycle delay curves at five reference knob positions. */
static const float mc_delay_ms_table[5][32] = {
    { 4.43f, 4.55f, 4.77f, 4.99f, 5.20f, 5.40f, 5.59f, 5.78f, 5.96f, 6.14f, 6.31f, 6.48f, 6.64f, 6.79f, 6.94f, 7.08f, 7.22f, 7.17f, 6.74f, 6.33f, 6.00f, 5.73f, 5.51f, 5.33f, 5.17f, 5.03f, 4.91f, 4.80f, 4.71f, 4.63f, 4.56f, 4.49f },
    { 4.43f, 4.55f, 4.76f, 4.98f, 5.19f, 5.39f, 5.58f, 5.77f, 5.95f, 6.13f, 6.30f, 6.46f, 6.62f, 6.78f, 6.93f, 7.08f, 7.22f, 7.17f, 6.74f, 6.34f, 6.01f, 5.74f, 5.52f, 5.34f, 5.18f, 5.04f, 4.92f, 4.81f, 4.72f, 4.63f, 4.56f, 4.49f },
    { 4.49f, 4.55f, 4.68f, 4.83f, 5.01f, 5.18f, 5.35f, 5.52f, 5.69f, 5.86f, 6.03f, 6.19f, 6.36f, 6.51f, 6.67f, 6.83f, 6.98f, 7.00f, 6.83f, 6.59f, 6.32f, 6.05f, 5.81f, 5.59f, 5.40f, 5.23f, 5.08f, 4.95f, 4.83f, 4.73f, 4.63f, 4.55f },
    { 4.65f, 4.68f, 4.76f, 4.85f, 4.97f, 5.09f, 5.23f, 5.37f, 5.50f, 5.65f, 5.80f, 5.94f, 6.08f, 6.24f, 6.38f, 6.52f, 6.63f, 6.63f, 6.56f, 6.45f, 6.29f, 6.12f, 5.95f, 5.76f, 5.59f, 5.44f, 5.28f, 5.14f, 5.00f, 4.89f, 4.78f, 4.68f },
    { 5.09f, 5.09f, 5.12f, 5.15f, 5.20f, 5.24f, 5.30f, 5.37f, 5.43f, 5.50f, 5.58f, 5.66f, 5.73f, 5.80f, 5.88f, 5.92f, 5.94f, 5.94f, 5.92f, 5.89f, 5.84f, 5.79f, 5.72f, 5.64f, 5.57f, 5.49f, 5.41f, 5.33f, 5.24f, 5.17f, 5.12f, 5.09f }
};

ZOOM_ALWAYS_INLINE(mc_delay_ms)
static inline float mc_delay_ms(float knob, float phase)
{
    float kp, kf, pp, pf, d0, d1;
    int ki, pi;
    knob = zoom_clamp01(knob);
    if (knob <= 0.2f) kp = knob * 5.0f;
    else if (knob <= 0.5f) kp = 1.0f + (knob - 0.2f) * (1.0f / 0.3f);
    else if (knob <= 0.8f) kp = 2.0f + (knob - 0.5f) * (1.0f / 0.3f);
    else kp = 3.0f + (knob - 0.8f) * 5.0f;
    ki = (int)kp;
    if (ki >= 4) { ki = 3; kp = 4.0f; }
    kf = kp - (float)ki;
    pp = zoom_clamp01(phase) * 32.0f;
    pi = (int)pp;
    pf = pp - (float)pi;
    if (pi >= 32) { pi = 0; pf = 0.0f; }
    d0 = mc_delay_ms_table[ki][pi] + pf * (mc_delay_ms_table[ki][(pi + 1) & 31] - mc_delay_ms_table[ki][pi]);
    d1 = mc_delay_ms_table[ki + 1][pi] + pf * (mc_delay_ms_table[ki + 1][(pi + 1) & 31] - mc_delay_ms_table[ki + 1][pi]);
    return d0 + kf * (d1 - d0);
}

ZOOM_ALWAYS_INLINE(mc_rate2_hz)
static inline float mc_rate2_hz(float rate1, float rate2, unsigned int sync)
{
    if (sync == 1u) return rate1 * 0.5f;
    if (sync == 2u) return rate1;
    if (sync == 3u) return rate1 * 2.0f;
    return rate2;
}

/* Select the delay curve corresponding to a derived right-hand rate. */
ZOOM_ALWAYS_INLINE(mc_rate_knob)
static inline float mc_rate_knob(float rate)
{
    float lo = 0.0f, hi = 1.0f, mid;
    unsigned int i;
    for (i = 0u; i < 10u; ++i) {
        mid = (lo + hi) * 0.5f;
        if (mc_rate_hz(mid) < rate) lo = mid;
        else hi = mid;
    }
    return (lo + hi) * 0.5f;
}

ZOOM_ALWAYS_INLINE(mc_pan_wave)
static inline float mc_pan_wave(float phase)
{
    float x = phase * 2.0f - 1.0f;
    float y = 4.0f * x * (1.0f - (x < 0.0f ? -x : x));
    float abs_y = y < 0.0f ? -y : y;
    return y + 0.225f * (y * abs_y - y);
}

ZOOM_ALWAYS_INLINE(mc_soft)
static inline float mc_soft(float x)
{
    float bounded = x;
    if (bounded > 1.25f) bounded = 1.25f;
    if (bounded < -1.25f) bounded = -1.25f;
    return bounded * (1.0f - 0.18f * bounded * bounded);
}

ZOOM_ALWAYS_INLINE(mc_voice)
static inline float mc_voice(McVoice *v, unsigned int w, float in, float phase, float knob)
{
    float delay, frac, p0, p1, p2, p3, c1, c2, c3, x, y;
    unsigned int rd;
    int whole;
    v->buf[w & MC_MASK] = in;
    v->phase = phase;
    delay = mc_delay_ms(knob, phase) * 44.1f;
    whole = (int)delay;
    frac = 1.0f - (delay - (float)whole);
    rd = w - (unsigned int)whole - 1u;
    p0 = v->buf[(rd - 1u) & MC_MASK];
    p1 = v->buf[rd & MC_MASK];
    p2 = v->buf[(rd + 1u) & MC_MASK];
    p3 = v->buf[(rd + 2u) & MC_MASK];
    c1 = 0.5f * (p2 - p0);
    c2 = p0 - 2.5f * p1 + 2.0f * p2 - 0.5f * p3;
    c3 = 0.5f * (p3 - p0) + 1.5f * (p1 - p2);
    x = ((c3 * frac + c2) * frac + c1) * frac + p1;

    /* Wet-path biquads, transposed direct-form II. */
    y = 0.07443163f * x + v->bq1_z1;
    v->bq1_z1 = 0.14886325f * x + 1.03756369f * y + v->bq1_z2;
    v->bq1_z2 = 0.07443163f * x - 0.33529019f * y;
    x = y;
    y = 0.11874639f * x + v->bq2_z1;
    v->bq2_z1 = 0.23749277f * x + 0.90359552f * y + v->bq2_z2;
    v->bq2_z2 = 0.11874639f * x - 0.37858106f * y;
    return y;
}

#pragma CODE_SECTION(Fx_DLY_MicroCho, ".audio")
void Fx_DLY_MicroCho(uintptr_t *ctx)
{
    float *params = (float *)ctx[1];
    float *fx = (float *)ctx[5];
    uintptr_t *desc = (uintptr_t *)ctx[3];
    unsigned int *magic_src = (unsigned int *)ctx[12];
    unsigned int *magic_dst = *(unsigned int **)ctx[11];
    uintptr_t base, end;
    McState *s;
    float rate1, rate2, rate_knob1, rate_knob2, cycles1, cycles2, bpm, beats;
    float pan_rate, pan_depth_target, mix_target, lofi_target;
    int running, start;
    unsigned int mode, sync, phase_flip, i;
    int mode_i, sync_i;

    *magic_dst = *magic_src;
    if (params[0] < 0.5f) return;
    if (!desc) return;
    base = desc[0];
    end = desc[1];
    if (!base || end <= base) return;
    base += (8u - (base & 7u)) & 7u;
    if (base > end || end - base < sizeof(McState)) return;
    s = (McState *)base;

    if (s->magic != MC_MAGIC) {
        s->magic = MC_MAGIC;
        s->clear = 0u;
        s->write = 0u;
        s->l.phase = s->r.phase = 0.0f;
        s->l.bq1_z1 = s->r.bq1_z1 = 0.0f;
        s->l.bq1_z2 = s->r.bq1_z2 = 0.0f;
        s->l.bq2_z1 = s->r.bq2_z1 = 0.0f;
        s->l.bq2_z2 = s->r.bq2_z2 = 0.0f;
        s->l.output_z = s->r.output_z = 0.0f;
        s->l.lofi_z = s->r.lofi_z = 0.0f;
        zt_init(&s->zt);
        s->beat_epoch = 0.0f;
        s->last_beats = 0.0f;
        s->pan_phase = 0x40000000u;
        s->pan_depth = zoom_param_norm01(params[11], 0.0f);
        s->mix = zoom_param_norm01(params[12], 0.5f);
        s->derived_rate = -1.0f;
        s->derived_knob = 0.0f;
        s->wow_phase = s->flutter_phase = 0x40000000u;
        s->lofi = 0.0f;
        s->envelope = 0.0f;
    }

    /* MIDISTOMP owns tempo, MIDI clock, tap tempo and Start/Stop behavior. */
    bpm = zt_update(&s->zt, &running, &beats, &start);
    if (start) {
        s->l.phase = 0.0f;
        s->r.phase = 0.0f;
        s->beat_epoch = 0.0f;
        s->last_beats = 0.0f;
    } else if (running && beats < s->last_beats && s->last_beats > 90.0f) {
        /* zmt.h wraps its beat position every 96 beats. Keep LFO phase
           continuous across that transport wrap. */
        s->beat_epoch += 96.0f;
    }
    if (running) s->last_beats = beats;

    rate_knob1 = zoom_param_norm01(params[5], 0.30f);
    rate1 = mc_rate_hz(rate_knob1);
    mode_i = (int)(zoom_param_norm01(params[6], 0.03f) * 100.0f + 0.5f);
    if (mode_i > (int)MC_SPLIT) mode_i = (int)MC_SPLIT;
    if (mode_i < 0) mode_i = 0;
    mode = (unsigned int)mode_i;
    rate_knob2 = zoom_param_norm01(params[7], 0.55f);
    rate2 = mc_rate_hz(rate_knob2);
    sync_i = (int)(zoom_param_norm01(params[8], 0.0f) * 100.0f + 0.5f);
    if (sync_i > 3) sync_i = 3;
    if (sync_i < 0) sync_i = 0;
    sync = (unsigned int)sync_i;
    phase_flip = zoom_param_norm01(params[9], 0.0f) >= 0.005f ? 1u : 0u;
    rate2 = mc_rate2_hz(rate1, rate2, sync);
    if (mode == MC_TRUE || mode == MC_DUAL || sync == 2u) rate_knob2 = rate_knob1;
    else if (sync != 0u) {
        if (rate2 != s->derived_rate) {
            s->derived_rate = rate2;
            s->derived_knob = mc_rate_knob(rate2);
        }
        rate_knob2 = s->derived_knob;
    }
    pan_rate = zoom_param_norm01(params[10], 0.0f);
    pan_rate = 0.04f + 1.96f * pan_rate * pan_rate;
    pan_depth_target = zoom_param_norm01(params[11], 0.0f);
    mix_target = zoom_param_norm01(params[12], 0.5f);
    lofi_target = zoom_param_norm01(params[13], 0.0f);

    cycles1 = rate1 * 0.5f;
    cycles2 = rate2 * 0.5f;

    /* Initialize the ring over several audio blocks, as in v3. */
    if (s->clear < MC_CLEAR_LEN) {
        unsigned int k, stop = s->clear + 256u;
        if (stop > MC_CLEAR_LEN) stop = MC_CLEAR_LEN;
        for (k = s->clear; k < stop; ++k) {
            if (k < MC_LEN) {
                s->l.buf[k] = 0.0f;
                s->r.buf[k] = 0.0f;
            }
            if (k < MC_LOFI_LEN) {
                s->l.lofi_buf[k] = 0.0f;
                s->r.lofi_buf[k] = 0.0f;
            }
        }
        s->clear = stop;
        return;
    }

    {
        float phase_l = s->l.phase;
        float phase_r = s->r.phase;
        float unwrapped_beats = s->beat_epoch + beats;
        float inc_l = rate1 * bpm * MC_BPM_120_INV * MC_SR_INV;
        float inc_r = rate2 * bpm * MC_BPM_120_INV * MC_SR_INV;
        unsigned int pan_phase = s->pan_phase;
        unsigned int pan_inc = (unsigned int)(int)(pan_rate * 48695.7748f + 0.5f);
        float pan_depth = s->pan_depth;
        float mix = s->mix;
        float lofi = s->lofi;
        float envelope = s->envelope;
        unsigned int wow_phase = s->wow_phase, flutter_phase = s->flutter_phase;
        unsigned int w = s->write;

        if (mode == MC_TRUE || mode == MC_DUAL) phase_r = phase_l;

        for (i = 0u; i < 8u; ++i) {
            float in_l = fx[i];
            float in_r = (mode == MC_DUAL || mode == MC_WIDE) ? in_l : fx[i + 8u];
            float p_l, p_r, out_l, out_r, wet_l, wet_r, dry_gain, wet_gain, pan;

            if (running) {
                float beat = unwrapped_beats + bpm * MC_BEAT_INV * ((float)i * MC_SR_INV);
                p_l = mc_fraction(beat * cycles1);
                p_r = (mode == MC_TRUE || mode == MC_DUAL)
                    ? p_l : mc_fraction(beat * cycles2);
            } else {
                /* Match v3: advance the LFO before evaluating this sample. */
                phase_l += inc_l;
                if (phase_l >= 1.0f) phase_l -= 1.0f;
                if (mode != MC_TRUE && mode != MC_DUAL) {
                    phase_r += inc_r;
                    if (phase_r >= 1.0f) phase_r -= 1.0f;
                }
                p_l = phase_l;
                p_r = (mode == MC_TRUE || mode == MC_DUAL) ? p_l : phase_r;
            }

            wet_l = mc_voice(&s->l, w, in_l, p_l, rate_knob1);
            wet_r = mc_voice(&s->r, w, in_r, p_r, rate_knob2);
            mix += 0.001f * (mix_target - mix);
            pan_depth += 0.001f * (pan_depth_target - pan_depth);
            dry_gain = mix <= 0.5f ? MC_DRY_GAIN : MC_DRY_GAIN * (2.0f - 2.0f * mix);
            wet_gain = mix < 0.5f ? MC_WET_GAIN * (2.0f * mix) : MC_WET_GAIN;
            out_l = dry_gain * in_l + wet_gain * wet_l;
            out_r = dry_gain * in_r + wet_gain * wet_r;
            s->l.output_z = 0.89f * out_l + 0.11f * s->l.output_z;
            s->r.output_z = 0.89f * out_r + 0.11f * s->r.output_z;
            out_l = 0.98f * s->l.output_z;
            out_r = 0.98f * s->r.output_z;
            if (mode == MC_DUAL) out_r = out_l;
            s->l.lofi_buf[w & MC_LOFI_MASK] = out_l;
            s->r.lofi_buf[w & MC_LOFI_MASK] = out_r;
            lofi += 0.001f * (lofi_target - lofi);
            if (lofi_target == 0.0f && lofi < 0.00001f) lofi = 0.0f;
            if (lofi > 0.0f) {
                float wow = mc_pan_wave((float)(int)wow_phase * 0.0000000004656612873f);
                float flutter = mc_pan_wave((float)(int)flutter_phase * 0.0000000004656612873f);
                float delay = 192.0f + lofi * (48.0f * wow + 5.0f * flutter);
                int whole = (int)delay;
                float frac = delay - (float)whole;
                unsigned int rd = w - (unsigned int)whole;
                float dl = s->l.lofi_buf[rd & MC_LOFI_MASK];
                float dr = s->r.lofi_buf[rd & MC_LOFI_MASK];
                float level, gain, coefficient;
                dl += frac * (s->l.lofi_buf[(rd - 1u) & MC_LOFI_MASK] - dl);
                dr += frac * (s->r.lofi_buf[(rd - 1u) & MC_LOFI_MASK] - dr);
                out_l += lofi * (dl - out_l);
                out_r += lofi * (dr - out_r);
                level = out_l < 0.0f ? -out_l : out_l;
                if ((out_r < 0.0f ? -out_r : out_r) > level)
                    level = out_r < 0.0f ? -out_r : out_r;
                if (level > 1.0f) level = 1.0f;
                envelope += (level > envelope ? 0.002f : 0.00008f) * (level - envelope);
                gain = 1.0f - 0.3f * lofi * envelope;
                out_l *= gain;
                out_r *= gain;
                out_l += lofi * (mc_soft(out_l) - out_l);
                out_r += lofi * (mc_soft(out_r) - out_r);
                coefficient = 1.0f - 0.8f * lofi;
                s->l.lofi_z += coefficient * (out_l - s->l.lofi_z);
                s->r.lofi_z += coefficient * (out_r - s->r.lofi_z);
                out_l = s->l.lofi_z;
                out_r = s->r.lofi_z;
            } else {
                s->l.lofi_z = out_l;
                s->r.lofi_z = out_r;
                envelope = 0.0f;
            }
            wow_phase = (wow_phase + 16070u) & 0x7fffffffu;
            flutter_phase = (flutter_phase + 253218u) & 0x7fffffffu;
            if (phase_flip) out_r = -out_r;
            pan = mc_pan_wave((float)(int)pan_phase * 0.0000000004656612873f);
            fx[i] = out_l * (1.0f - 0.5f * pan_depth * (1.0f + pan));
            fx[i + 8u] = out_r * (1.0f - 0.5f * pan_depth * (1.0f - pan));
            pan_phase = (pan_phase + pan_inc) & 0x7fffffffu;

            ++w;
        }
        s->write = w;
        s->pan_phase = pan_phase;
        s->pan_depth = pan_depth;
        s->mix = mix;
        s->lofi = lofi;
        s->envelope = envelope;
        s->wow_phase = wow_phase;
        s->flutter_phase = flutter_phase;

        if (running) {
            float next_beat = unwrapped_beats + bpm * MC_BEAT_INV * (8.0f * MC_SR_INV);
            s->l.phase = mc_fraction(next_beat * cycles1);
            s->r.phase = (mode == MC_TRUE || mode == MC_DUAL)
                ? s->l.phase : mc_fraction(next_beat * cycles2);
        } else {
            s->l.phase = phase_l;
            s->r.phase = (mode == MC_TRUE || mode == MC_DUAL) ? phase_l : phase_r;
        }
    }
}


int ZDL_GetLabel_0(unsigned int value, char *out)
{
    float rate = mc_rate_hz((float)(value > 100u ? 100u : value) * 0.01f);
    int tenths = (int)(rate * 10.0f + 0.5f);
    out[0] = (char)('0' + tenths / 10u);
    out[1] = '.';
    out[2] = (char)('0' + tenths % 10u);
    out[3] = 'H';
    out[4] = 'z';
    out[5] = 0;
    return 5;
}

int ZDL_GetLabel_2(unsigned int value, char *out)
{
    float rate = mc_rate_hz((float)(value > 100u ? 100u : value) * 0.01f);
    int tenths = (int)(rate * 10.0f + 0.5f);
    out[0] = (char)('0' + tenths / 10u);
    out[1] = '.';
    out[2] = (char)('0' + tenths % 10u);
    out[3] = 'H';
    out[4] = 'z';
    out[5] = 0;
    return 5;
}

int ZDL_GetLabel_1(unsigned int value, char *out)
{
    const char *label = value == 0u ? "True" :
                        value == 1u ? "Dual" :
                        value == 2u ? "Wide" : "Split";
    unsigned int i;
    for (i = 0u; i < 5u && label[i]; ++i) out[i] = label[i];
    out[i] = 0;
    return (int)i;
}

int ZDL_GetLabel_3(unsigned int value, char *out)
{
    const char *label = value == 0u ? "Free" :
                        value == 1u ? "1/2x" :
                        value == 2u ? "1x" : "2x";
    unsigned int i;
    for (i = 0u; i < 5u && label[i]; ++i) out[i] = label[i];
    out[i] = 0;
    return (int)i;
}

int ZDL_GetLabel_4(unsigned int value, char *out)
{
    const char *label = value ? "Flip" : "Norm";
    out[0] = label[0]; out[1] = label[1]; out[2] = label[2];
    out[3] = label[3]; out[4] = 0;
    return 4;
}
