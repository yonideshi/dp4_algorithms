#!/usr/bin/env python3
"""Generic DP/4 parameter and preset inspector (library form).

Decodes two ROM structures:

  * Per-program parameter records in the OS image.  A descriptor page points
    at a table of 16-bit parameter-record pointers; each record encodes flags,
    type, min/max (or table descriptor), block offset, label pointer, and a
    NUL-terminated parameter-VM script.

  * Preset banks in the ucode image.  Length-prefixed records contain a
    16-byte name and one 34-byte Algorithm Parameter Block per unit.

Usage (CLI entry point):
    python3 dp4/tools/extract/params.py --program 1
    python3 dp4/tools/extract/params.py --preset "Large Plate Rev"
    python3 dp4/tools/extract/params.py --preset 0x66
    python3 dp4/tools/extract/params.py --list-presets --slot 5
    python3 dp4/tools/extract/params.py --emit-block "Large Plate Rev" /tmp/lp.blk --unit 0
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import Any

from lib.compiler.native.inputs.paths import ROOT, OS_PATH, UC_PATH

OS_BASE = 0x8000
OS_DESC_TABLE = 0x4ECB
OS_NAME_TABLE = 0x4F4B
OS_PROGRAM_COUNT = 62

# DP/4+ SysEx PosFrac display curve (internal 0..128 -> panel 0..99).
FRAC = [
    0, 1, 1, 2, 3, 4, 4, 5, 6, 7, 8, 8, 9, 10, 11, 12,
    12, 13, 14, 15, 15, 16, 17, 18, 19, 19, 20, 21, 22, 22, 23, 24,
    25, 26, 26, 27, 28, 29, 29, 30, 31, 32, 33, 33, 34, 35, 36, 36,
    37, 38, 39, 40, 40, 41, 42, 43, 44, 44, 45, 46, 47, 47, 48, 49,
    50, 51, 51, 52, 53, 54, 54, 55, 56, 57, 58, 58, 59, 60, 61, 62,
    62, 63, 64, 65, 65, 66, 67, 68, 69, 69, 70, 71, 72, 72, 73, 74,
    75, 76, 76, 77, 78, 79, 79, 80, 81, 82, 83, 83, 84, 85, 86, 86,
    87, 88, 89, 90, 90, 91, 92, 93, 94, 94, 95, 96, 97, 97, 98, 99,
    99,
]

TYPE_NAME = {
    0x00: "PositiveInt",
    0x01: "SignedByte",
    0x02: "PositiveFrac",
    0x03: "SignedFrac",
    0x04: "Word/selector",
    0x06: "Word16",
    0x11: "ModSource",
    0x12: "Word16Hz",
    0x14: "ModDestination",
    0x15: "Table",
    0x49: "HiddenDerived",
}


def signed_byte(v: int) -> int:
    """Two's-complement interpretation of one raw byte."""
    return v - 256 if v >= 0x80 else v


def load(path: str) -> bytes:
    try:
        with open(path, "rb") as f:
            return f.read()
    except FileNotFoundError as e:
        name = os.path.basename(path)
        raise SystemExit(
            f"{name} not found at {path}. Provide --rom-dir or DP4_ROM_DIR "
            f"pointing to a directory containing your DP4 ROM images "
            f"(DP4_V115_ucode.bin and DP4_V115_os.bin). "
            f"This repository does not include proprietary firmware ROMs."
        ) from e


def word_be(d: bytes, i: int) -> int:
    return (d[i] << 8) | d[i + 1]


u16 = word_be


def disp_frac(v: int) -> int:
    """Display a PosFrac/SignedFrac internal value (-128..127)."""
    v &= 0xFF
    if v < 0x80:
        return FRAC[v]
    return -FRAC[256 - v]


def program_name(osb: bytes, slot: int) -> str | None:
    if not (0 <= slot < OS_PROGRAM_COUNT):
        return None
    off = OS_NAME_TABLE + 14 * slot
    raw = osb[off:off + 14]
    if len(raw) != 14:
        return None
    return raw.decode("latin1", "replace").rstrip("\x00 ").strip()


def program_names(osb: bytes) -> list[str]:
    return [program_name(osb, i) or "" for i in range(OS_PROGRAM_COUNT)]


def parse_descriptor(osb: bytes, program: int):
    """Return (descriptor_cpu, param_cpu, byte6, ucode_ptr, bank, pointers)."""
    tbl = OS_DESC_TABLE - OS_BASE
    ptr = word_be(osb, tbl + 2 * program)
    page = ptr - OS_BASE
    if page < 0 or page + 12 > len(osb):
        raise ValueError("bad descriptor for program %d" % program)
    param = word_be(osb, page + 4)
    byte6 = osb[page + 6]
    ucode = word_be(osb, page + 7)
    bank = osb[page + 9]
    poff = param - OS_BASE
    pointers = []
    for k in range(0, 64, 2):
        if poff + k + 2 > len(osb):
            break
        v = word_be(osb, poff + k)
        if not (0x8000 <= v <= 0xFFFF):
            break
        pointers.append(v)
    return ptr, param, byte6, ucode, bank, pointers


def table_descriptor(osb: bytes, ptr: int) -> tuple[int, int, int]:
    e = ptr - OS_BASE
    if e < 0 or e + 4 > len(osb):
        raise ValueError("table descriptor 0x%04X outside OS image" % ptr)
    return word_be(osb, e), osb[e + 2], osb[e + 3]


def read_table_entries(tptr: int, field: int, maxidx: int,
                       uc: bytes, osb: bytes, bank: int = 10) -> list[str]:
    """Read a fixed-width table; OS pointers win regardless of ``bank``.

    The 0x11/0x15 tables live in ucode bank 10; 0x04 selector tables live in
    bank 7 (OS 0xA8F1 reads the descriptor at record+2 and indexes it with the
    field size/max index at +2/+3 of that descriptor).  A few 0x04 tables are
    actually OS ROM pointers (for example the 62 program names at 0xCF4B).
    """
    if tptr >= OS_BASE:
        base, data = tptr - OS_BASE, osb
    else:
        base, data = bank * 0x2000 + (tptr - 0x2000), uc
    out = []
    for i in range(maxidx + 1):
        off = base + i * field
        raw = data[off:off + field]
        if len(raw) < field:
            out.append("<truncated>")
            continue
        s = raw.decode("ascii", "replace").strip()
        if s.endswith("."):
            s += "0"
        out.append(s)
    return out


def _text_byte(addr: int, uc: bytes, osb: bytes):
    if 0x2000 <= addr < 0x4000:
        return uc[7 * 0x2000 + (addr - 0x2000)]
    if addr >= OS_BASE:
        off = addr - OS_BASE
        if off < len(osb):
            return osb[off]
    return None


def read_template(addr: int, uc: bytes, osb: bytes, depth: int = 0) -> str | None:
    """Read a bank-7 / OS-ROM label template chain, or None for RAM/runtime."""
    if depth > 8 or _text_byte(addr, uc, osb) is None:
        return None
    out = []
    a = addr
    for _ in range(256):
        c = _text_byte(a, uc, osb)
        if c is None:
            return "".join(out)
        a += 1
        if c == 0x9F:
            break
        if c == 0x9E:
            hi = _text_byte(a, uc, osb)
            lo = _text_byte(a + 1, uc, osb)
            if hi is None or lo is None:
                break
            a += 2
            frag = read_template((hi << 8) | lo, uc, osb, depth + 1)
            if frag:
                out.append(frag)
            continue
        if 0x20 <= c < 0x7F:
            out.append(chr(c))
        else:
            out.append("{%02X}" % c)
    return "".join(out)


def clean_label(text: str | None) -> str | None:
    if not text:
        return None
    out = []
    i = 0
    while i < len(text):
        if text[i] == "{":
            j = text.find("}", i)
            out.append(" ")
            i = len(text) if j < 0 else j + 1
            continue
        out.append(text[i])
        i += 1
    s = " ".join("".join(out).split())
    return s or None


def script_summary(script: bytes) -> str:
    if not script:
        return "empty"
    if script == b"\x00":
        return "empty (no VM writes)"
    ops = " ".join("%02X" % b for b in script[:24])
    if len(script) > 24:
        ops += " ..."
    return ops


def parse_param_record(osb: bytes, uc: bytes, rec_cpu: int,
                       ordered_ptrs: list[int] | None = None) -> dict[str, Any]:
    e = rec_cpu - OS_BASE
    hdr = osb[e:e + 8]
    if len(hdr) != 8:
        raise ValueError("record 0x%04X outside OS image" % rec_cpu)
    flags, rtype = hdr[0], hdr[1]
    f23 = word_be(hdr, 2)
    block_off = word_be(hdr, 4)
    label_ptr = word_be(hdr, 6)

    tbl = None
    tdesc = None
    lo = hi = None
    lo_raw = hi_raw = None
    signed = rtype == 0x03
    hidden = False
    if rtype == 0x06:
        lo, hi = 0, f23
        lo_raw, hi_raw = 0, f23
        size = 2
    elif rtype == 0x01:
        # OS 0xAAC7 dispatches type 1 to the signed decimal printer at
        # 0xAC0C (BPL/NEGB), so bytes 2/3 are signed endpoints: e.g.
        # 0xD0,0x18 is -48..24 dB.
        lo_raw, hi_raw = hdr[2], hdr[3]
        lo, hi = signed_byte(lo_raw), signed_byte(hi_raw)
        signed = True
        size = 1
    elif rtype == 0x12:
        # Types 0x06 and 0x12 share the OS path at 0xAAE4: the endpoint is
        # the big-endian word at record+2 (0x270F = 9999 Hz), printed as a
        # decimal word by 0xAC51.
        lo, hi = 0, f23
        lo_raw, hi_raw = 0, f23
        size = 2
    elif rtype in (0x00, 0x02, 0x03):
        lo, hi = hdr[2], hdr[3]
        lo_raw, hi_raw = lo, hi
        size = 1
    elif rtype == 0x14:
        lo, hi = 0, f23
        lo_raw, hi_raw = 0, f23
        size = 1
    elif rtype in (0x11, 0x15):
        # Numeric/mod tables (bank 10); OS pointers override the bank.
        tptr, field, maxidx = table_descriptor(osb, f23)
        bank = 10
        tdesc = dict(pointer=f23, table=tptr, field_size=field,
                     max_index=maxidx, bank=bank)
        tbl = read_table_entries(tptr, field, maxidx, uc, osb, bank=bank)
        lo, hi = 0, maxidx
        lo_raw, hi_raw = 0, maxidx
        size = 1
    elif rtype == 0x04:
        # OS 0xA8F1: types 0x04 and 0x15 share the selector/table path.
        # The word at record+2 points at a 4-byte descriptor
        # (u16 table_ptr, u8 field_size, u8 max_index); selector text is in
        # ucode bank 7, except OS pointers such as the 62 program names.
        tptr, field, maxidx = table_descriptor(osb, f23)
        bank = 7 if tptr < OS_BASE else None
        tdesc = dict(pointer=f23, table=tptr, field_size=field,
                     max_index=maxidx, bank=bank)
        tbl = read_table_entries(tptr, field, maxidx, uc, osb, bank=bank or 10)
        lo, hi = 0, maxidx
        lo_raw, hi_raw = 0, maxidx
        size = 1
    elif rtype == 0x49:
        # Hidden/derived record (flags 0x30, no VM script).  The +4 word is
        # not a block byte: it addresses an OS table descriptor, e.g.
        # GainChange at 0xE8C3 -> 0xE8D9 = table 0x2D62/5/16.  Keep the
        # record so algorithm indices stay contiguous, but give it no panel
        # byte.  The signed endpoints at +2/+3 describe its derived value.
        hidden = True
        try:
            tptr, field, maxidx = table_descriptor(osb, block_off)
        except ValueError:
            tptr = None
        if tptr is not None:
            bank = 10
            tdesc = dict(pointer=block_off, table=tptr, field_size=field,
                         max_index=maxidx, bank=bank)
            tbl = read_table_entries(tptr, field, maxidx, uc, osb, bank=bank)
        lo_raw, hi_raw = hdr[2], hdr[3]
        lo, hi = signed_byte(lo_raw), signed_byte(hi_raw)
        signed = True
        size = 0
    else:
        lo, hi = hdr[2], hdr[3]
        lo_raw, hi_raw = lo, hi
        size = 1

    script_start = rec_cpu + 8
    bound = script_start + 128
    if ordered_ptrs:
        nxt = [p for p in ordered_ptrs if p > rec_cpu]
        if nxt:
            bound = min(bound, nxt[0])
    bound = min(bound, OS_BASE + len(osb))
    blob = osb[script_start - OS_BASE:bound - OS_BASE]
    z = blob.find(b"\x00")
    script = blob if z < 0 else blob[:z + 1]

    label = clean_label(read_template(label_ptr, uc, osb))
    lo_s = lo - 256 if signed and lo is not None and lo >= 0x80 else lo
    hi_s = hi - 256 if signed and hi is not None and hi >= 0x80 else hi
    return dict(
        record_cpu=rec_cpu,
        flags=flags,
        type=rtype,
        type_name=TYPE_NAME.get(rtype, "type 0x%02X" % rtype),
        f23=f23,
        min=lo_s, max=hi_s,
        min_raw=lo_raw, max_raw=hi_raw,
        signed=signed,
        hidden=hidden,
        block_offset=block_off,
        block_bytes=size,
        label_pointer=label_ptr,
        label=label,
        script=script,
        script_hex=script.hex(" "),
        script_summary=script_summary(script),
        table=tdesc,
        table_entries=tbl,
    )


def decode_program(osb: bytes, uc: bytes, program: int) -> dict[str, Any]:
    ptr, param, b6, ucode, bank, pointers = parse_descriptor(osb, program)
    count = b6 + 1
    pointers = pointers[:count]
    ordered = sorted(pointers)
    records = []
    for k, rec_cpu in enumerate(pointers, 1):
        r = parse_param_record(osb, uc, rec_cpu, ordered)
        r["index"] = k
        records.append(r)
    return dict(
        program=program,
        name=program_name(osb, program),
        descriptor=ptr,
        parameter_list=param,
        parameter_count=count,
        ucode_ptr=ucode,
        bank=bank,
        record_offset=bank * 0x2000 + (ucode - 0x2000),
        records=records,
    )


# --------------------------------------------------------------------------- #
# Presets
# --------------------------------------------------------------------------- #

PRESET_BANK_SIZE = 0x2000
PRESET_UNITS = {51: 1, 87: 2, 158: 4}


def _preset_record(d: bytes, i: int) -> tuple[int, int] | None:
    """Return (record_end, units) for a structurally valid preset at ``d[i]``."""
    n = len(d)
    if i < 0 or i >= n:
        return None
    size = d[i]
    units = PRESET_UNITS.get(size)
    if units is None:
        return None
    if i + 17 > n:
        return None
    name = d[i + 1:i + 17]
    if any(not (32 <= c < 127) for c in name):
        return None
    end = i + size
    if end > n or end <= i + 17:
        return None
    if 17 + 34 * units > size:
        return None
    return end, units


def scan_presets(d: bytes) -> list[dict]:
    """Find the length-prefixed preset tables (1U/2U/4U).

    The records are contiguous within a bank, so walking each 8 KiB bank from
    its start both finds the real tables (ucode banks 0, 1, 11 and 12 in
    V1.15) and rejects the isolated length-51 lookalikes embedded in display
    strings.  Block byte 0 is the selected program slot for an active unit;
    4U records may carry 0x7F (or stale bytes) in unused unit blocks, so it is
    not used as a record filter.
    """
    out = []
    n = len(d)
    for base in range(0, n, PRESET_BANK_SIZE):
        i = base
        while True:
            rec = _preset_record(d, i)
            if rec is None:
                break
            end, units = rec
            blocks = [d[i + 17 + 34 * u:i + 17 + 34 * (u + 1)]
                      for u in range(units)]
            out.append(dict(
                offset=i,
                size=d[i],
                name=d[i + 1:i + 17].decode("ascii", "replace").rstrip(),
                blocks=blocks,
            ))
            i = end
    return out


def parse_preset_spec(spec: str) -> tuple[str, int | str]:
    spec = spec.strip()
    if spec.lower().startswith("0x") or spec.isdigit():
        return "offset", int(spec, 0)
    return "name", spec


def find_preset(presets: list[dict], spec: str) -> dict:
    kind, val = parse_preset_spec(spec)
    if kind == "offset":
        for p in presets:
            if p["offset"] == val:
                return p
        raise ValueError("no preset at ROM offset 0x%05X" % val)
    low = str(val).lower()
    for p in presets:
        if p["name"].lower() == low:
            return p
    # fallback: substring unique match
    matches = [p for p in presets if low in p["name"].lower()]
    if len(matches) == 1:
        return matches[0]
    if matches:
        names = ", ".join(repr(p["name"]) for p in matches[:8])
        raise ValueError("ambiguous preset %r; matches: %s" % (spec, names))
    raise ValueError("no preset named %r" % spec)


def display_for_raw(rec: dict[str, Any], raw: int) -> str:
    rtype = rec["type"]
    tbl = rec.get("table_entries")
    if rtype == 0x00:
        return "%d" % raw
    if rtype == 0x01:
        d = signed_byte(raw)
        return ("%+d" % d) if d > 0 else "%d" % d
    if rtype == 0x02:
        return "%d" % disp_frac(raw)
    if rtype == 0x03:
        d = disp_frac(raw)
        return ("%+d" % d) if d > 0 else "%d" % d
    if rtype in (0x06, 0x12):
        return "%d" % raw
    if rtype in (0x04, 0x11, 0x15):
        if tbl and 0 <= raw < len(tbl):
            return tbl[raw]
        if rtype == 0x11:
            return "src %d" % raw
        return "idx %d" % raw
    if rtype == 0x14:
        return "dest %d" % raw
    if rtype == 0x49:
        return "-"
    return "%d" % raw


def raw_from_block(block: bytes, rec: dict[str, Any]) -> int | None:
    if rec.get("hidden") or rec["block_bytes"] <= 0:
        return None
    off = rec["block_offset"]
    size = rec["block_bytes"]
    if off + size > len(block):
        return None
    if size == 2:
        return word_be(block, off)
    return block[off]


def decode_block_with_records(block: bytes, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_off: dict[int, list[dict[str, Any]]] = {}
    for r in records:
        # A hidden/derived record's +4 word addresses an OS table descriptor,
        # not a byte in the 34-byte Algorithm Parameter Block.
        if r.get("hidden") or r["block_bytes"] <= 0:
            continue
        by_off.setdefault(r["block_offset"], []).append(r)

    out = []
    covered = set()
    for off in range(len(block)):
        if off in covered:
            continue
        recs = by_off.get(off, [])
        rec = recs[0] if recs else None
        if rec is not None and rec["block_bytes"] == 2 and off + 1 < len(block):
            raw = word_be(block, off)
            covered.add(off)
            covered.add(off + 1)
            out.append(dict(
                offset=off, size=2, raw=raw, raw_hex="0x%04X" % raw,
                display=display_for_raw(rec, raw),
                record_index=rec["index"], label=rec.get("label"),
                type=rec["type_name"], range=_range_text(rec),
                mapped=True,
            ))
            continue
        raw = block[off]
        covered.add(off)
        if rec is not None:
            out.append(dict(
                offset=off, size=1, raw=raw, raw_hex="0x%02X" % raw,
                display=display_for_raw(rec, raw),
                record_index=rec["index"], label=rec.get("label"),
                type=rec["type_name"], range=_range_text(rec),
                mapped=True,
            ))
        else:
            out.append(dict(
                offset=off, size=1, raw=raw, raw_hex="0x%02X" % raw,
                display="%d" % raw,
                record_index=None, label=None,
                type="unmapped", range=None,
                mapped=False,
            ))
    return out


def _range_text(rec: dict[str, Any]) -> str:
    lo, hi = rec.get("min_raw"), rec.get("max_raw")
    rtype = rec["type"]
    if rec.get("hidden"):
        return "-"
    if lo is None or hi is None:
        return "-"
    if rtype in (0x01, 0x49):
        return "%d..%d" % (rec["min"], rec["max"])
    if rtype == 0x03:
        lo_s = lo - 256 if lo >= 0x80 else lo
        hi_s = hi - 256 if hi >= 0x80 else hi
        return "%d..%d (disp %+d..%+d)" % (lo_s, hi_s, disp_frac(lo), disp_frac(hi))
    if rtype == 0x02:
        return "%d..%d (disp %d..%d)" % (lo, hi, disp_frac(lo), disp_frac(hi))
    if rtype in (0x04, 0x11, 0x15) and rec.get("table_entries"):
        tbl = rec["table_entries"]
        lo_d = tbl[lo] if 0 <= lo < len(tbl) else str(lo)
        hi_d = tbl[hi] if 0 <= hi < len(tbl) else str(hi)
        return "%d..%d (%s..%s)" % (lo, hi, lo_d, hi_d)
    return "%d..%d" % (lo, hi)


# --------------------------------------------------------------------------- #
# CLI rendering
# --------------------------------------------------------------------------- #

def print_program(doc: dict[str, Any], uc: bytes, osb: bytes) -> None:
    print("program %d%s" % (doc["program"],
                            (" (%s)" % doc["name"]) if doc.get("name") else ""))
    print("  descriptor     0x%04X" % doc["descriptor"])
    print("  parameter list 0x%04X  (%d entries, count byte %d)"
          % (doc["parameter_list"], doc["parameter_count"], doc["parameter_count"] - 1))
    print("  ucode record   0x%04X bank %d -> file 0x%06X"
          % (doc["ucode_ptr"], doc["bank"], doc["record_offset"]))
    print("  records:")
    for r in doc["records"]:
        label = r.get("label") or "<no label>"
        rng = _range_text(r)
        tdesc = r.get("table")
        extra = ""
        if tdesc:
            extra = ("  table ptr=0x%04X tbl=0x%04X bank=%s field=%d max=%d"
                     % (tdesc["pointer"], tdesc["table"], tdesc.get("bank"),
                        tdesc["field_size"], tdesc["max_index"]))
        marker = " hidden" if r.get("hidden") else ""
        print("  [%2d] 0x%04X flags=0x%02X type=0x%02X %-12s%s"
              % (r["index"], r["record_cpu"], r["flags"], r["type"],
                 r["type_name"], marker))
        print("       block off=%d size=%d range=%s%s"
              % (r["block_offset"], r["block_bytes"], rng, extra))
        print("       label ptr=0x%04X label=%s"
              % (r["label_pointer"], label))
        print("       script[%d]=%s"
              % (len(r["script"]), r["script_summary"]))
        print("       script bytes: %s" % r["script_hex"])
        entries = r.get("table_entries") or []
        if entries:
            shown = entries[:8]
            text = " | ".join("%d:%s" % (i, e)
                              for i, e in enumerate(shown))
            if len(entries) > len(shown):
                text += " | ... (%d entries)" % len(entries)
            print("       table entries: %s" % text)


def print_preset(preset: dict, osb: bytes, uc: bytes, unit: int | None) -> None:
    names = program_names(osb)
    print("preset '%s' at ROM offset 0x%05X, size %d, %d unit(s)"
          % (preset["name"], preset["offset"], preset["size"], len(preset["blocks"])))
    units = range(len(preset["blocks"])) if unit is None else [unit]
    for u in units:
        if not (0 <= u < len(preset["blocks"])):
            raise ValueError("preset %r has %d unit(s); unit %d out of range"
                             % (preset["name"], len(preset["blocks"]), u))
        blk = preset["blocks"][u]
        slot = blk[0]
        slot_name = names[slot] if slot < len(names) else None
        print("")
        print("  unit %d: algorithm slot %d%s"
              % (u, slot, (" (%s)" % slot_name) if slot_name else ""))
        records = []
        doc = None
        if 0 <= slot < OS_PROGRAM_COUNT:
            try:
                doc = decode_program(osb, uc, slot)
                records = doc["records"]
            except Exception as ex:  # noqa: BLE001
                print("  warning: could not decode program %d records: %s" % (slot, ex))
        decoded = decode_block_with_records(blk, records)
        print("  %-4s %-4s %-6s %-10s %-4s %-28s %-12s %s"
              % ("off", "sz", "raw", "display", "rec", "label", "type", "range"))
        for row in decoded:
            print("  %-4d %-4d %-6s %-10s %-4s %-28s %-12s %s"
                  % (row["offset"], row["size"], row["raw_hex"], row["display"],
                     "-" if row["record_index"] is None else str(row["record_index"]),
                     (row["label"] or "-")[:28], row["type"][:12],
                     row["range"] or "-"))
        if doc is not None:
            print("  (decoded using program %d descriptor 0x%04X, %d records)"
                  % (slot, doc["descriptor"], doc["parameter_count"]))
        else:
            print("  (generic 34-byte decode; no program record mapping)")


def list_presets(presets: list[dict], osb: bytes, slot_filter: int | None) -> None:
    names = program_names(osb)
    for p in presets:
        slots = [b[0] for b in p["blocks"]]
        if slot_filter is not None and slot_filter not in slots:
            continue
        slot_desc = []
        for u, s in enumerate(slots):
            sname = names[s] if s < len(names) else "?"
            slot_desc.append("u%d:%d(%s)" % (u, s, sname))
        print("0x%05X  size=%3d  units=%d  %-16s  %s"
              % (p["offset"], p["size"], len(p["blocks"]), p["name"],
                 ", ".join(slot_desc)))


def emit_block(presets: list[dict], spec: str, path: str, unit: int) -> None:
    p = find_preset(presets, spec)
    if not (0 <= unit < len(p["blocks"])):
        raise ValueError("preset %r has %d unit(s); --unit %d out of range"
                         % (p["name"], len(p["blocks"]), unit))
    blk = p["blocks"][unit]
    with open(path, "wb") as f:
        f.write(blk)
    print("wrote %s: %r unit %d, 34 bytes, algorithm slot %d"
          % (path, p["name"], unit, blk[0]))


def build_argparser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--program", type=int,
                    help="decode OS parameter records for program N")
    ap.add_argument("--preset", metavar="SPEC",
                    help="dump ROM preset by name or ROM offset (0x... or decimal)")
    ap.add_argument("--unit", type=int, default=None,
                    help="preset unit index (default: all units for --preset, 0 for --emit-block)")
    ap.add_argument("--list-presets", action="store_true",
                    help="list ROM presets")
    ap.add_argument("--slot", type=int,
                    help="filter --list-presets to presets containing algorithm slot N")
    ap.add_argument("--emit-block", nargs=2, metavar=("PRESET", "FILE"),
                    help="write one preset unit's 34-byte block to FILE")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_argparser()
    args = ap.parse_args(argv)

    if not (args.program is not None or args.preset or args.list_presets or args.emit_block):
        ap.print_help()
        return 0

    uc = load(UC_PATH)
    osb = load(OS_PATH)
    presets = scan_presets(uc)

    if args.program is not None:
        if not (0 <= args.program < OS_PROGRAM_COUNT):
            ap.error("program must be 0..%d" % (OS_PROGRAM_COUNT - 1))
        doc = decode_program(osb, uc, args.program)
        print_program(doc, uc, osb)

    if args.list_presets:
        list_presets(presets, osb, args.slot)

    if args.preset:
        p = find_preset(presets, args.preset)
        print_preset(p, osb, uc, args.unit)

    if args.emit_block:
        spec, path = args.emit_block
        unit = 0 if args.unit is None else args.unit
        emit_block(presets, spec, path, unit)

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ValueError as e:
        print("firmware params: %s" % e, file=sys.stderr)
        raise SystemExit(2)
