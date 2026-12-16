# Disassembly tools

Disassemble ES5510 DSP records and HD6303/6803 OS code.

Most commands require user-supplied ROM images (`--rom-dir` / `DP4_ROM_DIR`).

## Tools

- `es5510.py` — disassembles a raw ES5510 instruction file (`code.bin`, 6 bytes/instruction).
  - Input: binary file path.
  - Output: offsets + decoded instructions and END-marker status.
  - Example: `python3 dp4/tools/disasm/es5510.py path/to/code.bin`
- `os.py` — disassembles OS image code or a banked ucode window.
  - Example: `python3 dp4/tools/disasm/os.py --rom-dir /path/to/roms --start 0x8CAE --count 80`
  - Example: `python3 dp4/tools/disasm/os.py --rom-dir /path/to/roms --bank 9 --start 0x319D --count 40`
- `xref.py` — byte-pattern/cross-reference search with context disassembly.
  - Example: `python3 dp4/tools/disasm/xref.py --rom-dir /path/to/roms ctx 0xCBBD`
  - Example: `python3 dp4/tools/disasm/xref.py --rom-dir /path/to/roms find CE CE CB`
