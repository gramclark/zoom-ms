#!/usr/bin/env python3
"""Build the Ripcord direct tap."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "build"))
sys.path.insert(0, str(HERE.parent / "common"))

from screen_image import Canvas, encode_zoom_rle  # noqa: E402
from zvis_build import build  # noqa: E402

def cover():
    c = Canvas()
    c.draw_text("RIPCORD", 40, 3, scale=2)
    c.draw_text("PRE ONLY", 48, 16)
    c.circle(18, 33, 9)
    c.circle(18, 33, 5)
    c.hline(27, 53, 33)
    c.vline(53, 26, 40)
    for y, label in ((26, "L"), (40, "R")):
        c.hline(53, 100, y)
        c.px(98, y - 2)
        c.px(99, y - 1)
        c.px(99, y + 1)
        c.px(98, y + 2)
        c.draw_text(label, 108, y - 2)
    return c


if __name__ == "__main__":
    build(HERE, encode_zoom_rle(cover()))
