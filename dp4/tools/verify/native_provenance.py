#!/usr/bin/env python3
"""native_provenance.py - prove the ROM-free library has no code-byte data.

Three independent checks:

1. Generated C identifiers: no old firmware-table/action identifiers and no
   address-derived symbol names.
2. Emitted view ranges: every typed numerical table and action view stays out
   of the bank-9 HD6303 handler-code region (0x3238..0x4000), except the two
   known action data windows and one numerical view whose reachable elements
   cross the boundary.  That view is limited to at most four bytes inside
   0x3238..0x323B, stored only as two u24 element values; it never embeds a
   contiguous code run.
3. Built library: no 8-byte window from the bank-9 code region appears in
   libdp4native.a or libdp4native.so.1.0.0.  This is the hard proof that the
   boundary-crossing elements did not preserve a code run.  Parameter scripts,
   presets and record writes are explicitly out of scope, so windows that also
   occur in those data sources are excluded (the scripts are firmware byte
   streams by design).  Trivial all-identical windows are excluded as
   non-evidence.
"""
from __future__ import annotations

import glob
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "dp4", "tools"))

from lib.compiler.native.pipeline import emit  # noqa: E402
from lib.compiler.native.pipeline.compile import VALIDATION_PROGRAMS  # noqa: E402
from lib.compiler.native.pipeline.presets import clean_presets  # noqa: E402
from lib.firmware.params import load, parse_descriptor  # noqa: E402

LIB_A = os.path.join(ROOT, "dp4", "c", "libdp4native.a")
LIB_SO = os.path.join(ROOT, "dp4", "c", "libdp4native.so.1.0.0")

# The one numerical view allowed to reach across the code boundary.  Its
# last two u24 elements are required by SignedByte raw 158/159 (opcode 0x39,
# Exp Threshold in programs 19/58) and contain at most four bytes from
# 0x3238..0x323B.  They are emitted as typed element values, not a code
# window; the 8-byte library check below remains the hard check.
VIEW_CODE_BOUNDARY_ALLOW = {
    "direct_lookup_offset60_u24": dict(
        start=0x2F3C, end=0x323C, overlap=4, kind="u24",
        reason="Exp Threshold raw 158/159: elements 254/255 "
               "(0xC5A939, 0x3131DE)"),
}

_IDENT_PATTERNS = [
    re.compile(r"\bDP4_NV_TABLE_[A-Z0-9_]+\b"),
    re.compile(r"\bdp4_native_vm_table_t\b"),
    re.compile(r"\bdp4_native_vm_tables\b"),
    re.compile(r"\bdp4_native_vm_table_id_t\b"),
    re.compile(r"\bdp4_nv_t_t[0-9a-f]{4}\b"),
    re.compile(r"\bdp4_nv_t_action_[0-9a-f]{4}\b"),
    re.compile(r"\bT[0-9A-F]{4}\b"),
    re.compile(r"\bACTION_[0-9A-F]{4}\b"),
    re.compile(r"\baction_[0-9a-f]{4}\b"),
    re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*_(?:[0-9a-f]{4})\b"),
]
_COMMENT_RE = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)
_ADDRESS_RE = re.compile(r"0x[0-9A-Fa-f]{4}\b")


def generated_files() -> list[str]:
    files = glob.glob(os.path.join(ROOT, "dp4", "lib", "src", "*.c"))
    files += glob.glob(os.path.join(ROOT, "dp4", "lib", "src", "*.h"))
    files += glob.glob(os.path.join(ROOT, "dp4", "algorithms", "*",
                                    "native*.c"))
    files += glob.glob(os.path.join(ROOT, "dp4", "algorithms", "*",
                                    "native*.h"))
    return sorted(files)


def check_identifiers() -> None:
    bad = []
    for path in generated_files():
        text = open(path, encoding="utf-8", errors="replace").read()
        for pat in _IDENT_PATTERNS:
            for match in pat.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                bad.append("%s:%d: %s"
                           % (os.path.relpath(path, ROOT), line,
                              match.group(0)))
    if bad:
        raise SystemExit("native_provenance: forbidden identifier(s):\n  "
                         + "\n  ".join(bad))
    print("native_provenance: identifiers: no firmware-table/address names")

    for name in ("native_paramvm_tables.c", "native_paramvm_tables.h"):
        path = os.path.join(ROOT, "dp4", "lib", "src", name)
        text = open(path, encoding="utf-8", errors="replace").read()
        for comment in _COMMENT_RE.finditer(text):
            match = _ADDRESS_RE.search(comment.group(0))
            if match:
                raise SystemExit(
                    "native_provenance: %s has an address comment: %s"
                    % (name, comment.group(0).strip()))
    print("native_provenance: generated C has no address comments")


def check_program_58() -> None:
    """The 0x7F opcode-0x3C outlier is not part of the clean preset bank."""
    preset_programs = {int(p) for p, _n, _o, _b
                       in clean_presets(VALIDATION_PROGRAMS)}
    if 58 in preset_programs:
        raise SystemExit("native_provenance: program 58's out-of-range "
                         "KeyedExpander&EQ block leaked into the preset bank")
    print("native_provenance: program 58: no clean 1U preset "
          "(KeyedExpander&EQ excluded from the domain)")


def check_view_ranges(catalog: dict) -> None:
    code_lo, code_hi = catalog["code_region"]
    action_allow = {tuple(w) for w in catalog["action_data_windows"]}
    for view in catalog["views"]:
        base = int(view["base"])
        length = int(view["length"])
        if length == 0 or view["source"] != "uc":
            continue
        end = base + length
        if end <= code_lo or base >= code_hi:
            continue
        if view["allow_code_window"] and (base, end) in action_allow:
            continue
        allowed = VIEW_CODE_BOUNDARY_ALLOW.get(view["name"])
        if allowed:
            overlap = min(end, code_hi) - max(base, code_lo)
            if (view["kind"] == allowed["kind"] and
                    (base, end) == (allowed["start"], allowed["end"]) and
                    overlap == allowed["overlap"]):
                print("native_provenance: allowed code-boundary view %s: "
                      "0x%04X..0x%04X contains %d code byte(s) as %s "
                      "(%s)" % (view["name"], base, end - 1, overlap,
                                allowed["kind"], allowed["reason"]))
                continue
        raise SystemExit(
            "native_provenance: view %s spans bank-9 code: 0x%04X..0x%04X"
            % (view["name"], base, end - 1))
    print("native_provenance: view ranges: only allowlisted boundary overlaps")


def _script_windows(uc: bytes, osb: bytes) -> set[bytes]:
    """8-byte windows of out-of-scope scripts and preset blocks."""
    windows: set[bytes] = set()

    def add(blob: bytes) -> None:
        for i in range(len(blob) - 7):
            windows.add(blob[i:i + 8])

    for program in VALIDATION_PROGRAMS:
        _ptr, _param, byte6, _ucode, _bank, pointers = \
            parse_descriptor(osb, int(program))
        for rec in pointers[:byte6 + 1]:
            e = rec - 0x8000
            if 0 <= e + 8 + 64 <= len(osb):
                add(osb[e + 8:e + 8 + 64])
    for program, _name, _off, block in clean_presets(VALIDATION_PROGRAMS):
        add(bytes(block))
    return windows


def _code_windows(uc: bytes, catalog: dict, excluded: set[bytes]) -> set[bytes]:
    code_lo, code_hi = catalog["code_region"]
    bank = 9 * 0x2000
    allow = [tuple(w) for w in catalog["action_data_windows"]]
    windows: set[bytes] = set()
    for addr in range(code_lo, code_hi - 7):
        if any(lo <= addr and addr + 8 <= hi for lo, hi in allow):
            continue
        window = uc[bank + addr - 0x2000:bank + addr - 0x2000 + 8]
        if len(window) != 8 or len(set(window)) <= 1:
            continue
        if window not in excluded:
            windows.add(window)
    return windows


def ensure_library() -> None:
    if os.path.isfile(LIB_A) and os.path.isfile(LIB_SO):
        return
    print("native_provenance: building the native library")
    subprocess.run(["make", "-s", "-C", os.path.join(ROOT, "dp4"), "lib"],
                   check=True, cwd=ROOT)
    if not (os.path.isfile(LIB_A) and os.path.isfile(LIB_SO)):
        raise SystemExit("native_provenance: library build did not produce "
                         "libdp4native.a and libdp4native.so.1.0.0")


def scan_binary(path: str, windows: set[bytes]) -> None:
    data = open(path, "rb").read()
    for i in range(len(data) - 7):
        if data[i:i + 8] in windows:
            raise SystemExit(
                "native_provenance: %s offset 0x%X contains bank-9 code "
                "window %s" % (os.path.relpath(path, ROOT), i,
                               data[i:i + 8].hex()))
    print("native_provenance: %s: clean (%d code windows checked)"
          % (os.path.relpath(path, ROOT), len(windows)))


def check_binary(catalog: dict, require_rom: bool = False) -> None:
    ensure_library()
    rom_missing = not (os.path.isfile(UC_PATH) and os.path.isfile(OS_PATH))
    if rom_missing:
        msg = (
            f"native_provenance: ROM images not found ({os.path.basename(UC_PATH)} / {os.path.basename(OS_PATH)}). "
            f"Provide DP4_ROM_DIR or place ROM images in the project root to run the binary-vs-ROM code-window check. "
            f"This repository does not include proprietary firmware ROMs."
        )
        if require_rom:
            raise SystemExit(msg)
        print(msg)
        print("native_provenance: skipping ROM-byte window check (source/range checks passed)")
        return
    uc = open(UC_PATH, "rb").read()
    osb = load(OS_PATH)
    excluded = _script_windows(uc, osb)
    windows = _code_windows(uc, catalog, excluded)
    if not windows:
        raise SystemExit("native_provenance: no distinctive code windows left")
    scan_binary(LIB_A, windows)
    scan_binary(LIB_SO, windows)


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--require-rom-scan', action='store_true', help='Fail if ROM images are missing for the binary window check')
    args = ap.parse_args()
    catalog = emit.paramvm_catalog()
    check_identifiers()
    check_program_58()
    check_view_ranges(catalog)
    check_binary(catalog, require_rom=args.require_rom_scan)
    print("native_provenance: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
