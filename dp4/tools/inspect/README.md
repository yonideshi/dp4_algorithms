# Inspect tools

Interactive/diagnostic inspection of parameter VM behavior and scope.

Requires ROM images (`--rom-dir` / `DP4_ROM_DIR`) for ROM-backed operations.

## Tools

- `vm.py` — runs real parameter bytecode in an HD6303 emulator and records ES5510 GPR writes.
  - Example: `python3 dp4/tools/inspect/vm.py --rom-dir /path/to/roms --list-programs`
  - Example: `python3 dp4/tools/inspect/vm.py --rom-dir /path/to/roms --program 1 --preset "Hall Reverb" --records`
- `param_vm.py` — sweeps parameter values through the VM.
  - Example: `python3 dp4/tools/inspect/param_vm.py --rom-dir /path/to/roms --sweep decay`
- `scope.py` — reports program/preset scope information.
  - Example: `python3 dp4/tools/inspect/scope.py --rom-dir /path/to/roms`
