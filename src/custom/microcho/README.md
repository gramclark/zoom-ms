# MrCho

MrCho is a Micro Chorus-inspired stereo chorus for the original MS-70CDR.
The rate, delay-curve and wet-filter tables correspond to a user-provided
analysis of one physical pedal at a single test level, with estimated knob
positions. The underlying recordings are not in this repository. The analysis
also compared a previous Zoom build with that pedal on a 110 Hz saw; it is not
a validation of this revised build or of the pedal's overdriven behavior.

## Controls

| Page | Controls |
|---|---|
| 1 | **Rate**, **Mode**, **Rate2** |
| 2 | **R2Sync**, **RPhase**, **PanRate** |
| 3 | **PanDep**, **Mix**, **LoFi** |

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
- **Mix:** 0 selects the dry path, 100 the wet path, and 50 retains this
  model's original 1.0 dry / 1.058 wet balance before the output correction.
  The output correction also affects the dry path. Mix and pan depth changes
  are smoothed.
- **LoFi:** defaults to 0, which preserves the previous sound. Raising it
  blends in a short stereo delay with slow wow and faster flutter, darkens the
  sound, and adds signal-dependent gain droop and gentle saturation. It affects
  the complete chorus mix before pan; stereo channels stay separate. Full
  LoFi adds approximately 4.4 ms of delay, varying by about +/-1.2 ms.
  Changes are smoothed. This is a creative effect, not a measured low-battery
  model; the physical pedal's response to low voltage is unknown.

Chorus rates scale with patch tempo relative to 120 BPM. MIDISTOMP v1.2 or
later on MS-70CDR firmware 2.10 additionally supplies MIDI clock and transport;
MIDI Start resets the chorus phases. Without MIDISTOMP the stock patch tempo
is used. The pan runs independently of that transport.

After summing dry and wet, each channel has the analysis's small output
correction: a one-pole filter `y = 0.89*x + 0.11*y_previous`, followed by
0.98 gain at 44.1 kHz. Optional LoFi processing follows this correction;
there is no additional bass boost.

The delay buffers are cleared over the first eight audio blocks on activation;
audio passes through during this initialization.

For further comparison, the [recording guide](measurement-kit/MrCho-recording-guide.txt)
and test signals cover level sweeps and matched reamped guitar takes.

## Build and verification

```sh
TI_CGT_ROOT=/Applications/ti/ti-cgt-c6000_8.3.15 python3 src/custom/microcho/build.py
python3 src/custom/microcho/validate_host.py
```

The result is `dist/MrCho.ZDL`. Host checks and a successful build do not
establish audio quality, DSP headroom, firmware compatibility, overdrive
response, or fidelity of this revision to either physical pedal. Hardware
testing and further recordings are still needed.
