#!/usr/bin/env python3
"""Disassembler for the DP/4 V1.15 OS image (6800/6801/6303).

The DP/4 main CPU is a 6800-family part (HD63B03-class): the OS image is
mapped at CPU 0x8000-0xFFFF, i.e. file offset = CPU - 0x8000.  The reset
vector is 0x84E4 and the boot code is a plain 6800 clear loop.

This is a *reading* tool for the reverse-engineering work, not a cycle
accurate simulator.  It decodes the 6800 base set plus the 6801/6303
extensions the DP/4 OS uses (LDD/STD/ADDD/SUBD, ABX, MUL, PSHX/PULX,
ASLD/LSRD, XGDX, SLP and the AIM/OIM/EIM/TIM bit ops).

Usage (CLI entry point):
    python3 dp4/tools/disasm/os.py --start 0x8CAE --count 80
    python3 dp4/tools/disasm/os.py --trace 0x8CAE          # recursive descent
    python3 dp4/tools/disasm/os.py --trace 0x8CAE --max 400
    python3 dp4/tools/disasm/os.py --xref 0xCECB            # find 16-bit operands
    python3 dp4/tools/disasm/os.py --bank 9 --start 0x31A0 --count 80   # ucode window
"""
from __future__ import annotations

import argparse

from lib.compiler.native.inputs.paths import ROOT, OS_PATH, UC_PATH

OS_BASE = 0x8000

INH, IMM8, IMM16, DIR, EXT, IDX, REL = range(7)

# (mnemonic, mode)
OPS: list[tuple[str, int] | None] = [None] * 256


def put(code: int, name: str, mode: int) -> None:
    OPS[code] = (name, mode)


# --- inherent -----------------------------------------------------------
for code, name in {
    0x00: "NOP", 0x01: "NOP", 0x04: "LSRD", 0x05: "ASLD",
    0x08: "INX", 0x09: "DEX", 0x0A: "CLV", 0x0B: "SEV",
    0x0C: "CLC", 0x0D: "SEC",
    0x0E: "CLI", 0x0F: "SEI", 0x10: "SBA", 0x11: "CBA", 0x16: "TAB",
    0x17: "TBA", 0x18: "XGDX", 0x19: "DAA", 0x1A: "SLP", 0x1B: "ABA",
    0x30: "TSX", 0x31: "INS", 0x32: "PULA", 0x33: "PULB", 0x34: "DES",
    0x35: "TXS", 0x36: "PSHA", 0x37: "PSHB", 0x38: "PULX", 0x39: "RTS",
    0x3A: "ABX", 0x3B: "RTI", 0x3C: "PSHX", 0x3D: "MUL", 0x3E: "WAI",
    0x3F: "SWI", 0x4F: "CLRA", 0x5F: "CLRB",
}.items():
    put(code, name, INH)

# --- accumulator unary (A=0x40, B=0x50) ---------------------------------
for base, acc in ((0x40, "A"), (0x50, "B")):
    for off, name in {
        0x00: "NEG", 0x03: "COM", 0x04: "LSR", 0x06: "ROR", 0x07: "ASR",
        0x08: "ASL", 0x09: "ROL", 0x0A: "DEC", 0x0C: "INC", 0x0D: "TST",
    }.items():
        put(base + off, name + acc, INH)

# --- memory unary -------------------------------------------------------
for base, mode in ((0x60, IDX), (0x70, EXT)):
    for off, name in {
        0x00: "NEG", 0x03: "COM", 0x04: "LSR", 0x06: "ROR", 0x07: "ASR",
        0x08: "ASL", 0x09: "ROL", 0x0A: "DEC", 0x0C: "INC", 0x0D: "TST",
        0x0E: "JMP", 0x0F: "CLR",
    }.items():
        put(base + off, name, mode)

# --- branches -----------------------------------------------------------
for code, name in {
    0x20: "BRA", 0x21: "BRN", 0x22: "BHI", 0x23: "BLS", 0x24: "BCC",
    0x25: "BCS", 0x26: "BNE", 0x27: "BEQ", 0x28: "BVC", 0x29: "BVS",
    0x2A: "BPL", 0x2B: "BMI", 0x2C: "BGE", 0x2D: "BLT", 0x2E: "BGT",
    0x2F: "BLE",
}.items():
    put(code, name, REL)
put(0x8D, "BSR", REL)

# --- read/modify/write + transfers --------------------------------------
for base, mode in ((0x80, IMM8), (0x90, DIR), (0xA0, IDX), (0xB0, EXT)):
    for off, name in {
        0x00: "SUBA", 0x01: "CMPA", 0x02: "SBCA", 0x03: "SUBD",
        0x04: "ANDA", 0x05: "BITA", 0x06: "LDAA", 0x07: "STAA",
        0x08: "EORA", 0x09: "ADCA", 0x0A: "ORAA", 0x0B: "ADDA",
        0x0C: "CPX", 0x0E: "LDS", 0x0F: "STS",
    }.items():
        put(base + off, name, mode)
    if mode == DIR:
        put(base + 0x0D, "JSR", DIR)
    elif mode == IDX:
        put(base + 0x0D, "JSR", IDX)
    elif mode == EXT:
        put(base + 0x0D, "JSR", EXT)

for base, mode in ((0xC0, IMM8), (0xD0, DIR), (0xE0, IDX), (0xF0, EXT)):
    for off, name in {
        0x00: "SUBB", 0x01: "CMPB", 0x02: "SBCB", 0x03: "ADDD",
        0x04: "ANDB", 0x05: "BITB", 0x06: "LDAB", 0x07: "STAB",
        0x08: "EORB", 0x09: "ADCB", 0x0A: "ORAB", 0x0B: "ADDB",
        0x0C: "LDD", 0x0D: "STD", 0x0E: "LDX", 0x0F: "STX",
    }.items():
        put(base + off, name, mode)

# 16-bit immediates inside the otherwise 8-bit immediate groups.
put(0x83, "SUBD", IMM16)
put(0x8C, "CPX", IMM16)
put(0x8E, "LDS", IMM16)
put(0xC3, "ADDD", IMM16)
put(0xCC, "LDD", IMM16)
put(0xCE, "LDX", IMM16)

# --- HD6303 bit operations: #imm, dir -----------------------------------
for code, name in {0x71: "AIM", 0x72: "OIM", 0x75: "EIM", 0x7B: "TIM"}.items():
    put(code, name, DIR)  # special: two operands, handled below

LEN = {INH: 1, IMM8: 2, IMM16: 3, DIR: 2, EXT: 3, IDX: 2, REL: 2}
BIT_OPS = {0x71, 0x72, 0x75, 0x7B}


class OS:
    def __init__(self, path: str = OS_PATH, bank: int | None = None):
        self.data = open(path, "rb").read()
        self.bank = bank
        if bank is None:
            if len(self.data) != 0x8000:
                raise SystemExit(f"unexpected OS size {len(self.data):#x}")
        else:
            if len(self.data) != 0x20000:
                raise SystemExit(f"unexpected ucode size {len(self.data):#x}")

    def byte(self, addr: int) -> int:
        if self.bank is not None:
            return self.data[self.bank * 0x2000 + ((addr - 0x2000) & 0x1FFF)]
        return self.data[(addr - OS_BASE) & 0x7FFF]

    def in_image(self, addr: int) -> bool:
        if self.bank is not None:
            return 0x2000 <= addr < 0x4000
        return OS_BASE <= addr < 0x10000

    def word(self, addr: int) -> int:
        return (self.byte(addr) << 8) | self.byte((addr + 1) & 0xFFFF)

    def decode(self, addr: int):
        """Return (text, length, flow) where flow is None/('rel',tgt)/('jsr',tgt)."""
        op = self.byte(addr)
        ent = OPS[op]
        if ent is None:
            return f"dc.b ${op:02X}", 1, None
        name, mode = ent
        if op in BIT_OPS:
            imm = self.byte(addr + 1)
            dst = self.byte(addr + 2)
            return f"{name} #${imm:02X},${dst:02X}", 3, None
        if mode == INH:
            return name, 1, None
        if mode == IMM8:
            return f"{name} #${self.byte(addr + 1):02X}", 2, None
        if mode == IMM16:
            return f"{name} #${self.word(addr + 1):04X}", 3, None
        if mode == DIR:
            return f"{name} ${self.byte(addr + 1):02X}", 2, None
        if mode == EXT:
            t = self.word(addr + 1)
            return f"{name} ${t:04X}", 3, ("jsr", t) if name in ("JSR", "JMP") else None
        if mode == IDX:
            off = self.byte(addr + 1)
            return f"{name} ${off:02X},X", 2, None
        if mode == REL:
            rel = self.byte(addr + 1)
            if rel >= 0x80:
                rel -= 0x100
            tgt = (addr + 2 + rel) & 0xFFFF
            return f"{name} ${tgt:04X}", 2, ("rel", tgt)
        raise AssertionError(mode)


def linear(os_: OS, start: int, count: int) -> None:
    addr = start
    for _ in range(count):
        text, ln, _ = os_.decode(addr)
        raw = " ".join(f"{os_.byte(addr + i):02X}" for i in range(ln))
        print(f"{addr:04X}  {raw:<11}  {text}")
        addr = (addr + ln) & 0xFFFF


def trace(os_: OS, start: int, max_insn: int) -> None:
    todo = [start]
    seen: set[int] = set()
    order: list[int] = []
    while todo and len(order) < max_insn:
        a = todo.pop()
        while a not in seen and len(order) < max_insn:
            seen.add(a)
            order.append(a)
            text, ln, flow = os_.decode(a)
            nxt = (a + ln) & 0xFFFF
            if flow:
                kind, tgt = flow
                if os_.in_image(tgt) and tgt not in seen:
                    todo.append(tgt)
            if text.split()[0] in ("RTS", "RTI", "BRA", "JMP", "SWI", "WAI", "SLP"):
                break
            a = nxt
    for a in sorted(order):
        text, ln, _ = os_.decode(a)
        raw = " ".join(f"{os_.byte(a + i):02X}" for i in range(ln))
        print(f"{a:04X}  {raw:<11}  {text}")


def xref(os_: OS, target: int) -> None:
    hi, lo = (target >> 8) & 0xFF, target & 0xFF
    if os_.bank is not None:
        for a in range(0x2000, 0x3FFF):
            if os_.byte(a) == hi and os_.byte(a + 1) == lo:
                print(f"addr {a:04X}")
        return
    for off in range(len(os_.data) - 1):
        if os_.data[off] == hi and os_.data[off + 1] == lo:
            print(f"file {off:04X}  cpu {off + OS_BASE:04X}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=lambda s: int(s, 0))
    ap.add_argument("--count", type=int, default=40)
    ap.add_argument("--trace", type=lambda s: int(s, 0))
    ap.add_argument("--max", type=int, default=600)
    ap.add_argument("--xref", type=lambda s: int(s, 0))
    ap.add_argument("--bank", type=lambda s: int(s, 0),
                    help="disassemble ucode bank N through the 0x2000-0x3FFF window")
    ap.add_argument("--os", default=OS_PATH)
    args = ap.parse_args()
    if args.bank is not None:
        os_ = OS(UC_PATH, bank=args.bank)
        start = args.start if args.start is not None else 0x2000
    else:
        os_ = OS(args.os)
        start = args.start if args.start is not None else 0x8000
    if args.xref is not None:
        xref(os_, args.xref)
    elif args.trace is not None:
        trace(os_, args.trace, args.max)
    else:
        linear(os_, start, args.count)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
