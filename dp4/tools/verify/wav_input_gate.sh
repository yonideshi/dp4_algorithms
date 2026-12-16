#!/bin/sh
# wav_input_gate.sh - S8 WAV input parity (native vs interpreter).
# Converted engines were removed in M1; this gate now checks dp4_render vs
# dp4_native_render for WAV-input and synthetic --rate behavior.
set -eu

ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
C=$ROOT/dp4/c
OUT=${TMPDIR:-/tmp}/opencode/wav_gate
mkdir -p "$OUT"
cd "$C"

fail() { echo "wav_input_gate: FAIL: $*" >&2; exit 1; }
note() { echo "wav_input_gate: $*"; }

make -s dp4_render dp4_native_render

python3 - "$OUT" <<'PY2'
import struct, sys, wave
out = sys.argv[1]
def impulse(path, rate, frames, channels):
    with wave.open(path, "wb") as w:
        w.setnchannels(channels); w.setsampwidth(2); w.setframerate(rate)
        head = struct.pack("<h", 16384) * channels
        w.writeframes(head + b"\x00" * (2 * channels * (frames - 1)))
impulse(out + "/imp35700.wav", 35700, 2000, 2)
impulse(out + "/imp35700_mono.wav", 35700, 2000, 1)
impulse(out + "/imp44100.wav", 44100, 2469, 2)
PY2

# 35.7kHz --in: native == interpreter
./dp4_render --rom-dir "$ROOT" --program 1 --state preset --preset factory --in "$OUT/imp35700.wav" --out "$OUT/ref.wav" >"$OUT/ref.log"
./dp4_native_render --program 1 --state preset --preset factory --in "$OUT/imp35700.wav" --out "$OUT/nv.wav" >"$OUT/nv.log"
cmp -s "$OUT/ref.wav" "$OUT/nv.wav" || fail "35.7 kHz --in render differs (native vs interpreter)"
note "35.7 kHz stereo --in: native == interpreter"

# mono input
./dp4_render --rom-dir "$ROOT" --program 1 --in "$OUT/imp35700_mono.wav" --out "$OUT/ref_m.wav" >"$OUT/ref_m.log"
./dp4_native_render --program 1 --in "$OUT/imp35700_mono.wav" --out "$OUT/nv_m.wav" >"$OUT/nv_m.log"
cmp -s "$OUT/ref_m.wav" "$OUT/nv_m.wav" || fail "mono --in render differs"
note "mono --in: native == interpreter"

# 44.1kHz resampled input
./dp4_render --rom-dir "$ROOT" --program 1 --in "$OUT/imp44100.wav" --out "$OUT/ref44.wav" >"$OUT/ref44.log"
./dp4_native_render --program 1 --in "$OUT/imp44100.wav" --out "$OUT/nv44.wav" >"$OUT/nv44.log"
cmp -s "$OUT/ref44.wav" "$OUT/nv44.wav" || fail "44.1 kHz --in render differs"
note "44.1 kHz --in: native == interpreter"

# synthetic --rate
./dp4_render --rom-dir "$ROOT" --program 1 --source imp --samples 2000 --rate 48000 --out "$OUT/ref48.wav" >"$OUT/ref48.log"
./dp4_native_render --program 1 --source imp --samples 2000 --rate 48000 --out "$OUT/nv48.wav" >"$OUT/nv48.log"
cmp -s "$OUT/ref48.wav" "$OUT/nv48.wav" || fail "synthetic --rate render differs"
note "synthetic --rate 48000: native == interpreter"

# --tail
./dp4_render --rom-dir "$ROOT" --program 1 --in "$OUT/imp35700.wav" --tail 0.1 --out "$OUT/ref_tail.wav" >"$OUT/ref_tail.log"
./dp4_native_render --program 1 --in "$OUT/imp35700.wav" --tail 0.1 --out "$OUT/nv_tail.wav" >"$OUT/nv_tail.log"
cmp -s "$OUT/ref_tail.wav" "$OUT/nv_tail.wav" || fail "--tail render differs"
note "--tail: native == interpreter"

note "PASS"
