#!/usr/bin/env python3
"""Build the original vinyl-style compressor."""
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
    c.rect(1, 1, 126, 62)
    c.draw_text("VULF-ISH", 39, 12)
    c.draw_text("VINYL COMP", 35, 29)
    c.draw_text("STEREO", 49, 45)
    return c


if __name__ == "__main__":
    build(HERE, encode_zoom_rle(cover()))
