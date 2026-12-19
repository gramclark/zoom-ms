#!/usr/bin/env python3
"""Build Regular Bean Eater, the original vinyl-style compressor."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "build"))
from screen_image import Canvas, encode_zoom_rle

sys.path.insert(0, str(HERE.parent / "common"))
from zvis_build import build


def cover():
    c = Canvas()
    c.draw_text("REGULAR", 40, 8, scale=2)
    c.draw_text("BEAN", 50, 26, scale=2)
    c.draw_text("EATER", 47, 44, scale=2)
    return c


if __name__ == "__main__":
    build(HERE, encode_zoom_rle(cover()))
