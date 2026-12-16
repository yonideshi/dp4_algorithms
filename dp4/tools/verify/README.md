# Verify tools

Verification/gate scripts for the interpreter, native engines, and parameter VM.

## Notes

- ROM-dependent checks require user-supplied ROM images (`--rom-dir` / `DP4_ROM_DIR`).
- Checks that need generated `dp4/out/` data fail with a clear regeneration message.
- Build required binaries first (`make -C dp4 all` or specific targets).

## Tools

- `paramvm.py` — compares C parameter VM with the emulator.
  - Example: `python3 dp4/tools/verify/paramvm.py --rom-dir /path/to/roms`
- `program.py` / `program_gate.sh` / `program_gate.py` — program-level gates.
- `native_compiler_gate.sh` — compares native output with reference interpreter.
- `wav_input_gate.sh` — WAV input/resample parity checks.
- `adapter_api_gate.py`, `lib_api_gate.c` — adapter/library API checks.
- `separation_gate.sh` — ensures `dp4/lib/` is ROM-free.
- `native_provenance.py` — checks generated/native provenance constraints.
