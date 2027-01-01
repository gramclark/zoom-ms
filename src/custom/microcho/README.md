# MrCho

MrCho is a Micro Chorus-inspired stereo chorus for the original MS-70CDR.
The branch's rate, delay-curve and wet-filter tables have no accompanying
measurement records in this repository. They are an unverified starting
point, not a claim of accurate emulation of a physical pedal.

## Controls

| Page | Controls |
|---|---|
| 1 | **Rate**, **Mode**, **Rate2** |
| 2 | **R2Sync**, **RPhase**, **PanRate** |
| 3 | **PanDep**, **Mix** |

- **Rate / Rate2:** left and right chorus rates. The displayed Hz values span
  approximately 0.26-7.9 Hz at 120 BPM. Rate2 works independently in Wide or
  Split with R2Sync set to Free. Defaults are deliberately different.
- **Mode:** True processes separate stereo inputs with linked modulation; Dual
  duplicates the processed left input; Wide uses the left input for both
  independent voices; Split processes separate stereo inputs independently.
  Split is the default for use at the end of a stereo chain.
- **R2Sync:** Free, 1/2x, 1x or 2x relative to Rate. True and Dual always link
  the voices. Derived rates outside the table range use its nearest delay curve.
- **RPhase:** Norm or Flip; Flip inverts the complete right chorus output.
- **PanRate:** independent, non-tempo-synced speed from 0.04 to 2 Hz (25 to
  0.5 seconds per cycle). **PanDep** sets the amount, and defaults to off.
  The smooth balance pan attenuates channels independently, preserving stereo
  separation; it is not a measured model of the gig-fx Chopper.
- **Mix:** 0 is dry, 100 is wet, and 50 retains this model's original 1.0 dry /
  1.058 wet balance. Mix and pan depth changes are smoothed.

Chorus rates scale with patch tempo relative to 120 BPM. MIDISTOMP v1.2 or
later on MS-70CDR firmware 2.10 additionally supplies MIDI clock and transport;
MIDI Start resets the chorus phases. Without MIDISTOMP the stock patch tempo
is used. The pan runs independently of that transport.

The delay buffers are cleared over the first eight audio blocks on activation;
audio passes through during this initialization.

## Build and verification

```sh
TI_CGT_ROOT=/Applications/ti/ti-cgt-c6000_8.3.15 python3 src/custom/microcho/build.py
python3 src/custom/microcho/validate_host.py
```

The result is `dist/MrCho.ZDL`. Host checks and a successful build do not
establish audio quality, DSP headroom, firmware compatibility, or fidelity to
either physical pedal. Hardware testing and recordings are still needed.
