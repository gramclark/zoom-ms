# MicroCho v4

MicroCho is a yellow MXR Micro Chorus-inspired effect for the original Zoom
MS-70CDR. It is designed for MIDISTOMP and uses the firmware's shared
`zmt.h` transport block for tempo and MIDI Start synchronization.
It does not receive MIDI clock itself.

## Controls

- **Rate:** one-knob chorus rate, approximately 0.1-5 Hz at 120 BPM.
  MIDISTOMP tap tempo, patch tempo and incoming MIDI clock scale the rate.
- **Mode:** True, Dual, Wide or Split.
- **Rate2:** independent secondary rate, used in Wide and Split modes.
- **R2Sync:** Free, 1/2x, 1x or 2x relative to Rate.
- **RPhase:** normal or invert the complete right output, dry and wet.

The Rate range is calibrated to the Micro Chorus operating range at 120 BPM.
At other tempos it scales proportionally with the pedal tempo. MIDI Start
restarts the modulation at the downbeat. After MIDI Stop the effect continues
at the last tempo. Without active MIDI clock it follows MIDISTOMP's tap or
saved patch tempo.

## Modes

| Mode | Input | Output |
|---|---|---|
| True (default) | Stereo L/R | Separate L/R chorus, same rate |
| Dual | Mono L | Identical processed signal on L/R |
| Wide | Mono L | Separate L/R chorus rates |
| Split | Stereo L/R | Independent L/R chorus rates |

Rate2 and R2Sync are ignored in True and Dual modes. The parameter controls
remain visible because the pedal's standard effect UI does not dynamically
hide individual knobs by mode.

## Signal design

Two short modulated delay lines use fractional interpolation, a fixed
approximately 13.5 ms center delay and approximately +/-1 ms modulation.
Pre/post filtering provides restrained BBD-style bandwidth limitation. The
dry/wet balance is fixed at 50/50 to preserve the one-rate-control behavior.

This is an original DSP approximation. It is not a circuit-accurate emulation
and has not yet been compared against a measured yellow Micro Chorus unit.
The default rate and voicing should be tuned by ear against the reference pedal.

## Build

From the repository root:

```sh
TI_CGT_ROOT=/Applications/ti/ti-cgt-c6000_8.5.0.LTS python3 src/custom/microcho/build.py
```

The output is `dist/MicroCho.ZDL`. The build uses the same C6000 toolchain
and linker path as the other effects in this repository.

## Hardware test

Back up patches before loading custom effects. Start with monitoring volume
low. Test first in True mode with a blank patch. Confirm Rate responds
smoothly, both channels remain separate, and no freezing or unexpected level
change occurs. Then test Dual, Wide, Split and RPhase. Confirm MIDISTOMP tap
tempo, MIDI clock and MIDI Start behavior before relying on synchronization.

A successful source compile is not proof of pedal compatibility. Hardware
testing is still required.
