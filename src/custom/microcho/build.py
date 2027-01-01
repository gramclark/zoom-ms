#!/usr/bin/env python3
"""Build MicroCho.ZDL using the repository's shared custom-effect builder."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "build"))
from screen_image import Canvas, encode_zoom_rle  # noqa: E402

sys.path.insert(0, str(HERE.parent / "common"))
from zvis_build import build  # noqa: E402


def cover():
    c = Canvas()
    c.draw_text("MR MACRO", 16, 7, scale=2)
    c.draw_text("CHORUS", 28, 25, scale=2)
    c.draw_text("STEREO", 43, 48)
    c.circle(64, 39, 10)
    c.circle(64, 39, 6)
    return c


if __name__ == "__main__":
    build(HERE, encode_zoom_rle(cover()))
