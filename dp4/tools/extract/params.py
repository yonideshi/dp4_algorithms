#!/usr/bin/env python3
"""Inspect DP/4 parameter records and preset blocks from the ROM.

Usage: python3 dp4/tools/extract/params.py --program 1
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lib.firmware.params import main

if __name__ == "__main__":
    raise SystemExit(main())
