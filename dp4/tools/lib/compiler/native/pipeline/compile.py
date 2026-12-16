#!/usr/bin/env python3
"""Compiler driver for the generic DP/4 native compiler.

Examples:
    python3 dp4/tools/compile/native.py --program 1 --emit-all
    python3 dp4/tools/compile/native.py --emit-registry
    python3 dp4/tools/compile/native.py --emit-presets
    python3 dp4/tools/compile/native.py --program 10 --check
    python3 dp4/tools/compile/native.py --certify
    python3 dp4/tools/compile/native.py --emit-validation

``--emit-validation`` is the only place a validation program list appears.
Generation itself is driven entirely by metadata from the firmware, the OS
descriptor table and params.json.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import tempfile

from ..inputs.paths import (ALGORITHMS_DIR, BUILD_DIR, COMMON_DIR, LIB_INCLUDE_DIR,
                            LIB_SRC_DIR, ROOT)
from . import emit as emit_c, manifest, presets, registry

VALIDATION_PROGRAMS = (
    1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 19, 20, 21,
    22, 23, 24, 25, 26, 27, 28, 38, 39, 40, 41, 42, 45, 46, 47, 48, 50,
    53, 54, 55, 56, 57, 58, 59,
)
CHECK_CASES = (("dc", "preset", "factory"), ("random", "record", "factory"))


def _has_factory_block(program: int) -> bool:
    """True when the V1.15 algorithm table selects ``program``."""
    from ..transforms.decode import CompilerError, factory_block
    try:
        factory_block(program)
        return True
    except CompilerError:
        return False


def core_module():
    """Return the native compiler package with its core entry points bound."""
    import importlib
    import lib.compiler.native as nc
    found = {}
    for name in ("compile_program", "evaluate_program"):
        if hasattr(nc, name):
            found[name] = getattr(nc, name)
            continue
        for modname in ("model.ir", "transforms.decode", "transforms.machine",
                        "transforms.evaluator"):
            try:
                module = importlib.import_module(
                    "lib.compiler.native." + modname)
            except ImportError:
                continue
            if hasattr(module, name):
                found[name] = getattr(module, name)
                break
        if name not in found:
            raise SystemExit("native compiler core is not available yet: "
                             "missing %s" % name)
        setattr(nc, name, found[name])
    return nc


def emit_program(program: int) -> dict:
    """Compile one program and write its complete generated group."""
    emit_c.emit_paramvm_tables()
    nc = core_module()
    named = nc.compile_program(program)
    cfg = manifest.resolve_cfg(program)
    table = manifest.param_table(program, cfg)
    doc = manifest.build_manifest(named, cfg, table)
    outdir = os.path.join(ALGORITHMS_DIR, doc["slug"])
    paths = emit_c.emit_all(outdir, named, doc, table)
    manifest.write_manifest(os.path.join(outdir, "manifest.json"), doc)
    print("program %d: %s -> %s (%d IR statements, %d state fields)"
          % (program, doc["name"], outdir,
             len(getattr(named, "c_statements", None) or []),
             len(getattr(named, "c_state_fields", None) or [])))
    for path in paths:
        print("  " + os.path.relpath(path, ROOT))
    return doc


def _oracle_check(program: int, samples: int, source: str,
                  state: str, preset: str, produced: bytes) -> bool:
    """Compare the evaluator with the interpreter when that binary exists."""
    binary = os.path.join(BUILD_DIR, "dp4_render")
    if not os.path.isfile(binary) or not os.access(binary, os.X_OK):
        return False
    with tempfile.TemporaryDirectory(prefix="dp4-native-check-") as tmp:
        path = os.path.join(tmp, "reference.wav")
        cmd = [binary, str(samples), path,
               "--program", str(program), "--state", state,
               "--source", source, "--rom-dir", ROOT]
        if state == "preset":
            cmd.extend(("--preset", preset))
        result = subprocess.run(cmd, cwd=BUILD_DIR, text=True,
                                stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT)
        if result.returncode:
            raise SystemExit("program %d: dp4_render oracle failed: %s"
                             % (program, result.stdout.rstrip()))
        with open(path, "rb") as f:
            reference = f.read()
    if bytes(produced) != reference:
        raise SystemExit("program %d: evaluator differs from dp4_render for "
                         "%s/%s" % (program, state, source))
    return True


def check_program(program: int) -> None:
    """IR/evaluator checks, including an exact oracle check when available."""
    nc = core_module()
    named = nc.compile_program(program)
    if not getattr(named, "c_statements", None):
        raise SystemExit("program %d: flow program has no c_statements" % program)
    if not getattr(named, "c_state_fields", None):
        raise SystemExit("program %d: flow program has no c_state_fields" % program)
    if not getattr(named, "program", None):
        raise SystemExit("program %d: flow program has no ProgramInput" % program)

    samples = 256
    byte_count = 0
    oracle_used = False
    cases = CHECK_CASES
    if not _has_factory_block(program):
        # No algorithm-table entry: the OS/interpreter can only render the
        # record's load-time state, so validate that state on both sources.
        cases = (("dc", "record", "factory"), ("random", "record", "factory"))
    for source, state, preset in cases:
        first = nc.evaluate_program(program, samples, source, preset, state)
        second = nc.evaluate_program(program, samples, source, preset, state)
        if not isinstance(first, (bytes, bytearray)) or not first:
            raise SystemExit("program %d: evaluator returned no samples" % program)
        if bytes(first) != bytes(second):
            raise SystemExit("program %d: evaluator is not deterministic for "
                             "%s/%s" % (program, state, source))
        oracle_used |= _oracle_check(program, samples, source, state,
                                     preset, bytes(first))
        byte_count += len(first)

    cfg = manifest.resolve_cfg(program)
    table = manifest.param_table(program, cfg)
    doc = manifest.build_manifest(named, cfg, table)
    path = os.path.join(ALGORITHMS_DIR, doc["slug"], "manifest.json")
    if os.path.isfile(path):
        on_disk = manifest.read_manifest(path)
        if on_disk != manifest.disk_view(doc):
            raise SystemExit("program %d: %s is stale; rerun --emit-all"
                             % (program, path))
    print("program %d: check OK (%d IR statements, %d evaluator bytes%s)"
          % (program, len(named.c_statements), byte_count,
             ", exact dp4_render oracle" if oracle_used else ", oracle not built"))


def syntax_check(sources: list[str]) -> None:
    lib_include = LIB_INCLUDE_DIR
    legacy_include = os.path.join(lib_include, "dp4")
    cmd = ["cc", "-fsyntax-only", "-std=c11", "-Wall", "-Wextra",
           "-I", COMMON_DIR, "-I", LIB_SRC_DIR, "-I", lib_include,
           "-I", legacy_include] \
        + sorted(sources)
    print(" ".join(os.path.relpath(a, ROOT) if os.path.isabs(a) else a
                   for a in cmd))
    result = subprocess.run(cmd, cwd=ROOT, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if result.stdout:
        print(result.stdout.rstrip())
    if result.returncode:
        raise SystemExit("cc -fsyntax-only failed with status %d"
                         % result.returncode)


def certify() -> None:
    """Syntax-check all generated C, regenerating the registry if needed."""
    _header, source, manifests = registry.write_registry(
        allowed=VALIDATION_PROGRAMS)
    if not manifests:
        raise SystemExit("no program manifests found; run --emit-all or "
                         "--emit-validation first")
    preset_path, preset_count = presets.emit_presets(VALIDATION_PROGRAMS)
    print("presets: %s (%d presets)"
          % (os.path.relpath(preset_path, ROOT), preset_count))
    sources = [source,
               preset_path,
               os.path.join(LIB_SRC_DIR, "native_paramvm.c"),
               os.path.join(LIB_SRC_DIR, "native_paramvm_tables.c")]
    for number in sorted(manifests):
        outdir = os.path.join(ALGORITHMS_DIR, manifests[number]["slug"])
        for name in ("native.c", "native_meta.c", "native_adapter.c"):
            path = os.path.join(outdir, name)
            if not os.path.isfile(path):
                raise SystemExit("missing generated source: %s" % path)
            sources.append(path)
    syntax_check(sources)
    print("certify OK (%d generated translation units)" % len(sources))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--program", type=int, metavar="N",
                    help="numeric DP/4 program ID")
    ap.add_argument("--emit-all", action="store_true",
                    help="emit native.*, params, meta and manifest.json")
    ap.add_argument("--emit-registry", action="store_true",
                    help="regenerate dp4/lib/src/native_registry.{h,c}")
    ap.add_argument("--emit-presets", action="store_true",
                    help="regenerate dp4/lib/generated/native_presets.c")
    ap.add_argument("--check", action="store_true",
                    help="run IR and evaluator checks for --program")
    ap.add_argument("--certify", action="store_true",
                    help="run cc -fsyntax-only on all generated C")
    ap.add_argument("--emit-validation", action="store_true",
                    help="emit the validation corpus and the central registry")
    args = ap.parse_args(argv)

    if args.emit_validation:
        for program in VALIDATION_PROGRAMS:
            emit_program(program)
        registry.write_registry(allowed=VALIDATION_PROGRAMS)
        print("registry: %s, %s" % (
            os.path.relpath(registry.HEADER_PATH, ROOT),
            os.path.relpath(registry.SOURCE_PATH, ROOT)))
        preset_path, preset_count = presets.emit_presets(VALIDATION_PROGRAMS)
        print("presets: %s (%d presets)"
              % (os.path.relpath(preset_path, ROOT), preset_count))
        return 0
    if args.emit_presets:
        preset_path, preset_count = presets.emit_presets(VALIDATION_PROGRAMS)
        print("presets: %s (%d presets)"
              % (os.path.relpath(preset_path, ROOT), preset_count))
        return 0
    if args.emit_registry:
        header, source, manifests = registry.write_registry(
            allowed=VALIDATION_PROGRAMS)
        print("registry: %s, %s (%d available programs, 62 entries)"
              % (os.path.relpath(header, ROOT),
                 os.path.relpath(source, ROOT), len(manifests)))
        return 0
    if args.certify:
        certify()
        return 0
    if args.program is None:
        ap.error("--program N is required unless --emit-registry, "
                 "--emit-presets, --certify or --emit-validation is given")
    if args.check:
        check_program(args.program)
        return 0
    # --emit-all is the default action for an explicit program.
    emit_program(args.program)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
