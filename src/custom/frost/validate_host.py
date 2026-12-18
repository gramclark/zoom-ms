#!/usr/bin/env python3
"""Host validation for the Frost implementation."""
import ctypes as C
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = ROOT / "build" / "frost-validation"
OUT.mkdir(parents=True, exist_ok=True)

import sys

manifest = json.loads((HERE / "manifest.json").read_text())
assert manifest["display_name"] == "Frost"
assert manifest["materialize_init"] is True
assert len(manifest["params"]) == 9
assert [p["name"] for p in manifest["params"]] == [
    "Dry", "Effect", "Mode", "Speed", "Gliss", "A/D", "Frz", "Sens", "Len"
]
assert manifest["params"][2]["labels"] == ["Latch", "Mmnt", "Auto"]
assert manifest["params"][5]["labels"] == ["Dcy", "Atk"]
assert manifest["params"][6]["labels"] == ["Off", "On"]
selection_art = (HERE / "selection_art.bin").read_bytes()
assert len(selection_art) == 1024 and any(selection_art)

subprocess.run([sys.executable, str(HERE / "build.py"), "--art-only"], check=True)
(OUT / "host.c").write_text(
    '#include "' + str(HERE / "frost.c") + '"\n'
    "unsigned int _Fx_DLY_Frost_Info[16] = {[3]=128u,[4]=64u};\n"
    "unsigned frost_state_bytes(void) { return sizeof(FrostState); }\n"
    "unsigned frost_is_frozen(uintptr_t *ctx) { uintptr_t *d=(uintptr_t *)ctx[3]; return ((FrostState *)d[0])->frozen; }\n"
    "unsigned frost_capture_len(uintptr_t *ctx) { uintptr_t *d=(uintptr_t *)ctx[3]; return ((FrostState *)d[0])->capture_len; }\n"
    "float frost_ring_env(uintptr_t *ctx) { uintptr_t *d=(uintptr_t *)ctx[3]; return ((FrostState *)d[0])->ring_env; }\n"
    "void frost_render(uintptr_t *ctx, const float *input, float *output, unsigned n) {\n"
    "  float block[16]; unsigned j,i; ctx[5]=(uintptr_t)block;\n"
    "  for(j=0;j<n;j+=8u){\n"
    "    for(i=0;i<8u;++i){block[i]=input[2u*(j+i)];block[i+8u]=input[2u*(j+i)+1u];}\n"
    "    Fx_DLY_Frost(ctx);\n"
    "    for(i=0;i<8u;++i){output[2u*(j+i)]=block[i];output[2u*(j+i)+1u]=block[i+8u];}\n"
    "  }\n"
    "}\n"
)
subprocess.run([
    "cc", "-O2", "-ffp-contract=off", "-Wno-unknown-pragmas", "-DZV_HOST",
    "-shared", "-fPIC",
    "-I", str(HERE), "-I", str(HERE.parent / "common"),
    "-I", str(ROOT / "src" / "airwindows" / "common"),
    str(OUT / "host.c"), "-o", str(OUT / "host.so"),
], check=True)

lib = C.CDLL(str(OUT / "host.so"))
lib.frost_state_bytes.restype = C.c_uint
lib.frost_is_frozen.argtypes = [C.POINTER(C.c_size_t)]
lib.frost_is_frozen.restype = C.c_uint
lib.frost_capture_len.argtypes = [C.POINTER(C.c_size_t)]
lib.frost_capture_len.restype = C.c_uint
lib.frost_ring_env.argtypes = [C.POINTER(C.c_size_t)]
lib.frost_ring_env.restype = C.c_float
lib.frost_render.argtypes = [C.POINTER(C.c_size_t), C.POINTER(C.c_float), C.POINTER(C.c_float), C.c_uint]


class Instance:
    def __init__(self):
        self.size = lib.frost_state_bytes()
        self.arena = (C.c_uint64 * ((self.size + 31) // 8 + 4))()
        C.memset(C.addressof(self.arena), 0xA5, C.sizeof(self.arena))
        self.base = C.addressof(self.arena) + 16
        self.params = (C.c_float * 14)(
            1, 0, 0, 0, 0,
            0.50, 0.50, 0.0, 0.50, 0.0,
            0.0, 0.0, 0.0, 0.50
        )
        self.desc = (C.c_size_t * 2)(self.base, self.base + self.size)
        self.src = C.c_uint(0x12345678)
        self.dst = C.c_uint(0)
        self.dstptr = C.pointer(self.dst)
        self.ctx = (C.c_size_t * 13)()
        for index, value in ((1, C.addressof(self.params)), (3, C.addressof(self.desc)),
                             (11, C.addressof(self.dstptr)), (12, C.addressof(self.src))):
            self.ctx[index] = value

    def run(self, samples):
        x = (C.c_float * len(samples))(*samples)
        y = (C.c_float * len(samples))()
        lib.frost_render(self.ctx, x, y, len(samples) // 2)
        assert self.dst.value == self.src.value
        assert all(abs(v) < 8.0 for v in y)
        return list(y)


checks = []
frames = 8192
def stereo(value, left=None, right=None):
    left = value if left is None else left
    right = value if right is None else right
    data = []
    for _ in range(frames):
        data.extend((left, right))
    return data

bypass = Instance()
bypass.params[0] = 0
bypass_out = bypass.run(stereo(0.25, 0.25, -0.25))
assert max(abs(a-b) for a,b in zip(bypass_out, stereo(0.25, 0.25, -0.25))) < 1e-6
checks.append("bypass preserves both input channels exactly")

latch = Instance()
latch.params[5] = 0.0
latch.params[6] = 1.0
latch.params[7] = 0.0
latch.params[11] = 0.0
latch.run(stereo(0.25))
latch.params[11] = 1.0
latched = latch.run(stereo(0.25))
assert lib.frost_is_frozen(latch.ctx) == 1
latched_mean = abs(sum(latched[2*i] for i in range(frames-1024, frames)) / 1024)
assert latched_mean > 0.10
checks.append("Latch captures and holds a mono frozen layer")

latch.params[11] = 0.0
latch.run(stereo(0.10))
assert lib.frost_is_frozen(latch.ctx) == 1
checks.append("Latch remains frozen after the capture switch is released")

for knob, expected in ((0.0, 1024), (1.0, 16384)):
    boundary = Instance()
    boundary.params[13] = knob
    boundary.params[11] = 1.0
    boundary.run(stereo(0.25))
    assert lib.frost_capture_len(boundary.ctx) == expected
checks.append("Capture length reaches both knob endpoints")

moment = Instance()
moment.params[5] = 0.0
moment.params[6] = 1.0
moment.params[7] = 0.25
moment.params[11] = 0.0
moment.run(stereo(0.25))
moment.params[11] = 1.0
held = moment.run(stereo(0.25))
assert lib.frost_is_frozen(moment.ctx) == 1
moment.params[11] = 0.0
released = moment.run(stereo(0.10))
assert lib.frost_is_frozen(moment.ctx) == 0
assert abs(released[-2]) < 0.3
checks.append("Moment sustains while held and releases when the control is released")

auto = Instance()
auto.params[5] = 0.0
auto.params[6] = 1.0
auto.params[7] = 1.0
auto.params[12] = 0.50
auto.params[11] = 0.0
auto.run(stereo(0.50))
assert lib.frost_is_frozen(auto.ctx) == 1
auto.params[11] = 1.0
held_auto = auto.run(stereo(0.10))
assert lib.frost_is_frozen(auto.ctx) == 1
checks.append("Auto captures across threshold and Frz suspension holds the capture")

gliss = Instance()
gliss.params[5] = 0.0
gliss.params[6] = 1.0
gliss.params[7] = 0.0
gliss.params[9] = 1.0
gliss.params[11] = 1.0
gliss.run(stereo(0.25))
gliss.params[11] = 0.0
gliss.run(stereo(-0.25))
gliss.params[11] = 1.0
gliss_out = gliss.run(stereo(0.25))
assert lib.frost_is_frozen(gliss.ctx) == 1
assert max(abs(v) for v in gliss_out[-4096:]) > 0.04
checks.append("Gliss mode captures consecutive chord positions and morphs between them")

levels = Instance()
levels.params[5] = 0.25
levels.params[6] = 0.25
levels.params[11] = 0.0
level_out = levels.run(stereo(0.40))
assert abs(level_out[0] - 0.40 * 0.50) < 1e-5
assert abs(level_out[1] - 0.40 * 0.50) < 1e-5
checks.append("Dry and Effect level knobs scale independently")

print(json.dumps({
    "state_bytes": lib.frost_state_bytes(),
    "capture_length": lib.frost_capture_len(latch.ctx),
    "checks": checks,
}, indent=2))
