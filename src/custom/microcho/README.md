# MicroCho v4

MicroCho is an expanded stereo version of the original MicroCho v3 effect
for the original Zoom MS-70CDR. The v4 DSP preserves the v3 chorus voicing
and adds MIDISTOMP transport synchronization, four routing modes, a second
rate control and right-output polarity inversion.

## Preserved v3 sound

The following values and algorithms are retained from the uploaded v3 source:

- 13.5 ms center delay (595 samples at 44.1 kHz)
- Fixed +/- 1 ms delay sweep (44 samples)
- Near-sine LFO formed by rounding a triangle
- Four-point Hermite delay interpolation
- Two cascaded low-pass stages using the v3 coefficient
- 0.85 dry and 0.425 wet gains
- Logarithmic 0.5-8 Hz Rate range, with 0.5 Hz at minimum, 2 Hz at noon and 8 Hz at maximum

The v3 comments explicitly state that the delay, depth, LFO, filter and
interpolation choices were adapted from an M234-inspired open-source chorus
and were not measured from a yellow Micro Chorus. They remain the inherited
baseline, not a claim of circuit accuracy.

## Controls

- **Rate:** primary LFO rate, displayed in Hz from 0.5 to 8.0. The logarithmic taper places 2.0 Hz at noon. The value scales with the tempo supplied by MIDISTOMP.
- **Mode:** True, Dual, Wide or Split.
- **Rate2:** secondary rate, displayed in Hz from 0.5 to 8.0, for Wide and Split.
- **R2Sync:** Free, 1/2x, 1x or 2x relative to Rate.
- **RPhase:** Norm or Flip. Flip inverts the complete right output after the
  dry/wet sum, including both dry and wet components.

## Modes

| Mode | Input | Output |
|---|---|---|
| True (default) | Stereo L/R | Independent L/R chorus, same rate and phase |
| Dual | Mono L | Same processed signal on L and R |
| Wide | Mono L | L/R chorus at independent rates |
| Split | Stereo L/R | Independent L/R chorus at independent rates |

Rate2 and R2Sync do not affect True or Dual. In Wide and Split, Free uses
the Rate2 knob; the other settings derive Rate2 as a ratio of Rate.

## MIDISTOMP tempo behavior

The effect uses the shared `zmt.h` transport interface. It does not implement
a second MIDI clock receiver or tempo engine. MIDI Clock and Start/Stop sync
require MIDISTOMP v1.2 or later on the MS-70CDR 2.10 firmware. Without that
transport block, the shared interface falls back to the pedal's patch tempo.

- Incoming MIDI clock and MIDI Start/Stop are read from MIDISTOMP's transport.
- MIDI Start restarts the LFO phase at the downbeat.
- While clock is running, the modulation phase follows the shared beat count.
- The 96-beat transport-position wrap is tracked so the LFO phase remains continuous.
- After MIDI Stop, modulation continues at the last tempo.
- When no MIDI clock is running, the transport supplies the pedal's tap or
  patch tempo. Rate is scaled relative to 120 BPM.

## Build

From the repository root on the configured TI C6000 toolchain:

```sh
TI_CGT_ROOT=/Applications/ti/ti-cgt-c6000_8.5.0.LTS python3 src/custom/microcho/build.py
```

The shared build script performs the repository's object-section checks,
links `dist/MicroCho.ZDL`, checks the ZDL size and creates the thumbnail.

## Verification status

The source has been reconciled with the uploaded v3 implementation and the
MIDISTOMP transport header. It has not yet been compiled with TI CGT or tested
on an MS-70CDR. In particular, the default voicing still needs listening
comparison against the physical yellow Micro Chorus. A successful compile
will not substitute for pedal testing.
