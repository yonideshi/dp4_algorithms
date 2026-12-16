#!/usr/bin/env python3
"""dp4_program_check.py - verify dp4/ref/program.c against the extractor.

Builds a small C harness in /tmp/opencode, links dp4/ref/program.c and
dp4/ref/es5510.c, dumps the loader's view of every program slot, and compares
it with lib.extract.records / lib.firmware.params (the ground truth):

  * all 62 slots: descriptor, ucode pointer, bank, record offset, declared and
    parsed length, instruction count, END index, name, code bytes, the full
    load-time GPR block (segments 01/03/04 in ROM encounter order), and the
    MEMSIZ/DLENGTH/ABASE/BBASE/DBASE/SIGREG/CMR values;
  * programs 1 and 5: serial port sets and the L/R port assignment;
  * all 62 slots: the factory algorithm-table block (or its absence);
  * programs 1 and 5: preset names and ROM offsets from scan_presets();
  * programs 1 and 5: dp4_preset_find() by name and by ROM offset.

Any mismatch prints a line prefixed with "MISMATCH" and the script exits 1.

Usage:
    python3 dp4/tools/verify/program.py
    python3 dp4/tools/verify/program.py --keep   # keep the harness dir
"""
from __future__ import annotations

import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import argparse
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
COMMON = os.path.join(ROOT, "dp4", "common")
REF = os.path.join(ROOT, "dp4", "ref")
BUILD = "/tmp/opencode/dp4_program_check"

sys.dont_write_bytecode = True

import lib.extract.records as X
import lib.firmware.params as P

HARNESS = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "program.h"

static void print_hex(const uint8_t *b, size_t n)
{
    size_t i;
    for (i = 0; i < n; i++)
        printf("%02x", b[i]);
}

int main(int argc, char **argv)
{
    dp4_rom_t rom;
    char err[256];
    int slot, i, n;
    const char *dir = (argc > 1) ? argv[1] : NULL;

    if (dp4_rom_load(&rom, dir, err, sizeof err) != 0) {
        fprintf(stderr, "rom load failed: %s\n", err);
        return 2;
    }

    for (slot = 0; slot < DP4_MAX_PROGRAMS; slot++) {
        dp4_program_t p;

        if (dp4_program_load(&rom, slot, &p, err, sizeof err) != 0) {
            printf("E\t%d\t%s\n", slot, err);
            continue;
        }
        printf("D\t%d\t%u\t%u\t%u\t%u\t%u\t%d\t%d\t%d\t%d\t%s\n",
               p.slot, (unsigned)p.descriptor, (unsigned)p.ucode_ptr,
               (unsigned)p.bank, (unsigned)p.param_table,
               (unsigned)p.record_offset,
               p.declared_len, p.parsed_len, p.ninstr, p.end_index, p.name);
        printf("C\t%d\t", p.slot);
        print_hex(&p.code[0][0], (size_t)p.ninstr * 6);
        printf("\n");
        printf("W\t%d\t%d\t", p.slot, p.nwrites);
        for (i = 0; i < p.nwrites; i++)
            printf("%s%u:%u", i ? "," : "",
                   (unsigned)p.writes[i].idx, (unsigned)p.writes[i].val);
        if (p.nwrites == 0)
            printf("-");
        printf("\n");
        printf("S\t%d\t%d\t%u\t%d\t%u\t%d\t%u\t%d\t%u\t%d\t%u\t%d\t%u\t%d\t%u\n",
               p.slot,
               p.has_memsiz, (unsigned)p.memsiz,
               p.has_dlength, (unsigned)p.dlength,
               p.has_abase, (unsigned)p.abase,
               p.has_bbase, (unsigned)p.bbase,
               p.has_dbase, (unsigned)p.dbase,
               p.has_sigreg, (unsigned)p.sigreg,
               p.has_cmr, (unsigned)p.cmr);
        printf("O\t%d\t%d\t", p.slot, p.n_in);
        for (i = 0; i < p.n_in; i++)
            printf("%s%u", i ? "," : "", (unsigned)p.in_ports[i]);
        if (!p.n_in)
            printf("-");
        printf("\t%d\t", p.n_out);
        for (i = 0; i < p.n_out; i++)
            printf("%s%u", i ? "," : "", (unsigned)p.out_ports[i]);
        if (!p.n_out)
            printf("-");
        printf("\t%u\t%u\t%u\t%u\n", (unsigned)p.in_l, (unsigned)p.in_r,
               (unsigned)p.out_l, (unsigned)p.out_r);
    }

    for (slot = 0; slot < DP4_MAX_PROGRAMS; slot++) {
        uint8_t blk[DP4_BLOCK_LEN];

        if (dp4_program_factory_block(&rom, slot, blk, err, sizeof err) != 0) {
            printf("X\t%d\n", slot);
            continue;
        }
        printf("F\t%d\t", slot);
        print_hex(blk, DP4_BLOCK_LEN);
        printf("\n");
    }

    for (slot = 0; slot < DP4_MAX_PROGRAMS; slot++) {
        dp4_preset_t *list = NULL;
        int count = 0;

        if (slot != 1 && slot != 5)
            continue;
        if (dp4_preset_scan(&rom, slot, &list, &count, err, sizeof err) != 0) {
            printf("P\t%d\tERROR\t%s\n", slot, err);
            continue;
        }
        for (n = 0; n < count; n++) {
            printf("R\t%d\t%u\t", slot, (unsigned)list[n].rom_offset);
            print_hex(list[n].block, DP4_BLOCK_LEN);
            printf("\t%s\n", list[n].name);
        }
        if (count > 0) {
            dp4_preset_t one;
            char spec[32];

            if (dp4_preset_find(&rom, slot, list[0].name, &one,
                                err, sizeof err) == 0 &&
                memcmp(one.block, list[0].block, DP4_BLOCK_LEN) == 0 &&
                one.rom_offset == list[0].rom_offset)
                printf("Q\t%d\tNAME\tOK\t%u\n", slot,
                       (unsigned)list[0].rom_offset);
            else
                printf("Q\t%d\tNAME\tFAIL\t%s\n", slot, err);
            snprintf(spec, sizeof spec, "0x%05X",
                     (unsigned)list[0].rom_offset);
            if (dp4_preset_find(&rom, slot, spec, &one,
                                err, sizeof err) == 0 &&
                memcmp(one.block, list[0].block, DP4_BLOCK_LEN) == 0 &&
                one.rom_offset == list[0].rom_offset)
                printf("Q\t%d\tOFFSET\tOK\t%u\n", slot,
                       (unsigned)list[0].rom_offset);
            else
                printf("Q\t%d\tOFFSET\tFAIL\t%s\n", slot, err);
        }
        dp4_preset_list_free(list);
    }

    dp4_rom_free(&rom);
    return 0;
}
'''


class Checker:
    def __init__(self) -> None:
        self.facts = 0
        self.mismatches: list[str] = []

    def check(self, label: str, got, want) -> None:
        self.facts += 1
        if got != want:
            self.mismatches.append("%s: got %r, want %r" % (label, got, want))


def xor_sets(rec: dict) -> tuple[list[int], list[int]]:
    """Port rule used by find_ports(), evaluated with the Python decoder."""
    ins: set[int] = set()
    outs: set[int] = set()
    es = X.es
    for i in sorted(rec["instr"]):
        w = rec["instr"][i]
        f = es.decode(w)
        if f["alu"] == 0xF:
            continue
        alu_src, alu_dst, mac_src, mac_dst = es.OPERAND_SELECT[f["sel"]]
        for reg, mask in ((f["a"], alu_dst), (f["c"], mac_dst)):
            if (mask & es.PATH_REG) and 0xEA <= reg <= 0xF1:
                outs.add(reg)
        if alu_src & es.PATH_REG:
            # `a` is a source only for the two-operand ALU ops (op <= 0x7);
            # for one-operand ops it is the destination.
            if f["alu"] <= 0x7 and 0xEA <= f["a"] <= 0xF1:
                ins.add(f["a"])
            if 0xEA <= f["b"] <= 0xF1:
                ins.add(f["b"])
        if mac_src & es.PATH_REG:
            for reg in (f["c"], f["d"]):
                if 0xEA <= reg <= 0xF1:
                    ins.add(reg)
    return sorted(ins), sorted(outs)


def lr(ports: list[int]) -> tuple[int, int]:
    left = next((p for p in ports if p & 1), 0)
    right = next((p for p in ports if not p & 1), 0)
    if not left and ports:
        left = ports[0]
    if not right and len(ports) > 1:
        right = ports[1]
    return left, right


def full_gpr_block(rec: dict) -> list[tuple[int, int]]:
    """The whole load-time GPR block in ROM encounter order.

    `parse_record` inserts segment 01, then 03, then 04 entries into its `gpr`
    dict; Python dicts keep insertion order and the ROM has no duplicate
    index, so the items are exactly the record's ordered write list.
    """
    return list(rec["gpr"].items())


def build_harness() -> str:
    os.makedirs(BUILD, exist_ok=True)
    src = os.path.join(BUILD, "harness.c")
    exe = os.path.join(BUILD, "harness")
    with open(src, "w", newline="\n") as f:
        f.write(HARNESS)
    cmd = ["cc", "-O2", "-I", COMMON, "-I", REF, "-o", exe, src,
           os.path.join(REF, "program.c"), os.path.join(REF, "es5510.c")]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        sys.stderr.write("harness build failed:\n" + res.stdout + res.stderr)
        raise SystemExit(2)
    return exe


def parse_dump(text: str) -> dict:
    data = dict(prog={}, code={}, writes={}, regs={}, ports={},
                factory={}, presets={}, find={}, errors={})
    for line in text.splitlines():
        if not line:
            continue
        f = line.split("\t")
        kind = f[0]
        if kind == "D":
            slot = int(f[1])
            data["prog"][slot] = dict(
                descriptor=int(f[2]), ucode_ptr=int(f[3]), bank=int(f[4]),
                param_table=int(f[5]), record_offset=int(f[6]),
                declared_len=int(f[7]), parsed_len=int(f[8]),
                ninstr=int(f[9]), end_index=int(f[10]),
                name=f[11] if len(f) > 11 else "")
        elif kind == "C":
            data["code"][int(f[1])] = bytes.fromhex(f[2]) if len(f) > 2 else b""
        elif kind == "W":
            slot, n = int(f[1]), int(f[2])
            seq = []
            if n and len(f) > 3 and f[3] != "-":
                for item in f[3].split(","):
                    a, b = item.split(":")
                    seq.append((int(a), int(b)))
            data["writes"][slot] = seq
        elif kind == "S":
            data["regs"][int(f[1])] = dict(
                memsiz=(int(f[2]), int(f[3])),
                dlength=(int(f[4]), int(f[5])),
                abase=(int(f[6]), int(f[7])),
                bbase=(int(f[8]), int(f[9])),
                dbase=(int(f[10]), int(f[11])),
                sigreg=(int(f[12]), int(f[13])),
                cmr=(int(f[14]), int(f[15])))
        elif kind == "O":
            slot = int(f[1])
            n_in, n_out = int(f[2]), int(f[4])
            ins = [] if f[3] == "-" else [int(v) for v in f[3].split(",")]
            outs = [] if f[5] == "-" else [int(v) for v in f[5].split(",")]
            data["ports"][slot] = dict(
                n_in=n_in, n_out=n_out, in_ports=ins, out_ports=outs,
                in_l=int(f[6]), in_r=int(f[7]),
                out_l=int(f[8]), out_r=int(f[9]))
        elif kind == "F":
            data["factory"][int(f[1])] = bytes.fromhex(f[2])
        elif kind == "X":
            data["factory"][int(f[1])] = None
        elif kind == "R":
            slot = int(f[1])
            data["presets"].setdefault(slot, []).append(
                (int(f[2]), bytes.fromhex(f[3]), f[4] if len(f) > 4 else ""))
        elif kind == "Q":
            data["find"][(int(f[1]), f[2])] = (f[3], f[4] if len(f) > 4 else "")
        elif kind == "E":
            data["errors"][int(f[1])] = f[2] if len(f) > 2 else ""
    return data


def run_checks(keep: bool) -> int:
    exe = build_harness()
    res = subprocess.run([exe], cwd=ROOT, capture_output=True, text=True)
    if res.returncode != 0:
        sys.stderr.write("harness failed (%d):\n%s%s"
                         % (res.returncode, res.stdout, res.stderr))
        return 2

    uc = open(X.UC_PATH, "rb").read()
    osd = open(X.OS_PATH, "rb").read()
    records = X.collect_records(uc)
    by_off = {r["offset"]: r for r in records}
    programs = X.parse_programs(osd)
    algorithms = X.parse_algorithms(uc)
    presets = P.scan_presets(uc)

    dump = parse_dump(res.stdout)
    ck = Checker()
    gpr_entries = 0

    # ---- all 62 slots: descriptor, record, code, writes, registers -------- #
    for pr in programs:
        slot = pr["program"]
        if slot in dump["errors"]:
            ck.check("slot %d load" % slot, dump["errors"][slot], "success")
            continue
        got = dump["prog"].get(slot)
        if got is None:
            ck.check("slot %d dump" % slot, "missing", "present")
            continue
        rec = by_off[pr["record_offset"]]
        ninstr = max(rec["instr"]) + 1
        ends = [i for i in sorted(rec["instr"]) if X.es.is_end(rec["instr"][i])]
        ck.check("slot %d descriptor" % slot,
                 got["descriptor"], pr["descriptor"])
        ck.check("slot %d ucode_ptr" % slot,
                 got["ucode_ptr"], pr["ucode_ptr"])
        ck.check("slot %d bank" % slot, got["bank"], pr["bank"])
        ck.check("slot %d param_table" % slot,
                 got["param_table"], pr["param_table"])
        ck.check("slot %d record_offset" % slot,
                 got["record_offset"], pr["record_offset"])
        ck.check("slot %d declared_len" % slot,
                 got["declared_len"], rec["declared_len"])
        ck.check("slot %d parsed_len" % slot,
                 got["parsed_len"], rec["parsed_end"] - rec["payload_start"])
        ck.check("slot %d ninstr" % slot, got["ninstr"], ninstr)
        ck.check("slot %d end_index" % slot, got["end_index"], ends[0])
        ck.check("slot %d name" % slot, got["name"], pr["name"])
        ck.check("slot %d code" % slot,
                 dump["code"].get(slot), X.code_bytes(rec))

        want_writes = full_gpr_block(rec)
        got_writes = dump["writes"].get(slot, [])
        ck.check("slot %d nwrites" % slot, len(got_writes), len(want_writes))
        ck.check("slot %d writes" % slot, got_writes, want_writes)
        gpr_entries += len(want_writes)

        gpr = rec["gpr"]
        regs = dump["regs"].get(slot, {})
        for name, idx in (("memsiz", 0xF4), ("dlength", 0xF5),
                          ("abase", 0xF6), ("bbase", 0xF7),
                          ("dbase", 0xF8), ("sigreg", 0xF9),
                          ("cmr", 0xFB)):
            has = 1 if idx in gpr else 0
            val = gpr.get(idx, 0)
            ck.check("slot %d %s" % (slot, name),
                     regs.get(name), (has, val))

    # ---- ports: programs 1 and 5, plus the expected exact assignment ------ #
    for slot in (1, 5):
        rec = by_off[programs[slot]["record_offset"]]
        ins, outs = xor_sets(rec)
        want_in_l, want_in_r = lr(ins)
        want_out_l, want_out_r = lr(outs)
        got = dump["ports"].get(slot)
        if got is None:
            ck.check("slot %d ports" % slot, "missing", "present")
            continue
        ck.check("slot %d n_in" % slot, got["n_in"], len(ins))
        ck.check("slot %d in_ports" % slot, got["in_ports"], ins)
        ck.check("slot %d n_out" % slot, got["n_out"], len(outs))
        ck.check("slot %d out_ports" % slot, got["out_ports"], outs)
        ck.check("slot %d in_l" % slot, got["in_l"], want_in_l)
        ck.check("slot %d in_r" % slot, got["in_r"], want_in_r)
        ck.check("slot %d out_l" % slot, got["out_l"], want_out_l)
        ck.check("slot %d out_r" % slot, got["out_r"], want_out_r)
        # Contract expectation for both program 1 and program 5:
        #   in  = SER0R (0xEA), SER0L (0xEB)
        #   out = SER2L (0xEF), SER3R (0xF0)
        #   in_l=SER0L, in_r=SER0R, out_l=SER2L, out_r=SER3R
        ck.check("slot %d in_ports exact" % slot,
                 got["in_ports"], [0xEA, 0xEB])
        ck.check("slot %d out_ports exact" % slot,
                 got["out_ports"], [0xEF, 0xF0])
        ck.check("slot %d expected L/R" % slot,
                 (got["in_l"], got["in_r"], got["out_l"], got["out_r"]),
                 (0xEB, 0xEA, 0xEF, 0xF0))

    # ---- factory blocks: all 62 slots ------------------------------------- #
    algo_by_program = {}
    for a in algorithms:
        algo_by_program.setdefault(a["program"], []).append(a)
    for slot in range(X.OS_PROGRAM_COUNT):
        entries = algo_by_program.get(slot, [])
        want = (bytes([slot]) + entries[0]["payload"]) if entries else None
        ck.check("slot %d factory block" % slot,
                 dump["factory"].get(slot), want)

    # ---- presets: programs 1 and 5 ---------------------------------------- #
    for slot in (1, 5):
        want = [(p["offset"], p["blocks"][0],
                 p["name"].rstrip())
                for p in presets
                if p["size"] == 51 and p["blocks"][0][0] == slot]
        got = dump["presets"].get(slot, [])
        ck.check("slot %d preset count" % slot, len(got), len(want))
        ck.check("slot %d presets" % slot, got, want)
        for kind in ("NAME", "OFFSET"):
            ck.check("slot %d find %s" % (slot, kind),
                     dump["find"].get((slot, kind), ("missing", ""))[0], "OK")

    # ---- required spot checks --------------------------------------------- #
    if 5 in dump["errors"] or 1 in dump["errors"]:
        ck.check("program 1/5 load", (dump["errors"].get(1),
                                      dump["errors"].get(5)), (None, None))
    else:
        p5 = dump["prog"][5]
        assert p5["record_offset"] == 0x00A000, p5
        ck.check("program 5 record", p5["record_offset"], 0x00A000)
        ck.check("program 5 bank", p5["bank"], 5)
        ck.check("program 5 ninstr", p5["ninstr"], 86)
        ck.check("program 5 end", p5["end_index"], 85)
        ck.check("program 5 memsiz", dump["regs"][5]["memsiz"], (1, 0xFF))
        ck.check("program 5 dlength", dump["regs"][5]["dlength"],
                 (1, 0xFFFFFF))
        ck.check("program 5 factory prefix",
                 dump["factory"][5][:7], bytes.fromhex("05551a51505832"))
        ck.check("program 1 factory prefix",
                 dump["factory"][1][:2], bytes.fromhex("012f"))
        ck.check("program 1 factory tail",
                 dump["factory"][1][-2:], bytes.fromhex("7f34"))
        ck.check("program 5 factory tail",
                 dump["factory"][5][-2:], bytes.fromhex("7f31"))
        # Hall's record block must cover r00..r27 (segment 01), skip r28, and
        # continue through segment 03/04, exactly like regs.txt.
        w1 = dict(dump["writes"].get(1, []))
        ck.check("program 1 gpr entries", len(w1), 102)
        ck.check("program 1 r00", w1.get(0x00), 0x411500)
        ck.check("program 1 r01", w1.get(0x01), 0x4A5B00)
        ck.check("program 1 r27", w1.get(0x27), 0x000100)
        ck.check("program 1 r28 absent", 0x28 in w1, False)
        ck.check("program 1 memsiz", w1.get(0xF4), 0x0000FF)
        ck.check("program 1 dlength", w1.get(0xF5), 0xFFFFFF)

    slots = len(dump["prog"])
    print("slots compared: %d (of %d)" % (slots, X.OS_PROGRAM_COUNT))
    print("GPR block entries compared: %d (segments 01/03/04, all slots)"
          % gpr_entries)
    print("presets checked: program 1 = %d, program 5 = %d"
          % (len(dump["presets"].get(1, [])), len(dump["presets"].get(5, []))))
    print("firmware facts compared: %d" % ck.facts)
    print("mismatches: %d" % len(ck.mismatches))
    for m in ck.mismatches:
        print("MISMATCH " + m)

    if not keep:
        for name in ("harness.c", "harness"):
            try:
                os.unlink(os.path.join(BUILD, name))
            except OSError:
                pass
    return 1 if ck.mismatches else 0


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Verify dp4/ref/program.c against the Python extractor.")
    ap.add_argument("--keep", action="store_true",
                    help="keep the generated harness sources in /tmp/opencode")
    return run_checks(ap.parse_args().keep)


if __name__ == "__main__":
    raise SystemExit(main())
