"""Exact fixed-point Python evaluator for the compiled machine IR.

This is a direct, architecture-independent model of ``dp4/ref/es5510.c`` plus
the shared front-end quantisation.  It is used as an oracle for the named C IR:
for the validation records its WAV bytes must equal ``dp4_render`` byte-for-byte.
"""
from __future__ import annotations

import struct
from typing import Any

from .decode import CompilerError, expand_preset, load_program, preset_block
from ..model.ir import ProgramInput

MASK24 = 0xFFFFFF
MASK48 = 0xFFFFFFFFFFFF
FLAG_N, FLAG_C, FLAG_V, FLAG_LT, FLAG_Z = 0x80, 0x40, 0x20, 0x10, 0x08
FLAG_MASK = FLAG_N | FLAG_C | FLAG_V | FLAG_LT | FLAG_Z
FLAG_NOT = 0x04
SAMPLE_RATE = 35700
RAM_READ, RAM_WRITE, RAM_DUMP = 0, 1, 2
SER_FIRST, SER_LAST = 0xEA, 0xF1
REG_ZERO = 0xFF


def _f32(value: float) -> float:
    """Round a Python float to IEEE-754 binary32, like a C ``float`` store."""
    return struct.unpack("<f", struct.pack("<f", value))[0]


def _sext24(value: int) -> int:
    value &= MASK24
    return value - 0x1000000 if value & 0x800000 else value


def _sext48(value: int) -> int:
    value &= MASK48
    return value - (1 << 48) if value & (1 << 47) else value


def _count_low_ones(value: int) -> int:
    n = 0
    while value & 1:
        n += 1
        value >>= 1
    return n


def _add_flags(a: int, b: int, flags: int) -> tuple[int, int]:
    a &= MASK24
    b &= MASK24
    asign, bsign = a & 0x800000, b & 0x800000
    result = (a + b) & 0xFFFFFFFF
    rsign = result & 0x800000
    overflow = (asign == bsign) and (asign != rsign)
    carry = bool(result & 0x1000000)
    negative = bool(rsign)
    less = (overflow and not negative) or (not overflow and negative)
    if carry:
        flags |= FLAG_C
    else:
        flags &= ~FLAG_C
    if negative:
        flags |= FLAG_N
    else:
        flags &= ~FLAG_N
    if (result & MASK24) == 0:
        flags |= FLAG_Z
    else:
        flags &= ~FLAG_Z
    if overflow:
        flags |= FLAG_V
    else:
        flags &= ~FLAG_V
    if less:
        flags |= FLAG_LT
    else:
        flags &= ~FLAG_LT
    return result & MASK24, flags


def _sub_flags(a: int, b: int, flags: int) -> tuple[int, int]:
    a &= MASK24
    b &= MASK24
    asign, bsign = a & 0x800000, b & 0x800000
    result = a + ((~b) & MASK24) + 1
    r = result & MASK24
    rsign = r & 0x800000
    overflow = (asign != bsign) and (asign != rsign)
    carry = bool(result & 0x1000000)
    negative = bool(rsign)
    less = (overflow and not negative) or (not overflow and negative)
    if carry:
        flags |= FLAG_C
    else:
        flags &= ~FLAG_C
    if negative:
        flags |= FLAG_N
    else:
        flags &= ~FLAG_N
    if r == 0:
        flags |= FLAG_Z
    else:
        flags &= ~FLAG_Z
    if overflow:
        flags |= FLAG_V
    else:
        flags &= ~FLAG_V
    if less:
        flags |= FLAG_LT
    else:
        flags &= ~FLAG_LT
    return r, flags


def _saturate(value: int, flags: int, negative: bool) -> tuple[int, int]:
    if flags & FLAG_V:
        if negative:
            flags |= FLAG_N
        else:
            flags &= ~FLAG_N
        flags &= ~FLAG_Z
        return (0x800000 if negative else 0x7FFFFF), flags
    return value, flags


def _asl24(value: int, shift: int, flags: int) -> tuple[int, int]:
    src = value & MASK24
    carry = (src >> (24 - shift)) & 1
    shifted = _sext24(src) << shift
    overflow = shifted > 0x7FFFFF or shifted < -0x800000
    if overflow:
        result = 0x800000 if shifted < 0 else 0x7FFFFF
    else:
        result = shifted & MASK24
    if carry:
        flags |= FLAG_C
    else:
        flags &= ~FLAG_C
    if overflow:
        flags |= FLAG_V
    else:
        flags &= ~FLAG_V
    if result & 0x800000:
        flags |= FLAG_N
    else:
        flags &= ~FLAG_N
    if result == 0:
        flags |= FLAG_Z
    else:
        flags &= ~FLAG_Z
    return result, flags


def _alu(op: int, a: int, b: int, flags: int) -> tuple[int, int]:
    a &= MASK24
    b &= MASK24
    if op == 0x00:
        value, flags = _add_flags(a, b, flags)
        return _saturate(value, flags, bool(a & 0x800000))
    if op == 0x01:
        value, flags = _sub_flags(a, b, flags)
        return _saturate(value, flags, bool(a & 0x800000))
    if op == 0x02:
        return _add_flags(a, b, flags)
    if op == 0x03:
        return _sub_flags(a, b, flags)
    if op == 0x04:
        _, flags = _sub_flags(a, b, flags)
        return a, flags
    if op == 0x05:
        value = a & b
    elif op == 0x06:
        value = a | b
    elif op == 0x07:
        value = a ^ b
    else:
        value = None
    if value is not None:
        if value & 0x800000:
            flags |= FLAG_N
        else:
            flags &= ~FLAG_N
        if value == 0:
            flags |= FLAG_Z
        else:
            flags &= ~FLAG_Z
        return value, flags
    if op == 0x08:
        neg = bool(b & 0x800000)
        flags &= ~FLAG_N
        if neg:
            flags |= FLAG_C
        else:
            flags &= ~FLAG_C
        value = (MASK24 ^ b) if neg else b
        if value == 0:
            flags |= FLAG_Z
        else:
            flags &= ~FLAG_Z
        return value, flags
    if op == 0x09:
        return b, flags
    if op == 0x0A:
        return _asl24(b, 2, flags)
    if op == 0x0B:
        return _asl24(b, 8, flags)
    if op == 0x0C:
        flags &= ~FLAG_N
        if b & 0x800000:
            flags |= FLAG_C
        else:
            flags &= ~FLAG_C
        return (b << 15) & 0x7FFFFF, flags
    if op == 0x0D:
        return _sub_flags(0x7FFFFF, b, flags)
    if op == 0x0E:
        if b & 0x800000:
            flags |= FLAG_N
        else:
            flags &= ~FLAG_N
        if b & 1:
            flags |= FLAG_C
        else:
            flags &= ~FLAG_C
        return (b >> 1) | (b & 0x800000), flags
    return 0, flags


class _DSP:
    """Bit-exact ES5510 model driven by a decoded :class:`ProgramInput`."""

    def __init__(self, program: ProgramInput, writes: list[tuple[int, int]]):
        self.program = program
        self.gpr = [0] * 192
        self.dram = [0] * 65536
        if program.dram_init:
            dest = int(program.dram_dest)
            self.dram[dest:dest + len(program.dram_init)] = [
                int(w) for w in program.dram_init
            ]
        self.ser = [0] * 8
        self.machl = 0
        self.mac_overflow = False
        mem = program.memory
        self.memsiz = int(mem["memsiz"]) & MASK24
        self.memmask = int(mem["memmask"]) & MASK24
        self.memshift = int(mem["memshift"])
        self.memincrement = int(mem["memincrement"])
        self.dlength = int(mem["dlength"]) & MASK24
        self.abase = int(mem["abase"]) & MASK24
        self.bbase = int(mem["bbase"]) & MASK24
        self.dbase = int(mem["dbase"]) & MASK24
        self.sigreg = int(mem["sigreg"]) & MASK24
        self.mulshift = int(mem["mulshift"])
        self.ccr = int(mem["ccr"]) & 0xFF
        self.cmr = int(mem["cmr"]) & 0xFF
        self.dil = 0
        self.dol = [0, 0]
        self.dol_count = 0
        self.dol_last = 0
        self.alu = dict(a_reg=0, b_reg=0, opcode=0, src=1, dst=1,
                        a_value=0, b_value=0, result=0,
                        write=False, update=False)
        self.mul = dict(c_reg=0, d_reg=0, src=1, dst=1,
                        c_value=0, d_value=0, product=0, result=0,
                        accumulate=False, write=False)
        self.ram = dict(cycle=RAM_READ, io=0, kind=0, address=0)
        self.ram_p = dict(self.ram)
        self.ram_pp = dict(self.ram)
        self.pc = 0
        self.halted = False
        self.insns = [[int(x) & 0xFF for x in ins.raw]
                      for ins in program.instructions]
        for reg, value in writes:
            self.write_reg(reg, value)

    def read_reg(self, reg: int) -> int:
        reg &= 0xFF
        if reg < 0xC0:
            return self.gpr[reg]
        if SER_FIRST <= reg <= SER_LAST:
            return (self.ser[reg - SER_FIRST] << 8) & MASK24
        if reg == 0xF2:
            if self.mac_overflow:
                return 0 if self.machl < 0 else MASK24
            return self.machl & MASK24
        if reg == 0xF3:
            if self.mac_overflow:
                return 0x800000 if self.machl < 0 else 0x7FFFFF
            return (self.machl >> 24) & MASK24
        if reg == 0xF4:
            return (self.dil << 8) & MASK24
        if reg == 0xF5:
            return self.dlength
        if reg == 0xF6:
            return self.abase
        if reg == 0xF7:
            return self.bbase
        if reg == 0xF8:
            return self.dbase
        if reg == 0xF9:
            return self.sigreg
        if reg == 0xFA:
            return (self.ccr << 16) & MASK24
        if reg == 0xFB:
            return (self.cmr << 16) & MASK24
        if reg == 0xFC:
            return MASK24
        if reg == 0xFD:
            return 0x800000
        if reg == 0xFE:
            return 0x7FFFFF
        return 0

    def write_reg(self, reg: int, value: int) -> None:
        value &= MASK24
        reg &= 0xFF
        if reg < 0xC0:
            self.gpr[reg] = value
            return
        if SER_FIRST <= reg <= SER_LAST:
            self.ser[reg - SER_FIRST] = (value >> 8) & 0xFFFF
            return
        if reg == 0xF2:
            high = self.machl & (MASK24 << 24)
            self.machl = _sext48(high | value)
        elif reg == 0xF3:
            low = self.machl & MASK24
            self.machl = _sext48(low | (value << 24))
            self.mac_overflow = False
        elif reg == 0xF4:
            self.memshift = _count_low_ones(value)
            self.memsiz = MASK24 >> (24 - self.memshift)
            self.memmask = MASK24 & ~self.memsiz
            self.memincrement = 1 << self.memshift
            self.dbase &= self.memmask
        elif reg == 0xF5:
            self.dlength = value
        elif reg == 0xF6:
            self.abase = value
        elif reg == 0xF7:
            self.bbase = value
        elif reg == 0xF8:
            self.dbase = value
        elif reg == 0xF9:
            self.sigreg = value
            self.mulshift = 1 if (value & (1 << 22)) else 2
        elif reg == 0xFA:
            self.ccr = (value >> 16) & FLAG_MASK
        elif reg == 0xFB:
            self.cmr = (value >> 16) & (FLAG_MASK | FLAG_NOT)

    def ram_address(self, kind: int, offset: int) -> int:
        if kind == 0:
            asum = (offset + self.dbase) & 0xFFFFFFFF
            if asum > self.dlength:
                if self.dlength:
                    asum = (asum - self.dlength) % self.dlength
                else:
                    asum = 0
            return (asum & self.memmask) >> self.memshift
        if kind == 1:
            return ((self.abase + offset) & self.memmask) >> self.memshift
        if kind == 2:
            return ((self.bbase + offset) & self.memmask) >> self.memshift
        return offset & 0x00FFFFF0

    def dol_push(self, value: int) -> None:
        word = (_sext24(value) >> 8) & 0xFFFF
        self.dol_last = word
        if self.dol_count >= 2:
            self.dol[0] = self.dol[1]
            self.dol[1] = word
        else:
            self.dol[self.dol_count] = word
            self.dol_count += 1

    def execute_one(self) -> None:
        cur = self.insns[self.pc]
        d, c, b, a, hi, lo = cur
        op, sel, rc = (hi >> 4) & 0xF, hi & 0xF, (lo >> 3) & 7
        from .decode import _paths
        alu_src, alu_dst, mac_src, mac_dst = _paths(sel)

        self.ram_pp = dict(self.ram_p)
        self.ram_p = dict(self.ram)
        if self.ram_pp["cycle"] != RAM_WRITE:
            self.dil = (0 if self.ram_pp["io"]
                        else self.dram[self.ram_pp["address"] & 0xFFFF])
        self.ram = dict(
            cycle=rc >> 2 if False else (0, 1, 0, 1, 0, 2, 0, 1)[rc],
            io=(0, 0, 0, 0, 0, 0, 1, 1)[rc],
            kind=(0, 0, 1, 1, 2, 0, 3, 3)[rc],
            address=self.ram_address(
                (0, 0, 1, 1, 2, 0, 3, 3)[rc], self.gpr[self.pc]),
        )

        skippable = bool(lo & 0x80)

        if self.mul["write"]:
            product = _sext24(self.mul["c_value"]) * _sext24(self.mul["d_value"])
            product <<= self.mulshift
            result = product + (self.machl if self.mul["accumulate"] else 0)
            self.mac_overflow = result < -(1 << 47) or result >= (1 << 47)
            self.machl = result
            # Spec 3.4: an overflowed accumulator saturates on output on
            # the Z bus (C register/DOL) just like an ALU read of MACH/MACL.
            if self.mac_overflow:
                mach = 0x800000 if result < 0 else 0x7FFFFF
            else:
                mach = (result >> 24) & MASK24
            if self.mul["dst"] & 1 and self.mul["c_reg"] != REG_ZERO:
                self.write_reg(self.mul["c_reg"], mach)
            if self.mul["dst"] & 2:
                self.dol_push(mach)

        self.mul = dict(
            c_reg=c, d_reg=d, src=mac_src, dst=mac_dst,
            accumulate=bool(lo & 0x40), write=False,
            c_value=(self.read_reg(c) if mac_src == 1
                     else (self.dil << 8) & MASK24),
            d_value=self.read_reg(d), product=0, result=0,
        )

        if self.alu["write"]:
            flags = self.ccr
            result, flags = _alu(self.alu["opcode"],
                                 self.alu["a_value"], self.alu["b_value"],
                                 flags)
            self.alu["result"] = result
            if self.alu["opcode"] != 0x04:
                if alu_dst_prev := self.alu["dst"]:
                    if alu_dst_prev & 1:
                        self.write_reg(self.alu["a_reg"], result)
                    if alu_dst_prev & 2:
                        self.dol_push(result)
            if self.alu["update"]:
                self.ccr = flags & 0xFF

        # ES5510 spec §3.3.3: CCR/CMR written by instruction N-1 are active
        # for the conditional execution of instruction N.  Evaluated after
        # the previous ALU (and its CCR/CMR write) retires; the multiplier N
        # operands above were already fetched before that retire.
        cond = (self.ccr & self.cmr & FLAG_MASK) != 0
        if self.cmr & FLAG_NOT:
            cond = not cond
        skip = bool(cond) if skippable else False
        self.mul["write"] = not skip

        self.alu = dict(
            a_reg=a, b_reg=b, opcode=op, src=alu_src, dst=alu_dst,
            a_value=0, b_value=0, result=0,
            write=(not skip) or op == 0x04,
            update=(not skippable) or op == 0x04,
        )
        if op == 0x0F:
            self.dbase = (self.dbase - self.memincrement) & 0xFFFFFFFF
            if self.dbase >= (1 << 31):
                self.dbase = self.dlength
            self.dol_count = 0
            self.dol_last = 0
            self.halted = True
        else:
            if op <= 0x7:
                self.alu["a_value"] = (self.read_reg(a) if alu_src == 1
                                       else (self.dil << 8) & MASK24)
                self.alu["b_value"] = self.read_reg(b)
            else:
                self.alu["b_value"] = (self.read_reg(b) if alu_src == 1
                                       else (self.dil << 8) & MASK24)

        if self.ram_p["cycle"] != RAM_READ:
            if self.dol_count > 0:
                data = self.dol[0]
                self.dol[0] = self.dol[1]
                self.dol_count -= 1
            else:
                data = self.dol_last
            if self.ram_p["cycle"] == RAM_WRITE and not self.ram_p["io"]:
                self.dram[self.ram_p["address"] & 0xFFFF] = data

        self.pc = (self.pc + 1) % 160

    def run_sample(self) -> None:
        self.halted = False
        self.pc = 0
        steps = 0
        while not self.halted and steps < 512:
            self.execute_one()
            steps += 1
        self.pc = 0
        self.halted = False

    def write_port(self, reg: int, sample: int) -> None:
        if reg:
            self.write_reg(reg, (sample << 8) & MASK24)

    def read_port(self, reg: int) -> int:
        if not reg:
            return 0
        # engine.c casts the shifted register word to int16_t, not uint16_t.
        word = (self.read_reg(reg) >> 8) & 0xFFFF
        return word - 0x10000 if word & 0x8000 else word


def _source_frame(source: str, index: int, rng: int) -> tuple[float, float, int]:
    if source == "imp":
        return (0.5 if index == 0 else 0.0,
                0.5 if index == 0 else 0.0, rng)
    if source == "dc":
        return (0.1, 0.1, rng)
    rng = (rng * 1103515245 + 12345) & 0xFFFFFFFF
    left = ((rng >> 8) % 20000) / 32768.0
    rng = (rng * 1103515245 + 12345) & 0xFFFFFFFF
    right = ((rng >> 8) % 20000) / 32768.0
    return left, right, rng


def _quantise_input(value: float) -> int:
    value = _f32(value)
    if value > 1.0:
        value = 1.0
    elif value < -1.0:
        value = -1.0
    return int(_f32(value * 32767.0))


def _quantise_output(value: int) -> int:
    wet = _f32(value / 32768.0)
    if wet > 1.0:
        wet = 1.0
    elif wet < -1.0:
        wet = -1.0
    return int(_f32(wet * 32767.0))


def _wav(frames: list[tuple[int, int]], rate: int = SAMPLE_RATE) -> bytes:
    data = bytearray()
    for left, right in frames:
        data += struct.pack("<HH", left & 0xFFFF, right & 0xFFFF)
    head = bytearray()
    head += b"RIFF" + struct.pack("<I", 36 + len(data))
    head += b"WAVE"
    head += b"fmt " + struct.pack("<IHHIIHH", 16, 1, 2, rate, rate * 4, 4, 16)
    head += b"data" + struct.pack("<I", len(data))
    return bytes(head + data)


def evaluate_program(program: int, samples: int, source: str = "imp",
                     preset: str = "factory", state: str = "preset") -> bytes:
    """Render ``samples`` frames through the exact integer datapath.

    The return value is a complete 16-bit stereo WAV image, byte-for-byte
    compatible with ``dp4_render`` for the same arguments.
    """
    if samples < 0:
        raise CompilerError("sample count must not be negative")
    if source not in ("imp", "dc", "random"):
        raise CompilerError("unknown source %r (use imp, dc, random)" % source)
    if state not in ("preset", "record"):
        raise CompilerError("unknown state %r (use preset or record)" % state)
    prog = load_program(program)
    writes = list(prog.writes)
    if state == "preset":
        block = preset_block(program, preset)
        if block[0] != program:
            raise CompilerError("preset block is for program %d, not %d"
                                % (block[0], program))
        writes.extend(expand_preset(program, block))
    dsp = _DSP(prog, writes)
    ports = prog.ports
    in_l, in_r = int(ports.get("in_l") or 0), int(ports.get("in_r") or 0)
    out_l, out_r = int(ports.get("out_l") or 0), int(ports.get("out_r") or 0)
    frames: list[tuple[int, int]] = []
    rng = 123456789
    for index in range(samples):
        fl, fr, rng = _source_frame(source, index, rng)
        il, ir = _quantise_input(fl), _quantise_input(fr)
        dsp.write_port(in_l, il)
        if in_r:
            dsp.write_port(in_r, ir)
        else:
            dsp.write_port(in_l, il)
        dsp.run_sample()
        ol = dsp.read_port(out_l) if out_l else _sext24(dsp.ser[0] << 8) >> 8
        if out_r:
            orr = dsp.read_port(out_r)
        elif out_l:
            orr = ol
        else:
            orr = 0
        frames.append((_quantise_output(ol), _quantise_output(orr)))
    return _wav(frames)
