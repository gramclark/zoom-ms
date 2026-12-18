#!/usr/bin/env python3
"""Verify the shipped pedal image and Effect Manager thumbnail."""
from pathlib import Path

from PIL import Image

from build import cover
from decode_picture import decode_picture, read_image_info
from lcd_geometry import PIXEL_ASPECT

ROOT = Path(__file__).resolve().parents[3]
zdl = ROOT / "dist/Ripcord.ZDL"
pixels, _ = decode_picture(str(zdl))
assert pixels == cover().pixels

info = read_image_info(str(zdl))
assert info and (info["width"], info["height"]) == (128, 64)
for _, x, y in info["knobs"]:
    assert not any(pixels[row][col]
                   for row in range(y, min(y + 15, 64))
                   for col in range(x, min(x + 20, 128)))

image = Image.new("RGBA", (128, 64))
image.putdata([(0, 0, 0, 255) if bit else (255, 255, 255, 0)
               for row in pixels for bit in row])
height = min(96, round(64 * PIXEL_ASPECT))
image = image.resize((128, height), Image.Resampling.NEAREST)
expected = Image.new("RGBA", (128, 96), (255, 255, 255, 0))
expected.paste(image, (0, (96 - height) // 2))
actual = Image.open(zdl.with_suffix(".png")).convert("RGBA")
assert actual.size == expected.size and actual.tobytes() == expected.tobytes()
print("Ripcord pedal art and Effect Manager thumbnail match.")
