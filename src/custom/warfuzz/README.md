# War Fuzz

War Fuzz is an original stereo digital approximation inspired by the
[Fuzz War's](https://deathbyaudio.com/products/mini-fuzz-war) broad gain
range and dark-to-bright tone control. It is not a circuit model, uses no
proprietary code, and has not been compared against the pedal. It targets the
MS-70CDR at 44.1 kHz.

Page 1 has **Fuzz** (gritty to heavily saturated), **Tone** (bass-heavy to
brighter and more scooped) and **Level** (fuzz level with a quadratic taper).
Page 2 has **Mix**, a linear blend from dry at 0 to fuzz only at 100. Defaults
are 55, 50, 25 and 100 respectively. Level affects only fuzz; at Level 0
the dry signal remains audible unless Mix is 100. Mix changes are smoothed.
Start with low monitor volume and raise Level carefully.

A linked stereo limiter after the blend bounds finite output samples to 0.94,
including the dry endpoint. It may reduce either channel after a loud peak,
so Mix 0 is unity dry only below the limiter threshold once it has recovered.
The limiter does not
guarantee safe listening levels or constrain downstream effects or analog
output. Lower monitoring volume before installation or adjustment.

Install `dist/WarFuzz.ZDL` with `dist/WarFuzz.png` beside it. Back up
patches and effects first. The original three parameters and effect ID are
unchanged. New instances default to Mix 100, but older saved patches may
initialize the added parameter differently; check and set Mix 100 after the
update to retain the previous fully wet sound, then save the patch. The
build calls each parameter handler on load, but saved-patch migration has not
been verified on hardware.

GID 1 (Dynamics) and FXID 958 encode to
`0x010003BE`. As of 2026-12-19 UTC, 958 does not appear in the
[public FXID registry](https://github.com/repeat98/ZoomMultistompZDL/blob/32f3d6877d892409c6defeeeec57040ad004d31f/docs/FXID-REGISTRY.md)
or the
[upstream effects catalog](https://github.com/themanro/ZoomMultistompZDL/blob/6c70648cd1907333aa8a8bcd766245b15c99f532/tools/effects_db.json);
59 ZDL headers and 92 manifests from that upstream revision also had no FXID
958. It is outside that catalog's documented generated-slot reservations.
This is not a global reservation: check installed and other third-party
effects for the same encoded ID before loading.

```sh
TI_CGT_ROOT=/path/to/ti-cgt-c6000_8.3.15 python3 src/custom/warfuzz/build.py
python3 src/custom/warfuzz/validate_host.py
```

The TI build is 9,310 bytes, with 7,168 bytes loadable code/data, 4,064
bytes audio code and 56 bytes instance state. The declared DSP cost of 31.0
is a shared build estimate, not a measurement. Loading, controls, sound,
CPU usage, and stability have not been tested on hardware; fidelity to the
analog pedal and aliasing at high gain are unverified.
