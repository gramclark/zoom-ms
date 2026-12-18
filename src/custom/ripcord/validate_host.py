#!/usr/bin/env python3
"""Check Ripcord and a modeled MIDISTOMP v2.0.5 signal path on the host."""
import ctypes as C
import json
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
manifest = json.loads((HERE / "manifest.json").read_text())
assert [(p["name"], p["default"]) for p in manifest["params"]] == [
    ("LVol", 100), ("RVol", 100), ("Phase", 0)
]

with tempfile.TemporaryDirectory(prefix="ripcord-test-") as directory:
    directory = Path(directory)
    wrapper = directory / "pump.c"
    wrapper.write_text(
        '#include "' + str(ROOT / "src/custom/sidecmp/sidecmp.c") + '"\n'
        "unsigned int _Fx_DLY_SideCmp_Info[16] = {[3]=128u,[4]=64u};\n"
        "unsigned pump_state_bytes(void) { return sizeof(SideCmpState); }\n"
    )
    library = directory / "ripcord.so"
    subprocess.run([
        "cc", "-O2", "-ffp-contract=off", "-Wno-unknown-pragmas", "-DZV_HOST",
        "-shared", "-fPIC",
        "-I", str(ROOT / "src/custom/common"),
        "-I", str(ROOT / "src/airwindows/common"),
        "-I", str(ROOT / "src/custom/sidecmp"),
        str(HERE / "ripcord.c"), str(wrapper), "-o", str(library),
    ], check=True)
    lib = C.CDLL(str(library))
    lib.pump_state_bytes.restype = C.c_uint
    pointer = C.POINTER(C.c_size_t)
    lib.Fx_DLY_Ripcord.argtypes = [pointer]
    lib.Fx_DLY_SideCmp.argtypes = [pointer]

    class Context:
        def __init__(self, params, fx, dry, acc, state_bytes=0):
            self.params = (C.c_float * 14)(*params)
            self.fx = (C.c_float * 16)(*fx)
            self.dry = (C.c_float * 16)(*dry)
            self.acc = (C.c_float * 16)(*acc)
            self.src = C.c_uint(0x12345678)
            self.dst = C.c_uint(0)
            self.dstptr = C.pointer(self.dst)
            self.ctx = (C.c_size_t * 13)()
            for index, value in (
                (1, C.addressof(self.params)), (4, C.addressof(self.dry)),
                (5, C.addressof(self.fx)), (6, C.addressof(self.acc)),
                (11, C.addressof(self.dstptr)), (12, C.addressof(self.src)),
            ):
                self.ctx[index] = value
            if state_bytes:
                self.arena = (C.c_uint64 * ((state_bytes + 7) // 8))()
                base = C.addressof(self.arena)
                self.desc = (C.c_size_t * 2)(base, base + state_bytes)
                self.ctx[3] = C.addressof(self.desc)

    def close(actual, expected, tolerance=1e-6):
        assert len(actual) == len(expected)
        assert all(abs(a - b) <= tolerance for a, b in zip(actual, expected)), (
            list(actual), list(expected)
        )

    original_fx = [0.02 * (i + 1) for i in range(8)] + [-0.3] * 8
    original_dry = [0.11] * 8 + [0.7] * 8
    original_acc = [0.03] * 16
    tap = Context([1, 0, 0, 0, 0, 1, 1, 0], original_fx, original_dry, original_acc)
    lib.Fx_DLY_Ripcord(tap.ctx)
    close(tap.fx, original_fx)
    close(tap.dry, original_dry)
    close(tap.acc, [0.03 + x for x in original_fx[:8]] * 2)
    assert tap.dst.value == tap.src.value

    tap.params[0] = 0
    before = list(tap.acc)
    lib.Fx_DLY_Ripcord(tap.ctx)
    close(tap.acc, before)
    tap.acc[:] = [0.0] * 16
    lib.Fx_DLY_Ripcord(tap.ctx)
    close(tap.acc, [0.0] * 16)
    tap.params[0] = 1
    tap.params[5], tap.params[6], tap.params[7] = 0.5, 0.25, 0.01
    tap.acc[:] = original_acc
    lib.Fx_DLY_Ripcord(tap.ctx)
    close(tap.acc, [0.03 + x * 0.5 for x in original_fx[:8]] +
          [0.03 - x * 0.25 for x in original_fx[:8]])
    tap.params[0] = float("nan")
    before = list(tap.acc)
    lib.Fx_DLY_Ripcord(tap.ctx)
    close(tap.acc, before)

    def render(active, phase, kick, direct=0.2, loop=0.13):
        # Div0 has already preserved the kick in dry R; model a mono PRE signal.
        dry = [0.2] * 8 + [kick] * 8
        fx = [direct] * 8 + [0.0] * 8
        rip = Context([active, 0, 0, 0, 0, 1, 1, phase], fx, dry, [0.0] * 16)
        # 0Sum, hard duck, unity program and no audible kick in the sum.
        pump = Context(
            [1, 0, 0, 0, 0, 0.28, 1, 0.2, 0.45, 0.03, 0.03, 0.5, 0, 0],
            [0.0] * 16, dry, [0.0] * 16, lib.pump_state_bytes()
        )
        for _ in range(1200):
            rip.fx[:] = fx
            rip.dry[:] = dry
            rip.acc[:] = [0.0] * 16
            lib.Fx_DLY_Ripcord(rip.ctx)
            pre = list(rip.fx)
            preserved = list(rip.acc)
            # Split sends PRE L to A on both channels. A modeled looper records
            # this live input and produces a loop plus some live monitoring.
            loop_input = [pre[i] for i in range(8)]
            a = [0.25 * x + loop for x in loop_input] * 2
            # v2.0.5 bus_join folds bus-only Acc into A, then restores PRE Acc.
            bus_acc = [value + 0.015 for value in preserved]
            a = [a[i] + bus_acc[i] - preserved[i] for i in range(16)]
            acc = list(preserved)
            # B can also contribute to its own bus, which is muted at MIX.
            bus_acc = [value + 0.25 for value in acc]
            b = [0.1 + bus_acc[i] - preserved[i] for i in range(16)]
            acc = list(preserved)
            assert all(value > 0.0 for value in b)
            # B is muted after it runs; MIX gives A to POST at unity.
            pump.fx[:] = a
            pump.dry[:] = rip.dry
            lib.Fx_DLY_SideCmp(pump.ctx)
            # A later POST effect changes the loop/processed path only.
            post = [x * 0.6 for x in pump.fx]
            output = [post[i] + acc[i] for i in range(16)]
            # MIDISTOMP Master = 100 and final linked limiter.
            peak = max(abs(x) for x in output)
            gain = min(1.0, 0.98 / peak) if peak else 1.0
            output = [x * gain for x in output]
        return output, loop_input, list(pump.fx), list(pump.dry)

    off, off_loop, off_pump, off_dry = render(0, 0, 0.8)
    on, on_loop, on_pump, on_dry = render(1, 0, 0.8)
    inverted, _, _, _ = render(1, 0.01, 0.8)
    no_kick, _, no_kick_pump, _ = render(0, 0, 0.0)
    close(on_loop, off_loop)
    close(on_loop, [0.2] * 8)
    close(on_pump, off_pump)
    close(on_dry, off_dry)
    close(on_dry[8:], [0.8] * 8)
    close([a - b for a, b in zip(on, off)], [0.2] * 16)
    close([a - b for a, b in zip(inverted, off)], [0.2] * 8 + [-0.2] * 8)
    assert max(abs(x) for x in off_pump) < max(abs(x) for x in no_kick_pump) * 0.1
    assert max(abs(x) for x in no_kick) > max(abs(x) for x in off)
    limited, _, _, _ = render(1, 0, 0.0, direct=0.9, loop=0.7)
    assert max(abs(x) for x in limited) <= 0.980001

print("Ripcord callback, bypass, polarity, dry-R sidechain and modeled v2.0.5 routing passed.")
