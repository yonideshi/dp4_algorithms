#!/usr/bin/env python3
"""Verify generated live-parameter setters against the V1.15 parameter VM.

The C harness initialises each generated engine with an empty dp4_program_t,
so held GPRs start at zero.  Every setter is applied to one engine instance;
the expected block and GPR words are derived from ``vm_run`` on the same block.
This checks panel-scale conversion, raw clamping, name/index lookup and the
current-fine-byte dependency of Dual Delay's coarse delay knobs.
"""
import json
import math
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "dp4", "tools"))

from lib.compiler.native.pipeline import manifest  # noqa: E402
from lib.compiler.native.transforms.decode import factory_block  # noqa: E402
from lib.compiler import program_data as pd  # noqa: E402
from lib.firmware.params import load, OS_PATH, parse_descriptor  # noqa: E402
from lib.firmware.vm import vm_run  # noqa: E402

TMP = "/tmp/opencode/adapter-api"
PROGRAMS = (
    (1, "hall_reverb"),
    (2, "large_room"),
    (3, "small_room_rev"),
    (5, "large_plate"),
    (10, "dual_delay"),
    (12, "parametric_eq"),
    (13, "guitar_amp_one"),
    (16, "rotating_spkr"),
    (17, "eq_compressor"),
    (21, "eight_voice_chorus"),
    (55, "rumble_filter"),
)


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def round_half_away(v):
    return int(math.floor(v + 0.5) if v >= 0 else math.ceil(v - 0.5))


def expected_raw(p, value, raw_mode):
    lo, hi = int(p["min_raw"]), int(p["max_raw"])
    if raw_mode:
        return clamp(int(value), lo, hi)
    value = float(value)
    kind = int(p["kind"])
    if kind == 0:
        step = float(p.get("value_step") or 1.0)
        if step > 0.0 and step != 1.0:
            rel = round_half_away((value - float(p["min_value"])) / step)
            return clamp(rel, 0, hi - lo) + lo
        panel = clamp(round_half_away(value),
                      int(p["min_panel"]), int(p["max_panel"]))
        return int(p["panel_to_raw"][panel - int(p["min_panel"])])
    if kind == 1:
        ui_lo = int(p["min_value"])
        ui_hi = int(p["max_value"])
        if ui_hi < ui_lo:
            ui_lo, ui_hi = lo, hi
        return clamp(round_half_away(value), ui_lo, ui_hi)
    if kind == 2:
        inf_step = int(p.get("inf_step", -1))
        if inf_step >= 0 and (math.isinf(value) or value >= 1e30):
            return lo + inf_step
        best = lo
        bestd = None
        for i in range(lo, hi + 1):
            d = abs(float(p["raw_to_value"][i]) - value)
            if math.isnan(d):
                continue
            if bestd is None or d < bestd:
                bestd, best = d, i
        return best
    raise AssertionError("unknown parameter kind %d" % kind)


def fmt(v):
    if math.isinf(v):
        return "inf" if v > 0 else "-inf"
    if math.isnan(v):
        return "nan"
    return "%.9g" % float(v)


def panel_values(p):
    if int(p["kind"]) == 2:
        vals = [float(v) for v in p["raw_to_value"]]
        finite = [v for v in vals if not math.isinf(v)]
        lo, hi = finite[0], finite[-1]
        out = [lo, hi, lo - 0.5, hi + 0.5, (lo + hi) / 2.0]
        if int(p.get("inf_step", -1)) >= 0:
            out.append(float("inf"))
        return out
    step = float(p.get("value_step") or 1.0)
    if int(p["kind"]) == 0 and step > 0.0 and step != 1.0:
        lo = float(p["min_value"])
        hi = float(p["max_value"])
        return [lo, hi, lo - step, hi + step, (lo + hi) / 2.0]
    lo, hi = int(p["min_panel"]), int(p["max_panel"])
    return [float(lo), float(hi), float(lo - 1), float(hi + 1),
            (lo + hi) / 2.0]


def raw_values(p):
    lo, hi = int(p["min_raw"]), int(p["max_raw"])
    return [lo, hi, lo - 1, hi + 1, (lo + hi) // 2]


def build_ops(table, program):
    ops = []
    for i, p in enumerate(table):
        for v in panel_values(p):
            ops.append((0, i, fmt(v)))
            ops.append((2, i, fmt(v)))
        for v in raw_values(p):
            ops.append((1, i, str(v)))
            ops.append((3, i, str(v)))
    if program == 10:
        # Fine first, then coarse: the coarse VM opcode must read the current
        # fine byte, not the factory one.  Repeat with a different fine byte.
        for fine, coarse in ((47, 0), (99, 840)):
            ops.extend(((1, 1, str(fine)), (1, 0, str(coarse))))
    return ops


def records(osb, program):
    _, _, byte6, _, _, pointers = parse_descriptor(osb, program)
    out = {}
    for rec in pointers[:byte6 + 1]:
        e = rec - 0x8000
        if 0 <= e + 6 <= len(osb):
            out.setdefault((osb[e + 4] << 8) | osb[e + 5], rec)
    return out


def compile_harness(slug, abi):
    exe = os.path.join(TMP, "%s_api" % slug)
    defines = [
        "-DSTATE_TYPE=" + abi["state_type"],
        "-DSTATE_INIT=" + abi["init"],
        "-DSTATE_GPRS=" + abi["gprs"],
        "-DSET_INDEX=dp4_%s_native_param_set_index" % slug,
        "-DSET_NAMED=dp4_%s_native_param_set_named" % slug,
        "-DSET_RAW_INDEX=dp4_%s_native_param_set_raw_index" % slug,
        "-DSET_RAW_NAMED=dp4_%s_native_param_set_raw_named" % slug,
        "-DBY_INDEX=dp4_%s_native_param_by_index" % slug,
    ]
    subprocess.run([
        "cc", "-O2", "-std=c11", "-Wall", "-Wextra",
        "-I", os.path.join(ROOT, "dp4", "common"),
        "-I", os.path.join(ROOT, "dp4", "lib", "src"),
        "-I", os.path.join(ROOT, "dp4", "lib", "include"),
        "-I", os.path.join(ROOT, "dp4", "algorithms", slug),
        *defines,
        os.path.join(ROOT, "dp4", "c", "bench", "adapter_api.c"),
        os.path.join(ROOT, "dp4", "lib", "src", "native_paramvm.c"),
        os.path.join(ROOT, "dp4", "lib", "src", "native_paramvm_tables.c"),
        os.path.join(ROOT, "dp4", "algorithms", slug, "native_adapter.c"),
        os.path.join(ROOT, "dp4", "algorithms", slug, "native.c"),
        "-o", exe,
    ], check=True)
    return exe


def main():
    os.makedirs(TMP, exist_ok=True)
    osb = load(OS_PATH)
    for program, slug in PROGRAMS:
        path = os.path.join(ROOT, "dp4", "algorithms", slug, "manifest.json")
        with open(path) as f:
            doc = json.load(f)
        table = manifest.param_table(program, manifest.resolve_cfg(program))
        recs = records(osb, program)
        factory = factory_block(program)
        ops = build_ops(table, program)

        expected = []
        block = bytearray(factory)
        # The generated init() now embeds the record's load-time writes, so the
        # engine starts from that (non-zero) GPR state.  Seed the expectation
        # with the same GPR writes; the parameter scripts then overlay theirs.
        record_writes = pd.load_program(program)["writes"]
        words = {int(i): (int(v) & 0xFFFFFF)
                 for i, v in record_writes if int(i) < 0xC0}
        for op, idx, text in ops:
            p = table[idx]
            raw = expected_raw(p, text, op in (1, 3))
            if int(p["nbytes"]) == 1:
                block[int(p["off"])] = raw & 0xFF
            else:
                block[int(p["off"])] = (raw >> 8) & 0xFF
                block[int(p["off"]) + 1] = raw & 0xFF
            for g, val in vm_run(recs[int(p["off"])], bytes(block)):
                if g < 0xC0:
                    words[g] = val & 0xFFFFFF
            expected.append((bytes(block), dict(words)))

        spec = "\n".join("%d %d %s" % op for op in ops) + "\n"
        result = subprocess.run(
            [compile_harness(slug, doc["abi"])],
            input=spec, text=True, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, check=True)
        lines = result.stdout.splitlines()
        if len(lines) != 2 * len(ops):
            raise SystemExit("%s: got %d output lines, expected %d"
                             % (slug, len(lines), 2 * len(ops)))
        for j, (want_block, want_words) in enumerate(expected):
            got_block = bytes(int(v, 16) for v in lines[2 * j].split()[1:])
            if len(got_block) != len(factory) or got_block != want_block:
                raise SystemExit("%s op %d: block mismatch\n want %s\n got  %s"
                                 % (slug, j, want_block.hex(), got_block.hex()))
            for tok in lines[2 * j + 1].split()[1:]:
                gtxt, vtxt = tok.split(":")
                g, val = int(gtxt, 16), int(vtxt, 16)
                if val != want_words.get(g, 0):
                    raise SystemExit("%s op %d: GPR %02X = %06X, want %06X"
                                     % (slug, j, g, val, want_words.get(g, 0)))
        print("program %d (%s): %d setter calls, blocks and GPRs exact"
              % (program, slug, len(ops)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
