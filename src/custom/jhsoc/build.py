#!/usr/bin/env python3
"""Build the JHS OC fuzz and its static cover."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "build"))
sys.path.insert(0, str(HERE.parent / "common"))

from screen_image import Canvas, encode_zoom_rle
from zvis_build import build


def cover():
    c = Canvas()
    c.draw_text("JHS OC", 44, 3, scale=2)
    c.draw_text("FUZZ", 57, 17)
    c.hline(10, 118, 29)
    for x, y in ((18, 26), (25, 32), (32, 24), (39, 33),
                 (46, 26), (53, 31), (60, 25), (67, 33),
                 (74, 26), (81, 31), (88, 24), (95, 32), (102, 26)):
        c.vline(x, min(y, 29), max(y, 29))
    return c


if __name__ == "__main__":
    build(HERE, encode_zoom_rle(cover()))
