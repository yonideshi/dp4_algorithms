# DP/4 research notes

This directory keeps current-state reverse-engineering notes that explain the
behavior modeled by the code. The tools they reference live under `dp4/tools/`.

| file | contents |
|---|---|
| `OS_PARAMETER_VM.md` | Current-state decode of the parameter/block -> ES5510 GPR pipeline: descriptor/record layout, VM dispatch, opcode table, and parameter formulas. |
| `ESP_SPEC_NOTES.md` | Current-state ES5510/DP/4 hardware notes: addressing, DOL/FIFO, SIGREG, MAC/ALU/skip timing, CPU/memory/host-window map. |
| `HARDWARE_CLOCK.md` | Measured internal sampling clock and the firmware ms-conversion constant. |
| `NATIVE_PERF.md` | Native-engine performance and validation notes. |

## Tools

| tool | purpose |
|---|---|
| `dp4/tools/disasm/os.py` | 6800/6801/6303 disassembler for an OS image; can also decode a banked ucode window. |
| `dp4/tools/disasm/xref.py` | Byte-pattern / cross-reference search with context disassembly. |
| `dp4/tools/inspect/vm.py` | Program-agnostic HD6303 emulator that runs parameter bytecode and records GPR writes. |
| `dp4/tools/inspect/param_vm.py` | Sweeps parameter values through the VM. |
| `dp4/tools/verify/paramvm.py` | C-vs-emulator parameter-VM gate (`--full-sweep` covers all slots). |
| `dp4/tools/analyze/rt60.py` | Broadband/octave RT60 from a rendered WAV. |
| `dp4/tools/extract/params.py` | Preset-bank and parameter-record decoder. |

## Quick start

ROM-dependent commands require user-supplied ROM images (`DP4_V115_ucode.bin`
and `DP4_V115_os.bin`) via `--rom-dir` or `DP4_ROM_DIR`.

```sh
# OS code around the descriptor loader / parameter VM
python3 dp4/tools/disasm/os.py --rom-dir /path/to/roms --start 0x8CA1 --count 40
python3 dp4/tools/disasm/os.py --rom-dir /path/to/roms --trace 0xCBBD --max 120

# bank-9 parameter-VM handler table
python3 dp4/tools/disasm/os.py --rom-dir /path/to/roms --bank 9 --start 0x319D --count 40

# list programs and ROM presets
python3 dp4/tools/inspect/vm.py --rom-dir /path/to/roms --list-programs
python3 dp4/tools/inspect/vm.py --rom-dir /path/to/roms --list-presets

# run real bytecode for a program/preset or a single record
python3 dp4/tools/inspect/vm.py --rom-dir /path/to/roms --program "Hall Reverb" --preset "Hall Reverb" --records

# sweep a parameter through the VM, and exact C-vs-VM gates
python3 dp4/tools/inspect/param_vm.py --rom-dir /path/to/roms --sweep decay
python3 dp4/tools/verify/paramvm.py --rom-dir /path/to/roms
python3 dp4/tools/verify/paramvm.py --rom-dir /path/to/roms --full-sweep
```

## Verification invariant

The C implementation in `dp4/ref/paramvm.c` reproduces the emulator for every
program slot; the ROM-free native engines use the generated clean-room runtime
in `dp4/lib/src/native_paramvm.c`. For Hall, the `--records` output for the
factory preset is checked write-for-write by `dp4/tools/verify/paramvm.py`.
`--full-sweep` extends the same exact comparison to all 62 slots and their
matching preset blocks.

## Caveats

- `dp4/tools/inspect/vm.py` implements only the 6303 instructions the parameter VM uses;
  it is not a general 6800 simulator and does not model the ESP handshake.
- The emulator hooks `JMP/JSR 0xC5A9` and records `(B, $E5, $E6, $E7)`.
