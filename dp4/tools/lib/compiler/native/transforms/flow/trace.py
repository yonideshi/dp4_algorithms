"""Derive the signal-flow graph of one sample from a decoded record.

The firmware targets a pipelined machine: an operand read in one slot can be
the result retired by the previous slot, a DIL read returns the RAM word issued
two slots earlier, and a RAM write stores a value pushed to the DOL FIFO many
slots before.  Wiring the graph in plain instruction order would change the
audio, so this pass walks one sample once, with values replaced by graph nodes,
and records which node every operand really sees.  The pipeline and FIFO rules
are used here only; the emitted C contains none of them.

Everything in the walk is static for a straight-line, delay-RAM record, so the
result is an ordinary graph.  Anything the walk cannot express exactly raises
``CompilerError`` instead of producing approximate code.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..decode import CompilerError, REG_ZERO, SER_FIRST, SER_LAST
from ...model.ir import MachineIR, ProgramInput
from .graph import ALU_OPS, Graph, Node, sext24

REG_MACL, REG_MAC, REG_DIL = 0xF2, 0xF3, 0xF4
REG_DLENGTH, REG_ABASE, REG_BBASE, REG_DBASE, REG_SIGREG = \
    0xF5, 0xF6, 0xF7, 0xF8, 0xF9
REG_CCR, REG_CMR = 0xFA, 0xFB
FLAG_MASK, FLAG_NOT = 0xF8, 0x04
GPR_LIMIT = 0xC0
CYCLE_READ, CYCLE_WRITE, CYCLE_DUMP = 0, 1, 2


@dataclass
class Ram:
    """A RAM operation issued by one slot (cycle/io from the RC field)."""

    cycle: int
    io: int
    addr: Node | None


@dataclass
class Trace:
    graph: Graph
    program: ProgramInput
    memwrites: list[Node] = field(default_factory=list)
    out_l: Node | None = None
    out_r: Node | None = None
    regs_in: dict[int, Node] = field(default_factory=dict)
    regs_final: dict[int, Node] = field(default_factory=dict)
    mac_in: Node | None = None
    mac_final: Node | None = None
    macovf_in: Node | None = None
    macovf_final: Node | None = None
    boundary_reads: list[Node] = field(default_factory=list)
    # Machine registers whose value can change during the sample.  ``None``
    # means the program never writes that register and it stays at its
    # record-time value.
    dbase_final: Node | None = None
    abase_final: Node | None = None
    bbase_final: Node | None = None
    ccr_final: Node | None = None
    cmr_final: Node | None = None
    has_skip: bool = False
    reads_ccr: bool = False
    reads_cmr: bool = False
    reads_mac: bool = False
    writes_macl: bool = False


def trace_sample(program: ProgramInput, machine: MachineIR) -> Trace:
    g = Graph()
    ops = machine.ops
    n_slots = len(ops)
    mem = program.memory
    ports = program.ports
    out_l_reg = int(ports.get("out_l") or 0)
    out_r_reg = int(ports.get("out_r") or 0)
    shift = int(mem["mulshift"])
    tr = Trace(graph=g, program=program)

    if int(mem["ring_words"]) != 0x10000:
        raise CompilerError("program %d: ring of %d words; the flow backend "
                            "supports the 65536-word ring only"
                            % (program.program, mem["ring_words"]))

    regs: dict[int, Node] = {}
    state = dict(
        dil=g.const(0),
        dlast=g.const(0),
        mac=g.leaf("macin"),
        macovf=g.leaf("macovfin"),
        ccr=g.leaf("ccr"),
        cmr=g.leaf("cmr"),
        dbase=g.leaf("dbase"),
        abase=g.leaf("abase"),
        bbase=g.leaf("bbase"),
        d0=g.const(0),
        d1=g.const(0),
        dcount=g.const(0),
    )
    tr.mac_in = state["mac"]
    tr.macovf_in = state["macovf"]
    tr.has_skip = any(ins.skip for ins in program.instructions)
    tr.reads_ccr = any(REG_CCR in (ins.a, ins.b, ins.c, ins.d)
                       for ins in program.instructions)
    tr.reads_cmr = any(REG_CMR in (ins.a, ins.b, ins.c, ins.d)
                       for ins in program.instructions)
    tr.reads_mac = any(reg in (ins.a, ins.b, ins.c, ins.d)
                       for ins in program.instructions
                       for reg in (REG_MAC, REG_MACL))
    tr.writes_macl = any(
        (ins.alu_dst & 1 and ins.a == REG_MACL) or
        (ins.mac_dst & 1 and ins.c == REG_MACL)
        for ins in program.instructions if ins.op != 0xF)

    # Host samples are written into the input ports before slot 0.
    for role, which in (("in_l", "l"), ("in_r", "r")):
        reg = int(ports.get(role) or 0)
        if reg:
            regs[reg] = g.leaf("host", which)

    def read(reg: int) -> Node:
        if reg == REG_ZERO:
            return g.const(0)
        if reg in regs:
            return regs[reg]
        if reg < GPR_LIMIT or SER_FIRST <= reg <= SER_LAST:
            node = tr.regs_in.get(reg)
            if node is None:
                node = tr.regs_in[reg] = g.leaf("in", reg)
            return node
        if reg == REG_MAC:
            return g.pure("mach_r", state["mac"], state["macovf"])
        if reg == REG_MACL:
            return g.pure("macl_r", state["mac"], state["macovf"])
        if reg == REG_DIL:
            return state["dil"]
        if reg == REG_DLENGTH:
            return g.const(sext24(int(mem["dlength"])))
        if reg == REG_ABASE:
            return g.pure("s24", state["abase"])
        if reg == REG_BBASE:
            return g.pure("s24", state["bbase"])
        if reg == REG_DBASE:
            return g.pure("s24", state["dbase"])
        if reg == REG_SIGREG:
            return g.const(sext24(int(mem["sigreg"])))
        if reg == REG_CCR:
            return g.pure("shl16", state["ccr"])
        if reg == REG_CMR:
            return g.pure("shl16", state["cmr"])
        if reg == 0xFC:
            return g.const(-1)
        if reg == 0xFD:
            return g.const(-0x800000)
        if reg == 0xFE:
            return g.const(0x7FFFFF)
        raise CompilerError("program %d: slot %d reads register %02X, which "
                            "the flow backend does not model"
                            % (program.program, g.slot, reg))

    def write(reg: int, value: Node, cond: Node | None = None) -> None:
        if reg == REG_ZERO:
            return
        if reg < GPR_LIMIT:
            if cond is not None:
                value = g.pure("select", cond, read(reg), value)
            regs[reg] = value
        elif SER_FIRST <= reg <= SER_LAST:
            if cond is not None:
                value = g.pure("select", cond, read(reg), value)
            regs[reg] = g.pure("sertrunc", value)
        elif reg == REG_MAC:
            new = g.pure("macwr", state["mac"], value)
            state["mac"] = new if cond is None else \
                g.pure("select64", cond, state["mac"], new)
            # es5510.c clears the overflow latch on any MACH write.
            state["macovf"] = g.const(0) if cond is None else \
                g.pure("select", cond, state["macovf"], g.const(0))
        elif reg == REG_MACL:
            new = g.pure("maclwr", state["mac"], value)
            state["mac"] = new if cond is None else \
                g.pure("select64", cond, state["mac"], new)
        elif reg == REG_DBASE:
            new = g.pure("u24", value)
            state["dbase"] = new if cond is None else \
                g.pure("select", cond, state["dbase"], new)
        elif reg == REG_ABASE:
            new = g.pure("u24", value)
            state["abase"] = new if cond is None else \
                g.pure("select", cond, state["abase"], new)
        elif reg == REG_BBASE:
            new = g.pure("u24", value)
            state["bbase"] = new if cond is None else \
                g.pure("select", cond, state["bbase"], new)
        elif reg == REG_CCR:
            new = g.pure("and_f8", g.pure("sra16", value))
            state["ccr"] = new if cond is None else \
                g.pure("select", cond, state["ccr"], new)
        elif reg == REG_CMR:
            new = g.pure("and_fc", g.pure("sra16", value))
            state["cmr"] = new if cond is None else \
                g.pure("select", cond, state["cmr"], new)
        else:
            raise CompilerError("program %d: slot %d writes register %02X, "
                                "which the flow backend does not model"
                                % (program.program, g.slot, reg))

    def push(value: Node, skip: Node | None = None) -> None:
        """Push one word into the two-deep DOL FIFO.

        ``skip`` is a runtime predicate: when it is true the instruction was
        skipped and the FIFO keeps its previous contents.  Symbolic updates
        keep the graph straight-line even for conditionally executed pushes.
        """
        word = g.pure("sra8", value)
        count = state["dcount"]
        nonempty = g.pure("nz", count)
        full = g.pure("ge2", count)
        new_d0 = g.pure("select", nonempty,
                        g.pure("select", full, state["d1"], state["d0"]),
                        word)
        new_d1 = g.pure("select", nonempty, word, state["d1"])
        new_count = g.pure("min2", g.pure("add", count, g.const(1)))
        new_last = word
        if skip is not None:
            new_d0 = g.pure("select", skip, state["d0"], new_d0)
            new_d1 = g.pure("select", skip, state["d1"], new_d1)
            new_count = g.pure("select", skip, count, new_count)
            new_last = g.pure("select", skip, state["dlast"], new_last)
        state["d0"], state["d1"] = new_d0, new_d1
        state["dcount"], state["dlast"] = new_count, new_last

    def pop() -> Node:
        count = state["dcount"]
        nonempty = g.pure("nz", count)
        data = g.pure("select", nonempty, state["d0"], state["dlast"])
        state["d0"] = g.pure("select", nonempty, state["d1"], state["d0"])
        state["dcount"] = g.pure(
            "select", nonempty, g.pure("sub", count, g.const(1)), count)
        return data

    def reset_fifo() -> None:
        state["d0"] = state["d1"] = state["dlast"] = g.const(0)
        state["dcount"] = g.const(0)

    def alu(opcode: int, a: Node, b: Node) -> Node | None:
        """Result node of one ALU operation, or None when it has no result."""
        if opcode == 0x4:
            return None
        if opcode == 0x9:
            return b
        if opcode == 0xF:
            return g.const(0)
        name = ALU_OPS.get(opcode)
        if name is None:
            raise CompilerError("program %d: unsupported ALU opcode %X"
                                % (program.program, opcode))
        if opcode <= 0x7:
            return g.pure(name, a, b)
        return g.pure(name, b)

    def check_ram(slot: int, ram: dict) -> None:
        if ram["kind"] not in (0, 1, 2):
            raise CompilerError("program %d: slot %d uses an unsupported RAM "
                                "mode" % (program.program, slot))
        if ram["cycle"] not in (CYCLE_READ, CYCLE_WRITE, CYCLE_DUMP):
            raise CompilerError("program %d: slot %d has RAM cycle %d"
                                % (program.program, slot, ram["cycle"]))

    # The RAM pipeline registers hold the previous two slots' operations.
    # Across the sample boundary they hold the last slots of the previous
    # sample, which are plain reads here; their data would only matter if a
    # DIL consumer in slot 0 or 1 used it, and that is checked after the walk.
    last_a, last_b = ops[-2]["ram"], ops[-1]["ram"]
    for r in (last_a, last_b):
        check_ram(-1, r)
        if r["cycle"] != CYCLE_READ:
            raise CompilerError("program %d: a write issued in the last two "
                                "slots completes in the next sample; not "
                                "supported" % program.program)
    ram_p = Ram(CYCLE_READ, 0, None)      # issued two slots before slot 0
    ram_cur = Ram(CYCLE_READ, 0, None)    # issued one slot before slot 0

    pend_c, pend_d, pend_acc = g.const(0), g.const(0), bool(ops[-1]["mac"]["accumulate"])
    pend_a, pend_b = g.const(0), g.const(0)
    pend_skip: Node | None = None

    for slot, op in enumerate(ops):
        g.slot = slot
        ins = op["insn"]
        ram = op["ram"]
        check_ram(slot, ram)

        # ---- RAM: read for the operation issued two slots ago -------------
        ram_pp, ram_p = ram_p, ram_cur
        if ram_pp.cycle != CYCLE_WRITE:
            if ram_pp.io:
                state["dil"] = g.const(0)
            elif ram_pp.addr is None:
                node = g.effect("memrd_b")
                tr.boundary_reads.append(node)
                state["dil"] = node
            else:
                state["dil"] = g.effect("memrd", ram_pp.addr)
        ram_cur = Ram(ram["cycle"], ram["io"],
                      g.pure("addr", read(slot), state["dbase"])
                      if ram["kind"] == 0 else
                      g.pure("taddr", read(slot),
                             state["abase"] if ram["kind"] == 1
                             else state["bbase"]))

        # ---- skip decision for this slot ----------------------------------
        # ES5510 spec §3.3.3: CCR/CMR written by instruction N-1 are active
        # for the conditional execution of instruction N.  This is evaluated
        # after the previous ALU retires below (which also writes CCR/CMR),
        # while this slot's MAC operands are still fetched before that retire
        # (the spec's one-step ALU -> multiplier rule).
        skip_cur = None

        # ---- retire the previous slot's MAC -------------------------------
        prev = ops[(slot - 1) % n_slots]
        res = g.mac(pend_c, pend_d, state["mac"] if pend_acc else None, shift)
        newovf = g.pure("macovf", res)
        # Spec 3.4: an overflowed accumulator saturates when output on the
        # Z bus (multiplier destination) or read via MACH/MACL as SPRs.
        out = g.pure("mach_r", res, newovf)
        state["mac"] = res if pend_skip is None else \
            g.pure("select64", pend_skip, state["mac"], res)
        state["macovf"] = newovf if pend_skip is None else \
            g.pure("select", pend_skip, state["macovf"], newovf)
        if prev["mac"]["dst"] & 1:
            write(prev["mac"]["c_reg"], out, cond=pend_skip)
        if prev["mac"]["dst"] & 2:
            push(out, skip=pend_skip)

        # ---- issue this slot's MAC ----------------------------------------
        mac = op["mac"]
        pend_c = read(mac["c_reg"]) if mac["src"] == 1 else state["dil"]
        pend_d = read(mac["d_reg"])
        pend_acc = bool(mac["accumulate"])

        # ---- retire the previous slot's ALU -------------------------------
        palu = prev["alu"]
        result = alu(palu["opcode"], pend_a, pend_b)
        if palu["opcode"] == 0x4:
            # CMP: always retires, updates CCR, never writes a destination.
            state["ccr"] = g.pure("aluflags", pend_a, pend_b, state["ccr"],
                                  imm=palu["opcode"])
        else:
            if result is not None:
                if palu["dst"] & 1:
                    write(palu["a_reg"], result, cond=pend_skip)
                if palu["dst"] & 2:
                    push(result, skip=pend_skip)
            # ES5510: a skippable non-CMP instruction never updates CCR, even
            # when its skip condition is false (es5510.c update_ccr).
            if pend_skip is None:
                state["ccr"] = g.pure("aluflags", pend_a, pend_b,
                                      state["ccr"], imm=palu["opcode"])

        # ---- skip decision for this slot (after ALU N-1 retires) ----------
        if ins.skip:
            skip_cur = g.pure("skipcond", state["ccr"], state["cmr"])

        # ---- issue this slot's ALU (END resets the FIFO) ------------------
        alu_op = op["alu"]
        if ins.op == 0xF:
            reset_fifo()
        else:
            if alu_op["two_operand"]:
                pend_a = read(alu_op["a_reg"]) if alu_op["src"] == 1 \
                    else state["dil"]
                pend_b = read(alu_op["b_reg"])
            else:
                pend_b = read(alu_op["b_reg"]) if alu_op["src"] == 1 \
                    else state["dil"]

        pend_skip = skip_cur

        # ---- RAM: the operation issued one slot ago completes --------------
        if ram_p.cycle != CYCLE_READ:
            data = pop()
            if ram_p.cycle == CYCLE_WRITE and not ram_p.io:
                tr.memwrites.append(g.effect("memwr", ram_p.addr, data))

    g.slot = n_slots
    tr.regs_final = dict(regs)
    # Serial outs: use the GPR values at the MOV-to-SER slots after full walk.
    # Only SER ports are matched here; a mailbox output (r82/r83) must be read
    # at the sample boundary instead, or an ordinary MOV into that GPR would
    # be mistaken for a serial write.
    serial_out = [r for r in (out_l_reg, out_r_reg)
                  if SER_FIRST <= r <= SER_LAST]
    if tr.program.ports.get("mode") == "serial" and serial_out:
        for op in ops:
            ins = op["insn"]
            if ins.op != 0x9 or not (ins.alu_dst & 1):
                continue
            if out_l_reg in serial_out and ins.a == out_l_reg \
                    and ins.b in regs:
                tr.out_l = g.pure("sertrunc", regs[ins.b])
            if out_r_reg in serial_out and ins.a == out_r_reg \
                    and ins.b in regs:
                tr.out_r = g.pure("sertrunc", regs[ins.b])
    for role, port in (("out_l", out_l_reg), ("out_r", out_r_reg)):
        if port and getattr(tr, role) is None:
            setattr(tr, role, read(port))
    if tr.out_l is None:
        raise CompilerError("program %d has no left output port"
                            % program.program)
    tr.mac_final = state["mac"]
    tr.macovf_final = state["macovf"]
    tr.dbase_final = state["dbase"]
    tr.abase_final = state["abase"]
    tr.bbase_final = state["bbase"]
    tr.ccr_final = state["ccr"]
    tr.cmr_final = state["cmr"]
    return tr
