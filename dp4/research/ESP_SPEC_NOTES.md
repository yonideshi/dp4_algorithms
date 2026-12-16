# ES5510/DP/4 hardware notes (current state)

Current-state notes on ES5510 (ESP1) behavior and the DP/4 host mapping used by
this project. The ES5510 device model and observed DP/4 behavior define the interpreter and native engines.

## ES5510 (ESP1) semantics

| topic | fact |
|---|---|
| instruction | 48-bit, 3-stage ALU / MAC / RAM pipeline |
| GPRs | 192 general-purpose registers, `0x00-0xBF`; `0xC0-0xFF` are special registers |
| delay offset | the GPR paired with the current instruction supplies its external-RAM offset (`gpr[pc]`) |
| delay address | `ASUM = OFFSET + DBASE`; if `ASUM <= DLENGTH` use it, else `(ASUM - DLENGTH) mod DLENGTH`; then mask by `MEMSIZ` |
| table mode | `OFFSET + ABASE/BBASE`, no boundary check |
| I/O mode | the offset is an absolute address |
| DBASE | decremented by `memincrement` at each END; wraps to `DLENGTH` |
| DOL FIFO | two words; writing an empty FIFO to RAM writes the last word written to the DOL; overstuffing keeps the two most recent |
| END/halt | resets the FIFO pointers; DOL/RAM writes cannot span samples |
| serial/DIL/DOL | 16-bit, left-justified |
| coefficients | Q23; `SIGREG` `F9` bit 22 selects product shift 1 vs 2 (`mulshift`) |
| skip | the skip mask is tested against the CCR/CMR after the previous ALU result retires; a condition set by instruction N-1 is active for instruction N. `MOV`/`END` do not change CCR. |
| MAC accumulator | stores the product/accumulation with two guard bits above the 48-bit `MACH:MACL` field; intermediate sums are unsaturated |
| MAC output | an overflowed accumulator substitutes a saturated value when output on the Z bus (multiplier destination C register/DOL) or read by the ALU as `MACH`/`MACL` |
| ALU subtract | `SUB`/`SUBU`/`CMP`/`DIFF` compute 25-bit `A + ~B + 1`, derive overflow from the original operand signs (including `B = -2^23`), and `SUB` saturates to `0x7fffff`/`0x800000` |
| power-up | `MEMSIZ=0x0000FF`, `DLENGTH=0xFFFFFF`, product shift 1, serial I/O cleared |

The DP/4 record does not set `SIGREG`; the OS sets `F9` bit 22 (`mulshift = 1`),
so Hall coefficients are Q23.

### DP/4 unit I/O vs the serial chain

The unit's host audio ports are the GPR mailbox: `r80`/`r81` are input samples
and `r82`/`r83` are output samples. `SER0..SER3` are the inter-unit chain; in a
serial config the next unit receives the previous unit's SER value as its input.
Most records make the two equivalent by copying `r82`/`r83` to SER at the end of
the sample.

Pitch-shift records 26/37/48 do not copy the mailbox. They write the
accumulator instead — `(voice + input)/sqrt(2)` — to SER2L/SER3R as the chain
signal, while `r82`/`r83` keep the panned voice mix. The loader therefore
selects SER ports normally but takes `r82`/`r83` as the unit output when a
record writes SER from `MACH`/`MACL` and references the mailbox. Reading the SER
value as the output leaks the direct input.

## DP/4 main board

| topic | fact |
|---|---|
| CPU | HD63B03-class 6803 (service manual: "6803 (U52)") |
| OS image mapping | 32 KiB OS image mapped at CPU `0x8000-0xFFFF`, file offset = CPU - `0x8000`; reset vector `0x84E4` |
| internal RAM | `0x0000-0x00FF` |
| bank latch | `0x0600`; low nibble = ucode ROM bank, high bits = ESP select |
| ucode window | `0x2000-0x3FFF`, 8 KiB banked |
| external RAM | `0x4000-0x7FFF` (unit blocks `0x510D + 0x3C*k`) |
| ESP windows | `0x0800` (ESP0), `0x0A00` (ESP1), `0x0C00` (ESP2), `0x0E00` (ESP3) |
| time base | OS delay conversion `(142*ms)>>2` = 35.5 addresses/ms; hardware-measured internal clock is ~35.72 kHz (see `HARDWARE_CLOCK.md`) |

### ESP host window layout (relative to an ESP base)

| offset | meaning |
|---|---|
| `+0x00..0x02` | 24-bit data latch (GPR value / instruction operand) |
| `+0x03..0x08` | 48-bit instruction latch |
| `+0x12` | status; bit `0x04` = ready/busy |
| `+0x14`, `+0x16` | status / queue counter |
| `+0x1F` | per-ESP control shadow |
| `+0x80..0x8F` | 16 instruction-issue slots |
| `+0xA0..0xAF` | 16 GPR-write slots (write the GPR index here) |
| `+0xC0..0xCF` | 16 special-register slots |
| `+0xE0..0xEF` | 16 nine-byte block slots |

A GPR write is: put the 24-bit value in `+0/1/2`, then write the GPR index to
`+0xA0+slot`. The OS verifies by reading the latch back and retries.

## Model notes

- Delay addresses wrap by the ES5510 `ASUM`/`DLENGTH` rule, not by `DLENGTH + memincrement`.
- An empty-DOL RAM write uses the last word written to the DOL.
- The C core and generated native engines follow the ES5510 model and observed DP/4 behavior; keep behavior aligned to that model.
