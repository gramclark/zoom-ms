#!/usr/bin/env python3
"""Build DivQuiet."""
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
    c.draw_text("DIVQUIET", 32, 3, scale=2)
    c.draw_text("SPLIT + NR", 44, 20)
    c.hline(13, 61, 42)
    c.vline(61, 32, 52)
    c.hline(61, 110, 32)
    c.hline(61, 110, 52)
    c.draw_text("L", 114, 30)
    c.draw_text("R", 114, 50)
    c.rect(27, 35, 44, 49)
    c.draw_text("NR", 30, 40)
    return c


if __name__ == "__main__":
    build(HERE, encode_zoom_rle(cover()))
