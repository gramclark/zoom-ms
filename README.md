<img width="512" alt="SideCmp (6)" src="https://github.com/user-attachments/assets/7a52d8d0-b7d2-4cea-a46e-45aa030f9d93" />

# Frost

The repository includes a Frost implementation of the Pico Freeze workflow. It continuously
captures a bounded mono snapshot and provides Latch, Moment, and Auto operating
modes. Separate `Dry` and `Effect` levels, `Speed`, `Gliss`, attack/decay
selection, manual freeze, sensitivity, and capture length controls map the
Frost workflow onto the Zoom nine-knob layout.

Current control mapping:

- **Page 1:** `Dry`, `Effect`, `Mode`
- **Page 2:** `Speed`, `Gliss`, `A/D`
- **Page 3:** `Frz`, `Sens`, `Len`

On the Frost screen, a short footswitch press captures the recent sound; the
next short press releases it with a fade. Frost uses the on/off toggle as its capture
button, not as bypass: the LED and MIDI on/off messages reflect that toggle,
not necessarily the capture state. A long hold still opens the pedal's tuner
or tap-tempo screen and may first toggle the capture; it does not provide
momentary freeze.

`Mode` selects `Latch`, `Mmnt`, or `Auto`. In Latch and Mmnt the `Frz` knob
captures on its transition to On: in Latch, returning it to Off leaves the
capture held; in Mmnt, returning it to Off releases the capture. In Auto,
set `Sens` above zero to capture at the signal threshold; setting `Frz` to On
suspends automatic recapture. `A/D` selects decay or attack in Auto. The
footswitch toggles capture/release in all three modes.

`Len` selects approximately 23–371 ms of the last 16,384 mono samples at
44.1 kHz; immediately after loading or a capture, only the history collected
since then is available. The effect uses approximately 200 KB of instance
memory for the live history and two held captures. This is a hardware-memory
and callback-cost tradeoff, not a pedal-specific emulation of the full
Electro-Harmonix Freeze architecture. The build has not been validated on
pedal hardware.

The supplied Frost 128×64 artwork is the static pedal cover and Effect Manager
selection image. The pedal's normal parameter boxes appear over the cover.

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

Pump It also applies a fixed noise gate to the compressed L path for all
voices. It detects the L input before compression and smoothly reduces quiet
input, with up to about 26 dB of attenuation between notes. It does not remove
hum while playing, cannot close on hum louder than its fixed threshold, and
may shorten quiet decays. The R signal is not gated and can still be heard in
Sum and Parallel modes. The existing output limiter remains responsible for
preventing digital overs.

Users can choose a compressor model with the `Type` setting: Optical, FET,
Vari-Mu, VCA, Neve, `SPVin` (Vintage-inspired), or `Soul2` (Nano-inspired).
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

The build declares a conservative DSP cost of 31.0, estimated against stock
compressors (DualComp 29.44, OptComp 30.76). This is not a hardware measurement
or a guarantee that a long effects chain will fit. Freezes have occurred under
high processing load with Pump It and several other effects active. If the pedal 
becomes unresponsive, restart the device and reduced effects in the chain.

The shared linker and UI support code are retained under `build/` and
`src/custom/common/`; other project effects and research files are not included.

## Credits

- [themanro/ZoomMultistompZDL](https://github.com/themanro/ZoomMultistompZDL) — upstream project and code/toolchain source, multistomp modding kingpin.
- [ELynx/zoom-fx-modding](https://github.com/ELynx/zoom-fx-modding) — Div0 and RTFM creator, routing references and visionary Zoom custom effects creation leadership.
- [matujuice/zoom-ms-midistomp](https://github.com/matujuice/zoom-ms-midistomp) — MS-70CDR research, firmware notes and project inspiration and dubsiren hero.
