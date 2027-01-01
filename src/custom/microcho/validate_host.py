#!/usr/bin/env python3
"""Compile and run the real DSP against pedal-style parameter values."""
import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "build"))
from zdl import Zdl

manifest = json.loads((HERE / "manifest.json").read_text())
params = manifest["params"]
assert [p["name"] for p in params] == [
    "Rate", "Mode", "Rate2", "R2Sync", "RPhase", "PanRate", "PanDep", "Mix", "LoFi"
]
assert params[-1]["max"] == 100 and params[-1]["default"] == 0
package = ROOT / "dist" / "MrCho.ZDL"
data = package.read_bytes()
parsed = Zdl.load(package)
assert struct.unpack_from("<H", data, 64)[0] == manifest["fxid"] == 780
descriptor = parsed.elf.index(b"OnOff\0")
for index, param in enumerate(params, start=2):
    offset = descriptor + index * 0x30
    assert parsed.elf[offset:offset + 8].split(b"\0", 1)[0].decode() == param["name"]
    assert struct.unpack_from("<II", parsed.elf, offset + 0x0C) == (
        param["max"], param["default"]
    )
for index in range(5):
    assert struct.unpack_from("<I", parsed.elf, descriptor + (index + 2) * 0x30 + 0x24)[0]

with tempfile.TemporaryDirectory() as temp:
    exe = Path(temp) / "microcho-test"
    subprocess.run([
        "cc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror",
        "-Wno-unknown-pragmas", "-I", str(ROOT / "src/airwindows/common"),
        "-I", str(ROOT / "src/custom/common"), str(HERE / "host_test.c"),
        "-lm", "-o", str(exe),
    ], check=True)
    subprocess.run([str(exe)], check=True)
