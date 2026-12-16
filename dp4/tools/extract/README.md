# Extract tools

Extract structured data from user-supplied DP/4 ROM images.

Requires ROM images (`DP4_V115_os.bin`, `DP4_V115_ucode.bin`) via `--rom-dir` or
`DP4_ROM_DIR`.

## Tools

- `rom.py` — parses ROM records/descriptors and regenerates `dp4/out/`.
  - Example: `python3 dp4/tools/extract/rom.py --rom-dir /path/to/roms`
- `params.py` — decodes parameter records and preset blocks.
  - Example: `python3 dp4/tools/extract/params.py --rom-dir /path/to/roms --program 1`
  - Example: `python3 dp4/tools/extract/params.py --rom-dir /path/to/roms --list-presets`
- `program_params.py` — emits ROM-derived parameter metadata for a program.
  - Example: `python3 dp4/tools/extract/program_params.py --rom-dir /path/to/roms --program 1`
