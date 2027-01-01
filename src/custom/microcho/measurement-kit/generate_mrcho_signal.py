#!/usr/bin/env python3
"""Generate a conservative mono signal for repeatable pedal recordings."""
import math
import struct
import wave
from pathlib import Path

SR = 44100
out = Path(__file__).with_name("MrCho-test-signal.wav")
with wave.open(str(out), "wb") as wav:
    wav.setparams((1, 2, SR, 71 * SR, "NONE", "not compressed"))
    block = bytearray()
    for i in range(71 * SR):
        t = i / SR
        x = 0.0
        if 2 <= t < 4:
            dt = (t - 2) % 0.5
            if dt < 0.01:
                x = 0.13 * math.sin(2 * math.pi * 1000 * dt) * (1 - dt / 0.01)
        elif 4 <= t < 9:
            dt = (t - 4) % 1.0
            fade = min(1.0, dt * 50, (1.0 - dt) * 50)
            x = 0.12 * fade * math.sin(2 * math.pi * (100 * dt + 1950 * dt * dt))
        elif 9 <= t < 14:
            dt = (t - 9) % 0.5
            fade = min(1.0, dt * 100) * math.exp(-3.0 * dt)
            x = 0.12 * fade * (math.sin(2 * math.pi * 220 * dt) +
                               0.4 * math.sin(2 * math.pi * 440 * dt)) / 1.4
        elif 14 <= t < 69:
            fade = min(1.0, (t - 14) * 2, (69 - t) * 2)
            x = 0.12 * fade * math.sin(2 * math.pi * 440 * t)
        block.extend(struct.pack("<h", round(x * 32767)))
        if len(block) >= 65536:
            wav.writeframesraw(block)
            block.clear()
    wav.writeframesraw(block)
print(out)

out = Path(__file__).with_name("MrCho-level-steps.wav")
levels = (-30, -24, -18, -12, -6)
with wave.open(str(out), "wb") as wav:
    wav.setparams((1, 2, SR, 29 * SR, "NONE", "not compressed"))
    block = bytearray()
    for i in range(29 * SR):
        t = i / SR
        x = 0.0
        if 2 <= t < 27:
            segment = int((t - 2) / 5)
            dt = (t - 2) - 5 * segment
            fade = min(1.0, dt * 20, (5.0 - dt) * 20)
            x = 10 ** (levels[segment] / 20) * fade * math.sin(2 * math.pi * 440 * t)
        block.extend(struct.pack("<h", round(x * 32767)))
        if len(block) >= 65536:
            wav.writeframesraw(block)
            block.clear()
    wav.writeframesraw(block)
print(out)
