"""Canonical project paths for the DP/4 tools library.

This module is the single owner of ``ROOT``/``TOOLS`` and every derived
``dp4/out``, ``dp4/common``, ``dp4/ref``, ``dp4/lib``, ``dp4/algorithms`` and
ROM path.  Library modules import these constants instead of recomputing them
from ``__file__``, and no module in the library mutates ``sys.path``.
"""
from __future__ import annotations

import os

_TOOLS = os.path.abspath(__file__)
for _ in range(5):  # inputs -> native -> compiler -> lib -> tools
    _TOOLS = os.path.dirname(_TOOLS)

TOOLS = _TOOLS
ROOT = os.path.dirname(os.path.dirname(TOOLS))

OUT = os.path.join(ROOT, "dp4", "out")
PROGRAMS_DIR = os.path.join(OUT, "programs")
OUT_MANIFEST = os.path.join(OUT, "manifest.json")
ALGORITHMS_DIR = os.path.join(ROOT, "dp4", "algorithms")
COMMON_DIR = os.path.join(ROOT, "dp4", "common")
REF_DIR = os.path.join(ROOT, "dp4", "ref")
LIB_DIR = os.path.join(ROOT, "dp4", "lib")
LIB_SRC_DIR = os.path.join(LIB_DIR, "src")
LIB_INCLUDE_DIR = os.path.join(LIB_DIR, "include")
LIB_GENERATED_DIR = os.path.join(LIB_DIR, "generated")
LIB_CLI_DIR = os.path.join(LIB_DIR, "cli")
BUILD_DIR = os.path.join(ROOT, "dp4", "c")

UC_PATH = os.path.join(ROOT, "DP4_V115_ucode.bin")
OS_PATH = os.path.join(ROOT, "DP4_V115_os.bin")

def rom_missing_message(path: str) -> str:
    name = os.path.basename(path)
    return (
        f"{name} not found at {path}. Provide --rom-dir or DP4_ROM_DIR pointing to a directory containing "
        f"DP4_V115_ucode.bin and DP4_V115_os.bin. This repository does not include proprietary firmware ROM images."
    )

def require_rom_file(path: str) -> str:
    if not os.path.isfile(path):
        raise SystemExit(rom_missing_message(path))
    return path

