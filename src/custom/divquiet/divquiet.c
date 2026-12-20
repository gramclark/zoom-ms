#include <stdint.h>
#include "zoom_params.h"

#define MAGIC 0x44515131u

typedef struct {
    unsigned magic;
    float envelope, gain, mix;
} DivQuietState;

ZOOM_ALWAYS_INLINE(reciprocal)
static inline float reciprocal(float x)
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

#pragma CODE_SECTION(Fx_DLY_DivQuiet, ".audio")
void Fx_DLY_DivQuiet(uintptr_t *ctx)
{
    const float *p = (const float *)ctx[1];
    float *fx = (float *)ctx[5], *dry = (float *)ctx[4];
    uintptr_t *desc = (uintptr_t *)ctx[3], base, end;
    unsigned *src = (unsigned *)ctx[12], *dst = *(unsigned **)ctx[11];
    float left = zoom_param_norm01(p[5], 1.0f);
    float right = zoom_param_norm01(p[6], 0.0f);
    float threshold = zoom_param_norm01(p[7], 0.0f);
    float decay = zoom_param_norm01(p[8], 0.5f);
    float depth = zoom_param_norm01(p[9], 0.8f);
    float mix = zoom_param_norm01(p[10], 1.0f);
    float on = zoom_clamp01(p[0]);
    float threshold_level = 0.0003f + 0.1f * threshold * threshold;
    float inverse = reciprocal(threshold_level);
    float close_rate = 0.00045f * reciprocal(1.0f + 19.0f * decay * decay);
    DivQuietState *s = 0;
    unsigned i;

    *dst = *src;
    if (desc) {
        base = desc[0]; end = desc[1];
        if (base && end > base) {
            base += (8u - (base & 7u)) & 7u;
            if (base <= end && end - base >= sizeof(DivQuietState))
                s = (DivQuietState *)base;
        }
    }
    if (s && s->magic != MAGIC) {
        s->magic = MAGIC;
        s->envelope = 0.0f;
        s->gain = 1.0f;
        s->mix = mix;
    }
    for (i = 0; i < 8u; ++i) {
        float l = fx[i], r = fx[i + 8u], reduction = 1.0f;
        dry[i] = l * on;
        dry[i + 8u] = r;
        if (s) {
            float magnitude = l < 0.0f ? -l : l;
            float env_rate = magnitude > s->envelope ? 0.04f : 0.0005f;
            float target = 1.0f;
            s->envelope += env_rate * (magnitude - s->envelope);
            if (threshold > 0.0f && on > 0.0f) {
                float fraction = zoom_clamp01(s->envelope * inverse);
                float minimum = 1.0f - 0.99f * depth;
                target = minimum + (1.0f - minimum) * fraction * fraction;
            }
            s->gain += (target > s->gain ? 0.04f : close_rate) * (target - s->gain);
            s->mix += 0.002f * (mix - s->mix);
            reduction = 1.0f + s->mix * (s->gain - 1.0f);
        }
        fx[i] = l * left * reduction;
        fx[i + 8u] = r * right;
    }
}
