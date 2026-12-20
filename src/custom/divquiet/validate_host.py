#!/usr/bin/env python3
"""Exercise routing and reduction using the compiled callback on the host."""
import ctypes as C
import json
import math
import struct
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
manifest = json.loads((HERE / "manifest.json").read_text())

with tempfile.TemporaryDirectory(prefix="divquiet-") as tmp:
    tmp = Path(tmp)
    wrapper = tmp / "wrapper.c"
    wrapper.write_text(
        '#include "' + str(HERE / "divquiet.c") + '"\n'
        "#undef MAGIC\n"
        '#include "' + str(ROOT / "src/custom/sidecmp/sidecmp.c") + '"\n'
        "unsigned int _Fx_DLY_SideCmp_Info[16] = {[3]=128u,[4]=64u};\n"
        "unsigned div_state_size(void) { return sizeof(DivQuietState); }\n"
        "unsigned pump_state_size(void) { return sizeof(SideCmpState); }\n"
    )
    libpath = tmp / "host.so"
    subprocess.run([
        "cc", "-O2", "-ffp-contract=off", "-Wno-unknown-pragmas", "-DZV_HOST",
        "-shared", "-fPIC", "-I", str(ROOT / "src/custom/common"),
        "-I", str(ROOT / "src/airwindows/common"),
        "-I", str(ROOT / "src/custom/sidecmp"),
        str(wrapper), "-o", str(libpath),
    ], check=True)
    lib = C.CDLL(str(libpath))
    for name in ("div_state_size", "pump_state_size"):
        getattr(lib, name).restype = C.c_uint
    pointer = C.POINTER(C.c_size_t)
    for name in ("Fx_DLY_DivQuiet", "Fx_DLY_SideCmp"):
        getattr(lib, name).argtypes = [pointer]

    class Context:
        def __init__(self, params, size):
            self.p = (C.c_float * 14)(*params)
            self.fx = (C.c_float * 16)()
            self.dry = (C.c_float * 16)()
            self.arena = (C.c_uint64 * ((size + 31) // 8))()
            C.memset(C.addressof(self.arena), 0xA5, C.sizeof(self.arena))
            base = C.addressof(self.arena) + 8
            self.desc = (C.c_size_t * 2)(base, base + size)
            self.src = C.c_uint(1234)
            self.dst = C.c_uint()
            self.dstptr = C.pointer(self.dst)
            self.ctx = (C.c_size_t * 13)()
            for idx, addr in ((1, C.addressof(self.p)), (3, C.addressof(self.desc)),
                              (4, C.addressof(self.dry)), (5, C.addressof(self.fx)),
                              (11, C.addressof(self.dstptr)), (12, C.addressof(self.src))):
                self.ctx[idx] = addr
            self.base, self.size = base, size

        def run(self, l, r, callback=lib.Fx_DLY_DivQuiet):
            self.fx[:] = l + r
            callback(self.ctx)
            assert self.dst.value == 1234
            assert C.string_at(self.base - 8, 8) == b"\xa5" * 8
            assert C.string_at(self.base + self.size, 8) == b"\xa5" * 8
            return list(self.fx), list(self.dry)

    def fresh(threshold=0, decay=0.5, depth=1, mix=1):
        return Context([1, 0, 0, 0, 0, 1, 0, threshold, decay, depth, mix],
                       lib.div_state_size())

    def near(a, b, tol=1e-6):
        assert all(abs(x - y) < tol for x, y in zip(a, b)), (a, b)

    sig_l = [0.01 * (i - 3) for i in range(8)]
    sig_r = [0.1 * (i + 1) for i in range(8)]
    div = fresh()
    fx, dry = div.run(sig_l, sig_r)
    near(fx, sig_l + [0.0] * 8)
    near(dry, sig_l + sig_r)
    div.p[5], div.p[6], div.p[0] = 0.5, 0.25, 0
    fx, dry = div.run(sig_l, sig_r)
    near(fx, [x * 0.5 for x in sig_l] + [x * 0.25 for x in sig_r])
    near(dry, [0.0] * 8 + sig_r)

    quiet = fresh(1, 0, 1, 1)
    previous = 0.001
    max_step = 0
    for _ in range(5000):
        fx, dry = quiet.run([0.001] * 8, [0.8] * 8)
        for sample in fx[:8]:
            max_step = max(max_step, abs(sample - previous))
            previous = sample
    assert fx[0] < 0.00003 and max_step < 0.000002
    near(dry, [0.001] * 8 + [0.8] * 8)
    for _ in range(200):
        fx, dry = quiet.run([0.5] * 8, [0.8] * 8)
    assert fx[0] > 0.49
    for _ in range(2000):
        fx, dry = quiet.run([0.001] * 8, [0.8] * 8)
    assert fx[0] < 0.0001
    quiet.p[7] = 0
    for _ in range(100):
        fx, _ = quiet.run([0.001] * 8, [0.8] * 8)
    near(fx[:8], [0.001] * 8)
    drymix = fresh(1, 0, 1, 0)
    for _ in range(5000):
        fx, _ = drymix.run([0.001] * 8, [0.8] * 8)
    near(fx[:8], [0.001] * 8)

    # A quiet, deterministic broadband signal is reduced; a sustained tone
    # above threshold opens the expander without changing either Dry channel.
    div = fresh(0.7, 0, 1, 1)
    seed = 12345
    noise_input, noise_output = [], []
    for _ in range(5000):
        block = []
        for _ in range(8):
            seed = (1664525 * seed + 1013904223) & 0xFFFFFFFF
            block.append(((seed / 0xFFFFFFFF) * 2 - 1) * 0.002)
        fx, dry = div.run(block, [0.6] * 8)
        noise_input.extend(block)
        noise_output.extend(fx[:8])
        near(dry, block + [0.6] * 8)
    assert sum(x*x for x in noise_output[-8000:]) < sum(
        x*x for x in noise_input[-8000:]) * 0.005
    tone_in, tone_out = [], []
    for block_index in range(500):
        block = [0.3 * math.sin(2 * math.pi * 440 * (block_index * 8 + i) / 44100)
                 for i in range(8)]
        fx, _ = div.run(block, [0.6] * 8)
        tone_in.extend(block)
        tone_out.extend(fx[:8])
    assert sum(x*x for x in tone_out[-800:]) > 0.98 * sum(x*x for x in tone_in[-800:])
    div.ctx[3] = 0
    fx, dry = div.run(sig_l, sig_r)
    near(fx, sig_l + [0.0] * 8)
    near(dry, sig_l + sig_r)

    # Verify independent signal/key routing through the actual Pump It callback.
    for mode in (0.03, 0.04, 0.05):
        div = fresh(0.8, 0, 1, 1)
        pump = Context([1, 0, 0, 0, 0, 0, 1, 0, 0.45, 0.01,
                        mode, 0.5, 0.5, 0], lib.pump_state_size())
        for _ in range(1000):
            fx, dry = div.run([0.3] * 8, [0.8] * 8)
            pump.fx[:] = fx
            pump.dry[:] = dry
            lib.Fx_DLY_SideCmp(pump.ctx)
        near(pump.dry[8:], [0.8] * 8)
        assert max(abs(x) for x in pump.fx[:8]) < (0.81 if mode < 0.035 else 0.001)
        near(pump.fx[8:], [0.0 if mode > 0.045 else 0.8] * 8)

package = (ROOT / "dist/DivQuiet.ZDL").read_bytes()
assert package[60] == manifest["gid"]
assert struct.unpack_from("<H", package, 64)[0] == manifest["fxid"]
for other in (ROOT / "src/custom").glob("*/manifest*.json"):
    if other.parent != HERE:
        m = json.loads(other.read_text())
        assert (m["gid"], m["fxid"]) != (manifest["gid"], manifest["fxid"])
for other in (ROOT / "dist").glob("*.ZDL"):
    if other.name != "DivQuiet.ZDL":
        data = other.read_bytes()
        assert (data[60], struct.unpack_from("<H", data, 64)[0]) != (
            manifest["gid"], manifest["fxid"]), other
print("DivQuiet routing, reduction, smoothing, key preservation and Pump It modes passed.")
