# Tools

Python tools for working with DP/4 ROM images, generated data, and native engines.
All tools are kept in this repository.

## Common ROM convention

ROM-dependent tools require user-supplied images:

- `DP4_V115_os.bin`
- `DP4_V115_ucode.bin`

Provide them with `--rom-dir DIR` or `DP4_ROM_DIR`. This repository does not
include proprietary ROM images. Tools should fail with a clear missing-ROM
error.

`dp4/out/` is not tracked. Tools that read `dp4/out/` fail with a clear error if
it is missing; regenerate it with extract tools from supplied ROM images.

## Families

| path | purpose | ROM needed |
|---|---|---|
| [`extract/`](extract/README.md) | Extract/inspect records, params, presets, tables from ROM images | yes |
| [`disasm/`](disasm/README.md) | Disassemble ES5510 records and OS/6803 code | usually yes (raw ES5510 file disassembly can work on a supplied file) |
| [`compile/`](compile/README.md) | Compile/generate native engines and registry/preset data | depends (generation/checks may require ROM/out) |
| [`inspect/`](inspect/README.md) | Run VM/scope/parameter inspection workflows | yes |
| [`verify/`](verify/README.md) | Gates comparing C/native/interpreter behavior | depends (most require ROM/built binaries; some require generated/out data) |
| [`analyze/`](analyze/README.md) | Analyze rendered WAVs / CPU benchmarks | no ROM (uses WAVs/binaries) |

Shared implementation lives in `dp4/tools/lib/`.
