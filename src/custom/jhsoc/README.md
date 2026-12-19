# JHS OC

JHS OC is an original stereo digital fuzz inspired by public descriptions of the
Devi Ever Hyperion's sustained silicon fuzz, changing intensity and brightness,
and quieting when strings are muted. It is not a component-level emulation,
does not use proprietary pedal code, and is not affiliated with either maker.
The fixed, smoothed input gate can shorten quiet decays; the separate Tone
control is an addition rather than a recreation of the original controls.

- `Ctrl`: fuzz intensity and brightness, 0–100 (default 50).
- `Tone`: output brightness, 0–100 (default 50).
- `Level`: post-fuzz wet level, 0–100 (default 30). Its gain is
  `2 * (Level / 100)^2`; 0 mutes the fuzz and approximately 71 is unity.
- `Mix`: linear dry/wet blend, 0–100 (default 100); 0 is dry, 100 is
  the original fully wet sound. Level does not affect the dry path.

The dry and wet paths are each capped to ±0.94 before mixing, and the result
is capped again; consequently Mix 0 passes normal-level input unchanged but
clips samples outside that range. The fuzz continues processing at Mix 0 so
raising Mix does not restart its gate or filters. Adding Mix preserves the
existing parameter positions and effect ID, but the firmware's treatment of a
new control in older saved patches has not been verified. After updating, check
Mix and set it to 100 for the original sound; save the patch again if needed.

Start with low monitor volume and raise Level carefully. Samples are capped at
0.94 digitally, but this does not guarantee safe listening levels or constrain
downstream processing and physical output. Processing is independent per
channel; no deliberate self-oscillator or analog circuit simulation is present.

Install `dist/JHSOC.ZDL` with the matching `dist/JHSOC.png` and back up patches
and effects first. Its Drive group 3, FXID 961 yields `0x030003C1`. At selection,
the public [FXID registry](https://github.com/repeat98/ZoomMultistompZDL/blob/main/docs/FXID-REGISTRY.md)
at `32f3d687` and the [effects database](https://github.com/themanro/ZoomMultistompZDL/blob/main/tools/effects_db.json)
at `6c70648c` listed no matching identity; local release manifests and headers
also had no match. Catalogs are incomplete and may change; verify the effects
on the target pedal before installing, including third-party collections.

Designed for MS-70CDR firmware 2.10 at 44.1 kHz. The shared build declares DSP
cost 31.0 as an estimate, not a measurement. Loading, knobs, sound, resource use,
and stability have not been tested on hardware; aliasing and input-level
dependence distinguish this simple digital approximation from the real pedal.
The TI build produces a 9,126-byte ZDL with 4,160 bytes of audio code and
52 bytes of instance state.
Control inspiration: [Hyperion demo and description](https://www.youtube.com/watch?v=v4R4YMOp8Xw).

```sh
TI_CGT_ROOT=/Applications/ti/ti-cgt-c6000_8.3.15 python3 src/custom/jhsoc/build.py
python3 src/custom/jhsoc/validate_host.py
```
