#!/usr/bin/env python3
"""Driver for the generic firmware-to-native DP/4 compiler.

Usage: python3 dp4/tools/compile/native.py --program 1 --check
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lib.compiler.native.pipeline.compile import main

if __name__ == "__main__":
    raise SystemExit(main())
