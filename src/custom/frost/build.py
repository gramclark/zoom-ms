#!/usr/bin/env python3
"""Build Frost: captured sustain and loop effect."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "build"))
from screen_image import Canvas, encode_zoom_rle  # noqa: E402


def cover():
    c = Canvas()
    bitmap = (HERE / "selection_art.bin").read_bytes()
    if len(bitmap) != 1024:
        raise ValueError("selection_art.bin must contain the full 128x64 bitmap")
    for block in range(8):
        for x in range(128):
            value = bitmap[block * 128 + x]
            for bit in range(8):
                if value & (1 << bit):
                    c.px(x, block * 8 + bit)
    return c


sys.path.insert(0, str(HERE.parent / "common"))
from zvis_build import build  # noqa: E402

build(HERE, encode_zoom_rle(cover()))
