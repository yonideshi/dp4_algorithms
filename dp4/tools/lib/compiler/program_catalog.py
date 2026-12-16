#!/usr/bin/env python3
"""All-slot DP/4 program catalog and parameter table generator (library form).

The catalog is generated entirely from committed firmware artifacts: the 62 OS
program entries in ``dp4/out/manifest.json`` and the V1.15 ROM images.  For every
valid slot the generic ROM-derived parameter metadata (``extract.program_params``)
is turned into a real ``dp4_param_desc_t`` table by the same SFG table builder
used by the per-program renderers.  Slugs come from the manifest and are
overridden by the deterministic slug/name maps in the generated per-program
manifests under ``dp4/algorithms``.

Output: ``dp4/ref/program_catalog.h`` and ``dp4/ref/program_catalog.c``.
Nothing is written under ``dp4/out`` or ``dp4/algorithms``.

Usage (CLI entry point):
    python3 dp4/tools/compile/program_catalog.py --emit-all
    python3 dp4/tools/compile/program_catalog.py --check
    python3 dp4/tools/compile/program_catalog.py --certify
"""
from __future__ import annotations

import argparse
import difflib
import os
import re
import subprocess
import tempfile

from lib.c_text import c_string as c_literal
from lib.c_text import comment as c_comment
from lib.compiler import program_data as sfg
from lib.compiler.native.inputs.artifacts import catalog_entries, discover_manifests
from lib.compiler.native.inputs.paths import (COMMON_DIR, OS_PATH, REF_DIR,
                                              ROOT, UC_PATH)
from lib.firmware import params as DP

# The CLI entry points put dp4/tools on sys.path.  Import the existing generic
# metadata builder by name; this library module does not modify sys.path.
from extract import program_params as PP  # noqa: E402

HEADER_PATH = os.path.join(REF_DIR, "program_catalog.h")
SOURCE_PATH = os.path.join(REF_DIR, "program_catalog.c")

_GUARD = "DP4_PROGRAM_CATALOG_H"


def _slug_overrides() -> dict[int, tuple[str, str]]:
    """Deterministic program -> (slug, name) overrides from algorithm manifests."""
    out: dict[int, tuple[str, str]] = {}
    for number, (_path, doc) in discover_manifests().items():
        slug = doc.get("slug")
        name = doc.get("name")
        if slug is not None and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(slug)):
            raise SystemExit("program %d: invalid slug override %r"
                             % (number, slug))
        out[number] = (str(slug) if slug else None, str(name) if name else None)
    return out


def build_catalog() -> list[dict]:
    """Resolve all valid OS slots into catalog rows with real param tables."""
    osb = DP.load(OS_PATH)
    uc = DP.load(UC_PATH)
    catalog = catalog_entries()
    if len(catalog) != DP.OS_PROGRAM_COUNT:
        raise SystemExit("dp4/out/manifest.json: expected %d programs, found %d"
                         % (DP.OS_PROGRAM_COUNT, len(catalog)))

    entries: dict[int, dict] = {}
    for entry in catalog:
        slot = int(entry["program"])
        if slot in entries:
            raise SystemExit("dp4/out/manifest.json: duplicate program %d" % slot)
        if not entry.get("name"):
            raise SystemExit("dp4/out/manifest.json: program %d has no name"
                             % slot)
        entries[slot] = entry
    if sorted(entries) != list(range(DP.OS_PROGRAM_COUNT)):
        raise SystemExit("dp4/out/manifest.json: programs are not slots "
                         "0..%d" % (DP.OS_PROGRAM_COUNT - 1))

    overrides = _slug_overrides()
    rows = []
    for slot in range(DP.OS_PROGRAM_COUNT):  # never probe a slot past the OS count
        if not 0 <= slot < DP.OS_PROGRAM_COUNT:
            raise SystemExit("program %d: invalid OS slot" % slot)
        entry = entries[slot]
        name = str(entry["name"])
        override_slug, _override_name = overrides.get(slot, (None, None))
        slug = override_slug or sfg.slugify(name)

        cfg = PP.resolve_cfg(slot, osb)
        doc = PP.build_doc(slot, uc, osb, cfg)
        algo = [r for r in doc.get("records", [])
                if r.get("category") == "algorithm_parameter"]
        if algo:
            first = min(int(r["index"]) for r in algo)
            count = len(algo)
            params = sfg.build_param_table(doc, uc, osb, first, count,
                                            program=slot)
        else:
            params = []
        rows.append(dict(program=slot, name=name, slug=slug,
                         display_name=name, params=params))
    return rows


def _c_float(value) -> str:
    """C float literal for a ROM display-table value."""
    v = float(value)
    if v != v:
        return "NAN"
    if v == float("inf"):
        return "INFINITY"
    if v == float("-inf"):
        return "-INFINITY"
    if v == 0.0 or 1e-4 <= abs(v) < 1e9:
        return "%.2ff" % v
    return ("%.9g" % v) + "f"


def _c_double(value) -> str:
    """C double literal for a step value (inf is a real display value)."""
    v = float(value)
    if v != v:
        return "NAN"
    if v == float("inf"):
        return "INFINITY"
    if v == float("-inf"):
        return "-INFINITY"
    if v == 0.0 or 1e-4 <= abs(v) < 1e9:
        text = "%.9g" % v
    else:
        text = "%.17g" % v
    if "." not in text and "e" not in text and "E" not in text:
        text += ".0"
    return text


def _ui_code(ui: str) -> int:
    return {"continuous": 0, "stepped": 1, "enum": 2}.get(str(ui), 0)


def _step_rows(p: dict) -> list[dict]:
    """Step display rows for one parameter (empty for continuous)."""
    labels = p.get("labels")
    if not labels:
        return []
    values = p.get("values") or [float("nan")] * len(labels)
    suffix = p.get("suffix") or ""
    rows = []
    for i, label in enumerate(labels):
        value = values[i] if i < len(values) else float("nan")
        text = ("%s%s" % (label, suffix)) if suffix else str(label)
        rows.append(dict(value=value, label=text,
                         raw=int(p["min_raw"]) + i))
    return rows


def _tags(params: list[dict]) -> list[str]:
    """Unique C-safe symbol fragments for one program's conversion arrays."""
    used: set[str] = set()
    out = []
    for p in params:
        base = sfg.c_tag(str(p.get("name") or "parameter")) or "parameter"
        tag = base
        n = 2
        while tag in used:
            tag = "%s_%d" % (base, n)
            n += 1
        used.add(tag)
        out.append(tag)
    return out


def _render_header(rows: list[dict]) -> str:
    L = [
        "/* DP/4 all-slot program catalog - GENERATED by",
        " * `python3 dp4/tools/compile/program_catalog.py --emit-all`.",
        " * Do not hand-edit: regenerate from dp4/out/manifest.json and the ROMs. */",
        "#ifndef %s" % _GUARD,
        "#define %s" % _GUARD,
        "",
        '#include "param_desc.h"',
        "",
        "typedef struct {",
        "    int program;",
        "    const char *name;",
        "    const char *slug;",
        "    const char *display_name;",
        "    const dp4_param_desc_t *params;",
        "    int nparams;",
        "} dp4_program_info_t;",
        "",
        "int dp4_program_catalog_count(void);",
        "const dp4_program_info_t *dp4_program_catalog_at(int index);",
        "const dp4_program_info_t *dp4_program_catalog_find(int program);",
        "const dp4_param_desc_t *dp4_program_params(int program, int *nparams);",
        "",
        "#endif /* %s */" % _GUARD,
        "",
    ]
    return "\n".join(L)


def _render_source(rows: list[dict]) -> str:
    L = [
        "/* DP/4 all-slot program catalog - GENERATED, do not edit. */",
        '#include "program_catalog.h"',
        "",
        "#include <math.h>",
        "#include <stddef.h>",
        "",
    ]
    for row in rows:
        slot = row["program"]
        params = row["params"]
        L.append("/* program %d: %s */"
                 % (slot, c_comment(row["name"])))
        if not params:
            L.append("")
            continue
        tags = _tags(params)
        for p, tag in zip(params, tags):
            prefix = "p%02d_%s" % (slot, tag)
            if p["kind"] == sfg.KIND_PANEL:
                values = p["panel_to_raw"] or []
                L.append("static const uint16_t %s_to_raw[] = {" % prefix)
                for i in range(0, len(values), 12):
                    L.append("    "
                             + ", ".join(str(int(v)) for v in values[i:i + 12])
                             + ",")
                L.append("};")
            elif p["kind"] == sfg.KIND_TABLE:
                values = p["raw_to_value"] or []
                L.append("static const float %s_seconds[] = {" % prefix)
                for i in range(0, len(values), 6):
                    L.append("    "
                             + ", ".join(_c_float(v) for v in values[i:i + 6])
                             + ",")
                L.append("};")
            else:
                continue
            L.append("")
        for p, tag in zip(params, tags):
            rows_ = _step_rows(p)
            if not rows_:
                continue
            prefix = "p%02d_%s" % (slot, tag)
            L.append("static const dp4_param_step_t %s_steps[] = {" % prefix)
            for step in rows_:
                L.append("    { %s, %s, %d },"
                         % (_c_double(step["value"]),
                            c_literal(step["label"]), int(step["raw"])))
            L.extend([
                "};",
                "",
            ])
        L.append("static const dp4_param_desc_t p%02d_params[] = {" % slot)
        for p, tag in zip(params, tags):
            prefix = "p%02d_%s" % (slot, tag)
            if p["kind"] == sfg.KIND_PANEL:
                ptrs = "%s_to_raw, NULL" % prefix
            elif p["kind"] == sfg.KIND_TABLE:
                ptrs = "NULL, %s_seconds" % prefix
            else:
                ptrs = "NULL, NULL"
            steps = ("%s_steps" % prefix) if _step_rows(p) else "NULL"
            unit = c_literal(p["unit"]) if p.get("unit") else "NULL"
            zero = (c_literal(p["zero_label"])
                    if p.get("zero_label") else "NULL")
            L.append(
                "    { %s, %d, %d, %d, %d, %d, %d, %d, %s, %s, "
                "%d, %s, %s, %s, %s, %s, %d, %d, %s, %d },"
                % (c_literal(p["name"]), int(p["off"]),
                   int(p["nbytes"]), int(p["kind"]),
                   int(p["min_raw"]), int(p["max_raw"]),
                   int(p["min_panel"]), int(p["max_panel"]),
                   c_literal(p["range_text"]), ptrs,
                   _ui_code(p.get("ui")), unit,
                   _c_double(p.get("min_value", 0.0)),
                   _c_double(p.get("max_value", 0.0)),
                   _c_double(p.get("value_step", 0.0)),
                   steps, len(_step_rows(p)), int(p.get("inf_step", -1)),
                   zero, int(p.get("default_index", -1))))
        L.extend([
            "};",
            "",
        ])

    L.append("/* Every OS program, in numeric order. */")
    L.append("static const dp4_program_info_t dp4_program_entries[%d] = {"
             % len(rows))
    for row in rows:
        slot = row["program"]
        table = "p%02d_params" % slot if row["params"] else "NULL"
        nparams = len(row["params"])
        L.append("    { %d, %s, %s, %s, %s, %d },"
                 % (slot, c_literal(row["name"]), c_literal(row["slug"]),
                    c_literal(row["display_name"]), table, nparams))
    L.extend([
        "};",
        "",
        "int dp4_program_catalog_count(void)",
        "{",
        "    return (int)(sizeof dp4_program_entries /",
        "                 sizeof dp4_program_entries[0]);",
        "}",
        "",
        "const dp4_program_info_t *dp4_program_catalog_at(int index)",
        "{",
        "    if (index < 0 || index >= dp4_program_catalog_count()) return NULL;",
        "    return &dp4_program_entries[index];",
        "}",
        "",
        "const dp4_program_info_t *dp4_program_catalog_find(int program)",
        "{",
        "    int i;",
        "    for (i = 0; i < dp4_program_catalog_count(); i++) {",
        "        if (dp4_program_entries[i].program == program)",
        "            return &dp4_program_entries[i];",
        "    }",
        "    return NULL;",
        "}",
        "",
        "const dp4_param_desc_t *dp4_program_params(int program, int *nparams)",
        "{",
        "    const dp4_program_info_t *info = dp4_program_catalog_find(program);",
        "    if (nparams) *nparams = 0;",
        "    if (!info || !info->params || info->nparams <= 0) return NULL;",
        "    if (nparams) *nparams = info->nparams;",
        "    return info->params;",
        "}",
        "",
    ])
    return "\n".join(L)


def generated_text() -> tuple[str, str]:
    """Render both generated files from the current firmware artifacts."""
    rows = build_catalog()
    return _render_header(rows), _render_source(rows)


def emit_all() -> None:
    header, source = generated_text()
    for path, text in ((HEADER_PATH, header), (SOURCE_PATH, source)):
        with open(path, "w", newline="\n") as f:
            f.write(text)
        print("wrote %s" % os.path.relpath(path, ROOT))


def check() -> None:
    """Compare generated text with the committed files, byte for byte."""
    header, source = generated_text()
    stale = []
    for path, text in ((HEADER_PATH, header), (SOURCE_PATH, source)):
        try:
            with open(path, newline="") as f:
                old = f.read()
        except OSError:
            old = None
        if old == text:
            print("%s: current" % os.path.relpath(path, ROOT))
            continue
        stale.append(path)
        rel = os.path.relpath(path, ROOT)
        if old is None:
            print("%s: missing" % rel)
        else:
            diff = difflib.unified_diff(old.splitlines(), text.splitlines(),
                                        fromfile=rel + " (committed)",
                                        tofile=rel + " (generated)", lineterm="")
            for line in list(diff)[:40]:
                print(line)
    if stale:
        raise SystemExit("catalog is stale; rerun `python3 "
                         "dp4/tools/compile/program_catalog.py --emit-all`")


def certify() -> None:
    """Syntax-check the generated C without touching the committed files."""
    header, source = generated_text()
    with tempfile.TemporaryDirectory(prefix="dp4-catalog-") as tmp:
        c_path = os.path.join(tmp, "program_catalog.c")
        h_path = os.path.join(tmp, "program_catalog.h")
        with open(h_path, "w", newline="\n") as f:
            f.write(header)
        with open(c_path, "w", newline="\n") as f:
            f.write(source)
        cmd = ["cc", "-fsyntax-only", "-std=c11", "-Wall", "-Wextra",
               "-I", COMMON_DIR, "-I", REF_DIR, c_path]
        print(" ".join(cmd))
        result = subprocess.run(cmd, cwd=ROOT, text=True,
                                stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT)
    if result.stdout:
        print(result.stdout.rstrip())
    if result.returncode:
        raise SystemExit("cc -fsyntax-only failed with status %d"
                         % result.returncode)
    print("certify OK (generated program catalog syntax)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--emit-all", action="store_true",
                      help="write the generated catalog (default)")
    mode.add_argument("--check", action="store_true",
                      help="compare generated text with the committed files")
    mode.add_argument("--certify", action="store_true",
                      help="run cc -fsyntax-only on the generated C")
    args = ap.parse_args(argv)

    if args.check:
        check()
    elif args.certify:
        certify()
    else:
        emit_all()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
