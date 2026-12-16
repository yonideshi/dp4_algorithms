#!/usr/bin/env python3
"""Generate/check the all-slot DP/4 program catalog and parameter tables.

Usage: python3 dp4/tools/compile/program_catalog.py --check
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lib.compiler.program_catalog import main

if __name__ == "__main__":
    raise SystemExit(main())
