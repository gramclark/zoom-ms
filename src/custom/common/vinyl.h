/* Small modulated delay and noise source for original vinyl-style coloration. */
#ifndef VINYL_H
#define VINYL_H
#include <stdint.h>
#include "zoom_params.h"

#define VINYL_LEN 128u
#define VINYL_MASK (VINYL_LEN - 1u)

typedef struct {
    float buffer[VINYL_LEN];
    float filtered;
} VinylChannel;

typedef struct {
    unsigned pos, rng;
    float wow_phase, flutter_phase;
} VinylClock;

ZOOM_ALWAYS_INLINE(vinyl_init_channel)
static inline void vinyl_init_channel(VinylChannel *ch)
{
    unsigned i;
    for (i = 0; i < VINYL_LEN; ++i) ch->buffer[i] = 0.0f;
    ch->filtered = 0.0f;
}

ZOOM_ALWAYS_INLINE(vinyl_init_clock)
static inline void vinyl_init_clock(VinylClock *clock)
{
    clock->pos = 0u;
    clock->rng = 0x7349abcdu;
    clock->wow_phase = clock->flutter_phase = 0.0f;
}

ZOOM_ALWAYS_INLINE(vinyl_triangle)
static inline float vinyl_triangle(float phase)
{
    return phase < 0.5f ? 4.0f * phase - 1.0f : 3.0f - 4.0f * phase;
}

ZOOM_ALWAYS_INLINE(vinyl_advance)
static inline float vinyl_advance(VinylClock *clock, float wow)
{
    float modulation;
    clock->wow_phase += 0.555f / 44100.0f;
    if (clock->wow_phase >= 1.0f) clock->wow_phase -= 1.0f;
    clock->flutter_phase += 5.2f / 44100.0f;
    if (clock->flutter_phase >= 1.0f) clock->flutter_phase -= 1.0f;
    modulation = 12.0f * vinyl_triangle(clock->wow_phase) +
                 3.0f * vinyl_triangle(clock->flutter_phase);
    return 32.0f + wow * modulation;
}

ZOOM_ALWAYS_INLINE(vinyl_sample)
static inline float vinyl_sample(VinylChannel *ch, unsigned pos, float input,
                                 float delay, float lofi, float noise)
{
    unsigned whole = (unsigned)(int)delay;
    float frac = delay - (float)whole;
    float a, b, sample, shaped;
    ch->buffer[pos] = input;
    a = ch->buffer[(pos - whole) & VINYL_MASK];
    b = ch->buffer[(pos - whole - 1u) & VINYL_MASK];
    sample = a + frac * (b - a);
    ch->filtered += (0.90f - 0.72f * lofi) * (sample - ch->filtered);
    sample += lofi * (ch->filtered - sample);
    shaped = sample * (1.0f + 1.5f * lofi);
    if (shaped > 1.0f) shaped = 1.0f;
    if (shaped < -1.0f) shaped = -1.0f;
    shaped = shaped * (1.5f - 0.5f * shaped * shaped);
    return sample + lofi * (shaped - sample) + lofi * noise;
}

ZOOM_ALWAYS_INLINE(vinyl_noise)
static inline float vinyl_noise(VinylClock *clock)
{
    clock->rng = clock->rng * 1664525u + 1013904223u;
    return ((float)(clock->rng >> 16) * (1.0f / 32768.0f) - 1.0f) * 0.00015f;
}

ZOOM_ALWAYS_INLINE(vinyl_tick)
static inline void vinyl_tick(VinylClock *clock)
{
    clock->pos = (clock->pos + 1u) & VINYL_MASK;
}
#endif
