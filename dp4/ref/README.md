# dp4/ref — ROM interpreter (reference engine)

The algorithm-agnostic ES5510 interpreter and its CLI.  This tree is the
reference implementation and the oracle for the exactness gates: it loads the
real V1.15 firmware and executes the ES5510 record instruction by instruction.
It is intentionally **ROM-dependent**; the ROM-free native library lives in
`dp4/lib/` and never includes or links anything here.

Neutral support code (`dp4_types.h`, WAV I/O, resampling) is shared with the
native library and lives in `dp4/common/`.

| file | role |
|---|---|
| `es5510.c/.h` | ES5510 fixed-point core (ALU, MAC, DOL/DIL, delay RAM, pipeline), plus `es5510_decode_insn()` for field/port introspection |
| `rom.h` | the two loaded V1.15 firmware images (`dp4_rom_t`); interpreter-only |
| `param_desc.h` | ROM-derived `dp4_param_step_t` / `dp4_param_desc_t` descriptors; interpreter-only |
| `program.c/.h` | firmware loader: OS descriptor table, record image, GPR block, special registers, serial-port discovery, factory block, preset lookup |
| `paramvm.c/.h` | V1.15 parameter bytecode VM: 34-byte block -> ordered ES5510 writes (all 60 opcodes, 0x01..0x3C) |
| `engine.c/.h` | one ES5510 + record image + port map; init, apply writes, render |
| `frontend.c/.h` | interpreter CLI: `--help`, program resolution, `--list`/`--list-presets`, preset state, `--set`/`--raw-values`/`--list-params`/`--list-steps`, `--in`/`--tail`/`--rate`/`--out` |
| `program_catalog.c/.h` | generated all-slot names/slugs/parameter tables for `dp4_render`, including display units, stepped label tables and defaults (derived data; regenerate, do not hand-edit) |
| `dp4_render.c` | thin `main()` over `dp4_frontend_run` with the catalog defaults |

Shared with `dp4/lib/`:

| file | role |
|---|---|
| `common/dp4_types.h` | neutral block length, register-write and parameter-kind types used by both trees |
| `common/wav.c/.h` | 16-bit stereo WAV writer and streaming 16-bit PCM mono/stereo reader (`dp4_wav_reader_*`) |
| `common/resample.c/.h` | streaming Blackman-windowed sinc (48 taps, cutoff at min(in,out), DC-normalised): host WAV rate <-> hardware 35.7 kHz (model rate 35.5 kHz) |

## Build

`dp4/Makefile` is authoritative; `dp4/c/Makefile` only forwards to it.  Build
outputs stay in `dp4/c/`.

```sh
make -C dp4 ref
dp4/c/dp4_render --list
dp4/c/dp4_render --program "Hall Reverb" --state preset --seconds 6 out.wav
dp4/c/dp4_render --program 5 --state preset --preset factory --seconds 6 out.wav
dp4/c/dp4_render --program 1 --state record --seconds 6 out_record.wav
dp4/c/dp4_render --program 1 --list-params
dp4/c/dp4_render --program 55 --list-steps "LowPass Fc"
dp4/c/dp4_render --program 1 --in in.wav --tail 2.5 --out out.wav
```

`--list-steps NAME` prints the same index/value/label/raw rows as
`dp4_native_render` (the label is the full display text, including any template
suffix such as `Inf:1`), and `--set` accepts a step label or `Inf:1` as well as
a numeric display value; `NAME=raw:N` stays exact.

The loader finds `DP4_V115_ucode.bin` and `DP4_V115_os.bin` through
`--rom-dir`, `DP4_ROM_DIR`, or the current directory and its parents.
`program_catalog.{c,h}` is derived from the firmware by the catalog step;
rebuild it rather than editing it.

## WAV input

WAV options belong to `frontend.c`, so `dp4_render` accepts `--in`, `--out`,
`--tail` and `--rate` alongside the synthetic sources.

- `--in FILE` accepts 16-bit PCM mono or stereo: `WAVE_FORMAT_PCM`, or
  `WAVE_FORMAT_EXTENSIBLE` with a PCM subformat.  8/24/32-bit, float,
  multichannel and streaming/RF64 files are rejected.
- The output rate always equals the input WAV rate; `--rate` is rejected with
  `--in`.  `--rate HZ` is valid for synthetic `imp`/`dc`/`random` renders and
  is range-checked; a bare `--rate` is not an error.
- `--in` cannot be combined with `--source`, `--samples` or `--seconds`.
  An output path (`--out FILE` or positional) is required with `--in`, even
  though synthetic renders have a default WAV name (`dp4_render.wav`).
- `--tail SECONDS` (default 0) adds wet tail: output frames = input frames +
  `round(tail * input_rate)`.  Output is 16-bit stereo, wet only.
- The engine model rate is 35.5 kHz, the firmware conversion constant; the
  physical DP/4 clock measures ~35.7 kHz.  `resample.c` targets the hardware
  rate 35.7 kHz for input and converts wet output back to the input rate; the
  wet signal is quantised to 16 bits before the output resampler.  The 35.7 kHz
  hardware-rate path is an exact bypass and remains byte-identical.

## Invariants

- The record is the source of truth for instructions, load-time GPRs,
  `MEMSIZ`/`DLENGTH` and ports.  Preset expansion never invents a port or a
  special register the record does not use.
- `SIGREG = 0x400000` (Q23, `mulshift = 1`) is supplied by the OS unless the
  record writes `SIGREG` itself.
- `state=record` applies only the record's load-time block; `state=preset`
  applies the selected block's VM writes afterwards.
- Program load also preloads the OS external-RAM lookup table.  The V1.15
  loader (`0x88C2` -> `0xC938`/`0xC9DA`) follows `descriptor+0x0A` into ucode
  bank 8 and streams `u16 length; u16 dest; BE u16 words` into ESP DRAM from
  `dest` upward.  `program.c` decodes it, `engine.c` writes it in
  `dp4_engine_init()`, and the extractor emits the same blobs to
  `dp4/out/tables/`.  Eleven programs use it (13, 17, 19, 20, 27, 36, 41, 42,
  45, 50, 58); a zero pointer means no preload.
- Mix and Volume are external to the DSP program and are not modelled.
- The interpreter is the bit-exact machine model.  Native output must match it
  exactly; there is no tolerance in the native gate.
- Skip/CCR/CMR follows spec §3.3.3: the condition written by instruction N-1
  is active for the conditional execution of instruction N.  The core retires
  ALU N-1 (including CCR/CMR) before testing N's skip, while multiplier N
  still fetches before that retire (the spec's one-step ALU→multiplier rule).

## Current coverage

- `--state record` works for every one of the 62 program slots: the loader is
  generic and has been compared against the extractor for all of them.
- `dp4_render` resolves numeric IDs, canonical names, slugs and normalised
  spellings for all 62 slots through generated `program_catalog.{c,h}`;
  ambiguity fails.  `--list` prints `ID`/`Name`/`Slug`/`Status` with status
  `interpreter`.
- `--state preset` is verified against `dp4/tools/inspect/vm.py` for **all 62
  program slots**: `paramvm.c` implements all 60 valid opcodes (`0x01..0x3C`),
  and `dp4/tools/verify/paramvm.py --full-sweep` compares exact ordered (GPR,
  value) lists for an all-zero block plus every matching ROM preset block.
  Unknown opcodes and native tail targets still fail loudly.  `dp4_reg_write_t`
  has no target-ESP field, so high opcode bits and opcode `0x2D`'s second ESP1
  write are emitted as duplicate register writes.
- Ports are normally `SER0..SER3`.  Records with no SER fields but with
  `r80..r83` references use the GPR mailbox convention (`r80`/`r81` inputs,
  `r82`/`r83` outputs); `engine.c` routes both through the register accessors
  with the correct 16-bit/Q23 scaling.  Program 25 is deliberately excluded
  because its `r82`/`r83` are intermediates.
- The SER ports are the inter-unit chain, not the unit output.  When a record
  writes SER from `MACH`/`MACL` instead of copying the mailbox (pitch records
  26/37/48), the unit output is still `r82`/`r83`; the loader selects those
  as `out_l`/`out_r`.  See `dp4/research/HARDWARE_NOTES.md`.

## Gates

- `make -C dp4 check-hall` / `check-lp` / `check-lr` / `check-chorus` /
  `check-dd` run `dp4/tools/verify/program_gate.sh N` for programs 1, 5, 2, 21
  and 10.  The gate compares native output against the interpreter, checks
  manual parameter names and factory GPR expectations.
- `make -C dp4 check-native` compares `dp4_native_render` with `dp4_render`
  byte-for-byte (WAV and `--dump-gprs`) for all 44 available programs and runs
  `engine_bench --mode compare` over outputs and every held GPR.
- `make -C dp4 check-wav` checks WAV input/resample parity, native vs
  interpreter.
- `make -C dp4 check-lib-api` exercises the public native library against
  `dp4_render`; `make -C dp4 check-separation` proves `lib/` has no ROM or
  interpreter dependency.
- `dp4/tools/verify/paramvm.py` verifies the preset bytecode against
  `dp4/tools/inspect/vm.py`; `--full-sweep` covers all 62 slots.
- `make -C dp4 check-all` is the aggregate.
