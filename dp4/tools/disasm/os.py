#!/usr/bin/env python3
"""Disassemble the DP/4 V1.15 OS image (6800/6801/6303).

Usage: python3 dp4/tools/disasm/os.py --start 0x8CAE --count 80
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lib.os6803.decoder import main

if __name__ == "__main__":
    raise SystemExit(main())
