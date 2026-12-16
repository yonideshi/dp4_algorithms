"""Firmware/descriptor loading and authoritative ES5510 field decoding.

All program-specific facts arrive here as ROM bytes, OS descriptors, parameter
records and preset blocks.  Nothing in this module knows an algorithm name or a
validation program number.
"""
from __future__ import annotations

import hashlib
from typing import Any

from ....es5510.tables import (
    OP_SEL, PATH_BOTH, PATH_DELAY, PATH_REG, RAM_DUMP, RAM_READ, RAM_TABLE,
    RAM_WRITE,
)
from ..inputs import firmware as fw
from ... import program_data as pd
from ..model.ir import DecodedInsn, ProgramInput

REG_ZERO = 0xFF
REG_MACL = 0xF2
REG_MAC = 0xF3
SER_FIRST, SER_LAST = 0xEA, 0xF1
MAILBOX_IN_L, MAILBOX_IN_R = 0x80, 0x81
MAILBOX_OUT_L, MAILBOX_OUT_R = 0x82, 0x83


class CompilerError(ValueError):
    """A record cannot be lowered with the currently proven compiler rules."""


def _paths(sel: int) -> tuple[int, int, int, int]:
    os = OP_SEL[sel & 0xF]
    return os[0], os[1], os[2], os[3]


def decode_record(instructions: list[tuple[int, ...]]) -> tuple[DecodedInsn, ...]:
    """Decode raw 6-byte ES5510 words into neutral field records."""
    out: list[DecodedInsn] = []
    for i, ins in enumerate(instructions):
        if len(ins) != 6:
            raise CompilerError("instruction %d has %d bytes, expected 6"
                                % (i, len(ins)))
        d, c, b, a, hi, lo = (int(x) & 0xFF for x in ins)
        op, sel = (hi >> 4) & 0xF, hi & 0xF
        rc = (lo >> 3) & 7
        cycle, io, kind = RAM_TABLE[rc]
        asrc, adst, msrc, mdst = _paths(sel)
        out.append(DecodedInsn(
            index=i, raw=tuple(int(x) for x in ins),
            d=d, c=c, b=b, a=a, op=op, sel=sel, rc=rc,
            acc=(lo >> 6) & 1, skip=(lo >> 7) & 1,
            alu_src=asrc, alu_dst=adst, mac_src=msrc, mac_dst=mdst,
            cycle=cycle, io=io, kind=kind,
        ))
    return tuple(out)


def _count_low_ones(value: int) -> int:
    n = 0
    while value & 1:
        n += 1
        value >>= 1
    return n


def resolve_memory(writes: list[tuple[int, int]], has_sigreg: bool) -> dict[str, Any]:
    """Resolve the fixed machine geometry from the record's special writes."""
    memshift, memmask, memincrement = 24, 0, 1 << 24
    dlength, dbase, abase, bbase, sigreg = 0, 0, 0, 0, 0
    cmr, ccr = 0, 0
    for idx, val in writes:
        val &= 0xFFFFFF
        if idx == 0xF4:
            memshift = _count_low_ones(val)
            memsiz = 0xFFFFFF >> (24 - memshift)
            memmask = 0xFFFFFF & ~memsiz
            memincrement = 1 << memshift
            dbase &= memmask
        elif idx == 0xF5:
            dlength = val
        elif idx == 0xF6:
            abase = val
        elif idx == 0xF7:
            bbase = val
        elif idx == 0xF8:
            dbase = val
        elif idx == 0xF9:
            sigreg = val
        elif idx == 0xFA:
            ccr = (val >> 16) & 0xF8
        elif idx == 0xFB:
            cmr = (val >> 16) & 0xFC
    if not has_sigreg:
        # engine.c: the OS supplies Q23 SIGREG when the record omits it.
        sigreg = 0x400000
    mulshift = 1 if (sigreg & (1 << 22)) else 2
    ring_words = (memmask >> memshift) + 1
    return dict(
        memsiz=0xFFFFFF >> (24 - memshift), memmask=memmask,
        memshift=memshift, memincrement=memincrement, dlength=dlength,
        dbase=dbase, abase=abase, bbase=bbase, sigreg=sigreg,
        mulshift=mulshift, ccr=ccr, cmr=cmr,
        ring_words=ring_words, has_sigreg=has_sigreg,
    )


def discover_ports(instructions: tuple[DecodedInsn, ...]) -> dict[str, int]:
    """Reproduce program.c's generic SER / GPR-mailbox port discovery."""
    in_ports: list[int] = []
    out_ports: list[int] = []

    def add(dst: list[int], reg: int) -> None:
        if reg not in dst:
            dst.append(reg)

    def is_serial(r: int) -> bool:
        return SER_FIRST <= r <= SER_LAST

    mailbox_seen = False
    mailbox_out_written = False
    serial_from_acc = False
    for ins in instructions:
        # A pure PASS.B NOP is ignored by the loader's port discovery.
        if ins.op != 0xF and not (
            ins.op == 0x09 and not ins.skip
            and (ins.alu_src, ins.alu_dst, ins.mac_src, ins.mac_dst)
            == (PATH_REG, PATH_REG, PATH_REG, PATH_REG)
            and RAM_TABLE[ins.rc] == RAM_TABLE[0]
            and ins.acc == 1 and ins.a == ins.b == ins.c == ins.d == REG_ZERO
        ):
            if MAILBOX_IN_L <= ins.a <= MAILBOX_OUT_R or \
               MAILBOX_IN_L <= ins.b <= MAILBOX_OUT_R or \
               MAILBOX_IN_L <= ins.c <= MAILBOX_OUT_R or \
               MAILBOX_IN_L <= ins.d <= MAILBOX_OUT_R:
                mailbox_seen = True
        if ins.op == 0xF:
            continue
        if ins.alu_dst & PATH_REG and is_serial(ins.a):
            add(out_ports, ins.a)
            if ins.b in (REG_MAC, REG_MACL):
                serial_from_acc = True
        if ins.mac_dst & PATH_REG and is_serial(ins.c):
            add(out_ports, ins.c)
        if (ins.alu_dst & PATH_REG
                and ins.a in (MAILBOX_OUT_L, MAILBOX_OUT_R)) \
                or (ins.mac_dst & PATH_REG
                    and ins.c in (MAILBOX_OUT_L, MAILBOX_OUT_R)):
            mailbox_out_written = True
        if ins.alu_src & PATH_REG:
            if ins.op <= 0x7 and is_serial(ins.a):
                add(in_ports, ins.a)
            if is_serial(ins.b):
                add(in_ports, ins.b)
        if ins.mac_src & PATH_REG:
            if is_serial(ins.c):
                add(in_ports, ins.c)
            if is_serial(ins.d):
                add(in_ports, ins.d)

    in_ports.sort()
    out_ports.sort()
    in_l = next((r for r in in_ports if r & 1), 0)
    in_r = next((r for r in in_ports if not (r & 1)), 0)
    out_l = next((r for r in out_ports if r & 1), 0)
    out_r = next((r for r in out_ports if not (r & 1)), 0)
    if not in_l and in_ports:
        in_l = in_ports[0]
    if not in_r and len(in_ports) > 1:
        in_r = in_ports[1]
    if not out_l and out_ports:
        out_l = out_ports[0]
    if not out_r and len(out_ports) > 1:
        out_r = out_ports[1]
    if not in_ports and not out_ports and mailbox_seen:
        in_l, in_r = MAILBOX_IN_L, MAILBOX_IN_R
        out_l, out_r = MAILBOX_OUT_L, MAILBOX_OUT_R
    # Records that write the serial link from the accumulator (pitch records
    # 26/37/48: (voice + dry)/sqrt(2) on SER2L/SER3R) expose the chain signal
    # there, not the unit output.  The unit output is the r82/r83 mailbox.
    if serial_from_acc and mailbox_out_written:
        out_ports = [MAILBOX_OUT_L, MAILBOX_OUT_R]
        out_l, out_r = MAILBOX_OUT_L, MAILBOX_OUT_R
    return dict(in_l=in_l, in_r=in_r, out_l=out_l, out_r=out_r,
                mode="gpr" if not in_ports and not out_ports and mailbox_seen
                else "serial")


def check_straight_line(program: int, instructions: tuple[DecodedInsn, ...]) -> None:
    """Validate the record shape the flow backend assumes.

    Table RAM A/B is accepted: it is the same external RAM array as delay RAM
    with a fixed ABASE/BBASE offset and no DLENGTH wrap (ES5510 spec 3.5.4).
    Conditional skips are modelled by the trace as runtime predicates.
    """
    ends = [i for i, ins in enumerate(instructions) if ins.op == 0xF]
    if ends != [len(instructions) - 1]:
        raise CompilerError(
            "program %d: expected one END at the last instruction, got %s"
            % (program, ends))
    end = instructions[-1]
    if end.a != REG_ZERO or end.b != REG_ZERO or end.c != REG_ZERO or \
       end.d != REG_ZERO:
        raise CompilerError(
            "program %d: END carries non-zero operands; its vacuous retire "
            "cannot be elided" % program)


def resolve_dram_init(osb: bytes, uc: bytes, descriptor: int) -> tuple[int, tuple[int, ...]]:
    """Decode the OS external-RAM table preload for one descriptor.

    V1.15 program loader 0x88C2 -> 0xC938/0xC9DA: ``descriptor+0x0A`` points
    into the bank-8 ucode window at ``u16 length_bytes; u16 dest; BE u16
    words``.  The OS streams the words to ESP DRAM from ``dest`` upward.  A
    zero pointer means no preload.  Mirror of ``dp4/ref/program.c`` and
    ``dp4/tools/lib/extract/records.py``.
    """
    os_base = 0x8000
    window_base, window_end = 0x2000, 0x4000
    table_bank = 8
    page = descriptor - os_base
    if page < 0 or page + 0x0C > len(osb):
        raise CompilerError("program descriptor 0x%04X is outside the OS image"
                            % descriptor)
    tptr = (osb[page + 0x0A] << 8) | osb[page + 0x0B]
    if tptr == 0:
        return 0, ()
    if not (window_base <= tptr < window_end):
        raise CompilerError("table pointer 0x%04X is outside the ucode window"
                            % tptr)
    off = table_bank * 0x2000 + (tptr - window_base)
    if off + 4 > len(uc):
        raise CompilerError("table descriptor 0x%04X is past the ucode image"
                            % tptr)
    length = (uc[off] << 8) | uc[off + 1]
    dest = (uc[off + 2] << 8) | uc[off + 3]
    if length == 0 or length & 1 or off + 4 + length > len(uc):
        raise CompilerError("table descriptor 0x%04X has invalid length %d"
                            % (tptr, length))
    words = length // 2
    if dest + words > 0x10000:
        raise CompilerError("table 0x%04X at 0x%04X+%d wraps the ESP "
                            "address space" % (tptr, dest, words))
    return dest, tuple((uc[off + 4 + 2 * i] << 8) | uc[off + 5 + 2 * i]
                       for i in range(words))


def load_program(program: int) -> ProgramInput:
    """Load a ROM record and all generic metadata for ``program``."""
    DP = fw.params()
    sfg = pd
    if not isinstance(program, int) or not (0 <= program < DP.OS_PROGRAM_COUNT):
        raise CompilerError("program %d is outside 0..%d"
                            % (program, DP.OS_PROGRAM_COUNT - 1))
    prog = sfg.load_program(program)
    osb = DP.load(DP.OS_PATH)
    doc = DP.decode_program(osb, prog["uc"], program)
    try:
        cfg = sfg.resolve_program(program)
    except SystemExit:
        cfg = sfg.minimal_cfg(program)
    instructions = decode_record(prog["instrs"])
    memory = resolve_memory(prog["writes"], prog["has_sigreg"])
    check_straight_line(program, instructions)
    dram_dest, dram_init = resolve_dram_init(osb, prog["uc"],
                                             prog["descriptor"])

    rec = prog["rec"]
    declared = (prog["uc"][prog["record_off"] + 1] << 8) \
        | prog["uc"][prog["record_off"] + 2]
    record_bytes = bytes(prog["uc"][prog["record_off"]:
                                     prog["record_off"] + 3 + declared])
    sha = hashlib.sha256(record_bytes).digest()

    params = []
    for r in doc["records"]:
        item = dict(r)
        item["name"] = r.get("label") or "Param %d" % r["index"]
        params.append(item)

    return ProgramInput(
        program=program,
        name=doc.get("name") or cfg.get("name") or "Program %d" % program,
        slug=cfg.get("slug") or sfg.slugify("Program %d" % program),
        prefix=cfg.get("prefix") or sfg.prefix_from_slug(
            cfg.get("slug") or "program%02d" % program),
        record_offset=prog["record_off"], bank=prog["bank"],
        descriptor=prog["descriptor"], param_table=prog["param_table"],
        instructions=instructions,
        writes=tuple((int(i), int(v)) for i, v in prog["writes"]),
        memory=memory,
        ports=discover_ports(instructions),
        params=tuple(params), sha256_record=sha, cfg=cfg,
        dram_dest=int(dram_dest), dram_init=tuple(int(w) for w in dram_init),
    )


def factory_block(program: int) -> bytes:
    """Read the algorithm-table 34-byte block without any baked-in values."""
    DP = fw.params()
    uc = DP.load(DP.UC_PATH)
    for i in range(50):
        if uc[17 + 51 * i] == program:
            return bytes([program]) + uc[18 + 51 * i:18 + 51 * i + 33]
    raise CompilerError("no algorithm-table entry selects program %d" % program)


_DEFAULT_BLOCK_CACHE: dict[int, bytes] = {}


def default_block(program: int) -> bytes:
    """The best available 34-byte parameter block for ``program``.

    The algorithm table supplies the factory block for most programs.  A few ROM
    programs (42, 56, 57 and 58 in V1.15) have no algorithm-table entry; program
    42 still has a 1U preset, the rest have none.  Such a record can only be
    rendered in ``record`` state, but the generated adapter still needs a block
    buffer, so fall back to the first ROM preset or to zeros.
    """
    if program in _DEFAULT_BLOCK_CACHE:
        return _DEFAULT_BLOCK_CACHE[program]
    try:
        block = factory_block(program)
    except CompilerError:
        block = bytes(34)
        DP = fw.params()
        for preset in DP.scan_presets(DP.load(DP.UC_PATH)):
            found = next((b for b in preset["blocks"] if b[0] == program), None)
            if found is not None:
                block = bytes(found)
                break
    _DEFAULT_BLOCK_CACHE[program] = block
    return block


def preset_block(program: int, preset: str) -> bytes:
    """Resolve ``factory``, a ROM offset or a 1U preset name."""
    if str(preset).lower() == "factory":
        return factory_block(program)
    DP = fw.params()
    presets = DP.scan_presets(DP.load(DP.UC_PATH))
    found = DP.find_preset(presets, str(preset))
    blocks = [b for b in found["blocks"] if b[0] == program]
    if not blocks:
        raise CompilerError("preset %r has no block for program %d"
                            % (preset, program))
    return bytes(blocks[0])


_TRACE_CACHE: dict[tuple[bytes, int], tuple[tuple[int, tuple[tuple[int, int], ...]], ...]] = {}


def parameter_traces(program: int, block: bytes) -> tuple[tuple[int, tuple[tuple[int, int], ...]], ...]:
    """Run the real OS parameter bytecode for every record of ``program``.

    Results are cached by block bytes and program: naming and evaluation both
    use the same authoritative expansion, never hand-coded coefficients.
    """
    key = (bytes(block), program)
    if key in _TRACE_CACHE:
        return _TRACE_CACHE[key]
    DP, VM = fw.params(), fw.vm()
    osb = DP.load(DP.OS_PATH)
    uc = DP.load(DP.UC_PATH)
    doc = DP.decode_program(osb, uc, program)
    out = []
    for r in doc["records"]:
        writes = VM.vm_run(r["record_cpu"], bytes(block))
        out.append((r["index"], tuple((int(g), int(v)) for g, v in writes)))
    result = tuple(out)
    _TRACE_CACHE[key] = result
    return result


def expand_preset(program: int, block: bytes) -> tuple[tuple[int, int], ...]:
    """Expand a 34-byte parameter block into ES5510 GPR writes."""
    writes: list[tuple[int, int]] = []
    for _index, rec_writes in parameter_traces(program, block):
        for gpr, value in rec_writes:
            writes.append((gpr, value))
    return tuple(writes)
