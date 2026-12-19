# Piss Factory

Piss Factory is an original digital fuzz approximation for the MS-70CDR at
44.1 kHz, not a component-level emulation of a Fuzz Factory. It uses nine
controls on three pages:

- **Page 1:** `Gate`, `Comp`, `Drive`
- **Page 2:** `Stab`, `Voice`, `Level`
- **Page 3:** `Dry`, `Piss`, `Output`

`Gate` raises the input threshold; high settings abruptly cut quiet notes for
a gated, velcro-like decay. `Comp` increases saturation and `Drive` increases
gain. `Stab` below 55 introduces a pitched oscillator; it is deliberately not
a simulation of transistor feedback. With `Gate` at 0 it can sound without
input, and raising `Gate` can suppress it between notes. `Voice` selects:

- `Norm`: original Piss Factory sound.
- `Fat`: original Piss Factory low-frequency voicing.
- `Rev`: a softer, lower-gain voicing inspired by the "squishy" Reverse Fuzz
  Factory. It does not simulate transistor components or power polarity.
- `Sil`: a more aggressive, higher-gain silicon-inspired voicing, not a
  silicon-transistor circuit simulation.
- `FatLo`: an extra-low voicing inspired by Fat Fuzz Factory's lower setting.

These are creative digital approximations, not measured models of any analog
pedal. ZVEX describes Fat as three sub settings, Reverse as using reverse Spam
Can transistors, and Silicon as using PNP silicon transistors. The FF7 adds a
nine-position frequency selector and switchable tone control; this effect
does not reproduce all nine positions or its tone circuit. Vexter and
hand-painted editions do not need separate voices merely for their artwork;
the Fuzz Probe changes control of Stab with a proximity antenna, which this
effect does not emulate.

Try `Gate` 70, `Comp` 85, `Drive` 85, `Stab` 100, `Voice` Norm for a gated
sound. For oscillation try `Gate` 0, `Comp` 60, `Drive` 50, `Stab` 20 and
switch between the voices. Start `Level` at 10 and increase carefully; defaults
are Gate 20, Comp 50, Drive 65, Stab 100, Voice Norm, Level 30.

`Level` is applied after distortion, so you can keep a fuzzy tone at lower
output. Its tapered response gives more control in the lower and middle range;
the maximum remains unchanged. Compared with the original release, Level 30
is approximately 10.5 dB quieter and Level 50 approximately 6 dB quieter
before limiting. Actual loudness and limiter action depend on
the signal and subsequent equipment.

`Dry` independently controls the clean input from 0 to unity. `Piss` controls
the fuzz from 0 to unity after `Level`. Both paths are summed before the
limiter; `Level` does not affect the dry path. Defaults are Dry 0 and Piss
100, preserving the previous fuzz-only sound for newly initialized instances.
Existing patches may not initialize newly added controls to those defaults;
check and set Dry 0 and Piss 100 after updating if needed.

`Output` defaults to `Stereo`, preserving independent left and right fuzz
and dry paths. `Mono` averages the two already-processed dry/wet mixes before
the limiter, and sends that same result to both channels. A signal present on
only one channel is therefore halved; out-of-phase signals can cancel. Both
channels continue processing independently when Mono is selected. Mono only
applies when the effect is enabled; bypass keeps the host's normal routing.
`Output` is a new ninth parameter: older saved patches may not initialize it
to Stereo, so check and set it explicitly after updating. Existing `Norm` and
`Fat` retain their selector positions and DSP; patch restoration and all new
controls still need verification on a pedal.

A fixed, linked stereo limiter after the mix bounds finite digital output
samples to 0.94 in this effect. It does **not** make the effect safe to hear:
oscillation, distortion, downstream gain, equipment, and listening volume can
still produce dangerously loud sound. Lower monitor volume before enabling or
adjusting it, particularly with low `Stab`; use hearing protection as appropriate.
Other effects after it and the pedal's physical output can exceed this digital
sample bound.

The supplied 128×64 monochrome cover art is reproduced pixel-for-pixel in the
effect and rendered into `dist/PissFact.png` for Zoom Effect Manager. The
settings-page name is `PissFctry`. On recognized MS-70CDR 2.10 firmware the
effect uses Pump It's firmware-guarded method to hide the knob boxes; on
unrecognized firmware they remain visible. This method has not been tested
with Piss Factory on a pedal, including whether editing remains usable. The
cause of the previously reported display issue remains unverified.
Back up patches and effects before installing
`dist/PissFact.ZDL`. Keep the same-named PNG beside the ZDL. The eight-character
basename avoids a reported MS-70CDR filename truncation and collision hazard;
the internal effect identity is unchanged.
Do not install both this and the earlier `PissFactory.ZDL`: they are the same
effect identity. Effect ID 949 does not collide with the three effects
in this repository (470, 947, 948); collisions with stock or third-party
effects have not been ruled out. Check the target installation first.

Build and run host checks:

```sh
TI_CGT_ROOT=/Applications/ti/ti-cgt-c6000_8.3.15 python3 src/custom/pissfactory/build.py
python3 src/custom/pissfactory/validate_host.py
```

The linker declares a DSP cost of 31.0, shared with the existing custom build
pipeline; this is an estimate, not a measurement of this effect. The target
build uses 56 bytes of instance state, 6,176 bytes of audio code and 12,536
bytes of loadable code/data (15,482 bytes in the ZDL). This revision has **not**
been tested on pedal hardware, so loading, bypass, resource use, control
mapping, sound, and stability on the device are unverified. If it does not
load or the pedal becomes unresponsive, restart and restore the backed-up setup.

Control inspiration: [ZVEX Fuzz Factory instructions](https://zvex.squarespace.com/s/FuzzFactory2020Instructions.pdf)
and [Fat](https://www.zvex.com/guitar-pedals/fat-fuzz-factory-guitar-effects-pedal),
[Reverse](https://www.zvex.com/mod-bench/reverse-fuzz-factory-rscff2602),
[Silicon](https://www.zvex.com/mod-bench/silicon-fuzz-factory-p026),
[Fuzz Factory 7](https://www.zvex.com/guitar-pedals/fuzz-factory-7-guitar-effects-pedal),
and [Fuzz Probe Vexter](https://www.zvex.com/guitar-pedals/fuzz-probe-vexter-guitar-effects-pedal).
Filename reference: [upstream MS-70CDR NAM loader notes](https://themanro.github.io/ZoomMultistompZDL/docs/NAM-LOADER.html).
