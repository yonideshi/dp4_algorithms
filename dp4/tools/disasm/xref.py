#!/usr/bin/env python3
"""xref.py - byte-pattern/xref search with context disassembly for the OS.

Companion to disasm/os.py.  Used while locating the descriptor loader and the
parameter VM; kept because it makes future OS work much faster.

Usage:
    python3 dp4/tools/disasm/xref.py ctx 0x8CAE 0xCBBD  # disassembly around addresses
    python3 dp4/tools/disasm/xref.py xref 0xCECB        # find 16-bit operands
    python3 dp4/tools/disasm/xref.py find CE CE CB      # find a byte pattern
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lib.os6803.decoder import OS, OS_BASE

IMAGE = OS()
DATA = IMAGE.data


def ctx(cpu: int, before: int = 6, after: int = 14) -> None:
    """Disassemble a window around `cpu`, marking the target instruction."""
    starts = []
    for back in range(1, 30):
        s = cpu - back
        if s < OS_BASE:
            break
        p = s
        ok = True
        for _ in range(8):
            if p == cpu:
                break
            _, ln, _ = IMAGE.decode(p)
            if p + ln > cpu:
                ok = False
                break
            p += ln
        if ok and p == cpu:
            starts.append(s)
    a = starts[0] if starts else cpu
    p = a
    while p < cpu + after:
        text, ln, _ = IMAGE.decode(p)
        raw = " ".join(f"{IMAGE.byte(p + i):02X}" for i in range(ln))
        mark = ">>" if p == cpu else "  "
        print(f"{mark} {p:04X}  {raw:<11}  {text}")
        p += ln
    print()


def xref16(target: int) -> list[int]:
    hi, lo = (target >> 8) & 0xFF, target & 0xFF
    out = []
    for off in range(len(DATA) - 1):
        if DATA[off] == hi and DATA[off + 1] == lo:
            out.append(off + OS_BASE)
    return out


def find_pattern(pattern: bytes) -> None:
    print(f"=== pattern {pattern.hex(' ')}")
    i = 0
    while True:
        i = DATA.find(pattern, i)
        if i < 0:
            break
        ctx(i + OS_BASE)
        i += 1


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(__doc__)
        return 0
    cmd = args[0]
    if cmd == "ctx":
        for a in args[1:]:
            ctx(int(a, 0))
    elif cmd == "xref":
        for a in args[1:]:
            t = int(a, 0)
            print(f"{t:04X} -> " + " ".join(f"{x:04X}" for x in xref16(t)))
    elif cmd in ("scan", "find"):
        find_pattern(bytes(int(x, 16) for x in args[1:]))
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
