# War Fuzz

War Fuzz is an original stereo digital approximation inspired by the
[Fuzz War's](https://deathbyaudio.com/products/mini-fuzz-war) broad gain
range and dark-to-bright tone control. It is not a circuit model, uses no
proprietary code, and has not been compared against the pedal. It targets the
MS-70CDR at 44.1 kHz.

The three controls share one page: **Fuzz** increases drive from gritty to
heavily saturated; **Tone** moves from bass-heavy to brighter and more
scooped; **Level** sets output after the fuzz with a quadratic taper. Defaults
are 55, 50 and 25 respectively. Level 0 mutes the effect. Start with low
monitor volume and raise Level carefully.

A linked stereo limiter bounds finite output samples to 0.94; it does not
guarantee safe listening levels or constrain downstream effects or analog
output. Lower monitoring volume before installation or adjustment.

Install `dist/WarFuzz.ZDL` with `dist/WarFuzz.png` beside it. Back up
patches and effects first. GID 1 (Dynamics) and FXID 958 encode to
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

The TI build is 8,114 bytes, with 6,032 bytes loadable code/data, 3,520
bytes audio code and 52 bytes instance state. The declared DSP cost of 31.0
is a shared build estimate, not a measurement. Loading, controls, sound,
CPU usage, and stability have not been tested on hardware; fidelity to the
analog pedal and aliasing at high gain are unverified.
