#!/usr/bin/env python3
"""param_vm.py - sweep DP/4 parameter values through the real OS VM.

Uses the OS parameter VM to run the V1.15 bytecode for one record and prints
the ES5510 GPR writes produced by the real OS VM.

Usage:
    python3 dp4/tools/inspect/param_vm.py --factory
    python3 dp4/tools/inspect/param_vm.py --sweep decay            # 0..127
    python3 dp4/tools/inspect/param_vm.py --sweep predelay         # 0..450
    python3 dp4/tools/inspect/param_vm.py --param decay --value 47
    python3 dp4/tools/inspect/param_vm.py --sweep all --limit 8    # coarse sweep

Parameter names follow dp4/tools/extract/params.py (decay, lf, hfd, ...).
"""
from __future__ import annotations

import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import argparse

import lib.firmware.vm as VM
from lib.firmware.vm import vm_run

FACTORY = VM.preset_block(1, "Hall Reverb")

# name: (record CPU address, 34-byte block offset, max value)
PARAMS = {
    "decay":   (0xE524, 1, 127),
    "lf":      (0xE535, 2, 127),
    "hfd":     (0xE541, 3, 127),
    "hfbw":    (0xE54D, 4, 127),
    "d1":      (0xE559, 5, 99),
    "d2":      (0xE565, 6, 99),
    "dd":      (0xE571, 7, 127),
    "dr":      (0xE57D, 8, 99),
    "depth":   (0xE588, 9, 99),
    "predelay": (0xE597, 10, 450),
    "ps":      (0xE5A8, 12, 127),
    "r1t":     (0xE5B3, 13, 120),
    "r1s":     (0xE5C4, 15, 127),
    "r2t":     (0xE5CF, 16, 120),
    "r2s":     (0xE5E0, 18, 127),
    "r1l":     (0xE5EB, 19, 127),
    "r2l":     (0xE5F6, 20, 127),
    "pb1":     (0xE601, 21, 255),
    "pb2":     (0xE60C, 22, 255),
    "pb3":     (0xE619, 23, 255),
    "vol":     (0xD88E, 32, 127),
    "mix":     (0xD882, 33, 127),
}


def block_with(name: str, value: int) -> bytes:
    b = bytearray(FACTORY)
    _, off, _ = PARAMS[name]
    if name in ("predelay", "r1t", "r2t"):
        b[off] = (value >> 8) & 0xFF
        b[off + 1] = value & 0xFF
    else:
        b[off] = value & 0xFF
    return bytes(b)


def show(name: str, value: int) -> None:
    rec = PARAMS[name][0]
    writes = vm_run(rec, block_with(name, value))
    text = " ".join(f"{g:02X}={v:06X}" for g, v in writes) or "(none)"
    print(f"{name:9s} {value:4d}  {text}")


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--factory", action="store_true",
                    help="run all 31 records with the factory block")
    ap.add_argument("--sweep", help="parameter name, or 'all'")
    ap.add_argument("--param", help="single parameter name")
    ap.add_argument("--value", type=int, default=0)
    ap.add_argument("--limit", type=int, default=0,
                    help="only print a coarse sweep (every Nth value)")
    args = ap.parse_args()

    if args.factory:
        for i, rec in enumerate(VM.program_records(1), 1):
            writes = vm_run(rec, FACTORY)
            print(f"param {i:2d} rec {rec:04X}: "
                  + (" ".join(f"{g:02X}={v:06X}" for g, v in writes) or "(none)"))
        return 0

    if args.param:
        if args.param not in PARAMS:
            ap.error(f"unknown parameter {args.param!r}")
        show(args.param, args.value)
        return 0

    names = list(PARAMS) if args.sweep == "all" else [args.sweep]
    if not names or names[0] not in PARAMS:
        ap.error("--sweep needs a parameter name or 'all'")

    for name in names:
        top = PARAMS[name][2]
        stride = max(1, args.limit) if args.limit else 1
        if top > 200 and not args.limit:
            stride = 10
        for value in range(0, top + 1, stride):
            show(name, value)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
