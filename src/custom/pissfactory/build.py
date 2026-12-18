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
    c.rect(4, 4, 123, 59)
    c.draw_text("PISS FACTORY", 18, 8, scale=2)
    # Factory silhouette with chimneys and a jagged roof.
    c.vline(17, 33, 54)
    c.hline(17, 110, 54)
    c.vline(110, 33, 54)
    for x in (23, 31, 39):
        c.vline(x, 24, 35)
    c.hline(23, 39, 24)
    for x in (44, 60, 76, 92):
        for i in range(8):
            c.px(x + i, 40 - i)
        c.vline(x + 8, 33, 40)
    for x in (28, 48, 68, 88):
        c.rect(x, 44, x + 7, 50)
    return c


sys.path.insert(0, str(HERE.parent / "common"))
from zvis_build import build

if __name__ == "__main__":
    build(HERE, encode_zoom_rle(cover()))
