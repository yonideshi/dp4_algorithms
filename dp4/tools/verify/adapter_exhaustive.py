#!/usr/bin/env python3
"""Exhaustively compare generated live adapters against the V1.15 parameter VM.

For every algorithm parameter of the validated programs, sweep every valid raw
block value and compare the GPR writes from the generated adapter with
``vm_run()`` on the same 34-byte block.
"""
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "dp4", "tools"))

from lib.compiler.native.pipeline import manifest  # noqa: E402
from lib.compiler.native.transforms.decode import factory_block  # noqa: E402
from lib.firmware.vm import vm_run  # noqa: E402
from lib.firmware.params import load, OS_PATH, parse_descriptor  # noqa: E402

TMP = "/tmp/opencode/adapter-exhaustive"
PROGRAMS = (
    (1, "hall_reverb"),
    (2, "large_room"),
    (3, "small_room_rev"),
    (5, "large_plate"),
    (10, "dual_delay"),
    (12, "parametric_eq"),
    (16, "rotating_spkr"),
    (21, "eight_voice_chorus"),
)


def records(osb, program):
    _, _, byte6, _, _, pointers = parse_descriptor(osb, program)
    out = {}
    for rec in pointers[:byte6 + 1]:
        e = rec - 0x8000
        if 0 <= e + 6 <= len(osb):
            out.setdefault((osb[e + 4] << 8) | osb[e + 5], rec)
    return out


def main():
    os.makedirs(TMP, exist_ok=True)
    osb = load(OS_PATH)
    for program, slug in PROGRAMS:
        cfg = manifest.resolve_cfg(program)
        table = manifest.param_table(program, cfg)
        factory = factory_block(program)
        recs = records(osb, program)
        spec = os.path.join(TMP, "%s.spec" % slug)
        expected = os.path.join(TMP, "%s.expected" % slug)
        actual = os.path.join(TMP, "%s.actual" % slug)
        exe = os.path.join(TMP, "%s_sweep" % slug)
        sym = "dp4_%s_native_param_writes_block" % slug

        with open(spec, "w") as f:
            for i, p in enumerate(table):
                if p["off"] not in recs:
                    raise SystemExit("program %d: no record at offset %d"
                                     % (program, p["off"]))
                f.write("%d %d %d %d %d\n"
                        % (i, p["off"], p["nbytes"],
                           int(p["min_raw"]), int(p["max_raw"])))

        subprocess.run([
            "cc", "-O2", "-std=c11", "-Wall", "-Wextra",
            "-I", os.path.join(ROOT, "dp4", "common"),
            "-I", os.path.join(ROOT, "dp4", "lib", "src"),
            "-I", os.path.join(ROOT, "dp4", "lib", "include"),
            "-I", os.path.join(ROOT, "dp4", "algorithms", slug),
            "-D", "PARAM_WRITES_BLOCK=" + sym,
            os.path.join(ROOT, "dp4", "c", "bench", "adapter_sweep.c"),
            os.path.join(ROOT, "dp4", "lib", "src", "native_paramvm.c"),
            os.path.join(ROOT, "dp4", "lib", "src", "native_paramvm_tables.c"),
            os.path.join(ROOT, "dp4", "algorithms", slug, "native_adapter.c"),
            os.path.join(ROOT, "dp4", "algorithms", slug, "native.c"),
            "-lm", "-o", exe,
        ], check=True)

        nraw = 0
        nwrites = 0
        with open(expected, "w") as out:
            for i, p in enumerate(table):
                off, nb = p["off"], p["nbytes"]
                rec = recs[off]
                for raw in range(int(p["min_raw"]), int(p["max_raw"]) + 1):
                    block = bytearray(factory)
                    if nb == 1:
                        block[off] = raw & 0xFF
                    else:
                        block[off] = raw >> 8
                        block[off + 1] = raw & 0xFF
                    for g, val in vm_run(rec, bytes(block)):
                        out.write("%d %d %02X %06X\n"
                                  % (i, raw, g, val & 0xFFFFFF))
                    nraw += 1

        with open(actual, "wb") as out:
            subprocess.run([exe, factory.hex(), spec], stdout=out, check=True)

        with open(actual, "rb") as f:
            nwrites = sum(1 for _ in f)

        cmp = subprocess.run(["cmp", "-s", expected, actual])
        if cmp.returncode:
            subprocess.run(["diff", "-u", expected, actual])
            raise SystemExit("%s: adapter mismatch" % slug)
        print("program %d (%s): %d raws, %d writes, exact"
              % (program, slug, nraw, nwrites))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
