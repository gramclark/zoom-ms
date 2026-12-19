#!/usr/bin/env python3
"""Build Piss Factory and its original monochrome cover."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "build"))
from screen_image import Canvas, encode_zoom_rle


def cover():
    c = Canvas()
    c.rect(1, 1, 126, 62)
    c.rect(4, 4, 123, 61)
    c.draw_text("PISS FACTORY", 18, 8, scale=2)
    # Factory silhouette with chimneys and a jagged roof.
    c.vline(17, 27, 41)
    c.hline(17, 110, 41)
    c.vline(110, 27, 41)
    for x in (23, 31, 39):
        c.vline(x, 20, 29)
    c.hline(23, 39, 20)
    for x in (44, 60, 76, 92):
        for i in range(8):
            c.px(x + i, 34 - i)
        c.vline(x + 8, 27, 34)
    for x in (28, 48, 68, 88):
        c.rect(x, 35, x + 7, 39)
    return c


sys.path.insert(0, str(HERE.parent / "common"))
from zvis_build import build

if __name__ == "__main__":
    build(HERE, encode_zoom_rle(cover()))
