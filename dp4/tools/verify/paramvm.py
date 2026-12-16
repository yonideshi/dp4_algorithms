#!/usr/bin/env python3
"""paramvm.py - verify dp4/ref/paramvm.c against the 6303 emulator.

Builds a small C harness in /tmp/opencode that links
dp4/ref/paramvm.c + dp4/ref/es5510.c, then expands every parameter record
of programs 1 (Hall Reverb), 2 (Large Room Rev) and 5 (Large Plate) through

    dp4_param_expand(rom, slot, block, ...)

and compares the ordered (GPR, value) list with lib.firmware.vm.vm_run(), which
runs the real V1.15 OS bytecode in an emulated HD6303.

Probes per record: min, max, 0, mid and the factory block value, where the
record has a numeric range.  The comparison is exact ordered-list equality,
including the r7C/r7D writes of the Volume/Mix records (both zero in V1.15).
An empty script (0x00 at record+8) must produce no writes.

The script also runs the generic program/preset CLI once and confirms the
program-1 Hall Reverb expansion agrees with every printed line, and
cross-checks the record/min/max tables against lib.firmware.params.parse_descriptor
and dp4/out/programs/05_Large_Plate/params.json.

`--full-sweep` extends the exact C-vs-VM comparison to all 62 slots with an
all-zero block and every matching 1U/2U/4U ROM preset block.

Usage:
    python3 dp4/tools/verify/paramvm.py
    python3 dp4/tools/verify/paramvm.py --full-sweep
    python3 dp4/tools/verify/paramvm.py --keep   # keep harness sources
"""
from __future__ import annotations

import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import argparse
import json
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
COMMON = os.path.join(ROOT, "dp4", "common")
REF = os.path.join(ROOT, "dp4", "ref")
BUILD = "/tmp/opencode/paramvm_check"
def _require_rom(path: str) -> str:
    if os.path.isfile(path):
        return path
    name = os.path.basename(path)
    raise SystemExit(
        f"{name} not found at {path}. Provide ROM images in the project root or via the tool's ROM options. "
        f"This repository does not include proprietary firmware ROMs."
    )

UC_PATH = os.path.join(ROOT, "DP4_V115_ucode.bin")
OS_PATH = os.path.join(ROOT, "DP4_V115_os.bin")
P5_JSON = os.path.join(ROOT, "dp4", "out", "programs",
                       "05_Large_Plate", "params.json")

sys.dont_write_bytecode = True

import lib.firmware.params as DP
import lib.firmware.vm as VM

OS_BASE = 0x8000
DESC_TABLE = 0x4ECB
BLOCK_LEN = 34

# Factory blocks named by the task; the ROM-derived preset must match them.
FACTORY_HEX = {
    1: "012f0030485449251b4b000775001c1600510a0d01944b4906012c7f07032f5d7f34",
    2: "021f03395f4f631d1b1400187f000b15000f1b00001d2d2706013f7f07031f377f3f",
    5: "05551a5150583200140000000000000000000000000000000601317f070355697f31",
    21: "15004d7f00002d00220000000000000000000000000000000601407f07062b637f49",
    10: "0a0177001b8001f4091b7fc400000000000000000000000006011f7f070b326d7f29",
}
FACTORY_NAME = {1: "Hall Reverb", 2: "Large Room Rev", 5: "Large Plate Rev",
                10: "Dual Delay", 21: "8 Voice Chorus"}
SLOTS = (1, 2, 5, 10, 21)

HARNESS = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "paramvm.h"

static unsigned char *load(const char *path, size_t *len)
{
    FILE *f = fopen(path, "rb");
    unsigned char *buf;
    long n;

    if (!f) { fprintf(stderr, "cannot open %s\n", path); exit(2); }
    if (fseek(f, 0, SEEK_END) != 0 || (n = ftell(f)) < 0 ||
        fseek(f, 0, SEEK_SET) != 0) {
        fprintf(stderr, "cannot size %s\n", path); exit(2);
    }
    buf = (unsigned char *)malloc((size_t)n ? (size_t)n : 1);
    if (!buf || (n > 0 && fread(buf, 1, (size_t)n, f) != (size_t)n)) {
        fprintf(stderr, "cannot read %s\n", path); exit(2);
    }
    fclose(f);
    *len = (size_t)n;
    return buf;
}

int main(int argc, char **argv)
{
    dp4_rom_t rom;
    unsigned char block[DP4_BLOCK_LEN];
    dp4_reg_write_t writes[512];
    char err[256];
    int slot, n = 0, i;

    if (argc != 5) {
        fprintf(stderr, "usage: %s UCODE OS SLOT BLOCKHEX\n", argv[0]);
        return 2;
    }
    rom.ucode = load(argv[1], &rom.ucode_len);
    rom.os = load(argv[2], &rom.os_len);
    slot = atoi(argv[3]);
    if (strlen(argv[4]) != 2 * DP4_BLOCK_LEN) {
        fprintf(stderr, "block must be %d hex digits\n", 2 * DP4_BLOCK_LEN);
        return 2;
    }
    for (i = 0; i < DP4_BLOCK_LEN; i++) {
        unsigned v;
        if (sscanf(argv[4] + 2 * i, "%2x", &v) != 1)
            return 2;
        block[i] = (unsigned char)v;
    }
    if (dp4_param_expand(&rom, slot, block, writes, 512, &n,
                         err, sizeof err) != 0) {
        fprintf(stderr, "ERROR %s\n", err);
        return 1;
    }
    for (i = 0; i < n; i++)
        printf("%02X=%06X\n", writes[i].idx, (unsigned)writes[i].val);
    free(rom.ucode);
    free(rom.os);
    return 0;
}
'''


def be16(d: bytes, off: int) -> int:
    return (d[off] << 8) | d[off + 1]


def build_harness() -> str:
    os.makedirs(BUILD, exist_ok=True)
    src = os.path.join(BUILD, "harness.c")
    exe = os.path.join(BUILD, "harness")
    with open(src, "w", newline="\n") as f:
        f.write(HARNESS)
    cmd = ["cc", "-O2", "-std=c11", "-Wall", "-Wextra", "-I", COMMON,
           "-I", REF, os.path.join(REF, "paramvm.c"),
           os.path.join(REF, "es5510.c"), src, "-o", exe]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        sys.stderr.write("harness build failed:\n" + res.stdout + res.stderr)
        raise SystemExit(2)
    if res.stderr.strip():
        sys.stderr.write("compiler diagnostics:\n" + res.stderr)
    return exe


def program_records(osd: bytes, slot: int) -> list[int]:
    """Resolve a slot through the descriptor table; honour the count byte."""
    desc = be16(osd, DESC_TABLE + 2 * slot)
    page = desc - OS_BASE
    plist = be16(osd, page + 4)
    count = osd[page + 6] + 1
    poff = plist - OS_BASE
    return [be16(osd, poff + 2 * k) for k in range(count)]


def record_info(osd: bytes, rec: int) -> dict:
    e = rec - OS_BASE
    typ = osd[e + 1]
    f23 = be16(osd, e + 2)
    off = be16(osd, e + 4)
    lo = hi = None
    if typ == 0x06:                       # 16-bit word: 0..max
        lo, hi = 0, f23
    elif typ in (0x00, 0x02, 0x03):       # byte range in the header
        lo, hi = osd[e + 2], osd[e + 3]
        if typ == 0x03:                   # SignedFrac endpoints are signed
            if lo >= 0x80:
                lo -= 256
            if hi >= 0x80:
                hi -= 256
    elif typ in (0x04, 0x11, 0x15):       # table: 0..max index
        tptr = f23 - OS_BASE
        lo, hi = 0, osd[tptr + 3]
    elif typ == 0x14:                     # modulation destination
        lo, hi = 0, f23
    return dict(type=typ, block_offset=off, lo=lo, hi=hi, f23=f23)


def factory_block(uc: bytes, slot: int) -> bytes:
    want = bytes.fromhex(FACTORY_HEX[slot])
    found = [p for p in DP.scan_presets(uc)
             if p["size"] == 51 and len(p["blocks"]) == 1
             and p["blocks"][0][0] == slot
             and p["name"] == FACTORY_NAME[slot]]
    if len(found) != 1:
        raise SystemExit("expected one 1U %r preset for slot %d, found %d"
                         % (FACTORY_NAME[slot], slot, len(found)))
    blk = found[0]["blocks"][0]
    if blk != want:
        raise SystemExit("slot %d factory block %s != task block %s"
                         % (slot, blk.hex(), want.hex()))
    return blk


def probe_values(info: dict, factory: bytes) -> list[tuple[str, int, bytes]]:
    """(name, raw value, block) for min/max/0/mid/factory where meaningful."""
    typ, off = info["type"], info["block_offset"]
    fv = be16(factory, off) if typ == 0x06 else factory[off]
    vals: list[tuple[str, int]] = []
    if info["lo"] is not None:
        vals.append(("min", info["lo"]))
        vals.append(("max", info["hi"]))
        vals.append(("zero", 0))
        mid = 0 if typ == 0x03 else (info["lo"] + info["hi"]) // 2
        vals.append(("mid", mid))
    vals.append(("factory", fv))

    out = []
    for name, v in vals:
        b = bytearray(factory)
        if typ == 0x06:
            b[off] = (v >> 8) & 0xFF
            b[off + 1] = v & 0xFF
        else:
            b[off] = v & 0xFF
        out.append((name, v, bytes(b)))
    return out


def c_expand(exe: str, slot: int, block: bytes) -> list[tuple[int, int]]:
    res = subprocess.run([exe, UC_PATH, OS_PATH, str(slot), block.hex()],
                         capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError("C expansion failed for slot %d block %s: %s"
                           % (slot, block.hex(), res.stderr.strip()))
    out = []
    for line in res.stdout.split():
        g, v = line.split("=")
        out.append((int(g, 16), int(v, 16)))
    return out


class Checker:
    def __init__(self) -> None:
        self.facts = 0
        self.mismatches: list[str] = []

    def check(self, label: str, got, want) -> None:
        self.facts += 1
        if got != want:
            self.mismatches.append("%s: got %r, want %r"
                                   % (label, got, want))


def check_program(ck: Checker, exe: str, osd: bytes, uc: bytes,
                  slot: int) -> dict:
    recs = program_records(osd, slot)
    factory = factory_block(uc, slot)

    # Cross-check the record list and ranges against lib.firmware.params.
    _ptr, _param, b6, _ucode, _bank, pointers = DP.parse_descriptor(osd, slot)
    ck.check("slot %d record list (firmware params)" % slot,
             recs, pointers[:b6 + 1])

    if slot == 5 and os.path.exists(P5_JSON):
        doc = json.load(open(P5_JSON))
        ck.check("slot 5 params.json record count", len(recs),
                 doc["parameter_count"])
        changed = False
        for k, r in enumerate(doc["records"]):
            info = record_info(osd, recs[k])
            if int(r["record_cpu"], 16) != recs[k]:
                changed = True
            if r["min"] is not None and (r["min"], r["max"]) != (info["lo"],
                                                                 info["hi"]):
                changed = True
        ck.check("slot 5 params.json records and ranges", changed, False)

    infos = [record_info(osd, r) for r in recs]
    blocks: dict[bytes, None] = {}
    nvalues = 0
    for rec, info in zip(recs, infos):
        for _name, _v, b in probe_values(info, factory):
            blocks[b] = None
            nvalues += 1

    runs = 0
    for block in blocks:
        got = c_expand(exe, slot, block)
        expected: list[tuple[int, int]] = []
        segs: list[list[tuple[int, int]]] = []
        for rec in recs:
            w = VM.vm_run(rec, block)
            segs.append(w)
            expected += w
        runs += 1
        ck.check("slot %d ordered writes (%s)" % (slot, block.hex()),
                 got, expected)
        pos = 0
        for rec, w in zip(recs, segs):
            ck.check("slot %d record 0x%04X (%s)"
                     % (slot, rec, block.hex()),
                     got[pos:pos + len(w)], w)
            pos += len(w)

    return dict(records=len(recs), values=nvalues, runs=runs,
                factory=factory)


def check_factory_cli(ck: Checker) -> int:
    """Run the generic program/preset CLI and verify every record line."""
    vm_cli = os.path.join(ROOT, "dp4", "tools", "inspect", "vm.py")
    res = subprocess.run([sys.executable, vm_cli,
                          "--program", "1", "--preset", "Hall Reverb",
                          "--records"], cwd=ROOT, capture_output=True, text=True)
    if res.returncode != 0:
        ck.check("inspect/vm.py program/preset CLI exit", res.returncode, 0)
        return 0
    block = VM.preset_block(1, "Hall Reverb")
    records = VM.program_records(1)
    lines = 0
    for line in res.stdout.splitlines():
        m = re.match(r"^param\s+(\d+)\s+rec\s+([0-9A-Fa-f]+):\s*(.*)$", line)
        if not m:
            continue
        idx, rec, body = int(m.group(1)), int(m.group(2), 16), m.group(3)
        got = [] if body.strip() == "(none)" else [
            (int(t.split("=")[0], 16), int(t.split("=")[1], 16))
            for t in body.split()]
        ck.check("program 1 preset CLI param %d" % idx, got,
                 VM.vm_run(rec, block))
        lines += 1
    ck.check("program 1 preset CLI line count", lines, len(records))
    return lines


def run_full_sweep(ck: Checker, exe: str) -> int:
    """Compare C and Python expansion for every program and ROM block.

    Every slot is tested with an all-zero 34-byte block and with every 1U/2U/
    4U preset block whose algorithm selects that slot.  The comparison is the
    exact ordered (GPR, value) list, not just an exit code.
    """
    presets = DP.scan_presets(open(UC_PATH, "rb").read())
    by_slot: dict[int, list[tuple[str, int, bytes]]] = {}
    for preset in presets:
        for unit, block in enumerate(preset["blocks"]):
            by_slot.setdefault(block[0], []).append(
                (preset["name"], unit, bytes(block)))

    expansions = 0
    writes = 0
    blocks = 0
    for slot in range(VM.PROGRAM_COUNT):
        records = VM.program_records(slot)
        cases = [("zero block", 0, bytes(BLOCK_LEN))]
        cases.extend(by_slot.get(slot, []))
        for label, unit, block in cases:
            blocks += 1
            expansions += len(records)
            tag = "full sweep program %d %s" % (slot, label)
            if label != "zero block":
                tag += " unit %d" % unit
            try:
                expected: list[tuple[int, int]] = []
                for _param, _rec, seg in VM.expand_program(slot, block):
                    expected.extend(seg)
                got = c_expand(exe, slot, block)
            except Exception as exc:  # noqa: BLE001
                got = "ERROR: %s" % exc
                expected = []
            writes += len(expected)
            ck.check(tag, got, expected)

    print("full C/VM sweep: %d programs, %d blocks, %d record expansions, "
          "%d GPR writes" % (VM.PROGRAM_COUNT, blocks, expansions, writes))
    return 0


def run_checks(keep: bool, full_sweep: bool) -> int:
    exe = build_harness()
    osd = open(OS_PATH, "rb").read()
    uc = open(UC_PATH, "rb").read()
    ck = Checker()
    if full_sweep:
        run_full_sweep(ck, exe)

    stats = {}
    for slot in SLOTS:
        stats[slot] = check_program(ck, exe, osd, uc, slot)

    factory_lines = check_factory_cli(ck)

    total_records = sum(s["records"] for s in stats.values())
    total_values = sum(s["values"] for s in stats.values())
    total_runs = sum(s["runs"] for s in stats.values())
    for slot in SLOTS:
        s = stats[slot]
        print("program %d: %d records x %d probe values -> %d distinct blocks"
              % (slot, s["records"], s["values"], s["runs"]))
    print("totals: %d records, %d probe values, %d ordered comparisons"
          % (total_records, total_values, total_runs))
    print("inspect/vm.py program/preset CLI: %d/%d record lines matched"
          % (factory_lines, len(VM.program_records(1))))
    print("firmware facts compared: %d" % ck.facts)
    print("mismatches: %d" % len(ck.mismatches))
    for m in ck.mismatches[:20]:
        print("MISMATCH " + m)

    if not keep:
        for name in ("harness.c", "harness"):
            try:
                os.unlink(os.path.join(BUILD, name))
            except OSError:
                pass
    return 0 if not ck.mismatches else 1


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Verify dp4/ref/paramvm.c against inspect/vm.py.")
    ap.add_argument("--keep", action="store_true",
                    help="keep the generated harness in /tmp/opencode")
    ap.add_argument("--full-sweep", action="store_true",
                    help="compare C and VM for all 62 slots, zero block and "
                         "every matching ROM preset block")
    args = ap.parse_args()
    return run_checks(args.keep, args.full_sweep)


if __name__ == "__main__":
    raise SystemExit(main())
