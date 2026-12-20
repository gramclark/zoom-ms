# DivQuiet

DivQuiet combines a Div0-inspired stereo split with a simple downward
expander on **Fx left**. It is an independent implementation based on
[Div0's documented routing](https://github.com/ELynx/zoom-fx-modding/blob/main/howto/Div0.en.md);
it does not contain Div0 code or graphics. It is not Zoom ZNR: it reduces
low-level signals, including quiet note tails, rather than identifying noise
spectrally. The 44.1 kHz timing and threshold calibration are approximate.

Install `dist/DivQuiet.ZDL` using Zoom Effect Manager after backing up effects
and patches. Intended for MS-70CDR 2.10; this build has **not** been tested
on pedal hardware. Start at low volume and confirm routing and levels.

Put DivQuiet first in the chain. For the Pump It 0Sum/0Par/0Left workflow,
start with Left 100 and Right 0: the guitar travels on Fx L and the kick is
preserved unprocessed in Dry R. Add the first group of effects, then Pump It in
one of those modes; do not add RTFM as well. Following effects that overwrite
Dry R can still disrupt the key. Test the actual patch: host tests cannot
establish firmware buffer behavior or compatibility with every effect.

| Control | Function |
| --- | --- |
| Left, Right | Independent 0–100% Fx channel levels, as in Div0. |
| Thrs | Reduction threshold; 0 disables reduction. Increasing it raises the level below which attenuation begins. |
| Decay | Slows the closing of the expander. Increase it to preserve note tails. |
| Depth | Maximum attenuation from 0 to approximately 40 dB. |
| Mix | Blend between unreduced and reduced Fx L; 0 is unreduced. |

Dry L is copied from the original Fx L when the effect is on and zeroed when
off; Dry R always receives the original Fx R, independently of levels and
reduction. Like Div0, switching off does not undo its split/level routing;
it disables reduction and zeroes Dry L. Reduction and mix changes are smoothed,
so disabling reduction is not instantaneous. With Thrs 0 or Mix 0 in a newly
loaded instance, Fx routing is unreduced. If the state allocation is unavailable,
the callback retains split routing without reduction.

This has a **new identity**, GID 1 / FXID 962 (`0x010003C2`), distinct from
Div0's GID 2 / FXID 753 and all local manifests and packages. The
[public registry](https://github.com/repeat98/ZoomMultistompZDL/blob/32f3d6877d892409c6defeeeec57040ad004d31f/docs/FXID-REGISTRY.md)
and [effects database](https://github.com/themanro/ZoomMultistompZDL/blob/6c70648cd1907333aa8a8bcd766245b15c99f532/tools/effects_db.json)
listed no 962 at selection time; catalogs are incomplete and IDs can
change. Check the installed effects for collisions before writing.
Existing saved patches continue to reference original Div0; replace it
manually, set the controls and save a separate patch. Parameter positions
and identities differ, so settings do not migrate automatically. Defaults
start with reduction off, and saved patch parameter restoration on real
hardware remains unverified.

Build and exercise the callback with:

```sh
TI_CGT_ROOT=/path/to/ti-cgt-c6000_8.3.15 python3 src/custom/divquiet/build.py
python3 src/custom/divquiet/validate_host.py
```
