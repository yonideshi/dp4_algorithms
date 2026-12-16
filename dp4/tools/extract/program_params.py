#!/usr/bin/env python3
"""dp4_program_params.py - parameter metadata for any DP/4 program.

Parameter records are decoded generically from the ROM: descriptor byte6+1
gives the authoritative record count, and each record supplies its type,
range, block offset, label pointer and display table.  Identity fields
(name/slug/prefix/output directory) come from ``dp4/out/manifest.json`` and
the unique ``dp4/out/programs/NN_*`` directory, with the OS program name as a
fallback.  The ``PROGRAMS`` table below is an *optional* curated overlay for
programs whose printed manual names and panel ranges are known; programs
without an entry are emitted from ROM data alone.

Usage:
    python3 dp4/tools/extract/program_params.py --program 1
    python3 dp4/tools/extract/program_params.py --program 3
    python3 dp4/tools/extract/program_params.py --program 21
    python3 dp4/tools/extract/program_params.py --program 3 --emit-json /tmp/p3.json
"""
from __future__ import annotations

import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import argparse
import glob
import json
import re
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))

import lib.firmware.params as DP

def _require_rom(path: str) -> str:
    if os.path.isfile(path):
        return path
    name = os.path.basename(path)
    raise SystemExit(
        f"{name} not found at {path}. Provide ROM images in the project root or via the tool's ROM options. "
        f"This repository does not include proprietary firmware ROMs."
    )

UC_PATH = os.path.join(ROOT, "DP4_V115_ucode.bin")
OS_PATH = os.path.join(ROOT, "DP4_V115_os.bin")
MANIFEST_PATH = os.path.join(ROOT, "dp4", "out", "manifest.json")
PROGRAMS_DIR = os.path.join(ROOT, "dp4", "out", "programs")

# Kept verbatim so re-emitting a curated params.json whose source already
# matches remains a no-conflict rewrite.
CURATED_SOURCE = "dp4_algo_params.py (descriptor records + the DP/4 manual)"
GENERIC_SOURCE = "dp4_program_params.py (generic ROM-derived metadata)"

# Shared rows for the curated tables below.  A row is
# (name, units, panel_range, category) in printed panel order, starting with
# Mix (printed 01).  _manual() maps printed NN to ROM record NN+1: record 1 is
# always the algorithm selector and is not printed as a numbered parameter.
SELECTOR = (None, "algorithm selector", "", "program slot 0..61",
            "algorithm_selector")
MIX = ("Mix", "", "0..99", "mix")
VOLUME = ("Volume", "", "0..99", "volume")

# The eight modulation parameters are the last eight records of every
# algorithm that has them (the original DP/4 manual:3517-3545).
MOD_LABELS = (
    ("Mod1 Source", "", "Off, Cntrl-1..Cntrl-8", "modulation"),
    ("Mod1 Destination", "", "destination index 0..34", "modulation"),
    ("Mod1 Param Range Min", "", "00..99", "modulation"),
    ("Mod1 Param Range Max", "", "00..99", "modulation"),
    ("Mod2 Source", "", "Off, Cntrl-1..Cntrl-8", "modulation"),
    ("Mod2 Destination", "", "destination index 0..34", "modulation"),
    ("Mod2 Param Range Min", "", "00..99", "modulation"),
    ("Mod2 Param Range Max", "", "00..99", "modulation"),
)


def _manual(rows) -> dict:
    """Build a curated manual dict from printed rows.

    ``rows[0]`` is Mix (printed 01), so its ROM record is 2.  The selector at
    record 1 is inserted automatically; an empty row list yields a
    selector-only program (the duplicate 2U stubs).
    """
    d = {1: SELECTOR}
    for n, (name, units, panel, category) in enumerate(rows, 1):
        d[n + 1] = (n, name, units, panel, category)
    return d


def _hall_manual() -> dict:
    """Manual names for Hall Reverb records 1..31.

    Source: the DP/4 manual, "HALL REVERB" (parameters 01-30) and
    the ROM parameter records (extract/params.py --program 1) for block layout.
    Manual numbers follow the
    printed parameter list; the block offsets come from the ROM records.
    """
    p = {
        1: (None, "algorithm selector", "", "program slot 0..61",
            "algorithm_selector"),
        2: (1, "Mix", "", "0..99", "mix"),
        3: (2, "Volume", "", "0..99", "volume"),
        4: (3, "Decay", "seconds", "0.70..250.0 s", "algorithm_parameter"),
        5: (4, "Predelay Time", "ms", "0..450 ms", "algorithm_parameter"),
        6: (5, "LF DecayTime", "", "-99..+99", "algorithm_parameter"),
        7: (6, "HF Damping", "", "00..99", "algorithm_parameter"),
        8: (7, "HF Bandwidth", "", "01..99", "algorithm_parameter"),
        9: (8, "Diffusion1", "", "00..99", "algorithm_parameter"),
        10: (9, "Diffusion2", "", "00..99", "algorithm_parameter"),
        11: (10, "Decay Definition", "", "00..99", "algorithm_parameter"),
        12: (11, "Detune Rate", "", "00..99", "algorithm_parameter"),
        13: (12, "Detune Depth", "", "00..99", "algorithm_parameter"),
        14: (13, "Primary Send", "", "-99..+99", "algorithm_parameter"),
        15: (14, "Ref 1 Time", "ms", "0..120 ms", "algorithm_parameter"),
        16: (15, "Ref 1 Level", "", "00..99", "algorithm_parameter"),
        17: (16, "Ref 1 Send", "", "00..99", "algorithm_parameter"),
        18: (17, "Ref 2 Time", "ms", "0..120 ms", "algorithm_parameter"),
        19: (18, "Ref 2 Level", "", "00..99", "algorithm_parameter"),
        20: (19, "Ref 2 Send", "", "00..99", "algorithm_parameter"),
        21: (20, "Position Balance 1", "", "-99..+99",
              "algorithm_parameter"),
        22: (21, "Position Balance 2", "", "-99..+99",
              "algorithm_parameter"),
        23: (22, "Position Balance 3", "", "-99..+99",
              "algorithm_parameter"),
        24: (23, "Mod1 Source", "", "Off, Cntrl-1..Cntrl-8", "modulation"),
        25: (24, "Mod1 Destination", "", "destination index 0..34",
              "modulation"),
        26: (25, "Mod1 Param Range Min", "", "-99..+99", "modulation"),
        27: (26, "Mod1 Param Range Max", "", "-99..+99", "modulation"),
        28: (27, "Mod2 Source", "", "Off, Cntrl-1..Cntrl-8", "modulation"),
        29: (28, "Mod2 Destination", "", "destination index 0..34",
              "modulation"),
        30: (29, "Mod2 Param Range Min", "", "-99..+99", "modulation"),
        31: (30, "Mod2 Param Range Max", "", "-99..+99", "modulation"),
    }
    return p


HALL_MANUAL = _hall_manual()

# Large Room Rev uses the same 31-record Hall-family layout and the same
# printed parameter order (the DP/4 manual, "LARGE ROOM REV"); the only
# printed range that differs is Decay (0.20..150.0 s instead of 0.70..250.0).
LARGE_ROOM_MANUAL = dict(HALL_MANUAL)
LARGE_ROOM_MANUAL[4] = (3, "Decay", "seconds", "0.20..150.0 s",
                         "algorithm_parameter")

# 8 Voice Chorus: authoritative manual names from the DP/4 manual,
# "8 VOICE CHORUS" (parameters 01-17).  Records 1..3 and 11..18 follow the
# standard 1U selector / Mix / Volume / modulation layout; records 4..10 are
# the algorithm-specific controls.
CHORUS_MANUAL = {
    1: (None, "algorithm selector", "", "program slot 0..61",
        "algorithm_selector"),
    2: (1, "Mix", "", "0..99", "mix"),
    3: (2, "Volume", "", "0..99", "volume"),
    4: (3, "8V Chorus LFO Rate", "", "00..99", "algorithm_parameter"),
    5: (4, "8V Chorus LFO Width", "", "00..99", "algorithm_parameter"),
    6: (5, "8V Chorus Stereo Spread", "", "00..99", "algorithm_parameter"),
    7: (6, "8V Chorus Regen", "", "00..99", "algorithm_parameter"),
    8: (7, "8V Chorus Left Regen Time", "ms", "0..800 ms",
        "algorithm_parameter"),
    9: (8, "8V Chorus Right Regen Time", "ms", "0..800 ms",
        "algorithm_parameter"),
    10: (9, "8V Chorus Delay Regen", "", "00..99", "algorithm_parameter"),
    11: (10, "Mod1 Source", "", "Off, Cntrl-1..Cntrl-8", "modulation"),
    12: (11, "Mod1 Destination", "", "destination index 0..34", "modulation"),
    13: (12, "Mod1 Param Range Min", "", "-99..+99", "modulation"),
    14: (13, "Mod1 Param Range Max", "", "-99..+99", "modulation"),
    15: (14, "Mod2 Source", "", "Off, Cntrl-1..Cntrl-8", "modulation"),
    16: (15, "Mod2 Destination", "", "destination index 0..34", "modulation"),
    17: (16, "Mod2 Param Range Min", "", "-99..+99", "modulation"),
    18: (17, "Mod2 Param Range Max", "", "-99..+99", "modulation"),
}

# Dual Delay: authoritative manual names from the original DP/4 manual, "DUAL DELAY"
# (parameters 01-20).  Records 4..13 are the algorithm-specific controls.
DUAL_DELAY_MANUAL = {
    1: (None, "algorithm selector", "", "program slot 0..61",
        "algorithm_selector"),
    2: (1, "Mix", "", "0..99", "mix"),
    3: (2, "Volume", "", "0..99", "volume"),
    4: (3, "Left Input Delay Time", "ms", "0..840 ms", "algorithm_parameter"),
    5: (4, "Left Input Delay Time (fine)", "ms", "0.00..0.99 ms",
        "algorithm_parameter"),
    6: (5, "Left Input Delay Regen", "", "00..99", "algorithm_parameter"),
    7: (6, "Left Input Delay Pan", "", "-99..+99", "algorithm_parameter"),
    8: (7, "Right Input Delay Time", "ms", "0..840 ms", "algorithm_parameter"),
    9: (8, "Right Input Delay Time (fine)", "ms", "0.00..0.99 ms",
        "algorithm_parameter"),
    10: (9, "Right Input Delay Regen", "", "00..99", "algorithm_parameter"),
    11: (10, "Right Input Delay Pan", "", "-99..+99", "algorithm_parameter"),
    12: (11, "Dual Delay Cross Regen", "", "-99..+99", "algorithm_parameter"),
    13: (12, "Dual Delay Regen Damping", "", "00..99", "algorithm_parameter"),
    14: (13, "Mod1 Source", "", "Off, Cntrl-1..Cntrl-8", "modulation"),
    15: (14, "Mod1 Destination", "", "destination index 0..34", "modulation"),
    16: (15, "Mod1 Param Range Min", "", "-99..+99", "modulation"),
    17: (16, "Mod1 Param Range Max", "", "-99..+99", "modulation"),
    18: (17, "Mod2 Source", "", "Off, Cntrl-1..Cntrl-8", "modulation"),
    19: (18, "Mod2 Destination", "", "destination index 0..34", "modulation"),
    20: (19, "Mod2 Param Range Min", "", "-99..+99", "modulation"),
    21: (20, "Mod2 Param Range Max", "", "-99..+99", "modulation"),
}

# Large Plate: printed names/ranges from the DP/4 manual (LARGE PLATE),
# recovered from the committed params.json and the old S4 probe metadata.
LARGE_PLATE_MANUAL = {
    1: ("(algorithm selector)", None, None, "program slot 0..61",
        "algorithm_selector"),
    2: ("01", "Mix", None, "0..99", "mix"),
    3: ("02", "Volume", None, "0..99", "volume"),
    4: ("03", "Decay", "seconds", "0.40..140.0 s", "algorithm_parameter"),
    5: ("04", "Predelay Time", "ms", "0..430 ms", "algorithm_parameter"),
    6: ("05", "HF Damping", None, "00..99", "algorithm_parameter"),
    7: ("06", "HF Bandwidth", None, "01..99", "algorithm_parameter"),
    8: ("07", "Diffusion 1", None, "00..99", "algorithm_parameter"),
    9: ("08", "Diffusion 2", None, "00..99", "algorithm_parameter"),
    10: ("09", "Decay Definition", None, "00..99", "algorithm_parameter"),
    11: ("10", "Early Ref Level 1", None, "-99..+99", "algorithm_parameter"),
    12: ("11", "Early Ref Level 2", None, "-99..+99", "algorithm_parameter"),
    13: ("12", "Early Ref Level 3", None, "-99..+99", "algorithm_parameter"),
    14: ("13", "Early Ref Level 4", None, "-99..+99", "algorithm_parameter"),
    15: ("14", "Left/Right Balance", None, "-99..+99",
         "algorithm_parameter"),
    16: ("15", "Mod1 Source", None, "Off, Cntrl-1..Cntrl-8", "modulation"),
    17: ("16", "Mod1 Destination", None, "destination index 0..34",
         "modulation"),
    18: ("17", "Mod1 Param Range Min", None, "0..99", "modulation"),
    19: ("18", "Mod1 Param Range Max", None, "0..99", "modulation"),
    20: ("19", "Mod2 Source", None, "Off, Cntrl-1..Cntrl-8", "modulation"),
    21: ("20", "Mod2 Destination", None, "destination index 0..34",
         "modulation"),
    22: ("21", "Mod2 Param Range Min", None, "0..99", "modulation"),
    23: ("22", "Mod2 Param Range Max", None, "0..99", "modulation"),
}

# Curated panel metadata for the remaining programs.  Names, units and
# ranges come from the DP/4 manual (DP/4+) and the original DP/4 manual;
# ROM labels/ranges are used only where neither manual prints a list.
P00_ROWS = [MIX, VOLUME] + list(MOD_LABELS)
P00_MANUAL = _manual(P00_ROWS)

P03_ROWS = [MIX, VOLUME,
    ("Decay", "seconds", "0.20..100.0 s", "algorithm_parameter"),
    ("Predelay Time", "ms", "0..450 ms", "algorithm_parameter"),
    ("LF DecayTime", None, "-99..+99", "algorithm_parameter"),
    ("HF Damping", None, "00..99", "algorithm_parameter"),
    ("HF Bandwidth", None, "01..99", "algorithm_parameter"),
    ("Diffusion1", None, "00..99", "algorithm_parameter"),
    ("Diffusion2", None, "00..99", "algorithm_parameter"),
    ("Decay Definition", None, "00..99", "algorithm_parameter"),
    ("Detune Rate", None, "00..99", "algorithm_parameter"),
    ("Detune Depth", None, "00..99", "algorithm_parameter"),
    ("Primary Send", None, "-99..+99", "algorithm_parameter"),
    ("Ref 1 Time", "ms", "0..120 ms", "algorithm_parameter"),
    ("Ref 1 Level", None, "00..99", "algorithm_parameter"),
    ("Ref 1 Send", None, "00..99", "algorithm_parameter"),
    ("Ref 2 Time", "ms", "0..120 ms", "algorithm_parameter"),
    ("Ref 2 Level", None, "00..99", "algorithm_parameter"),
    ("Ref 2 Send", None, "00..99", "algorithm_parameter"),
    ("Position Balance 1", None, "-99..+99", "algorithm_parameter"),
    ("Position Balance 2", None, "-99..+99", "algorithm_parameter"),
    ("Position Balance 3", None, "-99..+99", "algorithm_parameter"),
] + list(MOD_LABELS)
P03_MANUAL = _manual(P03_ROWS)

P04_ROWS = [MIX, VOLUME,
    ("Envelope Level 1", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 2", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 3", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 4", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 5", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 6", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 7", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 8", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 9", None, "00..99", "algorithm_parameter"),
    ("NonLin HF Damping", None, "00..99", "algorithm_parameter"),
    ("NonLin HF Bandwidth", None, "01..99", "algorithm_parameter"),
    ("NonLin Diffusion1", None, "00..99", "algorithm_parameter"),
    ("NonLin Diffusion2", None, "00..99", "algorithm_parameter"),
    ("NonLin Density 1", None, "00..99", "algorithm_parameter"),
    ("NonLin Density 2", None, "00..99", "algorithm_parameter"),
    ("NonLin Primary Send", None, "-99..+99", "algorithm_parameter"),
    ("Reflection 1 Time", "ms", "0..600 ms", "algorithm_parameter"),
    ("Reflection 1 Send", None, "-99..+99", "algorithm_parameter"),
    ("Reflection 2 Time", "ms", "0..600 ms", "algorithm_parameter"),
    ("Reflection 2 Send", None, "-99..+99", "algorithm_parameter"),
    ("Left/Right Balance", None, "-99..+99", "algorithm_parameter"),
] + list(MOD_LABELS)
P04_MANUAL = _manual(P04_ROWS)

P06_ROWS = [MIX, VOLUME,
    ("Decay", "seconds", "0.20..100.0 s", "algorithm_parameter"),
    ("Predelay Time", "ms", "0..500 ms", "algorithm_parameter"),
    ("HF Damping", None, "00..99", "algorithm_parameter"),
    ("HF Bandwidth", None, "01..99", "algorithm_parameter"),
    ("Diffusion 1", None, "00..99", "algorithm_parameter"),
    ("Diffusion 2", None, "00..99", "algorithm_parameter"),
    ("Decay Definition", None, "00..99", "algorithm_parameter"),
    ("Early Ref Level 1", None, "-99..+99", "algorithm_parameter"),
    ("Early Ref Level 2", None, "-99..+99", "algorithm_parameter"),
    ("Early Ref Level 3", None, "-99..+99", "algorithm_parameter"),
    ("Early Ref Level 4", None, "-99..+99", "algorithm_parameter"),
    ("Left/Right Balance", None, "-99..+99", "algorithm_parameter"),
] + list(MOD_LABELS)
P06_MANUAL = _manual(P06_ROWS)

P07_ROWS = [MIX, VOLUME,
    ("Attack", None, "1ms..10.0s", "algorithm_parameter"),
    ("Hold Time", None, "1ms..10.0s", "algorithm_parameter"),
    ("Decay", "seconds", "0.20..100.0 s", "algorithm_parameter"),
    ("Release Time", None, "1ms..10.0s", "algorithm_parameter"),
    ("Trigger Threshold", "dB", "-96..0 dB", "algorithm_parameter"),
    ("Retrigger Threshold", "dB", "-96..0 dB", "algorithm_parameter"),
    ("HF Damping", None, "00..99", "algorithm_parameter"),
    ("Diffusion 1", None, "00..99", "algorithm_parameter"),
    ("Diffusion 2", None, "00..99", "algorithm_parameter"),
    ("Decay Definition", None, "00..99", "algorithm_parameter"),
    ("Slapback", "ms", "0..500 ms", "algorithm_parameter"),
    ("Slapback Level", None, "00..99", "algorithm_parameter"),
    ("Early Reflections 1", None, "-99..+99", "algorithm_parameter"),
    ("Early Reflections 2", None, "-99..+99", "algorithm_parameter"),
    ("Early Reflections 3", None, "-99..+99", "algorithm_parameter"),
    ("Early Reflections 4", None, "-99..+99", "algorithm_parameter"),
    ("Left/Right Balance", None, "-99..+99", "algorithm_parameter"),
] + list(MOD_LABELS)
P07_MANUAL = _manual(P07_ROWS)

P08_ROWS = [MIX, VOLUME,
    ("Envelope Hold Time", None, "1ms..10.0s", "algorithm_parameter"),
    ("Envelope Attack", None, "1ms..10.0s", "algorithm_parameter"),
    ("Envelope Release", None, "1ms..10.0s", "algorithm_parameter"),
    ("Trigger Threshold", "dB", "-96..0 dB", "algorithm_parameter"),
    ("HF Damping", None, "00..99", "algorithm_parameter"),
    ("Diffusion 1", None, "00..99", "algorithm_parameter"),
    ("Diffusion 2", None, "00..99", "algorithm_parameter"),
    ("Decay Definition", None, "00..99", "algorithm_parameter"),
    ("Slapback", "ms", "0..530 ms", "algorithm_parameter"),
    ("Slapback Level", None, "00..99", "algorithm_parameter"),
] + list(MOD_LABELS)
P08_MANUAL = _manual(P08_ROWS)

P09_ROWS = [MIX, VOLUME,
    ("MultiTap 1 Time", "ms", "0..1834 ms", "algorithm_parameter"),
    ("MultiTap 1 Level", None, "00..99", "algorithm_parameter"),
    ("MultiTap 1 Regen", None, "00..99", "algorithm_parameter"),
    ("MultiTap 1 Pan", None, "-99..+99", "algorithm_parameter"),
    ("MultiTap 2 Time", "ms", "0..1834 ms", "algorithm_parameter"),
    ("MultiTap 2 Level", None, "00..99", "algorithm_parameter"),
    ("MultiTap 2 Regen", None, "00..99", "algorithm_parameter"),
    ("MultiTap 2 Pan", None, "-99..+99", "algorithm_parameter"),
    ("MultiTap 3 Time", "ms", "0..1834 ms", "algorithm_parameter"),
    ("MultiTap 3 Level", None, "00..99", "algorithm_parameter"),
    ("MultiTap 3 Regen", None, "00..99", "algorithm_parameter"),
    ("MultiTap 3 Pan", None, "-99..+99", "algorithm_parameter"),
    ("MultiTap 4 Time", "ms", "0..1834 ms", "algorithm_parameter"),
    ("MultiTap 4 Level", None, "00..99", "algorithm_parameter"),
    ("MultiTap 4 Regen", None, "00..99", "algorithm_parameter"),
    ("MultiTap 4 Pan", None, "-99..+99", "algorithm_parameter"),
    ("Regen Damping", None, "00..99", "algorithm_parameter"),
] + list(MOD_LABELS)
P09_MANUAL = _manual(P09_ROWS)

P11_ROWS = [MIX, VOLUME,
    ("Tempo Delay Time", None, "1/32 note..1/2 note", "algorithm_parameter"),
    ("Internal Clock Tempo", "bpm", "50..250 bpm", "algorithm_parameter"),
    ("TempoDelay Fine Tune", None, "-99..+99", "algorithm_parameter"),
    ("Tempo Control", None, "Internal clock, MIDI clocks, FootSwitch 1 Tapping", "algorithm_parameter"),
    ("Tempo Delay Regen", None, "00..99", "algorithm_parameter"),
    ("Tempo Delay Pan", None, "-99..+99", "algorithm_parameter"),
    ("Tempo Delay Regen Damping", None, "00..99", "algorithm_parameter"),
] + list(MOD_LABELS)
P11_MANUAL = _manual(P11_ROWS)

P43_ROWS = [MIX, VOLUME,
    ("3.3 Sec Delay Time", "ms", "0..3668 ms", "algorithm_parameter"),
    ("3.3 Sec Delay Regen", None, "00..99", "algorithm_parameter"),
    ("3.3 Sec Delay Pan", None, "-99..+99", "algorithm_parameter"),
    ("3.3 Sec Delay Regen Damping", None, "00..99", "algorithm_parameter"),
    ("3.3 sec Delay Mode", None, "Continuous, Loop/Muted, Loop/Record, Loop/Replay", "algorithm_parameter"),
    ("DelaySet", None, "Off, Cntrl-1..Cntrl-8", "algorithm_parameter"),
] + list(MOD_LABELS)
P43_MANUAL = _manual(P43_ROWS)

P44_ROWS = []
P44_MANUAL = _manual(P44_ROWS)

P46_ROWS = [MIX, VOLUME,
    ("Envelope Level 1", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 2", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 3", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 4", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 5", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 6", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 7", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 8", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 9", None, "00..99", "algorithm_parameter"),
    ("NonLin HF Damping", None, "00..99", "algorithm_parameter"),
    ("NonLin HF Bandwidth", None, "01..99", "algorithm_parameter"),
    ("NonLin Diffusion1", None, "00..99", "algorithm_parameter"),
    ("NonLin Diffusion2", None, "00..99", "algorithm_parameter"),
    ("NonLin Density 1", None, "00..99", "algorithm_parameter"),
    ("NonLin Density 2", None, "00..99", "algorithm_parameter"),
    ("NonLin Primary Send", None, "-99..+99", "algorithm_parameter"),
    ("Reflection 1 Time", "ms", "0..85 ms", "algorithm_parameter"),
    ("Reflection 1 Send", None, "-99..+99", "algorithm_parameter"),
    ("Reflection 2 Time", "ms", "0..85 ms", "algorithm_parameter"),
    ("Reflection 2 Send", None, "-99..+99", "algorithm_parameter"),
    ("Left/Right Balance", None, "-99..+99", "algorithm_parameter"),
] + list(MOD_LABELS)
P46_MANUAL = _manual(P46_ROWS)

P54_ROWS = [MIX, VOLUME,
    ("Envelope Hold Time", None, "1ms..10.0s", "algorithm_parameter"),
    ("Attack", None, "1ms..10.0s", "algorithm_parameter"),
    ("Release", None, "1ms..10.0s", "algorithm_parameter"),
    ("Trigger Threshold", "dB", "-96..0 dB", "algorithm_parameter"),
    ("Pre-Trigger Memory", "ms", "0..530 ms", "algorithm_parameter"),
    ("HF Damping", None, "00..99", "algorithm_parameter"),
    ("Diffusion 1", None, "00..99", "algorithm_parameter"),
    ("Diffusion 2", None, "00..99", "algorithm_parameter"),
    ("Decay Definition", None, "00..99", "algorithm_parameter"),
] + list(MOD_LABELS)
P54_MANUAL = _manual(P54_ROWS)

P59_ROWS = [MIX, VOLUME,
    ("Envelope Level 1", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 2", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 3", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 4", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 5", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 6", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 7", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 8", None, "00..99", "algorithm_parameter"),
    ("Envelope Level 9", None, "00..99", "algorithm_parameter"),
    ("NonLin HF Damping", None, "00..99", "algorithm_parameter"),
    ("NonLin HF Bandwidth", None, "01..99", "algorithm_parameter"),
    ("NonLin Diffusion1", None, "00..99", "algorithm_parameter"),
    ("NonLin Diffusion2", None, "00..99", "algorithm_parameter"),
    ("NonLin Density 1", None, "00..99", "algorithm_parameter"),
    ("NonLin Density 2", None, "00..99", "algorithm_parameter"),
    ("NonLin Primary Send", None, "-99..+99", "algorithm_parameter"),
    ("Reflection 1 Time", "ms", "0..600 ms", "algorithm_parameter"),
    ("Reflection 1 Send", None, "-99..+99", "algorithm_parameter"),
    ("Reflection 2 Time", "ms", "0..600 ms", "algorithm_parameter"),
    ("Reflection 2 Send", None, "-99..+99", "algorithm_parameter"),
    ("Left/Right Balance", None, "-99..+99", "algorithm_parameter"),
] + list(MOD_LABELS)
P59_MANUAL = _manual(P59_ROWS)
P12_ROWS = [MIX, VOLUME,
    ("Bass Fc", "Hz", "0..1000 Hz", "algorithm_parameter"),
    ("Bass Gain (loShv)", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Mid1 Fc", "Hz", "100..9999 Hz", "algorithm_parameter"),
    ("Mid1 Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Mid1 Q", None, "01..18", "algorithm_parameter"),
    ("Mid2 Fc", "Hz", "100..9999 Hz", "algorithm_parameter"),
    ("Mid2 Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Mid2 Q", None, "01..18", "algorithm_parameter"),
    ("Treble Fc", "KHz", "01..16 KHz", "algorithm_parameter"),
    ("Treble Gain (HiShv)", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("EQ Input Level Attenuation", "dB", "-24..+00 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P12_MANUAL = _manual(P12_ROWS)

P13_ROWS = [MIX, VOLUME,
    ("Amp Preamp Gain", "dB", "-48..+48 dB", "algorithm_parameter"),
    ("Output Level", None, "00..99", "algorithm_parameter"),
    ("Amp Tube Bias", None, "00..99", "algorithm_parameter"),
    ("Pre-EQ Input Level Trim", "dB", "-24..+00 dB", "algorithm_parameter"),
    ("Pre-EQ High Pass Cutoff", "Hz", "4..1000 Hz", "algorithm_parameter"),
    ("Pre-EQ Fc", "Hz", "100..9999 Hz", "algorithm_parameter"),
    ("Pre-EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Pre-EQ Q", None, "01..18", "algorithm_parameter"),
    ("Noise Gate Off Below", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Noise Gate On Above", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Gate Release Time", None, "1ms to 10.0 s", "algorithm_parameter"),
    ("Speaker High Pass Cutoff", "Hz", "4..1000 Hz", "algorithm_parameter"),
    ("OutEQ1 Fc", "Hz", "100..9999 Hz", "algorithm_parameter"),
    ("OutEQ1 Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("OutEQ1 Q", None, "01..18", "algorithm_parameter"),
    ("OutEQ2 Fc", "Hz", "100..9999 Hz", "algorithm_parameter"),
    ("OutEQ2 Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("OutEQ2 Q", None, "01..18", "algorithm_parameter"),
    ("Speaker Low Pass Cutoff", "KHz", "2.0..16.0 KHz", "algorithm_parameter"),
] + list(MOD_LABELS)
P13_MANUAL = _manual(P13_ROWS)

P14_ROWS = [MIX, VOLUME,
    ("Distortion Level In", None, "00..99", "algorithm_parameter"),
    ("Distortion Level Out", None, "00..99", "algorithm_parameter"),
    ("Pre-Distortion VCF Fc", None, "01..99", "algorithm_parameter"),
    ("Pre-Distortion VCF Q", None, "01..25", "algorithm_parameter"),
    ("Envelope Follower to Pre VCF", None, "-99..+99", "algorithm_parameter"),
    ("Post-Distortion VCF Fc", None, "01..99", "algorithm_parameter"),
    ("Post-Distortion VCF Q", None, "01..25", "algorithm_parameter"),
    ("Envelope Follower to Post VCF", None, "-99..+99", "algorithm_parameter"),
    ("Envelope Follower Attack", None, "50us to 10.0 s", "algorithm_parameter"),
    ("Envelope Follower Release", None, "1ms to 10.0 s", "algorithm_parameter"),
    ("Distortion Bypass", None, "Off or On", "algorithm_parameter"),
    ("Pre-EQ High Pass Cutoff", "Hz", "0..1000 Hz", "algorithm_parameter"),
] + list(MOD_LABELS)
P14_MANUAL = _manual(P14_ROWS)

P15_ROWS = [MIX, VOLUME,
    ("Speaker Output Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P15_MANUAL = _manual(P15_ROWS)

P16_ROWS = [MIX, VOLUME,
    ("Rotating Speaker Slow Speed", None, "01..55", "algorithm_parameter"),
    ("Rotating Speaker Fast Speed", None, "01..55", "algorithm_parameter"),
    ("Rotating Speaker Speed", None, "Slow or Fast", "algorithm_parameter"),
    ("Rotating Speaker Inertia", None, "00..99", "algorithm_parameter"),
    ("Distortion Level In", "dB", "-48..+48 dB", "algorithm_parameter"),
    ("Distortion Level Out", None, "00..99", "algorithm_parameter"),
    ("Rotating Speaker Distortion Tone", None, "000..127", "algorithm_parameter"),
    ("Rotating Speaker Stereo Spread", None, "00..99", "algorithm_parameter"),
] + list(MOD_LABELS)
P16_MANUAL = _manual(P16_ROWS)

P17_ROWS = [MIX, VOLUME,
    ("Compressor Gain", "dB", "-48..+48 dB", "algorithm_parameter"),
    ("Compressor Ratio", None, "1:1 to 40:1, infinity", "algorithm_parameter"),
    ("Compressor Threshold", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Gain Change", None, "N/A", "algorithm_parameter"),
    ("Comp Attack", None, "50us to 100 ms", "algorithm_parameter"),
    ("Comp Release", None, "1ms to 10.0 s", "algorithm_parameter"),
    ("Comp Noise Gate Off Below", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Comp Noise Gate On Above", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Gate Release Time", None, "1ms to 10.0 s", "algorithm_parameter"),
    ("Bass Fc", "Hz", "0..1000 Hz", "algorithm_parameter"),
    ("Bass EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Treble Fc", "KHz", "01..16 KHz", "algorithm_parameter"),
    ("Treble EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("EQ Input Level Trim", "dB", "-24..+00 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P17_MANUAL = _manual(P17_ROWS)

P18_ROWS = [MIX, VOLUME] + list(MOD_LABELS)
P18_MANUAL = _manual(P18_ROWS)

P19_ROWS = [MIX, VOLUME,
    ("Exp Ratio", None, "1:1 to 1:40, infinity", "algorithm_parameter"),
    ("Exp Threshold", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Gain Change", None, "N/A", "algorithm_parameter"),
    ("Exp Attack", None, "50us to 100 ms", "algorithm_parameter"),
    ("Exp Release", None, "1ms to 10.0 s", "algorithm_parameter"),
    ("Expander Gate Hold Time", None, "1ms to 10.0 s", "algorithm_parameter"),
    ("Sidechain EQ Gain", "dB", "-48..+48 dB", "algorithm_parameter"),
    ("HighPass Fc", "Hz", "4..8000 Hz", "algorithm_parameter"),
    ("LowPass Fc", None, "100 Hz..16 KHz", "algorithm_parameter"),
    ("Trigger Mask", None, "Off or On", "algorithm_parameter"),
    ("Trigger Time", None, "1ms to 10.0 s", "algorithm_parameter"),
    ("Trig Mask Lower Threshold", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Expander Output Gain", "dB", "-48..+48 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P19_MANUAL = _manual(P19_ROWS)

P20_ROWS = [MIX, VOLUME,
    ("Expnd Ratio", None, "1:1 to 40:1, Infinity", "algorithm_parameter"),
    ("Threshold", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Gain Change", None, "N/A", "algorithm_parameter"),
    ("Exp Attack", None, "50us to 100 ms", "algorithm_parameter"),
    ("Exp Release", None, "1ms to 10.0 s", "algorithm_parameter"),
    ("Exp Noise Gate Off Below", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Comp Noise Gate On Above", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Bass Fc", "Hz", "0..1000 Hz", "algorithm_parameter"),
    ("Bass EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Treble Fc", "KHz", "01..16 KHz", "algorithm_parameter"),
    ("Treble EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("EQ Input Level Trim", "dB", "-24..+00 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P20_MANUAL = _manual(P20_ROWS)

P27_ROWS = [MIX, VOLUME,
    ("Amp Preamp Gain", "dB", "-48..+48 dB", "algorithm_parameter"),
    ("Output Level", None, "00..99", "algorithm_parameter"),
    ("Amp Tube Bias", None, "00..99", "algorithm_parameter"),
    ("Pre-EQ Input Level Trim", "dB", "-24..+00 dB", "algorithm_parameter"),
    ("Pre-EQ High Pass Cutoff", "Hz", "4..1000 Hz", "algorithm_parameter"),
    ("Pre-EQ Fc", "Hz", "100..9999 Hz", "algorithm_parameter"),
    ("Pre-EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Pre-EQ Q", None, "01..18", "algorithm_parameter"),
    ("Noise Gate Off Below", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Noise Gate On Above", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Gate Release Time", None, "1ms to 10.0 s", "algorithm_parameter"),
    ("Speaker High Pass Cutoff", "Hz", "4..1000 Hz", "algorithm_parameter"),
    ("OutEQ1 Fc", "Hz", "100..9999 Hz", "algorithm_parameter"),
    ("OutEQ1 Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("OutEQ1 Q", None, "01..18", "algorithm_parameter"),
    ("OutEQ2 Fc", "Hz", "100..9999 Hz", "algorithm_parameter"),
    ("OutEQ2 Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("OutEQ2 Q", None, "01..18", "algorithm_parameter"),
    ("Speaker Low Pass Cutoff", "KHz", "2.0..16.0 KHz", "algorithm_parameter"),
] + list(MOD_LABELS)
P27_MANUAL = _manual(P27_ROWS)

P28_ROWS = [MIX, VOLUME,
    ("HighPass Fc", "Hz", "4..8000 Hz", "algorithm_parameter"),
    ("LowPass Fc", None, "100 Hz..16 KHz", "algorithm_parameter"),
    ("Filter Gain", "dB", "-48..+48 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P28_MANUAL = _manual(P28_ROWS)

P29_ROWS = [MIX, VOLUME,
    ("Sine Frequency", "Hz", "0..9999 Hz", "algorithm_parameter"),
    ("Sine/Noise Gen Balance", None, "00..99", "algorithm_parameter"),
    ("Noise Filter Low Pass Fc", None, "100 Hz..16 KHz", "algorithm_parameter"),
    ("Bass Fc", "Hz", "0..1000 Hz", "algorithm_parameter"),
    ("Bass EQ Gain", "dB", "-48..+48 dB", "algorithm_parameter"),
    ("Treble Fc", "KHz", "01..16 KHz", "algorithm_parameter"),
    ("Treble EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("EQ Input Level Trim", "dB", "-24..+00 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P29_MANUAL = _manual(P29_ROWS)

P41_ROWS = [MIX, VOLUME,
    ("De-esser Output Gain", "dB", "-48..+48 dB", "algorithm_parameter"),
    ("Comp Ratio", None, "1:1 to 40:1, infinity", "algorithm_parameter"),
    ("Threshold", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Gain Change", None, "N/A", "algorithm_parameter"),
    ("Comp Attack", None, "50us to 100 ms", "algorithm_parameter"),
    ("Comp Release", None, "1ms to 10.0 s", "algorithm_parameter"),
    ("Noise Gate Off Below", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Noise Gate On Above", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Sidechain EQ HighPass Fc", "Hz", "4..8000 Hz", "algorithm_parameter"),
    ("Bass Fc", "Hz", "0..1000 Hz", "algorithm_parameter"),
    ("Bass Gain (loShv)", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Mid1 Fc", "Hz", "100..9999 Hz", "algorithm_parameter"),
    ("Mid1 Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Mid1 Q", None, "01..18", "algorithm_parameter"),
    ("Mid2 Fc", "Hz", "100..9999 Hz", "algorithm_parameter"),
    ("Mid2 Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Mid2 Q", None, "01..18", "algorithm_parameter"),
    ("Treble Fc", "KHz", "01..16 KHz", "algorithm_parameter"),
    ("Treble Gain (HiShv)", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Sidechain EQ Input Trim", "dB", "-48..+00 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P41_MANUAL = _manual(P41_ROWS)

P42_ROWS = [MIX, VOLUME,
    ("Ducker Output Gain", "dB", "-48..+48 dB", "algorithm_parameter"),
    ("Ducker Output Mix", None, "00..99", "algorithm_parameter"),
    ("Comp Ratio", None, "1:1 to 40:1, infinity", "algorithm_parameter"),
    ("Threshold", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Gain Change", None, "N/A", "algorithm_parameter"),
    ("Comp Attack", None, "50us to 100 ms", "algorithm_parameter"),
    ("Comp Release", None, "1ms to 10.0 s", "algorithm_parameter"),
    ("Noise Gate Off Below", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Noise Gate On Above", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Bass Fc", "Hz", "0..1000 Hz", "algorithm_parameter"),
    ("Bass Gain (loShv)", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Mid1 Fc", "Hz", "100..9999 Hz", "algorithm_parameter"),
    ("Mid1 Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Mid1 Q", None, "01..18", "algorithm_parameter"),
    ("Mid2 Fc", "Hz", "100..9999 Hz", "algorithm_parameter"),
    ("Mid2 Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Mid2 Q", None, "01..18", "algorithm_parameter"),
    ("Treble Fc", "KHz", "01..16 KHz", "algorithm_parameter"),
    ("Treble Gain (HiShv)", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Side Chain EQ Input Trim", "dB", "-48..+00 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P42_MANUAL = _manual(P42_ROWS)

P45_ROWS = [MIX, VOLUME,
    ("Mid1 Fc", "Hz", "100..9999 Hz", "algorithm_parameter"),
    ("Mid1 Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Mid1 Q", None, "01..18", "algorithm_parameter"),
    ("Mid2 Fc", "Hz", "100..9999 Hz", "algorithm_parameter"),
    ("Mid2 Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Mid2 Q", None, "01..18", "algorithm_parameter"),
    ("Mid3 Fc", "Hz", "100..9999 Hz", "algorithm_parameter"),
    ("Mid3 Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Mid3 Q", None, "01..18", "algorithm_parameter"),
    ("Speaker Input Attenuation", "dB", "-24..+00 dB", "algorithm_parameter"),
    ("Speaker Output Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P45_MANUAL = _manual(P45_ROWS)

P50_ROWS = [MIX, VOLUME,
    ("Preamp Gain", "dB", "-48..+48 dB", "algorithm_parameter"),
    ("Output Level", None, "00..99", "algorithm_parameter"),
    ("PreEQ Input Level Trim", "dB", "-24..+00 dB", "algorithm_parameter"),
    ("Pre-EQ Fc", "Hz", "100..9999 Hz", "algorithm_parameter"),
    ("Pre-EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Pre-EQ Q", None, "01..18", "algorithm_parameter"),
    ("ExpndRatio", None, "1:1 to 40:1, infinity", "algorithm_parameter"),
    ("Threshold", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Gain Change", None, "N/A", "algorithm_parameter"),
    ("Noise Gate Off Below", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Noise Gate On Above", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Gate Release Time", None, "1ms to 10.0 s", "algorithm_parameter"),
    ("Speaker High Pass Cutoff", "Hz", "4..1000 Hz", "algorithm_parameter"),
    ("OutEQ1 Fc", "Hz", "100..9999 Hz", "algorithm_parameter"),
    ("OutEQ1 Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("OutEQ1 Q", None, "01..18", "algorithm_parameter"),
    ("OutEQ2 Fc", "Hz", "100..9999 Hz", "algorithm_parameter"),
    ("OutEQ2 Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("OutEQ2 Q", None, "01..18", "algorithm_parameter"),
    ("Speaker Low Pass Cutoff", "KHz", "2.0..16.0 KHz", "algorithm_parameter"),
] + list(MOD_LABELS)
P50_MANUAL = _manual(P50_ROWS)

P55_ROWS = [MIX, VOLUME,
    ("HighPass Fc", "Hz", "4..8000 Hz", "algorithm_parameter"),
    ("LowPass Fc", None, "100 Hz..16 KHz", "algorithm_parameter"),
    ("Filter Gain", "dB", "-48..+48 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P55_MANUAL = _manual(P55_ROWS)

P56_ROWS = [MIX, VOLUME,
    ("HighPass Fc", "Hz", "4..8000 Hz", "algorithm_parameter"),
    ("LowPass Fc", None, "100 Hz..16 KHz", "algorithm_parameter"),
    ("Filter Gain", "dB", "-48..+48 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P56_MANUAL = _manual(P56_ROWS)

P57_ROWS = [MIX, VOLUME,
    ("Distortion Level In", None, "00..99", "algorithm_parameter"),
    ("Distortion Level Out", None, "00..99", "algorithm_parameter"),
    ("Pre-Distortion VCF Fc", None, "01..99", "algorithm_parameter"),
    ("Pre-Distortion VCF Q", None, "01..25", "algorithm_parameter"),
    ("Envelope Follower to Pre VCF", None, "-99..+99", "algorithm_parameter"),
    ("Post-Distortion VCF Fc", None, "01..99", "algorithm_parameter"),
    ("Post-Distortion VCF Q", None, "01..25", "algorithm_parameter"),
    ("Envelope Follower to Post VCF", None, "-99..+99", "algorithm_parameter"),
    ("Envelope Follower Attack", None, "50us to 10.0 s", "algorithm_parameter"),
    ("Envelope Follower Release", None, "1ms to 10.0 s", "algorithm_parameter"),
    ("Distortion Bypass", None, "Off or On", "algorithm_parameter"),
    ("Pre-EQ High Pass Cutoff", "Hz", "0..1000 Hz", "algorithm_parameter"),
] + list(MOD_LABELS)
P57_MANUAL = _manual(P57_ROWS)

P58_ROWS = [MIX, VOLUME,
    ("Exp Ratio", None, "1:1 to 1:40, infinity", "algorithm_parameter"),
    ("Exp Threshold", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Gain Change", None, "N/A", "algorithm_parameter"),
    ("Exp Attack", None, "50us to 100 ms", "algorithm_parameter"),
    ("Exp Release", None, "1ms to 10.0 s", "algorithm_parameter"),
    ("Expander Gate Hold Time", None, "1ms to 10.0 s", "algorithm_parameter"),
    ("Sidechain EQ Gain", "dB", "-48..+48 dB", "algorithm_parameter"),
    ("HighPass Fc", "Hz", "4..8000 Hz", "algorithm_parameter"),
    ("LowPass Fc", None, "100 Hz..16 KHz", "algorithm_parameter"),
    ("Trigger Mask", None, "Off or On", "algorithm_parameter"),
    ("Trigger Time", None, "1ms to 10.0 s", "algorithm_parameter"),
    ("Trigger Mask Threshold", "dB", "-96..+00 dB", "algorithm_parameter"),
    ("Expander Output Mix", None, "00..99", "algorithm_parameter"),
    ("Expander Output Gain", "dB", "-48..+48 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P58_MANUAL = _manual(P58_ROWS)
P22_ROWS = [
    MIX,
    VOLUME,
    ("Chorus LFO Rate", None, "00..99", "algorithm_parameter"),
    ("Chorus LFO Width", None, "00..99", "algorithm_parameter"),
    ("Chorus Center", None, "00..99", "algorithm_parameter"),
    ("Left/Right LFO", None, "Out-of-Phase or In-Phase", "algorithm_parameter"),
    ("Chorus Left Delay Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Chorus Right Delay Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Chorus Delay Regen", None, "-99..+99", "algorithm_parameter"),
    ("Chorus Left Echo Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Chorus Right Echo Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Chorus Echo Level", None, "00..99", "algorithm_parameter"),
    ("Bass Fc", "Hz", "0..1000 Hz", "algorithm_parameter"),
    ("Bass EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Treble Fc", "kHz", "1..16 kHz", "algorithm_parameter"),
    ("Treble EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("EQ Input Level Trim", "dB", "-24..0 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P22_MANUAL = _manual(P22_ROWS)

P23_ROWS = [
    MIX,
    VOLUME,
    ("Flanger LFO Rate", None, "00..99", "algorithm_parameter"),
    ("Flanger LFO Width", None, "00..99", "algorithm_parameter"),
    ("Flanger Center", None, "00..99", "algorithm_parameter"),
    ("Flanger Regen", None, "-99..+99", "algorithm_parameter"),
] + list(MOD_LABELS)
P23_MANUAL = _manual(P23_ROWS)

P24_ROWS = [
    MIX,
    VOLUME,
    ("Phaser LFO Rate", None, "00..99", "algorithm_parameter"),
    ("Phaser LFO Width", None, "00..99", "algorithm_parameter"),
    ("Phaser Center", None, "-99..+99", "algorithm_parameter"),
    ("Phaser Feedback", None, "-99..+99", "algorithm_parameter"),
    ("Phaser Notch Depth", None, "-99..+99", "algorithm_parameter"),
    ("Left/Right LFO", None, "Out-of-Phase or In-Phase", "algorithm_parameter"),
    ("Phaser Sample & Hold Rate", None, "001..100 or Off", "algorithm_parameter"),
    ("Phaser Left Delay Time", "ms", "0..1600 ms", "algorithm_parameter"),
    ("Phaser Right Delay Time", "ms", "0..1600 ms", "algorithm_parameter"),
    ("Phaser Delay Feedback", None, "-99..+99", "algorithm_parameter"),
] + list(MOD_LABELS)
P24_MANUAL = _manual(P24_ROWS)

P25_ROWS = [
    MIX,
    VOLUME,
    ("PitchShift Vc 1 Semi", "semitones", "-12..+12 semitones", "algorithm_parameter"),
    ("PitchShift Vc 1 Fine", None, "-99..+99", "algorithm_parameter"),
    ("PitchShift Vc 1 Level", None, "00..99", "algorithm_parameter"),
    ("PitchShifter Vc 1 Pan", None, "-99..+99", "algorithm_parameter"),
    ("PitchShift Vc 2 Semi", "semitones", "-12..+12 semitones", "algorithm_parameter"),
    ("PitchShift Vc 2 Fine", None, "-99..+99", "algorithm_parameter"),
    ("PitchShift Vc 2 Level", None, "00..99", "algorithm_parameter"),
    ("PitchShifter Vc 2 Pan", None, "-99..+99", "algorithm_parameter"),
    ("PitchShift Dry Level to DDL", None, "00..99", "algorithm_parameter"),
    ("PitchShift Left Delay Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("PitchShift Right Delay Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("PitchShift Delay Mix", None, "00..99", "algorithm_parameter"),
    ("PitchShift Delay Regen", None, "-99..+99", "algorithm_parameter"),
] + list(MOD_LABELS)
P25_MANUAL = _manual(P25_ROWS)

P26_ROWS = [
    MIX,
    VOLUME,
    ("PitchShifter Vc 1 Semi", "semitones", "-12..+12 semitones", "algorithm_parameter"),
    ("PitchShifter Vc 1 Fine", None, "-99..+99", "algorithm_parameter"),
    ("PitchShifter Vc 1 Level", None, "00..99", "algorithm_parameter"),
    ("PitchShifter Vc 1 Pan", None, "-99..+99", "algorithm_parameter"),
    ("PitchShifter Vc 2 Semi", "semitones", "-12..+12 semitones", "algorithm_parameter"),
    ("PitchShifter Vc 2 Fine", None, "-99..+99", "algorithm_parameter"),
    ("PitchShifter Vc 2 Level", None, "00..99", "algorithm_parameter"),
    ("PitchShifter Vc 2 Pan", None, "-99..+99", "algorithm_parameter"),
    ("Delay vs Quality", None, "Long/Smoother or Short/Coarser", "algorithm_parameter"),
    ("PitchShifter LFO Rate", None, "00..99", "algorithm_parameter"),
    ("PitchShifter LFO Width", None, "00..99", "algorithm_parameter"),
] + list(MOD_LABELS)
P26_MANUAL = _manual(P26_ROWS)

P30_ROWS = [
    MIX,
    VOLUME,
]
P30_MANUAL = _manual(P30_ROWS)

P31_ROWS = []
P31_MANUAL = _manual(P31_ROWS)

P32_ROWS = [
    MIX,
    VOLUME,
    ("Vocoder Speech Gain", "dB", "-48..+48 dB", "algorithm_parameter"),
    ("Vocoder Sibilance Level", None, "00..99", "algorithm_parameter"),
    ("Vocoder Response Time", None, "Slow, Normal or Fast", "algorithm_parameter"),
    ("Vocoder Pre-emphasis", None, "00..99", "algorithm_parameter"),
] + list(MOD_LABELS)
P32_MANUAL = _manual(P32_ROWS)

P33_ROWS = [
    MIX,
    VOLUME,
    ("Vocoder Speech Gain", "dB", "-48..+48 dB", "algorithm_parameter"),
    ("Vocoder Sibilance Level", None, "00..99", "algorithm_parameter"),
    ("Vocoder Response Time", None, "Slow, Normal or Fast", "algorithm_parameter"),
    ("Vocoder Pre-emphasis", None, "00..99", "algorithm_parameter"),
] + list(MOD_LABELS)
P33_MANUAL = _manual(P33_ROWS)

P34_ROWS = [
    MIX,
    VOLUME,
    ("Vocoder Speech Gain", "dB", "-48..+48 dB", "algorithm_parameter"),
    ("Vocoder Sibilance Level", None, "00..99", "algorithm_parameter"),
    ("Vocoder Response Time", None, "Slow, Normal or Fast", "algorithm_parameter"),
    ("Vocoder Pre-emphasis", None, "00..99", "algorithm_parameter"),
] + list(MOD_LABELS)
P34_MANUAL = _manual(P34_ROWS)

P35_ROWS = [
    MIX,
    VOLUME,
    ("Vocoder Speech Gain", "dB", "-48..+48 dB", "algorithm_parameter"),
    ("Vocoder Sibilance Level", None, "00..99", "algorithm_parameter"),
    ("Vocoder Response Time", None, "Slow, Normal or Fast", "algorithm_parameter"),
    ("Vocoder Pre-emphasis", None, "00..99", "algorithm_parameter"),
] + list(MOD_LABELS)
P35_MANUAL = _manual(P35_ROWS)

P36_ROWS = [
    MIX,
    VOLUME,
    ("PitchShifter Vc 1 Semi", "semitones", "-12..+12 semitones", "algorithm_parameter"),
    ("PitchShifter Vc 1 Fine", None, "-99..+99", "algorithm_parameter"),
    ("PitchShifter Vc 1 Level", None, "00..99", "algorithm_parameter"),
    ("PitchShifter Vc 1 Pan", None, "-99..+99", "algorithm_parameter"),
    ("PitchShifter Vc 2 Semi", "semitones", "-12..+12 semitones", "algorithm_parameter"),
    ("PitchShifter Vc 2 Fine", None, "-99..+99", "algorithm_parameter"),
    ("PitchShifter Vc 2 Level", None, "00..99", "algorithm_parameter"),
    ("PitchShifter Vc 2 Pan", None, "-99..+99", "algorithm_parameter"),
    ("PitchShifter LFO Rate", None, "00..99", "algorithm_parameter"),
    ("PitchShifter LFO Width", None, "00..99", "algorithm_parameter"),
] + list(MOD_LABELS)
P36_MANUAL = _manual(P36_ROWS)

P37_ROWS = []
P37_MANUAL = _manual(P37_ROWS)

P38_ROWS = [
    MIX,
    VOLUME,
    ("Tremolo Rate", None, "000..200", "algorithm_parameter"),
    ("Tremolo Depth", None, "00..99", "algorithm_parameter"),
    ("Left/Right LFO", None, "Out-of-Phase or In-Phase", "algorithm_parameter"),
    ("Tremolo Sample & Hold Rate", None, "001..100 or Off", "algorithm_parameter"),
    ("Tremolo Left Delay Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Tremolo Right Delay Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Tremolo Delay Regen", None, "-99..+99", "algorithm_parameter"),
    ("Tremolo Left Echo Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Tremolo Right Echo Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Tremolo Echo Level", None, "00..99", "algorithm_parameter"),
    ("Bass Fc", "Hz", "0..1000 Hz", "algorithm_parameter"),
    ("Bass EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Treble Fc", "kHz", "1..16 kHz", "algorithm_parameter"),
    ("Treble EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("EQ Input Level Trim", "dB", "-24..0 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P38_MANUAL = _manual(P38_ROWS)

P39_ROWS = [
    MIX,
    VOLUME,
    ("Vibrato Rate", None, "00..99", "algorithm_parameter"),
    ("Vibrato Width", None, "00..99", "algorithm_parameter"),
    ("Left/Right LFO", None, "Out-of-Phase or In-Phase", "algorithm_parameter"),
    ("Vibrato Sample & Hold Rate", None, "001..100 or Off", "algorithm_parameter"),
    ("Vibrato Left Delay Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Vibrato Right Delay Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Vibrato Delay Regen", None, "-99..+99", "algorithm_parameter"),
    ("Vibrato Left Echo Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Vibrato Right Echo Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Vibrato Echo Level", None, "00..99", "algorithm_parameter"),
    ("Bass Fc", "Hz", "0..1000 Hz", "algorithm_parameter"),
    ("Bass EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Treble Fc", "kHz", "1..16 kHz", "algorithm_parameter"),
    ("Treble EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("EQ Input Level Trim", "dB", "-24..0 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P39_MANUAL = _manual(P39_ROWS)

P40_ROWS = [
    MIX,
    VOLUME,
    ("Panner Rate", None, "00..99", "algorithm_parameter"),
    ("Panner Width", None, "00..99", "algorithm_parameter"),
    ("Left/Right LFO", None, "Out-of-Phase or In-Phase", "algorithm_parameter"),
    ("Panner Sample & Hold Rate", None, "001..100 or Off", "algorithm_parameter"),
    ("Panner Left Delay Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Panner Right Delay Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Panner Delay Regen", None, "-99..+99", "algorithm_parameter"),
    ("Panner Left Echo Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Panner Right Echo Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Panner Echo Level", None, "00..99", "algorithm_parameter"),
    ("Bass Fc", "Hz", "0..1000 Hz", "algorithm_parameter"),
    ("Bass EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Treble Fc", "kHz", "1..16 kHz", "algorithm_parameter"),
    ("Treble EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("EQ Input Level Trim", "dB", "-24..0 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P40_MANUAL = _manual(P40_ROWS)

P47_ROWS = [
    MIX,
    VOLUME,
    ("Flanger LFO Rate", None, "00..99", "algorithm_parameter"),
    ("Flanger LFO Width", None, "00..99", "algorithm_parameter"),
    ("Flanger Center", None, "00..99", "algorithm_parameter"),
    ("Flanger Feedback", None, "-99..+99", "algorithm_parameter"),
    ("Flanger Notch Depth", None, "-99..+99", "algorithm_parameter"),
    ("Left/Right LFO", None, "Out-of-Phase or In-Phase", "algorithm_parameter"),
    ("Flanger Sample & Hold Rate", None, "001..100 or Off", "algorithm_parameter"),
    ("Flanger Left Delay Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Flanger Right Delay Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Flanger Delay Feedback", None, "-99..+99", "algorithm_parameter"),
    ("Flanger Left Echo Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Flanger Right Echo Time", "ms", "0..1500 ms", "algorithm_parameter"),
    ("Flanger Echo Level", None, "00..99", "algorithm_parameter"),
    ("Bass Fc", "Hz", "0..1000 Hz", "algorithm_parameter"),
    ("Bass EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Treble Fc", "kHz", "1..16 kHz", "algorithm_parameter"),
    ("Treble EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("EQ Input Level Trim", "dB", "-24..0 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P47_MANUAL = _manual(P47_ROWS)

P48_ROWS = [
    MIX,
    VOLUME,
    ("PitchShifter Vc 1 Fine", None, "-99..+99", "algorithm_parameter"),
    ("PitchShifter Vc 1 Level", None, "00..99", "algorithm_parameter"),
    ("PitchShifter Vc 1 Pan", None, "-99..+99", "algorithm_parameter"),
    ("PitchShifter Vc 2 Fine", None, "-99..+99", "algorithm_parameter"),
    ("PitchShifter Vc 2 Level", None, "00..99", "algorithm_parameter"),
    ("PitchShifter Vc 2 Pan", None, "-99..+99", "algorithm_parameter"),
    ("PitchShifter LFO Rate", None, "00..99", "algorithm_parameter"),
    ("PitchShifter LFO Width", None, "00..99", "algorithm_parameter"),
] + list(MOD_LABELS)
P48_MANUAL = _manual(P48_ROWS)

P49_ROWS = []
P49_MANUAL = _manual(P49_ROWS)

P51_ROWS = [
    MIX,
    VOLUME,
]
P51_MANUAL = _manual(P51_ROWS)

P52_ROWS = [
    MIX,
    VOLUME,
]
P52_MANUAL = _manual(P52_ROWS)

P53_ROWS = [
    MIX,
    VOLUME,
    ("DDL+LFO Left Delay Time", "ms", "0..845 ms", "algorithm_parameter"),
    ("DDL+LFO Right Delay Time", "ms", "0..845 ms", "algorithm_parameter"),
    ("DDL+LFO LFO Rate", None, "00..99", "algorithm_parameter"),
    ("DDL+LFO LFO Width", None, "00..99", "algorithm_parameter"),
    ("Left/Right LFO", None, "Out-of-Phase or In-Phase", "algorithm_parameter"),
    ("DDL+LFO Delay Regen", None, "-99..+99", "algorithm_parameter"),
    ("DDL+LFO Delay Cross Regen", None, "-99..+99", "algorithm_parameter"),
    ("DDL+LFO Regen Damping", None, "00..99", "algorithm_parameter"),
    ("DDL+LFO Right Delay Input", None, "Off or On", "algorithm_parameter"),
    ("DDL+LFO Right Output Level", None, "00..99", "algorithm_parameter"),
    ("Bass Fc", "Hz", "0..1000 Hz", "algorithm_parameter"),
    ("Bass EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("Treble Fc", "kHz", "1..16 kHz", "algorithm_parameter"),
    ("Treble EQ Gain", "dB", "-48..+24 dB", "algorithm_parameter"),
    ("EQ Input Level Trim", "dB", "-24..0 dB", "algorithm_parameter"),
] + list(MOD_LABELS)
P53_MANUAL = _manual(P53_ROWS)

P60_ROWS = [
    MIX,
    VOLUME,
] + list(MOD_LABELS)
P60_MANUAL = _manual(P60_ROWS)

P61_ROWS = [
    MIX,
    VOLUME,
] + list(MOD_LABELS)
P61_MANUAL = _manual(P61_ROWS)

PROGRAMS = {
    0: dict(slot=0, manual=P00_MANUAL),
    1: dict(slug="hall_reverb", name="Hall Reverb", slot=1, prefix="hr",
            manual=HALL_MANUAL,
            out_dir=os.path.join(ROOT, "dp4", "out", "programs",
                                 "01_Hall_Reverb")),
    2: dict(slug="large_room", name="Large Room Rev", slot=2, prefix="lrr",
            manual=LARGE_ROOM_MANUAL,
            out_dir=os.path.join(ROOT, "dp4", "out", "programs",
                                 "02_Large_Room_Rev")),
    3: dict(slot=3, manual=P03_MANUAL),
    4: dict(slot=4, manual=P04_MANUAL),
    5: dict(slug="large_plate", name="Large Plate", slot=5, prefix="lp",
            manual=LARGE_PLATE_MANUAL,
            out_dir=os.path.join(ROOT, "dp4", "out", "programs",
                                 "05_Large_Plate")),
    6: dict(slot=6, manual=P06_MANUAL),
    7: dict(slot=7, manual=P07_MANUAL),
    8: dict(slot=8, manual=P08_MANUAL),
    9: dict(slot=9, manual=P09_MANUAL),
    10: dict(slug="dual_delay", name="Dual Delay", slot=10, prefix="dd",
             manual=DUAL_DELAY_MANUAL,
             out_dir=os.path.join(ROOT, "dp4", "out", "programs",
                                  "10_Dual_Delay")),
    11: dict(slot=11, manual=P11_MANUAL),
    12: dict(slot=12, manual=P12_MANUAL),
    13: dict(slot=13, manual=P13_MANUAL),
    14: dict(slot=14, manual=P14_MANUAL),
    15: dict(slot=15, manual=P15_MANUAL),
    16: dict(slot=16, manual=P16_MANUAL),
    17: dict(slot=17, manual=P17_MANUAL),
    18: dict(slot=18, manual=P18_MANUAL),
    19: dict(slot=19, manual=P19_MANUAL),
    20: dict(slot=20, manual=P20_MANUAL),
    21: dict(slug="eight_voice_chorus", name="8 Voice Chorus", slot=21,
             prefix="evc", count=18, manual=CHORUS_MANUAL,
             out_dir=os.path.join(ROOT, "dp4", "out", "programs",
                                  "21_8_Voice_Chorus")),
    22: dict(slot=22, manual=P22_MANUAL),
    23: dict(slot=23, manual=P23_MANUAL),
    24: dict(slot=24, manual=P24_MANUAL),
    25: dict(slot=25, manual=P25_MANUAL),
    26: dict(slot=26, manual=P26_MANUAL),
    27: dict(slot=27, manual=P27_MANUAL),
    28: dict(slot=28, manual=P28_MANUAL),
    29: dict(slot=29, manual=P29_MANUAL),
    30: dict(slot=30, manual=P30_MANUAL),
    31: dict(slot=31, manual=P31_MANUAL),
    32: dict(slot=32, manual=P32_MANUAL),
    33: dict(slot=33, manual=P33_MANUAL),
    34: dict(slot=34, manual=P34_MANUAL),
    35: dict(slot=35, manual=P35_MANUAL),
    36: dict(slot=36, manual=P36_MANUAL),
    37: dict(slot=37, manual=P37_MANUAL),
    38: dict(slot=38, manual=P38_MANUAL),
    39: dict(slot=39, manual=P39_MANUAL),
    40: dict(slot=40, manual=P40_MANUAL),
    41: dict(slot=41, manual=P41_MANUAL),
    42: dict(slot=42, manual=P42_MANUAL),
    43: dict(slot=43, manual=P43_MANUAL),
    44: dict(slot=44, manual=P44_MANUAL),
    45: dict(slot=45, manual=P45_MANUAL),
    46: dict(slot=46, manual=P46_MANUAL),
    47: dict(slot=47, manual=P47_MANUAL),
    48: dict(slot=48, manual=P48_MANUAL),
    49: dict(slot=49, manual=P49_MANUAL),
    50: dict(slot=50, manual=P50_MANUAL),
    51: dict(slot=51, manual=P51_MANUAL),
    52: dict(slot=52, manual=P52_MANUAL),
    53: dict(slot=53, manual=P53_MANUAL),
    54: dict(slot=54, manual=P54_MANUAL),
    55: dict(slot=55, manual=P55_MANUAL),
    56: dict(slot=56, manual=P56_MANUAL),
    57: dict(slot=57, manual=P57_MANUAL),
    58: dict(slot=58, manual=P58_MANUAL),
    59: dict(slot=59, manual=P59_MANUAL),
    60: dict(slot=60, manual=P60_MANUAL),
    61: dict(slot=61, manual=P61_MANUAL),
}

_DIGIT_WORDS = {
    "0": "zero", "1": "one", "2": "two", "3": "three", "4": "four",
    "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine",
}


def slugify(name: str) -> str:
    """Generic name -> C-safe slug (standalone digits spelled out)."""
    s = re.sub(r"(?<![A-Za-z0-9])(\d)(?![A-Za-z0-9])",
               lambda m: _DIGIT_WORDS[m.group(1)], name)
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").lower()
    return s or "unnamed"


def prefix_from_slug(slug: str, program: int) -> str:
    """Generic symbol prefix: initials of the slug's underscore words."""
    parts = [w for w in slug.split("_") if w]
    return "".join(w[0] for w in parts) or "p%d" % program


def manifest_identity(program: int) -> dict:
    """ROM-derived identity for one program, from the committed manifest."""
    with open(MANIFEST_PATH) as f:
        manifest = json.load(f)
    for ent in manifest.get("programs", []):
        if ent.get("program") == program:
            return ent
    return {}


def find_out_dir(program: int) -> str | None:
    """The unique dp4/out/programs/NN_* directory, or None if absent."""
    dirs = sorted(p for p in glob.glob(os.path.join(PROGRAMS_DIR,
                                                    "%02d_*" % program))
                  if os.path.isdir(p))
    if len(dirs) > 1:
        raise SystemExit("program %d: ambiguous output directories: %s"
                         % (program, ", ".join(dirs)))
    return dirs[0] if dirs else None


def resolve_cfg(program: int, osb: bytes) -> dict:
    """Generic ROM-derived config, with curated PROGRAMS data overlaid."""
    ident = manifest_identity(program)
    out_dir = find_out_dir(program)
    name = (ident.get("name") or DP.program_name(osb, program)
            or "Program %d" % program)
    slug = slugify(os.path.basename(out_dir).split("_", 1)[1]
                   if out_dir else name)
    prefix = prefix_from_slug(slug, program)
    ptr, param, b6, ucode, bank, pointers = DP.parse_descriptor(osb, program)
    count = b6 + 1
    if len(pointers) < count:
        raise SystemExit("program %d: descriptor says %d parameters, found %d"
                         % (program, count, len(pointers)))
    cfg = dict(
        slot=program, name=name, slug=slug, prefix=prefix,
        out_dir=out_dir or os.path.join(PROGRAMS_DIR, "%02d_%s" % (program, slug)),
        count=count,
        descriptor=ptr, parameter_list=param, ucode_record=ucode,
        bank=bank, pointers=pointers[:count],
    )
    cfg.update(PROGRAMS.get(program, {}))
    # The descriptor, not a curated convenience field, owns the record count.
    cfg["count"] = count
    return cfg


def _table_dict(tdesc: dict | None) -> dict | None:
    if not tdesc:
        return None
    return dict(pointer="0x%04X" % tdesc["pointer"],
                table="0x%04X" % tdesc["table"],
                bank=tdesc.get("bank"),
                field_size=tdesc["field_size"],
                max_index=tdesc["max_index"])


def _norm(label: str | None) -> str:
    return " ".join((label or "").lower().replace("-", " ").split())


def infer_category(rec: dict, in_mod_group: bool, index: int) -> tuple[str, bool]:
    """Generic category from ROM type/label; keep algorithm params contiguous.

    Only the unlabelled first record is the algorithm selector.  Modulation
    records are recognised by their Mod* labels; a type 0x11/0x14 field with
    its own algorithm label (for example a sample-and-hold rate) stays an
    algorithm parameter unless it sits in the modulation tail.
    """
    label = _norm(rec["label"])
    rtype = rec["type"]
    if rtype == 0x04 and (index == 1 or not rec["label"]):
        return "algorithm_selector", False
    if label == "mix":
        return "mix", False
    if label == "volume":
        return "volume", False
    if (label.startswith("mod")
            or (in_mod_group and (rtype in (0x11, 0x14, 0x15)
                                  or label in ("max %", "min %", "max", "min")))):
        return "modulation", True
    return "algorithm_parameter", in_mod_group


def _signed_text(v: int | None) -> str:
    if v is None:
        return "-"
    return "%+d" % v if v > 0 else "%d" % v


def infer_units_panel(rec: dict) -> tuple[str | None, str]:
    """Generic units/panel range from ROM type, range, table and label.

    Types 0x01/0x12 use the signed byte and decimal word printers at OS
    0xAAC7/0xAC0C and 0xAAE4/0xAC51; 0x04/0x15 share the table path at
    0xA8F1.  Hidden 0x49 records have no panel byte to display.
    """
    rtype = rec["type"]
    label = _norm(rec["label"])
    lo, hi = rec["min"], rec["max"]
    tbl = rec.get("table_entries") or []
    if rtype == 0x49:
        return None, "-"
    if rtype == 0x01:
        if lo is None or hi is None:
            return None, "-"
        rng = "%s..%s" % (_signed_text(lo), _signed_text(hi))
        if "semi" in label:
            return "semitones", "%s semitones" % rng
        if any(k in label for k in (
                "db", "gain", "level", "atten", "trim", "threshold",
                "below", "above")):
            return "dB", "%s dB" % rng
        # Signed bytes are not all dB: e.g. TempoDelay Fine Tune and Regen
        # are plain -99..99 controls.  Keep the signed range, drop the unit.
        return None, rng
    if rtype == 0x12:
        return "Hz", "0..%s Hz" % (hi if hi is not None else 0)
    if rtype == 0x04:
        if (tbl and lo is not None and hi is not None
                and 0 <= lo < len(tbl) and 0 <= hi < len(tbl)):
            return None, "%s..%s (%d..%d)" % (tbl[lo], tbl[hi], lo, hi)
        return None, "program slot 0..61"
    if rtype == 0x06:
        return "ms", "0..%s ms" % (hi if hi is not None else 0)
    if rtype == 0x15:
        if "decay" in label or "time" in label:
            if tbl and lo is not None and hi is not None:
                if 0 <= lo < len(tbl) and 0 <= hi < len(tbl):
                    return "seconds", "%s..%s s" % (tbl[lo], tbl[hi])
            return "seconds", "%s..%s s" % (lo, hi)
        return None, "0..%s" % (hi if hi is not None else 0)
    if rtype == 0x03:
        return None, "-99..+99"
    if rtype == 0x02:
        return None, "00..99"
    if rtype == 0x11:
        return None, "0..%s" % (hi if hi is not None else 0)
    if rtype == 0x14:
        if "dest" in label or "modulation" in label:
            return None, "destination index 0..%s" % (hi if hi is not None else 0)
        # Some algorithms use a 0x14 record as a plain numeric control
        # (sample-and-hold rate), not as a modulation destination.
        return None, "0..%s" % (hi if hi is not None else 0)
    if lo is None or hi is None:
        return None, "-"
    return None, "%d..%d" % (lo, hi)


def build_doc(program: int, uc: bytes, osb: bytes, cfg: dict | None = None) -> dict:
    cfg = cfg or resolve_cfg(program, osb)
    nparams = cfg["count"]
    pointers = cfg["pointers"][:nparams]
    ordered = sorted(pointers)
    manual = cfg.get("manual", {})

    raw_records = [DP.parse_param_record(osb, uc, rec_cpu, ordered)
                   for rec_cpu in pointers]
    label_counts = Counter(r["label"] for r in raw_records if r["label"])
    records = []
    in_mod_group = False
    for k, rr in enumerate(raw_records, 1):
        category, in_mod_group = infer_category(rr, in_mod_group, k)
        if rr["label"]:
            name = ("%s %d" % (rr["label"], k)
                    if label_counts[rr["label"]] > 1 else rr["label"])
        else:
            name = "parameter %d" % k
        units, panel = infer_units_panel(rr)

        curated = manual.get(k)
        if curated is not None:
            number, name, units, panel, category = curated
        else:
            number = None

        records.append(dict(
            index=k,
            record_cpu="0x%04X" % rr["record_cpu"],
            flags="0x%02X" % rr["flags"],
            type="0x%02X" % rr["type"],
            type_name=rr["type_name"],
            min=rr["min"], max=rr["max"],
            min_raw=rr["min_raw"], max_raw=rr["max_raw"],
            signed=rr["signed"],
            min_signed=rr["min"],
            max_signed=rr["max"],
            block_offset=rr["block_offset"],
            block_bytes=rr["block_bytes"],
            hidden=rr["hidden"],
            label_pointer="0x%04X" % rr["label_pointer"],
            rom_label=rr["label"],
            display_table=_table_dict(rr.get("table")),
            manual_number=number,
            manual_name=name,
            units=units or None,
            panel_range=panel,
            category=category,
        ))

    # A late algorithm_parameter after the modulation tail would break the
    # contiguous range expected by compile/sfg.py; treat it as part of that tail.
    algo = [r["index"] for r in records
            if r["category"] == "algorithm_parameter"]
    if algo:
        last_algo = max(algo)
        for r in records:
            if r["index"] > last_algo and r["category"] == "algorithm_parameter":
                r["category"] = "modulation"

    filled = [r for r in records if r["manual_number"] is not None]
    return dict(
        program=program, name=cfg["name"], slot=cfg["slot"],
        slug=cfg["slug"], prefix=cfg["prefix"],
        descriptor="0x%04X" % cfg["descriptor"],
        parameter_list="0x%04X" % cfg["parameter_list"],
        ucode_record="0x%04X" % cfg["ucode_record"],
        bank=cfg["bank"],
        parameter_count=nparams,
        manual_parameters=len(filled),
        source=CURATED_SOURCE if manual else GENERIC_SOURCE,
        records=records,
    )


def emit_md(doc: dict) -> str:
    lines = ["# %s parameter records" % doc["name"], ""]
    lines.append("Program %d, descriptor %s, parameter list %s, ucode "
                 "record %s (bank %d), %d records."
                 % (doc["program"], doc["descriptor"],
                    doc["parameter_list"], doc["ucode_record"],
                    doc["bank"], doc["parameter_count"]))
    lines.append("")
    lines.append("| rec | manual | name | type | block | range |")
    lines.append("|---|---|---|---|---|---|")
    for r in doc["records"]:
        num = r["manual_number"]
        if num is None:
            num_s = "-"
        elif isinstance(num, int):
            num_s = "%02d" % num
        else:
            num_s = str(num)
        lines.append("| %d | %s | %s | %s | %d | %s |"
                     % (r["index"], num_s, r["manual_name"] or "-",
                        r["type_name"], r["block_offset"],
                        r["panel_range"]))
    lines.append("")
    return "\n".join(lines)


def check_source(path: str, source: str, force: bool) -> None:
    """Refuse to overwrite a params.json whose source is different."""
    if not os.path.isfile(path):
        return
    try:
        with open(path) as f:
            old = json.load(f).get("source")
    except (OSError, ValueError):
        return
    if old != source and not force:
        raise SystemExit(
            "%s already exists with source %r, refusing to overwrite with "
            "source %r; use --force to replace it"
            % (path, old, source))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--program", type=int, required=True)
    ap.add_argument("--emit-json", metavar="FILE")
    ap.add_argument("--emit-md", metavar="FILE")
    ap.add_argument("--force", action="store_true",
                    help="overwrite an existing params.json with a different source")
    args = ap.parse_args()

    uc = DP.load(UC_PATH)
    osb = DP.load(OS_PATH)
    cfg = resolve_cfg(args.program, osb)
    doc = build_doc(args.program, uc, osb, cfg)

    jpath = args.emit_json or os.path.join(cfg["out_dir"], "params.json")
    mpath = args.emit_md or os.path.join(cfg["out_dir"], "params.md")

    check_source(jpath, doc["source"], args.force)
    os.makedirs(os.path.dirname(os.path.abspath(jpath)), exist_ok=True)
    with open(jpath, "w", newline="\n") as f:
        json.dump(doc, f, indent=2)
        f.write("\n")
    print("wrote %s" % jpath)

    if args.emit_md or not args.emit_json:
        os.makedirs(os.path.dirname(os.path.abspath(mpath)), exist_ok=True)
        with open(mpath, "w", newline="\n") as f:
            f.write(emit_md(doc))
        print("wrote %s" % mpath)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
