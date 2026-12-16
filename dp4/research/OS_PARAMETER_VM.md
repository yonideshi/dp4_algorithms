# DP/4 V1.15 OS → ES5510 parameter pipeline

> Current-state note. The decoded expansion is implemented generically in
> `dp4/ref/paramvm.c` and `dp4/lib/src/native_paramvm.c`, executable through
> `dp4/tools/inspect/vm.py`, and verified by `dp4/tools/verify/paramvm.py`.

Current-state notes. All addresses are CPU addresses (OS image mapped at
`0x8000`-`0xFFFF`, file offset = CPU - `0x8000`; ucode window `0x2000`-`0x3FFF`,
file offset = `bank*0x2000 + (addr-0x2000)`).

Tools used (kept in this repo; see `dp4/research/README.md`):

| file | purpose |
|---|---|
| `dp4/tools/disasm/os.py` | OS disassembler; `--bank N` decodes the ucode window |
| `dp4/tools/disasm/xref.py` | byte-pattern / xref search + context disassembly |
| `dp4/tools/inspect/vm.py` | minimal HD6303 emulator that *runs* the OS's parameter VM |
| `dp4/tools/inspect/param_vm.py` | sweeps parameter values through the VM |

**Status: the chain is decoded and executable.** The parameter bytecode is run
by an emulated 6303 and reproduced by the C/native parameter-VM
implementations.

---

## 0. TL;DR

* A preset is a 34-byte *algorithm parameter block* (byte 0 = program slot,
  bytes 1–33 = the parameters).  It is copied into RAM per unit; the block
  base pointer is `unit+0x1E`.
* When a parameter changes (or all parameters are re-applied) the OS runs a
  **bytecode VM**: `0xCBBD` (one parameter) / `0x97B4` (all parameters) →
  dispatch loop at `0xCBE2` → jump table in **ucode bank 9 at `0x319D`** →
  one of ~60 handlers at `0x32xx`–`0x37xx` in bank 9.
* Each handler computes a 24-bit value into `$00E5/$00E6/$00E7` and calls
  `0x3217`, which picks the target ESP from the top 2 bits of the opcode and
  `JMP`s to **`0xC5A9`**, the ES5510 GPR-write primitive.
* `0xC5A9`: write the 24-bit value to `esp+0,+1,+2`, then write the GPR index
  to `esp+0xA0+slot`.  ESPs are memory-mapped at `0x0800/0x0A00/0x0C00/0x0E00`.
* Fields 6–7 of a parameter record are **not** a scratch address: they are a
  pointer to the parameter's **display template in ucode bank 7** (literal
  text, `0x9E <ptr16>` = link to another fragment, `0x9F` = end, bytes >= 0x80
  are display control codes for the value field).
* The bank-8 numeric-table area is not part of the preset GPR expansion path. Bank 8
  supplies per-program external-RAM preload data streamed by `0xC938`/`0xC9DA` into ESP DRAM.

---

## 1. Memory map and the key OS variables

```
0x0000-0x00FF  6303 internal RAM ($E5..$E7 = GPR data latch, $F0/$FC/$FE = ptrs)
0x0600         bank latch: low nibble = ucode ROM bank,
               bits 4-7 = ESP select (0x10 -> ESP0 ... 0x80 -> ESP3)
0x0800         ESP0 host window  (0x0A00 ESP1, 0x0C00 ESP2, 0x0E00 ESP3)
0x2000-0x3FFF  8 KiB banked ROM window (bank selected by $0600)
0x4000-0x7FFF  external RAM (unit blocks, preset scratch)
0x510C         initial stack pointer (LDS #$510C at 0x8611)
0x8000-0xFFFF  OS ROM
```

Unit structures: four 0x3C-byte records, `0x510D + 0x3C*k` (k = 0..3), plus a
fifth "edit context" copy at `0x51FD`.  Field map (all proven from code):

| off | meaning | set by |
|----:|---------|--------|
| `+0x00` | flags (bit 1 = unit active, bit 2, bit 6/7, 0x10/0x90 …) | `0x8D20`, preset code |
| `+0x02` | 16-bit "current algorithm" bytes `$BB:$BA` | `0x8BEC` |
| `+0x04` | 16-bit scratch (`$4836` snapshot) | `0x8BCB` |
| `+0x06` | program slot index (0..61) | `0x8CA1` |
| `+0x07..8` | **descriptor page pointer** (`0xE4DA` for Hall) | `0x8CA1`/`0x8CAD` |
| `+0x09..A` | **parameter-list pointer** (descriptor+4, `0xE4E6`) | `0x8C28` |
| `+0x0B` | parameter count − 1 (`0x1E` = 31 params) | `0x8C30` |
| `+0x0C` | 16-bit algorithm word, copied to `$BA/$BB` | `0x8D12` |
| `+0x0E/+0x0F` | algo bytes | `0x8BC2` |
| `+0x10` | build/param byte (`$4835`) | `0x8BC6` |
| `+0x11` | current parameter index | UI |
| `+0x12/+0x16/+0x1A` | current (modulated) values for destinations r7D/r7C/r7B | `0xC7EC`.. |
| `+0x14/+0x16/+0x18` | Volume/Mix host-side mirror (initialised by 0x17/0x18, then modulated) | `0x33AB`.. |
| `+0x1E..1F` | **34-byte parameter block pointer** | `0x8BE5`,`0x8D7F` |
| `+0x21` | ESP index 0..3 | `0x8A29` |
| `+0x23` | ESP bit mask 1/2/4/8 | `0x8A39` |
| `+0x24..25` | **ESP I/O base** (0x0800/0A00/0C00/0E00) | `0x8A36` |
| `+0x32` | level offset used by the Volume/Mix handler (see §7) | never stored directly |

The four blocks themselves are in RAM at
`0x4838 + {0x11, 0x33, 0x57, 0x79}` = `0x4849, 0x486B, 0x488F, 0x48B1`
(`0x8C78`, `0x8D7C`).  Each block has a shadow copy `0xA3` bytes further up in
RAM (the block-copy routine at `0x834D` writes every byte twice when `$91` =
`0xA3`).

### Descriptor lookup (confirmed)

```
8CA1  C1 3E     CMPB #$3E          ; program slot >= 62 -> slot 0
8CA3  25 01     BCS  $8CA6
8CA5  5F        CLRB
8CA6  E7 06     STAB $06,X         ; struct+6  = program slot
8CA8  8D 03     BSR  $8CAD
8CAA  ED 07     STD  $07,X         ; struct+7  = descriptor pointer
8CAC  39        RTS
8CAD  3C        PSHX
8CAE  CE CE CB  LDX  #$CECB        ; 62 x u16 descriptor table
8CB1  C1 3E     CMPB #$3E
8CB3  24 02     BCC  $8CB7
8CB5  3A        ABX
8CB6  3A        ABX
8CB7  EC 00     LDD  $00,X
8CB9  38        PULX
8CBA  39        RTS
```

### Algorithm selection (fills the unit from the descriptor)

```
8BB9  A6 ..     ; X = unit struct; $BA/$BB = algo index
8BC2  A7 0F     STAA $0F,X         ; unit+0x0F
8BC6  F6 48 35  LDAB $4835
8BC9  E7 10     STAB $10,X
8BCB  FC 48 36  LDD  $4836         ; RAM copy of the selected 0x33-byte
8BCE  ED 04     STD  $04,X         ;   algorithm-table entry
8BD0..8BE5     ; -> $5071 = entry+0x11, unit+0x1E = block ptr
8BF0  C6 A3     LDAB #$A3          ; also write the shadow block
8BF2  D7 91     STAB $91
8BF4  FC 50 71  LDD  $5071
8BF7  C3 00 22  ADDD #$0022        ; end = src+34
8BFA  DD 8F     STD  $8F
8BFE  FE 50 71  LDX  $5071
8C01  BD 83 4D  JSR  $834D         ; 34-byte block copy
...
8C19  EE 1E     LDX  $1E,X         ; block
8C1C  E6 00     LDAB $00,X         ; block[0] = program slot
8C1F  BD 8C A1  JSR  $8CA1         ; unit+6 = slot, unit+7 = descriptor
8C23  EE 07     LDX  $07,X         ; descriptor
8C25  EC 04     LDD  $04,X         ; descriptor+4  = parameter list
8C28  ED 09     STD  $09,X         ; unit+9
8C2B  EE 07     LDX  $07,X
8C2D  A6 06     LDAA $06,X         ; descriptor+6  = count-1
8C30  A7 0B     STAA $0B,X         ; unit+0x0B
```

So `unit+9` really is the descriptor's parameter list (`0xE4E6` for Hall) and
`unit+0x0B` is `0x1E` (31 parameters).  The 34-byte block is initialised from
the **algorithm table payload** (ucode `0x0000 + 51*algo`: `0x33`, 16-byte
name, then `payload[0]` = program slot and `payload[1..33]` = block bytes
1..33).  For Hall that payload is byte-identical to the factory preset block.

---

## 2. Parameter record format (corrected)

```
off  size  meaning
0    1     flags/visibility  (bit 0x40 = hidden/derived entry, bit 0x80 = group)
1    1     type code  (11 codes in V1.15; catalogued in §2.1)
2    2     for 0x04/0x11/0x15: OS pointer to a 4-byte descriptor
          (u16 table_ptr, u8 field_size, u8 max_index);
          for 0x49: signed endpoints, also the OS display jump address 0xA618;
          otherwise min:max (BE byte pair, signed for 0x01/0x03, BE u16 max
          for 0x06/0x12)
4    2     offset of the value inside the 34-byte parameter block
          (1 byte for every type except the 2-byte BE16 types 0x06/0x12;
           NOT a block offset for 0x49 — see §2.1)
6    2     pointer to the parameter's LABEL STRING in ucode bank 7
8    ...   bytecode program for the VM (not necessarily NUL-terminated -
          the last handler's operand count decides where it ends)
```

**Correction to earlier work:** field 6–7 was believed to be a "scratch
address".  It is a *display-template pointer*.  `0xA84C` does
`LDX 6,X; JSR $B390`, and `0xB390`/`0xB399`/`0xB3C1` select **bank 7** and
stream a string chain: `0x9E <u16 ptr>` = "append the fragment at ptr", any
other byte = a literal/control char, `0x9F` = end.  Example: Hall Decay's
record `0xE524` has field6 = `0x34EB`; bank 7 at `0x34EB` is
`9E 34D7 | 9E 35C1 | 9F`, where `0x34D7` -> `9E 34D2` -> "Hall" and `0x35C1`
is `"  Decay      sec" 87 17 9F`.  (Record 1, the algorithm selector, points
at RAM `0x4EFC` because the algorithm name is formatted at run time.)

Example, Hall Decay (`0xE524`):

```
00 15 E624 0001 34EB | 10 6E 5B 12 0C 40 6F 70
 |  |   |    |    |     |
 |  |   |    |    |     +-- bytecode: op 0x10 (r6E,r5B), op 0x12 clamp[0C,40]
 |  |   |    |    |         (r6F,r70)
 |  |   |    |    +-------- label "Decay" in bank 7
 |  |   |    +------------- block[1] = Decay
 |  |   +------------------ table descriptor 0xE624 (ptr 0x290D, 4, 127)
 |  +---------------------- type 0x15 = Table
 +------------------------- flags
```

---

### 2.1 Type-code catalog (all 11 codes in V1.15 records)

A sweep of all 62 descriptor lists (1,236 records) finds exactly these 11
type codes.  The display dispatcher at `0xA881` reads byte 1 and masks off the
visibility bit (`ANDA #$BF`) before decoding; BE16 means a big-endian u16 in
fields 2–3, and "min:max" means two raw bytes (signed for `0x01`/`0x03`).

| code | name | fields 2–3 | block field | panel value / OS display path |
|---|---|---|---|---|
| `0x00` | PositiveInt | `min:max`, e.g. `00 63` (0..99) | 1 byte | plain decimal 0..99; `0xAAA1` → `0xABC2` |
| `0x01` | SignedByte | signed `min:max`, e.g. `D0 30` (−48..48) | 1 byte | signed two's-complement decimal; `0xAAC7` → `0xAC0C` |
| `0x02` | PositiveFrac | `min:max`, internal 0..127 (e.g. `00 7F`) | 1 byte | clamp to `0x7F`, then 0..127 → panel 0..99 via the `0xCE05` curve (`B173`); `0xAB4C` → `0xABC2` |
| `0x03` | SignedFrac | signed `min:max`, e.g. `80 7F` (−128..127) | 1 byte | magnitude through `B173`, sign from two's complement; `0xAB67` → `0xAC0C` |
| `0x04` | Word/selector | OS pointer to 4-byte descriptor (u16 table_ptr, u8 field_size, u8 max_index) | 1 byte | selector index; `0xA8F1` path, text in ucode **bank 7** via `0xB3D4` |
| `0x06` | Word16 | BE16 max (min 0), e.g. `01C2` = 450 ms | **2 bytes** | BE16 decimal; `0xAAE4` → `0xAC51` |
| `0x11` | ModSource | OS pointer to descriptor, e.g. `0xD912` → (`0xD91A`, 7, 8) | 1 byte | `0xA933` path: index like `0x04`, then source text read from the **OS image** (`0xD477`…, bank-7 `0x2797` for index 0) |
| `0x12` | Word16Hz | BE16 max, e.g. `270F` = 9999 Hz | **2 bytes** | BE16 decimal; same `0xAAE4` → `0xAC51` branch as `0x06` |
| `0x14` | ModDestination | BE16 max, e.g. `0022` = 34 (also `0064` = 100) | 1 byte | decimal destination index, 0 prints "Off" (`0xAA9A`); `0xAA7E` → `0xABC2` |
| `0x15` | Table | OS pointer to 4-byte descriptor, e.g. `0xE624` → (`0x290D`, 4, 127) | 1 byte | numeric index; `0xA8E9` path, ASCII strings in ucode **bank 10** (`0x870C` with `0x0A`, then `0xB3DA`) |
| `0x49` | HiddenDerived | signed endpoints `A6 18`; `0xA618` is also the OS display jump taken by the masked type `0x09` (`0xAB18`) | n/a — field 4 is **not** a block offset | hidden/derived "GainChange"; no VM script; skip when generating panel parameters (see below) |

Clarifications, all checked against the ROM:

* Only `0x06`/`0x12` occupy two block bytes (big-endian); every other visible
  type uses one.  This agrees with the VM: opcode `0x1C` reads **one signed
  block byte** (`pv_blk8` in `dp4/ref/paramvm.c`, e.g. program 12's
  `1C 56`), while `0x1F` reads **two block bytes** (`pv_blk8(off)` and
  `pv_blk8(off+1)`, e.g. program 12's `1F 5B` for a type-`0x12` field).
  `dp4/tools/inspect/vm.py` executes the same OS handlers when it runs a record.
* `0x04` and `0x15` share the 4-byte descriptor at OS address fields 2–3 and
  the index/field-size walk at `0xA8F6`–`0xA91C`; only the display bank
  differs (`$4F21 = 0` → bank 7 selector text, `1` → bank 10 numeric text).
  Example `0x04` descriptor `0xF96D` → table `0x2F41`, field 4, max 9: bank 7
  holds `"2.0 2.5 3.0 3.5 4.0 4.5 5.0 6.0 8.0 16.0"`; the algorithm selector
  instead uses `0xCF47` → OS-image table `0xCF4B` (62 program names).
  Example `0x15` descriptor `0xE624` → table `0x290D`, field 4, max 127: bank
  10 holds `"0.70"`, `"0.81"`, … .  Type `0x11` uses the same descriptor shape
  but its table is in the OS image: `0xD912` → `0xD91A`, field 7, max 8 gives
  `"Off    "`, `"Cntrl-1"`, … .
* `0xAC51` prints the BE16 with optional formatting flags in `$4F1E`: bit
  `0x40` divides by 10,000, bit `0x04` inserts a decimal point, bit `0x10`
  appends `ms`, bit `0x08` appends `%` (`0xAC5A`–`0xACA6`).  The V1.15
  parameter path sets `$4F1E = 1` at `0xAAEC`, so panel records get plain
  decimal; other OS callers (e.g. `0xFBD3`, `0xFC1A`) set the suffix bits.
* The seven `0x49` records have flags `0x30`, label `GainChange`
  (`0xE8C3`/`0xE8CE`, bank-7 `0x2BBE`) and an empty VM script (`00`).  They
  occur in 1-based CLI programs 17, 19, 20, 41, 42, 50 and 58 (EQ-Compressor,
  Expander, InversExpander, De-esser, Ducker / Gate, Guitar Amp 3 and Keyed
  Expander).  Field 4 is not a 34-byte block offset: `0xE8D9`
  (or `0xE8E1`) is an OS 4-byte display descriptor (`0x2D62`, 5, `0x10`);
  field 9 holds a second descriptor (`0xE8DD` → `0x2EC7`, `0x10`, `0x10`).
  Keep them out of panel parameter lists.
* Dormant OS display branches with no V1.15 records (`0x07`, `0x08`, `0x0A`,
  `0x0C`–`0x0F`, `0x10`, `0x13`) are intentionally not covered here; the table
  lists only the 11 codes actually present in V1.15 parameter records.

---

## 3. Call graph (proven)

```
UI / preset recall / knob
   |
   |-- (single parameter edit)
   |     0xB2F5  set_parameter: value -> block[$4F06]
   |     0xB342  JMP $CBBD
   |
   |-- (apply everything, e.g. after a preset/algorithm load)
   |     0x97B4  for i = 0..0x3F:
   |                0xA7B6  select_param(i): walks param list at $4F01,
   |                        skips entries with flags&0x40, sets
   |                        $4F08 = record, $4F0A/$4F0C/$4F0D/$4F0E
   |                0xCBBD  apply_parameter
   |
   |-- (display path, type 0x16 prelude)
   |     0xA891  JSR $CBBD
   |
   +--> 0x9700-ish context setup (0x96F3):
           9723  X = 0x510D + 0x3C*$4EF9      (unit struct)
           9707  $4F01 = unit+0x09             (parameter list)
           9701  $4F03 = unit+0x0B             (count-1)
           970D  $4EFA = unit+0x1E             (34-byte block)
           9712  JMP 0xA7B6

0xCBBD  apply_parameter
   CBC4  LDD $4F06 ; STD $FE      ; $FE = &block[record+4]  (the value)
   CBC9  (special case for mod records 0xD8CA..0xD8E5: unit+0x36 = 0x32)
   CBDF  LDAB #8 ; ABX            ; X = record + 8 = bytecode
   CBE2  JSR $870A                ; select ucode bank 9
   CBE5  LDAB 0,X                 ; fetch opcode
   CBE7  STAB $503B               ; keep the full byte (flag bits!)
   CBEA  ANDB #$3F ; BEQ done     ; 0x00/0x40/0x80/0xC0 = end of program
   CBEE  CMPB #$3D ; BCC done     ; only 0..0x3C are valid opcodes
   CBF2  INX ; STX $FC            ; $FC = operand cursor
   CBF5  LDX #$319D ; ABX ; ABX   ; jump table, bank 9
   CBFA  LDX 0,X
   CBFC  JSR 0,X                  ; run handler
   CBFE  LDX $FC ; LDAB 0,X       ; next opcode (handlers move $FC)
   CC02  BRA $CBE5
   CC04  RTS
```

An equivalent, currently unreferenced "apply all parameters of a unit" routine
exists at `0xCC05` (loops `$503C` = 1..unit+0x0B over unit+9/unit+0x1E and
`JSR $CBE2`); `0xCC3B` then calls `0xCB95`.  No `JSR/JMP` to `0xCC05` exists in
V1.15 — treat it as dormant/alternate code.

Note `0xCBBD` works on the **current** `$4F06` (value pointer) and `$4EFA`
(block base); the UI sets those when the parameter is selected or edited, so
the bytecode always sees `$FE` = the correct block byte.

---

## 4. The VM

* Code bank: **9** (`JSR $870A` = `LDAA #$09` + bank latch).
* Dispatch: `handler = word[0x319D + 2*(opcode & 0x3F)]` in bank 9.
* Cursor: `$FC/$FD` = pointer into the record's bytecode.
* Value pointer: `$FE/$FF` = `$4F06` = block base + record+4.
* Result: `$E5/$E6/$E7` (24-bit, **big endian**, `$E5` = MSB).
* `$503B` = the current opcode byte; its **top two bits select the target
  ESP**: `X = $EE + 0x200*(op>>6)` (0 → the unit's own ESP, 0x40 → +0x200,
  0x80 → +0x400, 0xC0 → +0x600).  No Hall parameter uses those bits.

### The write primitive used by every handler

```
3217  DE FC     LDX  $FC
3219  E6 00     LDAB $00,X        ; GPR index operand
321B  08        INX
321C  DF FC     STX  $FC          ; consume it
321E  B6 50 3B  LDAA $503B
3221  84 C0     ANDA #$C0
3223  27 0E     BEQ  $3233        ; no flag -> own ESP
3225  37        PSHB
3226  16        TAB               ; A = flag bits
3227  4F        CLRA
3228  05        ASLD              ; 6801 ASLD
3229  05        ASLD
322A  05        ASLD              ; D = (flags)<<3 = 0x200/0x400/0x600
322B  D3 EE     ADDD $EE          ; X = other ESP base
322D  37        PSHB
322E  36        PSHA
322F  38        PULX
3230  33        PULB              ; restore GPR index
3231  20 02     BRA  $3235
3233  DE EE     LDX  $EE
3235  7E C5 A9  JMP  $C5A9        ; write it
```

### `0xC5A9` — ES5510 GPR write primitive

```
C5A9  7F 4E DC   CLR  $4EDC
C5AC  BD C5 94   JSR  $C594       ; wait until $12,X bit 2 (BUSY) is clear
C5AF  96 E5      LDAA $E5
C5B1  A7 00      STAA $00,X       ; data[23:16]
C5B3  96 E6      LDAA $E6
C5B5  A7 01      STAA $01,X       ; data[15:8]
C5B7  96 E7      LDAA $E7
C5B9  A7 02      STAA $02,X       ; data[7:0]
C5BB  36         PSHA
C5BD  0F         SEI
C5BE  BD C5 7E   JSR  $C57E       ; pick a free command slot 0..15
C5C1  E7 A0      STAB $A0,X       ; strobe: GPR index -> slot  (written 2x)
C5C3  E7 A0      STAB $A0,X
C5C5  32         PULA
C5C6  39         RTS
```

*(`0x36`/`0x07`/`0x06` between the logical steps are one-byte RORA/ASRA
padding; execution really does fall through from the strobe into the
handshake below.)*

After the strobe the routine continues at `0xC5C7` with a handshake/verify:
it preloads `0xAA 0xAA 0xAA` into the data latch, issues an instruction-slot
strobe (`STAB $80,X`), then re-reads `esp+0..2` and compares them with
`$E5/$E6/$E7`; on mismatch it retries, counting in `$4EDC` and aborting via
`0xC633` with code `0x3C`/`0x46` after `$4EDB` attempts.  The loader's
verification-only path (`0xC42A`) enters at `0xC5C7` directly.  The exact
hardware meaning of the `0xAA` preload (pipeline flush vs. read-back marker)
is **inferred**, not proven.

`0xC5C7` is also the variant used by the *record loader*: GPRs `>= 0xC0`
(special registers `0xF4..0xFF`) are handled there, and for `B` in
`{0xF5,0xF6,0xF7,0xF9}` it ORs `0x0F` into `$E7` first.  The parameter VM
never writes above `0xBF`.

ESP window layout (all offsets are `esp_base + off`, base = `$EE` = unit+0x24):

| offset | meaning |
|---|---|
| `+0x00..0x02` | 24-bit data latch (GPR value / instruction operand) |
| `+0x03..0x08` | 48-bit instruction latch (record segments 01/02) |
| `+0x12` | status; bit `0x04` = ready/system busy |
| `+0x14`, `+0x16` | status / queue counter (used by `0xC57E`) |
| `+0x1F` | per-ESP control shadow (written after a bank-latch change) |
| `+0x80..0x8F` | 16 instruction-issue slots (`STAB $80,X`, `0xC65A`) |
| `+0xA0..0xAF` | 16 GPR-write slots (`STAB $A0,X`, `0xC5A9`) |
| `+0xC0..0xCF` | 16 special-register slots (`STAB $C0,X`, `0xC691`) |
| `+0xE0..0xEF` | 16 "9-byte block" slots (`STAB $E0,X`, `0xC729`) |

Busy-wait: `0xC594` tests `$12,X` bit `0x04`; slot allocation is `0xC57E`
(probes `$16,X` against `0x40`, 16 attempts, error code `0x2D` on timeout).
`0xC5A9` verified the write afterwards by re-reading `esp+0..2` (`0xC5F7`)
with retries counted in `$4EDC/$4EDD/$4EDB`.

So the whole GPR interface is: **3 data bytes at base+0,1,2, then the GPR
number at base+0xA0+slot**.  No serial port and no memory window is involved —
the DSP program RAM itself is written through the separate 6-byte instruction
path (`+0x03..0x08`, strobe `+0x80`).

---

## 5. Opcode table (bank 9, table at `0x319D`)

`idx = opcode & 0x3F`.  `v` = the byte at `$FE` (the parameter value in the
block); a 16-bit parameter uses `$FE`/`$FE+1` big-endian.  `n` = the GPR index
byte that follows.

The `mnemonic` column is presentation-only: V1.15 stores the opcode byte, not
a name.  Convention: `P` = the handler reads the block at `$FE-1`, `P2` =
`$FE-2`, `H` = table offset biased by `+0x80`, `2` = an alternate encoding of
the same handler.  `dp4_native_vm_mnemonic()` returns the same strings at
runtime, and `dp4/tools/inspect/vm.py --trace` prints them.

| op | mnemonic | handler | operands | action |
|---:|----------|---------|----------|--------|
| 00 | `END` | `0x3238` | – | end of program (`idx==0`, also `idx>0x3C`) |
| 01 | `JMP` | `0x3241` | addr16 | native tail-jump (`INS INS; LDX $FC; JMP 0,X`); terminates the record |
| 02 | `JMPI` | `0x3239` | addr16 | native double-indirect tail-jump; terminates the record |
| 03 | `NOP` | `0x3238` | – | RTS (no-op) |
| 04 | `BTOQ` | `0x3253` | n | `GPR[n] = (int8)v << 16`; if `v==0x80` also `|= 1` |
| 05 | `TWINP` | `0x3268` | n | `GPR[n] = v<<16 \| (2v&0FF)<<8 \| (2v&0FF)` (positive twin of 06) |
| 06 | `TWINN` | `0x326E` | n | `GPR[n] = (256-v)<<16 \| (2*(256-v)&0FF)<<8 \| (2*(256-v)&0FF)` |
| 07 | `TAPER` | `0x35A3` | n | `GPR[n] = T2002[v]` as `A:B:B` (bank-9 word table `0x2002`) |
| 08 | `GAINIDX` | `0x3550` | n | `GPR[n] = T2366[v]` (16-bit, low half); for `v>=0x82` a second table region and `A:B:B` packing is used |
| 09 | `SCPAIR` | `0x3287` | n,n+1 | symmetric pair via table `0x2102`, byte offset `2v` |
| 0A | `PCPAIR` | `0x32AD` | n,n+1 | symmetric pair via table `0x2202`, byte offset `v+0x80` |
| 0B | `SCPAIRH` | `0x327D` | n,n+1 | symmetric pair via table `0x2102`, byte offset `v+0x80` |
| 0C | `PROD2` | `0x32E3` | n,k | 2-table fixed-point product (`0x2002[v]*2` x `0x2102[k]`) |
| 0D | `PROD2P` | `0x32D6` | n,k | as `0x0C` with `$FE-1` |
| 0E | `COMPL` | `0x352B` | n,n+1 | `GPR[n]=v<<16`, `GPR[n+1]=(0x7F-v)<<16` (complementary pair) |
| 0F | `ANTIQ` | `0x353E` | n,n+1 | `GPR[n]=v<<16`, `GPR[n+1]=(-v)<<16` (antimetric pair) |
| 10 | `COND` | `0x33F0` | n[,m] | `GPR[n]=v<<16`; if the next script byte is non-zero, `GPR[m]=min(next,0x7F-v)<<16` where `next=block[$FE+1]` |
| 11 | `CONDP` | `0x33E3` | n[,m] | same as 0x10 but reads `block[$FE-1]`,`block[$FE]` |
| 12 | `CLPAIR` | `0x3416` | b1,b2,n,m | `c = clamp(v,b1,b2)`; `GPR[n]=c<<16`, `GPR[m]=(-c)<<16` |
| 13 | `ANTI` | `0x3430` | n,n+1 | `GPR[n]=v<<16`, `GPR[n+1]=(-v)<<16` (no `0x04` byte quirk) |
| 14 | `ANTIS` | `0x3438` | n,n+1 | `q=(v*0xCC)>>8`; `GPR[n]=q<<16`, `GPR[m]=(-q)<<16` |
| 15 | `DELAY` | `0x345E` | n,hi,lo | delay: `GPR[n] = (hi:lo + f(word v)) << 8`, `f(x)=(142*x)>>2` |
| 16 | `SETW` | `0x3247` | w16 | loads a 16-bit script word into `$508D` (no GPR write) |
| 17 | `MIXA` | `0x335A` | n,n+1 | Volume/Mix level pair (see §7) |
| 18 | `MIXAP` | `0x334D` | n,n+1 | as 0x17 with `$FE-1` |
| 19 | `MADD` | `0x34D9` | n,W1(16),W2(16) | `GPR[n] = ((((2v)*W1)>>8)+W2) << 8` |
| 1A | `MULSH` | `0x3574` | n,W1(16) | `GPR[n] = f24((v+8)*W1)` (24-bit, shifted) |
| 1B | `JMPI2` | `0x3239` | addr16 | native tail-jump via the 0x02 handler; terminates the record |
| 1C | `SLVL` | `0x35C9` | n | signed table lookup, table `0x2302` |
| 1D | `NEG` | `0x35EE` | n | negate the value currently in `$E5..$E7` and write it |
| 1E | `INTA` | `0x3617` | n | interpolate 3-byte entries in `T246C`, index `min(v,5)` |
| 1F | `INTB` | `0x36A1` | n | interpolate `T247B`; ROM quirk: `v > 0x28` selects index **5**, not 0x28 |
| 20 | `LUTC` | `0x36C4` | n | u24 entry in `T24F3`, index `min(v,0x10)` |
| 21 | `SLVL2` | `0x35B5` | n | `T2302` lookup; negative branch adds `$30` twice (second +0x30 quirk) |
| 22 | `LUTF2` | `0x3700` | n | word `T2537`, index `min(v,0x23)`, packed `A:B:B` |
| 23 | `LUTB1` | `0x3733` | n | u24 entry in `T25FC` |
| 24 | `LUTB2` | `0x373C` | n | u24 entry in `T260B` |
| 25 | `LUTD` | `0x36E1` | n | u24 entry in `T25C3`, index `min(v,0x1C)` |
| 26 | `LUTB3` | `0x3745` | n | u24 entry in `T26AD` |
| 27 | `QINTAP` | `0x374E` | n | interpolate `T276A` using `$FE-1`; index/fraction quirks, see note |
| 28 | `QINTA` | `0x3757` | n | interpolate `T276A`; same quirks |
| 29 | `QINTBP` | `0x375F` | n | interpolate `T27B8` using `$FE-1`; same quirks |
| 2A | `QINTB` | `0x3768` | n | interpolate `T27B8`; same quirks |
| 2B | `ACT` | `0x3787` | threshold, ptr[] | action-list branch; terminates the record after its writes |
| 2C | `NOP2` | `0x379F` | – | RTS (no-op) |
| 2D | `DELAY2` | `0x3500` | hi,lo,n,n2 | delay time: `t = ((142*u16(block[off..off+1]))>>3)`, `GPR[n]=GPR[n2]=((t+u16(hi:lo))&0xFFFF)<<8`; consumes **4 script bytes**; the second write uses `$503B=$40` (ESP1) |
| 2E | `LUTF` | `0x3710` | n | plain 16-bit word `T2537[v]` |
| 2F | `LUTA` | `0x3563` | n | `T2364` word; `v==0` uses the packed `A:B:B` entry 0, else the plain 16-bit entry `v` |
| 30 | `MADD3` | `0x34C3` | 3 x (n,hi,lo,ahi,alo) | three product/add writes, factors `v`, `v+block[$FE+2]`, `v+block[$FE+2]`: `GPR[n] = (((W*f)>>8)+W2)<<8` |
| 31 | `MADD3P` | `0x34B4` | 3 x (n,hi,lo,ahi,alo) | as `0x30` with the block cursor two bytes lower |
| 32 | `DELAYF` | `0x348C` | n,hi,lo | delay time: `word = ((142*coarse)>>2) + ((fine*0x5B)>>8) + base16`; `GPR[n] = (word & 0xFFFF) << 8` (coarse is block bytes `hi:lo`, fine is the next byte; `base16` is the 16-bit script word) |
| 33 | `DELAYFP` | `0x347D` | n,hi,lo | as `0x32`, but first moves the block cursor back two bytes so the fine byte reuses the preceding coarse word |
| 34 | `INTD` | `0x3606` | n | interpolate `T2526`, index `min(v,5)` |
| 35 | `INTE` | `0x3695` | n | interpolate `T2EC1` (no index clamp) |
| 36 | `BOOL` | `0x37A0` | n | `v==0` writes `0`, else `0x7FFFFF` (full scale) |
| 37 | `LUTE` | `0x36F0` | n | word `T2535[v]`, index `min(v,0x23)`, packed `A:B:B` |
| 38 | `LUTG` | `0x3723` | n | word `T257D[v]`, index `min(v,0x23)`, packed `A:B:B` |
| 39 | `LUT60` | `0x35BD` | n | u24 entry in `T2F3C`, index `(v+0x60)&0xFF` |
| 3A | `MIXB` | `0x3345` | n,n+1 | Volume/Mix variant using table `0x2883` |
| 3B | `MIXBP` | `0x3338` | n,n+1 | as `0x3A` with `$FE-1` |
| 3C | `LUTBASE` | `0x36B3` | n,u16 base | real 3-operand table lookup: `GPR[n] = u24[base + 3*v]`, 16-bit wrap; 138 uses in the ROM scripts — **not** a terminator |

Operands are consumed by the handler's count, not by looking for a `00`
terminator: program 10's delay scripts contain embedded zeroes
(`32 02 00 07 00`, `33 03 80 00 00`).  Notable counts: `0x10`/`0x11` consume
the companion GPR only when the next byte is non-zero; `0x2B` consumes a
threshold byte plus `2*threshold` pointer bytes; `0x2D` consumes **4**
(hi, lo, n, n2) and `0x3C` **3** (n, hi, lo); `0x30`/`0x31` consume 15 bytes
(three 5-byte writes).

Corrections to the earlier opcode table (confirmed against `dp4/ref/paramvm.c`
and `dp4/tools/inspect/vm.py`):

* Only `0x00` and `>0x3C` terminate.  `0x3C` (`0x36B3`) is a real 3-operand
  table lookup used 138 times, not a terminator.
* The interpolation handlers (`0x1E`, `0x1F`, `0x27..0x2A`, `0x34`, `0x35`) are
  not true linear interpolation: a negative delta is negated with
  `EORA/EORB` (one's complement, no `+1`), so `P = floor(f*(|delta|-1)/256)`
  and a negative step yields `A-P-1` (mod 2^24), not `A+P`.
* `0x1F`: block byte `> 0x28` selects index **5**, not a clamp to `0x28`.
  `0x21`: the negative branch adds `$30` a second time.  `0x27..0x2A` also
  apply the index/fraction quirks: bit 7 of the fraction decrements the index
  again; an index that wraps negative clears index and fraction; index
  `>= 0x18` clamps to `(0x18, 0)`; the fraction is then doubled.
* `0x2D` uses `>>3`, not the `>>2` of `0x32`/`0x33`, and emits the same value
  twice to two GPRs; the second write targets ESP1 (`$503B=$40`).
  `dp4_reg_write_t` has no target-ESP field, so the C VM emits two identical
  register writes.
* `0x01`/`0x02`/`0x1B` native tail jumps and the `0x2B` action-list branch
  terminate the record: their handlers discard the emulator's synthetic
  return word, so `$FC` then belongs to the action list and must not be
  dispatched as another script opcode.  Ten native targets are modelled:
  `0x37E5`, `0x3833`, `0x383D`, `0x3847`, `0x3872`, `0x3879`, `0x387F`,
  `0x3884`, `0x3BF6`, `0x3B3C`.

`0x04`'s `v==0x80` quirk makes `-128` become `0x800001` instead of `0x800000`;
it is the only edge case in the byte→Q23 path.

---

## 6. Per-Hall-parameter formulas (verified by emulation)

Notation: `v` = block byte, `w` = block big-endian u16, `f(x) = (142*x)>>2`
(see §8).  All GPR values are 24-bit; `v<<16` means `v` in the top byte
(= `v/128` in Q23), and `a<<8` means `a` in the address field.

| parameter | block | bytecode | formula |
|---|---|---|---|
| Decay | [1] | `10 6E 5B` `12 0C 40 6F 70` | `r6E=v<<16`; `r5B=min(block[2],max(0,0x7F-v))<<16`; `c=clamp(v,0x0C,0x40)`; `r6F=c<<16`; `r70=(-c)<<16` |
| LF DecayTime | [2] | `11 6E 5B` | identical pair `r6E=block[1]<<16`, `r5B=min(block[2],0x7F-block[1])<<16` (coupled with Decay) |
| HF Damping | [3] | `0E 6D 6C` | `r6D=v<<16`; `r6C=(0x7F-v)<<16` |
| HF Bandwidth | [4] | `0E 73 74` | `r73=v<<16`; `r74=(0x7F-v)<<16` |
| Diffusion1 | [5] | `0F 75 76` | `r75=v<<16`; `r76=(-v)<<16` |
| Diffusion2 | [6] | `0F 77 89` | `r77=v<<16`; `r89=(-v)<<16` |
| Decay Definition | [7] | `0F 71 72` | `r71=v<<16`; `r72=(-v)<<16` |
| Detune Rate | [8] | `08 6A` | `r6A = T2366[v]` (bank-9 u16 table; 0 → 5, 27 → 244, 99 → 14570, 127 → 55921) |
| Detune Depth | [9] | `19 68 00 40 00 00` | `r68 = (((2v*0x40)>>8)+0)<<8` = `(v>>1)<<8` |
| Predelay | [10..11] | `15 47 4A6E` `15 17 91A0` | `r47=(0x4A6E+f(w))<<8`; `r17=(0x91A0+f(w))<<8` |
| Primary Send | [12] | `04 8A` | `r8A=v<<16` |
| Ref1 Time | [13..14] | `15 41 D8D2` `15 11 EC5B` | `r41=(0xD8D2+f(w))<<8`; `r11=(0xEC5B+f(w))<<8` |
| Ref1 Send | [15] | `06 8B` | `r8B = 0x(256-v):(2*(256-v)&0xFF):(2*(256-v)&0xFF)` |
| Ref2 Time | [16..17] | `15 42 D8D2` `15 12 EC5B` | `r42=(0xD8D2+f(w))<<8`; `r12=(0xEC5B+f(w))<<8` |
| Ref2 Send | [18] | `06 8C` | as Ref1 Send |
| Ref1 Level | [19] | `06 8D` | as Ref1 Send (0x06) |
| Ref2 Level | [20] | `04 8E` | `r8E=v<<16` |
| PosBal1 | [21] | `04 A0` | `rA0=v<<16` |
| PosBal2 | [22] | `04 A1` `1D A2` | `rA1=v<<16`; `rA2=(-v)<<16` |
| PosBal3 | [23] | `04 A3` | `rA3=v<<16` |
| Volume | [32] | `17 7C 7D` | §7 → `r7C`, `r7D` (+ unit shadows) |
| Mix | [33] | `18 7C 7D` | §7 → `r7C`, `r7D` (+ unit shadows) |

### Factory 1U "Hall Reverb" preset → the exact GPR writes

Preset block: `01 2F 00 30 48 54 49 25 1B 4B 0007 75 001C 16 0051 0A 0D 01
94 4B 49 06 01 2C 7F 07 03 2F 5D 7F 34`
(Decay 47, LF 0, HFD 48, HFBW 72, D1 84, D2 73, DD 37, DR 27, Depth 75,
Predelay 7, Primary 117, R1T 28, R1S 22, R2T 81, R2S 10, R1L 13, R2L 1,
PB 148/75/73, Volume 127, Mix 52):

```
r6E = 2F0000   r5B = 000000   r6F = 2F0000   r70 = D10000      (Decay)
r6D = 300000   r6C = 4F0000                                     (HF Damp)
r73 = 480000   r74 = 370000                                     (HF BW)
r75 = 540000   r76 = AC0000                                     (Diff 1)
r77 = 490000   r89 = B70000                                     (Diff 2)
r71 = 250000   r72 = DB0000                                     (Decay Def)
r6A = 0000F4                                                    (Detune Rate)
r68 = 002500                                                    (Detune Depth)
r47 = 4B6600   r17 = 929800                                     (Predelay 7)
r8A = 750000                                                    (Primary Send)
r41 = DCB400   r11 = F03D00                                     (Ref1 Time 28)
r42 = E40D00   r12 = F79600                                     (Ref2 Time 81)
r8B = EAD4D4   r8C = F6ECEC   r8D = F3E6E6   r8E = 010000       (Ref sends/levels)
rA0 = 940000   rA1 = 4B0000   rA2 = B50000   rA3 = 490000       (PosBal)
r7C = 000000   r7D = 000000                                     (Vol/Mix, see §7)
```

Cross-checks: Decay 47 is inside the `[0x0C,0x40]` clamp so `r6F = 0x2F0000`
and `r70 = -0x2F0000`; Decay 0 gives `r6F = 0x0C0000`, Decay 127 gives
`r6F = 0x400000`; `f(7)=248`, `f(28)=994`, `f(450)=15975`.

Notice how far these are from the record's built-in block (`r6E=0x100000`,
`r5B=0x033333`, `r6F=0x100000`, `r70=0xF00000`, `r8B=0`, no `r8D/r8E`):
the record block is a hand-written load-time state, *not* the output of this
code for any preset value.

The remaining 8 entries of the 31-entry list (records `0xD8CA`, `0xD8D3`,
`0xD8EE`, `0xD8F7`, `0xD8DC`, `0xD8E5`, `0xD900`, `0xD909`, type `0x11`) have
an **empty bytecode** (first byte `0x00`), i.e. they write no GPRs; they are
the modulation-source/destination/range UI parameters, applied at run time by
the timer code at `0xC7EC`/`0xC860`/`0xC8B2` which nudges `r7B/r7C/r7D`.
Record 1 (`0xB0 04 CF 47 0000 4EFC`, block offset 0) is the algorithm
selector and also has an empty program.

---

## 7. Volume / Mix (`0x17`, `0x18`)

`0x334D`/`0x335A` do `DEX $FE` (for `0x18`) and then:

```
3371  JSR $CC3F      ; X = ESP base -> unit struct (0x510D/49/85/C1)
3376  LDAB [block+0x20]        ; Volume
337A  A = T2903[Volume]
3382  B = unit[0x32]
3388  A = A + T2903[B]   ; on carry: keep wrapped sum, else A = 0 (!)
338E  B = [block+0x21]        ; Mix
3393  A = A + T2803[Mix] ; same carry rule
339C  idx = A
339D  D = T2983[idx]          ; 16-bit
33A4  $E5/$E6 = D, $E7 = 0    ; -> value = D<<8
33AB  unit[0x18] = D
33B3  if !(unit[0] & 0x90): unit[0x16] = D; write GPR 0x7C
33BB  B = 0x7F - Mix
33C3  B = sum0 + T2803[0x7F-Mix]  ; same carry rule
33CD  D = T2983[B]
33D3  unit[0x14] = D
33DD  write GPR 0x7D
```

Tables: `T2903` = 128-byte log table (0,7,14,21,28,36,…255), `T2803` =
128-byte dB table (0,8,16,… saturating at 0xFF around index 60), `T2983` =
256-word exponential table (0,8,9,9,10,… 0x22A at 255) — all in bank 9.

Two caveats, both empirically reproduced with the emulator:

1. `unit+0x32` is read here but **never written by any store instruction** in
   the whole OS (no `STAA/STAB/STD $32,X` anywhere; the only other `A6 32`
   match at `0xAE4E` is a false positive inside `LDAB $50A6`).  It is
   presumably filled by a block copy from preset/routing data.  With the RAM
   cleared (as at boot) it is 0.
2. With `unit+0x32 = 0` the `ADDA / BCS skip / CLRA` idiom zeroes the index
   whenever the sum does **not** carry, so both sums become 0 and
   `r7C = r7D = 0x000000` for *every* Volume/Mix value.  That is the literal
   V1.15 behaviour.  The Hall DSP program never reads `r7C`/`r7D`, which is
   consistent with the manual: Mix (and Volume) are applied outside the DSP
   program, in the analogue/host domain; the unit shadows `+0x14/+0x16/+0x18`
   are what the host mixer uses.

---

## 8. Delay-time conversion (`0x15` → `0x37CA`)

```
345E  DE FE     LDX  $FE
3460  EC 00     LDD  $00,X        ; 16-bit parameter (ms)
3462  CE 00 F8  LDX  #$00F8       ; RAM scratch at 0x00F8
3465  BD 37 CA  JSR  $37CA
3468  EC 01     LDD  $01,X        ; low 16 bits of the product
346A  DE FC     LDX  $FC
346C  E3 01     ADDD $01,X        ; + base address from the script
346E  DD E5     STD  $E5
3470  7F 00 E7  CLR  $00E7        ; value = (base+delta) << 8
3473  BD 32 17  JSR  $3217
3476..        INX INX ; STX $FC   ; consume n,hi,lo
```

`0x37CA(D)` builds `T = [0x8E, D_hi, D_lo]`, calls `0x37B5` once (an
8-bit x 16-bit -> 24-bit multiply: `T24 = T[0] * u16(D)`), then shifts the
24-bit result right twice (`LSRD`+`RORA` pairs), i.e.

```
f(D) = (0x8E * D) >> 2 = (142 * D) >> 2      (integer, product truncated)
```

so `f = 35.5 addresses per unit`.  The parameter's unit *is* milliseconds:
Predelay's record range is 1..450 (`0x01C2`) and Ref 1/2 Time 0..120
(`0x0078`), matching the manual (450 ms / 120 ms).

Consequence: the OS's own conversion is **35 500 addresses per second**.
Hardware measurement resolves the physical ESP address advance to ~35 720/s
(published 35.7 kHz), so a labelled millisecond is ~0.6% short in real time.
The ROM alone could not settle this; see `HARDWARE_CLOCK.md`.

---

## 9. Corrections / confirmations

1. **"Scratch address" (record+6) is the label string pointer** (§2).
2. **The bank-8 numeric table is not used for the DSP write.**  The Decay
   bytecode is `v<<16`; nothing in the parameter path reads a bank-8 table.
   Bank 8 is the source of the *program-load external-RAM preload*:
   `0x88C2` -> `0xC938`/`0xC9DA` reads `descriptor+0x0A`, then
   `u16 length_bytes; u16 dest; BE u16 words` and streams the words to ESP
   DRAM (`esp+0x0C` data, `esp+0x0F/+0x10` address, `esp+0x14` mode).  It is
   not an instruction patch and not part of the GPR path.  Bank 9 holds the
   VM code and its lookup tables; bank 7 the labels; bank 10 the value
   display strings.  See `HARDWARE_NOTES.md` for the current-state notes.
3. **The record's built-in GPR block is not reproducible from the bytecode**
   (e.g. `r5B = 0x033333` cannot be produced by `v<<16`; the delay bases are
   offset by arbitrary amounts), so it is hand-authored load-time data.
4. The parameter list *is* the descriptor's +4 table (`0xE4E6`), reached at
   run time through `unit+9` (`0x8C25`–`0x8C28`); the 2-byte "offset" table
   at `0xCD96`/`0xCDD2` used by `0x9D19`/`0x9E7C` are UI *page* lists that
   point at the same record shapes.

---

## 10. Proven vs inferred, and open items

Proven (executed or read directly from code):

* the descriptor → `unit+9`/`unit+0x0B`/`unit+0x1E` chain and the apply loop;
* the VM dispatch (bank 9, table `0x319D`), the terminator rule, the ESP
  offset flag bits;
* every opcode semantics in §5 for the opcodes Hall uses, plus the operand
  counts (verified by emulation); all 60 valid opcodes are now implemented in
  `dp4/ref/paramvm.c` and compared with the emulator for all 62 slots by
  `dp4/tools/verify/paramvm.py --full-sweep`;
* the GPR value byte order (E5 = MSB) and the `esp+0xA0+slot` strobe;
* all per-parameter formulas in §6 and the resulting GPR table;
* `f(x) = (142*x)>>2`;
* record+6 = bank-7 label pointer, record+4 = block offset, record+2 =
  table descriptor for type 0x15.

Inferred / uncertain:

1. **Sample-rate scale — resolved by hardware capture**: `f` implies 35.5 k
   OS address units/s, but the ESP delay RAM advances at ~35.72 kHz
   (35.7 kHz nominal).  Panel ms labels are therefore nominal by ~0.6%.
   See `dp4/research/HARDWARE_CLOCK.md`.  This is no longer an open item.
2. **`unit+0x32`**: read by the Volume handler, never directly stored — the
   copy path that fills it was not located.
3. **The `ADDA / BCS / CLRA` clamp** in the Volume/Mix handler behaves as
   "zero unless the sum carries"; whether that is intentional or a ROM quirk
   is unresolved.  For Hall it does not matter (the program ignores r7C/r7D).
4. **The factory-preset → block copy path** was not located.  Algorithm
   selection provably copies the algorithm-table payload
   (`$4836+0x11`, 34 bytes) into the unit block; for Hall that payload is
   byte-identical to the preset block, so the applied GPRs are the same
   either way.  Where V1.15 copies a *non-default* preset block from the
   ucode preset bank (`ucode 0x09F6`) was not found; no code references
   `0x29F6`/`0x09F6` directly, so it must go through a RAM pointer.
5. **Opcode 0x06's low bytes** (`E6=E7=2*(256-v)`) look like a deliberate
   ~1.0078 gain trim (or a bug); the DSP programs that read r8B/r8C/r8D were
   not analysed to decide.  Hall's `r8B` is used as a send gain.
6. **`0xCC05`** (per-unit "apply all") has no caller in V1.15; treated as
   dormant.

## 11. Reproduction

```sh
cd dp4/tools
python3 inspect/vm.py --list-programs             # 62 slots and names
python3 inspect/vm.py --list-presets              # ROM presets and unit algorithms
python3 inspect/vm.py --program 1 --preset "Hall Reverb" --records  # any slot
python3 inspect/vm.py --program 10 --block HEX --records             # 34-byte block
python3 inspect/vm.py --record 0xE524 --block HEX --trace           # one record
python3 verify/paramvm.py                        # C VM vs emulator, slots 1/2/5/10/21
python3 verify/paramvm.py --full-sweep           # C vs VM, all 62 slots + ROM blocks
python3 inspect/param_vm.py --sweep decay
python3 inspect/param_vm.py --param predelay --value 7
```

To re-run a record or a whole program from Python (from the repository root):

```python
import sys
sys.path.insert(0, "dp4/tools")
from lib.firmware.vm import (resolve_program, program_records, preset_block,
                             expand_program, vm_run)

slot = resolve_program("Hall Reverb")           # number, name, slug or spelling
blk = preset_block(slot, "Hall Reverb")         # 34-byte ROM block
print(vm_run(program_records(slot)[0], blk))    # -> [] for the algorithm selector
for param, rec, writes in expand_program(slot, blk):
    print(param, hex(rec), writes)              # descriptor-list order
```

The emulator hooks `JMP $C5A9` and records `(GPR, E5, E6, E7)`, so the output
is exactly the sequence of GPR writes the OS issues, in order.
