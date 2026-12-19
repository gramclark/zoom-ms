#!/usr/bin/env python3
"""Verify the standalone compressor DSP and target descriptor."""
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

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
manifest = json.loads((HERE / "manifest.json").read_text())
assert manifest["effect_name"] == "Vulf" and manifest["display_name"] == "RBE"
assert manifest["output_name"] == "RBE" and manifest["fxid"] == 950
assert [p["name"] for p in manifest["params"]] == ["In", "Comp", "Wow", "LoFi", "Out", "Mix"]
assert [p["default"] for p in manifest["params"]] == [50, 50, 15, 50, 50, 100]
for other in (ROOT / "src/custom").glob("*/manifest.json"):
    if other != HERE / "manifest.json":
        assert json.loads(other.read_text())["fxid"] != manifest["fxid"], other
zdl = ROOT / "dist/RBE.ZDL"
assert not (ROOT / "dist/Vulf.ZDL").exists()
assert not (ROOT / "dist/Vulf.png").exists()
for other in ROOT.rglob("*.ZDL"):
    if other != zdl:
        assert struct.unpack_from("<H", other.read_bytes(), 64)[0] != manifest["fxid"], other
package = zdl.read_bytes()
assert struct.unpack_from("<H", package, 64)[0] == manifest["fxid"]
descriptor = package.index(b"OnOff\0")
assert package[descriptor + 0x30:descriptor + 0x3c].split(b"\0", 1)[0] == b"RBE"
assert b"Dll_Vulf\0" in package and b"ZDL_DYN_Vulf.out\0" in package
for index, param in enumerate(manifest["params"], 2):
    offset = descriptor + index * 0x30
    assert package[offset:offset + 8].split(b"\0", 1)[0].decode() == param["name"]
    assert struct.unpack_from("<II", package, offset + 12) == (param["max"], param["default"])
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

with tempfile.TemporaryDirectory() as tmp:
    directory = Path(tmp)
    wrapper = directory / "host.c"
    wrapper.write_text(
        '#include "' + str(HERE / "vulf.c") + '"\n'
        'unsigned state_size(void) { return sizeof(VulfState); }\n'
        'void render(uintptr_t *ctx, const float *in, float *out, unsigned n) {\n'
        ' float b[16]; unsigned j,i; ctx[5]=(uintptr_t)b;\n'
        ' for(j=0;j<n;j+=8) { for(i=0;i<8;i++){b[i]=in[2*(j+i)];b[i+8]=in[2*(j+i)+1];}'
        ' Fx_DLY_Vulf(ctx);'
        ' for(i=0;i<8;i++){out[2*(j+i)]=b[i];out[2*(j+i)+1]=b[i+8];} }\n'
        '}\n'
    )
    library = directory / "host.so"
    subprocess.run(["cc", "-O2", "-ffp-contract=off", "-Wno-unknown-pragmas",
                    "-shared", "-fPIC", "-I", str(ROOT / "src/airwindows/common"),
                    "-I", str(ROOT / "src/custom/common"), str(wrapper),
                    "-o", str(library)], check=True)
    lib = C.CDLL(str(library))
    lib.state_size.restype = C.c_uint
    fp = C.POINTER(C.c_float)
    lib.render.argtypes = [C.POINTER(C.c_size_t), fp, fp, C.c_uint]

    class Instance:
        def __init__(self, values=(.5, .5, .15, .5, .5, 1.0)):
            self.size = lib.state_size()
            self.arena = (C.c_uint64 * ((self.size + 31) // 8 + 4))()
            C.memset(C.addressof(self.arena), 0xA5, C.sizeof(self.arena))
            self.base = C.addressof(self.arena) + 16
            self.desc = (C.c_size_t * 2)(self.base, self.base + self.size)
            self.params = (C.c_float * 11)(1, 0, 0, 0, 0, *values)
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
            assert all(math.isfinite(x) and abs(x) <= .95001 for x in dst)
            return list(dst)

    def tone(n, amplitude=.4, frequency=440):
        return [v for i in range(n) for v in
                (amplitude * math.sin(2 * math.pi * frequency * i / 44100), 0.0)]

    samples = tone(32768)
    dry = Instance((.5, .5, .15, .5, .5, 0)).run(samples)
    assert max(abs(a - b) for a, b in zip(samples, dry)) < 1e-6
    gain = Instance((.25, .5, .15, .5, .5, 0)).run(samples)
    assert max(abs(a * .5 - b) for a, b in zip(samples, gain)) < 1e-6
    out_gain = Instance((.5, .5, .15, .5, .25, 0)).run(samples)
    assert max(abs(a * .5 - b) for a, b in zip(samples, out_gain)) < 1e-6
    no_comp = Instance((.5, 0, 0, 0, .5, 1)).run(samples)
    heavy = Instance((.5, 1, 0, 0, .5, 1)).run(samples)
    rms = lambda data: math.sqrt(sum(x * x for x in data) / len(data))
    assert rms(no_comp[-8192:]) < rms(dry[-8192:]) * .9
    assert rms(heavy[-8192:]) < rms(no_comp[-8192:]) * .7
    wobble = Instance((.5, .5, 1, 0, .5, 1)).run(samples)
    steady = Instance((.5, .5, 0, 0, .5, 1)).run(samples)
    assert rms([a - b for a, b in zip(wobble[8192:], steady[8192:])]) > .01
    silent = Instance((.5, .5, .15, .5, .5, 1)).run([0.0] * 8192)
    assert 0 < max(abs(x) for x in silent) < .0001
    clean_silence = Instance((.5, .5, .15, 0, .5, 1)).run([0.0] * 8192)
    assert max(abs(x) for x in clean_silence) == 0
    loud = Instance((1, 1, 1, 1, 1, 1)).run(tone(16384, 4))
    assert max(abs(x) for x in loud) <= .95001
    print(f"Standalone checks passed; state {lib.state_size()} bytes, package {len(package)} bytes")
