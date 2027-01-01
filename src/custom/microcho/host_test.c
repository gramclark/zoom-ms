#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

#include "microcho.c"

typedef struct {
    McState state;
    uintptr_t desc[2], ctx[13];
    float params[14], audio[16];
    unsigned int source, dest, *dest_ptr;
} Host;

static void init(Host *h, unsigned int mode, unsigned int sync)
{
    unsigned int i;
    memset(h, 0, sizeof(*h));
    h->desc[0] = (uintptr_t)&h->state;
    h->desc[1] = h->desc[0] + sizeof(h->state);
    h->source = 123u;
    h->dest_ptr = &h->dest;
    h->ctx[1] = (uintptr_t)h->params;
    h->ctx[3] = (uintptr_t)h->desc;
    h->ctx[5] = (uintptr_t)h->audio;
    h->ctx[11] = (uintptr_t)&h->dest_ptr;
    h->ctx[12] = (uintptr_t)&h->source;
    h->params[0] = 1.0f;
    h->params[5] = 0.3f;
    h->params[6] = (float)mode * 0.01f;
    h->params[7] = 0.8f;
    h->params[8] = (float)sync * 0.01f;
    h->params[12] = 0.5f;
    for (i = 0; i < 8; ++i) Fx_DLY_MicroCho(h->ctx);
    assert(h->state.clear == MC_CLEAR_LEN && h->dest == h->source);
}

static void block(Host *h, float left, float right)
{
    unsigned int i;
    for (i = 0; i < 8; ++i) {
        h->audio[i] = left;
        h->audio[i + 8] = right;
    }
    Fx_DLY_MicroCho(h->ctx);
}

static float tone_rms(float lofi, float frequency)
{
    Host h;
    float sum = 0.0f;
    unsigned int j, k;
    init(&h, MC_SPLIT, 0);
    h.params[12] = 0.0f;
    h.params[13] = lofi;
    for (j = 0; j < 8000; ++j) {
        for (k = 0; k < 8; ++k) {
            h.audio[k] = 0.2f * sinf(6.28318530718f * frequency * (float)(8 * j + k) * MC_SR_INV);
            h.audio[k + 8] = 0.0f;
        }
        Fx_DLY_MicroCho(h.ctx);
        if (j >= 6000) {
            for (k = 0; k < 8; ++k) {
                sum += h.audio[k] * h.audio[k];
                assert(h.audio[k + 8] == 0.0f);
            }
        }
    }
    return sqrtf(sum / 16000.0f);
}

int main(void)
{
    Host a, b, c;
    unsigned int mode, sync, i;
    float rate1 = mc_rate_hz(0.3f), rate2 = mc_rate_hz(0.8f);
    char label[16];

    assert(sizeof(McState) <= 16384u);
    for (mode = 0; mode < 5; ++mode)
        for (i = 0; i < 32; ++i)
            assert(mc_delay_ms_table[mode][i] * 44.1f + 3.0f < (float)MC_LEN);
    assert(192u + 48u + 5u + 1u < MC_LOFI_LEN);

    for (mode = 0; mode < 4; ++mode) {
        for (sync = 0; sync < 4; ++sync) {
            float expected = mode < 2 ? rate1 : mc_rate2_hz(rate1, rate2, sync);
            init(&a, mode, sync);
            block(&a, 0.1f, 0.2f);
            assert(fabsf(a.state.l.phase - rate1 * 8.0f * MC_SR_INV) < 1e-7f);
            assert(fabsf(a.state.r.phase - expected * 8.0f * MC_SR_INV) < 1e-7f);
            if (mode == MC_DUAL) assert(a.audio[0] == a.audio[8]);
            if (mode == MC_TRUE || mode == MC_SPLIT) assert(a.audio[8] > a.audio[0]);
            if (mode == MC_WIDE) assert(a.audio[0] == a.audio[8]);
        }
    }

    /* Right polarity uses the real 0.01 switch value. */
    init(&a, MC_SPLIT, 0);
    init(&b, MC_SPLIT, 0);
    b.params[9] = 0.01f;
    for (i = 0; i < 100; ++i) {
        block(&a, 0.1f, 0.2f);
        block(&b, 0.1f, 0.2f);
        assert(a.audio[0] == b.audio[0]);
        assert(a.audio[8] == -b.audio[8]);
    }
    assert(ZDL_GetLabel_4(0, label) == 4 && !strcmp(label, "Norm"));
    assert(ZDL_GetLabel_4(1, label) == 4 && !strcmp(label, "Flip"));

    /* In linked modes the unused Rate2 knob cannot alter the right voice. */
    for (mode = 0; mode < 4; ++mode) {
        for (sync = 1; sync < 4; ++sync) {
            init(&a, mode, sync);
            init(&b, mode, sync);
            b.params[7] = 0.1f;
            for (i = 0; i < 500; ++i) {
                block(&a, 0.1f, 0.2f);
                block(&b, 0.1f, 0.2f);
                assert(a.audio[8] == b.audio[8]);
            }
        }
    }
    init(&a, MC_TRUE, 0);
    init(&b, MC_TRUE, 0);
    b.params[7] = 0.1f;
    for (i = 0; i < 500; ++i) {
        block(&a, 0.1f, 0.2f);
        block(&b, 0.1f, 0.2f);
        assert(a.audio[8] == b.audio[8]);
    }
    init(&a, MC_SPLIT, 0);
    init(&b, MC_SPLIT, 0);
    b.params[7] = 0.1f;
    for (i = 0; i < 500; ++i) {
        block(&a, 0.1f, 0.2f);
        block(&b, 0.1f, 0.2f);
    }
    assert(fabsf(a.state.r.phase - b.state.r.phase) > 0.01f);
    assert(fabsf(mc_rate_hz(mc_rate_knob(rate1 * 2.0f)) - rate1 * 2.0f) < 0.01f);

    /* At 50 the model's original dry + wet gains are preserved. */
    init(&a, MC_SPLIT, 0);
    init(&b, MC_SPLIT, 0);
    init(&c, MC_SPLIT, 0);
    a.params[12] = 0.0f;
    c.params[12] = 1.0f;
    for (i = 0; i < 5000; ++i) {
        float sample = 0.1f * sinf((float)i * 0.37f);
        block(&a, sample, -sample);
        block(&b, sample, -sample);
        block(&c, sample, -sample);
    }
    assert(fabsf(b.audio[0] - a.audio[0] - c.audio[0]) < 1e-5f);
    assert(fabsf(b.audio[8] - a.audio[8] - c.audio[8]) < 1e-5f);

    /* Dry stereo follows the measured output filter independently per side. */
    init(&a, MC_SPLIT, 0);
    a.params[12] = 0.0f;
    a.state.mix = 0.0f;
    block(&a, 1.0f, 0.0f);
    assert(fabsf(a.audio[0] - 0.89f * 0.98f) < 1e-6f);
    assert(a.audio[8] == 0.0f);
    block(&a, 0.0f, 0.0f);
    assert(fabsf(a.audio[0] - 0.98f * (1.0f - powf(0.11f, 8.0f)) * 0.11f) < 1e-6f);

    init(&a, MC_SPLIT, 0);
    a.params[12] = 0.0f;
    for (i = 0; i < 5000; ++i) block(&a, 0.17f, -0.29f);
    assert(fabsf(a.audio[0] - 0.98f * 0.17f) < 1e-5f);
    assert(fabsf(a.audio[8] + 0.98f * 0.29f) < 1e-5f);

    /* Stock patch tempo scales the free-running chorus, even without MIDI. */
    zt_tempo_host = 120;
    init(&a, MC_SPLIT, 0);
    block(&a, 0.0f, 0.0f);
    zt_tempo_host = 150;
    init(&b, MC_SPLIT, 0);
    block(&b, 0.0f, 0.0f);
    assert(fabsf(b.state.l.phase / a.state.l.phase - 1.25f) < 1e-5f);
    zt_tempo_host = 0;

    /* Full-depth pan reaches both sides and takes approximately 25 seconds. */
    init(&a, MC_SPLIT, 0);
    a.params[12] = 0.0f;
    a.params[11] = 1.0f;
    for (i = 0; i < 5000; ++i) block(&a, 1.0f, 1.0f);
    a.state.pan_phase = 0x40000000u;
    for (i = 0; i < 34453; ++i) block(&a, 1.0f, 1.0f);
    assert(a.audio[0] < 0.01f && a.audio[8] > 0.97f);
    for (i = 0; i < 68906; ++i) block(&a, 1.0f, 1.0f);
    assert(a.audio[0] > 0.97f && a.audio[8] < 0.01f);
    for (i = 0; i < 34453; ++i) block(&a, 1.0f, 1.0f);
    assert(fabsf((float)(int)a.state.pan_phase * 0.0000000004656612873f - 0.5f) < 0.002f);

    /* LoFi=0 reproduces samples captured from the pre-LoFi implementation. */
    {
        static const struct { unsigned int block; float left, right; } golden[] = {
            {9, 0.0701966286f, -0.162996024f},
            {100, -0.167473927f, -0.153993189f},
            {500, -0.190206259f, 0.110185817f},
            {999, -0.133573264f, 0.0435973592f}
        };
        unsigned int j, k, checkpoint = 0;
        init(&a, MC_SPLIT, 0);
        for (j = 0; j < 1000; ++j) {
            for (k = 0; k < 8; ++k) {
                unsigned int n = 8 * j + k;
                a.audio[k] = (float)((int)(n % 97u) - 48) * 0.003f;
                a.audio[k + 8] = (float)((int)(n % 71u) - 35) * 0.005f;
            }
            Fx_DLY_MicroCho(a.ctx);
            if (j == golden[checkpoint].block) {
                assert(fabsf(a.audio[0] - golden[checkpoint].left) < 1e-6f);
                assert(fabsf(a.audio[8] - golden[checkpoint].right) < 1e-6f);
                ++checkpoint;
            }
        }
        assert(checkpoint == 4);
    }

    /* LoFi darkens independently routed audio, increasingly with the knob. */
    {
        float low0 = tone_rms(0.0f, 200.0f), high0 = tone_rms(0.0f, 6000.0f);
        float low50 = tone_rms(0.5f, 200.0f), high50 = tone_rms(0.5f, 6000.0f);
        float low100 = tone_rms(1.0f, 200.0f), high100 = tone_rms(1.0f, 6000.0f);
        assert(high50 / low50 < high0 / low0 * 0.9f);
        assert(high100 / low100 < high50 / low50 * 0.6f);
    }

    /* Stronger signals sag more, without overshoot or cross-channel leakage. */
    init(&a, MC_SPLIT, 0);
    init(&b, MC_SPLIT, 0);
    a.params[12] = b.params[12] = 0.0f;
    a.params[13] = b.params[13] = 1.0f;
    for (i = 0; i < 5000; ++i) {
        block(&a, 0.1f, 0.0f);
        block(&b, 1.5f, 0.0f);
        assert(isfinite(b.audio[0]));
        if (i > 1000) assert(fabsf(b.audio[0]) <= 1.5f);
        assert(a.audio[8] == 0.0f && b.audio[8] == 0.0f);
    }
    assert(b.audio[0] / 1.5f < a.audio[0] / 0.1f * 0.75f);
    assert(b.audio[0] > 0.0f && b.audio[0] < 1.0f);

    /* Slow modulation changes the phase of a periodic signal. */
    init(&a, MC_SPLIT, 0);
    a.params[12] = 0.0f;
    a.params[13] = 1.0f;
    {
        float first = 0.0f, later = 0.0f;
        unsigned int j, k;
        for (j = 0; j < 12000; ++j) {
            for (k = 0; k < 8; ++k) {
                unsigned int n = 8 * j + k;
                a.audio[k] = 0.2f * sinf(6.28318530718f * (float)(n % 100u) * 0.01f);
                a.audio[k + 8] = 0.0f;
            }
            Fx_DLY_MicroCho(a.ctx);
            if (j == 5000) first = a.audio[0];
            if (j == 10500) later = a.audio[0];
        }
        assert(fabsf(first - later) > 0.001f);
    }

    /* Each modulation oscillator independently affects the delayed sound. */
    for (mode = 0; mode < 2; ++mode) {
        float max_diff = 0.0f;
        unsigned int j, k;
        init(&a, MC_SPLIT, 0);
        init(&b, MC_SPLIT, 0);
        a.params[12] = b.params[12] = 0.0f;
        a.params[13] = b.params[13] = 1.0f;
        for (j = 0; j < 5000; ++j) {
            if (j == 3000) {
                if (mode == 0) b.state.wow_phase ^= 0x40000000u;
                else b.state.flutter_phase ^= 0x40000000u;
            }
            for (k = 0; k < 8; ++k) {
                float x = 0.3f * sinf(6.28318530718f * 2000.0f * (float)(8 * j + k) * MC_SR_INV);
                a.audio[k] = b.audio[k] = x;
                a.audio[k + 8] = b.audio[k + 8] = 0.0f;
            }
            Fx_DLY_MicroCho(a.ctx);
            Fx_DLY_MicroCho(b.ctx);
            if (j >= 3000) {
                float diff = fabsf(a.audio[0] - b.audio[0]);
                if (diff > max_diff) max_diff = diff;
            }
        }
        assert(max_diff > 0.01f);
    }

    /* Automation fades in and returns bit-for-bit to LoFi-off output. */
    init(&a, MC_SPLIT, 0);
    init(&b, MC_SPLIT, 0);
    for (i = 0; i < 1000; ++i) {
        block(&a, 0.1f, -0.2f);
        block(&b, 0.1f, -0.2f);
    }
    a.params[13] = 1.0f;
    for (i = 0; i < 3000; ++i) block(&a, 0.1f, -0.2f);
    for (i = 0; i < 3000; ++i) block(&b, 0.1f, -0.2f);
    a.params[13] = 0.0f;
    for (i = 0; i < 3000; ++i) {
        block(&a, 0.1f, -0.2f);
        block(&b, 0.1f, -0.2f);
    }
    assert(a.state.lofi == 0.0f);
    assert(a.audio[0] == b.audio[0] && a.audio[8] == b.audio[8]);

    /* Turning LoFi on or off does not jump on a steady input. */
    init(&a, MC_SPLIT, 0);
    a.params[12] = 0.0f;
    for (i = 0; i < 5000; ++i) block(&a, 0.2f, -0.2f);
    {
        float previous = a.audio[7];
        unsigned int j, k;
        for (j = 0; j < 6000; ++j) {
            a.params[13] = j < 3000 ? 1.0f : 0.0f;
            block(&a, 0.2f, -0.2f);
            for (k = 0; k < 8; ++k) {
                assert(fabsf(a.audio[k] - previous) < 0.003f);
                previous = a.audio[k];
            }
        }
    }
    puts("MrCho host tests passed");
    return 0;
}
