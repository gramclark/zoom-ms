/* MicroCho: MXR Micro Chorus-inspired BBD chorus for the Zoom MS-70CDR.
 *
 * MIDISTOMP is the tempo and transport authority. The Rate controls set
 * cycles per beat, calibrated to the yellow Micro Chorus' approximate
 * 0.1-5 Hz range at 120 BPM. Thus the original Rate range is retained at
 * 120 BPM while the modulation follows tap/patch tempo and MIDI clock.
 *
 * Stereo modes:
 *   0 True: L and R remain separate, same modulation rate.
 *   1 Dual: process L and copy the same chorus to both outputs.
 *   2 Wide: mono L input, independent L/R rates.
 *   3 Split: independent stereo L/R inputs and rates.
 *
 * R2 Sync: Free uses the Rate2 control. Other settings derive Rate2 from
 * Rate1 at 1/2x, 1x or 2x. Rate2 is used only in Wide and Split modes.
 *
 * The R Phase control inverts the complete right output after dry/wet mix.
 * This is polarity inversion, not an LFO phase offset.
 *
 * DSP uses a pair of short modulated delay lines, interpolated reads and
 * restrained pre/post filtering to approximate BBD bandwidth. It is an
 * original approximation, not a circuit-accurate clone.
 */
#include <stdint.h>
#include "zoom_params.h"
#include "zmt.h"

#define MC_MAGIC 0x4D434834u
#define MC_RING_SIZE 2048u
#define MC_RING_MASK (MC_RING_SIZE - 1u)
#define MC_MAX_READ 642u
#define MC_BASE_DELAY 595.35f       /* 13.5 ms at 44.1 kHz */
#define MC_SWEEP 44.1f              /* +/- 1 ms */
#define MC_SR 44100.0f

typedef struct {
    unsigned magic;
    unsigned write_pos;
    unsigned valid_samples;
    float phase[2];
    float pre_lp[2];
    float post_lp[2];
    ZtSync transport;
    float delay[2][MC_RING_SIZE];
} MicroChoState;

ZOOM_ALWAYS_INLINE(mc_clamp01)
static inline float mc_clamp01(float x)
{
    if (!(x > 0.0f)) return 0.0f;
    return x > 1.0f ? 1.0f : x;
}

ZOOM_ALWAYS_INLINE(mc_rate_hz_at_120)
static inline float mc_rate_hz_at_120(float n)
{
    /* Quadratic taper: fine control at slow chorus rates. */
    return 0.1f + 4.9f * n * n;
}

ZOOM_ALWAYS_INLINE(mc_fraction)
static inline float mc_fraction(float x)
{
    int whole = (int)x;
    return x - (float)whole;
}

ZOOM_ALWAYS_INLINE(mc_sine)
static inline float mc_sine(float phase)
{
    float x = phase < 0.5f ? 4.0f * phase - 1.0f : 3.0f - 4.0f * phase;
    float x2 = x * x;
    /* Polynomial approximation to sin(pi*x/2), avoiding libm and tables. */
    return x * (1.5707288f + x2 * (-0.6459641f + x2 * 0.0796926f));
}

ZOOM_ALWAYS_INLINE(mc_read_delay)
static inline float mc_read_delay(MicroChoState *s, unsigned channel,
                                  unsigned write_pos, float delay)
{
    unsigned whole = (unsigned)(int)delay;
    unsigned a = (write_pos - whole) & MC_RING_MASK;
    unsigned b = (a - 1u) & MC_RING_MASK;
    float frac = delay - (float)whole;
    float x = s->delay[channel][a];
    float y = s->delay[channel][b];
    return x + frac * (y - x);
}

ZOOM_ALWAYS_INLINE(mc_rate2)
static inline float mc_rate2(float rate1, float rate2, unsigned sync)
{
    if (sync == 1u) return rate1 * 0.5f;
    if (sync == 2u) return rate1;
    if (sync == 3u) return rate1 * 2.0f;
    return rate2;
}

ZOOM_ALWAYS_INLINE(mc_phase_for_block)
static inline float mc_phase_for_block(float beats, float bpm,
                                       float cycles_per_beat, unsigned sample)
{
    float beat = beats + (bpm * (1.0f / 60.0f)) *
                         ((float)sample * (1.0f / MC_SR));
    return mc_fraction(beat * cycles_per_beat);
}

#pragma CODE_SECTION(Fx_DLY_MicroCho, ".audio")
void Fx_DLY_MicroCho(uintptr_t *ctx)
{
    const float *params = (const float *)ctx[1];
    float *fx = (float *)ctx[5];
    uintptr_t *desc = (uintptr_t *)ctx[3];
    unsigned int *magic_src = (unsigned int *)ctx[12];
    unsigned int *magic_dst = *(unsigned int **)ctx[11];
    uintptr_t base, end;
    MicroChoState *s;
    float rate1, rate2_free, rate2, cycles1, cycles2, bpm, beats;
    unsigned mode, sync, phase_flip, i;
    int running, start;

    *magic_dst = *magic_src;
    if (!(params[0] >= 0.5f)) return;
    if (!desc) return;
    base = desc[0];
    end = desc[1];
    if (!base || end <= base) return;
    base += (8u - (base & 7u)) & 7u;
    if (end - base < sizeof(MicroChoState)) return;
    s = (MicroChoState *)base;

    if (s->magic != MC_MAGIC) {
        s->magic = MC_MAGIC;
        s->write_pos = 0u;
        s->valid_samples = 0u;
        s->phase[0] = 0.0f;
        s->phase[1] = 0.0f;
        s->pre_lp[0] = s->pre_lp[1] = 0.0f;
        s->post_lp[0] = s->post_lp[1] = 0.0f;
        zt_init(&s->transport);
    }

    rate1 = mc_rate_hz_at_120(zoom_param_norm01(params[5], 0.50f));
    mode = (unsigned)(int)(zoom_param_norm01(params[6], 0.0f) * 3.0f + 0.5f);
    if (mode > 3u) mode = 3u;
    rate2_free = mc_rate_hz_at_120(zoom_param_norm01(params[7], 0.50f));
    sync = (unsigned)(int)(zoom_param_norm01(params[8], 2.0f / 3.0f) * 3.0f + 0.5f);
    if (sync > 3u) sync = 3u;
    phase_flip = zoom_param_norm01(params[9], 0.0f) >= 0.5f ? 1u : 0u;
    rate2 = mc_rate2(rate1, rate2_free, sync);

    bpm = zt_update(&s->transport, (int *)&running, &beats, (int *)&start);
    /* MIDISTOMP's BPM is authoritative even when no MIDI clock is running:
       tap tempo and the saved patch tempo set the modulation speed. */
    cycles1 = rate1 * 0.5f;
    cycles2 = rate2 * 0.5f;
    if (start) {
        s->phase[0] = 0.0f;
        s->phase[1] = 0.0f;
    }

    for (i = 0u; i < 8u; ++i) {
        unsigned pos = s->write_pos;
        float in_l = fx[i];
        float in_r = fx[i + 8u];
        float src_l = in_l;
        float src_r = in_r;
        float p_l, p_r, mod_l, mod_r, wet_l, wet_r, out_l, out_r;
        float hz_scale = bpm * (1.0f / 120.0f);
        float inc_l = rate1 * hz_scale * (1.0f / MC_SR);
        float inc_r = rate2 * hz_scale * (1.0f / MC_SR);

        if (mode == 1u || mode == 2u) src_r = in_l;
        if (running) {
            p_l = mc_phase_for_block(beats, bpm, cycles1, i);
            p_r = mc_phase_for_block(beats, bpm, mode < 2u ? cycles1 : cycles2, i);
        } else {
            p_l = s->phase[0];
            p_r = s->phase[1];
        }
        mod_l = mc_sine(p_l);
        mod_r = mc_sine(p_r);

        /* BBD-like bandwidth limitation before the delay line. */
        s->pre_lp[0] += 0.43f * (src_l - s->pre_lp[0]);
        s->pre_lp[1] += 0.43f * (src_r - s->pre_lp[1]);
        s->delay[0][pos] = s->pre_lp[0];
        s->delay[1][pos] = s->pre_lp[1];
        if (s->valid_samples < MC_RING_SIZE) ++s->valid_samples;

        if (s->valid_samples >= MC_MAX_READ) {
            wet_l = mc_read_delay(s, 0u, pos, MC_BASE_DELAY + MC_SWEEP * mod_l);
            wet_r = mc_read_delay(s, 1u, pos, MC_BASE_DELAY + MC_SWEEP * mod_r);
        } else {
            wet_l = 0.0f;
            wet_r = 0.0f;
        }
        s->post_lp[0] += 0.72f * (wet_l - s->post_lp[0]);
        s->post_lp[1] += 0.72f * (wet_r - s->post_lp[1]);
        wet_l = s->post_lp[0];
        wet_r = s->post_lp[1];

        /* Fixed 50/50 dry/wet balance preserves the one-knob Micro Chorus layout. */
        out_l = 0.5f * src_l + 0.5f * wet_l;
        out_r = 0.5f * src_r + 0.5f * wet_r;
        if (mode == 1u) out_r = out_l;
        if (phase_flip) out_r = -out_r;
        fx[i] = out_l;
        fx[i + 8u] = out_r;

        if (!running) {
            s->phase[0] += inc_l;
            s->phase[1] += inc_r;
            if (s->phase[0] >= 1.0f) s->phase[0] -= 1.0f;
            if (s->phase[1] >= 1.0f) s->phase[1] -= 1.0f;
        }
        s->write_pos = (pos + 1u) & MC_RING_MASK;
    }

    if (running) {
        float next_beat = beats + bpm * (1.0f / 60.0f) * (8.0f / MC_SR);
        s->phase[0] = mc_fraction(next_beat * cycles1);
        s->phase[1] = mc_fraction(next_beat * (mode < 2u ? cycles1 : cycles2));
    }
}

int ZDL_GetLabel_1(unsigned value, char *out)
{
    const char *label;
    unsigned i;
    if (value == 0u) label = "True";
    else if (value == 1u) label = "Dual";
    else if (value == 2u) label = "Wide";
    else label = "Split";
    for (i = 0u; i < 5u && label[i]; ++i) out[i] = label[i];
    out[i] = 0;
    return (int)i;
}

int ZDL_GetLabel_3(unsigned value, char *out)
{
    const char *label;
    unsigned i;
    if (value == 0u) label = "Free";
    else if (value == 1u) label = "1/2x";
    else if (value == 2u) label = "1x";
    else label = "2x";
    for (i = 0u; i < 5u && label[i]; ++i) out[i] = label[i];
    out[i] = 0;
    return (int)i;
}

int ZDL_GetLabel_4(unsigned value, char *out)
{
    const char *label = value ? "Flip" : "Norm";
    out[0] = label[0]; out[1] = label[1]; out[2] = label[2];
    out[3] = 0;
    return 3;
}
