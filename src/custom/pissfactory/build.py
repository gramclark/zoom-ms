#!/usr/bin/env python3
"""Build Piss Factory with its supplied monochrome cover."""
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "build"))
from screen_image import Canvas, encode_zoom_rle


def cover():
    image = Image.open(HERE / "cover.png")
    if image.size != (128, 64) or image.mode != "1":
        raise ValueError("cover.png must be a 128x64 1-bit image")
    c = Canvas()
    for y in range(64):
        for x in range(128):
            if not image.getpixel((x, y)):
                c.px(x, y)
    return c


sys.path.insert(0, str(HERE.parent / "common"))
from zvis_build import build

if __name__ == "__main__":
    build(HERE, encode_zoom_rle(cover()))
