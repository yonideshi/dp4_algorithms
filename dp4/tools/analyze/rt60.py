#!/usr/bin/env python3
"""rt60.py - decay-time measurement for DP/4 impulse renders.

Reads a WAV, computes the broadband and per-octave-band RT60 using Schroeder
backward integration, and reports onset/peak/early-energy metrics.  The fit
uses the -5..-25 dB part of the Schroeder curve so a fixed-point limit cycle
or the float model's numerical floor does not distort the result.

The two output channels are combined by energy (not by sample averaging):
the Hall network's left/right outputs are not phase-coherent, so averaging
them would cancel part of the impulse.

Used to validate the Hall Reverb preset layer: factory Decay = 47 is 2.39 s.

Usage:
    python3 dp4/tools/analyze/rt60.py hall_render.wav
    python3 dp4/tools/analyze/rt60.py hall_render.wav --json
"""
from __future__ import annotations

import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import argparse
import json

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt


BANDS = [125, 250, 500, 1000, 2000, 4000, 8000]


def load(path: str) -> tuple[float, np.ndarray]:
    """Return (sample_rate, x) with x shaped (samples, channels), float64."""
    sr, data = wavfile.read(path)
    x = data.astype(np.float64)
    if np.issubdtype(data.dtype, np.integer):
        x /= float(np.iinfo(data.dtype).max + 1)
    if x.ndim == 1:
        x = x[:, None]
    return float(sr), x


def schroeder_rt60(e: np.ndarray, sr: float) -> float | None:
    """RT60 in seconds from the -5..-25 dB slope of a Schroeder energy curve."""
    e = np.asarray(e, dtype=np.float64)
    total = e.sum()
    if total <= 0:
        return None
    rev = np.cumsum(e[::-1])[::-1]
    db = 10.0 * np.log10(rev / rev[0] + 1e-30)
    hi, lo = -5.0, -25.0
    above = np.nonzero(db <= hi)[0]
    below = np.nonzero(db <= lo)[0]
    i_hi = int(above[0]) if above.size else 0
    i_lo = int(below[0]) if below.size else len(db) - 1
    if i_lo - i_hi < 8:
        return None
    t = np.arange(i_hi, i_lo) / sr
    slope = np.polyfit(t, db[i_hi:i_lo], 1)[0]
    if slope >= 0:
        return None
    return -60.0 / slope


def dc_block(x: np.ndarray, sr: float) -> np.ndarray:
    sos = butter(2, 20.0, btype="highpass", fs=sr, output="sos")
    return sosfilt(sos, x, axis=0)


def band_energy(x: np.ndarray, sr: float, fc: float) -> np.ndarray | None:
    low = fc / np.sqrt(2.0)
    high = min(fc * np.sqrt(2.0), sr * 0.5 * 0.99)
    if low >= high:
        return None
    sos = butter(2, [low, high], btype="bandpass", fs=sr, output="sos")
    y = sosfilt(sos, x, axis=0)
    return np.sum(y * y, axis=1)


def rms_window(x: np.ndarray, sr: float, t0: float, t1: float) -> float:
    a = int(t0 * sr)
    b = min(int(t1 * sr), len(x))
    if b <= a:
        return 0.0
    return float(np.sqrt(np.mean(x[a:b] ** 2)))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    sr, x = load(args.wav)
    nz = np.nonzero(np.abs(x) > 1e-9)
    onset = int(nz[0][0]) if nz[0].size else 0
    peak = float(np.max(np.abs(x))) if x.size else 0.0

    xhp = dc_block(x, sr)
    e = np.sum(xhp * xhp, axis=1)

    result = {
        "file": args.wav,
        "sample_rate": sr,
        "samples": int(x.shape[0]),
        "channels": int(x.shape[1]),
        "onset_sample": onset,
        "peak": peak,
        "peak_dbfs": 20.0 * np.log10(peak) if peak > 0 else None,
        "rms_0_100ms": rms_window(x, sr, 0.0, 0.1),
        "rt60_broadband": schroeder_rt60(e, sr),
        "rt60_bands": {},
    }
    for fc in BANDS:
        if fc >= sr / 2:
            continue
        be = band_energy(x, sr, fc)
        result["rt60_bands"][str(fc)] = (
            schroeder_rt60(be, sr) if be is not None else None
        )

    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    print(f"{args.wav}: {x.shape[0]} samples x {x.shape[1]} ch @ {sr:g} Hz")
    print(f"  onset sample   : {onset}")
    print(f"  peak           : {peak:.6f} ({result['peak_dbfs']:.2f} dBFS)")
    print(f"  RMS 0-100 ms   : {result['rms_0_100ms']:.6f}")
    bb = result["rt60_broadband"]
    print(f"  RT60 broadband : {bb:.3f} s" if bb else "  RT60 broadband : n/a")
    for fc in BANDS:
        v = result["rt60_bands"].get(str(fc))
        if v:
            print(f"    {fc:5d} Hz : {v:.3f} s")
        else:
            print(f"    {fc:5d} Hz : n/a")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
