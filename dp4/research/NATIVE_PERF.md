# Native engine performance

Current-state notes for the generated native DP/4 engines (`dp4/algorithms/*/native.{c,h}`).
The native engines are produced by the flow compiler (`dp4/tools/compile/native.py`) and
validated bit-exactly against the ES5510 interpreter (`dp4/ref`).

## Validation corpus

All 44 generated programs are covered (every OS slot except the
excluded/unsupported 0, 18, 29-37, 43, 44, 49, 51, 52 and 60, 61).  The
registry still enumerates all 62 ROM slots; unsupported slots remain
`unavailable`.

The bit-exact interpreter-vs-native gate covers all 44 available programs:
the original core corpus (1, 2, 3, 5, 10, 12, 16, 21) runs the full
96,000-sample WAV/GPR/engine-register comparison, and the remaining programs run
a shorter exact pass.  Programs 42 (Ducker Gate), 56 (Ring Modulator), 57
(Octave Divider) and 58 (Keyed Expander) have no V1.15 algorithm-table entry,
so only `--state record` is defined; both front ends reject `--state preset`
for them.  Programs 12 (Parametric EQ) and 16 (Rotating Spkr) additionally have
exhaustive live-parameter adapter checks through `make -C dp4 check-adapter`.

## How the native engines are built

`flow/` compiles a ROM record into straight-line C:

1. `flow/trace.py` walks one sample symbolically once.  RAM issue/read timing,
   the DOL FIFO, MAC/ALU retire order and `END` are resolved there, so emitted
   operands are bound to the nodes that actually feed them.
2. `flow/graph.py` folds constants, shares common sub-expressions and keeps
   only nodes that can reach a RAM write, an audio output, or state carried to
   the next sample (liveness fixpoint over carried GPRs and the MAC
   accumulator).  NOPs, dead MAC results, dead flags and the FIFO do not become
   emitted work.
3. `flow/emit.py` renders the live nodes as C: single-use expressions are
   inlined, delay RAM accesses keep their order, and each program emits only
   the helpers it uses.

The flow compiler is the native code-generation path used by this repository;
record loading lives in the compiler's decode/IR modules.

## Engine-only performance (measured)

Measured on this host on 2026-12-23 with `dp4/c/engine_bench` (engine only, no
WAV/frontend).  Numbers are best-of-repeat wall-clock for 2,000,000 samples,
`--state preset --source random`.

| item | value |
|---|---|
| CPU | Intel Xeon E3-1270 v2 @ 3.50 GHz |
| OS | Linux x86_64 |
| compiler | gcc 15.2.0, `-O2 -std=c11 -Wall -Wextra -Wno-unused-parameter -fno-math-errno` |
| harness | `dp4/c/engine_bench` (`--mode time`) |

| program | interpreter ns/sample | native ns/sample | checksum (interp/native) |
|---|---:|---:|---|
| 1 Hall Reverb | 2577 | 178 | identical |
| 2 Large Room | 2506 | 170 | identical |
| 5 Gated Reverb | 2319 | 178 | identical |
| 10 Dual Delay | 2354 | 27 | identical |
| 12 Parametric EQ | 2907 | 91 | identical |
| 21 8-Voice Chorus | 2885 | 173 | identical |

These are representative engine-only measurements, not a full 44-program timing
sweep.  The exactness gate, not the timing numbers, is the correctness signal.

## Engine versus CLI

`dp4_native_render` includes the shared frontend (input conversion/synthetic
source, record load, preset expansion, WAV writing).  On the same host/method
(2,000,000 samples, WAV to `/tmp`, best of 4 runs):

| program | engine-only native | `dp4_native_render` CLI | `dp4_render` interpreter CLI |
|---|---:|---:|---:|
| 1 Hall Reverb | ~178 ns | ~226 ns | ~3470 ns (2M-sample run) |
| 10 Dual Delay | ~27 ns | ~69 ns | ~3040 ns (2M-sample run) |
| 21 8-Voice Chorus | ~173 ns | ~224 ns | (not re-measured here) |

The CLI adds frontend/I/O cost on top of the DSP engine.  For small programs the
frontend dominates, so CLI time is not a proxy for engine cost.

## Generated-code shape (examples)

Representative generated engines (from current `native.c`/`native.h`):

| program | `native.c` lines | per-sample function statements (approx.) | state fields in header |
|---|---:|---:|---:|
| 1 Hall Reverb | 897 | 366 | 115 |
| 10 Dual Delay | 261 | 70 | 27 |

The per-sample function contains only live signal-flow work.  For Hall Reverb
that includes 64 delay RAM accesses (40 reads, 24 writes), 73 48-bit
multiplies, 42 `MACH` extractions and 107 held GPRs reported by the compare
harness.  For Dual Delay it includes 4 delay RAM accesses, 16 multiplies and 9
`MACH` extractions (19 held GPRs reported by the compare harness).

## Exactness evidence

All comparisons are bit-exact against `dp4_render` (the interpreter is the
reference).  No tolerance is used.

* WAV `cmp`: all 44 available programs x {preset, record} (record only for
  42/56/57/58) x {imp, dc, random}; the original core corpus uses 96,000
  samples and the extended corpus a shorter exact run.  Every comparison is
  byte-identical (`dp4_native_render` vs `dp4_render`).
* `engine_bench --mode compare`: float outputs are compared with `memcmp` sample
  by sample and the first mismatch is reported with both values.  Every register
  the native engine holds is compared with the interpreter's GPR array: after
  `init` + `apply` (before sample 0) and after every sample.  A mismatch prints
  `GPR MISMATCH <parameter|state> sample=N gpr=XX interp=... native=...`.
* `--dump-gprs` remains the loader-level check (record and preset writes); it is
  engine independent.

`dp4/tools/verify/native_compiler_gate.sh` (`make -C dp4 check-native`) runs the
gate.

## Exactness limits / risks

* The corpus exercises MAC/MACL accumulation and overflow latching, MAC register
  writes (`macwr`/`maclwr`), conditional skips/CMR, table RAM A/B, dynamic
  DBASE/ABASE/BBASE, the symbolic DOL FIFO, and both serial and mailbox host
  ports.  ALU flag helpers are compared against `es5510.c` and emitted engines
  are gated bit-exactly.
* Programs 42/56/57/58 have no V1.15 algorithm-table entry, so only
  `--state record` is meaningful; preset expansion is refused by both front
  ends.  Their native engines carry the ROM preset block when one exists and a
  zero block otherwise.
* The generated code relies on 65536-word delay RAM with `DLENGTH=0xFFFFFF`
  (`ram_addr` mirrors the lap-65537 wrap); other geometries use a generic wrap
  path that is not covered by the current corpus.
* Refused rather than approximated: a RAM write issued in the last two slots,
  any live RAM read that crosses the sample boundary through pipeline state, and
  writes to machine registers that the flow backend does not model (`MEMSIZ`,
  `DLENGTH`, ...).
* The held-GPR check is mutation-tested: flipping one LSB in a parameter write
  or in a carried-state store is reported immediately (`GPR MISMATCH parameter
  ...` / `GPR MISMATCH state ...`).

## Reproduce

```sh
python3 dp4/tools/compile/native.py --emit-validation   # regenerate all 44 engines + registry
make -C dp4 bench cli ref

# engine-only timing (examples)
./dp4/c/engine_bench --rom-dir /path/to/roms --program 1 --mode time --samples 2000000 --repeat 7 --engine both --state preset --source random
./dp4/c/engine_bench --rom-dir /path/to/roms --program 10 --mode time --samples 2000000 --repeat 7 --engine both --state preset --source random

# engine compare (examples)
./dp4/c/engine_bench --rom-dir /path/to/roms --program 1 --mode compare --state preset --source random --samples 200000
./dp4/c/engine_bench --rom-dir /path/to/roms --program 10 --mode compare --state preset --source random --samples 200000

# full gate
make -C dp4 check-native
```
