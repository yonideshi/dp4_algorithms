#!/usr/bin/env python3
"""Extract the DP/4 firmware records into dp4/out/.

Usage: python3 dp4/tools/extract/rom.py
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lib.extract.records import main

if __name__ == "__main__":
    raise SystemExit(main())
