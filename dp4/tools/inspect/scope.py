#!/usr/bin/env python3
"""dp4_scope.py - S1 inventory and classification for the DP/4 1U conversion.

The scope is derived from the firmware, never from a hand-written list:

  * the 50-entry 1U algorithm table at ucode 0x0000 gives the algorithm
    indices and the program slot each one selects (payload byte 0),
  * the 62-entry OS descriptor table at CPU 0xCECB (file 0x4ECB) maps each
    program slot to its record, bank and parameter table,
  * lib.extract.records.collect_records() provides the decoded instruction stream,
  * lib.firmware.params.scan_presets() provides the ROM 1U preset blocks.

Outputs (tracked, under dp4/out):

  scope.csv    one row per OS descriptor slot, in descriptor order
  scope.json   the same rows typed, plus exclusion and preset accounting

Scope = programs referenced by the 1U table, minus the user exclusions
(passthrough, signal generator, diagnostics, vocoder band sub-programs).
Programs no 1U algorithm entry selects are excluded as `not_in_1u_table`
regardless of their name.

Tier assignment from the decoded instruction stream (ES5510 field decode,
see lib.es5510.decoder.decode: RAM/control field = bits 3..5 of byte 5,
skip = bit 7 of byte 5):

  tier 1  no skip bit, no control field 2/3 (table A read/write)
  tier 2  skip bit present, no control field 2/3
  tier 3  control field 2 or 3 present

Preset counting uses lib.firmware.params.scan_presets().  That scanner walks
the contiguous preset tables from each 8 KiB ucode bank base, so display-table
fragments are not returned and every real 1U preset (including those whose
slot byte is 53..59) is counted.  The name-shape check below is retained as a
cheap defence and its rejects are reported, never silently dropped.

Usage:
    python3 dp4/tools/inspect/scope.py            # regenerate both outputs
    python3 dp4/tools/inspect/scope.py --check    # fail if outputs are stale
    python3 dp4/tools/inspect/scope.py --json     # print scope.json to stdout
"""
from __future__ import annotations

import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import argparse
import csv
import hashlib
import io
import json
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
sys.dont_write_bytecode = True

import lib.extract.records as X
import lib.firmware.params as P
import lib.es5510.decoder as es

OUT = os.path.join(ROOT, "dp4", "out")
CSV_PATH = os.path.join(OUT, "scope.csv")
JSON_PATH = os.path.join(OUT, "scope.json")

# User decision: these slots are parsed and classified, but not selected for native-engine generation.
# 0 (pass-through) and 29 (test-signal generator); 30..35 diagnostics and
# vocoder band sub-programs; 49/51/52/60/61 diagnostic tests.
USER_EXCLUDED = frozenset({0, 29, 30, 31, 32, 33, 34, 35,
                           49, 51, 52, 60, 61})

EXCLUSION_USER = "user_exclusion"
EXCLUSION_TABLE = "not_in_1u_table"

CSV_COLUMNS = [
    "program", "name", "descriptor", "ucode_ptr", "rom_bank", "record_offset",
    "declared_len", "parsed_len", "insn_count", "end_count", "skip_count",
    "ctrl2_3_count", "tier", "n_params", "param_records", "algorithms",
    "in_scope", "exclusion_reason", "code_sha256", "duplicate_group",
    "preset_1u_count",
]

# A real preset name is a short title: it has at least one word, does not
# start with padding, and carries no UI/table punctuation.  scan_presets()
# already rejects display-table runs like "0.460.490.520.54"; this remains a
# belt-and-braces check on the decoded name.
_WORD = re.compile(r"[A-Za-z]{3,}")
_NON_TITLE = re.compile(r"[<>\[\]\x00-\x1f]")


def sha256_file(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def is_table_fragment(name: str) -> str | None:
    """Return a short reason if the candidate name is table data, else None."""
    if not name:
        return "empty name"
    if not _WORD.search(name):
        return "no word of 3+ letters (numeric fragment)"
    if not (name[0].isalnum() or name[0] in "'\""):
        return "leading space or punctuation (table text)"
    if _NON_TITLE.search(name):
        return "UI/table punctuation"
    return None


def code_body(rec: dict) -> bytes:
    """Concatenated 48-bit instruction values in index order."""
    return b"".join(rec["instr"][i] for i in sorted(rec["instr"]))


def instruction_census(rec: dict) -> dict:
    """END / skip / control-field counts and the S1 tier."""
    ends = skips = ctrl23 = 0
    for i in sorted(rec["instr"]):
        w = rec["instr"][i]
        if es.is_end(w):
            ends += 1
        f = es.decode(w)
        if f["skip"]:
            skips += 1
        if f["ram"] in (2, 3):
            ctrl23 += 1
    tier = 3 if ctrl23 else (2 if skips else 1)
    return dict(end_count=ends, skip_count=skips, ctrl2_3_count=ctrl23,
                tier=tier)


def scan_preset_counts(uc: bytes) -> dict:
    """Split scan_presets() 1U hits into clean presets and table fragments."""
    candidates = [p for p in P.scan_presets(uc) if len(p["blocks"]) == 1]
    clean = []
    rejected = []
    for p in candidates:
        reason = is_table_fragment(p["name"])
        if reason is None:
            clean.append(p)
        else:
            rejected.append(dict(offset=p["offset"], name=p["name"],
                                 reason=reason))
    per_slot = {}
    for p in clean:
        slot = p["blocks"][0][0]
        per_slot[slot] = per_slot.get(slot, 0) + 1
    return dict(candidates=len(candidates), clean=clean, per_slot=per_slot,
                rejected=rejected)


def build_scope() -> tuple[list[dict], dict]:
    """Compute the 62 rows and the JSON payload.  Raises SystemExit on bad ROM."""
    uc = open(X.UC_PATH, "rb").read()
    osd = open(X.OS_PATH, "rb").read()

    algorithms = X.parse_algorithms(uc)
    records = X.collect_records(uc)
    programs = X.parse_programs(osd)
    by_off = {r["offset"]: r for r in records}

    if len(programs) != X.OS_PROGRAM_COUNT:
        raise SystemExit("error: parsed %d descriptors, expected %d"
                         % (len(programs), X.OS_PROGRAM_COUNT))

    for pr in programs:
        if pr["record_offset"] not in by_off:
            raise SystemExit("error: program %d %r descriptor 0x%04X -> 0x%s "
                             "is not a parsed record"
                             % (pr["program"], pr["name"], pr["descriptor"],
                                pr["record_offset"]))

    algo_by_program: dict[int, list[int]] = {}
    for a in algorithms:
        algo_by_program.setdefault(a["program"], []).append(a["index"])
    referenced = sorted(algo_by_program)
    in_scope = set(referenced) - USER_EXCLUDED

    # code hashes and duplicate groups, over all descriptor slots
    bodies = {}
    for pr in programs:
        rec = by_off[pr["record_offset"]]
        bodies[pr["program"]] = hashlib.sha256(code_body(rec)).hexdigest()
    by_hash: dict[str, list[int]] = {}
    for prog, h in bodies.items():
        by_hash.setdefault(h, []).append(prog)

    presets = scan_preset_counts(uc)

    rows = []
    for pr in programs:
        prog = pr["program"]
        rec = by_off[pr["record_offset"]]
        h = bodies[prog]
        dup = [p for p in by_hash[h] if p != prog]
        census = instruction_census(rec)
        # Descriptor byte +6 is the parameter count minus one; walking the
        # pointer array can over-read into trailing fields, so both are kept.
        _ptr, _param, b6, _ucode, _bank, pointers = P.parse_descriptor(osd, prog)
        if prog in USER_EXCLUDED:
            reason = EXCLUSION_USER
        elif prog not in algo_by_program:
            reason = EXCLUSION_TABLE
        else:
            reason = ""
        rows.append(dict(
            program=prog,
            name=pr["name"],
            descriptor=pr["descriptor"],
            ucode_ptr=pr["ucode_ptr"],
            rom_bank=pr["bank"],
            record_offset=rec["offset"],
            declared_len=rec["declared_len"],
            parsed_len=rec["parsed_end"] - rec["payload_start"],
            insn_count=len(rec["instr"]),
            end_count=census["end_count"],
            skip_count=census["skip_count"],
            ctrl2_3_count=census["ctrl2_3_count"],
            tier=census["tier"],
            n_params=b6 + 1,
            param_records=len(pointers),
            algorithms=algo_by_program.get(prog, []),
            in_scope=reason == "",
            exclusion_reason=reason,
            code_sha256=h,
            duplicate_group=dup,
            preset_1u_count=presets["per_slot"].get(prog, 0),
        ))

    # in-scope code groups: duplicates restricted to the conversion scope
    scope_groups = sorted(sorted(p for p in g if p in in_scope)
                          for g in by_hash.values()
                          if sum(1 for p in g if p in in_scope) > 1)
    tier_counts = {str(t): sum(1 for r in rows
                               if r["in_scope"] and r["tier"] == t)
                   for t in (1, 2, 3)}

    excluded = [dict(program=r["program"], reason=r["exclusion_reason"])
                for r in rows if not r["in_scope"]]
    algorithm_count = sum(1 for a in algorithms if a["program"] in in_scope)

    payload = dict(
        generated_from=dict(
            ucode=dict(file=os.path.basename(X.UC_PATH),
                       sha256=sha256_file(X.UC_PATH)),
            os=dict(file=os.path.basename(X.OS_PATH),
                    sha256=sha256_file(X.OS_PATH)),
            os_descriptor_table="CPU 0xCECB (file 0x4ECB)",
            ucode_algorithm_table="ucode 0x0000, 50 x 51 bytes",
        ),
        scope=dict(
            descriptor_slots=len(programs),
            algorithm_entries=len(algorithms),
            referenced_programs=len(referenced),
            in_scope_programs=len(in_scope),
            in_scope_algorithms=algorithm_count,
            unique_code_bodies=len({r["code_sha256"] for r in rows
                                    if r["in_scope"]}),
            duplicate_groups=scope_groups,
            tiers=tier_counts,
        ),
        excluded=excluded,
        programs=rows,
        presets=dict(
            candidate_1u=presets["candidates"],
            total_1u=len(presets["clean"]),
            in_scope=sum(v for k, v in presets["per_slot"].items()
                         if k in in_scope),
            rejected_false_positives=len(presets["rejected"]),
            per_slot={str(k): presets["per_slot"].get(k, 0)
                      for k in range(len(programs))},
            rejected=presets["rejected"],
        ),
    )
    return rows, payload


def render_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_COLUMNS)
    for r in rows:
        w.writerow([
            r["program"], r["name"],
            "0x%04X" % r["descriptor"], "0x%04X" % r["ucode_ptr"],
            r["rom_bank"], "0x%06X" % r["record_offset"],
            r["declared_len"], r["parsed_len"], r["insn_count"],
            r["end_count"], r["skip_count"], r["ctrl2_3_count"], r["tier"],
            r["n_params"], r["param_records"],
            ";".join(map(str, r["algorithms"])),
            "true" if r["in_scope"] else "false",
            r["exclusion_reason"], r["code_sha256"],
            ",".join(map(str, r["duplicate_group"])),
            r["preset_1u_count"],
        ])
    return buf.getvalue()


def render_json(payload: dict) -> str:
    return json.dumps(payload, indent=2) + "\n"


def write_outputs(csv_text: str, json_text: str) -> None:
    os.makedirs(OUT, exist_ok=True)
    with open(CSV_PATH, "w", newline="") as f:
        f.write(csv_text)
    with open(JSON_PATH, "w", newline="\n") as f:
        f.write(json_text)


def check_outputs(csv_text: str, json_text: str) -> int:
    stale = []
    for path, want in ((CSV_PATH, csv_text), (JSON_PATH, json_text)):
        try:
            with open(path, "r", newline="") as f:
                have = f.read()
        except OSError as e:
            print("cannot read %s: %s" % (path, e), file=sys.stderr)
            return 1
        if have != want:
            stale.append(path)
    if stale:
        for path in stale:
            print("%s is stale; run dp4_scope.py" % path, file=sys.stderr)
        return 1
    print("scope.csv and scope.json match the firmware")
    return 0


def summary(rows: list[dict], payload: dict) -> str:
    sc = payload["scope"]
    pr = payload["presets"]
    user = sum(1 for e in payload["excluded"] if e["reason"] == EXCLUSION_USER)
    table = len(payload["excluded"]) - user
    return ("%d program slots; %d referenced by %d 1U algorithm entries\n"
            "in scope: %d programs / %d algorithms / %d code bodies "
            "(tier1=%d tier2=%d tier3=%d)\n"
            "excluded: %d (%d user_exclusion, %d not_in_1u_table)\n"
            "presets: %d candidate 1U entries, %d table fragments rejected, "
            "%d clean (%d in scope)\n"
            "wrote %s, %s"
            % (sc["descriptor_slots"], sc["referenced_programs"],
               sc["algorithm_entries"], sc["in_scope_programs"],
               sc["in_scope_algorithms"], sc["unique_code_bodies"],
               sc["tiers"]["1"], sc["tiers"]["2"], sc["tiers"]["3"],
               len(payload["excluded"]), user, table,
               pr["candidate_1u"], pr["rejected_false_positives"],
               pr["total_1u"], pr["in_scope"], CSV_PATH, JSON_PATH))


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true",
                    help="recompute and fail if the tracked outputs differ")
    ap.add_argument("--json", action="store_true",
                    help="print scope.json to stdout and write nothing")
    args = ap.parse_args()

    rows, payload = build_scope()
    csv_text = render_csv(rows)
    json_text = render_json(payload)

    if args.json:
        sys.stdout.write(json_text)
        return 0
    if args.check:
        return check_outputs(csv_text, json_text)

    write_outputs(csv_text, json_text)
    print(summary(rows, payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
