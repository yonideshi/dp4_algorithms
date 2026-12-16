"""Liveness, naming and C rendering for the signal-flow graph.

``build_flow`` returns a ``FlowProgram``: the state struct fields, a few small
helper functions and the straight-line body of one sample.  Emission keeps
nodes backward-reachable from outputs, memory effects and touched GPR finals,
then drops unused pure temps at emit time.  Interior firmware NOP padding may
be omitted when provably inert.
Single-use pure expressions are inlined; delay RAM reads and writes keep their
original order.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from ..decode import CompilerError, default_block, parameter_traces
from ...model.ir import MachineIR, ProgramInput
from .graph import Graph, Node
from .trace import Trace, trace_sample

GPR_LIMIT = 0xC0

CTYPES = {"word": "int32_t", "i64": "int64_t", "u32": "uint32_t",
          "dol": "int32_t"}
EXPR_CAP = 110
SER_FIRST = 0xEA


@dataclass
class FlowProgram:
    """Everything the C backend needs for one program."""

    program: ProgramInput
    c_state_fields: list = field(default_factory=list)
    c_helpers: list = field(default_factory=list)
    c_statements: list = field(default_factory=list)
    io: dict = field(default_factory=dict)
    roles: dict = field(default_factory=dict)
    write_cases: list = field(default_factory=list)   # (register idx, field)
    mem_write_cases: list = field(default_factory=list)  # (reg, field, kind)
    dbase_mask: int = 0xFFFFFF
    stats: dict = field(default_factory=dict)


def _ident(text, fallback: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "_", str(text or "")).strip("_").lower()
    if not s or not re.match(r"^[A-Za-z_]", s):
        s = fallback + "_" + s
    return s


def _parameter_gprs(program: ProgramInput) -> dict[int, str]:
    """Coefficient registers named after the manual parameter that owns them."""
    ports = {int(program.ports.get(k) or 0)
             for k in ("in_l", "in_r", "out_l", "out_r")} - {0}
    names: dict[int, str] = {}
    used: set[str] = set()
    block = default_block(program.program)
    for index, writes in parameter_traces(program.program, block):
        label = None
        for rec in program.params:
            if rec.get("index") == index:
                label = (rec.get("manual_name") or rec.get("name")
                         or rec.get("label"))
                break
        if not label:
            continue
        base = "coef_" + _ident(label, "param%d" % index)
        for gpr, _value in writes:
            if gpr >= 0xC0 or gpr in ports or gpr in names:
                continue
            name = base if base not in used else "%s_%02X" % (base, gpr)
            used.add(name)
            names[gpr] = name
    return names


def _gpr_upstream(machine: MachineIR, seeds: list[int]) -> set[int]:
    """GPR indices whose values can affect terminal serial MOV sources."""
    regs = set(seeds)
    prev: set[int] = set()
    while regs != prev:
        prev = set(regs)
        for op in machine.ops:
            ins = op["insn"]
            mac = op["mac"]
            if ins.op <= 0x7 and (ins.alu_dst & 1) and ins.a in regs:
                if ins.alu_src == 1:
                    regs.add(ins.b)
            if ins.op == 0x9 and (ins.alu_dst & 1) and ins.a in regs:
                regs.add(ins.b)
            if mac["dst"] & 1 and mac["c_reg"] in regs:
                regs.add(mac["d_reg"])
                if mac["src"] == 1:
                    regs.add(mac["c_reg"])
    return regs


def _serial_mov_sources(machine: MachineIR, ports: dict) -> list[int]:
    """GPRs that are routed to serial outputs by a terminal MOV."""
    out_l = int(ports.get("out_l") or 0)
    out_r = int(ports.get("out_r") or 0)
    srcs: set[int] = set()
    for op in machine.ops:
        ins = op["insn"]
        if ins.op != 0x9 or not (ins.alu_dst & 1):
            continue
        if ins.a == out_l:
            srcs.add(ins.b)
        if ins.a == out_r:
            srcs.add(ins.b)
    return sorted(srcs)


def _gpr_written(machine: MachineIR) -> set[int]:
    """GPR indices that receive an ALU or MAC retire during the sample."""
    regs: set[int] = set()
    for op in machine.ops:
        ins = op["insn"]
        mac = op["mac"]
        if ins.op <= 0x7 and (ins.alu_dst & 1) and ins.a < GPR_LIMIT:
            regs.add(ins.a)
        if ins.op == 0x9 and (ins.alu_dst & 1) and ins.a < GPR_LIMIT:
            regs.add(ins.a)
        if mac["dst"] & 1 and mac["c_reg"] < GPR_LIMIT:
            regs.add(mac["c_reg"])
    return regs


MACHINE_FIELDS = ((0xFA, "ccr", "uint32_t"),
                  (0xFB, "cmr", "uint32_t"),
                  (0xF6, "abase", "uint32_t"),
                  (0xF7, "bbase", "uint32_t"))


def _machine_fields(tr: Trace) -> dict[int, tuple[str, Node, str]]:
    """Machine registers that must survive into the next sample."""
    g = tr.graph
    out: dict[int, tuple[str, Node, str]] = {}
    for reg, field, ctype in MACHINE_FIELDS:
        node = getattr(tr, field + "_final")
        if node is None or node is g.leaf(field):
            continue
        if reg == 0xFA and not (tr.has_skip or tr.reads_ccr):
            continue
        if reg == 0xFB and not (tr.has_skip or tr.reads_cmr):
            continue
        out[reg] = (field, node, ctype)
    return out


def _liveness(tr: Trace, machine: MachineIR | None = None):
    """Backward reach from outputs, RAM writes, and any touched GPR."""
    g = tr.graph
    boundary = {n.id for n in tr.boundary_reads}
    base = [n for n in tr.memwrites + [tr.out_l, tr.out_r] if n]
    if tr.dbase_final is not None:
        base.append(tr.dbase_final)
    base.extend(node for _field, node, _ctype in _machine_fields(tr).values())
    if tr.reads_mac or tr.writes_macl:
        base.append(tr.macovf_final)
    if machine is not None:
        seeds = _serial_mov_sources(machine, tr.program.ports)
        for reg in _gpr_upstream(machine, seeds):
            final = tr.regs_final.get(reg)
            if final is not None:
                base.append(final)
        for reg in _gpr_written(machine):
            final = tr.regs_final.get(reg)
            if final is not None:
                base.append(final)
    stores: dict[int, Node] = {}
    mac_store = False
    live = {i for i in g.reach(base) if i not in boundary}
    while True:
        grew = False
        for reg, node in tr.regs_in.items():
            final = tr.regs_final.get(reg)
            if (node.id in live and final is not None and final is not node
                    and reg not in stores):
                stores[reg] = final
                grew = True
        if (tr.mac_in.id in live and not mac_store
                and tr.mac_final is not tr.mac_in):
            mac_store = True
            grew = True
        if not grew:
            break
        roots = base + list(stores.values())
        if mac_store:
            roots.append(tr.mac_final)
        live = {i for i in g.reach(roots) if i not in boundary}
    return live, stores, mac_store


class _Writer:
    def __init__(self, tr: Trace, live: set, stores, mac_store: bool,
                 field_of):
        self.tr, self.live = tr, live
        self.stores, self.mac_store = stores, mac_store
        self.macovf_store = bool(tr.reads_mac or tr.writes_macl)
        self.field_of = field_of
        self.mem = tr.program.memory
        self.ren: dict[int, str] = {}
        self.prologue: list[str] = []
        self.body: list[str] = []
        self.temp_count = 0
        self.last_slot = None
        self.used_ops: set[str] = set()

    def lit(self, v: int) -> str:
        if not -0x80000000 <= v <= 0x7FFFFFFF:
            return "%dLL" % v if v >= 0 else "(%dLL)" % v
        return str(v) if v >= 0 else "(%d)" % v

    def expr(self, n: Node) -> str:
        a = [self.ren[x.id] for x in n.args]
        op = n.op
        if op == "add_sat":
            return "sat24(%s + %s)" % (a[0], a[1])
        if op == "sub_sat":
            return "sat24(%s - %s)" % (a[0], a[1])
        if op == "add":
            return "wrap24(%s + %s)" % (a[0], a[1])
        if op == "sub":
            return "wrap24(%s - %s)" % (a[0], a[1])
        if op in ("and", "or", "xor"):
            sym = {"and": "&", "or": "|", "xor": "^"}[op]
            return "(%s %s %s)" % (a[0], sym, a[1])
        if op == "abs":
            return "abs24(%s)" % a[0]
        if op in ("asl2", "asl8"):
            return "asl_sat(%s, %d)" % (a[0], 4 if op == "asl2" else 256)
        if op == "shl15":
            return "(int32_t)(((uint32_t)%s << 15) & 0x7FFFFFu)" % a[0]
        if op == "qmax":
            return "wrap24(0x7FFFFF - %s)" % a[0]
        if op == "ror1":
            return "(%s >> 1)" % a[0]
        if op == "mach":
            return "mach(%s)" % a[0]
        if op == "macl":
            return "macl(%s)" % a[0]
        if op == "macl_r":
            return "macl_read(%s, %s)" % (a[0], a[1])
        if op == "mach_r":
            return "mach_read(%s, %s)" % (a[0], a[1])
        if op == "macovf":
            return "macovf(%s)" % a[0]
        if op == "maclwr":
            return "maclwr(%s, %s)" % (a[0], a[1])
        if op == "s24":
            return "s24(%s)" % a[0]
        if op == "u24":
            return "((uint32_t)%s & 0xFFFFFFu)" % a[0]
        if op == "nz":
            return "((%s) != 0)" % a[0]
        if op == "min2":
            return "((%s) > 2 ? 2 : (%s))" % (a[0], a[0])
        if op == "ge2":
            return "((%s) >= 2)" % a[0]
        if op == "sertrunc":
            return "(%s & -256)" % a[0]
        if op == "sra8":
            return "(%s >> 8)" % a[0]
        if op == "sra16":
            return "(%s >> 16)" % a[0]
        if op == "shl16":
            return "((int32_t)(((uint32_t)%s & 0xFFu) << 16))" % a[0]
        if op == "and_fc":
            return "(%s & 0xFC)" % a[0]
        if op == "and_f8":
            return "(%s & 0xF8)" % a[0]
        if op == "select":
            return "(%s ? %s : %s)" % (a[0], a[1], a[2])
        if op == "select64":
            return "(%s ? %s : %s)" % (a[0], a[1], a[2])
        if op == "skipcond":
            return "skip_cond(%s, %s)" % (a[0], a[1])
        if op == "aluflags":
            return "alu_flags(0x%X, %s, %s, %s)" % (n.imm, a[0], a[1], a[2])
        if op == "macwr":
            return "macwr(%s, %s)" % (a[0], a[1])
        if op == "mac":
            text = "(int64_t)%s * %s * %d" % (a[0], a[1], 1 << n.imm)
            return "(%s + %s)" % (text, a[2]) if len(a) == 3 else "(%s)" % text
        if op == "addr":
            return "ram_addr(%s, %s)" % (a[0], a[1])
        if op == "taddr":
            return "tab_addr(%s, %s)" % (a[0], a[1])
        raise CompilerError("flow emitter: no C form for op %r" % op)

    def stmt(self, n: Node, text: str) -> None:
        if n.slot != self.last_slot:
            self.last_slot = n.slot
            self.body.append("/* slot %d */" % n.slot)
        self.body.append(text)

    def temp(self, ctype: str) -> str:
        self.temp_count += 1
        return "v%d" % self.temp_count

    def run(self) -> None:
        g = self.tr.graph
        uses: Counter = Counter()
        for n in g.nodes:
            if n.id in self.live:
                for x in n.args:
                    uses[x.id] += 1
        for n in list(self.stores.values()) + [self.tr.out_l, self.tr.out_r]:
            if n is not None:
                uses[n.id] += 1
        if self.mac_store:
            uses[self.tr.mac_final.id] += 1
        if self.macovf_store:
            uses[self.tr.macovf_final.id] += 1
        uses[self.tr.dbase_final.id] += 1
        for _mfield, mnode, _mctype in _machine_fields(self.tr).values():
            uses[mnode.id] += 1

        for n in g.nodes:
            if n.id not in self.live:
                continue
            op = n.op
            if uses[n.id] == 0 and op not in ("memwr",):
                continue
            self.used_ops.add(op)
            if op == "const":
                self.ren[n.id] = self.lit(n.imm)
            elif op == "in":
                name = "i_" + self.field_of(n.imm)
                self.prologue.append("int32_t %s = e->%s;"
                                     % (name, self.field_of(n.imm)))
                self.ren[n.id] = name
            elif op == "host":
                name = "h_" + n.imm
                self.prologue.append("const int32_t %s = host_in(in_%s);"
                                     % (name, n.imm))
                self.ren[n.id] = name
            elif op in ("dbase", "abase", "bbase", "ccr", "cmr"):
                self.prologue.append("const uint32_t %s = e->%s;" % (op, op))
                self.ren[n.id] = op
            elif op == "macin":
                self.prologue.append("const int64_t i_mac = e->mac;")
                self.ren[n.id] = "i_mac"
            elif op == "macovfin":
                self.prologue.append("const int32_t i_macovf = e->macovf;")
                self.ren[n.id] = "i_macovf"
            elif op == "memrd":
                name = self.temp("word")
                self.stmt(n, "int32_t %s = e->mem[%s] * 256;"
                          % (name, self.ren[n.args[0].id]))
                self.ren[n.id] = name
            elif op == "memwr":
                self.stmt(n, "e->mem[%s] = (int16_t)%s;"
                          % (self.ren[n.args[0].id], self.ren[n.args[1].id]))
            elif op == "memrd_b":
                raise CompilerError("a boundary RAM read is live")
            else:
                text = self.expr(n)
                if uses[n.id] > 1 or len(text) > EXPR_CAP:
                    ctype = CTYPES[_ctype(n)]
                    name = self.temp(ctype)
                    self.stmt(n, "%s %s = %s;" % (ctype, name, text))
                    self.ren[n.id] = name
                else:
                    self.ren[n.id] = text if text.startswith(("(", "sat24(",
                                                                 "wrap24(", "mach(",
                                                                 "macwr(", "ram_addr(",
                                                                 "tab_addr(",
                                                                 "abs24(", "asl_sat("))\
                        else "(%s)" % text

    def epilogue(self) -> list[str]:
        mem = self.mem
        inc = 1 << int(mem["memshift"])
        dl = int(mem["dlength"]) & 0xFFFFFF
        out = ["/* sample-boundary state, DBASE and outputs */"]
        for reg in sorted(self.stores):
            out.append("e->%s = %s;" % (self.field_of(reg),
                                         self.ren[self.stores[reg].id]))
        if self.mac_store and self.tr.mac_final.id in self.ren:
            out.append("e->mac = %s;" % self.ren[self.tr.mac_final.id])
        if self.macovf_store and self.tr.macovf_final.id in self.ren:
            out.append("e->macovf = %s;" % self.ren[self.tr.macovf_final.id])
        dbase = self.ren[self.tr.dbase_final.id]
        out.append("e->dbase = %s < 0x%Xu ? 0x%Xu : %s - 0x%Xu;"
                   % (dbase, inc, dl, dbase, inc))
        for reg, (_field, node, _ctype) in sorted(_machine_fields(self.tr).items()):
            out.append("e->%s = %s;" % (_field, self.ren[node.id]))
        left = self.ren[self.tr.out_l.id]
        right = self.ren[self.tr.out_r.id] if self.tr.out_r else left
        out.append("if (out_l) *out_l = host_out(%s);" % left)
        out.append("if (out_r) *out_r = host_out(%s);" % right)
        return out


def _ctype(n: Node) -> str:
    from .graph import CTYPE
    return CTYPE[n.op]


def _helpers(program: ProgramInput, used: set[str]) -> list[str]:
    mem = program.memory
    dl = int(mem["dlength"]) & 0xFFFFFF
    memmask = int(mem["memmask"]) & 0xFFFFFF
    memshift = int(mem["memshift"])
    if (memmask >> memshift) != 0xFFFF:
        raise CompilerError("program %d: unsupported RAM geometry"
                            % program.program)

    def has(*ops):
        return any(o in used for o in ops)

    H: list[str] = []

    def add(*lines):
        H.extend(lines)
        H.append("")

    if has("add_sat", "sub_sat", "asl2", "asl8"):
        add("/* 24-bit words are held sign-extended in int32_t. */",
            "static inline int32_t sat24(int32_t v)",
            "{",
            "    return v > 0x7FFFFF ? 0x7FFFFF : (v < -0x800000 ? -0x800000 : v);",
            "}")
    if has("add", "sub", "qmax"):
        add("static inline int32_t wrap24(int32_t v)",
            "{",
            "    return (int32_t)(((uint32_t)v + 0x800000u) & 0xFFFFFFu) - 0x800000;",
            "}")
    if has("asl2", "asl8"):
        add("static inline int32_t asl_sat(int32_t b, int mul)",
            "{",
            "    int64_t v = (int64_t)b * mul;",
            "    return v > 0x7FFFFF ? 0x7FFFFF : (v < -0x800000 ? -0x800000 : (int32_t)v);",
            "}")
    if has("abs"):
        add("static inline int32_t abs24(int32_t b)",
            "{",
            "    return b < 0 ? ~b : b;",
            "}")
    if has("mach"):
        add("/* MACH destination: raw bits 47..24, sign-extended to a word. */",
            "static inline int32_t mach(int64_t r)",
            "{",
            "    int32_t v = (int32_t)((r >> 24) & 0xFFFFFFu);",
            "    return (v & 0x800000) ? (int32_t)(v | 0xFF000000u) : v;",
            "}")
    if has("macwr"):
        add("/* Write MACH: new high 24 bits, old low 24 bits kept. */",
            "static inline int64_t macwr(int64_t old, int32_t v)",
            "{",
            "    return (int64_t)(((uint64_t)(int64_t)v << 24)",
            "                     | ((uint64_t)old & 0xFFFFFFu));",
            "}")
    if has("maclwr"):
        add("/* Write MACL: new low 24 bits, old high 24 bits kept. */",
            "static inline int64_t maclwr(int64_t old, int32_t v)",
            "{",
            "    uint64_t n = ((uint64_t)old & 0xFFFFFF000000ull)",
            "               | ((uint64_t)((uint32_t)v & 0xFFFFFFu));",
            "    return (int64_t)((n & (1ull << 47)) ? (n | 0xFFFF000000000000ull) : n);",
            "}")
    if has("macl"):
        add("/* MACL: low 24 bits, saturated like es5510.c on accumulator overflow. */",
            "static inline int32_t macl(int64_t r)",
            "{",
            "    int32_t v;",
            "    if (r < -(1LL << 47) || r >= (1LL << 47))",
            "        return r < 0 ? 0 : 0xFFFFFF;",
            "    v = (int32_t)(r & 0xFFFFFF);",
            "    return (v & 0x800000) ? v | (int32_t)0xFF000000u : v;",
            "}")
    if has("macovf"):
        add("/* The es5510.c mac_overflow latch produced by one MAC retire. */",
            "static inline int32_t macovf(int64_t r)",
            "{",
            "    return (r < -(1LL << 47) || r >= (1LL << 47)) ? 1 : 0;",
            "}")
    if has("mach_r"):
        add("/* ALU read of MACH: the latched overflow flag decides saturation. */",
            "static inline int32_t mach_read(int64_t r, int32_t ovf)",
            "{",
            "    if (ovf) return r < 0 ? -0x800000 : 0x7FFFFF;",
            "    return (int32_t)(r >> 24);",
            "}")
    if has("macl_r"):
        add("/* ALU read of MACL: the latched overflow flag decides saturation. */",
            "static inline int32_t macl_read(int64_t r, int32_t ovf)",
            "{",
            "    int32_t v;",
            "    if (ovf) return r < 0 ? 0 : 0xFFFFFF;",
            "    v = (int32_t)(r & 0xFFFFFF);",
            "    return (v & 0x800000) ? v | (int32_t)0xFF000000u : v;",
            "}")
    if has("s24"):
        add("/* 24-bit unsigned state value as a sign-extended word. */",
            "static inline int32_t s24(uint32_t v)",
            "{",
            "    v &= 0xFFFFFFu;",
            "    return (v & 0x800000u) ? (int32_t)(v | 0xFF000000u) : (int32_t)v;",
            "}")
    if has("aluflags"):
        add(
            "/* CCR flags after one ALU operation, matching es5510.c alu_op(). */",
            "static inline int32_t alu_flags(int op, int32_t av, int32_t bv,",
            "                                int32_t flags)",
            "{",
            "    uint32_t a = (uint32_t)av & 0xFFFFFFu;",
            "    uint32_t b = (uint32_t)bv & 0xFFFFFFu;",
            "    uint32_t t, r;",
            "    int ov, neg, less, carry;",
            "    switch (op) {",
            "    case 0x0: case 0x2: {",
            "        uint32_t as = a & 0x800000u, bs = b & 0x800000u, rs;",
            "        r = a + b;",
            "        rs = r & 0x800000u;",
            "        ov = (as == bs) && (as != rs);",
            "        carry = (r & 0x1000000u) != 0;",
            "        neg = rs != 0;",
            "        less = (ov && !neg) || (!ov && neg);",
            "        flags = (flags & ~0xF8u) | (carry ? 0x40 : 0)",
            "              | (neg ? 0x80 : 0)",
            "              | (((r & 0xFFFFFFu) == 0) ? 0x08 : 0)",
            "              | (ov ? 0x20 : 0) | (less ? 0x10 : 0);",
            "        if (op == 0x0 && ov) {",
            "            flags &= ~0x88u;",
            "            if (a & 0x800000u) flags |= 0x80u;",
            "        }",
            "        break;",
            "    }",
            "    case 0x1: case 0x3: case 0x4: {",
            "        uint32_t as = a & 0x800000u, bs = b & 0x800000u, rs;",
            "        r = a + ((~b) & 0xFFFFFFu) + 1u;",
            "        rs = r & 0x800000u;",
            "        ov = (as != bs) && (as != rs);",
            "        carry = (r & 0x1000000u) != 0;",
            "        neg = rs != 0;",
            "        less = (ov && !neg) || (!ov && neg);",
            "        flags = (flags & ~0xF8u) | (carry ? 0x40 : 0)",
            "              | (neg ? 0x80 : 0)",
            "              | (((r & 0xFFFFFFu) == 0) ? 0x08 : 0)",
            "              | (ov ? 0x20 : 0) | (less ? 0x10 : 0);",
            "        if (op == 0x1 && ov) {",
            "            flags &= ~0x88u;",
            "            if (a & 0x800000u) flags |= 0x80u;",
            "        }",
            "        break;",
            "    }",
            "    case 0x5: case 0x6: case 0x7:",
            "        t = (op == 0x5) ? (a & b) : (op == 0x6) ? (a | b) : (a ^ b);",
            "        flags = (flags & ~0x88u)",
            "              | ((t & 0x800000u) ? 0x80 : 0)",
            "              | (((t & 0xFFFFFFu) == 0) ? 0x08 : 0);",
            "        break;",
            "    case 0x8:",
            "        t = (b & 0x800000u) ? (0xFFFFFFu ^ b) : b;",
            "        flags = (flags & ~0xC8u) | ((b & 0x800000u) ? 0x40 : 0)",
            "              | (((t & 0xFFFFFFu) == 0) ? 0x08 : 0);",
            "        break;",
            "    case 0xA: case 0xB: {",
            "        int shift = (op == 0xA) ? 2 : 8;",
            "        uint32_t src = b & 0xFFFFFFu;",
            "        int64_t s = (src & 0x800000u)",
            "            ? (int64_t)(int32_t)(src | 0xFF000000u)",
            "            : (int64_t)(int32_t)src;",
            "        carry = (src >> (24 - shift)) & 1;",
            "        s <<= shift;",
            "        ov = (s > 0x7FFFFFll || s < -0x800000ll);",
            "        t = ov ? ((s < 0) ? 0x800000u : 0x7FFFFFu)",
            "              : ((uint32_t)s & 0xFFFFFFu);",
            "        flags = (flags & ~0xE8u) | (carry ? 0x40 : 0)",
            "              | (ov ? 0x20 : 0) | ((t & 0x800000u) ? 0x80 : 0)",
            "              | ((t == 0) ? 0x08 : 0);",
            "        break;",
            "    }",
            "    case 0xC:",
            "        flags = (flags & ~0xC0u)",
            "              | ((b & 0x800000u) ? 0x40 : 0);",
            "        break;",
            "    case 0xD: {",
            "        uint32_t bs = b & 0x800000u, rs;",
            "        r = 0x7FFFFFu + ((~b) & 0xFFFFFFu) + 1u;",
            "        rs = r & 0x800000u;",
            "        ov = (bs != 0) && (rs == 0);",
            "        carry = (r & 0x1000000u) != 0;",
            "        neg = rs != 0;",
            "        less = (ov && !neg) || (!ov && neg);",
            "        flags = (flags & ~0xF8u) | (carry ? 0x40 : 0)",
            "              | (neg ? 0x80 : 0)",
            "              | (((r & 0xFFFFFFu) == 0) ? 0x08 : 0)",
            "              | (ov ? 0x20 : 0) | (less ? 0x10 : 0);",
            "        break;",
            "    }",
            "    case 0xE:",
            "        flags = (flags & ~0xC0u) | ((b & 0x800000u) ? 0x80 : 0)",
            "              | ((b & 1u) ? 0x40 : 0);",
            "        break;",
            "    default:",
            "        break;",
            "    }",
            "    return flags & 0xF8;",
            "}")
    if has("skipcond"):
        add("/* Skip when (CCR & CMR & FLAG_MASK) != 0, inverted by CMR bit 2. */",
            "static inline int32_t skip_cond(int32_t ccr, int32_t cmr)",
            "{",
            "    int hit = ((ccr & cmr) & 0xF8) != 0;",
            "    return (hit ^ ((cmr & 0x04) != 0)) ? 1 : 0;",
            "}")
    if has("addr"):
        add("/* Delay address: ASUM = offset + DBASE, wrapped at DLENGTH. */",
            "static inline uint32_t ram_addr(int32_t off, uint32_t dbase)",
            "{",
            "    uint32_t a = ((uint32_t)off & 0xFFFFFFu) + dbase;",
            "    if (a > 0x%Xu)" % dl,
            "        a = 0x%Xu ? (a - 0x%Xu) %% 0x%Xu : 0u;" % (dl, dl, dl),
            "    return (a & 0x%Xu) >> %d;" % (memmask, memshift),
            "}")
    if has("taddr"):
        add("/* Table address: ASUM = offset + ABASE/BBASE, masked, no wrap. */",
            "static inline uint32_t tab_addr(int32_t off, int32_t base)",
            "{",
            "    return ((((uint32_t)off & 0xFFFFFFu)",
            "             + ((uint32_t)base & 0xFFFFFFu)) & 0x%Xu) >> %d;"
            % (memmask, memshift),
            "}")
    if has("host"):
        add("/* Host float -> left-justified 16-bit sample as a 24-bit word. */",
            "static inline int32_t host_in(float v)",
            "{",
            "    if (v > 1.0f) v = 1.0f;",
            "    if (v < -1.0f) v = -1.0f;",
            "    return (int32_t)(int16_t)(v * 32767.0f) * 256;",
            "}")
    add("static inline float host_out(int32_t v)",
        "{",
        "    return (float)(int16_t)(v >> 8) / 32768.0f;",
        "}")
    while H and H[-1] == "":
        H.pop()
    return H


def build_flow(program: ProgramInput, machine: MachineIR) -> FlowProgram:
    tr = trace_sample(program, machine)
    live, stores, mac_store = _liveness(tr, machine)
    if _serial_mov_sources(machine, program.ports):
        mac_store = True
    for node in tr.boundary_reads:
        if node.id in live:
            raise CompilerError(
                "program %d: slot %d reads delay RAM through the previous "
                "sample's pipeline state; not supported"
                % (program.program, node.slot))

    names = _parameter_gprs(program)

    def field_of(reg: int) -> str:
        if reg in names:
            return names[reg]
        if reg >= SER_FIRST:
            return "ser%02X" % reg
        return "r%02X" % reg

    w = _Writer(tr, live, stores, mac_store, field_of)
    w.run()
    epilogue = w.epilogue()
    mem = program.memory

    carried = sorted(reg for reg, node in tr.regs_in.items() if node.id in live)
    fields = [("dbase", "uint32_t"), ("abase", "uint32_t"),
              ("bbase", "uint32_t"), ("ccr", "uint32_t"),
              ("cmr", "uint32_t")]
    if mac_store or tr.mac_in.id in live:
        fields.append(("mac", "int64_t"))
    if tr.reads_mac or tr.writes_macl:
        fields.append(("macovf", "int32_t"))
    fields.extend((field_of(reg), "int32_t") for reg in carried)
    fields.append(("mem[65536]", "int16_t"))

    cases = [(reg, field_of(reg)) for reg in carried]
    mem_cases = [(0xFA, "ccr", "flags"), (0xFB, "cmr", "flags"),
                 (0xF6, "abase", "word"), (0xF7, "bbase", "word")]
    body = (list(w.prologue) + ([""] if w.prologue else [])
            + w.body + [""] + epilogue)

    io = dict(inputs=["in_l", "in_r"], outputs=["out_l", "out_r"],
              mode=program.ports.get("mode"), ports=dict(program.ports))
    return FlowProgram(
        program=program,
        c_state_fields=fields,
        c_helpers=_helpers(program, w.used_ops),
        c_statements=body,
        io=io,
        roles={},
        write_cases=cases,
        mem_write_cases=mem_cases,
        dbase_mask=int(mem["memmask"]) & 0xFFFFFF,
        stats=dict(nodes=len(tr.graph.nodes), live=len(live)),
    )
