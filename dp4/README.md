# DP/4 engine (dp4/)

This directory contains the DP/4 ES5510 DSP implementation.

## Components

- `common/` — neutral shared code: types, WAV I/O, resampling.
- `ref/` — ROM-dependent reference ES5510 interpreter and `dp4_render` CLI.
- `lib/` — ROM-free native DSP library (`libdp4native`), preset bank, and `dp4_native_render` CLI.
- `algorithms/` — generated native engines/adapters/metadata (one directory per program).
- `tools/` — Python extraction/disassembly/compile/inspect/verify/analyze tools.
- `research/` — current-state hardware/VM/clock notes.

## ROM requirement

Proprietary ROM images are **not included**. ROM-dependent components/tools
require user-supplied:

- `DP4_V115_os.bin`
- `DP4_V115_ucode.bin`

Use `--rom-dir DIR` or `DP4_ROM_DIR`. Missing ROM inputs should fail with a
clear error.

## Build

`dp4/Makefile` is authoritative (`dp4/c/Makefile` forwards to it).

```sh
make -C dp4 all        # reference + native library + native CLI
make -C dp4 ref        # dp4/c/dp4_render
make -C dp4 lib        # libdp4native static/shared + presets archive
make -C dp4 cli        # dp4/c/dp4_native_render
make -C dp4 bench      # dp4/c/engine_bench
```

## Usage

Native (no ROM):

```sh
dp4/c/dp4_native_render --list
dp4/c/dp4_native_render --program 1 --state preset --seconds 6 out.wav
dp4/c/dp4_native_render --program 1 --list-params
```

Reference (requires ROM):

```sh
dp4/c/dp4_render --rom-dir /path/to/roms --list
dp4/c/dp4_render --rom-dir /path/to/roms --program 1 --state preset --seconds 6 out.wav
```

## Notes

- Offsets/references in code/docs are identifiers; proprietary ROM images and
  firmware disassembly/trace dumps are not included.
- `dp4/out/` extraction artifacts are not tracked. Regenerate with
  `python3 dp4/tools/extract/rom.py --rom-dir /path/to/roms` when needed.
- See `dp4/tools/README.md` and `dp4/research/README.md` for details.
