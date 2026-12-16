#!/usr/bin/env python3
"""Opcode enumerations for the two DP/4 instruction sets.

`ParamOp` names the V1.15 parameter-script opcodes (``opcode &
PARAM_OP_MASK``); the names are shared with the C enum ``dp4_param_vm_op_t`` in
``dp4/common/dp4_types.h`` and with ``dp4_native_vm_mnemonic()`` in
``dp4/lib/src/native_paramvm.c``.

`CpuOp` names the HD6303 opcode bytes the parameter-VM emulator dispatches on
(``dp4/tools/lib/os6803/decoder.py`` is the disassembler's master table).  A
mnemonic with several opcode bytes gets an addressing-mode suffix, e.g.
``JSR_DIR``/``JSR_IDX``/``JSR_EXT``.

This module is dependency-free so the compiler pipeline can import it without
pulling in the ROM images.
"""
from enum import IntEnum

PARAM_OP_MASK = 0x3F


class ParamOp(IntEnum):
    """V1.15 parameter-script opcodes (selector bits 7..6 masked off).

    Naming convention: P = the handler reads the block at $FE-1, P2 = $FE-2,
    H = table offset biased by +0x80, 2 = an alternate encoding of the same
    handler.  See §5 of ``dp4/research/OS_PARAMETER_VM.md``.
    """
    END = 0x00
    JMP = 0x01
    JMPI = 0x02
    NOP = 0x03
    BTOQ = 0x04
    TWINP = 0x05
    TWINN = 0x06
    TAPER = 0x07
    GAINIDX = 0x08
    SCPAIR = 0x09
    PCPAIR = 0x0A
    SCPAIRH = 0x0B
    PROD2 = 0x0C
    PROD2P = 0x0D
    COMPL = 0x0E
    ANTIQ = 0x0F
    COND = 0x10
    CONDP = 0x11
    CLPAIR = 0x12
    ANTI = 0x13
    ANTIS = 0x14
    DELAY = 0x15
    SETW = 0x16
    MIXA = 0x17
    MIXAP = 0x18
    MADD = 0x19
    MULSH = 0x1A
    JMPI2 = 0x1B
    SLVL = 0x1C
    NEG = 0x1D
    INTA = 0x1E
    INTB = 0x1F
    LUTC = 0x20
    SLVL2 = 0x21
    LUTF2 = 0x22
    LUTB1 = 0x23
    LUTB2 = 0x24
    LUTD = 0x25
    LUTB3 = 0x26
    QINTAP = 0x27
    QINTA = 0x28
    QINTBP = 0x29
    QINTB = 0x2A
    ACT = 0x2B
    NOP2 = 0x2C
    DELAY2 = 0x2D
    LUTF = 0x2E
    LUTA = 0x2F
    MADD3 = 0x30
    MADD3P = 0x31
    DELAYF = 0x32
    DELAYFP = 0x33
    INTD = 0x34
    INTE = 0x35
    BOOL = 0x36
    LUTE = 0x37
    LUTG = 0x38
    LUT60 = 0x39
    MIXB = 0x3A
    MIXBP = 0x3B
    LUTBASE = 0x3C


def param_mnemonic(op: int) -> str:
    """Mnemonic for one parameter-script opcode (selector bits ignored)."""
    try:
        return ParamOp(op & PARAM_OP_MASK).name
    except ValueError:
        return '???'


class CpuOp(IntEnum):
    """HD6303 opcode bytes used by the parameter-VM emulator."""
    BSR = 0x8D
    JMP_IDX = 0x6E
    JMP_EXT = 0x7E
    JSR_DIR = 0x9D
    JSR_IDX = 0xAD
    JSR_EXT = 0xBD
    NOP = 0x01
    CLI = 0x0E
    SEI = 0x0F
    LSRD = 0x04
    ASLD = 0x05
    INX = 0x08
    DEX = 0x09
    UNDOC1 = 0x1E
    XGDX = 0x18
    TAB = 0x16
    TBA = 0x17
    ABA = 0x1B
    SBA = 0x10
    CBA = 0x11
    TSX = 0x30
    INS = 0x31
    PULA = 0x32
    PULB = 0x33
    DES = 0x34
    TXS = 0x35
    PSHA = 0x36
    PSHB = 0x37
    PULX = 0x38
    RTS = 0x39
    ABX = 0x3A
    RTI = 0x3B
    PSHX = 0x3C
    MUL = 0x3D
    WAI = 0x3E
    SWI = 0x3F
    CLRA = 0x4F
    CLRB = 0x5F
    BRA = 0x20
    BRN = 0x21
    BHI = 0x22
    BLS = 0x23
    BCC = 0x24
    BCS = 0x25
    BNE = 0x26
    BEQ = 0x27
    BVC = 0x28
    BVS = 0x29
    BPL = 0x2A
    BMI = 0x2B
    BGE = 0x2C
    BLT = 0x2D
    BGT = 0x2E
    BLE = 0x2F
    CPX_IMM = 0x8C
    CPX_DIR = 0x9C
    CPX_IDX = 0xAC
    CPX_EXT = 0xBC
    LDD_IMM = 0xCC
    LDD_DIR = 0xDC
    LDD_IDX = 0xEC
    LDD_EXT = 0xFC
    ADDD_IMM = 0xC3
    ADDD_DIR = 0xD3
    ADDD_IDX = 0xE3
    ADDD_EXT = 0xF3
    SUBD_IMM = 0x83
    SUBD_DIR = 0x93
    SUBD_IDX = 0xA3
    LDX_IMM = 0xCE
    LDX_DIR = 0xDE
    LDX_IDX = 0xEE
    STD_DIR = 0xDD
    STD_IDX = 0xED
    STX_IMM = 0xCF
    STS_DIR = 0x9F
    STX_DIR = 0xDF
    STX_IDX = 0xEF
    STX_EXT = 0xFF
