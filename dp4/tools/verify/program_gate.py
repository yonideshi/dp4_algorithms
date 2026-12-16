#!/usr/bin/env python3
"""program_gate.py - S7 acceptance gate (native vs interpreter).

This gate verifies dp4_native_render is
byte-identical to dp4_render for a program's record/preset states and common
sources, and that GPR dumps match. Cross-check parameter/render behavior is
covered by check-native and check-adapter; this keeps the per-program CLI.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(TOOLS))
C = os.path.join(ROOT, "dp4", "c")

sys.path.insert(0, TOOLS)
sys.dont_write_bytecode = True
from lib.verify.gate_specs import SPECS


class GateError(Exception):
    pass


def fail(msg: str) -> None:
    raise GateError(msg)


def note(spec, msg: str) -> None:
    print("%s_gate: %s" % (spec["slug"], msg), flush=True)


def normalize(text: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]", "", text.lower())


def resolve(text: str):
    key = normalize(text)
    for spec in SPECS:
        candidates = [str(spec["program"]), "%02d" % spec["program"],
                      spec["slug"], spec["name"], spec["prefix"], spec.get("out_dir", "")]
        candidates.extend(spec.get("aliases", ()))
        if any(normalize(c) == key for c in candidates):
            return spec
    return None


def run(argv, check=True, cwd=C):
    res = subprocess.run(argv, cwd=cwd, capture_output=True, text=True)
    if check and res.returncode:
        fail("%s failed (%d):\n%s%s" % (" ".join(os.path.basename(a) for a in argv[:2]),
              res.returncode, res.stdout, res.stderr))
    return res


def sha(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def render(binname, args, out=None):
    argv = [os.path.join(C, binname)]
    if binname == "dp4_render":
        argv += ["--rom-dir", ROOT]
    argv += list(args)
    if out is not None:
        argv.append(out)
    return run(argv)


def dump(binname, args):
    return render(binname, args).stdout


def cmp_file(a, b, label):
    if sha(a) != sha(b):
        fail("%s differ" % label)


def states_for(spec):
    return ("record",) if spec["program"] in (42, 56, 57, 58) else ("record", "preset")


def state_args(state):
    return ["--state", "preset", "--preset", "factory"] if state == "preset" else ["--state", "record"]


def stage(spec, out):
    prog = str(spec["program"])
    for state in states_for(spec):
        sa = state_args(state)
        for src in ("imp", "dc", "random"):
            ref = os.path.join(out, f"ref_{state}_{src}.wav")
            nv = os.path.join(out, f"nv_{state}_{src}.wav")
            common = ["--program", prog] + sa + ["--samples", "20000", "--source", src]
            render("dp4_render", common, ref)
            render("dp4_native_render", common, nv)
            cmp_file(ref, nv, f"WAV {state}/{src}")
        # gpr dump
        refd = dump("dp4_render", ["--program", prog] + sa + ["--dump-gprs"])
        nvd = dump("dp4_native_render", ["--program", prog] + sa + ["--dump-gprs"])
        if refd != nvd:
            fail(f"GPR dump differs ({state})")
        note(spec, f"{state}: WAVs and GPR dump byte-identical to dp4_render")

    # basic CLI parity
    for flag in ("--list-params", "--list-presets"):
        r1 = render("dp4_render", ["--program", prog, flag]).stdout
        r2 = render("dp4_native_render", ["--program", prog, flag]).stdout
        if r1 != r2:
            fail(f"{flag} output differs")
    note(spec, "--list-params/--list-presets parity PASS")

    # a panel --set smoke test (first param if any)
    lp = render("dp4_render", ["--program", prog, "--list-params"]).stdout.splitlines()
    params = []
    for ln in lp:
        # lines like: "  1. Decay          0.70..250.0 s"
        ln = ln.strip()
        if not ln or ln.startswith("program") or ln.startswith("slot") or ln.lower().startswith("param"):
            continue
        import re
        m = re.match(r"\d+\.\s+(.*?)\s{2,}", ln)
        if m:
            params.append(m.group(1).strip())
    if params:
        name = params[0]
        # use panel value 50 where valid; just ensure both frontends accept same command shape
        ref = os.path.join(out, "set_ref.wav")
        nv = os.path.join(out, "set_nv.wav")
        args = ["--program", prog, "--state", "preset", "--preset", "factory",
                "--set", f"{name}=50", "--samples", "4000", "--source", "imp"]
        r1 = run([os.path.join(C, "dp4_render"), "--rom-dir", ROOT] + args + [ref], check=False)
        r2 = run([os.path.join(C, "dp4_native_render")] + args + [nv], check=False)
        if r1.returncode == 0 and r2.returncode == 0:
            cmp_file(ref, nv, f"--set {name}=50")
            note(spec, f"--set smoke ({name}=50) parity PASS")
        else:
            # try raw=0
            args[-3] = f"{name}=raw:0"
            render("dp4_render", args, ref)
            render("dp4_native_render", args, nv)
            cmp_file(ref, nv, f"--set {name}=raw:0")
            note(spec, f"--set smoke ({name}=raw:0) parity PASS")
    note(spec, "PASS")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("program", nargs="?")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    if args.list:
        for s in SPECS:
            print(f"{s['program']:>2}  {s['name']:<20}  {s['slug']}")
        return 0
    if not args.program:
        ap.error("program required")
    spec = resolve(args.program)
    if not spec:
        print(f"unknown program: {args.program}", file=sys.stderr)
        print("known:", ", ".join(str(s["program"]) for s in SPECS), file=sys.stderr)
        return 2
    run(["make", "-s", "dp4_render", "dp4_native_render"])
    with tempfile.TemporaryDirectory(prefix="dp4_gate_") as td:
        try:
            stage(spec, td)
        except GateError as e:
            print(f"{spec['slug']}_gate: FAIL: {e}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
