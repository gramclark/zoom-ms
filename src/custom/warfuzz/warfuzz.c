/* Original stereo fuzz approximation at 44.1 kHz, not a circuit model. */
#include <stdint.h>
#include "zoom_params.h"

#define MAGIC 0x57465a32u
#define CEILING 0.94f

typedef struct {
    float bass, tone, dc_in, dc_out;
} Channel;

typedef struct {
    unsigned magic;
    float fuzz, tone, level, mix, limiter;
    Channel ch[2];
} WarState;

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

ZOOM_ALWAYS_INLINE(recip)
static inline float recip(float x)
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

ZOOM_ALWAYS_INLINE(process_channel)
static inline float process_channel(Channel *s, float x, float fuzz, float tone)
{
    float shaped, low, high, out;
    x = bound(x, 4.0f);
    s->bass += 0.012f * (x - s->bass);
    shaped = clip((x - 0.35f * s->bass) * (1.5f + 32.0f * fuzz * fuzz));
    shaped = clip(shaped * (1.0f + 2.0f * fuzz));
    s->tone += 0.055f * (shaped - s->tone);
    low = s->tone;
    high = shaped - low;
    shaped = (1.25f - 0.85f * tone) * low + (0.12f + 1.15f * tone) * high;
    out = shaped - s->dc_in + 0.995f * s->dc_out;
    s->dc_in = shaped;
    s->dc_out = out;
    return out;
}

#pragma CODE_SECTION(Fx_DLY_WarFuzz, ".audio")
void Fx_DLY_WarFuzz(uintptr_t *ctx)
{
    float *p = (float *)ctx[1], *fx = (float *)ctx[5];
    uintptr_t *desc = (uintptr_t *)ctx[3], base, end;
    unsigned *src = (unsigned *)ctx[12], *dst = *(unsigned **)ctx[11];
    float fuzz, tone, level, mix;
    WarState *s;
    unsigned i, ch;
    *dst = *src;
    if (p[0] < 0.5f || !desc) return;
    base = desc[0]; end = desc[1];
    if (!base || end <= base) return;
    base += (8u - (base & 7u)) & 7u;
    if (base > end || end - base < sizeof(WarState)) return;
    s = (WarState *)base;
    fuzz = zoom_param_norm01(p[5], 0.55f);
    tone = zoom_param_norm01(p[6], 0.50f);
    level = zoom_param_norm01(p[7], 0.25f);
    mix = zoom_param_norm01(p[8], 1.0f);
    if (s->magic != MAGIC) {
        s->magic = MAGIC;
        s->fuzz = fuzz; s->tone = tone; s->level = level; s->mix = mix;
        s->limiter = 1.0f;
        for (ch = 0; ch < 2; ++ch) {
            s->ch[ch].bass = 0.0f; s->ch[ch].tone = 0.0f;
            s->ch[ch].dc_in = 0.0f; s->ch[ch].dc_out = 0.0f;
        }
    }
    for (i = 0; i < 8u; ++i) {
        float left, right, dry_l, dry_r, peak, other, required, gain;
        s->fuzz += 0.002f * (fuzz - s->fuzz);
        s->tone += 0.002f * (tone - s->tone);
        s->level += 0.002f * (level - s->level);
        s->mix += 0.002f * (mix - s->mix);
        if (s->mix - mix < 0.00005f && mix - s->mix < 0.00005f)
            s->mix = mix;
        gain = 2.0f * s->level * s->level;
        dry_l = bound(fx[i], 4.0f);
        dry_r = bound(fx[i + 8u], 4.0f);
        left = process_channel(&s->ch[0], dry_l, s->fuzz, s->tone) * gain;
        right = process_channel(&s->ch[1], dry_r, s->fuzz, s->tone) * gain;
        left = left * s->mix + dry_l * (1.0f - s->mix);
        right = right * s->mix + dry_r * (1.0f - s->mix);
        peak = left < 0.0f ? -left : left;
        other = right < 0.0f ? -right : right;
        if (other > peak) peak = other;
        if (peak > CEILING) {
            required = CEILING * recip(peak);
            if (required < s->limiter) s->limiter = required;
        } else {
            s->limiter += 0.002f * (1.0f - s->limiter);
        }
        fx[i] = bound(left * s->limiter, CEILING);
        fx[i + 8u] = bound(right * s->limiter, CEILING);
    }
}
