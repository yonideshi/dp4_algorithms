# DP/4 engine behavior notes (current state)

Current-state behavior notes that complement `ESP_SPEC_NOTES.md` and
`OS_PARAMETER_VM.md`.

## Program mapping and loading

- Program-to-record mapping is resolved through the OS descriptor table (62
  slots). The descriptor supplies the parameter table pointer, ucode pointer and
  bank; the record offset is `bank * 0x2000 + (ucode_ptr - 0x2000)`.
- Record load order follows the record segments as parsed: instruction writes,
  then GPR/special-register writes. `SIGREG = 0x400000` (`mulshift = 1`, Q23) is
  supplied by the OS context unless the record sets it.
- Some programs use a preloaded external-RAM lookup table selected by
  `descriptor+0x0A` (bank-8 table data streamed to ESP DRAM at load time).
  Programs with a zero pointer have no preload.

## Skip/CCR/MAC timing model

- Skip condition evaluation uses the CCR/CMR state after the previous ALU result
  retires (condition set by instruction N-1 is active for instruction N).
- Multiplier N operand fetch happens before ALU N-1 retirement; ALU N operand
  fetch happens after it. `MOV`/`END` do not update CCR.
- MAC results are saturated when read by the ALU as `MACH`/`MACL` or when
  output to a multiplier destination C register/DOL; intermediate accumulator
  sums keep guard-bit behavior as modeled by the ES5510 core.

## Unit I/O

- Host mailbox ports are `r80`/`r81` (input) and `r82`/`r83` (output).
- `SER0..SER3` are inter-unit serial ports. Most records copy mailbox outputs to
  SER; pitch-shift records 26/37/48 write the chain signal to SER from
  `MACH`/`MACL` while keeping the panned voice mix in `r82`/`r83`, so unit
  output selection must prefer the mailbox in that case.

## Parameter application

- Preset state is the record load-time state plus parameter writes produced by
  the parameter VM for the selected 34-byte block.
- A live parameter edit applies only that parameter's script writes.
- Mix/Volume are external to the DSP algorithm model and are not part of the wet
  DSP signal path.
