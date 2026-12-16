#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# ES5510 / Ensoniq ESP 48-bit microinstruction disassembler.
#
# Field decode and rendering follow the ES5510 Rev 2.4 specification and the
# V1.15 firmware records. If another implementation disagrees, the
# specification wins and the deviation should be documented in
# dp4/research/ESP_SPEC_NOTES.md.
#
# Instruction word (48 bits, low 3 bits always zero):
#
#   byte 0 : D   24-bit operand register (multiplier)
#   byte 1 : C   24-bit operand register (multiplier)
#   byte 2 : B   24-bit operand register (ALU source)
#   byte 3 : A   24-bit operand register (ALU destination)
#   byte 4 : ALU opcode (hi nibble) | operand-select (lo nibble)
#   byte 5 : skip (bit7) | MAC accumulate (bit6) | RAM control (bits 5..3)
# -----------------------------------------------------------------------------
from __future__ import annotations

PATH_REG = 1
PATH_DELAY = 2
PATH_BOTH = PATH_REG | PATH_DELAY

# (alu_src, alu_dst, mac_src, mac_dst)
OPERAND_SELECT = [
    (PATH_REG,   PATH_REG,   PATH_REG,   PATH_REG),
    (PATH_REG,   PATH_REG,   PATH_REG,   PATH_DELAY),
    (PATH_REG,   PATH_REG,   PATH_REG,   PATH_BOTH),
    (PATH_REG,   PATH_REG,   PATH_DELAY, PATH_REG),
    (PATH_REG,   PATH_REG,   PATH_DELAY, PATH_BOTH),
    (PATH_REG,   PATH_DELAY, PATH_REG,   PATH_REG),
    (PATH_REG,   PATH_DELAY, PATH_DELAY, PATH_REG),
    (PATH_REG,   PATH_BOTH,  PATH_REG,   PATH_REG),
    (PATH_REG,   PATH_BOTH,  PATH_DELAY, PATH_REG),
    (PATH_DELAY, PATH_REG,   PATH_REG,   PATH_REG),
    (PATH_DELAY, PATH_REG,   PATH_REG,   PATH_DELAY),
    (PATH_DELAY, PATH_REG,   PATH_REG,   PATH_BOTH),
    (PATH_DELAY, PATH_REG,   PATH_DELAY, PATH_REG),
    (PATH_DELAY, PATH_REG,   PATH_DELAY, PATH_BOTH),
    (PATH_DELAY, PATH_BOTH,  PATH_REG,   PATH_REG),
    (PATH_DELAY, PATH_BOTH,  PATH_DELAY, PATH_REG),
]

ALU_NAME = ["ADD", "SUB", "ADDU", "SUBU", "CMP", "AND", "OR", "XOR",
            "ABS", "MOV", "ASL2", "ASL8", "LS15", "DIFF", "ASR", "END"]
ALU_OPERANDS = [2, 2, 2, 2, 2, 2, 2, 2, 1, 1, 1, 1, 1, 1, 1, 0]
ALU_OP_CMP = 0x4
ALU_OP_MOV = 0x9
REG_ZERO = 0xFF

SPECIAL_REG_NAME = [
    "SER0R", "SER0L", "SER1R", "SER1L", "SER2R", "SER2L", "SER3R", "SER3L",
    "MACL", "MAC", "DIL/MEMSIZ", "DLENGTH", "ABASE", "BBASE", "DBASE",
    "SIGREG", "CCR", "CMR", "MINUS1", "MIN", "MAX", "ZERO",
]

RAM_CONTROL_NAME = [
    "RD dd[]", "WR dd[]", "RD ta[]", "WR ta[]",
    "RD tb[]", "RD dd (dump)", "RD io[]", "WR io[]",
]
RAM_CONTROL_FORMAT = [
    "RD dd[$%04x]", "WR dd[$%04x]", "RD ta[$%04x]", "WR ta[$%04x]",
    "RD tb[$%04x]", "RD dd (dump)", "RD io[$%04x]", "WR io[$%04x]",
]


def reg_name(reg: int, destination: bool) -> str:
    if reg == 0xCC:
        return "DACL"
    if reg == 0xCD:
        return "DACR"
    if reg == 0xE8:
        return "PWDACR"
    if reg == 0xE9:
        return "PWDACL"
    if reg < 0xEA:
        return "r%02x" % reg
    if reg == 0xF4:
        return "MEMSIZ" if destination else "DIL"
    return SPECIAL_REG_NAME[reg - 0xEA]


def memory_path_name(ram_control: int) -> str:
    if ram_control in (2, 3):
        return "Table A"
    if ram_control == 4:
        return "Table B"
    if ram_control in (6, 7):
        return "I/O"
    return "Delay"


def path_has_output(path: int) -> bool:
    return path != 0


def _dest(reg: int, path: int, memory_name: str) -> str:
    zero_is_placeholder = (reg == REG_ZERO) and (path & PATH_DELAY)
    write_reg = bool(path & PATH_REG) and not zero_is_placeholder
    out = []
    if write_reg:
        out.append(reg_name(reg, True))
    if write_reg and (path & PATH_DELAY):
        out.append(", ")
    if path & PATH_DELAY:
        out.append(memory_name)
    return "".join(out)


def _alu(opcode: int, a_reg: int, b_reg: int, select, memory_name: str) -> str:
    operands = ALU_OPERANDS[opcode]
    if operands == 0:
        return ALU_NAME[opcode]

    alu_src, alu_dst, _mac_src, _mac_dst = select

    if (opcode == ALU_OP_MOV and alu_src == PATH_REG and alu_dst == PATH_REG
            and a_reg == REG_ZERO and b_reg == REG_ZERO):
        return "NOP"

    src_b = reg_name(b_reg, False)
    src_a = reg_name(a_reg, False) if alu_src == PATH_REG else memory_name

    if operands == 2:
        out = "%s %s, %s" % (ALU_NAME[opcode], src_b, src_a)
        if (opcode != ALU_OP_CMP
                and (alu_src != PATH_REG or alu_dst != PATH_REG)
                and path_has_output(alu_dst)):
            out += " > " + _dest(a_reg, alu_dst, memory_name)
        return out

    # one operand
    src_b = reg_name(b_reg, False) if alu_src == PATH_REG else memory_name
    out = "%s %s" % (ALU_NAME[opcode], src_b)
    redundant = (alu_src == PATH_REG and alu_dst == PATH_REG and a_reg == b_reg)
    if not redundant and path_has_output(alu_dst):
        out += " > " + _dest(a_reg, alu_dst, memory_name)
    return out


def _mac(accumulate: bool, c_reg: int, d_reg: int, select, memory_name: str) -> str:
    _alu_src, _alu_dst, mac_src, mac_dst = select
    out = "%s %s %s" % (reg_name(d_reg, False), "X+" if accumulate else "X",
                        reg_name(c_reg, False) if mac_src == PATH_REG else memory_name)
    if mac_dst != PATH_REG or c_reg == REG_ZERO:
        out += " > "
        if (mac_dst & PATH_REG) and c_reg == REG_ZERO:
            out += "MAC"
        elif mac_dst & PATH_REG:
            out += reg_name(c_reg, True)
        if mac_dst == PATH_BOTH:
            out += ", "
        if mac_dst & PATH_DELAY:
            out += memory_name
    return out


def _mac_visible(accumulate: bool, c_reg: int, d_reg: int, select) -> bool:
    _alu_src, _alu_dst, _mac_src, mac_dst = select
    return not (accumulate and c_reg == REG_ZERO and d_reg == REG_ZERO
                and mac_dst == PATH_REG)


def _ram_visible(ram_control: int, select) -> bool:
    alu_src, alu_dst, mac_src, mac_dst = select
    return (ram_control != 0
            or bool(alu_src & PATH_DELAY) or bool(alu_dst & PATH_DELAY)
            or bool(mac_src & PATH_DELAY) or bool(mac_dst & PATH_DELAY))


def _ram_control(ram_control: int, have_gpr: bool, gpr: int) -> str:
    if not have_gpr:
        return RAM_CONTROL_NAME[ram_control]
    if ram_control == 5:
        return RAM_CONTROL_FORMAT[ram_control]
    return RAM_CONTROL_FORMAT[ram_control] % ((gpr >> 8) & 0xFFFF)


def decode(word: bytes):
    """Decode a 6-byte instruction into its fields."""
    d, c, b, a, ctrl_hi, ctrl_lo = word
    return dict(
        d=d, c=c, b=b, a=a,
        alu=(ctrl_hi >> 4) & 0xF,
        sel=ctrl_hi & 0xF,
        skip=bool(ctrl_lo & 0x80),
        mac=bool(ctrl_lo & 0x40),
        ram=(ctrl_lo >> 3) & 0x7,
        raw=word.hex(" "),
    )


def disassemble(word: bytes, gpr: int | None = None) -> str:
    """Render one 6-byte ES5510 instruction from its decoded fields."""
    f = decode(word)
    select = OPERAND_SELECT[f["sel"]]
    memory_name = memory_path_name(f["ram"])
    have_gpr = gpr is not None

    out = ""
    if f["skip"]:
        out += "*"
    out += _alu(f["alu"], f["a"], f["b"], select, memory_name)
    if _mac_visible(f["mac"], f["c"], f["d"], select):
        out += "; " + _mac(f["mac"], f["c"], f["d"], select, memory_name)
    if _ram_visible(f["ram"], select):
        out += "; " + _ram_control(f["ram"], have_gpr, gpr or 0)
    return out


def is_end(word: bytes) -> bool:
    """True if this instruction is the ALU END marker (opcode 0xf)."""
    return ((word[4] >> 4) & 0xF) == 0xF
