#!/usr/bin/env python3
"""Minimal HD6303 emulator for the DP/4 parameter VM (library form).

Runs the real V1.15 OS bytecode for one parameter record, or for every record
of one program, and records the ES5510 GPR writes it performs.

Memory map (as decoded):
    0x0000-0x00FF  internal RAM
    0x2000-0x3FFF  banked ROM window; bank 9 holds the parameter-VM handlers
    0x4000-0x7FFF  external RAM (unit blocks at 0x510D + 0x3C*k)
    0x8000-0xFFFF  OS ROM (file offset = CPU - 0x8000)

The GPR-write primitive at CPU 0xC5A9 is hooked: when the VM reaches it, the
emulator records (GPR index in B, data bytes at $E5/$E6/$E7) and returns
without emulating the ESP handshake.

The emulator implements only the 6303 instructions the VM uses; it is not a
general 6800 simulator.

Usage (CLI entry point):
    python3 dp4/tools/inspect/vm.py --record 0xE524 --block HEX
    python3 dp4/tools/inspect/vm.py --program SPEC --preset SPEC --records
    python3 dp4/tools/inspect/vm.py --program SPEC --block HEX --records
    python3 dp4/tools/inspect/vm.py --list-programs
    python3 dp4/tools/inspect/vm.py --list-presets
    python3 dp4/tools/inspect/vm.py --record 0xE524 --block HEX --trace

Provenance: written during the OS parameter-layer reverse engineering; see
dp4/research/OS_PARAMETER_VM.md.
"""
import re

from lib.compiler.native.inputs.paths import ROOT, OS_PATH, UC_PATH
from lib.firmware import params as DP
from lib.firmware.opcodes import (CpuOp, PARAM_OP_MASK, ParamOp,
                                 param_mnemonic)

OS = open(OS_PATH, 'rb').read()
UC = open(UC_PATH, 'rb').read()
BANK = 9
BANK9 = BANK * 0x2000

PROGRAM_COUNT = DP.OS_PROGRAM_COUNT


def _normalise(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(text).lower())


def resolve_program(spec) -> int:
    """Resolve a program slot number, name, slug or normalised spelling."""
    if isinstance(spec, int) and not isinstance(spec, bool):
        slot = spec
    else:
        text = str(spec).strip()
        try:
            slot = int(text, 0)
        except ValueError:
            names = DP.program_names(OS)
            want = _normalise(text)
            matches = [i for i, name in enumerate(names)
                       if name and _normalise(name) == want]
            if not matches:
                matches = [i for i, name in enumerate(names)
                           if name and want in _normalise(name)]
            if len(matches) != 1:
                if matches:
                    show = ", ".join("%d (%s)" % (i, names[i])
                                     for i in matches[:8])
                    raise ValueError("ambiguous program %r: %s" % (spec, show))
                raise ValueError("no program named %r" % spec)
            slot = matches[0]
    if not 0 <= slot < PROGRAM_COUNT:
        raise ValueError("program slot %d out of range 0..%d"
                         % (slot, PROGRAM_COUNT - 1))
    return slot


def program_records(slot) -> list[int]:
    """Return the ordered parameter-record CPU addresses for one program."""
    slot = resolve_program(slot)
    _ptr, _param, count_minus_one, _ucode, _bank, pointers = \
        DP.parse_descriptor(OS, slot)
    return pointers[:count_minus_one + 1]


def preset_block(slot, preset) -> bytes:
    """Return the 34-byte block from `preset` whose algorithm is `slot`."""
    slot = resolve_program(slot)
    presets = DP.find_preset(DP.scan_presets(UC), preset)
    matches = [b for b in presets["blocks"] if b[0] == slot]
    if not matches:
        raise ValueError("preset %r has no unit for program %d (%s)"
                         % (presets["name"], slot,
                            DP.program_name(OS, slot) or "?"))
    if len(matches) > 1:
        raise ValueError("preset %r has %d units for program %d; no --unit "
                         "selection is available" %
                         (presets["name"], len(matches), slot))
    return bytes(matches[0])


def expand_program(slot, block, block_base=0x4ED6, unit_base=0x0800,
                   trace=False):
    """Expand every record of a program.

    Returns [(param_number, record_cpu, writes), ...] in descriptor-list order.
    """
    slot = resolve_program(slot)
    out = []
    for index, rec in enumerate(program_records(slot), 1):
        writes = vm_run(rec, block, block_base=block_base,
                        unit_base=unit_base, trace=trace)
        out.append((index, rec, writes))
    return out


class CPU:
    def __init__(self):
        self.ram = bytearray(0x10000)
        self.a = self.b = 0
        self.x = 0
        self.sp = 0x00FF
        self.pc = 0
        self.N = self.Z = self.V = self.C = 0
        self.gpr_writes = []
        self.steps = 0

    # --- memory ---
    def rd(self, a):
        a &= 0xFFFF
        if 0x2000 <= a < 0x4000:
            return UC[BANK * 0x2000 + (a - 0x2000)]
        if 0x8000 <= a:
            return OS[a - 0x8000]
        return self.ram[a]

    def wr(self, a, v):
        a &= 0xFFFF
        v &= 0xFF
        if 0x2000 <= a < 0x4000 or 0x8000 <= a:
            return
        self.ram[a] = v

    def rdw(self, a):
        return (self.rd(a) << 8) | self.rd(a + 1)

    def wrw(self, a, v):
        self.wr(a, (v >> 8) & 0xFF)
        self.wr(a + 1, v & 0xFF)

    def push(self, v):
        self.ram[self.sp] = v & 0xFF
        self.sp = (self.sp - 1) & 0xFFFF

    def pop(self):
        self.sp = (self.sp + 1) & 0xFFFF
        return self.ram[self.sp]

    def pushw(self, v):
        self.push(v & 0xFF)
        self.push((v >> 8) & 0xFF)

    def popw(self):
        hi = self.pop()
        lo = self.pop()
        return (hi << 8) | lo

    # --- flags ---
    def nz8(self, v):
        self.N = 1 if v & 0x80 else 0
        self.Z = 1 if (v & 0xFF) == 0 else 0

    def nz16(self, v):
        self.N = 1 if v & 0x8000 else 0
        self.Z = 1 if (v & 0xFFFF) == 0 else 0

    # --- operand helpers (self.pc is at the operand) ---
    def imm8(self):
        v = self.rd(self.pc); self.pc = (self.pc + 1) & 0xFFFF
        return v

    def imm16(self):
        v = self.rdw(self.pc); self.pc = (self.pc + 2) & 0xFFFF
        return v

    def dir(self):
        v = self.rd(self.pc); self.pc = (self.pc + 1) & 0xFFFF
        return v

    def ext(self):
        return self.imm16()

    def idx(self):
        off = self.rd(self.pc)
        self.pc = (self.pc + 1) & 0xFFFF
        if off >= 0x80:
            return (self.x + off - 0x100) & 0xFFFF
        return (self.x + off) & 0xFFFF

    def rmw(self, ea, sub):
        v = self.rd(ea)
        if sub == 0x00:
            r = (-v) & 0xFF
            self.C = 1 if v else 0
            self.V = 1 if v == 0x80 else 0
        elif sub == 0x03:
            r = v ^ 0xFF
            self.V = 0; self.C = 1
        elif sub == 0x04:
            self.C = v & 1; r = v >> 1; self.N = 0
            self.Z = 1 if r == 0 else 0; self.V = self.C
            self.wr(ea, r); return
        elif sub == 0x06:
            c = self.C; self.C = v & 1
            r = (v >> 1) | (c << 7)
            self.V = ((r >> 7) & 1) ^ self.C
        elif sub == 0x07:
            self.C = v & 1
            r = (v >> 1) | (v & 0x80)
            self.V = ((r >> 7) & 1) ^ self.C
        elif sub == 0x08:
            self.C = 1 if v & 0x80 else 0
            r = (v << 1) & 0xFF
            self.V = ((r >> 7) & 1) ^ self.C
        elif sub == 0x09:
            c = self.C; self.C = 1 if v & 0x80 else 0
            r = ((v << 1) & 0xFF) | c
            self.V = ((r >> 7) & 1) ^ self.C
        elif sub == 0x0A:
            r = (v - 1) & 0xFF
            self.V = 1 if r == 0x7F else 0
        elif sub == 0x0C:
            r = (v + 1) & 0xFF
            self.V = 1 if r == 0x80 else 0
        elif sub == 0x0D:
            r = v; self.V = 0; self.C = 0
        elif sub == 0x0F:
            r = 0; self.V = 0; self.C = 0
        else:
            raise RuntimeError('bad rmw %02X' % sub)
        self.wr(ea, r)
        self.nz8(r)

    def step(self):
        self.steps += 1
        if self.steps > 500000:
            raise RuntimeError('runaway')
        pc = self.pc
        op = self.rd(pc)
        self.pc = (pc + 1) & 0xFFFF
        a, b = self.a, self.b
        hi = op & 0xF0

        # ---- JSR / JMP ----
        if op == CpuOp.BSR:
            rel = self.imm8()
            if rel >= 0x80:
                rel -= 0x100
            self.pushw(self.pc)
            self.pc = (self.pc + rel) & 0xFFFF
            return
        if op in (CpuOp.JSR_EXT, CpuOp.JSR_DIR, CpuOp.JSR_IDX):
            if op == CpuOp.JSR_EXT:
                t = self.ext()
            elif op == CpuOp.JSR_DIR:
                t = self.rd(self.dir())
            else:
                t = self.idx()
            if t == 0xC5A9:
                self.gpr_writes.append(
                    (self.b, self.ram[0xE5], self.ram[0xE6], self.ram[0xE7]))
                return
            self.pushw(self.pc)
            self.pc = t
            return
        if op == CpuOp.JMP_EXT:
            t = self.ext()
            if t == 0xC5A9:
                self.gpr_writes.append(
                    (self.b, self.ram[0xE5], self.ram[0xE6], self.ram[0xE7]))
                self.pc = self.popw()
                return
            self.pc = t
            return
        if op == CpuOp.JMP_IDX:
            self.pc = self.idx()
            return


        # ---- 8-bit group with accumulators ----
        if hi in (0x80, 0x90, 0xA0, 0xB0, 0xC0, 0xD0, 0xE0, 0xF0):
            lo = op & 0x0F
            isA = hi in (0x80, 0x90, 0xA0, 0xB0)
            if lo == 0x7:                       # STAA / STAB
                if hi in (0x90, 0xD0):
                    ea = self.dir()
                elif hi in (0xA0, 0xE0):
                    ea = self.idx()
                else:
                    ea = self.ext()
                self.wr(ea, a if isA else b)
                self.nz8(a if isA else b)
                self.V = 0
                return
            if lo in (0x0, 0x1, 0x2, 0x4, 0x5, 0x6, 0x8, 0x9, 0xA, 0xB):
                if hi in (0x80, 0xC0):
                    v = self.imm8()
                elif hi in (0x90, 0xD0):
                    v = self.rd(self.dir())
                elif hi in (0xA0, 0xE0):
                    v = self.rd(self.idx())
                else:
                    v = self.rd(self.ext())
                acc = a if isA else b
                if lo == 0x0:      # SUB
                    r = (acc - v) & 0xFF
                    self.C = 1 if acc < v else 0
                    self.V = 1 if ((acc ^ v) & (acc ^ r) & 0x80) else 0
                elif lo == 0x1:    # CMP
                    r = (acc - v) & 0xFF
                    self.C = 1 if acc < v else 0
                    self.V = 1 if ((acc ^ v) & (acc ^ r) & 0x80) else 0
                    self.nz8(r); return
                elif lo == 0x2:    # SBC
                    t = acc - v - self.C
                    r = t & 0xFF
                    self.C = 1 if t < 0 else 0
                    self.V = 1 if ((acc ^ v) & (acc ^ r) & 0x80) else 0
                elif lo == 0x4:    # AND
                    r = acc & v; self.V = 0
                elif lo == 0x5:    # BIT
                    self.nz8(acc & v); self.V = 0; return
                elif lo == 0x6:    # LDAA/LDAB
                    r = v; self.V = 0
                elif lo == 0x8:    # EOR
                    r = acc ^ v; self.V = 0
                elif lo == 0x9:    # ADC
                    t = acc + v + self.C
                    r = t & 0xFF
                    self.C = 1 if t > 0xFF else 0
                    self.V = 1 if (~(acc ^ v) & (acc ^ r) & 0x80) else 0
                elif lo == 0xA:    # ORA
                    r = acc | v; self.V = 0
                else:              # ADD
                    t = acc + v
                    r = t & 0xFF
                    self.C = 1 if t > 0xFF else 0
                    self.V = 1 if (~(acc ^ v) & (acc ^ r) & 0x80) else 0
                if isA:
                    self.a = r
                else:
                    self.b = r
                self.nz8(r)
                return
            # 16-bit ops in the 0x8x/0x9x/Ax/Bx/Cx/Dx/Ex/Fx groups
            if lo in (0xC, 0x3, 0xD, 0xE, 0xF):
                return self.step16(op, hi, lo, pc)

        # ---- unary on memory 0x6x/0x7x ----
        if 0x60 <= op <= 0x7F and op not in (CpuOp.JMP_IDX, CpuOp.JMP_EXT):
            ea = self.idx() if op < 0x70 else self.ext()
            self.rmw(ea, op & 0x0F)
            return

        # ---- branches ----
        if CpuOp.BRA <= op <= CpuOp.BLE:
            rel = self.imm8()
            if rel >= 0x80:
                rel -= 0x100
            tgt = (self.pc + rel) & 0xFFFF
            take = {
                CpuOp.BRA: True, CpuOp.BRN: False,
                CpuOp.BHI: (self.C == 0 and self.Z == 0),
                CpuOp.BLS: (self.C == 1 or self.Z == 1),
                CpuOp.BCC: self.C == 0, CpuOp.BCS: self.C == 1,
                CpuOp.BNE: self.Z == 0, CpuOp.BEQ: self.Z == 1,
                CpuOp.BVC: self.V == 0, CpuOp.BVS: self.V == 1,
                CpuOp.BPL: self.N == 0, CpuOp.BMI: self.N == 1,
                CpuOp.BGE: (self.N ^ self.V) == 0,
                CpuOp.BLT: (self.N ^ self.V) == 1,
                CpuOp.BGT: (self.Z == 0 and (self.N ^ self.V) == 0),
                CpuOp.BLE: (self.Z == 1 or (self.N ^ self.V) == 1),
            }[op]
            if take:
                self.pc = tgt
            return

        # ---- inherent ----
        if op in (CpuOp.NOP, CpuOp.CLI, CpuOp.SEI):
            return
        if op == CpuOp.LSRD:
            d = (a << 8) | b
            self.C = d & 1
            d >>= 1
            self.N = 0; self.Z = 1 if d == 0 else 0
            self.V = self.N ^ self.C
            self.a, self.b = (d >> 8) & 0xFF, d & 0xFF
            return
        if op == CpuOp.ASLD:
            d = (a << 8) | b
            self.C = 1 if d & 0x8000 else 0
            r = (d << 1) & 0xFFFF
            self.V = 1 if ((d ^ r) & 0x8000) else 0
            self.a, self.b = (r >> 8) & 0xFF, r & 0xFF
            self.nz16(r)
            return
        if op == CpuOp.INX:
            self.x = (self.x + 1) & 0xFFFF
            self.Z = 1 if self.x == 0 else 0
            return
        if op == CpuOp.DEX:
            self.x = (self.x - 1) & 0xFFFF
            self.Z = 1 if self.x == 0 else 0
            return
        if op == CpuOp.UNDOC1:   # undocumented 6803: X += RM(SP+1)
            self.x = (self.x + self.rd((self.sp + 1) & 0xFFFF)) & 0xFFFF
            self.nz16(self.x)
            return
        if op == CpuOp.XGDX:
            d = (a << 8) | b
            self.a, self.b = (self.x >> 8) & 0xFF, self.x & 0xFF
            self.x = d
            return
        if op == CpuOp.TAB:
            self.b = a; self.nz8(self.b); self.V = 0; return
        if op == CpuOp.TBA:
            self.a = b; self.nz8(self.a); self.V = 0; return
        if op == CpuOp.ABA:
            t = a + b
            self.C = 1 if t > 0xFF else 0
            self.a = t & 0xFF; self.nz8(self.a); return
        if op == CpuOp.SBA:
            r = (a - b) & 0xFF
            self.C = 1 if a < b else 0
            self.a = r; self.nz8(r); return
        if op == CpuOp.CBA:
            r = (a - b) & 0xFF
            self.C = 1 if a < b else 0
            self.nz8(r); return
        if op == CpuOp.TSX:      self.x = (self.sp + 1) & 0xFFFF; return
        if op == CpuOp.INS:      self.sp = (self.sp + 1) & 0xFFFF; return
        if op == CpuOp.PULA:     self.a = self.pop(); return
        if op == CpuOp.PULB:     self.b = self.pop(); return
        if op == CpuOp.DES:      self.sp = (self.sp + 1) & 0xFFFF; return
        if op == CpuOp.TXS:      self.sp = (self.x - 1) & 0xFFFF; return
        if op == CpuOp.PSHA:     self.push(self.a); return
        if op == CpuOp.PSHB:     self.push(self.b); return
        if op == CpuOp.PULX:     self.x = self.popw(); return
        if op == CpuOp.RTS:      self.pc = self.popw(); return
        if op == CpuOp.ABX:      self.x = (self.x + b) & 0xFFFF; return
        if op == CpuOp.RTI:      self.pc = self.popw(); return
        if op == CpuOp.PSHX:     self.pushw(self.x); return
        if op == CpuOp.MUL:
            r = a * b
            self.a = (r >> 8) & 0xFF
            self.b = r & 0xFF
            self.C = 1 if r & 0x80 else 0
            return
        if op in (CpuOp.WAI, CpuOp.SWI):
            return
        # accumulator unary 0x4x / 0x5x
        accA = op < 0x50
        sub = op & 0x0F
        if accA and sub in (0x0, 0x3, 0x4, 0x6, 0x7, 0x8, 0x9, 0xA, 0xC, 0xD):
            v = a
        elif (not accA) and sub in (0x0, 0x3, 0x4, 0x6, 0x7, 0x8, 0x9, 0xA, 0xC, 0xD):
            v = b
        elif op == CpuOp.CLRA:
            self.a = 0; self.N = self.V = self.C = 0; self.Z = 1; return
        elif op == CpuOp.CLRB:
            self.b = 0; self.N = self.V = self.C = 0; self.Z = 1; return
        else:
            v = None
        if v is not None:
            if sub == 0x0:
                r = (-v) & 0xFF
                self.C = 1 if v else 0
                self.V = 1 if v == 0x80 else 0
            elif sub == 0x3:
                r = v ^ 0xFF; self.V = 0; self.C = 1
            elif sub == 0x4:
                self.C = v & 1; r = v >> 1; self.N = 0
                self.Z = 1 if r == 0 else 0; self.V = self.N ^ self.C
                if accA: self.a = r
                else: self.b = r
                return
            elif sub == 0x6:
                c = self.C; self.C = v & 1
                r = (v >> 1) | (c << 7)
            elif sub == 0x7:
                self.C = v & 1
                r = (v >> 1) | (v & 0x80)
            elif sub == 0x8:
                self.C = 1 if v & 0x80 else 0
                r = (v << 1) & 0xFF
            elif sub == 0x9:
                c = self.C; self.C = 1 if v & 0x80 else 0
                r = ((v << 1) & 0xFF) | c
            elif sub == 0xA:
                r = (v - 1) & 0xFF
                self.V = 1 if r == 0x7F else 0
            elif sub == 0xC:
                r = (v + 1) & 0xFF
                self.V = 1 if r == 0x80 else 0
            elif sub == 0xD:
                r = v; self.V = 0; self.C = 0
            if accA: self.a = r
            else: self.b = r
            self.nz8(r)
            return
        raise RuntimeError('unhandled opcode %02X at %04X' % (op, pc))

    def step16(self, op, hi, lo, pc):
        """16-bit ops: LDD/STD/LDX/STX/ADDD/SUBD/CPX."""
        if lo == 0xC:
            # CPX / LDD / STD / LDX / STX table
            if op == CpuOp.CPX_IMM:
                v = self.imm16()
                r = (self.x - v) & 0xFFFF
                self.C = 1 if self.x < v else 0
                self.V = 1 if ((self.x ^ v) & (self.x ^ r) & 0x8000) else 0
                self.nz16(r); return
            if op == CpuOp.LDD_IMM:
                v = self.imm16(); self.a = (v >> 8) & 0xFF; self.b = v & 0xFF
                self.nz16(v); self.V = 0; return
            if op == CpuOp.LDD_DIR:
                v = self.rdw(self.dir()); self.a = (v >> 8) & 0xFF; self.b = v & 0xFF
                self.nz16(v); self.V = 0; return
            if op == CpuOp.LDD_IDX:
                v = self.rdw(self.idx()); self.a = (v >> 8) & 0xFF; self.b = v & 0xFF
                self.nz16(v); self.V = 0; return
            if op == CpuOp.LDD_EXT:
                v = self.rdw(self.ext()); self.a = (v >> 8) & 0xFF; self.b = v & 0xFF
                self.nz16(v); self.V = 0; return
            if op == CpuOp.CPX_DIR:
                v = self.rdw(self.dir())
                r = (self.x - v) & 0xFFFF
                self.C = 1 if self.x < v else 0
                self.V = 1 if ((self.x ^ v) & (self.x ^ r) & 0x8000) else 0
                self.nz16(r); return
            if op == CpuOp.CPX_IDX:
                v = self.rdw(self.idx())
                r = (self.x - v) & 0xFFFF
                self.C = 1 if self.x < v else 0
                self.V = 1 if ((self.x ^ v) & (self.x ^ r) & 0x8000) else 0
                self.nz16(r); return
            if op == CpuOp.CPX_EXT:
                v = self.rdw(self.ext())
                r = (self.x - v) & 0xFFFF
                self.C = 1 if self.x < v else 0
                self.V = 1 if ((self.x ^ v) & (self.x ^ r) & 0x8000) else 0
                self.nz16(r); return
        if lo == 0x3:
            if op == CpuOp.ADDD_IMM:
                v = self.imm16()
            elif op == CpuOp.ADDD_DIR:
                v = self.rdw(self.dir())
            elif op == CpuOp.ADDD_IDX:
                v = self.rdw(self.idx())
            elif op == CpuOp.ADDD_EXT:
                v = self.rdw(self.ext())
            elif op == CpuOp.SUBD_IMM:
                v = self.imm16()
            elif op == CpuOp.SUBD_DIR:
                v = self.rdw(self.dir())
            elif op == CpuOp.SUBD_IDX:
                v = self.rdw(self.idx())
            else:
                v = self.rdw(self.ext())
            if op in (CpuOp.ADDD_IMM, CpuOp.ADDD_DIR, CpuOp.ADDD_IDX,
                      CpuOp.ADDD_EXT):
                sa = (self.a << 8) | self.b
                r16 = sa + v
                self.C = 1 if r16 > 0xFFFF else 0
                r = r16 & 0xFFFF
                self.V = 1 if (~(sa ^ v) & (sa ^ r) & 0x8000) else 0
                self.a, self.b = (r >> 8) & 0xFF, r & 0xFF
                self.nz16(r); return
            else:      # SUBD
                sa = (self.a << 8) | self.b
                r = (sa - v) & 0xFFFF
                self.C = 1 if sa < v else 0
                self.V = 1 if ((sa ^ v) & (sa ^ r) & 0x8000) else 0
                self.a, self.b = (r >> 8) & 0xFF, r & 0xFF
                self.nz16(r); return
        if lo == 0xE:
            if op == CpuOp.LDX_IMM:
                self.x = self.imm16()
            elif op == CpuOp.LDX_DIR:
                self.x = self.rdw(self.dir())
            elif op == CpuOp.LDX_IDX:
                self.x = self.rdw(self.idx())
            else:
                self.x = self.rdw(self.ext())
            self.nz16(self.x); self.V = 0; return
        if lo == 0xD:
            v = (self.a << 8) | self.b
            if op == CpuOp.STD_DIR:
                self.wrw(self.dir(), v)
            elif op == CpuOp.STD_IDX:
                self.wrw(self.idx(), v)
            else:
                self.wrw(self.ext(), v)
            self.nz16(v); self.V = 0; return
        if lo == 0xF:
            if op == CpuOp.STX_IMM:              # STX immediate form
                ea = self.idx()
                self.wrw(ea, self.x)
                self.nz16(self.x); self.V = 0; return
            if op == CpuOp.STS_DIR:              # STS dir
                self.wr(self.dir(), self.sp & 0xFF)
                self.nz16(self.sp); self.V = 0; return
            if op == CpuOp.STX_DIR:
                ea = self.dir()
            elif op == CpuOp.STX_IDX:
                ea = self.idx()
            elif op == CpuOp.STX_EXT:
                ea = self.ext()
            else:
                raise RuntimeError('bad 0xF op %02X' % op)
            self.wrw(ea, self.x)
            self.nz16(self.x); self.V = 0; return
        raise RuntimeError('step16 %02X' % op)


def vm_run(rec_cpu, block, block_base=0x4ED6, unit_base=0x0800, trace=False):
    cpu = CPU()
    cpu.sp = 0x510C
    for i, v in enumerate(block):
        cpu.ram[block_base + i] = v
    off = cpu.rdw(rec_cpu + 4)
    vp = (block_base + off) & 0xFFFF
    cpu.ram[0x4F08] = (rec_cpu >> 8) & 0xFF
    cpu.ram[0x4F09] = rec_cpu & 0xFF
    cpu.ram[0x4F06] = (vp >> 8) & 0xFF
    cpu.ram[0x4F07] = vp & 0xFF
    cpu.ram[0xEE] = (unit_base >> 8) & 0xFF
    cpu.ram[0xEF] = unit_base & 0xFF
    fc = rec_cpu + 8
    cpu.ram[0xFC] = (fc >> 8) & 0xFF
    cpu.ram[0xFD] = fc & 0xFF
    sp0 = cpu.sp
    while True:
        cpu.ram[0xFE] = cpu.ram[0x4F06]
        cpu.ram[0xFF] = cpu.ram[0x4F07]
        fcp = cpu.rdw(0xFC)
        op = cpu.rd(fcp)
        idx = op & PARAM_OP_MASK
        nxt = (fcp + 1) & 0xFFFF
        cpu.ram[0xFC] = (nxt >> 8) & 0xFF
        cpu.ram[0xFD] = nxt & 0xFF
        cpu.ram[0x503B] = op
        if idx == ParamOp.END or idx > ParamOp.LUTBASE:
            break
        hp = 0x319D + 2 * idx
        handler = (UC[BANK9 + (hp - 0x2000)] << 8) | UC[BANK9 + (hp - 0x2000) + 1]
        cpu.pc = handler
        cpu.pushw(0x0000)
        while cpu.pc != 0x0000:
            cpu.step()
        # Native tail-call/action-list handlers discard the synthetic return
        # word (INS INS at 0x3239/0x3241/0x3787).  Their eventual RTS ends the
        # script and leaves SP raised; $FC then belongs to the action list and
        # must not be dispatched as another script opcode.
        if cpu.sp != sp0:
            break
        if trace:
            print('  %-7s op %02X @%04X handler %04X -> %s' %
                  (param_mnemonic(op), op, fcp, handler,
                   ['%02X:%06X' % (g, (x << 16) | (y << 8) | z)
                    for (g, x, y, z) in cpu.gpr_writes]))
    return [(g, (x << 16) | (y << 8) | z) for (g, x, y, z) in cpu.gpr_writes]


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--program", metavar="SPEC",
                    help="program slot, name, slug or normalised spelling")
    ap.add_argument("--preset", metavar="SPEC",
                    help="ROM preset name or offset (requires --program)")
    ap.add_argument("--record", type=lambda s: int(s, 0), metavar="ADDR",
                    help="single parameter-record CPU address (requires --block)")
    ap.add_argument("--block", metavar="HEX",
                    help="34-byte parameter block as hex")
    ap.add_argument("--records", action="store_true",
                    help="print one 'param N rec XXXX: ...' line per record")
    ap.add_argument("--list-programs", action="store_true",
                    help="list the 62 program slots and names")
    ap.add_argument("--list-presets", action="store_true",
                    help="list the ROM presets and their unit algorithms")
    ap.add_argument("--trace", action="store_true",
                    help="print each opcode and the cumulative GPR writes")
    args = ap.parse_args(argv)

    if args.list_programs:
        for slot, name in enumerate(DP.program_names(OS)):
            print(f"{slot:2d}  {name}")
        return 0
    if args.list_presets:
        DP.list_presets(DP.scan_presets(UC), OS, None)
        return 0

    def block_arg() -> bytes:
        if not args.block:
            ap.error("--block is required (68 hex digits)")
        try:
            blk = bytes.fromhex(args.block.replace(" ", ""))
        except ValueError:
            ap.error("--block must be hexadecimal")
        if len(blk) != 34:
            ap.error("--block must be 34 bytes (68 hex digits)")
        return blk

    if args.record is not None:
        if args.program is not None or args.preset is not None:
            ap.error("--record cannot be combined with --program/--preset")
        blk = block_arg()
        for (g, v) in vm_run(args.record, blk, trace=args.trace):
            print(f"GPR {g:02X} = {v:06X}  ({v / 8388608:+.5f})")
        return 0

    if args.program is None:
        ap.error("--program, --record, --list-programs or --list-presets "
                 "is required")
    if not args.records:
        ap.error("--program requires --records")
    if (args.preset is None) == (args.block is None):
        ap.error("use exactly one of --preset or --block with --program")

    try:
        slot = resolve_program(args.program)
        blk = preset_block(slot, args.preset) if args.preset else block_arg()
        expanded = expand_program(slot, blk, trace=args.trace)
    except ValueError as exc:
        ap.error(str(exc))

    for index, rec, writes in expanded:
        body = " ".join(f"{g:02X}={v:06X}" for g, v in writes) or "(none)"
        print(f"param {index:2d} rec {rec:04X}: {body}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
