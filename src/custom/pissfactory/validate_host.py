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
from decode_picture import decode_picture, read_image_info
from lcd_geometry import PIXEL_ASPECT
from zdl import Zdl

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
manifest = json.loads((HERE / "manifest.json").read_text())
assert [p["name"] for p in manifest["params"]] == [
    "Gate", "Comp", "Drive", "Stab", "Voice", "Level", "Dry", "Piss", "Output"
]
assert manifest["params"][4]["labels"] == ["Norm", "Fat", "Rev", "Sil", "FatLo"]
assert [p["default"] for p in manifest["params"][-3:]] == [0, 100, 0]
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
assert manifest["display_name"] == "PissFctry"
assert b"Dll_PissFactory\0" in parsed.elf
assert b"ZDL_DYN_PissFactory.out\0" in parsed.elf
descriptor = parsed.elf.index(b"OnOff\0")
name_field = parsed.elf[descriptor + 0x30:descriptor + 0x3c]
assert name_field == b"PissFctry\0\0\0"
for index, param in enumerate(manifest["params"], start=2):
    offset = descriptor + index * 0x30
    assert parsed.elf[offset:offset + 8].split(b"\0", 1)[0].decode() == param["name"]
    assert struct.unpack_from("<II", parsed.elf, offset + 0x0C) == (
        param["max"], param["default"]
    )
    assert struct.unpack_from("<I", parsed.elf, offset + 0x2C)[0] == (
        4 if index == 10 else 0
    )
for index in (4, 8):
    assert struct.unpack_from("<I", parsed.elf, descriptor + (index + 2) * 0x30 + 0x24)[0]
pixels, _ = decode_picture(str(zdl))
assert pixels == cover().pixels
source = Image.open(HERE / "cover.png")
assert source.mode == "1" and source.size == (128, 64)
assert pixels == [[int(not source.getpixel((x, y))) for x in range(128)]
                  for y in range(64)]
info = read_image_info(str(zdl))
assert info and (info["width"], info["height"], info["count"]) == (128, 64, 9)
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
        'unsigned int _Fx_DLY_PissFactory_Info[24] = {[3]=128u,[4]=64u};\n'
        'void try_box(unsigned ok, unsigned *info) { zv_hide_knob_boxes_if_ok(ok, info); }\n'
        'void clear_box(unsigned *info) { zv_clear_knob_box(info); }\n'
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
        "cc", "-O2", "-ffp-contract=off", "-Wno-unknown-pragmas", "-DZV_HOST",
        "-shared", "-fPIC", "-I", str(ROOT / "src/airwindows/common"),
        "-I", str(ROOT / "src/custom/common"),
        str(wrapper), "-o", str(library)
    ], check=True)
    lib = C.CDLL(str(library))
    lib.state_size.restype = C.c_uint
    lib.try_box.argtypes = [C.c_uint, C.POINTER(C.c_uint)]
    lib.clear_box.argtypes = [C.POINTER(C.c_uint)]
    info = (C.c_uint * 24)()
    info[12], info[16], info[20] = 1, 2, 3
    lib.try_box(0, info)
    lib.try_box(1, info)
    assert (info[12], info[16], info[20]) == (1, 2, 3)
    box = (C.c_uint * 6)(20, 15, 11, 0, 2, 0)
    lib.clear_box(box)
    assert list(box) == [0, 0, 11, 0, 2, 0]
    other = (C.c_uint * 6)(20, 14, 11, 0, 2, 0)
    lib.clear_box(other)
    assert list(other) == [20, 14, 11, 0, 2, 0]
    lib.render.argtypes = [C.POINTER(C.c_size_t), C.POINTER(C.c_float),
                           C.POINTER(C.c_float), C.c_uint]
    for callback, labels in ((lib.ZDL_GetLabel_4, manifest["params"][4]["labels"]),
                             (lib.ZDL_GetLabel_8, manifest["params"][8]["labels"])):
        callback.argtypes = [C.c_uint, C.POINTER(C.c_char)]
        for value, label in enumerate(labels):
            buf = C.create_string_buffer(16)
            assert callback(value, buf) == len(label) and buf.value.decode() == label

    class Instance:
        def __init__(self):
            self.size = lib.state_size()
            self.arena = (C.c_uint64 * ((self.size + 31) // 8 + 4))()
            C.memset(C.addressof(self.arena), 0xA5, C.sizeof(self.arena))
            self.base = C.addressof(self.arena) + 16
            self.desc = (C.c_size_t * 2)(self.base, self.base + self.size)
            self.params = (C.c_float * 14)(1, 0, 0, 0, 0, .2, .5, .65, 1, 0, .3, 0, 1, 0)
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
    assert rms(loud[-4096:]) > 0.03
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
    assert rms(normal_osc) > .015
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
    assert rms(left_only[::2]) > .015 and max(map(abs, left_only[1::2])) < 1e-8

    variants = []
    for voice in range(5):
        fuzz = Instance()
        fuzz.params[5], fuzz.params[9], fuzz.params[10] = 0, voice * .01, .25
        out = fuzz.run(signal(.045, frequency=110))
        assert rms(out[-8192::2]) > .005 and rms(out[-8191::2]) > .005
        variants.append(out[-8192::2])
        unstable = Instance()
        unstable.params[5], unstable.params[8], unstable.params[9] = 0, 0, voice * .01
        assert rms(unstable.run(silence)[-8192:]) > .005
        gated = Instance()
        gated.params[5], gated.params[9] = 1, voice * .01
        assert rms(gated.run(signal(.025))[-4096:]) < .0001
        for mode in (0, .01):
            bounded = Instance()
            bounded.params[5], bounded.params[7], bounded.params[9] = 0, 1, voice * .01
            bounded.params[10], bounded.params[11], bounded.params[13] = 1, 1, mode
            extreme = bounded.run(signal(4, count=4096))
            assert all(math.isfinite(x) and abs(x) <= .940001 for x in extreme)
            if mode:
                assert extreme[::2] == extreme[1::2]
    assert rms([a - b for a, b in zip(variants[0], variants[2])]) > .005
    assert rms([a - b for a, b in zip(variants[0], variants[3])]) > .005
    assert rms([a - b for a, b in zip(variants[1], variants[4])]) > .005

    mix_input = [v for i in range(4096)
                 for v in (.12 * math.sin(2 * math.pi * 220 * i / 44100),
                           .08 * math.sin(2 * math.pi * 330 * i / 44100))]
    clean, wet, mixed, silent = Instance(), Instance(), Instance(), Instance()
    clean.params[11], clean.params[12] = 1, 0
    clean.params[10] = 0
    wet.params[11], wet.params[12] = 0, 1
    mixed.params[11], mixed.params[12] = .5, .25
    silent.params[11], silent.params[12] = 0, 0
    clean_out, wet_out = clean.run(mix_input), wet.run(mix_input)
    mixed_out, silent_out = mixed.run(mix_input), silent.run(mix_input)
    assert max(abs(a - b) for a, b in zip(clean_out, mix_input)) < 1e-6
    assert rms(wet_out) > .05
    assert max(abs(c - .5 * a - .25 * b)
               for a, b, c in zip(clean_out, wet_out, mixed_out)) < 1e-6
    assert max(map(abs, silent_out)) == 0
    mono = Instance()
    mono.params[11], mono.params[12], mono.params[13] = .5, .25, .01
    mono_out = mono.run(mix_input)
    assert mono_out[::2] == mono_out[1::2]
    assert max(abs(m - .5 * (l + r))
               for m, l, r in zip(mono_out[::2], mixed_out[::2], mixed_out[1::2])) < 1e-6
    for channel in (0, 1):
        only = Instance()
        only.params[11], only.params[12], only.params[13] = 1, 0, .01
        frames = [v for i in range(1024)
                  for v in ((.2 if channel == 0 else 0), (.2 if channel == 1 else 0))]
        out = only.run(frames)
        assert all(abs(x - .1) < 1e-6 for x in out)
    opposed = Instance()
    opposed.params[11], opposed.params[12], opposed.params[13] = 1, 0, .01
    assert max(map(abs, opposed.run([.2, -.2] * 1024))) == 0
    hot_mix = Instance()
    hot_mix.params[10], hot_mix.params[11], hot_mix.params[12] = 1, 1, 1
    hot_out = hot_mix.run(signal(4, count=32768))
    assert .5 < max(map(abs, hot_out)) <= .940001

    # Measure output ratios on the same nonlinear signal, below limiting.
    # This proves the taper changes volume, not the pre-level fuzz waveform.
    levels = {}
    source = signal(.2, frequency=220, count=16384)
    for setting in (0.1, 0.2, 0.3, 0.4, 0.5):
        fuzz = Instance()
        fuzz.params[5], fuzz.params[10] = 0, setting
        levels[setting] = fuzz.run(source)[-8192::2]
    reference = levels[0.5]
    for setting, rendered in levels.items():
        expected_ratio = (setting / 0.5) ** 2
        assert abs(rms(rendered) / rms(reference) - expected_ratio) < 1e-5
        assert max(abs(a - expected_ratio * b)
                   for a, b in zip(rendered, reference)) < 1e-5
    assert all(rms(levels[a]) < rms(levels[b])
               for a, b in zip((.1, .2, .3, .4), (.2, .3, .4, .5)))
    legacy_default = Instance()
    legacy_default.params[5], legacy_default.params[10] = 0, math.sqrt(.3)
    legacy_output = legacy_default.run(source)[-8192::2]
    ratio = rms(levels[.3]) / rms(legacy_output)
    assert abs(ratio - .3) < 1e-5
    # Subtract the best-fitting fundamental to confirm audible nonlinear content.
    samples = reference
    omega = 2 * math.pi * 220 / 44100
    start = 16384 - len(samples)
    sin = [math.sin(omega * (start + i)) for i in range(len(samples))]
    cos = [math.cos(omega * (start + i)) for i in range(len(samples))]
    a = 2 * sum(x * y for x, y in zip(samples, sin)) / len(samples)
    b = 2 * sum(x * y for x, y in zip(samples, cos)) / len(samples)
    residual = [x - a * y - b * z for x, y, z in zip(samples, sin, cos)]
    assert rms(residual) > 0.10 * rms(samples)

    print(f"Host checks passed; state {lib.state_size()} bytes; "
          f"50 Hz normal/fat RMS {nr:.4f}/{fr:.4f}; "
          f"default/old default gain {ratio:.4f}; peak {max(map(abs, output)):.6f}")
