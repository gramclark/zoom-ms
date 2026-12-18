# Ripcord

Ripcord is a **PRE-only** mono direct tap for the MS-70CDR with MIDISTOMP
**v2.0.5**. Its routing is derived from that version's firmware source and has
not been tested on pedal hardware. Check the version in MENU > SYSTEM; other
versions and placement outside PRE are not qualified. In particular, v2.0.5
folds bus effects' direct outputs into their bus before the post effects.

Place Ripcord immediately before `[ROUTE]` in PRE. Move any guitar effects
whose sound should be included in the tap before it in PRE. With Ripcord on,
the current Fx L signal is added to the final stereo output; it continues
unchanged through the chain as well, so GRDLOOP can still record it. With
Ripcord off, nothing is added. `LVol` and `RVol` default to 100% (unity);
`Phase` defaults to `Norm`, with `Flip` inverting only the direct R signal.
This does not invert the loop or other output.

One possible Split-input patch is:

`INPUT -> PRE: Div0 -> guitar effects -> Ripcord -> ROUTE -> A: GRDLOOP -> MIX -> POST: Pump It (0Sum) -> OUT`

Set INPUT to STEREO, feed guitar to L and the sidechain kick to R, and set
Div0 L to 100 and R to 0 so it keeps the kick in Dry R. Set Bus A's send
level to unity, and mute Bus B at MIX if it would otherwise add an unwanted
signal. Ensure the PRE effects and any effects on either bus do not overwrite
Dry R before Pump It. 0Sum uses Dry R for its detector and normally adds the
kick to both outputs according to Pump It's RVol. GRDLOOP's Mix controls how
much of its live input and recorded loop is heard, independent of recording.
This is only equivalent to an A-bus tap if moving the guitar effects to PRE is
appropriate for the patch. Ripcord occupies one of six effect slots; the
example uses four plus however many guitar or other effects are added.

The direct tap bypasses the mixer crossfade, bus mute/solo and all POST effects.
It is **not** a separate physical output: MIDISTOMP's Master and limiter
still affect the combined result. Later effects may overwrite or modify the
shared output accumulator, including effects in either bus or POST, and
effects that change Dry R can disrupt the sidechain. Summing the direct signal
and loop may trigger the limiter; lower the direct levels or other levels to
leave headroom.

Before use, back up patches, start with monitoring quiet and verify the pedal
version. With a recorded loop playing and Pump It 0Sum receiving a kick, check
that toggling Ripcord adds/removes only the live guitar on both outputs, that
the loop still ducks, that GRDLOOP continues receiving live input while Ripcord
is on, and that `Flip` changes only the direct R polarity. Test again with
every intended effect enabled and observe the limiter; do not rely on the tap
if any part of the routing differs.

Build and run the host routing checks with:

```sh
TI_CGT_ROOT=/path/to/ti-cgt-c6000_8.3.15 python3 src/custom/ripcord/build.py
python3 src/custom/ripcord/validate_host.py
python3 src/custom/ripcord/validate_art.py
```

The build produces `dist/Ripcord.ZDL` and its Effect Manager thumbnail. The
effect ID 948 is locally selected; conflicts with unlisted third-party effects
have not been ruled out.
