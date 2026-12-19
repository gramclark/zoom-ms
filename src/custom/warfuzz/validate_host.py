#!/usr/bin/env python3
"""Check the package and exercise the actual DSP on the host."""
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
from zdl_size_guard import check

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
manifest = json.loads((HERE / "manifest.json").read_text())
assert (manifest["gid"], manifest["fxid"]) == (1, 958)
assert [p["name"] for p in manifest["params"]] == ["Fuzz", "Tone", "Level", "Mix"]
assert [p["default"] for p in manifest["params"]] == [55, 50, 25, 100]
path = ROOT / "dist/WarFuzz.ZDL"
package = path.read_bytes()
assert package[60] == manifest["gid"]
assert struct.unpack_from("<H", package, 64)[0] == manifest["fxid"]
assert (package[60] << 24 | struct.unpack_from("<H", package, 64)[0]) == 0x010003BE
for other in (ROOT / "src/custom").glob("*/manifest.json"):
    if other != HERE / "manifest.json":
        m = json.loads(other.read_text())
        assert (m["gid"], m["fxid"]) != (manifest["gid"], manifest["fxid"]), other
for other in ROOT.rglob("*.ZDL"):
    if other != path:
        b = other.read_bytes()
        assert (b[60], struct.unpack_from("<H", b, 64)[0]) != (1, 958), other
assert len(path.stem) <= 8
assert sum(p.stem[:8].upper() == path.stem.upper() for p in path.parent.glob("*.ZDL")) == 1
parsed = Zdl.load(path)
assert 76 + len(parsed.elf) == len(package)
assert struct.unpack_from("<I", package, 16)[0] == len(parsed.elf)
descriptor = parsed.elf.index(b"OnOff\0")
assert parsed.elf[descriptor + 0x30:descriptor + 0x3c].rstrip(b"\0") == b"War Fuzz"
for index, param in enumerate(manifest["params"], 2):
    offset = descriptor + index * 0x30
    assert parsed.elf[offset:offset + 8].split(b"\0", 1)[0].decode() == param["name"]
    assert struct.unpack_from("<II", parsed.elf, offset + 12) == (param["max"], param["default"])
pixels, _ = decode_picture(str(path))
assert pixels == cover().pixels
info = read_image_info(str(path))
assert (info["width"], info["height"], info["count"]) == (128, 64, 4)
expected = Image.new("RGBA", (128, 64))
expected.putdata([(0, 0, 0, 255) if bit else (255, 255, 255, 0)
                  for row in pixels for bit in row])
height = min(96, round(64 * PIXEL_ASPECT))
expected = expected.resize((128, height), Image.Resampling.NEAREST)
thumbnail = Image.new("RGBA", (128, 96), (255, 255, 255, 0))
thumbnail.paste(expected, (0, (96 - height) // 2))
actual = Image.open(path.with_suffix(".png")).convert("RGBA")
assert actual.size == thumbnail.size and actual.tobytes() == thumbnail.tobytes()
size, loadable = check(path)

with tempfile.TemporaryDirectory() as tmp:
    directory = Path(tmp)
    wrapper = directory / "host.c"
    wrapper.write_text(
        '#include "' + str(HERE / "warfuzz.c") + '"\n'
        'unsigned state_size(void) { return sizeof(WarState); }\n'
        'void render(uintptr_t *ctx, const float *in, float *out, unsigned n) {\n'
        ' float b[16]; unsigned j,i; ctx[5]=(uintptr_t)b;\n'
        ' for(j=0;j<n;j+=8) { for(i=0;i<8;i++){b[i]=in[2*(j+i)];b[i+8]=in[2*(j+i)+1];}'
        ' Fx_DLY_WarFuzz(ctx);'
        ' for(i=0;i<8;i++){out[2*(j+i)]=b[i];out[2*(j+i)+1]=b[i+8];} }\n'
        '}\n'
    )
    library = directory / "host.so"
    subprocess.run(["cc", "-O2", "-ffp-contract=off", "-Wno-unknown-pragmas",
                    "-shared", "-fPIC", "-I", str(ROOT / "src/airwindows/common"),
                    str(wrapper), "-o", str(library)], check=True)
    lib = C.CDLL(str(library))
    lib.state_size.restype = C.c_uint
    fp = C.POINTER(C.c_float)
    lib.render.argtypes = [C.POINTER(C.c_size_t), fp, fp, C.c_uint]

    class Instance:
        def __init__(self, values=(.55, .5, .25), mix=1):
            self.size = lib.state_size()
            self.arena = (C.c_uint64 * ((self.size + 31) // 8 + 4))()
            C.memset(C.addressof(self.arena), 0xA5, C.sizeof(self.arena))
            self.base = C.addressof(self.arena) + 16
            self.desc = (C.c_size_t * 2)(self.base, self.base + self.size)
            self.params = (C.c_float * 9)(1, 0, 0, 0, 0, *values, mix)
            self.src, self.dst = C.c_uint(123), C.c_uint(0)
            self.dstptr = C.pointer(self.dst)
            self.ctx = (C.c_size_t * 13)()
            for idx, ptr in ((1, C.addressof(self.params)), (3, C.addressof(self.desc)),
                             (11, C.addressof(self.dstptr)), (12, C.addressof(self.src))):
                self.ctx[idx] = ptr

        def run(self, data):
            assert len(data) % 16 == 0
            src = (C.c_float * len(data))(*data)
            dst = (C.c_float * len(data))()
            lib.render(self.ctx, src, dst, len(data) // 2)
            assert self.dst.value == 123
            assert C.string_at(self.base - 16, 16) == b"\xa5" * 16
            assert C.string_at(self.base + self.size, 16) == b"\xa5" * 16
            return list(dst)

    def signal(freq=220, amp=.1, count=16384):
        return [v for i in range(count) for v in
                (amp * math.sin(2 * math.pi * freq * i / 44100), 0.0)]

    def rms(data):
        return math.sqrt(sum(x * x for x in data) / len(data))

    source = signal()
    bypass = Instance()
    bypass.params[0] = 0
    assert max(abs(a - b) for a, b in zip(source, bypass.run(source))) < 1e-6
    assert max(map(abs, Instance().run([0.0] * 8192))) == 0
    assert max(map(abs, Instance((1, .5, 0)).run(source))) == 0
    low, high = (Instance((v, .5, .25)).run(source)[-8192::2] for v in (0, 1))
    assert rms(high) > 2 * rms(low)
    dark_low = rms(Instance((0, 0, .25)).run(signal(80, .01))[-8192::2])
    bright_low = rms(Instance((0, 1, .25)).run(signal(80, .01))[-8192::2])
    dark_high = rms(Instance((0, 0, .25)).run(signal(4000, .01))[-8192::2])
    bright_high = rms(Instance((0, 1, .25)).run(signal(4000, .01))[-8192::2])
    assert dark_low > bright_low * 1.5
    assert bright_high > dark_high * 3
    a = Instance((.5, .5, .2)).run(source)
    b = Instance((.5, .5, .4)).run(source)
    assert max(abs(4 * x - y) for x, y in zip(a, b)) < 1e-6
    assert max(map(abs, b[1::2])) == 0
    stereo = [v for i in range(16384) for v in
              (.12 * math.sin(2 * math.pi * 220 * i / 44100),
               .08 * math.sin(2 * math.pi * 330 * i / 44100))]
    dry = Instance((.5, .5, 0), 0).run(stereo)
    wet = Instance((.5, .5, .25), 1).run(stereo)
    half = Instance((.5, .5, .25), .5).run(stereo)
    assert max(abs(x - y) for x, y in zip(stereo, dry)) < 1e-6
    assert max(abs(m - .5 * (d + w)) for m, d, w in zip(half, dry, wet)) < 1e-6
    muted_wet = Instance((.5, .5, 0), .5).run(stereo)
    assert max(abs(x * .5 - y) for x, y in zip(stereo, muted_wet)) < 1e-6
    changing = Instance((.5, .5, .25), 1)
    changing.run(stereo)
    changing.params[8] = 0
    changed = changing.run(stereo * 2)
    assert max(abs(x - y) for x, y in zip(stereo[-2048:], changed[-2048:])) < 1e-6
    changing.params[8] = 1
    changed = changing.run(stereo * 2)
    continuous_wet = Instance((.5, .5, .25), 1).run(stereo * 5)
    assert max(abs(x - y) for x, y in zip(continuous_wet[-2048:], changed[-2048:])) < 1e-6
    hot_dry = Instance((1, 1, 1), 0).run(signal(amp=4))
    assert .5 < max(map(abs, hot_dry)) <= .940001
    hot_mix = Instance((1, 1, 1), .5).run(signal(amp=4))
    assert .5 < max(map(abs, hot_mix)) <= .940001
    assert all(math.isfinite(x) for x in hot_mix)
    hot = Instance((1, 1, 1)).run(signal(amp=4))
    assert .5 < max(map(abs, hot)) <= .940001
    assert all(math.isfinite(x) for x in hot)
    hostile = Instance((1, 1, 1)).run([float("nan"), float("inf")] * 1024)
    assert all(math.isfinite(x) and abs(x) <= .940001 for x in hostile)
    print(f"Host checks passed; state {lib.state_size()} bytes; "
          f"ZDL {size} bytes, loadable {loadable} bytes; "
          f"tone low dark/bright {dark_low:.5f}/{bright_low:.5f}, "
          f"high {dark_high:.5f}/{bright_high:.5f}")
