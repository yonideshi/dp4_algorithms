# Native engine performance: signal-flow backend

Validation corpus: **all 44 generated programs** (every OS slot except the
excluded/unsupported 0, 18, 29-37, 43, 44, 49, 51, 52 and 60, 61).  The
performance tables below were measured on 01/10 (and CLI timing on 21);
everything here was measured in one session on one machine; older numbers from
other machines (140 / 166 / 186 / 160 ns, and the `dual_delay` README figures)
are not comparable and are not mixed in.

| item | value |
|---|---|
| CPU | 11th Gen Intel Core i5-1145G7 @ 2.60 GHz (Windows 11) |
| compiler | gcc 12.1.0 (MSYS2 ucrt64), `-std=c11 -fno-math-errno` |
| timing | best of 7 runs of 2,000,000 samples, `random` source, factory preset |
| harness | `dp4/c/bench/engine_bench.c` (engine only) and the real CLIs (`dp4/lib/cli`, `dp4/ref`) |

## What changed

The first native compiler emitted a cycle-level model of the ES5510: per slot it
copied pipeline latches, evaluated every ALU opcode (including NOPs), updated
the CCR flags and the DOL FIFO, and stored all of that machine state back to a
struct. `flow/` replaces it:

1. `flow/trace.py` walks **one sample symbolically once**. RAM issue/read
   timing, the DOL FIFO, MAC/ALU retire order and `END` are resolved here, and
   only here, so every operand is bound to the node that really feeds it. The
   emitted C contains none of that machinery.
2. `flow/graph.py` folds constants, shares common sub-expressions and records
   which nodes can reach a RAM write, an audio output, or state that must
   survive to the next sample (liveness fixpoint over the carried GPRs and the
   MAC accumulator). NOPs, `PASS` to the zero register, dead MAC results, dead
   flags and the FIFO simply have no node.
3. `flow/emit.py` renders the live nodes as straight-line C: single-use
   expressions are inlined, delay RAM accesses keep their order, and each
   program has only the helpers it uses (Hall and Dual Delay use only
   `mach`, `macwr`, `ram_addr`, host I/O; no ALU helper at all).

`flow/` is self-contained; the old derivation driver is gone, and record
loading lives in the compiler's decode/IR modules.

The bit-exact interpreter-vs-native gate covers all 44 available programs:
the original core corpus (1/2/3/5/10/12/16/21) runs the full 96,000-sample
WAV/GPR/engine-register comparison, and the remaining programs run a shorter
exact pass.  Programs 42 (Ducker Gate), 56 (Ring Modulator), 57 (Octave
Divider) and 58 (Keyed Expander) have no V1.15 algorithm-table entry, so only
`--state record` is defined; both front ends reject `--state preset` for them.
Programs 12 (Parametric EQ) and 16 (Rotating Spkr) additionally have exhaustive
live-parameter adapter checks through `make -C dp4 check-adapter`.  The registry still
enumerates all 62 ROM slots; the other slots stay `unavailable`.

## Size

| engine | before | now |
|---|---:|---:|
| Hall `native.c` lines | 3,500 | 645 (of which 315 per-sample statements) |
| Dual Delay `native.c` lines | 3,372 | 180 (50 per-sample statements; was 2,905) |
| Hall per-sample function, x86-64 instructions (`-O2`) | 3,843 | 2,290 |
| Dual Delay per-sample function, instructions (`-O2`) | 800 | 310 |
| Hall / Dual Delay state struct fields | 205 / 205 | 109 / 21 |

Hall's per-sample work is real, not scaffolding: 64 delay RAM accesses (40
reads, 24 writes, each with an address computation), 73 48-bit multiplies, 42
`MACH` extractions and 107 coefficient/offset GPR loads from the state struct.
Dual Delay needs only 4 RAM accesses, 16 multiplies and 9 `MACH` extractions
(the record is 86 slots, but only slots 0-26 are active).

## Engine-only ns/sample (`engine_bench --mode time`)

Flow engines versus the pre-flow engines (built from git `HEAD` of
`dp4/algorithms/*/native.c` into `dp4/c/build/old/`), and the ES5510
interpreter:

| engine | flags | Hall (1) | Dual Delay (10) |
|---|---|---:|---:|
| interpreter `dp4_render` | `-O2` | 1687 | 1571 |
| pre-flow native | `-O2` | 182.0 | 25.9 |
| pre-flow native | `-O3` | 175.3 | 25.4 |
| pre-flow native | `-O2 -march=native` | 184.1 | 29.5 |
| pre-flow native | `-O3 -march=native` | 181.6 | 27.0 |
| **flow native** | `-O2` | **110.9** | **14.9** |
| flow native | `-O3` | 114.5 | 15.6 |
| flow native | `-O2 -march=native` | 122.6 | 15.1 |
| flow native | `-O3 -march=native` | 118.5 | 14.7 |

`-O2` is the right setting: `-O3` and `-march=native` do not help (the code is
scalar 64-bit integer MAC chains with data-dependent RAM addresses; nothing
vectorizes). Result: Hall **~1.6x** faster than before, Dual Delay **~1.7x**;
both well under the 200 ns/sample target (Hall ~111 ns, Dual Delay ~15 ns).
The earlier Hall "~274 ns" and Dual Delay "~123 ns" figures were the CLI, not the
engine (next section).

## Engine versus CLI

`dp4_native_render` pays for the shared frontend on every sample (float/16-bit
conversion, synthetic source, WAV writer with byte-wise `fputc`, ROM and preset
load). Same session, same method (2,000,000 samples, WAV to a temp file, best of
4 wall-clock runs):

| | Hall (1) | Dual Delay (10) |
|---|---:|---:|
| engine only, flow (`engine_bench`) | ~101-111 | ~14-15 |
| `dp4_native_render`, flow | 240.6 | 125.1 |
| `dp4_native_render`, pre-flow | 297.5 | 141.0 |
| `dp4_render` (interpreter, one run) | 1949 | 1690 |

About 110-140 ns/sample of the CLI figure is frontend, not DSP. The frontend
was deliberately not changed in this work (it is measured only). For Dual Delay
the frontend is ~90 % of the CLI cost, so a faster native engine is no longer
visible there; a block-oriented API or a buffered WAV writer would be the next
lever, not further engine work.

## Comparison with the other generated engines

Whole-CLI numbers (frontend included), re-measured in the same session
(2,000,000 samples, best of 4 interleaved runs; this is a separate run, so the
flow/pre-flow rows differ slightly from the previous table):

| binary | Hall (1) | Dual Delay (10) |
|---|---:|---:|
| `dp4_native_render` (flow) | 251.3 | 128.5 |
| `dp4_native_render` (pre-flow) | 308.8 | 146.9 |

The pre-flow rows are historical measurements of an earlier native emission;
they are kept for scale only.  The separate float derivation path was removed
in M1, so there is no non-exact engine to compare against today.

## Exactness evidence

All comparisons are bit-exact against `dp4_render` (the interpreter is the truth).
No tolerance anywhere.

* WAV `cmp`: all 44 available programs x {preset, record} (record only for
  42/56/57/58) x {imp, dc, random}; the original core corpus uses 96,000
  samples and the extended corpus a shorter exact run.  Every comparison is
  byte-identical (`dp4_native_render` vs `dp4_render`).
* `engine_bench --mode compare`: the same matrix. Float outputs are compared
  with `memcmp` sample by sample and the first mismatch is reported with both
  values. In addition, every register the native engine holds (**107** GPRs for
  Hall, **19** for Dual Delay, and so on) is compared with the interpreter's
  GPR array: the parameters right after `init` + `apply` and before sample 0,
  and the carried state after **every** sample. A mismatch prints
  `GPR MISMATCH <parameter|state> sample=N gpr=XX interp=... native=...`.
* `--dump-gprs` remains the loader-level check (record and preset writes); it is
  engine independent.

`dp4/tools/verify/native_compiler_gate.sh` (`make -C dp4 check-native`) runs all of the above.

## Exactness risks

* The corpus now exercises MAC/MACL accumulation and overflow latching, MAC
  register writes (`macwr`/`maclwr`), conditional skips/CMR, table RAM A/B,
  dynamic DBASE/ABASE/BBASE, the symbolic DOL FIFO, and both serial and mailbox
  host ports.  The ALU flag helpers are compared against `es5510.c` and the
  emitted engines are gated bit-exactly.
* Programs 42/56/57/58 have no V1.15 algorithm-table entry, so only
  `--state record` is meaningful; preset expansion is refused by both front
  ends.  Their native engines carry the ROM preset block when one exists and a
  zero block otherwise.
* The generated code relies on 65536-word delay RAM with `DLENGTH=0xFFFFFF`
  (`ram_addr` mirrors the lap-65537 wrap); other geometries use a generic wrap
  path that is untested.
* Refused rather than approximated: a RAM write issued in the last two slots,
  any live RAM read that crosses the sample boundary through pipeline state,
  and writes to machine registers that the flow backend does not model
  (`MEMSIZ`, `DLENGTH`, ...).
* `-O3`/`-march=native` builds were only timed, not compared; the exactness gate
  was run on `-O2`.
* The held-GPR check was mutation-tested: flipping one LSB in a parameter write
  or in a carried-state store is reported immediately
  (`GPR MISMATCH parameter ...` / `GPR MISMATCH state ...`).

## Reproduce

`make` is `C:\msys64\usr\bin\make.exe` (GNU Make 4.3) with the ucrt64 gcc on
`PATH`. `make -C dp4 check-native` was run on this host and passes.

```sh
python3 dp4/tools/compile/native.py --emit-validation   # regenerate all 44 engines + registry
make -C dp4 bench cli ref
dp4/c/engine_bench --program 1 --mode compare --state preset --source random --samples 200000
dp4/c/engine_bench --program 2 --mode compare --state preset --source random --samples 200000
dp4/c/engine_bench --program 3 --mode compare --state preset --source random --samples 200000
dp4/c/engine_bench --program 5 --mode compare --state preset --source random --samples 200000
dp4/c/engine_bench --program 21 --mode compare --state preset --source random --samples 200000
dp4/c/engine_bench --program 1 --mode time --samples 2000000 --repeat 7 --engine both
dp4/c/engine_bench --program 21 --mode time --samples 2000000 --repeat 7 --engine both
make -C dp4 check-native
# Windows: powershell -File dp4/c/build/run_engine_bench.ps1
```

The `-O2/-O3/-march=native` matrix and the ad hoc build helpers were driven
through PowerShell scripts in `dp4/c/build/` (untracked scratch outputs, not part
of the tree).
