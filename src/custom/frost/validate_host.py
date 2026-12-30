#!/usr/bin/env python3
"""Host validation for the Frost implementation."""
import ctypes as C
import json
import math
import statistics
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
    "Dry", "Effect", "Mode", "Dwell", "Gliss", "A/D", "Frz", "Sens", "Len"
]
assert manifest["params"][2]["labels"] == ["Latch", "Mmnt", "Auto"]
assert manifest["params"][5]["labels"] == ["Dcy", "Atk"]
assert manifest["params"][6]["labels"] == ["Off", "On"]
assert manifest["params"][8]["default"] == 100
selection_art = (HERE / "selection_art.bin").read_bytes()
assert len(selection_art) == 1024 and any(selection_art)

(OUT / "host.c").write_text(
    '#include "' + str(HERE / "frost.c") + '"\n'
    "unsigned int _Fx_DLY_Frost_Info[16] = {[3]=128u,[4]=64u,[5]=0x1234abcdu};\n"
    "volatile uintptr_t *frost_host_services = 0;\n"
    "volatile uintptr_t *frost_host_transport = 0;\n"
    "void frost_set_services(uintptr_t *p) { frost_host_services = p; }\n"
    "void frost_set_transport(uintptr_t *p) { frost_host_transport = p; }\n"
    "void frost_hide_knob_boxes(uintptr_t *info, unsigned supported) { zv_hide_knob_boxes_if_supported(supported, info); }\n"
    "unsigned frost_picture(void) { return _Fx_DLY_Frost_Info[5]; }\n"
    "unsigned frost_state_bytes(void) { return sizeof(FrostState); }\n"
    "unsigned frost_encode(float x) { return encode_sample(x); }\n"
    "float frost_decode(unsigned x) { return decode_sample((uint16_t)x); }\n"
    "unsigned frost_is_frozen(uintptr_t *ctx) { uintptr_t *d=(uintptr_t *)ctx[3]; return ((FrostState *)d[0])->frozen; }\n"
    "unsigned frost_capture_len(uintptr_t *ctx) { uintptr_t *d=(uintptr_t *)ctx[3]; FrostState *s=(FrostState *)d[0]; return s->held_ring == NO_RING ? 0u : s->capture[s->held_ring].length; }\n"
    "unsigned frost_capture_overlap(uintptr_t *ctx) { uintptr_t *d=(uintptr_t *)ctx[3]; FrostState *s=(FrostState *)d[0]; return s->held_ring == NO_RING ? 0u : s->capture[s->held_ring].overlap; }\n"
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
lib.frost_set_services.argtypes = [C.POINTER(C.c_size_t)]
lib.frost_set_transport.argtypes = [C.POINTER(C.c_size_t)]
lib.frost_hide_knob_boxes.argtypes = [C.POINTER(C.c_size_t), C.c_uint]
lib.frost_picture.restype = C.c_uint
lib.frost_state_bytes.restype = C.c_uint
lib.frost_encode.argtypes = [C.c_float]
lib.frost_encode.restype = C.c_uint
lib.frost_decode.argtypes = [C.c_uint]
lib.frost_decode.restype = C.c_float
lib.frost_is_frozen.argtypes = [C.POINTER(C.c_size_t)]
lib.frost_is_frozen.restype = C.c_uint
lib.frost_capture_len.argtypes = [C.POINTER(C.c_size_t)]
lib.frost_capture_len.restype = C.c_uint
lib.frost_capture_overlap.argtypes = [C.POINTER(C.c_size_t)]
lib.frost_capture_overlap.restype = C.c_uint
lib.frost_held_ring.argtypes = [C.POINTER(C.c_size_t)]
lib.frost_held_ring.restype = C.c_uint
lib.frost_ring_env.argtypes = [C.POINTER(C.c_size_t)]
lib.frost_ring_env.restype = C.c_float
lib.frost_render.argtypes = [C.POINTER(C.c_size_t), C.POINTER(C.c_float), C.POINTER(C.c_float), C.c_uint]

box_info = (C.c_size_t * 21)()
boxes = [(C.c_uint32 * 6)(20, 15, 3, 0x1234, 5, 6) for _ in range(3)]
for index, box in enumerate(boxes):
    box_info[12 + index * 4] = C.addressof(box)
lib.frost_hide_knob_boxes(box_info, 1)
assert all(box[0] == 0 and box[1] == 0 for box in boxes)
assert all(tuple(box[2:]) == (3, 0x1234, 5, 6) for box in boxes)
unsupported_box = (C.c_uint32 * 6)(20, 15, 3, 0x1234, 5, 6)
box_info[12] = C.addressof(unsupported_box)
lib.frost_hide_knob_boxes(box_info, 0)
assert tuple(unsupported_box[:2]) == (20, 15)
mismatched_box = (C.c_uint32 * 6)(18, 15, 3, 0x1234, 5, 6)
box_info[12] = C.addressof(mismatched_box)
lib.frost_hide_knob_boxes(box_info, 1)
assert tuple(mismatched_box[:2]) == (18, 15)
checks = [
    "Knob overlay hiding changes only known graphics dimensions",
    "Unsupported firmware or graphics leave knob records untouched",
]
assert lib.frost_state_bytes() == 196796
for half in range(0x10000):
    if half & 0x7c00 == 0x7c00:
        continue
    value = lib.frost_decode(half)
    assert lib.frost_encode(value) == half, f"Half-float round trip failed for {half:#x}"
assert lib.frost_decode(lib.frost_encode(1e-4)) > 0
assert lib.frost_decode(lib.frost_encode(65519.0)) == 65504.0
checks.append("Compact history preserves all finite half-float values in the existing memory budget")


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


checks = list(checks)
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

def tone(frequency, count, amplitude=0.25, start=0):
    return [amplitude * math.sin(2 * math.pi * frequency * i / 44100)
            for i in range(start, start + count)]

def stereo_samples(samples):
    return [v for sample in samples for v in (sample, sample)]

def crossing(samples, threshold):
    return next(i for i, value in enumerate(samples) if value >= threshold)

def manual_timing(mode, speed=0.5):
    effect = Instance()
    effect.params[5] = 0.0
    effect.params[7] = mode
    effect.params[8] = speed
    effect.run(stereo(0.4, count=16384))
    effect.params[0] = 0.0
    out = effect.run(stereo(0.4, count=65536))[::2]
    return [crossing(out, 0.4 * fraction) for fraction in (0.05, 0.5, 0.9)]

def auto_timing(attack=False):
    effect = Instance()
    effect.params[5] = 0.0
    effect.params[7] = 0.02
    effect.params[10] = 0.01 if attack else 0.0
    effect.params[12] = 0.8
    effect.run(stereo(0.0, count=16384))
    out = effect.run(stereo(0.5, count=65536))[::2]
    return [crossing(out, 0.5 * fraction) for fraction in (0.05, 0.5, 0.9)]

def recapture_timing(gliss):
    effect = Instance()
    effect.params[5] = 0.0
    effect.params[9] = gliss
    effect.run(stereo(0.4, count=16384))
    effect.params[0] = 0.0
    effect.run(stereo(-0.4, count=32768))
    effect.params[0] = 1.0
    output = effect.run(stereo(-0.4, count=131072))[::2]
    return [next(i for i, value in enumerate(output) if value <= 0.4 - 0.6 * fraction)
            for fraction in (0.05, 0.5, 0.9)]

def auto_recapture_timing():
    effect = Instance()
    effect.params[5] = 0.0
    effect.params[7] = 0.02
    effect.params[8] = 1.0
    effect.params[12] = 0.8
    effect.run(stereo(0.5, count=16384))
    effect.run(stereo(0.0, count=8192))
    output = effect.run(stereo(-0.5, count=16384))[::2]
    return [next(i for i, value in enumerate(output) if value <= 0.5 - fraction)
            for fraction in (0.05, 0.5, 0.9)]

def short_note_timing():
    effect = Instance()
    effect.params[5] = 0.0
    effect.run(stereo(0.0, count=16384))
    effect.run(stereo(0.4, count=440))
    effect.params[0] = 0.0
    output = effect.run(stereo(0.4, count=8192))[::2]
    return crossing(output, 0.02)

latch_timing, moment_timing, auto_times = manual_timing(0.0), manual_timing(0.01), auto_timing()
auto_attack_times = auto_timing(True)
recapture_default, recapture_gliss = recapture_timing(0.0), recapture_timing(0.5)
auto_recap = auto_recapture_timing()
short_note = short_note_timing()
assert latch_timing[1] < 441, "Latch should reach 50% within 10 ms"
assert manual_timing(0.0, 1.0)[1] < 441, "Dwell must not slow the first Latch"
assert moment_timing[1] > 7000, "Moment Speed must retain its slower fade"
assert 8700 <= auto_times[0] <= 8710, "Auto must collect the selected post-onset window"
assert recapture_default[1] < 441 < recapture_gliss[1], "Gliss must still slow the transition"
assert 8700 < auto_recap[1] < 9000, "Auto recapture must wait for the new note and crossfade"
assert short_note > 3000, "Short pre-trigger notes expose the history playback latency"
checks.append("Latch onset is fast at the default Dwell setting")

def high_dwell_zero_gliss_step():
    effect = Instance()
    effect.params[5] = 0.0
    effect.params[8] = 1.0
    effect.params[9] = 0.0
    effect.run(stereo(0.4, count=16384))
    effect.params[0] = 0.0
    effect.run(stereo(0.4, count=16384))
    effect.params[0] = 1.0
    output = effect.run(stereo(-0.4, count=32768))[::2]
    return max(abs(b - a) for a, b in zip(output, output[1:]))

assert high_dwell_zero_gliss_step() < 0.02, \\
    "High-Dwell Latch recapture must not click with Gliss at zero"
checks.append("High-Dwell Latch recapture remains smooth with Gliss at zero")


def tempo_render(bpm, ticks):
    effect = Instance()
    effect.params[5] = 0.0
    services = (C.c_size_t * 32)()
    transport = (C.c_size_t * 8)()
    services[0], services[31], services[22] = 0x5A4C5301, 0x5A4C53FF, C.addressof(effect.params)
    transport[0], transport[4], transport[5] = 0x5A4D5401, ticks, bpm * 100
    lib.frost_set_services(services)
    lib.frost_set_transport(transport)
    effect.run(stereo(0.4, count=16384))
    effect.params[0] = 0.0
    output = effect.run(stereo(0.0, count=8192))
    lib.frost_set_services(None)
    lib.frost_set_transport(None)
    return output

assert tempo_render(60, 3) == tempo_render(180, 77), \
    "MIDI transport tempo and tick count must not quantize Frost's DSP"
checks.append("MIDI tempo and transport tick count do not affect Frost onset")

for gliss_value in (0.01, 0.5, 1.0):
    first_gliss = Instance()
    first_gliss.params[5] = 0.0
    first_gliss.params[8] = 0.0
    first_gliss.params[9] = gliss_value
    first_gliss.run(stereo_samples(tone(440, 16384)))
    first_gliss.params[11] = 0.01
    output = first_gliss.run(stereo(0.0, count=32768))[::2]
    assert rms(output[-8192:]) > 0.12, \
        f"Gliss {gliss_value} must not filter out the first captured tone"
checks.append("Nonzero Gliss preserves the audible first capture at every setting")

onset = Instance()
onset.params[5] = 0.0
onset.params[8] = 0.0
onset.params[13] = 1.0
history = tone(220, 16384)
history[100] = 0.9
onset.run(stereo_samples(history))
onset.params[11] = 0.01
output = onset.run(stereo(0.0, count=65536))[::2]
assert max(abs(x) for x in output[16384:]) < 0.4, \
    "An old pick transient must not repeat throughout the sustained loop"
assert max(abs(b-a) for a, b in zip(output[16384:], output[16385:])) < 0.12, \
    "The sustained waveform must not have hard loop-boundary discontinuities"
checks.append("Sustain omits earlier attacks and crossfades loop boundaries")

quiet_auto = Instance()
quiet_auto.params[5] = 0.0
quiet_auto.params[7] = 0.02
quiet_auto.params[8] = 1.0
quiet_auto.params[12] = 1.0
quiet_auto.run(stereo(0.0, count=16384))
quiet_auto.run(stereo_samples(tone(220, 16384, 0.08)))
assert lib.frost_is_frozen(quiet_auto.ctx), \
    "Auto at maximum sensitivity must trigger on an 0.08-peak sine"
quiet_auto_out = quiet_auto.run(stereo(0.0, count=16384))[::2]
assert rms(quiet_auto_out) > 0.025, "Auto must retain audible quiet input"
checks.append("Maximum Auto sensitivity captures quiet musical notes")

auto_control = Instance()
auto_control.params[5] = 0.0
auto_control.params[7] = 0.02
auto_control.params[8] = 1.0
auto_control.params[11] = 0.01
auto_control.params[12] = 1.0
auto_control.run(stereo_samples(tone(220, 16384, 0.08)))
assert not lib.frost_is_frozen(auto_control.ctx), "Frz On must hold Auto, not capture"
auto_control.params[11] = 0.0
auto_control.run(stereo(0.0, count=8192))
auto_control.run(stereo_samples(tone(220, 16384, 0.08)))
first_auto_ring = lib.frost_held_ring(auto_control.ctx)
assert lib.frost_is_frozen(auto_control.ctx) and first_auto_ring != 3
auto_control.run(stereo(0.0, count=8192))
auto_control.run(stereo_samples(tone(440, 16384, 0.08)))
assert lib.frost_held_ring(auto_control.ctx) != first_auto_ring, \
    "Auto must recapture a second quiet note after silence"
assert rms(auto_control.run(stereo(0.0, count=8192))) > 0.025
checks.append("Frz hold suppresses Auto and release allows two quiet notes to capture")

auto_noise = Instance()
auto_noise.params[7] = 0.02
auto_noise.params[12] = 1.0
auto_noise.run(stereo_samples(tone(60, 16384, 0.004)))
assert not lib.frost_is_frozen(auto_noise.ctx), "Low-level hum should not trigger Auto"
checks.append("Maximum Auto sensitivity ignores a 0.004-peak hum")

idle = Instance()
idle.params[0] = 0
idle_out = idle.run(stereo(0.25, 0.25, -0.25))
assert lib.frost_picture() == 0x1234abcd, "Frost must not replace the static cover"
assert max(abs(a-b) for a,b in zip(idle_out, stereo(0.25, 0.25, -0.25))) < 1e-6
checks.append("Static cover remains unchanged during audio processing")
assert not lib.frost_is_frozen(idle.ctx)
checks.append("idle preserves stereo even when the on/off state is off")

led = Instance()
services = (C.c_size_t * 32)()
registers = (C.c_uint32 * 2)()
services[0], services[31], services[15] = 0x5A4C5301, 0x5A4C53FF, 1
services[13], services[14] = C.addressof(registers) + 4, C.addressof(registers)
services[22] = C.addressof(led.params) + 4
lib.frost_set_services(services)
led.run(stereo(0.25, count=8))
assert registers[:] == [0, 0], "Frost must not drive another effect's LED"
services[22] = C.addressof(led.params)
led.run(stereo(0.25, count=8))
assert registers[:] == [1, 0], "An idle Frost should leave its LED dark"
led.params[11] = 0.01
led.run(stereo(0.25))
assert registers[1] == 1, "An audible capture should light Frost's LED"
registers[0] = registers[1] = 0
services[22] = C.addressof(led.params) + 4
led.run(stereo(0.25))
assert registers[:] == [0, 0], "Frost must release the LED when the cursor moves"
services[22] = C.addressof(led.params)
services[0] = 0
registers[0] = registers[1] = 0
led.run(stereo(0.25))
assert registers[:] == [0, 0], "Frost must not drive the LED without MIDISTOMP services"
lib.frost_set_services(None)
checks.append("MIDISTOMP LED indication is limited to the selected Frost instance")

led_auto = Instance()
led_auto.params[7] = 0.02
led_auto.params[8] = 0.0
led_auto.params[12] = 0.8
services[0] = 0x5A4C5301
services[22] = C.addressof(led_auto.params)
lib.frost_set_services(services)
led_auto.run(stereo(0.5, count=9000))
def led_duty(instance):
    lit = 0
    for _ in range(32):
        registers[0] = registers[1] = 0
        instance.run(stereo(0.0, count=8))
        lit += registers[1]
    return lit
bright = led_duty(led_auto)
led_auto.run(stereo(0.0, count=16384))
dim = led_duty(led_auto)
assert bright > dim, "The LED should fade with the Auto decay envelope"
lib.frost_set_services(None)
checks.append("MIDISTOMP LED brightness follows the capture decay")

led_ready = Instance()
led_ready.params[7] = 0.02
led_ready.params[12] = 0.8
services[22] = C.addressof(led_ready.params)
registers[0] = registers[1] = 0
lib.frost_set_services(services)
led_ready.run(stereo(0.0, count=16384))
assert registers[:] == [1, 1], "Auto readiness must flash rather than stay on or off"
lib.frost_set_services(None)
checks.append("MIDISTOMP Auto readiness flashes")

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
period = length - lib.frost_capture_overlap(latch.ctx)
assert max(abs(latched[i] - latched[i + period]) for i in range(30000, 33000)) < 1e-5
checks.append("Frz=1 captures an audible, stable sustain for over one second")

latch.params[11] = 0.0
latch.run(stereo(0.10, count=8))
assert lib.frost_is_frozen(latch.ctx) == 1
checks.append("Latch holds after Frz returns to 0")

for knob, expected in ((0.0, 512), (0.5, 4352), (0.8, 6656), (1.0, 16384)):
    boundary = Instance()
    boundary.params[13] = knob
    boundary.run(stereo(0.25, count=32768))
    boundary.params[11] = 0.01
    boundary.run(stereo(0.25, count=8))
    assert lib.frost_capture_len(boundary.ctx) == expected
checks.append("Capture length reaches both knob endpoints")

default_len = Instance()
default_len.params[13] = -1.0  # invalid/unmaterialized value must use the max fallback
default_len.run(stereo(0.25, count=32768))
default_len.params[11] = 0.01
default_len.run(stereo(0.25, count=8))
assert lib.frost_capture_len(default_len.ctx) == 16384
checks.append("Unmaterialized Len defaults to the maximum capture window")


def capture_with_history(knob, samples):
    effect = Instance()
    effect.params[5], effect.params[8], effect.params[13] = 0.0, 0.0, knob
    effect.run(stereo_samples(samples))
    effect.params[0] = 0.0
    return effect.run(stereo(0.0, count=65536))[::2]

for frequencies in ((110,), (220,), (110, 138.59, 164.81), (220, 277.18, 329.63)):
    history = [0.2 * sum(math.sin(2 * math.pi * f * i / 44100)
                         for f in frequencies) / len(frequencies)
               for i in range(32768)]
    long_out = capture_with_history(1.0, history)
    held = long_out[32768:]
    windows = [rms(held[i:i + 512]) for i in range(0, len(held) - 511, 512)]
    assert rms(held) > (0.10 if len(frequencies) == 1 else 0.045)
    assert min(windows) > 0.01
    assert max(abs(b - a) for a, b in zip(long_out, long_out[1:])) < 0.05
checks.append("Maximum-length Latch retains notes and chords without clicks or silent windows")

long_moment = Instance()
long_moment.params[5], long_moment.params[7] = 0.0, 0.01
long_moment.params[8], long_moment.params[13] = 0.0, 1.0
long_moment.run(stereo_samples(tone(220, 32768, 0.2)))
long_moment.params[11] = 0.01
held = long_moment.run(stereo(0.0, count=32768))[::2]
assert lib.frost_capture_len(long_moment.ctx) == 16384
assert rms(held[-8192:]) > 0.10
long_moment.params[11] = 0.0
released = long_moment.run(stereo(0.0, count=32768))[::2]
assert rms(released[-4096:]) < rms(held[-4096:]) * 0.01
checks.append("Maximum-length Moment sustains and releases")

history = [0.0] * (32768 - 4416) + tone(220, 4416, 0.2)
short_onset = capture_with_history(0.83158, history)
long_onset = capture_with_history(1.0, history)
short_first = next(i for i, x in enumerate(short_onset) if abs(x) > 0.02)
long_first = next(i for i, x in enumerate(long_onset) if abs(x) > 0.02)
assert abs(short_first - long_first) < 8, "Long captures must start from recent history"
checks.append("Maximum-length capture begins as quickly as the former maximum")

history = tone(110, 24576, 0.2) + tone(220, 8192, 0.2)
short_out = capture_with_history(0.83158, history)
long_out = capture_with_history(1.0, history)
assert rms([a - b for a, b in zip(short_out[:2048], long_out[:2048])]) < 0.001
assert rms([a - b for a, b in zip(short_out[32768:], long_out[32768:])]) > 0.03
checks.append("Long capture can contain an older note while shorter capture excludes it")

for frequencies, onset in (((220,), 9000), ((110, 138.59, 164.81), 9000)):
    smooth = Instance()
    smooth.params[5] = 0.0
    smooth.params[8] = 0.0
    smooth.params[13] = 0.83158
    history = [
        (0.1 + (0.5 * math.exp(-(i - onset) / 140) if i >= onset else 0))
        * sum(math.sin(2 * math.pi * f * i / 44100) for f in frequencies)
        / len(frequencies)
        for i in range(16384)
    ]
    smooth.run(stereo_samples(history))
    smooth.params[11] = 0.01
    retained = smooth.run(stereo(0.0, count=32768))[::2][8192:]
    windows = [rms(retained[i:i + 256]) for i in range(0, len(retained) - 255, 256)]
    assert rms(retained) > (0.05 if len(frequencies) == 1 else 0.03), \
        "Crossfading must retain an audible note or chord"
    assert max(windows) / statistics.median(windows) < 2.3, \
        "Overlapping the captured attack should reduce its repeated amplitude spike"
checks.append("Longer capture overlap softens selected repeated note and chord attacks")

for frequency in (82.41, 146.83):
    smooth = Instance()
    smooth.params[5] = 0.0
    smooth.params[8] = 0.0
    smooth.params[13] = 0.83158
    smooth.run(stereo_samples(tone(frequency, 16384, 0.1)))
    smooth.params[11] = 0.01
    retained = smooth.run(stereo(0.0, count=32768))[::2][8192:]
    windows = [rms(retained[i:i + 512]) for i in range(0, len(retained) - 511, 512)]
    assert min(windows) > 0.055, "Phase-matched overlap must not fade out a steady low note"
checks.append("Phase matching prevents deep overlap cancellations in steady low notes")

auto_note = Instance()
auto_note.params[5] = 0.0
auto_note.params[7] = 0.02
auto_note.params[8] = 1.0
auto_note.params[12] = manifest["params"][7]["default"] / 100
auto_note.run(stereo(0.0, count=16384))
note = [0.8 * math.sin(2 * math.pi * 220 * i / 44100) for i in range(16384)]
auto_note.run([sample for value in note[:8192] for sample in (value, value)])
assert not lib.frost_is_frozen(auto_note.ctx), "Auto must collect the post-onset capture window"
auto_note.run([sample for value in note[8192:] for sample in (value, value)])
auto_output = auto_note.run(stereo(0.0, count=131072))[::2]
assert rms(auto_output[10000:18000]) > 0.3, "Auto must capture the note, not the preceding silence"
assert rms(auto_output[-8192:]) > rms(auto_output[10000:18000]) * 0.9, \
    "Auto decay at maximum Speed must sustain indefinitely"
checks.append("Auto captures an audible new note and maximum Speed sustains it")

auto_note.run(stereo(0.0, count=8192))
note = [0.8 * math.sin(2 * math.pi * 440 * i / 44100) for i in range(16384)]
auto_note.run([sample for value in note for sample in (value, value)])
recaptured = auto_note.run(stereo(0.0, count=16384))[::2]
def correlation(samples, frequency):
    return abs(sum(sample * math.sin(2 * math.pi * frequency * i / 44100)
                   for i, sample in enumerate(samples))) + abs(
        sum(sample * math.cos(2 * math.pi * frequency * i / 44100)
            for i, sample in enumerate(samples)))

def sustain_diagnostic(frequencies):
    effect = Instance()
    effect.params[5], effect.params[8], effect.params[13] = 0.0, 0.0, 1.0
    history = []
    for i in range(16384):
        amplitude = 0.1
        if i >= 12000:
            amplitude += 0.5 * math.exp(-(i - 12000) / 140)
        history.append(amplitude * sum(math.sin(2 * math.pi * f * i / 44100)
                                       for f in frequencies) / len(frequencies))
    effect.run(stereo_samples(history))
    effect.params[11] = 0.01
    output = effect.run(stereo(0.0, count=131072))[::2][16384:]
    windows = [rms(output[i:i + 256]) for i in range(0, len(output) - 256, 256)]
    assert statistics.median(windows) > 0.01, "Retained note or chord must remain audible"
    assert correlation(output, frequencies[0]) > 50, "Retained audio must include its fundamental"
    return max(windows) / statistics.median(windows)

sustain_modulation = {
    "note_max_to_median_rms": sustain_diagnostic((220,)),
    "chord_max_to_median_rms": sustain_diagnostic((220, 277.18, 329.63)),
}
checks.append("Measure sustained note and chord modulation without masking repeated attacks")

gliss_tones = Instance()
gliss_tones.params[5] = 0.0
gliss_tones.params[8] = 0.0
gliss_tones.params[9] = 0.5
gliss_tones.run(stereo_samples(tone(229.6875, 16384)))
gliss_tones.params[11] = 0.01
gliss_tones.run(stereo_samples(tone(229.6875, 16384, start=16384)))
gliss_tones.params[11] = 0.0
gliss_tones.run(stereo_samples(tone(459.375, 16384)))
gliss_tones.params[11] = 0.01
transition = gliss_tones.run(stereo(0.0, count=131072))[::2]
assert rms(transition[:4096]) > 0.1 and rms(transition[-8192:]) > 0.1
assert correlation(transition[:8192], 229.6875) > correlation(transition[:8192], 459.375)
assert correlation(transition[-8192:], 459.375) > 5 * correlation(transition[-8192:], 229.6875)
checks.append("Gliss keeps both musical captures audible while transitioning")

assert rms(recaptured) > 0.3
assert correlation(recaptured, 440) > 4 * correlation(recaptured, 220), \
    "A later Auto onset must replace the earlier capture"
checks.append("Auto recaptures a later note after silence")

auto_hold = Instance()
auto_hold.params[5] = 0.0
auto_hold.params[7] = 0.02
auto_hold.params[8] = 0.4
auto_hold.params[12] = 0.5
auto_hold.run(stereo(0.5, count=16384))
auto_hold.params[11] = 0.01
held_output = auto_hold.run(stereo(0.5, count=65536))[::2]
assert rms(held_output[-8192:]) > rms(held_output[:8192]) * 0.9, \
    "Auto hold must stop the current capture from decaying"
checks.append("Auto Frz hold sustains the current capture")

pending = Instance()
pending.params[7] = 0.02
pending.params[12] = 0.8
pending.params[13] = 1.0
pending.run(stereo(0.5, count=4096))
pending.params[13] = 0.0
pending.run(stereo(0.5, count=8192))
assert not lib.frost_is_frozen(pending.ctx), "An in-progress Auto window must keep its original length"
pending.run(stereo(0.5, count=24576))
assert lib.frost_capture_len(pending.ctx) == 16384
checks.append("Auto keeps the capture length selected at the onset")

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

def moment_fades(speed):
    effect = Instance()
    effect.params[5] = 0.0
    effect.params[7] = 0.01
    effect.params[8] = speed
    effect.run(stereo(0.5, count=16384))
    effect.params[11] = 0.01
    fade_in = effect.run(stereo(0.5, count=8192))[::2]
    effect.run(stereo(0.5, count=65536))
    effect.params[11] = 0.0
    fade_out = effect.run(stereo(0.5, count=8192))[::2]
    return rms(fade_in[-2048:]), rms(fade_out[-2048:])

fast_in, fast_out = moment_fades(0.0)
slow_in, slow_out = moment_fades(1.0)
assert fast_in > slow_in * 2, "Moment Speed must control fade-in"
assert slow_out > fast_out * 2, "Moment Speed must control fade-out"
checks.append("Moment Dwell controls both fade-in and fade-out")

for mode in (0.0, 0.01):
    fast = Instance()
    fast.params[5], fast.params[7], fast.params[8] = 0.0, mode, 0.0
    fast.run(stereo(0.5, count=16384))
    fast.params[0] = 0.0
    first = fast.run(stereo(0.5, count=8))[::2]
    assert 0.0 < first[0] < 0.0013, \
        "A fast footswitch capture must not start with a large wet-signal step"
checks.append("Fast footswitch captures ramp in gently in Latch and Moment")

for mode in (0.0, 0.01):
    restart = Instance()
    restart.params[5], restart.params[7], restart.params[8] = 0.0, mode, 0.0
    restart.run(stereo(0.5, count=16384))
    restart.params[11] = 0.01
    restart.run(stereo(0.5, count=8192))
    restart.params[11] = 0.0
    if mode == 0.0:
        restart.params[0] = 0.0
        restart.run(stereo(0.5, count=8))
        restart.params[0] = 1.0  # double tap releases Latch
    release = restart.run(stereo(0.5, count=8))[::2]
    restart.params[11] = 0.01
    resumed = restart.run(stereo(0.5, count=1024))[::2]
    assert abs(resumed[0] - release[-1]) < 0.01, \
        "Recapturing during release must not cut off the audible tail"
checks.append("Fast Latch and Moment recaptures do not abruptly reset release tails")

restart = Instance()
restart.params[5], restart.params[7], restart.params[8] = 0.0, 0.01, 0.0
restart.run(stereo(0.5, count=16384))
restart.params[11] = 0.01
restart.run(stereo(0.5, count=8192))
restart.run(stereo(-0.5, count=8192))
restart.params[11] = 0.0
restart.run(stereo(-0.5, count=8))
restart.params[11] = 0.01
restart.run(stereo(-0.5, count=8))
restart.params[11] = 0.0
before = restart.run(stereo(-0.5, count=8))[::2]
restart.params[11] = 0.01
after = restart.run(stereo(-0.5, count=4096))[::2]
assert abs(after[0] - before[-1]) < 0.01, \
    "A rapid recapture during an unfinished crossfade must not jump"
assert max(abs(b - a) for a, b in zip(after, after[1:])) < 0.01
assert after[-1] < -0.45, "Transition correction must decay to the new capture"
checks.append("Rapid recapture during a transition remains continuous")

auto = Instance()
auto.params[5] = 0.0
auto.params[6] = 0.5
auto.params[7] = 0.02
auto.run(stereo(0.25))
auto.params[12] = 0.50
auto.run(stereo(0.50, count=16384))
assert lib.frost_is_frozen(auto.ctx) == 1
auto.params[11] = 0.01
held_ring = lib.frost_held_ring(auto.ctx)
auto.run(stereo(0.0))
auto.run(stereo(0.5))
assert lib.frost_is_frozen(auto.ctx) == 1
assert lib.frost_held_ring(auto.ctx) == held_ring
auto.params[11] = 0.0
auto.run(stereo(0.0))
auto.run(stereo(0.5, count=16384))
assert lib.frost_held_ring(auto.ctx) != held_ring
checks.append("Mode=2 captures at threshold and Frz=1 suspends automatic recapture")

auto_stomp = Instance()
auto_stomp.run(stereo(0.5))
auto_stomp.params[7] = 0.02
auto_stomp.params[12] = 0.5
auto_stomp.params[0] = 0.0
auto_stomp.run(stereo(0.5, count=8))
assert lib.frost_capture_len(auto_stomp.ctx) == 4352
checks.append("An Auto-mode stomp does not immediately recapture a one-sample buffer")

def auto_envelope(ad):
    effect = Instance()
    effect.params[5] = 0.0
    effect.params[6] = 0.5
    effect.params[7] = 0.02
    effect.params[8] = 0.5
    effect.params[10] = ad
    effect.run(stereo(0.5))
    effect.params[12] = 0.5
    effect.run(stereo(0.5, count=8712))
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
checks.append("A rapid pair of Latch on/off edges releases the capture")

momentary_switch = Instance()
momentary_switch.params[7] = 0.01
momentary_switch.params[8] = 0.0
momentary_switch.run(stereo(0.25))
momentary_switch.params[0] = 0.0  # firmware flips on press
momentary_switch.run(stereo(0.25, count=22056))
assert lib.frost_is_frozen(momentary_switch.ctx) == 1
momentary_switch.params[0] = 1.0  # MIDISTOMP flips back after a >=500 ms hold
momentary_switch.run(stereo(0.25, count=8))
assert lib.frost_is_frozen(momentary_switch.ctx) == 0
momentary_switch.params[0] = 0.0  # a short press stays toggled
momentary_switch.run(stereo(0.25, count=8))
assert lib.frost_is_frozen(momentary_switch.ctx) == 1
momentary_switch.params[0] = 1.0  # the next hold begins while frozen
momentary_switch.run(stereo(0.25, count=22056))
assert lib.frost_is_frozen(momentary_switch.ctx) == 0
momentary_switch.params[0] = 0.0
momentary_switch.run(stereo(0.25, count=8))
assert lib.frost_is_frozen(momentary_switch.ctx) == 1
checks.append("A modeled MIDISTOMP long hold captures and releases from an unfrozen start")

transport = (C.c_size_t * 8)()
transport[0] = 0x5A4D5401
services[0], services[31] = 0x5A4C5301, 0x5A4C53FF
lib.frost_set_services(services)
lib.frost_set_transport(transport)

physical_moment = Instance()
physical_moment.params[7] = 0.01
services[22] = C.addressof(physical_moment.params)
physical_moment.run(stereo(0.25, count=16384))
transport[6] = 1
physical_moment.params[0] = 0.0
physical_moment.run(stereo(0.25, count=8))
assert lib.frost_is_frozen(physical_moment.ctx), "Short press must capture immediately"
physical_moment.run(stereo(0.25, count=704))  # release occurred; flag waits for the 16 ms poll
transport[6] = 0
physical_moment.run(stereo(0.25, count=8))
assert not lib.frost_is_frozen(physical_moment.ctx), "Short release must release Moment"
transport[6] = 1
physical_moment.params[0] = 1.0
physical_moment.run(stereo(0.25, count=26464))
assert lib.frost_is_frozen(physical_moment.ctx)
physical_moment.params[0] = 0.0  # >=500 ms release flips before word 6 is cleared
physical_moment.run(stereo(0.25, count=8))
assert lib.frost_is_frozen(physical_moment.ctx)
transport[6] = 0
physical_moment.run(stereo(0.25, count=8))
assert not lib.frost_is_frozen(physical_moment.ctx)
transport[6] = 1
physical_moment.params[0] = 1.0
physical_moment.run(stereo(0.25, count=26464))
transport[6] = 0
physical_moment.run(stereo(0.25, count=8))
physical_moment.params[0] = 0.0  # an on/off flip observed after the down flag clears
physical_moment.run(stereo(0.25, count=8))
assert not lib.frost_is_frozen(physical_moment.ctx), "Release flip must not recapture"
checks.append("MIDISTOMP effect-view Moment follows short and long physical holds")

combined_hold = Instance()
combined_hold.params[7] = 0.01
services[22] = C.addressof(combined_hold.params)
combined_hold.run(stereo(0.25, count=16384))
combined_hold.params[11] = 0.01
combined_hold.run(stereo(0.25, count=8))
transport[6] = 1
combined_hold.params[0] = 0.0
combined_hold.run(stereo(0.25, count=8))
transport[6] = 0
combined_hold.run(stereo(0.25, count=8))
assert lib.frost_is_frozen(combined_hold.ctx), "Frz must keep Moment frozen after foot release"
combined_hold.params[11] = 0.0
combined_hold.run(stereo(0.25, count=8))
assert not lib.frost_is_frozen(combined_hold.ctx)
checks.append("Moment stays frozen while either manual hold is active")

focus_hold = Instance()
focus_hold.params[7] = 0.01
services[22] = C.addressof(focus_hold.params)
focus_hold.run(stereo(0.25, count=16384))
transport[6] = 1
focus_hold.params[0] = 0.0
focus_hold.run(stereo(0.25, count=8))
assert lib.frost_is_frozen(focus_hold.ctx)
services[22] = C.addressof(physical_moment.params)
focus_hold.run(stereo(0.25, count=8))
assert not lib.frost_is_frozen(focus_hold.ctx), "Leaving Frost must release its physical hold"
transport[6] = 0
checks.append("Leaving Frost releases a momentary hold")

unselected = Instance()
unselected.params[7] = 0.01
services[22] = C.addressof(physical_moment.params)
unselected.run(stereo(0.25, count=16384))
transport[6] = 1
unselected.run(stereo(0.25, count=8))
assert not lib.frost_is_frozen(unselected.ctx), "Another effect's footswitch must not trigger Frost"
transport[6] = 0
checks.append("An unselected Frost ignores another effect's physical hold")

physical_latch = Instance()
physical_latch.params[8] = 0.0
services[22] = C.addressof(physical_latch.params)
physical_latch.run(stereo(0.25, count=16384))
transport[6] = 1
physical_latch.params[0] = 0.0
physical_latch.run(stereo(0.25, count=8))
first_ring = lib.frost_held_ring(physical_latch.ctx)
transport[6] = 0
physical_latch.run(stereo(-0.25, count=16384))
transport[6] = 1
physical_latch.params[0] = 1.0
physical_latch.run(stereo(-0.25, count=8))
assert lib.frost_is_frozen(physical_latch.ctx)
assert lib.frost_held_ring(physical_latch.ctx) != first_ring, "Latch must recapture on a later press"
transport[6] = 0
physical_latch.run(stereo(-0.25, count=800))
transport[6] = 1
physical_latch.params[0] = 0.0
physical_latch.run(stereo(-0.25, count=8))
assert not lib.frost_is_frozen(physical_latch.ctx), "A double-tap must release the freeze"
transport[6] = 0
physical_latch.run(stereo(-0.25, count=8))
checks.append("MIDISTOMP Latch recaptures on later presses and releases on a double-tap")

physical_auto = Instance()
physical_auto.params[5] = 0.0
physical_auto.params[7] = 0.02
physical_auto.params[8] = 0.2
physical_auto.params[12] = 0.8
services[22] = C.addressof(physical_auto.params)
physical_auto.run(stereo(0.5, count=16384))
auto_ring = lib.frost_held_ring(physical_auto.ctx)
transport[6] = 1
physical_auto.params[0] = 0.0
held_auto = physical_auto.run(stereo(0.0, count=8192))[::2]
physical_auto.run(stereo(0.8, count=32768))
assert lib.frost_held_ring(physical_auto.ctx) == auto_ring
assert abs(held_auto[-1]) > abs(held_auto[0]) * 0.9, "Auto hold must stop decay"
physical_auto.params[0] = 1.0
physical_auto.run(stereo(0.8, count=8))
transport[6] = 0
physical_auto.run(stereo(0.0, count=8192))
physical_auto.run(stereo(0.8, count=16384))
assert lib.frost_held_ring(physical_auto.ctx) != auto_ring
checks.append("MIDISTOMP Auto hold suspends decay and new captures until release")

quiet_physical_auto = Instance()
quiet_physical_auto.params[5] = 0.0
quiet_physical_auto.params[7] = 0.02
quiet_physical_auto.params[8] = 1.0
quiet_physical_auto.params[12] = 1.0
services[22] = C.addressof(quiet_physical_auto.params)
quiet_physical_auto.run(stereo(0.0, count=16384))
quiet_physical_auto.run(stereo_samples(tone(220, 16384, 0.08)))
first_quiet_ring = lib.frost_held_ring(quiet_physical_auto.ctx)
assert first_quiet_ring != 3
transport[6] = 1
quiet_physical_auto.params[0] = 0.0
quiet_physical_auto.run(stereo(0.0, count=8192))
quiet_physical_auto.run(stereo_samples(tone(440, 16384, 0.08)))
assert lib.frost_held_ring(quiet_physical_auto.ctx) == first_quiet_ring
transport[6] = 0
quiet_physical_auto.run(stereo(0.0, count=8192))
quiet_physical_auto.run(stereo_samples(tone(440, 16384, 0.08)))
assert lib.frost_held_ring(quiet_physical_auto.ctx) != first_quiet_ring
assert rms(quiet_physical_auto.run(stereo(0.0, count=8192))) > 0.025
checks.append("MIDISTOMP hold and release preserve quiet-note Auto capture")

legacy = Instance()
legacy.params[7] = 0.01
services[22] = C.addressof(legacy.params)
transport[0] = 0
transport[6] = 1
legacy.run(stereo(0.25, count=16384))
legacy.params[0] = 0.0
legacy.run(stereo(0.25, count=8))
transport[6] = 0
legacy.run(stereo(0.25, count=8))
assert lib.frost_is_frozen(legacy.ctx), "An unqualified transport must not provide physical release"
legacy.params[0] = 1.0
legacy.run(stereo(0.25, count=8))
assert not lib.frost_is_frozen(legacy.ctx)
checks.append("Unqualified firmware falls back to on/off toggles")

lib.frost_set_transport(None)
lib.frost_set_services(None)

stock_latch = Instance()
stock_latch.run(stereo(0.2, count=16384))
stock_latch.params[0] = 0.0
stock_latch.run(stereo(0.2, count=16384))
stock_ring = lib.frost_held_ring(stock_latch.ctx)
stock_latch.params[0] = 1.0
stock_latch.run(stereo(-0.2, count=8))
assert lib.frost_is_frozen(stock_latch.ctx) and lib.frost_held_ring(stock_latch.ctx) != stock_ring
stock_latch.params[0] = 0.0
stock_latch.run(stereo(-0.2, count=8))
assert not lib.frost_is_frozen(stock_latch.ctx)
checks.append("Without MIDISTOMP, Latch uses spaced on/off edges to recapture and a double-tap to release")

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

glide = Instance()
glide.params[5] = 0.0
glide.params[8] = 0.0
glide.params[9] = 0.5
glide.run(stereo(0.2, count=16384))
glide.params[11] = 0.01
glide.run(stereo(0.2, count=16384))
glide.params[11] = 0.0
glide.run(stereo(-0.2, count=16384))
glide.params[11] = 0.01
early_glide = glide.run(stereo(-0.2, count=8192))[::2]
late_glide = glide.run(stereo(-0.2, count=65536))[::2]
assert early_glide[2000] > 0 and late_glide[-1] < 0, \
    "Gliss must transition gradually from the previous capture to the new one"
checks.append("Gliss morphs over time between successive captures")

glide.params[9] = 0.0
glide_out = glide.run(stereo(-0.2, count=8192))[::2]
assert abs(glide_out[-1] + 0.2) < 0.01, "Turning Gliss off must not add the old capture"
checks.append("Disabling Gliss finishes the transition without adding the old capture")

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
assert abs(layer_out[-2]) < 0.01
checks.append("Maximum Latch Dwell adds the previous capture to the new one")

layer_half = Instance()
layer_half.params[5] = 0.0
layer_half.params[8] = 0.0
layer_half.run(stereo(0.2))
layer_half.params[11] = 0.01
layer_half.run(stereo(0.2))
layer_half.params[11] = 0.0
layer_half.run(stereo(0.1, count=16384))
layer_half.params[8] = 0.5
layer_half.params[11] = 0.01
layer_half.run(stereo(0.1))
layer_half.params[8] = 0.0
half_output = layer_half.run(stereo(0.1, count=16384))
assert abs(half_output[-2] - 0.2) < 0.01, \
    "Layer level must reflect the Dwell setting at capture"
checks.append("Latch retains the previous layer at the capture-time Dwell level")

layer_gliss = Instance()
layer_gliss.params[5] = 0.0
layer_gliss.params[8] = 0.5
layer_gliss.params[9] = 0.5
layer_gliss.run(stereo(0.2))
layer_gliss.params[11] = 0.01
layer_gliss.run(stereo(0.2))
layer_gliss.params[11] = 0.0
layer_gliss.run(stereo(0.1, count=16384))
layer_gliss.params[11] = 0.01
gliss_layered = layer_gliss.run(stereo(0.1, count=65536))
assert abs(gliss_layered[-2] - 0.2) < 0.02
layer_gliss.params[9] = 0.0
layered = layer_gliss.run(stereo(0.1, count=65536))
assert abs(layered[-2] - 0.2) < 0.01, "Gliss must not discard the selected Latch layer"
checks.append("Latch layering is retained when Gliss is used")

stack_frequencies = (229.6875, 344.53125, 459.375)
for speed, minimum in ((0.0, False), (1.0, True)):
    stack = Instance()
    stack.params[5] = 0.0
    stack.params[8] = speed
    stack.params[13] = 1.0
    for frequency in stack_frequencies:
        stack.params[11] = 0.0
        stack.run(stereo_samples(tone(frequency, 16384, 0.12)))
        stack.params[11] = 0.01
        stack.run(stereo_samples(tone(frequency, 16384, 0.12, 16384)))
    stacked = stack.run(stereo(0.0, count=32768))[::2][-16384:]
    first = correlation(stacked, stack_frequencies[0])
    last = correlation(stacked, stack_frequencies[2])
    assert last > 200
    if minimum:
        assert first > 150, "Maximum Layer must retain the first of three captures"
        assert correlation(stacked, stack_frequencies[1]) > 150, \
            "Maximum Layer must retain the middle capture"
    else:
        assert first < last * 0.1, "Minimum Layer must replace prior captures"
checks.append("Three captures retain or replace earlier tones according to Layer")

def auto_sensitivity(sens):
    effect = Instance()
    effect.params[7] = 0.02
    effect.params[12] = sens
    effect.run(stereo(0.20, count=16384))
    return bool(lib.frost_is_frozen(effect.ctx))

assert auto_sensitivity(0.9) and not auto_sensitivity(0.1)
checks.append("Auto sensitivity changes whether a quiet note triggers capture")

levels = Instance()
levels.params[5] = 0.25
levels.params[6] = 0.25
levels.params[11] = 0.0
level_out = levels.run(stereo(0.40))
assert abs(level_out[0] - 0.40 * 0.50) < 1e-5
assert abs(level_out[1] - 0.40 * 0.50) < 1e-5
checks.append("Dry and Effect level knobs scale independently")

levels.params[8] = 0.0
levels.run(stereo(0.2))
levels.params[11] = 0.01
levels.run(stereo(0.2, count=16384))
mixed = levels.run(stereo(0.0, left=0.1, right=-0.1, count=8192))
assert abs(mixed[-2] - 0.15) < 0.01 and abs(mixed[-1] - 0.05) < 0.01
checks.append("Dry stereo and retained mono levels remain independent while frozen")

print(json.dumps({
    "state_bytes": lib.frost_state_bytes(),
    "capture_length": lib.frost_capture_len(latch.ctx),
    "sustain_modulation": sustain_modulation,
    "timing_5_50_90_percent_samples": {
        "latch": latch_timing, "moment": moment_timing, "auto_decay": auto_times,
        "auto_attack": auto_attack_times, "latch_recapture": recapture_default,
        "latch_recapture_gliss_50": recapture_gliss, "auto_recapture": auto_recap,
        "latch_10ms_prenote_5_percent": short_note
    },
    "checks": checks,
}, indent=2))
