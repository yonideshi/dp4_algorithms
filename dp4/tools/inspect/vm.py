#!/usr/bin/env python3
"""Run the V1.15 OS parameter VM for one record or one program.

Usage: python3 dp4/tools/inspect/vm.py --record 0xE524 --block HEX
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lib.firmware.vm import main

if __name__ == "__main__":
    raise SystemExit(main())
