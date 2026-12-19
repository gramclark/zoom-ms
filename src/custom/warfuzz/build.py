#!/usr/bin/env python3
"""Build the original War Fuzz and its monochrome selection artwork."""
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
    c.rect(4, 4, 123, 59)
    c.draw_text("WAR", 36, 12, scale=2)
    c.draw_text("FUZZ", 65, 12, scale=2)
    for x in range(13, 115):
        y = 41 + ((x // 5) % 2) * 5
        c.vline(x, 43, y)
    c.draw_text("FUZZ", 14, 53)
    c.draw_text("TONE", 53, 53)
    c.draw_text("LEVEL", 92, 53)
    return c


if __name__ == "__main__":
    build(HERE, encode_zoom_rle(cover()))
