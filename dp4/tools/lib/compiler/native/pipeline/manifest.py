#!/usr/bin/env python3
"""Generic manifest construction for the DP/4 native compiler.

A manifest is the tool-readable description of one generated program group.  It
is built entirely from the flow program produced by the core compiler and from the
generic program metadata already used by ``dp4/tools/compile/sfg.py``.  There
are no program-number decisions here: names, slugs, prefixes, record
coordinates and parameter descriptions all arrive as data.
"""
from __future__ import annotations

import json
import math
import os

from ..inputs import firmware as fw
from ... import program_data as pd
from ..inputs.artifacts import (
    catalog_entries, catalog_entry, discover_manifests, read_manifest,
)
from ..inputs.paths import (
    ALGORITHMS_DIR, OUT_MANIFEST, PROGRAMS_DIR, ROOT,
)
from ..model.ir import COMPILER_VERSION
from ..transforms.decode import CompilerError, default_block, factory_block


def load_sfg():
    """Compatibility shim: shared program-data helpers."""
    return pd


def hex_addr(value) -> str:
    """Stable hexadecimal rendering for record/descriptor coordinates."""
    if isinstance(value, str):
        return value
    if value is None:
        return ""
    if isinstance(value, int):
        return "0x%X" % value
    return str(value)




def _has_factory_block(program: int) -> bool:
    """True when the V1.15 algorithm table selects ``program``."""
    try:
        factory_block(program)
        return True
    except CompilerError:
        return False


def resolve_cfg(program: int) -> dict:
    """Generic SFG config, with a safe fallback for unresolvable metadata."""
    sfg = load_sfg()
    missing = getattr(sfg, "ProgramResolutionError", SystemExit)
    try:
        return sfg.resolve_program(program)
    except (missing, SystemExit):
        cfg = sfg.minimal_cfg(program)
        cfg["_generic_fallback"] = True
        return cfg


_PREFIX_MAP: dict[str, dict[int, str]] | None = None


def _program_prefixes() -> dict[str, dict[int, str]]:
    """Map each params.json prefix to the programs that use it.

    The metadata generator derives a prefix from the initials of the slug words,
    so distinct programs can share one (for example ``NonLin Reverb1/2/3`` all
    become ``nr``).  C symbols must stay unique inside the registry, so the
    manifest builder disambiguates every later program with its ROM number.
    """
    global _PREFIX_MAP
    if _PREFIX_MAP is not None:
        return _PREFIX_MAP
    found: dict[str, dict[int, str]] = {}
    try:
        names = sorted(os.listdir(PROGRAMS_DIR))
    except OSError:
        names = []
    for entry in names:
        path = os.path.join(PROGRAMS_DIR, entry, "params.json")
        try:
            with open(path) as f:
                doc = json.load(f)
        except (OSError, ValueError):
            continue
        try:
            number = int(doc.get("program"))
        except (TypeError, ValueError):
            try:
                number = int(entry.split("_", 1)[0])
            except ValueError:
                continue
        prefix = doc.get("prefix")
        if prefix:
            found.setdefault(str(prefix), {})[number] = entry
    _PREFIX_MAP = found
    return found


def unique_prefix(number: int, prefix: str) -> str:
    """Keep the first program's prefix, suffix later collisions with the slot."""
    used = _program_prefixes()
    if len(used.get(prefix, {})) < 2:
        return prefix
    first = min(used[prefix])
    if number <= first:
        return prefix
    candidate = "%s%d" % (prefix, number)
    while candidate in used:
        candidate += "_"
    return candidate


def param_table(program: int, cfg: dict | None = None) -> list[dict]:
    """Build generic parameter descriptors through the SFG table logic."""
    if cfg is None:
        cfg = resolve_cfg(program)
    if not cfg.get("params_json") or not cfg.get("nparams"):
        return []
    sfg = load_sfg()
    raw = sfg.load_program(program)
    with open(cfg["params_json"]) as f:
        doc = json.load(f)
    return sfg.build_param_table(doc, raw["uc"], raw["osb"],
                                 cfg["first_record"], cfg["nparams"],
                                 program=program)


def _normalize_params(values, table: list[dict]) -> list[dict]:
    """Manifest-facing parameter summaries from either IR params or a table."""
    src = list(values) if values else list(table)
    out = []
    for i, p in enumerate(src):
        if not isinstance(p, dict):
            continue
        name = (p.get("manual_name") or p.get("panel_name") or p.get("name")
                or "")
        range_text = (p.get("range_text") or p.get("panel_range") or "")
        entry = dict(
            name=str(name),
            panel_name=str(p.get("rom_label") or name),
            block_offset=int(p.get("block_offset") or p.get("off") or 0),
            block_bytes=int(p.get("block_bytes") or p.get("nbytes") or 0),
            kind=int(p.get("kind") or 0),
            min_raw=p.get("min_raw"),
            max_raw=p.get("max_raw"),
            panel_range=str(range_text),
            ui=str(p.get("ui") or "continuous"),
            min_value=float(p.get("min_value") or 0.0),
            max_value=float(p.get("max_value") or 0.0),
            value_step=float(p.get("value_step") or 0.0),
            step_count=len(p.get("labels") or []),
            inf_step=int(p.get("inf_step", -1)),
            default_index=int(p.get("default_index", -1)),
        )
        if p.get("unit"):
            entry["unit"] = str(p["unit"])
        if p.get("labels"):
            entry["labels"] = [str(v) for v in p["labels"]]
        if p.get("values") is not None:
            entry["values"] = [
                None if math.isinf(float(v)) else float(v)
                for v in p["values"]
            ]
        if p.get("suffix"):
            entry["suffix"] = str(p["suffix"])
        if p.get("zero_label"):
            entry["zero_label"] = str(p["zero_label"])
        unit = p.get("unit") or p.get("units")
        if unit:
            entry["unit"] = str(unit)
        out.append(entry)
    return out


def _io_summary(named, prefix: str) -> dict:
    """Canonical input/output names, inferred from IR roles when necessary."""
    io = getattr(named, "io", None) or {}
    inputs = io.get("inputs") or io.get("in") or []
    outputs = io.get("outputs") or io.get("out") or []
    if not inputs and not outputs:
        for key in ("in_l", "in_r", "out_l", "out_r"):
            if io.get(key) is not None:
                (inputs if key.startswith("in") else outputs).append(
                    str(io[key]))
    roles = getattr(named, "roles", None) or {}
    if not inputs:
        inputs = [name for name, role in sorted(roles.items())
                  if "input" in str(role).lower() or str(role).lower() in
                  ("in_l", "in_r", "in", "mailbox_in")]
    if not outputs:
        outputs = [name for name, role in sorted(roles.items())
                   if "output" in str(role).lower() or str(role).lower() in
                   ("out_l", "out_r", "out", "mailbox_out")]
    if not inputs:
        inputs = ["in_l", "in_r"]
    if not outputs:
        outputs = ["out_l", "out_r"]
    return dict(inputs=[str(v) for v in inputs],
                outputs=[str(v) for v in outputs])


def build_manifest(named, cfg: dict | None = None,
                   table: list[dict] | None = None,
                   catalog: dict | None = None,
                   available: bool = True) -> dict:
    """Assemble one manifest document from a flow program plus generic metadata."""
    prog = named.program
    sfg = load_sfg()
    number = int(prog.program)
    if catalog is None:
        catalog = catalog_entry(number) or {}

    name = (getattr(prog, "name", None) or (cfg or {}).get("name")
            or catalog.get("name") or "Program %d" % number)
    slug = (getattr(prog, "slug", None) or (cfg or {}).get("slug")
            or sfg.slugify(name))
    prefix = (getattr(prog, "prefix", None) or (cfg or {}).get("prefix")
              or sfg.prefix_from_slug(slug))
    cfg_slug = (cfg or {}).get("slug")
    cfg_prefix = (cfg or {}).get("prefix")
    if not (cfg or {}).get("_generic_fallback"):
        if cfg_slug and getattr(prog, "slug", None) and cfg_slug != prog.slug:
            raise SystemExit("program %d: slug %r disagrees with params.json %r"
                             % (number, prog.slug, cfg_slug))
        if cfg_prefix and getattr(prog, "prefix", None) and cfg_prefix != prog.prefix:
            raise SystemExit("program %d: prefix %r disagrees with params.json %r"
                             % (number, prog.prefix, cfg_prefix))
    prefix = unique_prefix(number, prefix)

    if table is None:
        table = param_table(number, cfg)
    # The manifest's params describe the adapter table emitted into
    # native_adapter.c.
    # The OS descriptor count is kept separately below; they are not the same
    # number (the ROM has 31 descriptor records but only 20 manual-name entries
    # for program 1, for example).
    params = _normalize_params(table, table)
    os_param_count = (len(getattr(prog, "params", None) or [])
                      or (cfg or {}).get("nparams") or len(params))

    instructions = len(prog.instructions)
    nstep = len(prog.instructions)
    state_fields = list(getattr(named, "c_state_fields", None) or [])
    statements = list(getattr(named, "c_statements", None) or [])
    helpers = list(getattr(named, "c_helpers", None) or [])
    # The adapter table is record-ordered and includes invisible mix/volume
    # no-ops; its size is needed by the registry and meta initialisers.
    from . import emit as emit_c
    adapter_nparams = len(emit_c.adapter_entries(number, table))

    abi = dict(
        state_type="%s_nv_state_t" % prefix,
        init="%s_nv_init" % prefix,
        apply_writes="%s_nv_apply_writes" % prefix,
        apply_params="%s_nv_apply_params" % prefix,
        apply_live="%s_nv_apply_live" % prefix,
        process="%s_nv_process" % prefix,
        run_sample="%s_nv_run_sample" % prefix,
        meta_symbol="dp4_%s_native_program_meta" % slug,
        adapter_init="%s_nv_registry_init" % prefix,
        adapter_apply="%s_nv_registry_apply" % prefix,
        adapter_apply_live="%s_nv_registry_apply_live" % prefix,
        adapter_process="%s_nv_registry_process" % prefix,
        adapter_free="%s_nv_registry_free" % prefix,
        gprs="%s_nv_gprs" % prefix,
        adapter_gprs="%s_nv_registry_gprs" % prefix,
        nstep_macro="%s_NV_NSTEP" % prefix.upper(),
        nparams=len(params),
        adapter_nparams=adapter_nparams,
        allow_input=1,
    )

    doc = dict(
        program=number,
        name=str(name),
        slug=str(slug),
        prefix=str(prefix),
        record=dict(
            bank=int(prog.bank),
            offset=hex_addr(prog.record_offset),
            instructions=instructions,
        ),
        descriptor=dict(
            address=hex_addr(prog.descriptor),
            param_count=int(os_param_count),
        ),
        record_writes=[[int(i), int(v)] for i, v in
                       (getattr(prog, "writes", None) or [])],
        dram_init=(dict(dest=int(getattr(prog, "dram_dest", 0)),
                        words=[int(w) for w in prog.dram_init])
                   if getattr(prog, "dram_init", None) else None),
        factory_block=default_block(number).hex(),
        has_factory=_has_factory_block(number),
        abi=abi,
        io=_io_summary(named, prefix),
        params=params,
        generated=dict(
            compiler_version=COMPILER_VERSION,
            available=bool(available),
        ),
    )
    doc["ir"] = dict(nstep=nstep,
                     state_fields=len(state_fields),
                     helpers=len(helpers),
                     statements=len(statements))
    return doc


def disk_view(doc: dict) -> dict:
    """The pruned document serialized to ``manifest.json``.

    ``build_manifest`` keeps the full document in memory because the emitters
    consume the record, write list, factory block and parameter summaries;
    only the stable identity, ABI symbol names and generation provenance are
    written to disk.
    """
    return dict(
        program=doc["program"],
        name=doc["name"],
        slug=doc["slug"],
        prefix=doc["prefix"],
        abi=dict(doc["abi"]),
        generated={k: doc["generated"][k]
                   for k in ("compiler_version",)
                   if k in doc["generated"]},
    )


def write_manifest(path: str, doc: dict) -> None:
    """Write the pruned manifest with stable field order and LF line endings."""
    parent = os.path.dirname(path)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", newline="\n") as f:
        json.dump(disk_view(doc), f, indent=2)
        f.write("\n")


