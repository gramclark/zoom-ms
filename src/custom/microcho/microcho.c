/* MicroCho v4: preserve the v3 yellow Micro Chorus voicing while adding
 * stereo routing, independent Rate 2 and MIDISTOMP tempo synchronization.
 *
 * The fixed voicing values and interpolation below are carried forward from
 * v3. Those values were adapted from an M234-inspired open-source chorus and
 * are not claimed to be measured from a yellow Micro Chorus.
 */
#include <stdint.h>
#include "zoom_params.h"
#include "zmt.h"

#define MC_MAGIC 0x4D434834u
#define MC_LEN   2048u
#define MC_MASK  (MC_LEN - 1u)

/* v3 voicing: approximately 13.5 ms center, +/- 1 ms sweep. */
#define MC_CENTER 595.0f
#define MC_SWEEP  44.0f
#define MC_TONE   0.46f
#define MC_DRY    0.85f
#define MC_WET    0.425f
#define MC_SR     44100.0f
#define MC_SR_INV 0.000022675737f
#define MC_BEAT_INV 0.016666667f
#define MC_BPM_120_INV 0.008333333333f

#define MC_TRUE  0u
#define MC_DUAL  1u
#define MC_WIDE  2u
#define MC_SPLIT 3u

typedef struct {
    float phase, lp, lp2;
    float buf[MC_LEN];
} McVoice;

typedef struct {
    unsigned int magic, clear, write;
    McVoice l, r;
    ZtSync zt;
    float beat_epoch, last_beats;
} McState;

ZOOM_ALWAYS_INLINE(mc_fraction)
static inline float mc_fraction(float x)
{
    int whole = (int)x;
    return x - (float)whole;
}

ZOOM_ALWAYS_INLINE(mc_rate_hz)
static inline float mc_rate_hz(float n)
{
    /* Logarithmic MXR-inspired range: 0.5 Hz at minimum, 2 Hz at noon,
       and 8 Hz at maximum. A small table avoids a runtime pow/exp call. */
    static const float rates[17] = {
        0.5000f, 0.5946f, 0.7071f, 0.8409f, 1.0000f,
        1.1892f, 1.4142f, 1.6818f, 2.0000f, 2.3784f,
        2.8284f, 3.3636f, 4.0000f, 4.7568f, 5.6569f,
        6.7272f, 8.0000f
    };
    float position = zoom_clamp01(n) * 16.0f;
    unsigned int index = (unsigned int)position;
    float fraction;
    if (index >= 16u) return 8.0f;
    fraction = position - (float)index;
    return rates[index] + fraction * (rates[index + 1u] - rates[index]);
}

ZOOM_ALWAYS_INLINE(mc_rate2_hz)
static inline float mc_rate2_hz(float rate1, float rate2, unsigned int sync)
{
    if (sync == 1u) return rate1 * 0.5f;
    if (sync == 2u) return rate1;
    if (sync == 3u) return rate1 * 2.0f;
    return rate2;
}

ZOOM_ALWAYS_INLINE(mc_voice)
static inline float mc_voice(McVoice *v, unsigned int w, float in, float phase)
{
    float tri, delay, frac, p0, p1, p2, p3, c1, c2, c3, x;
    unsigned int rd;
    int whole;

    v->buf[w & MC_MASK] = in;
    v->phase = phase;
    tri = phase < 0.5f ? 4.0f * phase - 1.0f
                       : 3.0f - 4.0f * phase;
    tri *= 1.5f - 0.5f * tri * tri;
    delay = MC_CENTER + MC_SWEEP * tri;
    whole = (int)delay;
    frac = 1.0f - (delay - (float)whole);
    rd = w - (unsigned int)whole - 1u;

    /* v3 four-point Hermite interpolation. */
    p0 = v->buf[(rd - 1u) & MC_MASK];
    p1 = v->buf[rd & MC_MASK];
    p2 = v->buf[(rd + 1u) & MC_MASK];
    p3 = v->buf[(rd + 2u) & MC_MASK];
    c1 = 0.5f * (p2 - p0);
    c2 = p0 - 2.5f * p1 + 2.0f * p2 - 0.5f * p3;
    c3 = 0.5f * (p3 - p0) + 1.5f * (p1 - p2);
    x = ((c3 * frac + c2) * frac + c1) * frac + p1;

    v->lp += MC_TONE * (x - v->lp);
    v->lp2 += MC_TONE * (v->lp - v->lp2);
    return MC_DRY * in + MC_WET * v->lp2;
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
    float rate1, rate2, cycles1, cycles2, bpm, beats;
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
        s->l.lp = s->r.lp = 0.0f;
        s->l.lp2 = s->r.lp2 = 0.0f;
        zt_init(&s->zt);
        s->beat_epoch = 0.0f;
        s->last_beats = 0.0f;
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

    /* Match the v3 parameter scaling and retain its Rate default of 30. */
    rate1 = mc_rate_hz(zoom_param_norm01(params[5], 0.50f));
    mode_i = (int)(zoom_param_norm01(params[6], 0.0f) * 3.0f + 0.5f);
    if (mode_i > (int)MC_SPLIT) mode_i = (int)MC_SPLIT;
    if (mode_i < 0) mode_i = 0;
    mode = (unsigned int)mode_i;
    rate2 = mc_rate_hz(zoom_param_norm01(params[7], 0.50f));
    sync_i = (int)(zoom_param_norm01(params[8], 2.0f / 3.0f) * 3.0f + 0.5f);
    if (sync_i > 3) sync_i = 3;
    if (sync_i < 0) sync_i = 0;
    sync = (unsigned int)sync_i;
    phase_flip = zoom_param_norm01(params[9], 0.0f) >= 0.5f ? 1u : 0u;
    rate2 = mc_rate2_hz(rate1, rate2, sync);

    cycles1 = rate1 * 0.5f;
    cycles2 = rate2 * 0.5f;

    /* Initialize the ring over several audio blocks, as in v3. */
    if (s->clear < MC_LEN) {
        unsigned int k, stop = s->clear + 256u;
        if (stop > MC_LEN) stop = MC_LEN;
        for (k = s->clear; k < stop; ++k) {
            s->l.buf[k] = 0.0f;
            s->r.buf[k] = 0.0f;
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
        unsigned int w = s->write;

        if (mode == MC_TRUE || mode == MC_DUAL) phase_r = phase_l;

        for (i = 0u; i < 8u; ++i) {
            float in_l = fx[i];
            float in_r = (mode == MC_DUAL || mode == MC_WIDE) ? in_l : fx[i + 8u];
            float p_l, p_r, out_l, out_r;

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

            out_l = mc_voice(&s->l, w, in_l, p_l);
            out_r = mc_voice(&s->r, w, in_r, p_r);
            if (mode == MC_DUAL) out_r = out_l;
            if (phase_flip) out_r = -out_r;
            fx[i] = out_l;
            fx[i + 8u] = out_r;

            ++w;
        }
        s->write = w;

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
    unsigned int tenths = (unsigned int)(rate * 10.0f + 0.5f);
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
    unsigned int tenths = (unsigned int)(rate * 10.0f + 0.5f);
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
    out[3] = 0;
    return 3;
}
