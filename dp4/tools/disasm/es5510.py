#!/usr/bin/env python3
"""Standalone ES5510 disassembler for a raw code.bin (6 bytes per instruction).

Usage: python3 dp4/tools/disasm/es5510.py FILE
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lib.es5510.decoder import disassemble, is_end

def main(argv):
    if len(argv) != 2:
        print("Usage: python3 dp4/tools/disasm/es5510.py FILE", file=sys.stderr)
        return 2

    try:
        with open(argv[1], "rb") as file:
            offs = 0
            end_found = False
            while True:
                word = file.read(6)
                if not word:
                    break
                if len(word) != 6:
                    print("Warning: truncated instruction at offset %08x "
                          "(%d of 6 bytes); stopping." % (offs, len(word)),
                          file=sys.stderr)
                    break
                print("%08x  %s" % (offs, disassemble(word)))
                offs += 6
                if is_end(word):
                    end_found = True
    except OSError as exc:
        print("Cannot open %s: %s" % (argv[1], exc), file=sys.stderr)
        return 1

    print("File processed. END marker %sfound." % ("" if end_found else "not "))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
