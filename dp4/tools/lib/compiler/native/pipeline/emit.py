#!/usr/bin/env python3
"""C backend for the generic DP/4 native compiler.

The backend is deliberately mechanical: it writes the state type and the ABI
from a manifest, copies the flow program's ``c_helpers`` above ``run_sample``,
and copies its ``c_statements`` into the per-sample body.  It never re-decodes an
instruction, dispatches on an opcode, or creates a GPR array in the hot loop.

Generated group (all symbols are ``native`` symbols, never ``*_int``):

    native.h / native.c             engine and fixed ABI
    native_meta.h / .c              metadata record for the central registry
    native_adapter.h / .c           ROM-free live-parameter VM script evaluator
                                    and the only control-parameter metadata table
"""
from __future__ import annotations

import glob
import itertools
import json
import os
import re

from lib.c_text import c_string, comment  # noqa: F401  (re-exported)
from lib.firmware.opcodes import PARAM_OP_MASK, ParamOp

DP4_BLOCK_LEN = 34

# ---------------------------------------------------------------------------
# naming helpers
# ---------------------------------------------------------------------------


def symbols(manifest: dict) -> dict:
    """All C names for one program, derived only from manifest metadata."""
    abi = manifest["abi"]
    slug = manifest["slug"]
    prefix = manifest["prefix"]
    return dict(
        slug=slug,
        prefix=prefix,
        up=prefix.upper(),
        guard=slug.upper() + "_NATIVE_H",
        meta_guard=slug.upper() + "_NATIVE_META_H",
        state=abi["state_type"],
        init=abi["init"],
        apply_writes=abi["apply_writes"],
        apply_params=abi["apply_params"],
        apply_live=abi["apply_live"],
        process=abi["process"],
        run_sample=abi["run_sample"],
        nstep=abi["nstep_macro"],
        meta=abi["meta_symbol"],
        adapter_init=abi["adapter_init"],
        adapter_reset="%s_nv_registry_reset" % prefix,
        adapter_apply=abi["adapter_apply"],
        adapter_process=abi["adapter_process"],
        adapter_free=abi["adapter_free"],
        gprs=abi["gprs"],
        adapter_gprs=abi["adapter_gprs"],
        state_size="%s_NV_STATE_SIZE" % prefix.upper(),
        record_writes="%s_nv_record_writes" % prefix,
        n_record_writes="%s_NV_N_RECORD_WRITES" % prefix.upper(),
        factory_block="%s_nv_factory_block" % prefix,
        has_factory="%s_NV_HAS_FACTORY" % prefix.upper(),
    )


def _script_bytes(osb: bytes, rec: int) -> bytes:
    """Raw bytes at record+8, including operands and the terminating zero.

    The runtime interpreter consumes operands exactly as the firmware handler
    does, so codegen must not try to split the script into opcodes with a
    partial operand table.  64 bytes covers every V1.15 parameter script; the
    evaluator stops at the first 0x00 left at the dispatcher cursor.
    """
    e = rec - 0x8000
    return bytes(osb[e + 8:e + 8 + 64])


def _interp_table(uc: bytes, cpu_addr: int, count: int) -> bytes:
    """`count` three-byte table entries from ucode bank 9."""
    base = 9 * 0x2000 + (cpu_addr - 0x2000)
    return bytes(uc[base:base + 3 * count])


def _factory_block(program: int) -> bytes:
    """The algorithm-table factory block used as the live adapter's state."""
    from lib.compiler.native.transforms.decode import default_block
    return (default_block(program) + b"\x00" * DP4_BLOCK_LEN)[:DP4_BLOCK_LEN]


def _record_categories(program: int) -> dict[int, str]:
    """Map 1-based OS parameter-record numbers to params.json categories."""
    from lib.compiler.native.inputs.paths import PROGRAMS_DIR
    try:
        dirs = sorted(glob.glob(os.path.join(PROGRAMS_DIR,
                                             "%02d_*" % program)))
        if len(dirs) != 1:
            return {}
        with open(os.path.join(dirs[0], "params.json")) as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return {}
    out: dict[int, str] = {}
    for rec in doc.get("records", []):
        try:
            out[int(rec.get("index", 0))] = str(rec.get("category") or "")
        except (TypeError, ValueError):
            continue
    return out


def adapter_entries(program: int, table: list[dict] | None) -> list[dict]:
    """Build the unified, record-ordered live-parameter descriptor list.

    Visible algorithm parameters come from ``table`` (manual panel order).
    Records that are not visible but write registers for any representative
    block are emitted as invisible entries in their original record position:
    the V1.15 mix/volume no-ops.  Every other descriptor record must write
    nothing for the representative block set, which is asserted here so a new
    firmware record cannot be silently dropped.
    """
    from lib.firmware.params import load, parse_descriptor
    from lib.firmware.vm import vm_run
    from lib.compiler.native.inputs.paths import OS_PATH

    params = list(table or [])
    factory = _factory_block(program)
    zero = bytes(DP4_BLOCK_LEN)
    ones = b"\xff" * DP4_BLOCK_LEN
    osb = load(OS_PATH)
    _ptr, _param, byte6, _ucode, _bank, pointers = parse_descriptor(osb, program)

    visible_by_off: dict[int, int] = {}
    for i, p in enumerate(params):
        off = int(p.get("off") or p.get("block_offset") or 0)
        if off in visible_by_off:
            raise SystemExit("program %d: parameters %d and %d share block "
                             "offset %d" % (program, visible_by_off[off], i, off))
        visible_by_off[off] = i

    categories = _record_categories(program)
    records = list(enumerate(pointers[:byte6 + 1], start=1))
    emitted: set[int] = set()
    entries: list[dict] = []

    for rec_no, rec in records:
        e = rec - 0x8000
        if not (0 <= e + 6 <= len(osb)):
            continue
        off = (osb[e + 4] << 8) | osb[e + 5]
        script = _script_bytes(osb, rec)
        i = visible_by_off.get(off)
        if i is not None:
            p = params[i]
            entries.append(dict(
                visible=1, index=i, record=rec_no,
                name=p.get("name") or "",
                off=off,
                nbytes=int(p.get("nbytes") or p.get("block_bytes") or 0),
                kind=int(p.get("kind") or 0),
                min_raw=int(p.get("min_raw") or 0),
                max_raw=int(p.get("max_raw") or 0),
                panel_to_raw=p.get("panel_to_raw"),
                raw_to_value=p.get("raw_to_value"),
                min_panel=int(p.get("min_panel") or 0),
                max_panel=int(p.get("max_panel") or 0),
                range_text=str(p.get("range_text") or ""),
                ui=str(p.get("ui") or "continuous"),
                unit=p.get("unit"),
                min_value=float(p.get("min_value") or 0.0),
                max_value=float(p.get("max_value") or 0.0),
                value_step=float(p.get("value_step") or 0.0),
                labels=p.get("labels"),
                values=p.get("values"),
                suffix=p.get("suffix"),
                zero_label=p.get("zero_label"),
                inf_step=int(p.get("inf_step", -1)),
                default_index=int(p.get("default_index", -1)),
                script=script))
            emitted.add(rec_no)
            continue
        writes = [vm_run(rec, block) for block in (factory, zero, ones)]
        if any(writes):
            cat = categories.get(rec_no) or ""
            name = cat.capitalize() if cat else "record %d" % rec_no
            entries.append(dict(
                visible=0, index=-1, record=rec_no, name=name,
                off=off, nbytes=1, kind=0, min_raw=0, max_raw=0,
                panel_to_raw=None, raw_to_value=None,
                min_panel=0, max_panel=0, range_text="",
                ui="continuous", unit=None, min_value=0.0, max_value=0.0,
                value_step=0.0, labels=None, values=None, suffix=None,
                zero_label=None, inf_step=-1,
                default_index=-1, script=script))
            emitted.add(rec_no)

    seen = {e["index"] for e in entries if e["visible"]}
    missing = [i for i in range(len(params)) if i not in seen]
    if missing:
        raise SystemExit("program %d: visible parameters %s have no descriptor "
                         "record" % (program, missing))

    for rec_no, rec in records:
        if rec_no in emitted:
            continue
        for label, block in (("factory", factory), ("zero", zero),
                             ("0xFF", ones)):
            if vm_run(rec, block):
                raise SystemExit(
                    "program %d: omitted descriptor record %d writes for the "
                    "%s block; extend the emitted table" % (program, rec_no,
                                                            label))
    return entries


def _c_block_array(name: str, block: bytes, static: bool = True) -> list[str]:
    spec = "static const" if static else "const"
    L = ["%s uint8_t %s[%d] = {" % (spec, name, len(block))]
    for i in range(0, len(block), 16):
        L.append("    " + ", ".join("0x%02X" % b for b in block[i:i + 16]) + ",")
    L.append("};")
    return L


# ---------------------------------------------------------------------------
# parameter-VM data catalog
# ---------------------------------------------------------------------------
#
# The V1.15 parameter handlers read a fixed set of numerical lookup tables and
# action lists from ucode bank 9 and the OS image.  The native library must not
# embed byte windows of the firmware: those windows mix table data with HD6303
# handler code.  This generator therefore emits typed semantic data instead:
#
#   * u8/u16/u24 tables are const arrays of typed elements, trimmed to the
#     largest element any in-domain parameter value can reach;
#   * action-list bytecode (opcodes 0x01..0x04 plus the 0x00/0x45 skip records)
#     is parsed into typed records and entry pointers are resolved to record
#     indices;
#   * the branch table becomes a typed threshold/target struct.
#
# Numeric views must not embed a contiguous handler-code run.  A reachable
# element may straddle the data/code boundary, and in the known offset-0x60
# table the following element can also lie inside it, when the descriptor
# range requires those values; they are emitted only as typed element values.
# The provenance gate scans the built libraries to prove that no 8-byte code
# window survives.
#
# Bounds are the union of (a) descriptor min_raw..max_raw for every parameter
# whose script consumes the view, (b) every clean 1U preset block of the
# generated programs, and (c) the fixed clamps in the handlers.  A few
# descriptor types (notably SignedByte) expose the full byte range through the
# raw API even though their panel mapping covers fewer values; that is still
# in-domain here.  Out-of-descriptor block bytes passed to
# dp4_native_apply_block() are out of domain for this library; apply_block()
# semantics are unchanged.
#
# Program 58's first ROM preset block (KeyedExpander&EQ) holds 0x7F at an
# opcode-0x3C block byte whose descriptor maximum is 29.  Program 58 has no
# algorithm-table entry, is rendered in record state only and is not part of
# the clean 1U preset bank, so that block is deliberately excluded here.  The
# factory fallback below uses factory_block(), never default_block()'s
# first-ROM-preset fallback.

_PARAMVM_OP_LEN = {
    ParamOp.END: 0, ParamOp.JMP: 2, ParamOp.JMPI: 2, ParamOp.NOP: 0,
    ParamOp.BTOQ: 1, ParamOp.TWINP: 1, ParamOp.TWINN: 1, ParamOp.TAPER: 1,
    ParamOp.GAINIDX: 1, ParamOp.SCPAIR: 1, ParamOp.PCPAIR: 1,
    ParamOp.SCPAIRH: 1,
    ParamOp.PROD2: 2, ParamOp.PROD2P: 2, ParamOp.COMPL: 2, ParamOp.ANTIQ: 2,
    ParamOp.CLPAIR: 4, ParamOp.DELAY: 3, ParamOp.MIXA: 2, ParamOp.MIXAP: 2,
    ParamOp.MADD: 5, ParamOp.MULSH: 3,
    ParamOp.SLVL: 1, ParamOp.NEG: 1, ParamOp.INTA: 1, ParamOp.INTB: 1,
    ParamOp.LUTC: 1, ParamOp.SLVL2: 1, ParamOp.LUTF2: 1, ParamOp.LUTB1: 1,
    ParamOp.LUTB2: 1, ParamOp.LUTD: 1, ParamOp.LUTB3: 1, ParamOp.QINTAP: 1,
    ParamOp.QINTA: 1, ParamOp.QINTBP: 1, ParamOp.QINTB: 1,
    ParamOp.LUTF: 1, ParamOp.LUTA: 1, ParamOp.MADD3: 5, ParamOp.MADD3P: 5,
    ParamOp.DELAYF: 3, ParamOp.DELAYFP: 3, ParamOp.INTD: 1,
    ParamOp.BOOL: 1, ParamOp.LUTE: 1, ParamOp.LUTG: 1, ParamOp.LUT60: 1,
    ParamOp.MIXB: 2, ParamOp.MIXBP: 2, ParamOp.LUTBASE: 3,
}
_PARAMVM_OP_TERMINAL = {ParamOp.END, ParamOp.NOP, ParamOp.ANTI,
                        ParamOp.ANTIS, ParamOp.SETW, ParamOp.JMPI2,
                        ParamOp.NOP2, ParamOp.DELAY2, ParamOp.INTE,
                        # 0x3D/0x3E/0x3F are not valid opcodes; the VM
                        # stops the script there just like at END.
                        0x3D, 0x3E, 0x3F}
_PARAMVM_WIDTH = {"u8": 1, "u16": 2, "u24": 3}

# Emitted parameter-VM views in enum order.  `source` selects the ROM image;
# `base` is the firmware table address and is only used by this generator and
# by the tools-side provenance catalog.  The role strings never reach C.
PARAMVM_VIEWS = (
    dict(enum="DP4_NV_GAIN_TAPER_U16", name="gain_taper_u16", kind="u16",
         source="uc", base=0x2002, role="gain taper (opcodes 0x07/0x0C/0x0D)"),
    dict(enum="DP4_NV_SCALE_CURVE_U16", name="scale_curve_u16", kind="u16",
         source="uc", base=0x2102, role="scale curve (0x09/0x0B/0x0C/0x0D)"),
    dict(enum="DP4_NV_PAIR_CURVE_U16", name="pair_curve_u16", kind="u16",
         source="uc", base=0x2202, role="symmetric pair curve (0x0A)"),
    dict(enum="DP4_NV_SIGNED_LEVEL_LOOKUP_U16", name="signed_level_lookup_u16",
         kind="u16", source="uc", base=0x2302,
         role="signed level lookup (0x1C/0x21)"),
    dict(enum="DP4_NV_INDEXED_WORD_LOOKUP_A_U16", name="indexed_word_lookup_a_u16",
         kind="u16", source="uc", base=0x2364,
         role="indexed word lookup (0x2F)"),
    dict(enum="DP4_NV_INDEXED_GAIN_LOOKUP_B_U16", name="indexed_gain_lookup_b_u16",
         kind="u16", source="uc", base=0x2366,
         role="indexed gain lookup (0x08)"),
    dict(enum="DP4_NV_INTERP_SMALL_A_U24", name="interp_small_a_u24",
         kind="u24", source="uc", base=0x246C,
         role="small interpolation table (0x1E)"),
    dict(enum="DP4_NV_INTERP_SMALL_B_U24", name="interp_small_b_u24",
         kind="u24", source="uc", base=0x247B,
         role="small interpolation table (0x1F)"),
    dict(enum="DP4_NV_DIRECT_LOOKUP_C_U24", name="direct_lookup_c_u24",
         kind="u24", source="uc", base=0x24F3,
         role="direct u24 lookup (0x20)"),
    dict(enum="DP4_NV_DIRECT_LOOKUP_D_U24", name="direct_lookup_d_u24",
         kind="u24", source="uc", base=0x25C3,
         role="direct u24 lookup (0x25)"),
    dict(enum="DP4_NV_DIRECT_LOOKUP_BANK_1_U24", name="direct_lookup_bank_1_u24",
         kind="u24", source="uc", base=0x25FC,
         role="direct u24 lookup bank 1 (0x23)"),
    dict(enum="DP4_NV_DIRECT_LOOKUP_BANK_2_U24", name="direct_lookup_bank_2_u24",
         kind="u24", source="uc", base=0x260B,
         role="direct u24 lookup bank 2 (0x24)"),
    dict(enum="DP4_NV_DIRECT_LOOKUP_BANK_3_U24", name="direct_lookup_bank_3_u24",
         kind="u24", source="uc", base=0x26AD,
         role="direct u24 lookup bank 3 (0x26)"),
    dict(enum="DP4_NV_INTERP_D_U24", name="interp_d_u24", kind="u24",
         source="uc", base=0x2526, role="small interpolation table (0x34)"),
    dict(enum="DP4_NV_WORD_DUP_LOOKUP_E_U16", name="word_dup_lookup_e_u16",
         kind="u16", source="uc", base=0x2535,
         role="word dup lookup (0x37)"),
    dict(enum="DP4_NV_WORD_LOOKUP_F_U16", name="word_lookup_f_u16", kind="u16",
         source="uc", base=0x2537, role="word lookup (0x22/0x2E)"),
    dict(enum="DP4_NV_WORD_DUP_LOOKUP_G_U16", name="word_dup_lookup_g_u16",
         kind="u16", source="uc", base=0x257D,
         role="word dup lookup (0x38)"),
    dict(enum="DP4_NV_INTERP_QUIRKED_A_U24", name="interp_quirked_a_u24",
         kind="u24", source="uc", base=0x276A,
         role="quirked interpolation table (0x27/0x28)"),
    dict(enum="DP4_NV_INTERP_QUIRKED_B_U24", name="interp_quirked_b_u24",
         kind="u24", source="uc", base=0x27B8,
         role="quirked interpolation table (0x29/0x2A)"),
    dict(enum="DP4_NV_MIX_SHAPE_A_U8", name="mix_shape_a_u8", kind="u8",
         source="uc", base=0x2803, role="volume/mix shape A (0x17/0x18)"),
    dict(enum="DP4_NV_MIX_SHAPE_B_U8", name="mix_shape_b_u8", kind="u8",
         source="uc", base=0x2883, role="volume/mix shape B (0x3A/0x3B)"),
    dict(enum="DP4_NV_MIX_LEVEL_BASE_U8", name="mix_level_base_u8", kind="u8",
         source="uc", base=0x2903, role="volume/mix level base"),
    dict(enum="DP4_NV_MIX_OUTPUT_LEVEL_U16", name="mix_output_level_u16",
         kind="u16", source="uc", base=0x2983,
         role="volume/mix output level"),
    dict(enum="DP4_NV_TEMPO_BASE_U16", name="tempo_base_u16", kind="u16",
         source="uc", base=0x2B7F, role="tempo/delay base (native 0x387x)"),
    dict(enum="DP4_NV_TEMPO_MULTIPLIER_U8", name="tempo_multiplier_u8",
         kind="u8", source="uc", base=0x2D11,
         role="tempo/delay multiplier (native 0x387x)"),
    dict(enum="DP4_NV_INTERP_E_U24", name="interp_e_u24", kind="u24",
         source="uc", base=0x2EC1, role="interpolation table (unimplemented 0x35)"),
    dict(enum="DP4_NV_DIRECT_LOOKUP_OFFSET60_U24", name="direct_lookup_offset60_u24",
         kind="u24", source="uc", base=0x2F3C,
         role="offset-0x60 direct u24 lookup (0x39); full 256 elements, "
              "two boundary-crossing u24 values"),
    dict(enum="DP4_NV_SCRIPT_BASE_1_U24", name="script_base_1_u24", kind="u24",
         source="uc", base=0x305F, role="script-supplied base 1 (0x3C)"),
    dict(enum="DP4_NV_SCRIPT_BASE_2_U24", name="script_base_2_u24", kind="u24",
         source="uc", base=0x30E3, role="script-supplied base 2 (0x3C)"),
    dict(enum="DP4_NV_SCRIPT_BASE_3_U24", name="script_base_3_u24", kind="u24",
         source="uc", base=0x3143, role="script-supplied base 3 (0x3C)"),
    dict(enum="DP4_NV_ACTION_RECORDS", name="action_records", kind="action",
         source="uc", base=0x37FC, role="native speed action lists"),
    dict(enum="DP4_NV_ACTION_BRANCH_DISPATCH", name="action_branch_dispatch",
         kind="action", source="uc", base=0x382D,
         role="native speed branch threshold/targets"),
    dict(enum="DP4_NV_ACTION_DATA_A", name="action_data_a", kind="action",
         source="uc", base=0x2D1D, role="script action lists (bank 9)"),
    dict(enum="DP4_NV_ACTION_DATA_B", name="action_data_b", kind="action",
         source="os", base=0xE012, role="script action lists (OS image)"),
)

_CODE_REGION = (0x3238, 0x4000)
# Known data windows inside the bank-9 handler-code region.  Both are parsed
# as action bytecode below; the provenance gate allows only these ranges.
_ACTION_DATA_WINDOWS = ((0x37FC, 0x382C), (0x382D, 0x3832))
# The one numerical view whose in-domain reach crosses the code boundary.
# Its last two u24 elements contain exactly four bytes from 0x3238..0x323B
# (SignedByte raw 158/159 in program 19/58 Exp Threshold).  The elements are
# emitted as values, never as a byte window; the provenance gate still scans
# both built libraries for any 8-byte window from the code region.
_CODE_BOUNDARY_ALLOW = {
    "direct_lookup_offset60_u24": (0x2F3C, 0x323C, 4),
}


def _paramvm_programs() -> tuple[int, ...]:
    from .compile import VALIDATION_PROGRAMS
    return tuple(sorted(int(p) for p in VALIDATION_PROGRAMS))


def _script_decode(script: bytes) -> list[tuple[int, int, list[int]]]:
    """Decode one 64-byte descriptor script exactly like native_paramvm.c."""
    pos = 0
    out = []
    while pos < len(script):
        start = pos
        op = script[pos] & PARAM_OP_MASK
        pos += 1
        if op in _PARAMVM_OP_TERMINAL or op == ParamOp.END:
            out.append((start, op, []))
            break
        if op in (ParamOp.JMP, ParamOp.JMPI):
            out.append((start, op, list(script[pos:pos + 2])))
            break
        if op in (ParamOp.COND, ParamOp.CONDP):
            operands = [script[pos]]
            pos += 1
            if pos < len(script) and script[pos] != 0:
                operands.append(script[pos])
                pos += 1
            out.append((start, op, operands))
            continue
        if op == ParamOp.ACT:
            out.append((start, op, [script[pos] if pos < len(script) else 0]))
            break
        n = _PARAMVM_OP_LEN[op]
        out.append((start, op, list(script[pos:pos + n])))
        pos += n
    return out


def _factory_block_or_zero(program: int) -> bytes:
    """Algorithm-table block, or zeros for record-state-only programs."""
    from lib.compiler.native.transforms.decode import CompilerError, factory_block
    try:
        return factory_block(program)
    except CompilerError:
        return bytes(DP4_BLOCK_LEN)


def _uc8(uc: bytes, addr: int) -> int:
    return uc[9 * 0x2000 + addr - 0x2000]


def _os8(osb: bytes, addr: int) -> int:
    return osb[addr - 0x8000]


def _action_byte(uc: bytes, osb: bytes, addr: int) -> int:
    """Mirror the old action_u8() window rules while parsing a list."""
    if 0x37FC <= addr < 0x382C:
        return _uc8(uc, addr)
    if 0x2D00 <= addr < 0x2F00:
        return _uc8(uc, addr)
    if 0xE000 <= addr < 0xE100:
        return _os8(osb, addr)
    return 0


def _action_parse(uc: bytes, osb: bytes, start: int) -> dict:
    """Parse one action list into typed records; drop skip records."""
    addr = start
    records = []
    for _ in range(64):
        code = _action_byte(uc, osb, addr)
        if code == 0xFF:
            return dict(start=start, end=addr + 1, records=records)
        if code in (0x45, 0x00):
            addr += 3 if code == 0x45 else 5
            continue
        count = _action_byte(uc, osb, addr + 1)
        gpr = _action_byte(uc, osb, addr + 2)
        stride = {0x01: 9, 0x02: 6, 0x03: 3, 0x04: 4}.get(code)
        if stride is None:
            raise SystemExit("action list at 0x%04X: unknown code 0x%02X"
                             % (start, code))
        entries = []
        for i in range(count):
            base = addr + 3 + stride * i
            raw = [_action_byte(uc, osb, base + j) for j in range(stride)]
            if code == 0x04:
                entries.append(dict(
                    index=raw[0],
                    value=(raw[1] << 16) | (raw[2] << 8) | raw[3]))
            else:
                entries.append(dict(values=[
                    (raw[3 * k] << 16) | (raw[3 * k + 1] << 8) | raw[3 * k + 2]
                    for k in range(stride // 3)]))
        records.append(dict(code=code, count=count, gpr=gpr,
                            entries=entries))
        addr += 3 + stride * count
    raise SystemExit("action list at 0x%04X did not terminate" % start)


def _paramvm_action_catalog(uc: bytes, osb: bytes, programs: tuple[int, ...]) -> dict:
    """Parse all reachable action entry points and classify their groups."""
    from lib.firmware.params import parse_descriptor

    script_ptrs = set()
    for program in programs:
        _ptr, _param, byte6, _ucode, _bank, pointers = \
            parse_descriptor(osb, program)
        for rec in pointers[:byte6 + 1]:
            e = rec - 0x8000
            if not (0 <= e + 8 + 64 <= len(osb)):
                continue
            script = osb[e + 8:e + 8 + 64]
            for start, op, operands in _script_decode(script):
                if op != ParamOp.ACT or not operands:
                    continue
                for k in range(operands[0]):
                    hi = start + 2 + 2 * k
                    lo = start + 3 + 2 * k
                    if lo >= len(script):
                        break
                    script_ptrs.add((script[hi] << 8) | script[lo])

    disp_addr = 0x382D
    threshold = _uc8(uc, disp_addr)
    targets = []
    for k in range(threshold):
        hi = _uc8(uc, disp_addr + 1 + 2 * k)
        lo = _uc8(uc, disp_addr + 2 + 2 * k)
        targets.append((hi << 8) | lo)

    def parse_group(addresses):
        addrs = []
        for a in addresses:
            if a not in addrs:
                addrs.append(a)
        return addrs, [_action_parse(uc, osb, a) for a in addrs]

    rec_addrs, rec_lists = parse_group(targets)
    rec_index = {a: i for i, a in enumerate(rec_addrs)}
    data_a_addrs, data_a_lists = parse_group(
        sorted(a for a in script_ptrs if a < 0x8000))
    data_b_addrs, data_b_lists = parse_group(
        sorted(a for a in script_ptrs if a >= 0x8000))

    def span(lists):
        if not lists:
            return 0, 0
        lo = min(x["start"] for x in lists)
        hi = max(x["end"] for x in lists)
        return lo, hi - lo

    return dict(
        records=rec_lists,
        records_addresses=rec_addrs,
        data_a=data_a_lists,
        data_a_addresses=data_a_addrs,
        data_b=data_b_lists,
        data_b_addresses=data_b_addrs,
        dispatch=dict(threshold=threshold, targets=targets,
                      target_indices=[rec_index[t] for t in targets]),
        records_span=span(rec_lists),
        dispatch_span=(disp_addr, 1 + 2 * threshold),
        data_a_span=span(data_a_lists),
        data_b_span=span(data_b_lists),
        entry_addresses=[
            (a, "records", i) for i, a in enumerate(rec_addrs)
        ] + [
            (a, "data_a", i) for i, a in enumerate(data_a_addrs)
        ] + [
            (a, "data_b", i) for i, a in enumerate(data_b_addrs)
        ],
    )


def _reachable_pos_values(program: int, table: list[dict],
                          presets: list[bytes]) -> dict[int, set[int]]:
    """Possible byte values at each block offset under in-domain changes."""
    posvals: dict[int, set[int]] = {i: {0} for i in range(DP4_BLOCK_LEN)}
    factory = _factory_block_or_zero(program)
    for i, b in enumerate(factory):
        posvals[i].add(b)
    for block in presets:
        for i, b in enumerate(block):
            posvals[i].add(b)
    for p in table:
        off = int(p.get("off") or 0)
        nbytes = int(p.get("nbytes") or p.get("block_bytes") or 0)
        lo = int(p.get("min_raw") or 0)
        hi = int(p.get("max_raw") or 0)
        if nbytes == 1 and 0 <= off < DP4_BLOCK_LEN:
            posvals[off].update(range(lo, hi + 1))
        elif nbytes == 2 and 0 <= off < DP4_BLOCK_LEN - 1:
            posvals[off].update(range(lo >> 8, (hi >> 8) + 1))
            posvals[off + 1].update(range(256))
    return posvals


def _vals_at(posvals: dict[int, set[int]], x: int) -> set[int]:
    if 0 <= x < DP4_BLOCK_LEN:
        return posvals.get(x) or {0}
    return {0}


def _script_accesses(script: bytes, off: int, posvals: dict[int, set[int]],
                     uc: bytes, acc: dict[str, int]) -> None:
    """Record the furthest byte offset each view can be asked to read."""
    def add(view: str, value: int) -> None:
        if value > acc.get(view, -1):
            acc[view] = value

    for _start, op, operands in _script_decode(script):
        if op == ParamOp.TAPER:
            for v in _vals_at(posvals, off):
                add("gain_taper_u16", 2 * v + 1)
        elif op == ParamOp.GAINIDX:
            for v in _vals_at(posvals, off):
                if v < 0x82:
                    add("indexed_gain_lookup_b_u16", 2 * v + 1)
                else:
                    b = (v - 0x66) & 0xFF
                    add("indexed_gain_lookup_b_u16", 2 * b + 1)
        elif op in (ParamOp.SCPAIR, ParamOp.PCPAIR, ParamOp.SCPAIRH):
            view = {ParamOp.SCPAIR: "scale_curve_u16",
                    ParamOp.PCPAIR: "pair_curve_u16",
                    ParamOp.SCPAIRH: "scale_curve_u16"}[op]
            bias = 0 if op == ParamOp.SCPAIR else 0x80
            for v in _vals_at(posvals, off):
                b = (2 * v) & 0xFF if op == ParamOp.SCPAIR \
                    else (v + bias) & 0xFE
                add(view, 2 * ((b & 0xFF) >> 1) + 1)
                add(view, 2 * (((-b - 2) & 0xFF) >> 1) + 1)
        elif op in (ParamOp.PROD2, ParamOp.PROD2P):
            x = off if op == ParamOp.PROD2 else off - 1
            for v, k in itertools.product(_vals_at(posvals, x),
                                          _vals_at(posvals, x + 1)):
                add("gain_taper_u16", 2 * v + 1)
                b = (k + 0x80) & 0xFE
                add("scale_curve_u16", b + 1)
                add("scale_curve_u16", ((-b - 2) & 0xFF) + 1)
        elif op in (ParamOp.MIXA, ParamOp.MIXAP, ParamOp.MIXB, ParamOp.MIXBP):
            x = off if op in (ParamOp.MIXA, ParamOp.MIXB) else off - 1
            shape = "mix_shape_a_u8" if op in (ParamOp.MIXA, ParamOp.MIXAP) \
                else "mix_shape_b_u8"
            shape_base = 0x2803 if shape == "mix_shape_a_u8" else 0x2883
            vset = _vals_at(posvals, x)
            mset = _vals_at(posvals, x + 1)
            add("mix_level_base_u8", max(vset))
            add("mix_level_base_u8", 0)
            add(shape, max(mset))
            add(shape, max((0x7F - m) & 0xFF for m in mset))
            level = _uc8(uc, 0x2903)
            for vol, mix in itertools.product(sorted(vset), sorted(mset)):
                a = _uc8(uc, 0x2903 + vol) + level
                a = (a & 0xFF) if a > 0xFF else 0
                d = _uc8(uc, shape_base + mix)
                s = a + d
                idx = (s & 0xFF) if s > 0xFF else 0
                d2 = _uc8(uc, shape_base + ((0x7F - mix) & 0xFF))
                s = a + d2
                idx2 = (s & 0xFF) if s > 0xFF else 0
                add("mix_output_level_u16", 2 * idx + 1)
                add("mix_output_level_u16", 2 * idx2 + 1)
        elif op == ParamOp.SLVL:
            for v in _vals_at(posvals, off):
                idx = v if not (v & 0x80) else (v + 0x30) & 0xFF
                add("signed_level_lookup_u16", 2 * idx + 1)
        elif op == ParamOp.SLVL2:
            for v in _vals_at(posvals, off):
                idx = (v + 0x30) & 0xFF
                if idx & 0x80:
                    idx = (v + 0x60) & 0xFF
                add("signed_level_lookup_u16", 2 * idx + 1)
        elif op in (ParamOp.INTA, ParamOp.INTB, ParamOp.INTD):
            view = {ParamOp.INTA: "interp_small_a_u24",
                    ParamOp.INTB: "interp_small_b_u24",
                    ParamOp.INTD: "interp_d_u24"}[op]
            for v in _vals_at(posvals, off):
                j = v
                if op == ParamOp.INTA and v > 5:
                    j = 5
                elif op == ParamOp.INTB and v > 0x28:
                    j = 5
                elif op == ParamOp.INTD and v > 5:
                    j = 5
                add(view, 3 * j + 2)
                add(view, 3 * (j + 1) + 2)
        elif op == ParamOp.LUTC:
            for v in _vals_at(posvals, off):
                add("direct_lookup_c_u24", 3 * min(v, 0x10) + 2)
        elif op == ParamOp.LUTF2:
            for v in _vals_at(posvals, off):
                add("word_lookup_f_u16", 2 * min(v, 0x23) + 1)
        elif op == ParamOp.LUTB1:
            for v in _vals_at(posvals, off):
                add("direct_lookup_bank_1_u24", 3 * v + 2)
        elif op == ParamOp.LUTB2:
            for v in _vals_at(posvals, off):
                add("direct_lookup_bank_2_u24", 3 * v + 2)
        elif op == ParamOp.LUTD:
            for v in _vals_at(posvals, off):
                add("direct_lookup_d_u24", 3 * min(v, 0x1C) + 2)
        elif op == ParamOp.LUTB3:
            for v in _vals_at(posvals, off):
                add("direct_lookup_bank_3_u24", 3 * v + 2)
        elif op in (ParamOp.QINTAP, ParamOp.QINTA,
                    ParamOp.QINTBP, ParamOp.QINTB):
            view = "interp_quirked_a_u24" \
                if op in (ParamOp.QINTAP, ParamOp.QINTA) \
                else "interp_quirked_b_u24"
            x = off if op in (ParamOp.QINTA, ParamOp.QINTB) else off - 1
            for v, f in itertools.product(_vals_at(posvals, x),
                                          _vals_at(posvals, x + 1)):
                j = (v + 0x0C) & 0xFF
                if f & 0x80:
                    j = (j - 1) & 0xFF
                    if j & 0x80:
                        j = 0
                if j >= 0x18:
                    j = 0x18
                add(view, 3 * j + 2)
                add(view, 3 * (j + 1) + 2)
        elif op == ParamOp.LUTF:
            for v in _vals_at(posvals, off):
                add("word_lookup_f_u16", 2 * v + 1)
        elif op == ParamOp.LUTA:
            for v in _vals_at(posvals, off):
                add("indexed_word_lookup_a_u16", 0 if v == 0 else 2 * v + 1)
        elif op == ParamOp.LUTE:
            for v in _vals_at(posvals, off):
                add("word_dup_lookup_e_u16", 2 * min(v, 0x23) + 1)
        elif op == ParamOp.LUTG:
            for v in _vals_at(posvals, off):
                add("word_dup_lookup_g_u16", 2 * min(v, 0x23) + 1)
        elif op == ParamOp.LUT60:
            for v in _vals_at(posvals, off):
                add("direct_lookup_offset60_u24",
                    3 * ((v + 0x60) & 0xFF) + 2)
        elif op == ParamOp.LUTBASE:
            base = (operands[1] << 8) | operands[2]
            view = {0x305F: "script_base_1_u24",
                    0x30E3: "script_base_2_u24",
                    0x3143: "script_base_3_u24"}.get(base)
            if view:
                for v in _vals_at(posvals, off):
                    addr = (base + 3 * v) & 0xFFFF
                    if addr >= base and addr + 3 <= base + 0x300:
                        add(view, 3 * v + 2)
        elif op == ParamOp.JMPI:
            target = (operands[0] << 8) | operands[1]
            shift = {0x3872: 3, 0x3879: 2, 0x387F: 1, 0x3884: 0}.get(target)
            if shift is not None:
                x = (off - shift) & 0xFF
                for tb in _vals_at(posvals, x):
                    add("tempo_multiplier_u8", tb)
                for idx in _vals_at(posvals, x + 1):
                    add("tempo_base_u16", 2 * ((idx - 0x32) & 0xFF) + 1)


def _paramvm_catalog() -> dict:
    """Compute the emitted view catalog (cached for the generator process)."""
    global _PARAMVM_CACHE
    if _PARAMVM_CACHE is not None:
        return _PARAMVM_CACHE

    from lib.firmware.params import load, parse_descriptor
    from lib.compiler.native.inputs.paths import OS_PATH, UC_PATH
    from .presets import clean_presets

    uc = open(UC_PATH, "rb").read()
    osb = open(OS_PATH, "rb").read()
    programs = _paramvm_programs()

    presets: dict[int, list[bytes]] = {p: [] for p in programs}
    for program, _name, _off, block in clean_presets(programs):
        presets[int(program)].append(bytes(block))

    actions = _paramvm_action_catalog(uc, osb, programs)

    acc: dict[str, int] = {}
    for program in programs:
        from .manifest import param_table
        table = param_table(program)
        posvals = _reachable_pos_values(program, table, presets[program])
        _ptr, _param, byte6, _ucode, _bank, pointers = \
            parse_descriptor(osb, program)
        for rec in pointers[:byte6 + 1]:
            e = rec - 0x8000
            if not (0 <= e + 8 + 64 <= len(osb)):
                continue
            off = (osb[e + 4] << 8) | osb[e + 5]
            _script_accesses(osb[e + 8:e + 8 + 64], off, posvals, uc, acc)

    views = []
    for spec in PARAMVM_VIEWS:
        entry = dict(spec)
        entry.update(elements=0, length=0, reachable_elements=0,
                     allow_code_window=False)
        if spec["kind"] == "action":
            span = {
                "action_records": actions["records_span"],
                "action_branch_dispatch": actions["dispatch_span"],
                "action_data_a": actions["data_a_span"],
                "action_data_b": actions["data_b_span"],
            }[spec["name"]]
            entry["base"], entry["length"] = span
            if spec["name"] == "action_branch_dispatch":
                entry["elements"] = 1
            else:
                entry["elements"] = len({
                    "action_records": actions["records"],
                    "action_data_a": actions["data_a"],
                    "action_data_b": actions["data_b"],
                }[spec["name"]])
            entry["reachable_elements"] = entry["elements"]
            entry["allow_code_window"] = spec["name"] in (
                "action_records", "action_branch_dispatch")
        else:
            width = _PARAMVM_WIDTH[spec["kind"]]
            reachable = 0 if acc.get(spec["name"], -1) < 0 \
                else acc[spec["name"]] // width + 1
            entry["reachable_elements"] = reachable
            emitted = reachable
            base = spec["base"]
            if base >= _CODE_REGION[0] and base < _CODE_REGION[1]:
                raise SystemExit("numeric view %s starts in the bank-9 "
                                 "handler-code region" % spec["name"])
            end = base + emitted * width
            if base < _CODE_REGION[1] and end > _CODE_REGION[0]:
                overlap = min(end, _CODE_REGION[1]) - max(base, _CODE_REGION[0])
                allowed = _CODE_BOUNDARY_ALLOW.get(spec["name"])
                if not allowed or (base, end, overlap) != allowed:
                    raise SystemExit(
                        "numeric view %s crosses the bank-9 handler-code "
                        "boundary by %d byte(s): 0x%04X..0x%04X"
                        % (spec["name"], overlap, base, end - 1))
            entry["elements"] = emitted
            entry["length"] = emitted * width
        views.append(entry)

    _PARAMVM_CACHE = dict(views=views, actions=actions, programs=programs,
                          code_region=_CODE_REGION,
                          action_data_windows=_ACTION_DATA_WINDOWS)
    return _PARAMVM_CACHE


def paramvm_catalog() -> dict:
    """Tools-side catalog of emitted parameter-VM data (old/new names)."""
    return _paramvm_catalog()


def _emit_typed_array(lines: list[str], cname: str, kind: str,
                      values: list[int]) -> None:
    if not values:
        return
    width = _PARAMVM_WIDTH[kind]
    ctype = {"u8": "uint8_t", "u16": "uint16_t", "u24": "uint32_t"}[kind]
    fmt = {"u8": "0x%02X", "u16": "0x%04X", "u24": "0x%06X"}[kind]
    lines.append("static const %s %s[%d] = {" % (ctype, cname, len(values)))
    per_line = 16 if width == 1 else 8 if width == 2 else 5
    for i in range(0, len(values), per_line):
        lines.append("    " + ", ".join(fmt % v
                                        for v in values[i:i + per_line]) + ",")
    lines.append("};")
    lines.append("")


def _read_view_elements(uc: bytes, osb: bytes, view: dict) -> list[int]:
    kind = view["kind"]
    width = _PARAMVM_WIDTH[kind]
    base = view["base"]
    data = osb if view["source"] == "os" else uc
    off = base - 0x8000 if view["source"] == "os" else 9 * 0x2000 + base - 0x2000
    out = []
    for i in range(view["elements"]):
        p = off + i * width
        chunk = data[p:p + width]
        if len(chunk) != width:
            raise SystemExit("short view %s at 0x%04X" % (view["name"], base))
        if kind == "u8":
            out.append(chunk[0])
        elif kind == "u16":
            out.append((chunk[0] << 8) | chunk[1])
        else:
            out.append((chunk[0] << 16) | (chunk[1] << 8) | chunk[2])
    return out


def _emit_action_group(lines: list[str], group: str, lists: list[dict]) -> None:
    for li, lst in enumerate(lists):
        if not lst["records"]:
            raise SystemExit("action list %s[%d] has no records" % (group, li))
        for ri, rec in enumerate(lst["records"]):
            stem = "dp4_nv_action_%s_%d_%d" % (group, li, ri)
            indices = []
            if rec["code"] == 0x04:
                indices = [e["index"] for e in rec["entries"]]
                values = [e["value"] for e in rec["entries"]]
            else:
                values = []
                for e in rec["entries"]:
                    values.extend(e["values"])
            _emit_typed_array(lines, stem + "_values", "u24", values)
            if indices:
                _emit_typed_array(lines, stem + "_indices", "u8", indices)
        lines.append("static const dp4_nv_action_record_t "
                     "dp4_nv_action_%s_%d_records[] = {" % (group, li))
        for ri, rec in enumerate(lst["records"]):
            stem = "dp4_nv_action_%s_%d_%d" % (group, li, ri)
            indices_name = "%s_indices" % stem if rec["code"] == 0x04 else "NULL"
            lines.append("    { %d, %d, %d, %s_values, %s },"
                         % (rec["code"], rec["count"], rec["gpr"],
                            stem, indices_name))
        lines.append("};")
        lines.append("")
    lines.append("const dp4_nv_action_list_t dp4_nv_action_%s[] = {" % group)
    for li, lst in enumerate(lists):
        lines.append("    { dp4_nv_action_%s_%d_records, %d },"
                     % (group, li, len(lst["records"])))
    lines.append("};")
    lines.append("const uint8_t dp4_nv_action_%s_count = %d;"
                 % (group, len(lists)))
    lines.append("")


def emit_paramvm_tables() -> tuple[str, str]:
    """Write the typed parameter-VM data used by every generated adapter."""
    from lib.compiler.native.inputs.paths import LIB_SRC_DIR, OS_PATH, UC_PATH

    uc = open(UC_PATH, "rb").read()
    osb = open(OS_PATH, "rb").read()
    catalog = _paramvm_catalog()
    views = catalog["views"]
    actions = catalog["actions"]
    header_path = os.path.join(LIB_SRC_DIR, "native_paramvm_tables.h")
    source_path = os.path.join(LIB_SRC_DIR, "native_paramvm_tables.c")

    header = """/* native_paramvm_tables.h - GENERATED typed parameter-VM data.
 * Do not hand-edit: regenerate with the native compiler.
 */
#ifndef DP4_NATIVE_PARAMVM_TABLES_H
#define DP4_NATIVE_PARAMVM_TABLES_H

#include "native_paramvm.h"

#endif /* DP4_NATIVE_PARAMVM_TABLES_H */
"""
    with open(header_path, "w", newline="\n") as f:
        f.write(header)

    L = [
        "/* native_paramvm_tables.c - GENERATED typed parameter-VM data.",
        " * Do not hand-edit: regenerate with the native compiler.",
        " * Numeric views are typed u8/u16/u24 arrays trimmed to the in-domain",
        " * reachable prefix; action bytecode is parsed into typed records.",
        " * No ROM window, handler machine code or firmware address is embedded.",
        " * Out-of-descriptor block bytes are out of domain for this library. */",
        '#include "native_paramvm_tables.h"',
        "",
    ]

    for view in views:
        if view["kind"] == "action":
            continue
        values = _read_view_elements(uc, osb, view)
        _emit_typed_array(L, "dp4_nv_%s" % view["name"], view["kind"], values)

    _emit_action_group(L, "records", actions["records"])
    _emit_action_group(L, "data_a", actions["data_a"])
    _emit_action_group(L, "data_b", actions["data_b"])

    dispatch = actions["dispatch"]
    L.append("static const uint8_t dp4_nv_action_branch_targets[%d] = {"
             % len(dispatch["target_indices"]))
    for i in range(0, len(dispatch["target_indices"]), 16):
        L.append("    " + ", ".join(str(v) for v in
                                    dispatch["target_indices"][i:i + 16]) + ",")
    L.append("};")
    L.append("const dp4_nv_action_branch_t dp4_nv_action_branch_dispatch = {")
    L.append("    %d, %d, dp4_nv_action_branch_targets"
             % (dispatch["threshold"], len(dispatch["target_indices"])))
    L.append("};")
    L.append("")

    L.append("int dp4_nv_action_lookup(uint16_t addr, "
             "const dp4_nv_action_list_t **list)")
    L.append("{")
    L.append("    if (!list) return 0;")
    L.append("    switch (addr) {")
    for addr, group, index in sorted(actions["entry_addresses"]):
        L.append("    case 0x%04X: *list = &dp4_nv_action_%s[%d]; return 1;"
                 % (addr, group, index))
    L.append("    default: return 0;")
    L.append("    }")
    L.append("}")
    L.append("")

    L.append("const dp4_native_table_t "
             "dp4_native_tables[DP4_NV_COUNT] = {")
    for view in views:
        if view["kind"] == "action":
            if view["name"] == "action_branch_dispatch":
                data = "&dp4_nv_action_branch_dispatch"
                count = 1
            else:
                data = "dp4_nv_action_%s" % {
                    "action_records": "records",
                    "action_data_a": "data_a",
                    "action_data_b": "data_b",
                }[view["name"]]
                count = view["elements"]
            L.append("    { %s, %d, DP4_NV_KIND_ACTION }," % (data, count))
        elif view["elements"] == 0:
            L.append("    { NULL, 0, DP4_NV_KIND_%s },"
                     % view["kind"].upper())
        else:
            L.append("    { dp4_nv_%s, %d, DP4_NV_KIND_%s },"
                     % (view["name"], view["elements"],
                        view["kind"].upper()))
    L.append("};")
    L.append("")

    with open(source_path, "w", newline="\n") as f:
        f.write("\n".join(L))
    return header_path, source_path


_PARAMVM_CACHE = None

def _field_decl(name, ctype) -> str:
    """Render ``(name, ctype)`` as a C struct member declaration.

    Agent IR may describe an array as ``('off[86]', 'uint32_t')`` or as
    ``('off', 'uint32_t[86]')``; both are accepted.
    """
    nm = str(name).strip()
    ty = str(ctype).strip()
    if not nm or not ty:
        raise SystemExit("native backend: empty state field %r/%r" % (name, ctype))
    m = re.match(r"^(.*?)\s+([A-Za-z_]\w*)((?:\[[^\]]*\])+)$", ty)
    if m and nm in (m.group(2), ""):
        nm = m.group(2)
        ty = m.group(1)
        decl = "%s %s%s" % (ty, nm, m.group(3))
    elif re.search(r"\[[^\]]*\]$", nm):
        decl = "%s %s" % (ty, nm)
    else:
        # Some IR producers write the array suffix on the ctype, e.g.
        # ('off', 'uint32_t[86]').  Move it onto the declarator.
        m = re.match(r"^(.*?)((?:\[[^\]]*\])+)$", ty)
        if m and re.match(r"^[A-Za-z_]\w*$", nm):
            decl = "%s %s%s" % (m.group(1).strip(), nm, m.group(2))
        else:
            decl = "%s %s" % (ty, nm)
    return decl + ";"


def _state_fields(named) -> list[tuple[str, str]]:
    fields = []
    for item in getattr(named, "c_state_fields", None) or []:
        if isinstance(item, (tuple, list)) and len(item) >= 2:
            fields.append((str(item[0]), str(item[1])))
        elif isinstance(item, str):
            m = re.match(r"^\s*([A-Za-z_]\w*)\s*:\s*(.+?)\s*$", item)
            if m:
                fields.append((m.group(1), m.group(2)))
            else:
                fields.append((item, "float"))
    return fields


def _write_reg_lines(L: list[str], flow, manifest: dict) -> None:
    """The loader entry point: apply (register, value) writes to the state.

    Only registers the sample code actually carries get a case; everything
    else (dead GPRs, machine registers resolved at compile time) is ignored.
    """
    s = symbols(manifest)
    p = s["prefix"]
    L.extend([
        "",
        "/* Register writes arrive as 24-bit words; fields hold them sign-extended",
        " * and serial ports keep only their 16 significant bits. */",
        "static inline int32_t %s_nv_sext24(uint32_t v)" % p,
        "{",
        "    v &= 0xFFFFFFu;",
        "    return (v & 0x800000u) ? (int32_t)(v | 0xFF000000u) : (int32_t)v;",
        "}",
        "",
        "static void %s_nv_write_reg(%s *e, uint8_t idx, uint32_t val)"
        % (p, s["state"]),
        "{",
        "    switch (idx) {",
    ])
    for reg, name in sorted(flow.write_cases):
        if reg >= 0xEA:
            L.append("    case 0x%02Xu: e->%s = %s_nv_sext24(val) & -256; break;"
                     % (reg, name, p))
        else:
            L.append("    case 0x%02Xu: e->%s = %s_nv_sext24(val); break;"
                     % (reg, name, p))
    for reg, name, kind in sorted(getattr(flow, "mem_write_cases", []) or []):
        if kind == "flags":
            mask = "0xF8u" if reg == 0xFA else "0xFCu"
            L.append("    case 0x%02Xu: e->%s = (val >> 16) & %s; break;"
                     % (reg, name, mask))
        else:
            L.append("    case 0x%02Xu: e->%s = val & 0xFFFFFFu; break;"
                     % (reg, name))
    L.append("    case 0xF8u: e->dbase = val & 0x%06Xu; break;"
             % flow.dbase_mask)
    L.extend([
        "    default: break;  /* dead in this program */",
        "    }",
        "}",
        "",
        "/* Record load-time register writes, embedded from the firmware record",
        " * so init needs no ROM or program descriptor. */",
        "const dp4_reg_write_t %s_nv_record_writes[] = {" % p,
    ])
    for idx, val in list(manifest.get("record_writes") or []):
        L.append("    { 0x%02X, 0x%06X },  /* r%02X */" % (idx, val, idx))
    L.extend([
        "};",
        "",
        "const int %s_nv_n_record_writes = %d;" % (
            p, len(list(manifest.get("record_writes") or []))),
        "",
    ])
    dram = manifest.get("dram_init")
    if dram:
        words = list(dram["words"])
        L.append("/* OS external-RAM preload (bank 8), dest 0x%04X. */"
                 % int(dram["dest"]))
        L.append("static const uint16_t %s_nv_dram_init[] = {" % p)
        for i in range(0, len(words), 8):
            L.append("    " + ", ".join("0x%04X" % w
                                        for w in words[i:i + 8]) + ",")
        L.extend([
            "};",
            "#define %s_NV_DRAM_DEST 0x%04X" % (p.upper(), int(dram["dest"])),
            "",
        ])
    L.extend([
        "void %s(%s *e)" % (s["init"], s["state"]),
        "{",
        "    int i;",
        "",
        "    memset(e, 0, sizeof(*e));",
        "    memcpy(e->nv_param_block, %s_nv_factory_block, DP4_BLOCK_LEN);" % p,
    ])
    if dram:
        L.extend([
            "    for (i = 0; i < (int)(sizeof(%s_nv_dram_init) /"
            " sizeof(%s_nv_dram_init[0])); i++)" % (p, p),
            "        e->mem[(%s_NV_DRAM_DEST + i) & 0xFFFF] ="
            " (int16_t)%s_nv_dram_init[i];" % (p.upper(), p),
        ])
    L.extend([
        "    for (i = 0; i < %s_nv_n_record_writes; i++)" % p,
        "        %s_nv_write_reg(e, %s_nv_record_writes[i].idx,"
         " %s_nv_record_writes[i].val);" % (p, p, p),
        "}",
        "",
    ])
    L.extend([
        "void %s(%s *e, const dp4_reg_write_t *w, int n)"
        % (s["apply_writes"], s["state"]),
        "{",
        "    int i;",
        "    for (i = 0; i < n; i++)",
        "        %s_nv_write_reg(e, w[i].idx, w[i].val);" % p,
        "}",
        "",
        "void %s(%s *e, const dp4_reg_write_t *w, int n)"
        % (s["apply_params"], s["state"]),
        "{",
        "    %s(e, w, n);" % s["apply_writes"],
        "}",
        "",
        "void %s(%s *e, const dp4_reg_write_t *w, int n)"
        % (s["apply_live"], s["state"]),
        "{",
        "    int i;",
        "    for (i = 0; i < n; i++)",
        "        %s_nv_write_reg(e, w[i].idx, w[i].val);" % p,
        "}",
    ])

# ---------------------------------------------------------------------------
# file emitters
# ---------------------------------------------------------------------------


def emit_native_h(path: str, named, manifest: dict) -> None:
    s = symbols(manifest)
    p = s["prefix"]
    fields = _state_fields(named)
    L = [
        "/* %s native engine - GENERATED by the DP/4 native compiler." % comment(manifest["name"]),
        " * Do not hand-edit: change the IR and regenerate. */",
        "#ifndef %s" % s["guard"],
        "#define %s" % s["guard"],
        "",
        '#include "dp4_types.h"',
        "",
        "#define %s %d" % (s["nstep"], int(manifest["record"]["instructions"])),
        "",
        "typedef struct {",
    ]
    for name, ctype in fields:
        L.append("    " + _field_decl(name, ctype))
    if not fields:
        L.append("    unsigned int unused;  /* no named persistent state */")
    L.extend([
        "    uint8_t nv_param_block[%d];  /* live adapter parameter block */"
             % DP4_BLOCK_LEN,
        "} %s;" % s["state"],
        "",
        "/* Size of one engine state (compile-time constant, for registry",
        " * initialisers and host-side preallocation). */",
        "#define %s_NV_STATE_SIZE sizeof(%s)"
        % (s["up"], s["state"]),
        "#define %s_NV_N_RECORD_WRITES %d"
        % (s["up"], len(list(manifest.get("record_writes") or []))),
        "#define %s_NV_HAS_FACTORY %d"
        % (s["up"], 1 if manifest.get("has_factory") else 0),
        "",
        "/* Record load-time register writes (24-bit words), embedded from the",
        " * firmware record so init needs no ROM or program descriptor. */",
        "extern const dp4_reg_write_t %s_nv_record_writes[];" % p,
        "/* Factory 34-byte algorithm parameter block; has_factory is 0 for",
        " * records without an algorithm-table entry (42/56/57/58). */",
        "extern const uint8_t %s_nv_factory_block[%d];" % (p, DP4_BLOCK_LEN),
        "",
        "void %s(%s *);" % (s["init"], s["state"]),
        "void %s(%s *, const dp4_reg_write_t *, int);"
        % (s["apply_writes"], s["state"]),
        "void %s(%s *, const dp4_reg_write_t *, int);"
        % (s["apply_params"], s["state"]),
        "void %s(%s *, const dp4_reg_write_t *, int);"
        % (s["apply_live"], s["state"]),
        "void %s(%s *, float, float, float *, float *);"
        % (s["process"], s["state"]),
        "/* Held registers as 24-bit words; held[i] is 1 where the engine keeps GPR i. */",
        "void %s(const %s *, uint32_t *words, uint8_t *held);"
        % (s["gprs"], s["state"]),
        "",
        "#endif /* %s */" % s["guard"],
        "",
    ])
    with open(path, "w", newline="\n") as f:
        f.write("\n".join(L))


def emit_native_c(path: str, flow, manifest: dict) -> None:
    s = symbols(manifest)
    p = s["prefix"]
    L = [
        "/* %s native engine - GENERATED by the DP/4 flow compiler, do not edit."
        % comment(manifest["name"]),
        " * One sample is straight-line signal flow: no instruction fetch, no",
        " * pipeline, FIFO or flag model.  Slot numbers appear only in comments. */",
        '#include "native.h"',
        "",
        "#include <string.h>",
        "",
    ]
    L.extend(_c_block_array("%s_nv_factory_block" % s["prefix"],
                            _factory_block(int(manifest["program"])),
                            static=False))
    L.append("")
    L.extend(flow.c_helpers)
    _write_reg_lines(L, flow, manifest)
    L.extend([
        "",
        "static void %s(%s *e, float in_l, float in_r,"
        % (s["run_sample"], s["state"]),
        "                       float *out_l, float *out_r)",
        "{",
    ])
    for line in flow.c_statements:
        L.append("    " + line if line.strip() else "")
    L.extend([
        "}",
        "",
        "void %s(%s *e, float in_l, float in_r,"
        % (s["process"], s["state"]),
        "           float *out_l, float *out_r)",
        "{",
        "    %s(e, in_l, in_r, out_l, out_r);" % s["run_sample"],
        "}",
        "",
        "void %s(const %s *e, uint32_t *words, uint8_t *held)"
        % (s["gprs"], s["state"]),
        "{",
        "    memset(words, 0, 0xC0 * sizeof(*words));",
        "    memset(held, 0, 0xC0);",
    ])
    for reg, name in sorted(flow.write_cases):
        if reg < 0xC0:
            L.append("    words[0x%02X] = (uint32_t)e->%s & 0xFFFFFFu; held[0x%02X] = 1;"
                     % (reg, name, reg))
    L.extend(["}", ""])
    with open(path, "w", newline="\n") as f:
        f.write("\n".join(L))


def _fmt_float(value) -> str:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "0.0f"
    if v != v:
        return "NAN"
    if v == float("inf"):
        return "INFINITY"
    if v == float("-inf"):
        return "-INFINITY"
    text = "%.9g" % v
    if "." not in text and "e" not in text and "E" not in text:
        text += ".0"
    return text + "f"


def _fmt_double(value) -> str:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "0.0"
    if v != v:
        return "NAN"
    if v == float("inf"):
        return "INFINITY"
    if v == float("-inf"):
        return "-INFINITY"
    text = "%.9g" % v
    if "." not in text and "e" not in text and "E" not in text:
        text += ".0"
    return text


def _ui_code(ui) -> int:
    return {"continuous": 0, "stepped": 1, "enum": 2}.get(str(ui), 0)


def _step_rows(entry: dict) -> list[dict]:
    """Display rows for a visible stepped/enum descriptor."""
    labels = entry.get("labels")
    if not labels:
        return []
    values = entry.get("values")
    suffix = entry.get("suffix") or ""
    rows = []
    for i, label in enumerate(labels):
        value = values[i] if values and i < len(values) else float("nan")
        text = ("%s%s" % (label, suffix)) if suffix else str(label)
        rows.append(dict(value=value, label=text, raw=int(entry["min_raw"]) + i))
    return rows


def emit_native_meta_h(path: str, manifest: dict) -> None:
    s = symbols(manifest)
    L = [
        "/* %s native metadata - GENERATED. */" % comment(manifest["name"]),
        "#ifndef %s" % s["meta_guard"],
        "#define %s" % s["meta_guard"],
        "",
        '#include "native_registry.h"',
        '#include "native.h"',
        "",
        "extern const dp4_native_program_t %s;" % s["meta"],
        "",
        "#endif /* %s */" % s["meta_guard"],
        "",
    ]
    with open(path, "w", newline="\n") as f:
        f.write("\n".join(L))


def emit_native_meta_c(path: str, manifest: dict) -> None:
    s = symbols(manifest)
    abi = manifest["abi"]
    generated = manifest["generated"]
    default_wav = abi.get("default_wav")
    L = [
        "/* %s native metadata - GENERATED from %s. */"
        % (comment(manifest["name"]), "manifest.json"),
        '#include "%s"' % os.path.basename(path).replace(".c", ".h"),
        '#include "%s"' % "native_adapter.h",
        "",
        "/* Registry adapter prototypes: definitions live in native_registry.c. */",
        "void *%s(void);" % s["adapter_init"],
        "void %s(void *ctx);" % s["adapter_reset"],
        "void %s(void *ctx, const dp4_reg_write_t *w, int n);" % s["adapter_apply"],
        "void %s(void *ctx, const dp4_reg_write_t *w, int n);"
        % abi["adapter_apply_live"],
        "void %s(void *ctx, float in_l, float in_r," % s["adapter_process"],
        "           float *out_l, float *out_r);",
        "void %s(void *ctx);" % s["adapter_free"],
        "int %s(const void *ctx, uint32_t *words, uint8_t *held);" % s["adapter_gprs"],
        "",
        "const dp4_native_program_t %s = {" % s["meta"],
        "    %d,  /* program */" % int(manifest["program"]),
        "    %s,  /* name */" % c_string(manifest["name"]),
        "    %s,  /* slug */" % c_string(manifest["slug"]),
        "    %s,  /* prefix */" % c_string(manifest["prefix"]),
        "    %s,  /* display_name */" % c_string(manifest["name"]),
        "    %s,  /* default_wav */" % ("NULL" if not default_wav else c_string(default_wav)),
        "    DP4_NATIVE_AVAILABLE,",
        '    "available",',
        "    %d,  /* allow_input */" % int(abi.get("allow_input", 1)),
        "    %s,  /* state_size */" % s["state_size"],
        "    %s,  /* record_writes */" % s["record_writes"],
        "    %s,  /* n_record_writes */" % s["n_record_writes"],
        "    %s,  /* factory_block */" % s["factory_block"],
        "    %s,  /* has_factory */" % s["has_factory"],
        "    dp4_%s_native_adapter_params," % s["slug"],
        "    %d,  /* n_adapter_params */"
        % int(abi.get("adapter_nparams", 0)),
        "    %s," % s["adapter_init"],
        "    %s," % s["adapter_reset"],
        "    %s," % s["adapter_apply"],
        "    %s," % abi["adapter_apply_live"],
        "    %s," % s["adapter_process"],
        "    %s," % s["adapter_free"],
        "    %s," % s["adapter_gprs"],
        "    %s,  /* compiler_version */" % c_string(generated.get("compiler_version", "")),
        "    %d,  /* record_bank */" % int(manifest["record"]["bank"]),
        "    %d,  /* record_offset */"
        % int(str(manifest["record"]["offset"]), 0),
        "    %d,  /* record_instructions */"
        % int(manifest["record"]["instructions"]),
        "};",
        "",
    ]
    with open(path, "w", newline="\n") as f:
        f.write("\n".join(L))


def emit_native_adapter_h(path: str, named, manifest: dict) -> None:
    s = symbols(manifest)
    slug, p = s["slug"], s["prefix"]
    guard = slug.upper() + "_NATIVE_ADAPTER_H"
    api = [
        ("by_index", "const dp4_native_param_desc_t *",
         "(int idx)", "idx"),
        ("by_name", "const dp4_native_param_desc_t *",
         "(const char *name)", "name"),
        ("writes", "int",
         "(const dp4_native_param_desc_t *d, double value, "
         "const uint8_t block[DP4_BLOCK_LEN], dp4_reg_write_t *out, int max)",
         "d, value, block, out, max"),
        ("writes_block", "int",
         "(int index, const uint8_t block[DP4_BLOCK_LEN], "
         "dp4_reg_write_t *out, int max)", "index, block, out, max"),
        ("convert", "uint32_t",
         "(const dp4_native_param_desc_t *d, double value, "
         "const uint8_t block[DP4_BLOCK_LEN])", "d, value, block"),
        ("set_named", "void",
         "(%s *e, const char *name, double value)" % s["state"],
         "e, name, value"),
        ("set_index", "void",
         "(%s *e, int index, double value)" % s["state"],
         "e, index, value"),
        ("set_raw_named", "void",
         "(%s *e, const char *name, int raw)" % s["state"], "e, name, raw"),
        ("set_raw_index", "void",
         "(%s *e, int index, int raw)" % s["state"], "e, index, raw"),
        ("state_block", "const uint8_t *",
         "(const %s *e)" % s["state"], "e"),
        ("set_state_block", "void",
         "(%s *e, const uint8_t block[DP4_BLOCK_LEN])" % s["state"],
         "e, block"),
    ]
    L = [
        "/* %s native live parameter adapter - GENERATED by the DP/4 native compiler." % comment(manifest["name"]),
        " * Do not hand-edit: regenerate.  Scripts and validation data are",
        " * per-program; the parameter VM is shared in dp4/lib/src/native_paramvm.c. */",
        "#ifndef %s" % guard,
        "#define %s" % guard,
        "",
        '#include "dp4_types.h"',
        '#include "native.h"',
        '#include "native_paramvm.h"',
        "",
        "#define %s_NV_ADAPTER_MAX_WRITES 8" % p.upper(),
        "#define %s_NV_ADAPTER_NPARAMS %d"
        % (p.upper(), int(manifest["abi"].get("adapter_nparams", 0))),
        "",
        "extern const dp4_native_param_desc_t dp4_%s_native_adapter_params[];" % slug,
        "extern const int dp4_%s_native_adapter_nparams;" % slug,
        "",
    ]
    for suffix, ret, args, _call in api:
        L.append("%s dp4_%s_native_param_%s%s;"
                 % (ret, slug, suffix, args))
    L.append("")
    L.extend([
        "/* Panel setters take a double (seconds/Hz/0..99); raw setters take the",
        " * clamped block byte/word.  Unprefixed aliases below are local to each",
        " * including translation unit. */"])
    for suffix, ret, args, call in api:
        L.append("static inline %s dp4_native_param_%s%s { return "
                 "dp4_%s_native_param_%s(%s); }"
                 % (ret, suffix, args, slug, suffix, call))
    L.extend(["", "#endif /* %s */" % guard, ""])
    with open(path, "w", newline="\n") as f:
        f.write("\n".join(L))


def emit_native_adapter_c(path: str, named, manifest: dict,
                          table: list[dict] | None = None) -> None:
    """Write the per-program live-parameter data and thin runtime wrappers.

    The generated file contains only firmware scripts, validation metadata and
    descriptor tables.  The VM itself is shared in dp4/lib/src/native_paramvm.c.
    """
    s = symbols(manifest)
    p, slug, state_type = s["prefix"], s["slug"], s["state"]
    program = int(manifest["program"])
    params = list(table or [])

    panel_arrays = []   # (name, panel_to_raw values)
    value_arrays = []   # (name, raw_to_value values)
    step_arrays = []    # (name, step rows)
    entries = adapter_entries(program, params)
    for e in entries:
        e["pname"] = "NULL"
        e["rname"] = "NULL"
        e["step_name"] = "NULL"
        e["step_count"] = 0
        e["script_name"] = ("%s_nv_adapt_script_%02d" % (p, e["index"])
                            if e["visible"] else
                            "%s_nv_adapt_hidden_%02d" % (p, e["record"]))
        if not e["visible"]:
            continue
        if e["panel_to_raw"]:
            e["pname"] = "%s_nv_adapt_panel_%02d" % (p, e["index"])
            panel_arrays.append((e["pname"], list(e["panel_to_raw"])))
        if e["raw_to_value"]:
            e["rname"] = "%s_nv_adapt_values_%02d" % (p, e["index"])
            value_arrays.append((e["rname"], list(e["raw_to_value"])))
        rows = _step_rows(e)
        if rows:
            e["step_name"] = "%s_nv_adapt_steps_%02d" % (p, e["index"])
            e["step_count"] = len(rows)
            step_arrays.append((e["step_name"], rows))

    L = [
        "/* %s native live parameter adapter - GENERATED by the DP/4 native compiler."
        % comment(manifest["name"]),
        " * Do not hand-edit: regenerate.  Scripts and validation data are",
        " * per-program; the parameter VM is shared in dp4/lib/src/native_paramvm.c. */",
        '#include "native_adapter.h"',
        "",
        "#include <math.h>",
        "#include <string.h>",
        "",
    ]
    for arr_name, values in panel_arrays:
        L.append("static const uint16_t %s[] = { %s };"
                 % (arr_name, ", ".join(str(int(v)) for v in values)))
    for arr_name, values in value_arrays:
        L.append("static const float %s[] = { %s };"
                 % (arr_name, ", ".join(_fmt_float(v) for v in values)))
    for arr_name, rows in step_arrays:
        L.append("static const dp4_native_param_step %s[] = {" % arr_name)
        for step in rows:
            L.append("    { %s, %s, %d },"
                     % (_fmt_double(step["value"]),
                        c_string(step["label"]), int(step["raw"])))
        L.append("};")
    for e in entries:
        L.append("static const uint8_t %s[] = { %s };  /* %s */"
                 % (e["script_name"],
                    ", ".join("0x%02X" % b for b in e["script"]), e["name"]))
    L.append("")

    L.append("const dp4_native_param_desc_t dp4_%s_native_adapter_params[] = {" % slug)
    for e in entries:
        unit = c_string(e["unit"]) if e.get("unit") else "NULL"
        zero = (c_string(e["zero_label"]) if e.get("zero_label") else "NULL")
        L.append(
            "    { %s, %d, %d, %d, %d, %d, %d, %d, %s, %s, %d, %d, "
            "%d, %s, %s, %d, %d, %s, %s, %s, %s, %s, %d, %d, %s, %d },"
            % (c_string(e["name"]), e["index"], 8,
               e["off"], e["nbytes"], e["kind"], e["min_raw"], e["max_raw"],
               e["pname"], e["rname"], e["min_panel"], e["max_panel"],
               e["visible"], c_string(e["range_text"]), e["script_name"],
               len(e["script"]), _ui_code(e.get("ui")), unit,
               _fmt_double(e.get("min_value", 0.0)),
               _fmt_double(e.get("max_value", 0.0)),
               _fmt_double(e.get("value_step", 0.0)), e["step_name"],
               e["step_count"], int(e.get("inf_step", -1)), zero,
               int(e.get("default_index", -1))))
    L.extend([
        "};",
        "",
        "const int dp4_%s_native_adapter_nparams = %d;" % (slug, len(entries)),
        "",
    ])

    api_body = [
        ("by_index", "const dp4_native_param_desc_t *",
         "(int idx)",
         ["    int i;",
          "    if (idx < 0) return NULL;",
          "    for (i = 0; i < dp4_%s_native_adapter_nparams; i++)" % slug,
          "        if (dp4_%s_native_adapter_params[i].visible &&" % slug,
          "            dp4_%s_native_adapter_params[i].index == idx)" % slug,
          "            return &dp4_%s_native_adapter_params[i];" % slug,
          "    return NULL;"]),
        ("by_name", "const dp4_native_param_desc_t *",
         "(const char *name)",
         ["    int i;",
          "    if (!name) return NULL;",
          "    for (i = 0; i < dp4_%s_native_adapter_nparams; i++)" % slug,
          "        if (dp4_%s_native_adapter_params[i].visible &&" % slug,
          "            strcmp(name, dp4_%s_native_adapter_params[i].name) == 0)" % slug,
          "            return &dp4_%s_native_adapter_params[i];" % slug,
          "    return NULL;"]),
        ("writes_block", "int",
         "(int index, const uint8_t block[DP4_BLOCK_LEN], dp4_reg_write_t *out, int max)",
         ["    const dp4_native_param_desc_t *d = dp4_%s_native_param_by_index(index);" % slug,
          "    if (!d) return 0;",
          "    return dp4_native_vm_eval(d, block, out, max);"]),
    ]
    for suffix, ret, args, body in api_body:
        L.append("%s dp4_%s_native_param_%s%s" % (ret, slug, suffix, args))
        L.append("{")
        L.extend(body)
        L.append("}")
        L.append("")

    L.extend([
        "int dp4_%s_native_param_writes(const dp4_native_param_desc_t *d," % slug,
        "                                   double value,",
        "                               const uint8_t block[DP4_BLOCK_LEN],",
        "                               dp4_reg_write_t *out, int max)",
        "{",
        "    return dp4_native_vm_writes(d, value, block, out, max);",
        "}",
        "",
        "uint32_t dp4_%s_native_param_convert(const dp4_native_param_desc_t *d," % slug,
        "                                     double value,",
        "                                     const uint8_t block[DP4_BLOCK_LEN])",
        "{",
        "    return dp4_native_vm_convert(d, value, block);",
        "}",
        "",
        "const uint8_t *dp4_%s_native_param_state_block(const %s *e)" % (slug, state_type),
        "{",
        "    return e ? e->nv_param_block : NULL;",
        "}",
        "",
        "void dp4_%s_native_param_set_state_block(%s *e," % (slug, state_type),
        "                                         const uint8_t block[DP4_BLOCK_LEN])",
        "{",
        "    if (e && block) memcpy(e->nv_param_block, block, DP4_BLOCK_LEN);",
        "}",
        "",
    ])

    for suffix, lookup in (
            ("set_named", "d = dp4_%s_native_param_by_name(name);" % slug),
            ("set_index", "d = dp4_%s_native_param_by_index(index);" % slug),
            ("set_raw_named", "d = dp4_%s_native_param_by_name(name);" % slug),
            ("set_raw_index", "d = dp4_%s_native_param_by_index(index);" % slug)):
        raw_mode = 1 if suffix.startswith("set_raw") else 0
        arg = "const char *name" if "named" in suffix else "int index"
        val = "raw" if raw_mode else "value"
        val_type = "int" if raw_mode else "double"
        L.extend([
            "void dp4_%s_native_param_%s(%s *e, %s, %s %s)"
            % (slug, suffix, state_type, arg, val_type, val),
            "{",
            "    const dp4_native_param_desc_t *d;",
            "    if (!e) return;",
            "    " + lookup,
            "    if (!d) return;",
            "    dp4_native_vm_set(e, (dp4_native_vm_apply_fn)%s," % s["apply_live"],
            "                       d, %s, %d, e->nv_param_block);" % (val, raw_mode),
            "}",
            "",
        ])

    with open(path, "w", newline="\n") as f:
        f.write("\n".join(L))
def emit_all(outdir: str, named, manifest: dict,
             table: list[dict] | None = None) -> list[str]:
    """Write the six generated C files of one program group (manifest is separate)."""
    if os.path.isdir(outdir) and not os.path.isdir(outdir):
        raise SystemExit("output path is not a directory: %s" % outdir)
    os.makedirs(outdir, exist_ok=True)
    paths = [
        os.path.join(outdir, "native.h"),
        os.path.join(outdir, "native.c"),
        os.path.join(outdir, "native_meta.h"),
        os.path.join(outdir, "native_meta.c"),
        os.path.join(outdir, "native_adapter.h"),
        os.path.join(outdir, "native_adapter.c"),
    ]
    emit_native_h(paths[0], named, manifest)
    emit_native_c(paths[1], named, manifest)
    emit_native_meta_h(paths[2], manifest)
    emit_native_meta_c(paths[3], manifest)
    emit_native_adapter_h(paths[4], named, manifest)
    emit_native_adapter_c(paths[5], named, manifest, table)
    return paths
