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

cover = Canvas()
cover.rect(0, 0, 127, 63)
cover.draw_text("RIPCORD", 37, 14, scale=2)
cover.draw_text("PRE ONLY", 48, 40)
build(HERE, encode_zoom_rle(cover))
