#!/usr/bin/env python3
"""Host validation for the Frost implementation."""
import ctypes as C
import json
import math
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = ROOT / "build" / "frost-validation"
OUT.mkdir(parents=True, exist_ok=True)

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

(OUT / "host.c").write_text(
    '#include "' + str(HERE / "frost.c") + '"\n'
    "unsigned int _Fx_DLY_Frost_Info[16] = {[3]=128u,[4]=64u,[5]=0x1234abcdu};\n"
    "unsigned frost_picture(void) { return _Fx_DLY_Frost_Info[5]; }\n"
    "unsigned frost_state_bytes(void) { return sizeof(FrostState); }\n"
    "unsigned frost_is_frozen(uintptr_t *ctx) { uintptr_t *d=(uintptr_t *)ctx[3]; return ((FrostState *)d[0])->frozen; }\n"
    "unsigned frost_capture_len(uintptr_t *ctx) { uintptr_t *d=(uintptr_t *)ctx[3]; FrostState *s=(FrostState *)d[0]; return s->held_ring == NO_RING ? 0u : s->capture[s->held_ring].length; }\n"
    "unsigned frost_held_ring(uintptr_t *ctx) { uintptr_t *d=(uintptr_t *)ctx[3]; return ((FrostState *)d[0])->held_ring; }\n"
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
lib.frost_picture.restype = C.c_uint
lib.frost_state_bytes.restype = C.c_uint
lib.frost_is_frozen.argtypes = [C.POINTER(C.c_size_t)]
lib.frost_is_frozen.restype = C.c_uint
lib.frost_capture_len.argtypes = [C.POINTER(C.c_size_t)]
lib.frost_capture_len.restype = C.c_uint
lib.frost_held_ring.argtypes = [C.POINTER(C.c_size_t)]
lib.frost_held_ring.restype = C.c_uint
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
        assert C.string_at(self.base - 16, 16) == b"\xa5" * 16
        assert C.string_at(self.base + self.size, 16) == b"\xa5" * 16
        assert all(abs(v) < 8.0 for v in y)
        return list(y)


checks = []
frames = 8192
def stereo(value, left=None, right=None, count=frames):
    left = value if left is None else left
    right = value if right is None else right
    data = []
    for _ in range(count):
        data.extend((left, right))
    return data

def rms(samples):
    return math.sqrt(sum(x * x for x in samples) / len(samples))

idle = Instance()
idle.params[0] = 0
idle_out = idle.run(stereo(0.25, 0.25, -0.25))
assert lib.frost_picture() == 0x1234abcd, "Frost must not replace the static cover"
assert max(abs(a-b) for a,b in zip(idle_out, stereo(0.25, 0.25, -0.25))) < 1e-6
checks.append("Static cover remains unchanged during audio processing")
assert not lib.frost_is_frozen(idle.ctx)
checks.append("idle preserves stereo even when the on/off state is off")

latch = Instance()
latch.params[5] = 0.0
latch.params[6] = 0.5
latch.params[7] = 0.0
latch.params[8] = 0.0
latch.params[13] = 0.25
history = [0.35 * math.sin(2 * math.pi * 220 * i / 44100) for i in range(16384)]
latch.run([v for sample in history for v in (sample, sample)])
latch.params[11] = 0.01
latched = latch.run(stereo(0.0, count=49152))[::2]
assert lib.frost_is_frozen(latch.ctx) == 1
assert rms(latched[20000:24000]) > 0.15
assert rms(latched[44000:48000]) > 0.15
assert max(latched[44000:48000]) - min(latched[44000:48000]) > 0.4
length = lib.frost_capture_len(latch.ctx)
assert max(abs(latched[i] - latched[i + length]) for i in range(30000, 33000)) < 1e-5
checks.append("Frz=1 captures an unchanged audible waveform for over one second")

latch.params[11] = 0.0
latch.run(stereo(0.10, count=8))
assert lib.frost_is_frozen(latch.ctx) == 1
checks.append("Latch holds after Frz returns to 0")

for knob, expected in ((0.0, 1024), (1.0, 16384)):
    boundary = Instance()
    boundary.params[13] = knob
    boundary.run(stereo(0.25, count=16384))
    boundary.params[11] = 0.01
    boundary.run(stereo(0.25, count=8))
    assert lib.frost_capture_len(boundary.ctx) == expected
checks.append("Capture length reaches both knob endpoints")

moment = Instance()
moment.params[5] = 0.0
moment.params[6] = 0.5
moment.params[7] = 0.01
moment.run(stereo(0.25))
moment.params[11] = 0.01
moment.run(stereo(0.25))
assert lib.frost_is_frozen(moment.ctx) == 1
moment.params[11] = 0.0
moment.run(stereo(0.10))
assert lib.frost_is_frozen(moment.ctx) == 0
checks.append("Mode=1 releases when Frz returns to 0")

auto = Instance()
auto.params[5] = 0.0
auto.params[6] = 0.5
auto.params[7] = 0.02
auto.run(stereo(0.25))
auto.params[12] = 0.50
auto.run(stereo(0.50))
assert lib.frost_is_frozen(auto.ctx) == 1
auto.params[11] = 0.01
held_ring = lib.frost_held_ring(auto.ctx)
auto.run(stereo(0.0))
auto.run(stereo(0.5))
assert lib.frost_is_frozen(auto.ctx) == 1
assert lib.frost_held_ring(auto.ctx) == held_ring
auto.params[11] = 0.0
auto.run(stereo(0.0))
auto.run(stereo(0.5))
assert lib.frost_held_ring(auto.ctx) != held_ring
checks.append("Mode=2 captures at threshold and Frz=1 suspends automatic recapture")

auto_stomp = Instance()
auto_stomp.run(stereo(0.5))
auto_stomp.params[7] = 0.02
auto_stomp.params[12] = 0.5
auto_stomp.params[0] = 0.0
auto_stomp.run(stereo(0.5, count=8))
assert lib.frost_capture_len(auto_stomp.ctx) == 8192
checks.append("An Auto-mode stomp does not immediately recapture a one-sample buffer")

def auto_envelope(ad):
    effect = Instance()
    effect.params[5] = 0.0
    effect.params[6] = 0.5
    effect.params[7] = 0.02
    effect.params[8] = 1.0
    effect.params[10] = ad
    effect.run(stereo(0.5))
    effect.params[12] = 0.5
    return effect.run(stereo(0.5, count=4096))

decay = auto_envelope(0.0)
attack = auto_envelope(0.01)
assert decay[0] > decay[-2] > 0
assert 0 < attack[0] < attack[-2]
checks.append("A/D=0 decays and A/D=1 attacks using the pedal's hundredths scale")

stomp = Instance()
stomp.params[5] = 0.0
stomp.params[6] = 0.5
stomp.params[8] = 0.0
stomp.run(stereo(0.25))
stomp.params[0] = 0.0
stomp.run(stereo(0.25))
assert lib.frost_is_frozen(stomp.ctx) == 1
stomp.params[0] = 1.0
released = stomp.run(stereo(0.25))
assert lib.frost_is_frozen(stomp.ctx) == 0
assert abs(released[-2]) < abs(released[0]) * 0.05
stomp.params[0] = 0.0
stomp.run(stereo(0.25))
assert lib.frost_is_frozen(stomp.ctx) == 1
assert lib.frost_picture() == 0x1234abcd, "Capture must not replace the static cover"
checks.append("Each on/off edge alternates stomp capture and release")

short_history = Instance()
short_history.params[11] = 0.01
short_history.run(stereo(0.25, count=8))
assert not lib.frost_is_frozen(short_history.ctx)
short_history.params[11] = 0.0
short_history.run(stereo(0.25, count=8))
short_history.params[11] = 0.01
short_history.run(stereo(0.25, count=8))
assert lib.frost_capture_len(short_history.ctx) == 16
checks.append("Early capture uses only initialized history and never reads an empty ring")

gliss = Instance()
gliss.params[5] = 0.0
gliss.params[6] = 0.5
gliss.params[7] = 0.0
gliss.params[9] = 0.02
gliss.run(stereo(0.25))
gliss.params[11] = 0.01
gliss.run(stereo(0.25))
gliss.params[11] = 0.0
gliss.run(stereo(-0.25))
gliss.params[11] = 0.01
gliss_out = gliss.run(stereo(0.25))
assert lib.frost_is_frozen(gliss.ctx) == 1
assert max(abs(v) for v in gliss_out[-4096:]) > 0.04
assert gliss_out[-2] < 0
checks.append("Gliss captures and morphs to fresh audio while retaining the previous capture")

layer = Instance()
layer.params[5] = 0.0
layer.params[6] = 0.5
layer.params[8] = 1.0
layer.run(stereo(0.25))
layer.params[11] = 0.01
layer.run(stereo(0.25))
layer.params[11] = 0.0
layer.run(stereo(-0.25))
layer.params[11] = 0.01
layer_out = layer.run(stereo(-0.25))
assert layer_out[-2] > 0
checks.append("Maximum Latch Speed retains the previous captured layer")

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
