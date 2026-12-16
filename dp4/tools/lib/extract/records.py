#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# Ensoniq DP/4 firmware extractor.
#
# Inputs (in the project root):
#   DP4_V115_ucode.bin   128 KiB algorithm/DSP-program ROM image
#   DP4_V115_os.bin       32 KiB HD63B03 main-CPU OS (program name table)
#
# Outputs (under dp4/out):
#   manifest.json / manifest.csv    one row per DSP program record
#   algorithms.csv                  the 50-entry algorithm table
#   all_disasm.txt                  every program disassembled, one file
#   programs/<nn>_<name>/           per-program dump + disassembly
#   tables/                         OS external-RAM preload blobs + tables.json
#   reverbs/                        reverb subset + structural summary
#
# Record format (reverse-engineered from the OS loader at 0x42BD):
#
#   45 <len:16 BE>  payload[len]                  ; a program record
#   payload := 00 <a> <b> <insn_count:16 LE>      ; info header, ignored by OS
#              ( 01 <n> <first:8>  ( <val:24> <insn:6> )*n
#              | 02 <n> <first:8>  ( <insn:6> )*n
#              | 03 <n> <first:8>  ( <val:24> )*n
#              | 04 <n> <pad>      ( <idx:8> <val:24> )*n
#              )*
#              ff                                ; terminator
#
#   01/02 write instructions (and, for 01, the per-instruction RAM offset GPR)
#   03/04 write GPRs / special registers (DLENGTH, ABASE, BBASE, DBASE, MEMSIZ)
#
# Program -> record mapping is NOT ROM order.  The OS keeps a 62-entry table
# of descriptor-page pointers at CPU 0xCECB (file 0x4ECB in DP4_V115_os.bin).
# Each descriptor page has:
#
#   +0..+3  constant header (cc 08 ...)
#   +4..+5  pointer to the parameter/UI table for this program
#   +6      per-program build/parameter byte
#   +7..+8  16-bit ucode record pointer (0x2000..0x3FFF)
#   +9      ROM bank (3..15)
#
# The record's file offset is:
#
#   bank * 0x2000 + (record_ptr - 0x2000)
#
# The 62 program names live at CPU 0xCF4B (file 0x4F4B), 14 bytes each.
# Descriptor pages are not exhaustive standalone records: several program
# slots intentionally share one record (same code, different coefficients),
# and a few physical records in the ROM are not referenced by any descriptor.
# -----------------------------------------------------------------------------
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil

from lib.compiler.native.inputs.paths import ROOT, OUT, OS_PATH, UC_PATH
from lib.es5510 import decoder as es

# Chain starts, in ROM order.  Walking forward from each yields every record.
CHAIN_STARTS = [0x6000, 0x8000, 0xA000, 0xC000, 0x1121C, 0x151C9, 0x1C000, 0x1E000]

# Authoritative program map in the OS image (file offsets).
OS_DESCRIPTOR_TABLE = 0x4ECB   # 62 x BE16 descriptor-page pointer (CPU view)
OS_NAME_TABLE = 0x4F4B         # 62 x 14-byte ASCII name
OS_PROGRAM_COUNT = 62
OS_BASE = 0x8000               # OS is mapped at CPU 0x8000..0xFFFF

# External-RAM lookup-table preloads.  Descriptor+0x0A points into the bank-8
# ucode window; the OS loader at CPU 0xC938/C9DA streams that record to ESP
# DRAM.  See parse_dram_tables() below.
TABLE_BANK = 8
TABLE_BANK_BASE = TABLE_BANK * 0x2000
WINDOW_BASE = 0x2000
WINDOW_END = 0x4000

# Special-register indices used by 03/04 records.
SPECIAL = {
    0xF4: "MEMSIZ", 0xF5: "DLENGTH", 0xF6: "ABASE", 0xF7: "BBASE",
    0xF8: "DBASE", 0xF9: "SIGREG", 0xFA: "CCR", 0xFB: "CMR",
}


def slug(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")
    return s or "unnamed"


# --------------------------------------------------------------------------- #
# parsing
# --------------------------------------------------------------------------- #
def parse_record(d: bytes, off: int) -> dict | None:
    if off + 3 > len(d) or d[off] != 0x45:
        return None
    declared = int.from_bytes(d[off + 1:off + 3], "big")
    start = off + 3
    end = start + declared
    if end > len(d):
        return None

    x = start
    if x >= end or d[x] != 0x00:
        return None
    header = dict(a=d[x + 1], b=d[x + 2],
                  insn_count=int.from_bytes(d[x + 3:x + 5], "little"))
    segments = [dict(type="00", off=x, length=5, **header)]
    x += 5

    instr: dict[int, bytes] = {}
    gpr: dict[int, int] = {}
    truncated = False

    while x < end:
        t = d[x]
        if t == 0x00:                       # stray header
            segments.append(dict(type="00", off=x, length=5))
            x += 5
        elif t == 0x01:
            n, first = d[x + 1], d[x + 2]
            segments.append(dict(type="01", off=x, n=n, first=first, length=3 + 9 * n))
            for i in range(n):
                o = x + 3 + 9 * i
                gpr[first + i] = int.from_bytes(d[o:o + 3], "big")
                instr[first + i] = d[o + 3:o + 9]
            x += 3 + 9 * n
        elif t == 0x02:
            n, first = d[x + 1], d[x + 2]
            segments.append(dict(type="02", off=x, n=n, first=first, length=3 + 6 * n))
            for i in range(n):
                o = x + 3 + 6 * i
                instr[first + i] = d[o:o + 6]
            x += 3 + 6 * n
        elif t == 0x03:
            n, first = d[x + 1], d[x + 2]
            segments.append(dict(type="03", off=x, n=n, first=first, length=3 + 3 * n))
            for i in range(n):
                o = x + 3 + 3 * i
                gpr[first + i] = int.from_bytes(d[o:o + 3], "big")
            x += 3 + 3 * n
        elif t == 0x04:
            n = d[x + 1]
            segments.append(dict(type="04", off=x, n=n, length=3 + 4 * n))
            for i in range(n):
                o = x + 3 + 4 * i
                gpr[d[o]] = int.from_bytes(d[o + 1:o + 4], "big")
            x += 3 + 4 * n
        elif t == 0xFF:
            segments.append(dict(type="ff", off=x, length=1))
            x += 1
            break
        else:
            truncated = True
            break

    return dict(
        offset=off,
        declared_len=declared,
        end=off + 3 + declared,
        payload_start=start,
        parsed_end=x,
        complete=(x == end),
        truncated=(not (x == end)),
        header=header,
        segments=segments,
        instr=instr,
        gpr=gpr,
        raw=d[off:off + 3 + declared],
    )


def collect_records(d: bytes) -> list[dict]:
    out: list[dict] = []
    for start in CHAIN_STARTS:
        off = start
        while True:
            rec = parse_record(d, off)
            if rec is None:
                break
            out.append(rec)
            nxt = off + 3 + rec["declared_len"]
            if nxt >= len(d) or d[nxt] != 0x45:
                break
            # do not wander into the next chain start
            off = nxt
    return out


def parse_algorithms(d: bytes) -> list[dict]:
    algos = []
    for i in range(50):
        o = i * 51
        name = d[o + 1:o + 17].decode("latin1").rstrip("\x00 ")
        algos.append(dict(index=i, offset=o, name=name,
                          program=d[o + 17],
                          payload=d[o + 18:o + 51]))
    return algos


def record_offset_for(desc_ptr: int, osd: bytes) -> tuple[int | None, int, int, int, int]:
    """Resolve one descriptor page to (file offset, ucode ptr, bank, param ptr, byte6)."""
    page = desc_ptr - OS_BASE
    if page < 0 or page + 10 > len(osd):
        return None, 0, 0, 0, 0
    param = (osd[page + 4] << 8) | osd[page + 5]
    byte6 = osd[page + 6]
    ucode = (osd[page + 7] << 8) | osd[page + 8]
    bank = osd[page + 9]
    if not (0x2000 <= ucode < 0x4000) or bank > 0x0F:
        return None, ucode, bank, param, byte6
    return bank * 0x2000 + (ucode - 0x2000), ucode, bank, param, byte6


def parse_programs(osd: bytes) -> list[dict]:
    """Program-index -> record map, from the OS descriptor table.

    This is the authoritative mapping.  The table order (not the ROM order of
    the records) defines program slots 0..61.
    """
    progs = []
    for k in range(OS_PROGRAM_COUNT):
        o = OS_DESCRIPTOR_TABLE + 2 * k
        desc = (osd[o] << 8) | osd[o + 1]
        name_off = OS_NAME_TABLE + 14 * k
        name_raw = osd[name_off:name_off + 14].decode("latin1").rstrip("\x00 ")
        rec_off, ucode, bank, param, byte6 = record_offset_for(desc, osd)
        progs.append(dict(
            program=k,
            name=name_raw.strip(),
            name_raw=name_raw,
            descriptor=desc,
            descriptor_file_offset=desc - OS_BASE,
            ucode_ptr=ucode,
            bank=bank,
            record_offset=rec_off,
            param_table=param,
            descriptor_byte6=byte6,
        ))
    return progs


def parse_dram_tables(osd: bytes, uc: bytes, programs: list[dict]):
    """Decode the OS external-RAM table preloads.

    The V1.15 program loader (0x88C2 -> 0xC938) reads the pointer at
    ``descriptor + 0x0A`` after selecting ucode bank 8 (0xC948).  At that
    address in the 0x2000..0x3FFF window:

        u16 length_bytes          ; C9DA: end = X + 4 + [X]
        u16 dest_word_address     ; C9DA: [X+2] -> DADR start
        length_bytes of BE u16 words, streamed to ESP DRAM from dest upward
        (0xC95B..0xC97B), then verified by reading them back (0xC98B..0xC9D0)

    A zero pointer means the program reads no preloaded table.  Returns
    ``(unique_tables, problems)``; ``unique_tables`` has one entry per
    distinct (dest, data) blob and programs reference it by ``blob``.
    """
    by_key: dict[tuple[int, bytes], dict] = {}
    tables: list[dict] = []
    problems: list[str] = []

    for pr in programs:
        page = pr["descriptor"] - OS_BASE
        pr["dram_init"] = None
        if page < 0 or page + 0x0C > len(osd):
            problems.append("program %d %r: descriptor 0x%04X is outside the OS image"
                            % (pr["program"], pr["name"], pr["descriptor"]))
            continue
        tptr = (osd[page + 0x0A] << 8) | osd[page + 0x0B]
        if tptr == 0:
            continue
        if not (WINDOW_BASE <= tptr < WINDOW_END):
            problems.append("program %d %r: table pointer 0x%04X is outside "
                            "the ucode window" % (pr["program"], pr["name"], tptr))
            continue
        off = TABLE_BANK_BASE + (tptr - WINDOW_BASE)
        if off + 4 > len(uc):
            problems.append("program %d %r: table descriptor 0x%04X is past "
                            "the ucode image" % (pr["program"], pr["name"], tptr))
            continue
        length = int.from_bytes(uc[off:off + 2], "big")
        dest = int.from_bytes(uc[off + 2:off + 4], "big")
        if length == 0 or length & 1 or off + 4 + length > len(uc):
            problems.append("program %d %r: table descriptor 0x%04X has "
                            "invalid length %d" % (pr["program"], pr["name"],
                                                   tptr, length))
            continue
        words = length // 2
        if dest + words > 0x10000:
            problems.append("program %d %r: table 0x%04X at 0x%04X+%d wraps "
                            "the ESP address space" % (pr["program"], pr["name"],
                                                       tptr, dest, words))
            continue
        data = uc[off + 4:off + 4 + length]
        sha = hashlib.sha256(data).hexdigest()
        key = (dest, data)
        entry = by_key.get(key)
        if entry is None:
            blob = "table_%04x_%dw_%s.bin" % (dest, words, sha[:8])
            entry = dict(dest=dest, length=length, words=words, data=data,
                         sha256=sha, blob=blob, table_ptr=tptr,
                         bank8_file_offset=off, programs=[])
            by_key[key] = entry
            tables.append(entry)
        entry["programs"].append(dict(program=pr["program"], name=pr["name"]))
        pr["dram_init"] = dict(
            table_ptr="0x%04X" % tptr,
            bank8_file_offset="0x%05X" % off,
            dest="0x%04X" % dest,
            dest_word=dest,
            length_bytes=length,
            length_words=words,
            sha256=sha,
            blob=entry["blob"],
        )

    return tables, problems


# --------------------------------------------------------------------------- #
# rendering
# --------------------------------------------------------------------------- #
def insn_range(rec: dict) -> tuple[int, int]:
    if not rec["instr"]:
        return (0, -1)
    return (min(rec["instr"]), max(rec["instr"]))


def code_bytes(rec: dict) -> bytes:
    lo, hi = insn_range(rec)
    return b"".join(rec["instr"].get(i, b"\x00" * 6) for i in range(lo, hi + 1))


def written_regs(word: bytes) -> list[tuple[int, str]]:
    """Registers written by this instruction (ALU/MAC register destinations)."""
    f = es.decode(word)
    select = es.OPERAND_SELECT[f["sel"]]
    out = []
    if f["alu"] == 0xF:                      # END marker: no register write
        return out
    if (select[1] & es.PATH_REG) and not (f["a"] == es.REG_ZERO and (select[1] & es.PATH_DELAY)):
        if f["alu"] != es.ALU_OP_CMP:
            out.append((f["a"], "ALU"))
    if (select[3] & es.PATH_REG) and not (f["c"] == es.REG_ZERO and (select[3] & es.PATH_DELAY)):
        if es._mac_visible(f["mac"], f["c"], f["d"], select):
            out.append((f["c"], "MAC"))
    return out


def ram_ops(rec: dict) -> dict:
    """Classify the RAM activity of a program.

    The ES5510 has an explicit RAM-control field per instruction, but delay
    memory is also touched implicitly when an ALU/MAC destination (or source)
    selects the delay path.
    """
    counts = {"delay_read": 0, "delay_write": 0,
              "table_a_read": 0, "table_a_write": 0,
              "table_b_read": 0, "table_b_write": 0,
              "io_read": 0, "io_write": 0}
    for i in sorted(rec["instr"]):
        f = es.decode(rec["instr"][i])
        alu_src, alu_dst, mac_src, mac_dst = es.OPERAND_SELECT[f["sel"]]
        ram = f["ram"]
        rd = bool((alu_src & es.PATH_DELAY) or (mac_src & es.PATH_DELAY))
        wr = bool((alu_dst & es.PATH_DELAY) or (mac_dst & es.PATH_DELAY))
        if ram == 5:
            rd = True
        elif ram == 1:
            wr = True
        elif ram in (2, 3):
            counts["table_a_read" if ram == 2 else "table_a_write"] += 1
        elif ram == 4:
            counts["table_b_read"] += 1
        elif ram == 6:
            counts["io_read"] += 1
        elif ram == 7:
            counts["io_write"] += 1
        if rd:
            counts["delay_read"] += 1
        if wr:
            counts["delay_write"] += 1
    return {k: v for k, v in counts.items() if v}


def serial_usage(rec: dict) -> list[str]:
    """Serial ports referenced by the instruction stream."""
    used = set()
    for i in sorted(rec["instr"]):
        f = es.decode(rec["instr"][i])
        for reg in (f["a"], f["b"], f["c"], f["d"]):
            if 0xEA <= reg <= 0xF1:  # SER0R..SER3L
                used.add(es.SPECIAL_REG_NAME[reg - 0xEA])
    return sorted(used)


def fmt_reg(idx: int) -> str:
    if idx in SPECIAL:
        return SPECIAL[idx]
    if idx >= 0xEA:
        return es.SPECIAL_REG_NAME[idx - 0xEA]
    return "r%02x" % idx


def render_disasm(rec: dict, prog: int, name: str, desc: dict | None = None) -> str:
    lines = []
    lines.append("; =====================================================================")
    lines.append("; DP/4 program %d  %r" % (prog, name))
    if desc is not None:
        lines.append("; descriptor @ CPU 0x%04X (file 0x%04X)  ucode_ptr=0x%04X  bank=%d"
                     % (desc["descriptor"], desc["descriptor_file_offset"],
                        desc["ucode_ptr"], desc["bank"]))
    lines.append("; record @ 0x%06X   declared length %d (0x%X)   %s"
                 % (rec["offset"], rec["declared_len"], rec["declared_len"],
                    "complete" if rec["complete"] else "TRUNCATED/INCOMPLETE"))
    h = rec["header"]
    lines.append("; info header: 00 %02X %02X %02X %02X   (a=0x%02X b=0x%02X insn_count=%d)"
                 % (h["a"], h["b"], h["insn_count"] & 0xFF, h["insn_count"] >> 8,
                    h["a"], h["b"], h["insn_count"]))
    lo, hi = insn_range(rec)
    lines.append("; instruction indices %d..%d (%d instructions)"
                 % (lo, hi, hi - lo + 1))
    lines.append("; =====================================================================")
    lines.append("; idx  off  gpr       ram   bytes                 disassembly")
    for i in range(lo, hi + 1):
        w = rec["instr"].get(i)
        if w is None:
            continue
        g = rec["gpr"].get(i)
        gtxt = "%06x" % g if g is not None else "------"
        atxt = "%04x" % ((g >> 8) & 0xFFFF) if g is not None else "----"
        mark = "  <END>" if es.is_end(w) else ""
        lines.append("%4d %04x %s   %s  %-18s  %s%s"
                     % (i, i * 6, gtxt, atxt, w.hex(" "),
                        es.disassemble(w, g), mark))
    if not rec["complete"]:
        lines.append("; ---- record truncated at ROM page boundary ----")
    return "\n".join(lines) + "\n"


def render_regs(rec: dict) -> str:
    lines = ["idx   name       value      decimal"]
    for idx in sorted(rec["gpr"]):
        v = rec["gpr"][idx]
        sv = v - (1 << 24) if v & 0x800000 else v
        lines.append("0x%02x  %-9s  0x%06x  %8d"
                     % (idx, fmt_reg(idx), v, sv))
    return "\n".join(lines) + "\n"


def render_record(rec: dict) -> str:
    lines = []
    lines.append("record offset   0x%06X" % rec["offset"])
    lines.append("declared length %d (0x%X)" % (rec["declared_len"], rec["declared_len"]))
    lines.append("payload         0x%06X..0x%06X" % (rec["payload_start"], rec["end"]))
    lines.append("parsed through  0x%06X  (%s)"
                 % (rec["parsed_end"], "ok" if rec["complete"] else "INCOMPLETE"))
    h = rec["header"]
    lines.append("info header     a=0x%02X b=0x%02X insn_count=%d" % (h["a"], h["b"], h["insn_count"]))
    lines.append("")
    lines.append("segments:")
    for s in rec["segments"]:
        if s["type"] in ("01", "02", "03"):
            lines.append("  0x%06X  type %s  n=%d  first_index=%d  (%d bytes)"
                         % (s["off"], s["type"], s["n"], s["first"], s["length"]))
        elif s["type"] == "04":
            lines.append("  0x%06X  type 04  n=%d  (%d bytes)"
                         % (s["off"], s["n"], s["length"]))
        else:
            lines.append("  0x%06X  type %s  (%d bytes)" % (s["off"], s["type"], s["length"]))
    lo, hi = insn_range(rec)
    lines.append("")
    lines.append("instructions     %d..%d" % (lo, hi))
    ro = ram_ops(rec)
    lines.append("ram operations   " + ", ".join("%s=%d" % (k, v) for k, v in ro.items() if v))
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def _resolve_rom_path(name: str, rom_dir: str | None) -> str:
    if rom_dir:
        p = os.path.join(rom_dir, name)
        if os.path.isfile(p):
            return p
        raise SystemExit(
            f"{name} not found in {rom_dir}. Provide --rom-dir pointing to a directory containing "
            f"DP4_V115_os.bin and DP4_V115_ucode.bin. This repository does not include proprietary firmware ROMs.")
    for base in (ROOT, os.getcwd()):
        p = os.path.join(base, name)
        if os.path.isfile(p):
            return p
    env = os.environ.get("DP4_ROM_DIR")
    if env:
        p = os.path.join(env, name)
        if os.path.isfile(p):
            return p
    raise SystemExit(
        f"{name} not found. Provide --rom-dir DIR or set DP4_ROM_DIR to a directory containing "
        f"DP4_V115_os.bin and DP4_V115_ucode.bin. This repository does not include proprietary firmware ROMs.")


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Extract DP/4 ROM records into dp4/out/ (requires user-supplied ROM images).")
    ap.add_argument("--rom-dir", help="Directory containing DP4_V115_os.bin and DP4_V115_ucode.bin")
    args = ap.parse_args()
    uc = open(_resolve_rom_path("DP4_V115_ucode.bin", args.rom_dir), "rb").read()
    osd = open(_resolve_rom_path("DP4_V115_os.bin", args.rom_dir), "rb").read()

    algorithms = parse_algorithms(uc)
    records = collect_records(uc)
    programs = parse_programs(osd)
    by_off = {r["offset"]: r for r in records}

    if len(programs) != OS_PROGRAM_COUNT:
        print("error: parsed %d program descriptors, expected %d"
              % (len(programs), OS_PROGRAM_COUNT))
        return 1

    tables, table_problems = parse_dram_tables(osd, uc, programs)

    # Validate every descriptor before writing anything.
    problems = table_problems
    for pr in programs:
        if pr["record_offset"] is None:
            problems.append("program %d %r: descriptor 0x%04X has no valid record pointer"
                            % (pr["program"], pr["name"], pr["descriptor"]))
        elif pr["record_offset"] not in by_off:
            problems.append("program %d %r: descriptor 0x%04X -> 0x%06X is not a parsed record"
                            % (pr["program"], pr["name"], pr["descriptor"], pr["record_offset"]))
    if problems:
        print("descriptor validation failed:")
        for p in problems:
            print("  " + p)
        return 1

    algo_by_program: dict[int, list[int]] = {}
    for a in algorithms:
        algo_by_program.setdefault(a["program"], []).append(a["index"])

    os.makedirs(OUT, exist_ok=True)
    progdir = os.path.join(OUT, "programs")
    revdir = os.path.join(OUT, "reverbs")
    tabledir = os.path.join(OUT, "tables")
    # Generated trees are rebuilt from scratch so stale ROM-order dirs vanish.
    for d in (progdir, revdir, tabledir):
        if os.path.isdir(d):
            shutil.rmtree(d)
        os.makedirs(d, exist_ok=True)

    # ---- external-RAM lookup tables ---------------------------------------- #
    for t in tables:
        open(os.path.join(tabledir, t["blob"]), "wb").write(t["data"])
    with open(os.path.join(tabledir, "tables.json"), "w") as f:
        json.dump(dict(
            source=os.path.basename(UC_PATH),
            loader="V1.15 OS 0x88C2 -> 0xC938/0xC9DA",
            bank=TABLE_BANK,
            descriptor="u16 length_bytes; u16 dest_word; length_bytes BE u16 words",
            unique_table_count=len(tables),
            tables=[dict(
                blob=t["blob"],
                table_ptr="0x%04X" % t["table_ptr"],
                bank8_file_offset="0x%05X" % t["bank8_file_offset"],
                dest="0x%04X" % t["dest"],
                dest_word=t["dest"],
                length_bytes=t["length"],
                length_words=t["words"],
                sha256=t["sha256"],
                programs=t["programs"],
            ) for t in tables],
            programs=[dict(program=pr["program"], name=pr["name"],
                           dram_init=pr["dram_init"]) for pr in programs],
        ), f, indent=2)

    manifest = []
    all_disasm = []
    seen_code: dict[str, int] = {}

    for pr in programs:
        prog = pr["program"]
        name = pr["name"]
        rec = by_off[pr["record_offset"]]
        code = code_bytes(rec)
        hcode = hashlib.sha256(code).hexdigest()
        dup = seen_code.get(hcode)
        if dup is None:
            seen_code[hcode] = prog
        d = os.path.join(progdir, "%02d_%s" % (prog, slug(name)))
        os.makedirs(d, exist_ok=True)

        open(os.path.join(d, "record.bin"), "wb").write(rec["raw"])
        open(os.path.join(d, "code.bin"), "wb").write(code)
        open(os.path.join(d, "record.txt"), "w").write(render_record(rec))
        open(os.path.join(d, "regs.txt"), "w").write(render_regs(rec))
        text = render_disasm(rec, prog, name, pr)
        open(os.path.join(d, "disasm.txt"), "w").write(text)
        all_disasm.append(text)

        lo, hi = insn_range(rec)
        entry = dict(
            program=prog,
            name=name,
            name_raw=pr["name_raw"],
            algorithm_indices=algo_by_program.get(prog, []),
            descriptor=pr["descriptor"],
            descriptor_hex="0x%04X" % pr["descriptor"],
            descriptor_file_offset="0x%04X" % pr["descriptor_file_offset"],
            ucode_ptr=pr["ucode_ptr"],
            ucode_ptr_hex="0x%04X" % pr["ucode_ptr"],
            record_offset=rec["offset"],
            record_offset_hex="0x%06X" % rec["offset"],
            rom_bank=pr["bank"],
            rom_window_offset="0x%04X" % (pr["ucode_ptr"] - 0x2000),
            param_table="0x%04X" % pr["param_table"],
            descriptor_byte6=pr["descriptor_byte6"],
            declared_len=rec["declared_len"],
            complete=rec["complete"],
            header_a=rec["header"]["a"],
            header_b=rec["header"]["b"],
            header_insn_count=rec["header"]["insn_count"],
            insn_first=lo,
            insn_last=hi,
            insn_count=(hi - lo + 1) if hi >= lo else 0,
            segments=[{k: v for k, v in s.items() if k != "off"} | {"offset": "0x%06X" % s["off"]}
                      for s in rec["segments"]],
            gpr=[dict(index=i, name=fmt_reg(i), value=rec["gpr"][i],
                      value_hex="0x%06X" % rec["gpr"][i]) for i in sorted(rec["gpr"])],
            sha256_record=hashlib.sha256(rec["raw"]).hexdigest(),
            sha256_code=hcode,
            duplicate_of=dup,
            dram_init=pr["dram_init"],
        )
        manifest.append(entry)

    # ---- manifest ---------------------------------------------------------- #
    used_offsets = {by_off[pr["record_offset"]]["offset"] for pr in programs}
    unreferenced = [r for r in records if r["offset"] not in used_offsets]

    with open(os.path.join(OUT, "manifest.json"), "w") as f:
        json.dump(dict(
            source=os.path.basename(UC_PATH),
            os_source=os.path.basename(OS_PATH),
            mapping="OS descriptor table at CPU 0xCECB (file 0x4ECB)",
            descriptor_table="0x%04X" % OS_DESCRIPTOR_TABLE,
            name_table="0x%04X" % OS_NAME_TABLE,
            algorithm_table_count=len(algorithms),
            program_count=len(manifest),
            physical_record_count=len(records),
            referenced_record_count=len(used_offsets),
            unreferenced_records=[
                dict(offset="0x%06X" % r["offset"], declared_len=r["declared_len"],
                     complete=r["complete"],
                     rom_bank=r["offset"] // 0x2000,
                     rom_window_offset="0x%04X" % (r["offset"] % 0x2000))
                for r in unreferenced
            ],
            programs=manifest,
        ), f, indent=2)

    with open(os.path.join(OUT, "manifest.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["program", "name", "descriptor", "ucode_ptr", "rom_bank",
                    "rom_window_offset", "record_offset", "declared_len", "complete",
                    "header_a", "header_b", "header_insn_count", "insn_count",
                    "algorithm_indices", "sha256_record", "sha256_code", "duplicate_of"])
        for m in manifest:
            w.writerow([m["program"], m["name"], m["descriptor_hex"], m["ucode_ptr_hex"],
                        m["rom_bank"], m["rom_window_offset"], m["record_offset_hex"],
                        m["declared_len"], m["complete"], m["header_a"],
                        m["header_b"], m["header_insn_count"], m["insn_count"],
                        " ".join(map(str, m["algorithm_indices"])),
                        m["sha256_record"], m["sha256_code"],
                        "" if m["duplicate_of"] is None else m["duplicate_of"]])

    # ---- algorithm table --------------------------------------------------- #
    with open(os.path.join(OUT, "algorithms.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["algorithm", "name", "table_offset", "program",
                    "program_name", "descriptor", "record_offset", "payload_hex"])
        for a in algorithms:
            p = a["program"]
            if p < len(manifest):
                m = manifest[p]
                pn, desc, ro = m["name"], m["descriptor_hex"], m["record_offset_hex"]
            else:
                pn, desc, ro = "", "", ""
            w.writerow([a["index"], a["name"], "0x%04X" % a["offset"], p,
                        pn, desc, ro, a["payload"].hex()])

    with open(os.path.join(OUT, "all_disasm.txt"), "w") as f:
        f.write("\n".join(all_disasm))

    # ---- plain offsets list ------------------------------------------------ #
    with open(os.path.join(OUT, "OFFSETS.txt"), "w") as f:
        f.write("DP/4 V1.15 DSP programs - OS descriptor map\n")
        f.write("program names and record pointers come from %s\n" % os.path.basename(OS_PATH))
        f.write("(descriptor table file 0x%04X, name table file 0x%04X)\n"
                % (OS_DESCRIPTOR_TABLE, OS_NAME_TABLE))
        f.write("records are in %s\n\n" % os.path.basename(UC_PATH))
        f.write("%-4s %-18s %-8s %-9s %-10s %-6s %-6s %s\n"
                % ("prog", "name", "desc", "ucode", "record", "insns", "len", "note"))
        for m in manifest:
            note = ""
            if not m["complete"]:
                note = "truncated at 8 KiB page boundary"
            if m["duplicate_of"] is not None:
                note = (note + " " if note else "") + "same code as program %d" % m["duplicate_of"]
            f.write("%-4d %-18s %-8s 0x%04X   0x%06X   %-6d %-6d %s\n"
                    % (m["program"], m["name"], m["descriptor_hex"],
                       m["ucode_ptr"], m["record_offset"], m["insn_count"],
                       m["declared_len"], note))

    # ---- unreferenced physical records ------------------------------------- #
    with open(os.path.join(OUT, "unused_records.txt"), "w") as f:
        f.write("Physical DSP records not referenced by any program descriptor.\n\n")
        for r in unreferenced:
            lo, hi = insn_range(r)
            f.write("record 0x%06X  bank %d window 0x%04X  len %d  %s  insns %d..%d\n"
                    % (r["offset"], r["offset"] // 0x2000, r["offset"] % 0x2000,
                       r["declared_len"], "complete" if r["complete"] else "truncated",
                       lo, hi))
            for i in range(lo, min(lo + 6, hi + 1)):
                w = r["instr"].get(i)
                if w is not None:
                    f.write("    %2d  %s  %s\n"
                            % (i, w.hex(" "), es.disassemble(w, r["gpr"].get(i))))
            f.write("\n")

    # ---- old ROM-order -> descriptor-order diff ---------------------------- #
    with open(os.path.join(OUT, "mapping_changes.md"), "w") as f:
        f.write("# Program mapping change: ROM order -> OS descriptor order\n\n")
        f.write("`old` is the record the previous extractor used (Nth physical record\n")
        f.write("in ROM order). `new` is the record the OS descriptor table selects.\n")
        f.write("Program 61 had no entry in the old output.\n\n")
        f.write("| prog | name | old record (ROM order) | new descriptor | new record | changed |\n")
        f.write("|-----:|------|------------------------|----------------|------------|---------|\n")
        changed = same = 0
        for m in manifest:
            p = m["program"]
            old_off = records[p]["offset"] if p < len(records) else None
            ch = old_off != m["record_offset"]
            changed += ch
            same += not ch
            o = "`0x%06X`" % old_off if old_off is not None else "-"
            f.write("| %d | %s | %s | `%s` | `%s` | %s |\n"
                    % (p, m["name"], o, m["descriptor_hex"],
                       m["record_offset_hex"], "**yes**" if ch else "no"))
        f.write("\nChanged: **%d** program slots. Unchanged: **%d**.\n" % (changed, same))

    # ---- reverb report ----------------------------------------------------- #
    rev_programs = [p for p in range(len(programs))
                    if re.search(r"reverb|plate|room", programs[p]["name"], re.I)]
    rev_lines = [
        "# DP/4 V1.15 reverb DSP programs",
        "",
        "Program numbers, names and records are taken from the OS descriptor",
        "table at CPU `0xCECB`, **not** from ROM order. See `../OFFSETS.txt`.",
        "",
        "All values are as programmed by the `03`/`04` records, i.e. 24-bit",
        "fixed point / left-justified delay addresses (the RAM address used by",
        "an instruction is `(gpr >> 8) & 0xffff`).",
        "",
        "| prog | OS name | descriptor | record | bank:off | insns | ENDs | delay rd/wr | tables | serial | MEMSIZ | DLENGTH | ABASE | BBASE | DBASE |",
        "|-----:|---------|-----------|--------|----------|------:|-----:|------------:|--------|--------|--------|---------|-------|-------|-------|",
    ]
    for p in rev_programs:
        pr = programs[p]
        rec = by_off[pr["record_offset"]]
        ro = ram_ops(rec)
        g = rec["gpr"]
        def sv(k):
            v = g.get(k)
            return "-" if v is None else "0x%06X" % v
        tables_used = " ".join("%s:%d" % (k.replace("table_", ""), v) for k, v in ro.items() if k.startswith("table"))
        ends = [i for i in sorted(rec["instr"]) if es.is_end(rec["instr"][i])]
        rev_lines.append("| %d | %s | `0x%04X` | 0x%06X | %d:%04X | %d | %d | %d/%d | %s | %s | %s | %s | %s | %s | %s |"
                         % (p, pr["name"], pr["descriptor"], rec["offset"],
                            pr["bank"], pr["ucode_ptr"] - 0x2000, len(rec["instr"]),
                            len(ends),
                            ro.get("delay_read", 0), ro.get("delay_write", 0),
                            tables_used or "-", ",".join(serial_usage(rec)) or "-",
                            sv(0xF4), sv(0xF5), sv(0xF6), sv(0xF7), sv(0xF8)))
        src = os.path.join(progdir, "%02d_%s" % (p, slug(pr["name"])))
        for fn in ("disasm.txt", "regs.txt", "record.txt"):
            s = os.path.join(src, fn)
            if os.path.exists(s):
                tgt = os.path.join(revdir, "%02d_%s_%s" % (p, slug(pr["name"]), fn))
                open(tgt, "w").write(open(s).read())

        # per-reverb detail
        det = ["# Program %d - %s" % (p, pr["name"]), "",
               "Descriptor: `0x%04X` (file `0x%04X`), ucode pointer `0x%04X`, bank %d"
               % (pr["descriptor"], pr["descriptor_file_offset"], pr["ucode_ptr"], pr["bank"]),
               "",
               "Record: `0x%06X` (bank %d, window offset `0x%04X`), declared length %d"
               % (rec["offset"], pr["bank"], pr["ucode_ptr"] - 0x2000,
                  rec["declared_len"]), ""]
        ends = [i for i in sorted(rec["instr"]) if es.is_end(rec["instr"][i])]
        det.append("Instructions: %d, END marker(s) at index: %s"
                   % (len(rec["instr"]), ", ".join(map(str, ends))))
        det.append("")
        det.append("RAM activity: " + (", ".join("%s=%d" % kv for kv in ro.items()) or "none"))
        det.append("Serial ports: " + (", ".join(serial_usage(rec)) or "none"))
        det.append("")
        det.append("## Special registers written")
        det.append("")
        det.append("| reg | value | meaning |")
        det.append("|-----|-------|---------|")
        for k in sorted(g):
            if k >= 0xEA:
                det.append("| `0x%02X` | `0x%06X` | %s |" % (k, g[k], fmt_reg(k)))
        det.append("")
        det.append("## Delay accesses")
        det.append("")
        det.append("| insn | dir | gpr value | delay address | instruction |")
        det.append("|-----:|-----|-----------|---------------|-------------|")
        for i in sorted(rec["instr"]):
            w = rec["instr"][i]
            f = es.decode(w)
            alu_src, alu_dst, mac_src, mac_dst = es.OPERAND_SELECT[f["sel"]]
            rd = bool((alu_src & es.PATH_DELAY) or (mac_src & es.PATH_DELAY)) or f["ram"] == 5
            wr = bool((alu_dst & es.PATH_DELAY) or (mac_dst & es.PATH_DELAY)) or f["ram"] == 1
            if not (rd or wr):
                continue
            gv = g.get(i, 0)
            direction = ("R" if rd else "") + ("W" if wr else "")
            det.append("| %d | %s | `0x%06X` | `0x%04X` | `%s` |"
                       % (i, direction, gv, (gv >> 8) & 0xFFFF,
                          es.disassemble(w, gv).replace("|", "\\|")))
        det.append("")
        open(os.path.join(revdir, "%02d_%s.md" % (p, slug(pr["name"]))), "w").write("\n".join(det))

    open(os.path.join(revdir, "SUMMARY.md"), "w").write("\n".join(rev_lines) + "\n")

    print("programs: %d   physical records: %d   referenced: %d   unreferenced: %d   algorithms: %d"
          % (len(manifest), len(records), len(used_offsets), len(unreferenced), len(algorithms)))
    print("external-RAM preloads: %d unique table(s), %d program(s)"
          % (len(tables), sum(1 for pr in programs if pr["dram_init"])))
    for t in tables:
        print("  %s  dest 0x%04X  %d words  %s"
              % (t["blob"], t["dest"], t["words"],
                 ", ".join("prog %d" % p["program"] for p in t["programs"])))
    print("output:  %s" % OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
