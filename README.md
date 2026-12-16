# DP/4 DSP engine

This repository contains a clean-room C implementation of Ensoniq DP/4 ES5510
DSP algorithms:

- `dp4/lib/` — ROM-free native DSP library (`libdp4native`) with generated
  algorithm engines and a small public C API.
- `dp4/ref/` — ROM-dependent reference interpreter (`dp4_render`) used as an
  exactness oracle during development.
- `dp4/tools/` — Python tools for extraction, disassembly, inspection,
  compilation, verification, and analysis.

The native library can be built and used without proprietary ROM images.
ROM-dependent reference/tools require user-supplied DP/4 ROM images and are not
bundled with this repository.

## Proprietary materials

This repository does **not** include proprietary firmware ROM images or
manufacturer specification/manual documents. To run ROM-dependent tools or the
reference renderer, supply your own ROM images:

- `DP4_V115_os.bin`
- `DP4_V115_ucode.bin`

Pass the directory containing them with `--rom-dir DIR` or set `DP4_ROM_DIR`.
Missing ROM inputs should produce a clear error.

## Layout

```text
dp4/
  Makefile            authoritative build
  common/             shared WAV/resample/types used by ref and lib
  ref/                ROM-dependent ES5510 interpreter + dp4_render
  lib/                ROM-free native library, preset data, CLI
  algorithms/         generated native engines/adapters/manifests
  tools/              Python tools (extract/disasm/compile/inspect/verify/analyze)
  research/           current-state technical notes
```

## Build

```sh
make -C dp4 all        # ref + native library + native CLI
make -C dp4 ref        # reference interpreter only
make -C dp4 lib        # libdp4native.a/.so + preset archive
make -C dp4 cli        # dp4/c/dp4_native_render
```

Build outputs are placed under `dp4/c/`.

## Native renderer (ROM-free)

```sh
dp4/c/dp4_native_render --list
dp4/c/dp4_native_render --program 1 --state preset --seconds 6 out.wav
dp4/c/dp4_native_render --program "Hall Reverb" --list-params
```

## Reference renderer (requires ROM images)

```sh
dp4/c/dp4_render --rom-dir /path/to/roms --list
dp4/c/dp4_render --rom-dir /path/to/roms --program 1 --state preset --seconds 6 out.wav
```

## Tools

See [`dp4/tools/README.md`](dp4/tools/README.md) for the tool overview and
per-family READMEs. ROM-dependent tools fail with a clear error when ROM images
are not supplied. Generated extraction outputs (`dp4/out/`) are not tracked; if
needed, regenerate them from supplied ROM images with the extract tools.

## Research notes

Current-state notes are in [`dp4/research/`](dp4/research/).
