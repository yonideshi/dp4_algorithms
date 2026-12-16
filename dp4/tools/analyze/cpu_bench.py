#!/usr/bin/env python3
"""cpu_bench.py - measure host CPU cost of the DP/4 render engines.

Each engine renders N samples of a synthetic impulse through the normal CLI.
The best wall-clock time of several runs is reported as ns per rendered sample
and as milliseconds of CPU per second of audio (one second of audio is 35700
samples at the hardware-measured internal clock).  Output WAV bytes are
discarded; only timing is measured.  Native engines are discovered from
``dp4_native_render --list``: every available registry slot gets both a native
entry and a matching ``dp4_render --program N`` baseline.

Usage:
    python3 dp4/tools/analyze/cpu_bench.py
    python3 dp4/tools/analyze/cpu_bench.py --samples 500000 --repeat 3
    python3 dp4/tools/analyze/cpu_bench.py "dp4_native_render (program 10)" "dp4_render (program 10)"
"""
from __future__ import annotations

import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import argparse
import subprocess
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
C = os.path.join(ROOT, "dp4", "c")
TMP = os.environ.get("TMPDIR", "/tmp")
SAMPLE_RATE = 35700.0


def binary_path(name: str) -> str | None:
    """Resolve a CLI under dp4/c, including ``.exe`` on Windows."""
    base = os.path.join(C, name)
    if os.path.isfile(base):
        return base
    if sys.platform == "win32":
        exe = base + ".exe"
        if os.path.isfile(exe):
            return exe
    return None


# label -> (binary, extra CLI args)
ENGINES = {
    "large_plate_render": ("large_plate_render", []),
    "hall_reverb_render": ("hall_reverb_render", []),
    "large_room_render": ("large_room_render", []),
    "eight_voice_chorus_render": ("eight_voice_chorus_render", []),
    "dual_delay_render": ("dual_delay_render", []),
    "dp4_render (program 10)": ("dp4_render", ["--program", "10"]),
    "dp4_render (program 21)": ("dp4_render", ["--program", "21"]),
    "dp4_native_render (program 21)": ("dp4_native_render", ["--program", "21"]),
}


def native_engines() -> dict[str, tuple[str, list[str]]]:
    """Return benchmark entries for every available native registry slot.

    The list comes from ``dp4_native_render --list``, not from a program table in
    this script.  Each slot is measured both through the generated engine and
    through the generic ES5510 interpreter so the two paths stay comparable.
    """
    binary = "dp4_native_render"
    path = binary_path(binary)
    if not path:
        return {}
    try:
        r = subprocess.run([path, "--list"], stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, text=True)
    except OSError:
        return {}
    if r.returncode:
        return {}

    found: dict[str, tuple[str, list[str]]] = {}
    for line in r.stdout.splitlines():
        parts = line.split()
        if len(parts) < 4 or not parts[0].isdigit() or parts[-1] != "available":
            continue
        slot = int(parts[0])
        found["dp4_render (program %d)" % slot] = ("dp4_render", ["--program", str(slot)])
        found["dp4_native_render (program %d)" % slot] = (
            binary, ["--program", str(slot)])
    return found


def bench(binary: str, extra: list[str], samples: int, repeat: int) -> float | None:
    path = binary_path(binary)
    if not path:
        return None
    out = os.path.join(TMP, "opencode", "cpu_bench.wav")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    best = float("inf")
    for _ in range(repeat):
        cmd = [path]
        if binary == "dp4_render":
            cmd += ["--rom-dir", ROOT]
        cmd += ["--samples", str(samples), "--source", "imp",
                "--preset", "factory"] + extra + [out]
        t0 = time.perf_counter()
        r = subprocess.run(cmd, stdout=subprocess.DEVNULL,
                           stderr=subprocess.PIPE, text=True)
        dt = time.perf_counter() - t0
        if r.returncode:
            print("  %s failed: %s" % (binary, r.stderr.strip()),
                  file=sys.stderr)
            return None
        best = min(best, dt)
    return best


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("engines", nargs="*", help="engine labels (default: all built)")
    ap.add_argument("--samples", type=int, default=1000000)
    ap.add_argument("--repeat", type=int, default=5)
    args = ap.parse_args()

    engines = dict(ENGINES)
    engines.update(native_engines())
    names = args.engines or list(engines)
    print("host: %d samples/render, best of %d, output discarded" %
          (args.samples, args.repeat))
    print("%-32s %12s %16s" % ("engine", "ns/sample", "CPU ms / audio s"))
    print("-" * 62)
    for name in names:
        if name not in engines:
            print("unknown engine %r" % name, file=sys.stderr)
            sys.exit(2)
        binary, extra = engines[name]
        dt = bench(binary, extra, args.samples, args.repeat)
        if dt is None:
            continue
        ns = dt * 1e9 / args.samples
        cpu_ms = dt * SAMPLE_RATE * 1000.0 / args.samples
        print("%-32s %12.1f %16.2f" % (name, ns, cpu_ms))


if __name__ == "__main__":
    main()
