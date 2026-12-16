"""Read-only access to generated catalog and manifest artifacts."""
from __future__ import annotations

import glob
import json
import os

from .paths import ALGORITHMS_DIR, OUT_MANIFEST


def catalog_entries() -> list[dict]:
    """All OS program records, ordered by numeric program ID."""
    try:
        with open(OUT_MANIFEST) as f:
            doc = json.load(f)
    except FileNotFoundError as e:
        raise SystemExit(
            f"{OUT_MANIFEST} not found. dp4/out/ is generated data and is not included in this repository. "
            f"Regenerate it from your supplied DP4 ROM images with: "
            f"python3 dp4/tools/extract/rom.py --rom-dir DIR"
        ) from e
    entries = sorted(doc.get("programs", []), key=lambda r: r["program"])
    if len(entries) != doc.get("program_count", 62):
        raise SystemExit("%s: program_count=%r but %d program records"
                         % (OUT_MANIFEST, doc.get("program_count"), len(entries)))
    return entries


def catalog_entry(program: int) -> dict | None:
    for entry in catalog_entries():
        if entry["program"] == program:
            return entry
    return None


def read_manifest(path: str) -> dict:
    with open(path) as f:
        return json.load(f)


def discover_manifests(root: str | None = None) -> dict[int, tuple[str, dict]]:
    """Map program ID -> (manifest path, document) for all generated groups."""
    if root is None:
        root = ALGORITHMS_DIR
    found: dict[int, tuple[str, dict]] = {}
    pattern = os.path.join(root, "*", "manifest.json")
    for path in sorted(glob.glob(pattern)):
        doc = read_manifest(path)
        number = int(doc["program"])
        if number in found:
            raise SystemExit("duplicate manifest for program %d: %s and %s"
                             % (number, found[number][0], path))
        found[number] = (path, doc)
    return found
