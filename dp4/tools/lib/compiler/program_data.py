"""Shared DP/4 program metadata helpers.

This module holds the ROM/program-metadata helpers that are shared by the
generic SFG metadata, the native compiler, and catalog generation.
It has no engine emitter and no CLI.
"""
from __future__ import annotations

import glob
import json
import math
import os
import re

from lib.c_text import c_string as c_literal
from lib.compiler.native.inputs.paths import (
    ALGORITHMS_DIR, OS_PATH, PROGRAMS_DIR, ROOT, UC_PATH,
)
from lib.es5510.tables import (
    OP_SEL, PATH_BOTH, PATH_DELAY, PATH_REG, RAM_DUMP, RAM_READ, RAM_TABLE,
    RAM_WRITE,
)
from lib.extract import records as EX
from lib.firmware import params as DP


class ProgramResolutionError(SystemExit):
    """A program's metadata could not be resolved into a usable config."""


_DIGIT_WORDS = {
    "0": "zero", "1": "one", "2": "two", "3": "three", "4": "four",
    "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine",
}


def slugify(name: str) -> str:
    """Generic name -> C-safe slug.

    Standalone digits are spelled out, so a leading "8" becomes "eight"
    instead of being dropped or left as an identifier-unsafe first character.
    Everything else is lowercased and non-alphanumerics collapse to single
    underscores.
    """
    s = re.sub(r"(?<![A-Za-z0-9])(\d)(?![A-Za-z0-9])",
               lambda m: _DIGIT_WORDS[m.group(1)], name)
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").lower()
    return s or "unnamed"


def c_tag(name: str) -> str:
    """C-safe identifier fragment for a manual parameter name."""
    return re.sub(r"[^A-Za-z0-9]+", "_", name.lower()).strip("_")


def prefix_from_slug(slug: str) -> str:
    """Generic symbol prefix: initials of the underscore-separated words."""
    parts = [w for w in slug.split("_") if w]
    return "".join(w[0] for w in parts) or "p"


def resolve_program(slot: int) -> dict:
    """Resolve all program metadata from the one NN_* directory found.

    Raises ProgramResolutionError (a SystemExit) with an actionable message if
    the directory, params.json, identity fields or parameter indices are
    missing or ambiguous.
    """
    if not os.path.isdir(PROGRAMS_DIR):
        raise ProgramResolutionError(
            f"{PROGRAMS_DIR} not found. dp4/out/ is generated data and is not included in this repository. "
            f"Regenerate it from your supplied DP4 ROM images with: python3 dp4/tools/extract/rom.py --rom-dir DIR")
    pattern = os.path.join(PROGRAMS_DIR, "%02d_*" % slot)
    dirs = sorted(p for p in glob.glob(pattern) if os.path.isdir(p))
    if not dirs:
        raise ProgramResolutionError(
            "program %d: no directory matches %s; generate the program metadata first with "
            "python3 dp4/tools/extract/program_params.py --program %d (requires dp4/out/ and ROM images)"
            % (slot, pattern, slot))
    if len(dirs) > 1:
        raise ProgramResolutionError(
            "program %d: %d directories match %s (%s); exactly one is "
            "required"
            % (slot, len(dirs), pattern,
               ", ".join(os.path.basename(d) for d in dirs)))

    out_prog = dirs[0]
    params_json = os.path.join(out_prog, "params.json")
    if not os.path.isfile(params_json):
        raise ProgramResolutionError(
            "program %d: missing %s; run dp4_program_params.py "
            "to generate it" % (slot, params_json))
    with open(params_json) as f:
        doc = json.load(f)

    for key in ("slot", "program"):
        if doc.get(key) != slot:
            raise ProgramResolutionError(
                "program %d: %s has %s=%r, expected %d"
                % (slot, params_json, key, doc.get(key), slot))
    if "name" not in doc:
        raise ProgramResolutionError(
            "program %d: %s has no 'name' field" % (slot, params_json))
    name = doc["name"]

    # Older params.json files have neither field; derive both generically.
    slug = doc.get("slug") or slugify(name)
    prefix = doc.get("prefix") or prefix_from_slug(slug)

    algo_recs = [r for r in doc.get("records", [])
                 if r.get("category") == "algorithm_parameter"]
    if any("index" not in r for r in algo_recs):
        raise ProgramResolutionError(
            "program %d: an algorithm_parameter record in %s has no 'index'"
            % (slot, params_json))
    algo = sorted(r["index"] for r in algo_recs)
    if algo and algo != list(range(algo[0], algo[0] + len(algo))):
        raise ProgramResolutionError(
            "program %d: non-contiguous algorithm_parameter record indices "
            "%s in %s" % (slot, algo, params_json))
    first_record, nparams = (algo[0], len(algo)) if algo else (0, 0)

    return dict(slot=slot, name=name, slug=slug, prefix=prefix,
                out_dir=os.path.join(ALGORITHMS_DIR, slug),
                out_prog=out_prog, params_json=params_json,
                first_record=first_record, nparams=nparams)


def minimal_cfg(slot: int) -> dict:
    """Fallback config for a program with no discoverable params.json.

    Only engine/derive-JSON emission to explicit paths is possible with this
    config: it has no parameter metadata and no default output paths.
    """
    return dict(slot=slot, slug="program%02d" % slot,
                name="Program %d" % slot, prefix="p%d" % slot,
                out_dir=None, out_prog=None, params_json=None,
                first_record=0, nparams=0)


def paths_from_cfg(cfg: dict) -> dict | None:
    """Default output paths for a resolved cfg (None when unresolved)."""
    if not cfg.get("out_dir") or not cfg.get("out_prog"):
        return None
    return dict(params=os.path.join(cfg["out_dir"], cfg["slug"] + "_params.c"),
                json=os.path.join(cfg["out_prog"], "derive.json"))


def be24(d: bytes, o: int) -> int:
    return (d[o] << 16) | (d[o + 1] << 8) | d[o + 2]


def load_program(slot: int) -> dict:
    uc = DP.load(UC_PATH)
    osb = DP.load(OS_PATH)
    ptr, param, b6, ucode, bank, pointers = DP.parse_descriptor(osb, slot)
    rec_off = bank * 0x2000 + (ucode - 0x2000)
    rec = EX.parse_record(uc, rec_off)
    if rec is None or not rec["complete"]:
        raise SystemExit("program %d: record 0x%06X did not parse"
                         % (slot, rec_off))

    indices = sorted(rec["instr"])
    if indices != list(range(len(indices))):
        raise SystemExit("program %d: non-contiguous instruction indices %s"
                         % (slot, indices[:8]))
    instrs = [rec["instr"][i] for i in range(len(indices))]

    # Record load-time GPR block, in ROM order (segments 01, 03, 04).
    writes: list[tuple[int, int]] = []
    for seg in rec["segments"]:
        t, off = seg["type"], seg["off"]
        if t == "01":
            for i in range(seg["n"]):
                o = off + 3 + 9 * i
                writes.append((seg["first"] + i, be24(uc, o)))
        elif t == "03":
            for i in range(seg["n"]):
                o = off + 3 + 3 * i
                writes.append((seg["first"] + i, be24(uc, o)))
        elif t == "04":
            for i in range(seg["n"]):
                o = off + 3 + 4 * i
                writes.append((uc[o], be24(uc, o + 1)))

    return dict(slot=slot, uc=uc, osb=osb, record_off=rec_off, bank=bank,
                descriptor=ptr, param_table=param, ucode=ucode,
                instrs=instrs, writes=writes, rec=rec,
                has_sigreg=any(i == 0xF9 for i, _ in writes))


KIND_PANEL, KIND_WORD16, KIND_TABLE = 0, 1, 2


def panel_to_raw_frac(min_raw: int, max_raw: int) -> tuple[int, list[int]]:
    frac = DP.FRAC
    lo_panel, hi_panel = frac[min_raw], frac[max_raw]
    table = []
    for p in range(lo_panel, hi_panel + 1):
        best, bestd = min_raw, 1 << 30
        for raw in range(min_raw, max_raw + 1):
            dd = abs(frac[raw] - p)
            if dd < bestd:
                best, bestd = raw, dd
        table.append(best)
    return lo_panel, table


def panel_to_raw_signed() -> tuple[int, int, list[int]]:
    frac = DP.FRAC
    table = []
    for p in range(-99, 100):
        best, bestd = 0, 1 << 30
        for raw in range(0, 256):
            v = frac[raw] if raw < 0x80 else -frac[256 - raw]
            dd = abs(v - p)
            if dd < bestd:
                best, bestd = raw, dd
        table.append(best)
    return -99, 99, table


# Canonical ROM parameter types.  The numeric record type is authoritative;
# type_name is a fallback for older metadata whose type_name is a legacy
# placeholder such as "type 0x01" or "type 0x12" (and is ignored when the
# numeric type is present).
PARAM_TYPE_CODES = {
    "positiveint": 0x00,
    "signedbyte": 0x01,
    "positivefrac": 0x02,
    "signedfrac": 0x03,
    "wordselector": 0x04,
    "word16": 0x06,
    "modsource": 0x11,
    "word16hz": 0x12,
    "moddestination": 0x14,
    "table": 0x15,
    "hiddenderived": 0x49,
    # aliases seen in older hand-written metadata
    "selector": 0x04,
    "word": 0x04,
    "modsrc": 0x11,
    "moddst": 0x14,
    "hidden": 0x49,
}
_KNOWN_PARAM_TYPES = frozenset(PARAM_TYPE_CODES.values())


def _int_value(value) -> int | None:
    """Parse a metadata integer: int, decimal string or 0x-prefixed string."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        try:
            return int(text, 0)
        except ValueError:
            pass
        text = re.sub(r"(?i)^type\s*", "", text)
        try:
            return int(text, 16)
        except ValueError:
            return None
    return None


def _type_key(value) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def _record_type(rec: dict) -> int | None:
    code = _int_value(rec.get("type"))
    if code in _KNOWN_PARAM_TYPES:
        return code
    canonical = PARAM_TYPE_CODES.get(_type_key(rec.get("type_name")))
    if canonical is not None:
        return canonical
    return code


def _record_f23(rec: dict, osb: bytes) -> int:
    """The descriptor's f23 field (table pointer or word range)."""
    ptr = _int_value(rec.get("record_cpu"))
    if ptr is None:
        raise SystemExit("parameter record %r: missing record_cpu" %
                         rec.get("index"))
    off = ptr - DP.OS_BASE
    if off < 0 or off + 4 > len(osb):
        raise SystemExit("parameter record %r: record_cpu 0x%04X outside OS "
                         "image" % (rec.get("index"), ptr))
    return DP.word_be(osb, off + 2)


def _read_table_strings(tptr: int, field: int, maxidx: int,
                        uc: bytes, osb: bytes, bank) -> list[str]:
    """Read a display table, honouring the ROM bank for ucode-space tables.

    ``DP.read_table_entries`` maps a sub-``OS_BASE`` pointer to ucode bank 10;
    give it a shifted pointer for other banks so the same ROM decoder does the
    actual reading (a bank-7 pointer 0x3B59 becomes 0x3B59 - 3*0x2000).
    """
    b = _int_value(bank)
    if b is None or b == 10 or tptr >= DP.OS_BASE:
        return DP.read_table_entries(tptr, field, maxidx, uc, osb)
    surrogate = tptr + (b - 10) * 0x2000
    if surrogate >= DP.OS_BASE:
        raise SystemExit("display table 0x%04X: bank %d cannot be read "
                         "through firmware params" % (tptr, b))
    return DP.read_table_entries(surrogate, field, maxidx, uc, osb)


def _table_info(rec: dict, uc: bytes, osb: bytes, code: int):
    """(max_index, ROM strings) for a selector/ModSource display table."""
    td = rec.get("display_table")
    bank = None
    if isinstance(td, dict):
        ptr = _int_value(td.get("pointer"))
        if ptr is None:
            raise SystemExit("parameter record %r: display_table has no "
                             "pointer" % rec.get("index"))
        tptr, field, maxidx = DP.table_descriptor(osb, ptr)
        md_field = _int_value(td.get("field_size"))
        md_maxidx = _int_value(td.get("max_index"))
        if md_field is not None:
            field = md_field
        if md_maxidx is not None:
            maxidx = md_maxidx
        bank = td.get("bank")
    else:
        tptr, field, maxidx = DP.table_descriptor(osb,
                                                  _record_f23(rec, osb))
    if code == 0x04 and bank is None:
        bank = 7          # Word/selector tables live in ucode bank 7
    if maxidx is None or maxidx < 0:
        maxidx = 0
    entries = _read_table_strings(tptr, field, maxidx, uc, osb, bank)
    return maxidx, entries


def _range_bounds(rec: dict) -> tuple[int, int]:
    lo = _int_value(rec.get("min"))
    hi = _int_value(rec.get("max"))
    if lo is None:
        lo = _int_value(rec.get("min_raw"))
    if hi is None:
        hi = _int_value(rec.get("max_raw"))
    if lo is None or hi is None:
        raise SystemExit("parameter record %r: missing min/max" %
                         rec.get("index"))
    return lo, hi


def _signed_byte_bounds(rec: dict) -> tuple[int, int]:
    """SignedByte panel bounds, tolerating legacy unsigned byte ranges."""
    lo, hi = _range_bounds(rec)
    if lo > hi:
        # Older metadata stored the raw bytes (208..24) rather than the
        # panel values (-48..24); decode both as two's-complement bytes.
        def signed(v):
            return v - 256 if 0x80 <= v <= 0xFF else v
        lo, hi = signed(lo), signed(hi)
        if lo > hi:
            lo, hi = hi, lo
    return lo, hi


def _word16_max(rec: dict, osb: bytes) -> int:
    """Upper bound for a Word16Hz parameter (f23 when min/max are bogus)."""
    lo = _int_value(rec.get("min"))
    hi = _int_value(rec.get("max"))
    if hi is None:
        hi = _int_value(rec.get("max_raw"))
    if hi is None or lo is None or hi <= 0 or hi <= lo:
        hi = _record_f23(rec, osb)
    if hi < 0 or hi > 0xFFFF:
        raise SystemExit("parameter record %r: bad Word16Hz max %r" %
                         (rec.get("index"), hi))
    return hi


UI_CONTINUOUS, UI_STEPPED, UI_ENUM = "continuous", "stepped", "enum"

_RANGE_UNITS = {
    "hz": "Hz", "khz": "kHz", "db": "dB", "ms": "ms", "us": "us",
    "s": "s", "bpm": "bpm", "semitones": "semitones",
}


def _table_value(text: str) -> float:
    """Numeric value from a ROM display-table entry.

    Handles plain numbers, time suffixes (``us``/``ms``/``s``) and the
    right-justified frequency shorthand (``11 K`` -> 11000).  Anything else
    (``Off``, ``Slow``, ``1/32 note``) raises ValueError so the caller can
    keep the table as a labelled enum.
    """
    s = str(text).strip()
    low = s.lower().replace(" ", "")
    if low in ("inf", "infinity", "+inf"):
        return math.inf
    m = re.fullmatch(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+))(us|ms|s)", low)
    if m:
        scale = {"us": 1e-6, "ms": 1e-3, "s": 1.0}[m.group(2)]
        return float(m.group(1)) * scale
    m = re.fullmatch(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+))(k|khz)", low)
    if m:
        return float(m.group(1)) * 1000.0
    m = re.fullmatch(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+))hz", low)
    if m:
        return float(m.group(1))
    m = re.fullmatch(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+))", low)
    if m:
        return float(m.group(1))
    raise ValueError("display-table entry %r is not numeric" % text)


def _range_unit(text: str) -> str | None:
    """Canonical unit token from a panel-range string, or None."""
    m = re.search(r"([a-z]+)\s*$", str(text or "").lower())
    if not m:
        return None
    return _RANGE_UNITS.get(m.group(1))


def _range_numbers(text: str) -> tuple[float, float] | None:
    """The two numeric endpoints of a panel range, when it is a plain range."""
    m = re.fullmatch(
        r"\s*([+-]?\d+(?:\.\d*)?)\s*(?:[a-z]+)?\s*(?:\.\.|\bto\b)\s*"
        r"([+-]?\d+(?:\.\d*)?)\s*([a-z%/]*)\s*",
        str(text or ""), re.IGNORECASE)
    if not m:
        return None
    return float(m.group(1)), float(m.group(2))


def _display_suffix(rec: dict, uc: bytes, osb: bytes,
                    range_text: str) -> str | None:
    """Literal suffix from the ROM display template (``":1"`` for ratios)."""
    if ":1" not in str(range_text or ""):
        return None
    ptr = _int_value(rec.get("label_pointer"))
    if ptr is not None:
        template = DP.read_template(ptr, uc, osb)
        if template and ":1" in re.sub(r"\{[0-9A-Fa-f]{2}\}", " ", template):
            return ":1"
    return ":1"


def _table_unit(labels: list[str], range_text: str,
                suffix: str | None) -> str | None:
    """Unit for a numeric 0x15 table (values are Hz or seconds)."""
    if suffix:
        return None
    low = str(range_text or "").lower()
    time_label = any(re.search(r"(?:us|ms|s)$", str(s).strip().lower())
                     for s in labels)
    if time_label or re.search(r"(?<![a-z])s(?![a-z])", low):
        return "s"
    if re.search(r"hz", low) or any(
            re.search(r"(?:k|khz)$", str(s).strip().lower()) for s in labels):
        return "Hz"
    return None


def _step_meta(labels: list[str], values: list[float], suffix: str | None,
               unit: str | None) -> dict:
    """Shared display metadata for a numeric stepped table."""
    finite = [v for v in values if not math.isinf(v)]
    max_value = finite[-1] if finite else values[-1]
    inf_step = next((i for i, v in enumerate(values)
                     if math.isinf(v)), -1)
    return dict(ui=UI_STEPPED, unit=unit,
                min_value=float(values[0]), max_value=float(max_value),
                value_step=0.0, labels=list(labels), values=list(values),
                suffix=suffix, zero_label=None, inf_step=inf_step)


def _enum_meta(labels: list[str]) -> dict:
    hi = len(labels) - 1
    zero = labels[0] if labels and labels[0].strip().lower() in (
        "off", "none") else None
    return dict(ui=UI_ENUM, unit=None, min_value=0.0, max_value=float(hi),
                value_step=0.0, labels=list(labels), values=None,
                suffix=None, zero_label=zero, inf_step=-1)


def initial_block(program: int) -> bytes:
    """The 34-byte block dp4_native_create() starts from.

    Factory programs use the algorithm-table entry; record-only programs have
    no entry and start from zeros (matching dp4_native_reset(RECORD)).
    """
    from lib.compiler.native.transforms.decode import (
        CompilerError, factory_block,
    )
    try:
        return factory_block(int(program))
    except CompilerError:
        return bytes(34)


def _read_block_raw(block: bytes, off: int, nbytes: int) -> int:
    if off < 0 or off + nbytes > len(block):
        return 0
    if nbytes == 2:
        return (block[off] << 8) | block[off + 1]
    return block[off]


def _finish_default(p: dict, block: bytes | None) -> dict:
    """Attach default_index from the actual initial block."""
    lo = int(p["min_raw"])
    hi = int(p["max_raw"])
    if block is None:
        raw = lo
    else:
        raw = _read_block_raw(block, int(p["off"]), int(p["nbytes"]))
        raw = max(lo, min(hi, raw))
    if p.get("ui") in (UI_STEPPED, UI_ENUM):
        p["default_index"] = raw - lo
    else:
        p["default_index"] = -1
    return p


def build_param_table(doc: dict, uc: bytes, osb: bytes,
                      first: int, count: int,
                      program: int | None = None) -> list[dict]:
    recs = {r["index"]: r for r in doc["records"]}
    block = initial_block(program) if program is not None else None
    out = []

    def add(p: dict) -> None:
        out.append(_finish_default(p, block))

    for idx in range(first, first + count):   # the manual algorithm params
        r = recs.get(idx)
        if r is None:
            raise SystemExit("program parameter record %d is missing from "
                             "params.json" % idx)
        # HiddenDerived records have no VM script and a bogus block offset.
        if r.get("hidden") or _record_type(r) == 0x49:
            continue
        # Modulation is not modelled; all ModSource/ModDestination records in
        # the modulation category stay off the visible parameter surface.
        if str(r.get("category") or "") == "modulation":
            continue
        code = _record_type(r)
        name = (r.get("manual_name") or r.get("rom_label")
                or "parameter %d" % idx)
        # Modulation sources and destinations are not modelled; keep them off
        # the visible surface even if a metadata overlay loses the category.
        if code in (0x11, 0x14) and name.lower().startswith("mod"):
            continue
        off = r.get("block_offset") or 0
        nbytes = r.get("block_bytes") or 1
        pmin, pmax = _int_value(r.get("min")), _int_value(r.get("max"))
        range_text = r.get("panel_range") or ""
        common = dict(name=name, off=off, nbytes=nbytes,
                      range_text=range_text)
        if code == 0x15:                      # Table
            maxidx, strings = _table_info(r, uc, osb, code)
            if not strings:
                raise SystemExit("parameter record %d (%s): empty display "
                                 "table" % (idx, name))
            suffix = _display_suffix(r, uc, osb, range_text)
            try:
                values = [_table_value(s) for s in strings]
            except ValueError:
                # ROM "Table" records can hold labels, not values: keep them
                # as a labelled identity selector.
                hi = len(strings) - 1
                add(dict(common, kind=KIND_PANEL, min_raw=0, max_raw=hi,
                         min_panel=0, max_panel=hi,
                         panel_to_raw=list(range(hi + 1)),
                         raw_to_value=None, **_enum_meta(strings)))
            else:
                lo = 0 if pmin is None else pmin
                hi = lo + len(values) - 1
                unit = _table_unit(strings, range_text, suffix)
                add(dict(common, kind=KIND_TABLE, min_raw=lo, max_raw=hi,
                         min_panel=0, max_panel=len(values) - 1,
                         panel_to_raw=None, raw_to_value=values,
                         **_step_meta(strings, values, suffix, unit)))
        elif code in (0x06, 0x12):            # Word16 / Word16Hz
            unit = _range_unit(range_text)
            if code == 0x12:
                nbytes = 2
                lo, hi = 0, _word16_max(r, osb)
                # OS edit handler at CPU 0xB17F: type 0x12 has a hardcoded
                # 100 Hz minimum; the record supplies only the maximum.
                min_value, max_value = 100.0, float(hi)
                unit = "Hz"
                min_panel = 100
            else:
                lo, hi = _range_bounds(r)
                min_value, max_value = float(lo), float(hi)
                min_panel = lo
            add(dict(common, nbytes=nbytes, kind=KIND_WORD16,
                     min_raw=lo, max_raw=hi, min_panel=min_panel,
                     max_panel=hi, panel_to_raw=None, raw_to_value=None,
                     ui=UI_CONTINUOUS, unit=unit, min_value=min_value,
                     max_value=max_value, value_step=1.0, labels=None,
                     values=None, suffix=None, zero_label=None, inf_step=-1))
        elif code == 0x02:                    # PositiveFrac
            lo, tbl = panel_to_raw_frac(pmin, pmax)
            hi = lo + len(tbl) - 1
            add(dict(common, kind=KIND_PANEL, min_raw=pmin,
                     max_raw=pmax, min_panel=lo, max_panel=hi,
                     panel_to_raw=tbl, raw_to_value=None,
                     ui=UI_CONTINUOUS, unit=_range_unit(range_text),
                     min_value=float(lo), max_value=float(hi),
                     value_step=1.0, labels=None, values=None, suffix=None,
                     zero_label=None, inf_step=-1))
        elif code == 0x00:                    # PositiveInt
            tbl = list(range(pmin, pmax + 1))
            nums = _range_numbers(range_text)
            scaled = (nums is not None and
                      (nums[0] != pmin or nums[1] != pmax))
            if scaled:
                span = pmax - pmin
                step = (nums[1] - nums[0]) / span if span > 0 else 1.0
                min_value, max_value = nums
                value_step = round(step, 9) if step > 0 else 1.0
            else:
                min_value, max_value = float(pmin), float(pmax)
                value_step = 1.0
            add(dict(common, kind=KIND_PANEL, min_raw=pmin,
                     max_raw=pmax, min_panel=pmin, max_panel=pmax,
                     panel_to_raw=tbl, raw_to_value=None,
                     ui=UI_CONTINUOUS, unit=_range_unit(range_text),
                     min_value=min_value, max_value=max_value,
                     value_step=value_step, labels=None, values=None,
                     suffix=None, zero_label=None, inf_step=-1))
        elif code == 0x03:                    # SignedFrac
            lo, hi, tbl = panel_to_raw_signed()
            add(dict(common, kind=KIND_PANEL, min_raw=0, max_raw=255,
                     min_panel=lo, max_panel=hi, panel_to_raw=tbl,
                     raw_to_value=None, ui=UI_CONTINUOUS,
                     unit=_range_unit(range_text), min_value=float(lo),
                     max_value=float(hi), value_step=1.0, labels=None,
                     values=None, suffix=None, zero_label=None, inf_step=-1))
        elif code == 0x01:                    # SignedByte
            lo, hi = _signed_byte_bounds(r)
            tbl = [(v & 0xFF) for v in range(lo, hi + 1)]
            add(dict(common, kind=KIND_PANEL, min_raw=0, max_raw=255,
                     min_panel=lo, max_panel=hi, panel_to_raw=tbl,
                     raw_to_value=None, ui=UI_CONTINUOUS,
                     unit=_range_unit(range_text), min_value=float(lo),
                     max_value=float(hi), value_step=1.0, labels=None,
                     values=None, suffix=None, zero_label=None, inf_step=-1))
        elif code in (0x04, 0x11):            # Word/selector, ModSource
            maxidx, entries = _table_info(r, uc, osb, code)
            if not entries:
                raise SystemExit("parameter record %d (%s): empty display "
                                 "table" % (idx, name))
            try:
                values = [_table_value(s) for s in entries]
            except ValueError:
                add(dict(common, kind=KIND_PANEL, min_raw=0,
                         max_raw=maxidx, min_panel=0, max_panel=maxidx,
                         panel_to_raw=list(range(maxidx + 1)),
                         raw_to_value=None, **_enum_meta(entries)))
            else:
                unit = _range_unit(range_text)
                add(dict(common, kind=KIND_TABLE, min_raw=0,
                         max_raw=maxidx, min_panel=0, max_panel=maxidx,
                         panel_to_raw=None, raw_to_value=values,
                         **_step_meta(entries, values, None, unit)))
        elif code == 0x14:                    # ModDestination (visible rate)
            _, hi = _range_bounds(r)
            hi = max(hi, 0)
            add(dict(common, kind=KIND_PANEL, min_raw=0, max_raw=hi,
                     min_panel=0, max_panel=hi,
                     panel_to_raw=list(range(hi + 1)),
                     raw_to_value=None, ui=UI_CONTINUOUS,
                     unit=None, min_value=0.0, max_value=float(hi),
                     value_step=1.0, labels=None, values=None, suffix=None,
                     zero_label="Off", inf_step=-1))
        else:
            shown = ("0x%02X" % code) if code is not None else repr(None)
            raise SystemExit(
                "unhandled parameter type %s (type_name=%r, record %d, "
                "name=%r)" % (shown, r.get("type_name"), idx, name))
    return out


