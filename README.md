<img width="512" alt="SideCmp (6)" src="https://github.com/user-attachments/assets/7a52d8d0-b7d2-4cea-a46e-45aa030f9d93" />

# MrCho

`dist/MrCho.ZDL` is a stereo Micro Chorus-inspired effect with independent
rates, smooth stereo balance pan, wet/dry mix and optional LoFi. See the [MrCho notes](src/custom/microcho/README.md)
for controls and hardware verification limitations.

# DivQuiet

`dist/DivQuiet.ZDL` combines Div0-inspired split routing with adjustable
left-channel noise reduction while preserving the dry right sidechain. See
[DivQuiet notes](src/custom/divquiet/README.md) for controls and limitations.

# Piss Factory

`dist/PissFact.ZDL` is an original gated stereo fuzz with multiple inspired
voices, independent Dry and Piss levels, and stereo/mono output. See
[Piss Factory notes](src/custom/pissfactory/README.md) for installation,
controls, safety, and hardware limitations.

# JHS OC

`dist/JHSOC.ZDL` is an original Hyperion-inspired gated stereo fuzz with
`Ctrl`, `Tone`, tapered wet `Level`, and dry/wet `Mix` controls. See
[JHS OC notes](src/custom/jhsoc/README.md) for installation, ID, safety, and
hardware limitations.

# Frost

The repository includes a Frost implementation of the Pico Freeze workflow. It continuously
captures a bounded mono snapshot and provides Latch, Moment, and Auto operating
modes. Separate `Dry` and `Effect` levels, `Dwell`, `Gliss`, attack/decay
selection, retained-sound early reflections, sensitivity, and capture length
controls map the Frost workflow onto the Zoom nine-knob layout.

Current control mapping:

- **Page 1:** `Dry`, `Effect`, `Mode`
- **Page 2:** `Dwell`, `Gliss`, `A/D`
- **Page 3:** `Verb`, `Sens`, `Len`

`Verb` adds a small stereo early-reflection reverb (7–45 ms taps) to the
retained sound only; the dry signal is never processed. 0, the default, leaves
the sound as before; higher values add more reflections on top of it. It has no
long tail: after a release the reflections follow the `Dwell` fade by about
45 ms. On a steady held note the reflections are heard mainly as tone colour
and stereo width, and their level varies with pitch.

In Latch, a footswitch press captures the recent sound; another press after
0.3 seconds captures again. A double-tap within 0.3 seconds releases the freeze
with a fade. This is a software release, not the Deep Freeze's hardware bypass.
Latch uses a short click-reduction fade; `Dwell` controls its layer retention,
not the first capture's fade-in. Recapturing during a release crossfades from
the fading sound rather than abruptly cutting it off.

On MIDISTOMP v2.0.5, select Frost in the effect view and set
`SETTINGS > HOLD FOR > MOMENTARY`. In Mmnt, the physical switch should capture
on press and release on lift, including holds shorter than 0.5 seconds. In Auto,
holding it should suspend new captures and hold the current sound; lift to
resume Auto. Allow the selection to settle before pressing: the firmware's
selected-effect and release signals can lag by up to 16 ms. On/off changes
within approximately 23 ms after a release may be suppressed to avoid treating
the release flip as a new press. These
gestures require Frost to receive the relevant callbacks and have not been
tested on a pedal. The MIDISTOMP setting affects other effects too.

On stock firmware, older MIDISTOMP versions, or in Perform mode, physical
release is not safely attributable to Frost. Mmnt and Auto use on/off toggles as
a fallback.
On stock firmware a long footswitch hold opens the tuner or tap-tempo screen.
MIDI on/off messages and the stock LED reflect the on/off toggle, not
necessarily the freeze state. Closely spaced taps may be indistinguishable
when the firmware has not yet reported a release.

`Mode` selects `Latch`, `Mmnt`, or `Auto`; capture is controlled by the
footswitch (there is no separate freeze knob). In Auto, set `Sens` above zero
to capture at the signal threshold. New instances default `Sens` to 80; saved
patches retain their previous setting. `A/D` selects decay or attack in Auto;
maximum `Dwell` sustains indefinitely in decay mode. The sensitivity curve also
responds to quieter signals than earlier Frost builds; higher settings may
capture background noise, so lower `Sens` if needed.

`Len` selects a recent 12–372 ms sustain segment at 44.1 kHz. New patches
default to 100, the maximum. Settings 0–80
keep their previous capture lengths; above 80 the range grows more quickly
and 100 doubles the former maximum. Longer windows can contain earlier notes,
slides or attacks: reduce `Len` to exclude sounds outside the shorter window.
Around the final quarter of each segment is crossfaded with its beginning,
softening some repeated attacks. Longer segments use a bounded phase-match
search to reduce cancellation.
This shortens the playback cycle; attacks can still repeat, and overlapping
can alter pitch and level.
Immediately after loading or a capture, only the history
collected since then is available. Auto waits 23–743 ms after detecting a note
before capturing, so the selected segment favors the later sustain.
Manual capture reads the already-recorded segment from its beginning, except
that segments longer than the old maximum start about 186 ms from the end
before looping over the full segment. Earlier silence can delay the wet sound,
and earlier notes can become audible after the loop wraps. Immediately after
loading, a press before any input history has been collected cannot capture;
press again once history exists.
Auto's wait favors later sustain over an immediate but potentially transient
or silent capture. Shortening `Len` reduces the wait but changes the sound.

In Latch, `Dwell` controls how much of the accumulated frozen sound is retained
when capturing another layer. The retained sound is recorded internally, not
fed back from the routed output; its level is bounded and repeated captures can
change its tone. `Gliss` crossfades between successive captures rather than
performing pitch portamento. Frost stores its longer history at half precision,
and uses approximately 205 KB per instance (the `Verb` delay line adds 8 KB).
Whether the pedal has that much memory to spare, the conversion and reflection
callback cost, sound, and controls need testing on the pedal; if Frost passes
only the dry signal, it may not have been given enough memory. It is
not a pedal-specific emulation of the full Electro-Harmonix architecture.

Frost itself does not sync its capture to MIDI clock. MIDISTOMP Perform moves
can separately schedule a target for a beat, bar or cycle; use `Next: NOW` for
an unscheduled gesture. With `Len` at 50, default `Dwell` and `Gliss`, constant input
and full history, the host simulation reaches 50% wet in about 6.9 ms after a
Latch trigger versus 177 ms in Moment; Auto decay reaches it about 197 ms after
the signal crosses its threshold. These exclude switch, MIDI, firmware and
audio-device latency; real notes and pedal behavior will differ.

Loop overlap follows the general technique described in
[this sustain-loop guide](https://samplestack.app/news/seamless-loops-for-sustained-samples/);
other freeze processors such as
[O-Freeze](https://github.com/taylorbrook/O-Audio-VST-Development/tree/main/plugins/O-Freeze)
use overlapping grains or spectral methods for smoother textures.

The supplied Frost 128×64 artwork is the static pedal cover and Effect Manager
selection image. On the recognized MS-70CDR firmware build, Frost hides the
three parameter graphics over the cover while leaving the parameter pages and
edit handlers intact. Unknown firmware and unexpected graphics metadata are
left unchanged; this firmware-specific overlay suppression has not been
verified on hardware.
On MIDISTOMP v2.0.5, the LED indicates Frost's capture level when Frost is
selected in the effect view and flashes while Auto is waiting; on stock firmware,
the LED retains its normal on/off meaning. Perform-mode indication is controlled
by MIDISTOMP. The LED behavior has not been tested on pedal hardware.

Build and host validation follow the same conventions as `SideCmp`:

```sh
TI_CGT_ROOT=/path/to/ti-cgt-c6000_8.3.15 python3 src/custom/frost/build.py
python3 src/custom/frost/validate_host.py
```

# Pump It

Pump It is a sidechain compressor for the Zoom MS-70CDR.
Install `dist/SideCmp.ZDL` with [Zoom Effect Manager](https://zoomeffectmanager.com/en/download/).
Back up the pedal's patches and effect list before installing custom effects.

Hardware options for real-time, sidechained compression have been relatively limited or expensive before.
Now you can now use this [staple sound of techno, house](https://youtu.be/pDmLr-uHP40?si=QF-APTjY30Ws-Bm-) and many other types of music live with only your MS-70CDR. 

## Mixdown options and routing (Mode setting)

When engaged, Pump It compresses the left signal using the dynamics of the right signal. The 
`Mode` setting changes signal routing for a few different use cases: 
`Sum` creates a summed mixdown of both channels post-compression, useful if 
running mono out from the pedal; `Par` keeps them separate L and R outputs; 
`CmpL` outputs only the processed L channel on both outputs.

**`0Sum`, `0Par`, and `0Left` allow you to put effects on the L channel before
compression while keeping the R channel dry.** This is possible by using Div0, 
one of the first homebrewed Zoom effects, earlier in the chain. If you're familiar 
with Div0, think of Pump It as replacing RTFM. 

**So to use effects on just the L channel, your chain should look like:**

**Pump It ← L channel effects (aka group 1) ← Div0**

Placing time-based effects like reverb and delay between Div0 and Pump it will 
accentuate the ducking effect. `0Sum` then outputs a mixdown of both channels,
`0Par` outputs separate left/right signals, and `0Left` outputs compressed L
on the L channel only, with R silent. All three use Div0's Dry R as the
sidechain; `0Left` does not send that key to the output, and `RVol` has no
effect in this mode. Note: you'll want to turn the R Channel on div0 to zero as usual whenever using div0.

[Div0 is included in the Zoom Effects Manager, download that here](https://zoomeffectmanager.com/en/download/)

## Notes on controls

Other parameters should be intuitive, with a few notes.

The nine controls are laid out like this:

- **Page 1:** `Thrs`, `Ratio`, `Atk`
- **Page 2:** `Rel`, `Type`, `Mode`
- **Page 3:** `LVol`, `RVol`, `MkUp`

The compressor's `Ratio` setting is biased to enable hard ducking. Lower Ratio
values have a normal compression effect, but at the highest Ratio levels the
gain reduction is extra intense. This is to better enable users to truly
PUMP IT. When Ratio is at maximum, the L signal will be hard ducked to zero.

Threshold (`Thrs`), Attack (`Atk`), Release (`Rel`) and Makeup (`MkUp`) params
behave as standard for compressors.

Pump It has no noise gate or hum cancellation. The output limiter still caps
peaks; compression and makeup gain can make input noise more audible.

Users can choose a compressor model with the `Type` setting: Optical, FET,
Vari-Mu, VCA, Neve, `SPVin` (Vintage-inspired), `Soul2` (Nano-inspired), or
`Vulf` (Vulf Compressor-inspired).
SPVin uses a slower detector, softer knee, and gentler compression curve.
Soul2 has a deliberately stronger nonlinear color stage and three attack
choices on the existing continuous `Atk` knob: the lower third is Fast, the
middle third is Med, and the upper third is Slow. The knob remains continuous
for the other voices; Soul2's ranges are selectable regions, not physical
detents. Set `Atk` to the upper third for Slow.

The default selects Neve (`Nev`) with `Thrs` 50, `Ratio` 20, `Atk` 50,
`Rel` 50, and `MkUp` 35 (about +3 dB). Ratio is nonlinear: 20 is roughly
4.4:1 on the Neve model, while 50 would be over 20:1. For a strongly
colored Soul2 sound, try `Thrs` 80, `Ratio` 90, `Atk` 100 (Slow), and
`MkUp` 80 (+15.4 dB). `Ratio` 100 invokes Pump It's Duck/hard-mute behavior.
SPVin and Soul2 are digital response approximations, not component-level
JFET/4558 or OTA circuit emulations.

The `Vulf` voice keeps the existing Pump It controls and adds fixed
medium-depth wow/flutter, lo-fi color, and a little vinyl-style noise to the
compressed L path. Its short modulated delay adds roughly 0.7 ms of latency to
that path; the sidechain and R output are not delayed. It is an original
approximation, not the Goodhertz plugin or an emulation of its proprietary DSP.

There are controls to adjust L and R channel volume levels (`LVol` and `RVol`,
respectively). These are especially useful on Sum or 0Sum modes where both
channels are mixed down before output.

## Build and test

This is not necessary to install Pump It on your pedal. For that just download the .zdl 
file, add it to your Zoom Effect Manager folder and select it when choosing effects 
to push to your CDR pedal.

Building requires Python 3, Pillow, and TI C6000 CGT 8.3.15 (or a compatible
compiler). Set `TI_CGT_ROOT` to the compiler installation directory:

```sh
python3 -m pip install Pillow
TI_CGT_ROOT=/path/to/ti-cgt-c6000_8.3.15 python3 src/custom/sidecmp/build.py
```

The ZDL and Effect Manager thumbnail are written to `dist/`. The build enforces
the tested pedal size limits: 32,126 bytes total and 29,576 bytes code/data.
Run the host DSP and artwork checks with:

```sh
python3 src/custom/sidecmp/validate_host.py
```

## Hardware notes

This is designed for the MS-70CDR running firmware 2.10 at 44.1 kHz.

The build declares a DSP cost of 31.0, estimated against stock
compressors (DualComp 29.44, OptComp 30.76). This is not a hardware measurement
or a guarantee that a long effects chain will fit, especially for the new Vulf
voice. Freezes have occurred under
high processing load with Pump It and several other effects active. If the pedal 
becomes unresponsive, restart the device and reduced effects in the chain.

The shared linker and UI support code are retained under `build/` and
`src/custom/common/`; other project effects and research files are not included.

# Regular Bean Eater

`dist/RBE.ZDL` is Regular Bean Eater, a standalone, stereo-linked vinyl-style compressor
inspired by the controls and broad character of Vulf Compressor. It uses
original DSP, not the proprietary plugin. At 44.1 kHz its controls are:

- **Page 1:** `In` (0–2x input gain, 50 unity), `Comp` (compression amount;
  some remains at zero), `Wow` (modulation depth, default 15).
- **Page 2:** `LoFi` (color, softened highs and light noise, default 50),
  `Out` (0–2x output gain, 50 unity), `Mix` (default 100).

At `Mix` 0 the wet processing is bypassed, but input and output gain still
apply; the safety limiter can still cap peaks. The wet signal has a short
modulated delay and may create comb filtering when mixed with dry. Noise is
synthetic, not sampled vinyl. This effect does not implement the plugin's
advanced controls. Build and check it with:

```sh
TI_CGT_ROOT=/path/to/ti-cgt-c6000_8.3.15 python3 src/custom/vulf/build.py
python3 src/custom/vulf/validate_host.py
```

The effect uses FXID 950; check for collisions with effects installed on the
pedal before installing. This replaces the earlier `Vulf.ZDL`: remove the old
file from the Effect Manager folder before adding `RBE.ZDL`, rather than
installing both with the same FXID. Back up pedal patches first; saved-patch
compatibility after replacement requires pedal testing. DSP cost, sound, and
operation also require pedal testing.

# War Fuzz

`dist/WarFuzz.ZDL` is an original stereo fuzz inspired by the broad gain and
tone range of Fuzz War, not a circuit model. It has Fuzz, Tone, tapered
Level and dry/wet Mix controls and a linked output limiter. See
[`src/custom/warfuzz/README.md`](src/custom/warfuzz/README.md) for build,
installation, ID and safety notes. Hardware operation and sonic fidelity
remain unverified.

## Credits

- [themanro/ZoomMultistompZDL](https://github.com/themanro/ZoomMultistompZDL) — upstream project and code/toolchain source, multistomp modding kingpin.
- [ELynx/zoom-fx-modding](https://github.com/ELynx/zoom-fx-modding) — Div0 and RTFM creator, routing references and visionary Zoom custom effects creation leadership.
- [matujuice/zoom-ms-midistomp](https://github.com/matujuice/zoom-ms-midistomp) — MS-70CDR research, firmware notes and project inspiration and dubsiren hero.
