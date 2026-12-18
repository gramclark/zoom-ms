#!/usr/bin/env python3
"""Focused host-side DSP checks; not a substitute for pedal testing."""
import ctypes as C
import json
import math
import struct
import subprocess
import tempfile
from pathlib import Path

from PIL import Image
from build import cover
from decode_picture import decode_picture
from lcd_geometry import PIXEL_ASPECT
from zdl import Zdl

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
manifest = json.loads((HERE / "manifest.json").read_text())
assert [p["name"] for p in manifest["params"]] == [
    "Gate", "Comp", "Drive", "Stab", "Voice", "Level"
]
assert manifest["params"][4]["labels"] == ["Norm", "Fat"]
zdl = ROOT / "dist" / (manifest["output_name"] + ".ZDL")
assert zdl.stem == "PissFact" and len(zdl.stem) <= 8
assert not (zdl.parent / "PissFactory.ZDL").exists()
assert sum(p.stem[:8].upper() == zdl.stem.upper()
           for p in zdl.parent.glob("*.ZDL")) == 1
package = zdl.read_bytes()
parsed = Zdl.load(zdl)
assert len(parsed.elf) == struct.unpack_from("<I", package, 16)[0]
assert 76 + len(parsed.elf) == len(package)
assert struct.unpack_from("<H", package, 64)[0] == manifest["fxid"]
assert b"Piss Factory" in parsed.elf
assert b"Dll_PissFactory\0" in parsed.elf
assert b"ZDL_DYN_PissFactory.out\0" in parsed.elf
pixels, _ = decode_picture(str(zdl))
assert pixels == cover().pixels
image = Image.new("RGBA", (128, 64))
image.putdata([(0, 0, 0, 255) if bit else (255, 255, 255, 0)
               for row in pixels for bit in row])
height = min(96, round(64 * PIXEL_ASPECT))
image = image.resize((128, height), Image.Resampling.NEAREST)
expected = Image.new("RGBA", (128, 96), (255, 255, 255, 0))
expected.paste(image, (0, (96 - height) // 2))
actual = Image.open(zdl.with_suffix(".png")).convert("RGBA")
assert actual.size == expected.size and actual.tobytes() == expected.tobytes()

with tempfile.TemporaryDirectory() as temporary:
    directory = Path(temporary)
    wrapper = directory / "host.c"
    wrapper.write_text(
        '#include "' + str(HERE / "pissfactory.c") + '"\n'
        'unsigned state_size(void) { return sizeof(PissState); }\n'
        'void render(uintptr_t *ctx, const float *in, float *out, unsigned n) {\n'
        ' float b[16]; unsigned j,i; ctx[5]=(uintptr_t)b;\n'
        ' for(j=0;j<n;j+=8) { for(i=0;i<8;i++){b[i]=in[2*(j+i)];b[i+8]=in[2*(j+i)+1];}'
        ' Fx_DLY_PissFactory(ctx);'
        ' for(i=0;i<8;i++){out[2*(j+i)]=b[i];out[2*(j+i)+1]=b[i+8];} }\n'
        '}\n'
    )
    library = directory / "host.so"
    subprocess.run([
        "cc", "-O2", "-ffp-contract=off", "-Wno-unknown-pragmas",
        "-shared", "-fPIC", "-I", str(ROOT / "src/airwindows/common"),
        str(wrapper), "-o", str(library)
    ], check=True)
    lib = C.CDLL(str(library))
    lib.state_size.restype = C.c_uint
    lib.render.argtypes = [C.POINTER(C.c_size_t), C.POINTER(C.c_float),
                           C.POINTER(C.c_float), C.c_uint]

    class Instance:
        def __init__(self):
            self.size = lib.state_size()
            self.arena = (C.c_uint64 * ((self.size + 31) // 8 + 4))()
            C.memset(C.addressof(self.arena), 0xA5, C.sizeof(self.arena))
            self.base = C.addressof(self.arena) + 16
            self.desc = (C.c_size_t * 2)(self.base, self.base + self.size)
            self.params = (C.c_float * 11)(1, 0, 0, 0, 0, .2, .5, .65, 1, 0, .3)
            self.src, self.dst = C.c_uint(123), C.c_uint(0)
            self.dstptr = C.pointer(self.dst)
            self.ctx = (C.c_size_t * 13)()
            for index, value in ((1, C.addressof(self.params)),
                                 (3, C.addressof(self.desc)),
                                 (11, C.addressof(self.dstptr)),
                                 (12, C.addressof(self.src))):
                self.ctx[index] = value

        def run(self, frames):
            assert len(frames) % 16 == 0
            inp = (C.c_float * len(frames))(*frames)
            out = (C.c_float * len(frames))()
            lib.render(self.ctx, inp, out, len(frames) // 2)
            assert self.dst.value == 123
            assert C.string_at(self.base - 16, 16) == b"\xa5" * 16
            assert C.string_at(self.base + self.size, 16) == b"\xa5" * 16
            return list(out)

    def signal(amplitude, frequency=110, count=16384):
        mono = [amplitude * math.sin(2 * math.pi * frequency * i / 44100)
                for i in range(count)]
        return [v for x in mono for v in (x, x)]

    def rms(values):
        return math.sqrt(sum(x * x for x in values) / len(values))

    bypass = Instance()
    bypass.params[0] = 0
    dry = signal(.2, count=1024)
    assert max(abs(a - b) for a, b in zip(dry, bypass.run(dry))) < 1e-6

    closed = Instance()
    closed.params[5] = 1.0
    quiet = closed.run(signal(.025))
    assert rms(quiet[-4096:]) < 0.0001
    loud = closed.run(signal(.6))
    assert rms(loud[-4096:]) > 0.1
    tail = closed.run([0.0] * 32768)
    assert rms(tail[-4096:]) < 0.0001

    normal, fat = Instance(), Instance()
    for inst in (normal, fat):
        inst.params[5] = 0
        inst.params[6] = 0
        inst.params[7] = 0
        inst.params[10] = .25
    fat.params[9] = .01
    src = signal(.025, frequency=50)
    nr, fr = rms(normal.run(src)[-8192:]), rms(fat.run(src)[-8192:])
    assert fr > nr * 1.5, (nr, fr)

    stable, unstable = Instance(), Instance()
    for inst in (stable, unstable):
        inst.params[5] = 0
    unstable.params[8] = 0
    silence = [0.0] * 32768
    assert rms(stable.run(silence)[-8192:]) < .001
    normal_osc = unstable.run(silence)[-8192::2]
    assert rms(normal_osc) > .05
    fat_osc = Instance()
    fat_osc.params[5], fat_osc.params[8], fat_osc.params[9] = 0, 0, .01
    lower_osc = fat_osc.run(silence)[-8192::2]
    crossings = lambda data: sum(a <= 0 < b for a, b in zip(data, data[1:]))
    assert crossings(normal_osc) > crossings(lower_osc) * 2
    unstable.params[5] = 1
    assert rms(unstable.run(silence)[-8192:]) < .001

    muted = Instance()
    muted.params[10] = 0
    assert max(map(abs, muted.run(signal(.8)))) == 0
    high = Instance()
    high.params[5], high.params[6], high.params[7] = 0, 1, 1
    high.params[8], high.params[9], high.params[10] = 0, .01, 1
    output = high.run(signal(4, count=32768))
    assert .5 < max(map(abs, output)) <= .940001
    assert all(math.isfinite(x) for x in output)
    hostile = high.run([float("nan"), float("inf")] * 1024)
    assert all(math.isfinite(x) and abs(x) <= .940001 for x in hostile)
    stereo = Instance()
    stereo.params[5] = 0
    left_only = stereo.run([v for x in signal(.2, count=1024)[::2] for v in (x, 0)])
    assert rms(left_only[::2]) > .05 and max(map(abs, left_only[1::2])) < 1e-8

    print(f"Host checks passed; state {lib.state_size()} bytes; "
          f"50 Hz normal/fat RMS {nr:.4f}/{fr:.4f}; peak {max(map(abs, output)):.6f}")
