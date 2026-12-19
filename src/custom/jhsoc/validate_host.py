#!/usr/bin/env python3
"""Check the package and exercise the DSP on the host; not a pedal test."""
import ctypes as C
import json
import math
import struct
import subprocess
import tempfile
from pathlib import Path

from PIL import Image
from build import cover
from decode_picture import decode_picture, read_image_info
from lcd_geometry import PIXEL_ASPECT
from zdl import Zdl

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
m = json.loads((HERE / "manifest.json").read_text())
assert (m["gid"], m["fxid"]) == (3, 961)
assert [p["name"] for p in m["params"]] == ["Ctrl", "Tone", "Level", "Mix"]
assert [p["default"] for p in m["params"]] == [50, 50, 30, 100]
zdl = ROOT / "dist/JHSOC.ZDL"
package = zdl.read_bytes()
parsed = Zdl.load(zdl)
assert len(parsed.elf) == struct.unpack_from("<I", package, 16)[0]
assert 76 + len(parsed.elf) == len(package)
assert package[60] == package[67] == m["gid"]
assert struct.unpack_from("<H", package, 64)[0] == m["fxid"]
assert b"ZDL_DRV_JHSOC.out\0" in parsed.elf
descriptor = parsed.elf.index(b"OnOff\0")
assert parsed.elf[descriptor + 0x30:descriptor + 0x3c] == b"JHS OC\0\0\0\0\0\0"
for index, param in enumerate(m["params"], 2):
    offset = descriptor + index * 0x30
    assert parsed.elf[offset:offset + 8].split(b"\0", 1)[0].decode() == param["name"]
    assert struct.unpack_from("<II", parsed.elf, offset + 0x0c) == (param["max"], param["default"])
for other in (ROOT / "dist").glob("*.ZDL"):
    if other != zdl:
        data = other.read_bytes()
        assert (data[60], struct.unpack_from("<H", data, 64)[0]) != (m["gid"], m["fxid"])
        assert other.stem[:8].upper() != zdl.stem[:8].upper()
pixels, _ = decode_picture(str(zdl))
assert pixels == cover().pixels
info = read_image_info(str(zdl))
assert info and (info["width"], info["height"], info["count"]) == (128, 64, 4)
for _, x, y in info["knobs"]:
    assert not any(pixels[row][col] for row in range(y, min(y + 15, 64))
                   for col in range(x, min(x + 20, 128)))
image = Image.new("RGBA", (128, 64))
image.putdata([(0, 0, 0, 255) if bit else (255, 255, 255, 0)
               for row in pixels for bit in row])
height = min(96, round(64 * PIXEL_ASPECT))
image = image.resize((128, height), Image.Resampling.NEAREST)
expected = Image.new("RGBA", (128, 96), (255, 255, 255, 0))
expected.paste(image, (0, (96 - height) // 2))
actual = Image.open(zdl.with_suffix(".png")).convert("RGBA")
assert actual.size == expected.size and actual.tobytes() == expected.tobytes()

with tempfile.TemporaryDirectory() as tmp:
    directory = Path(tmp)
    wrapper = directory / "host.c"
    wrapper.write_text(
        '#include "' + str(HERE / "jhsoc.c") + '"\n'
        'unsigned state_size(void) { return sizeof(JhsState); }\n'
        'void legacy(const float *in, float *out, unsigned n) {\n'
        ' Channel ch[2] = {{0}, {0}}; unsigned i;\n'
        ' for(i=0;i<n;i++) {out[2*i]=process(&ch[0],in[2*i],.5f,.5f,.18f);'
        'out[2*i+1]=process(&ch[1],in[2*i+1],.5f,.5f,.18f);} }\n'
        'void render(uintptr_t *ctx, const float *in, float *out, unsigned n) {\n'
        ' float b[16]; unsigned j,i; ctx[5]=(uintptr_t)b;\n'
        ' for(j=0;j<n;j+=8) { for(i=0;i<8;i++){b[i]=in[2*(j+i)];b[i+8]=in[2*(j+i)+1];}'
        ' Fx_DRV_JHSOC(ctx);'
        ' for(i=0;i<8;i++){out[2*(j+i)]=b[i];out[2*(j+i)+1]=b[i+8];} }\n'
        '}\n'
    )
    library = directory / "host.so"
    subprocess.run(["cc", "-O2", "-ffp-contract=off", "-Wno-unknown-pragmas",
                    "-shared", "-fPIC", "-I", str(ROOT / "src/airwindows/common"),
                    str(wrapper), "-o", str(library)], check=True)
    lib = C.CDLL(str(library))
    lib.state_size.restype = C.c_uint
    lib.render.argtypes = [C.POINTER(C.c_size_t), C.POINTER(C.c_float),
                           C.POINTER(C.c_float), C.c_uint]
    lib.legacy.argtypes = [C.POINTER(C.c_float), C.POINTER(C.c_float), C.c_uint]

    class Instance:
        def __init__(self):
            self.size = lib.state_size()
            self.arena = (C.c_uint64 * ((self.size + 31) // 8 + 4))()
            C.memset(C.addressof(self.arena), 0xA5, C.sizeof(self.arena))
            self.base = C.addressof(self.arena) + 16
            self.desc = (C.c_size_t * 2)(self.base, self.base + self.size)
            self.params = (C.c_float * 9)(1, 0, 0, 0, 0, .5, .5, .3, 1)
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

    def signal(amplitude, frequency=220, count=16384):
        return [v for i in range(count)
                for v in (amplitude * math.sin(2 * math.pi * frequency * i / 44100),) * 2]

    def rms(values):
        return math.sqrt(sum(x * x for x in values) / len(values))

    source = signal(.08)
    dry, half, wet = Instance(), Instance(), Instance()
    dry.params[8], half.params[8] = 0, .5
    dry_out, half_out, wet_out = dry.run(source), half.run(source), wet.run(source)
    assert max(abs(a - b) for a, b in zip(source, dry_out)) < 1e-6
    assert max(abs(m - .5 * (d + w))
               for d, m, w in zip(dry_out, half_out, wet_out)) < 1e-6
    legacy_input = (C.c_float * len(source))(*source)
    legacy_out = (C.c_float * len(source))()
    lib.legacy(legacy_input, legacy_out, len(source) // 2)
    assert max(abs(a - b) for a, b in zip(wet_out, legacy_out)) < 1e-6
    dry.params[8] = 1
    assert max(abs(a - b) for a, b in zip(dry.run(source), wet.run(source))) < 1e-6
    dry_mute = Instance()
    dry_mute.params[7], dry_mute.params[8] = 0, 0
    assert max(abs(a - b) for a, b in zip(source, dry_mute.run(source))) < 1e-6
    dry_hot = dry_mute.run([2, -2] * 16)
    assert max(abs(x) for x in dry_hot) <= .940001
    assert all(abs(abs(x) - .94) < 1e-6 for x in dry_hot)
    bypass = Instance()
    bypass.params[0] = 0
    assert max(abs(a - b) for a, b in zip(source, bypass.run(source))) < 1e-6
    assert max(map(abs, Instance().run([0.0] * 32768))) == 0
    low, high = Instance(), Instance()
    low.params[5], high.params[5] = 0, 1
    lo_out, hi_out = low.run(source)[-8192:], high.run(source)[-8192:]
    assert rms(hi_out) > rms(lo_out) * 1.5
    assert rms(hi_out) > .05
    mono = hi_out[::2]
    omega = 2 * math.pi * 220 / 44100
    start = 16384 - len(mono)
    sine = [math.sin(omega * (start + i)) for i in range(len(mono))]
    cosine = [math.cos(omega * (start + i)) for i in range(len(mono))]
    a = 2 * sum(x * y for x, y in zip(mono, sine)) / len(mono)
    b = 2 * sum(x * y for x, y in zip(mono, cosine)) / len(mono)
    residual = [x - a * y - b * z for x, y, z in zip(mono, sine, cosine)]
    assert rms(residual) > .1 * rms(mono)
    dark, bright = Instance(), Instance()
    dark.params[6], bright.params[6] = 0, 1
    high_freq = signal(.03, 4000)
    assert rms(bright.run(high_freq)[-8192:]) > 1.5 * rms(dark.run(high_freq)[-8192:])
    silent, quiet, loud = Instance(), Instance(), Instance()
    silent.params[7], quiet.params[7], loud.params[7] = 0, .2, .4
    assert max(map(abs, silent.run(source))) == 0
    q, l = quiet.run(source), loud.run(source)
    assert max(abs(4 * a - b) for a, b in zip(q, l)) < 1e-6
    assert rms(l) > .03
    tail = loud.run([0.0] * 65536)
    assert rms(tail[-8192:]) < .00001
    stereo = Instance()
    left = stereo.run([v for x in source[::2] for v in (x, 0)])
    assert rms(left[::2]) > .01 and max(map(abs, left[1::2])) == 0
    hot = Instance()
    hot.params[5], hot.params[7] = 1, 1
    output = hot.run(signal(4))
    assert .5 < max(map(abs, output)) <= .940001
    output = hot.run([float("nan"), float("inf")] * 1024)
    assert all(math.isfinite(x) and abs(x) <= .940001 for x in output)
    for mix in (0, .5, 1):
        hostile = Instance()
        hostile.params[7], hostile.params[8] = 1, mix
        output = hostile.run([float("nan"), float("inf"), -4, 4] * 512)
        assert all(math.isfinite(x) and abs(x) <= .940001 for x in output)
    print(f"Host checks passed; state {lib.state_size()} bytes; "
          f"Ctrl RMS {rms(lo_out):.4f}/{rms(hi_out):.4f}; ZDL {len(package)} bytes")
