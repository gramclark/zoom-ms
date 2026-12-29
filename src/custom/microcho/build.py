#!/usr/bin/env python3
"""Build MicroCho.ZDL using the zoom-ms repository's shared linker."""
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
    c.draw_text("MICROCHO", 34, 4, scale=2)
    c.draw_text("STEREO CHORUS", 25, 22)
    c.circle(64, 47, 13)
    c.circle(64, 47, 8)
    c.hline(64, 64, 30)
    c.vline(64, 34, 47)
    c.draw_text("BBD", 52, 57)
    return c


if __name__ == "__main__":
    build(HERE, encode_zoom_rle(cover()))
