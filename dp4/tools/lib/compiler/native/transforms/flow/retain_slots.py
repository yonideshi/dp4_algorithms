"""Firmware slot retention for flow emission: retain all traced work by default.

Only the interior of long runs of provably inert NOP padding may be omitted.
Logic is flow-local (MachineIR + trace); do not import the SFG emitter.
"""
from __future__ import annotations

from ..decode import PATH_REG, REG_ZERO
from ...model.ir import MachineIR
from .trace import Trace

RAM_READ = 0


def trace_slot_effects(tr: Trace) -> dict[int, set[str]]:
    """Effects recorded on each firmware slot during trace_sample."""
    out: dict[int, set[str]] = {}

    def mark(slot: int, kind: str) -> None:
        if slot < 0:
            return
        out.setdefault(slot, set()).add(kind)

    for n in tr.graph.nodes:
        if n.slot >= 0:
            mark(n.slot, n.op)
    for n in tr.memwrites:
        mark(n.slot, "memwr")
    if tr.out_l is not None:
        mark(tr.out_l.slot, "out_l")
    if tr.out_r is not None:
        mark(tr.out_r.slot, "out_r")
    return out


def inert_nop_insn(ins) -> bool:
    """PASS.B padding: op 9, read cycle, all operands REG_ZERO."""
    if ins.op == 0xF:
        return False
    return (
        ins.op == 0x9
        and ins.alu_dst == PATH_REG
        and ins.mac_dst == PATH_REG
        and ins.cycle == RAM_READ
        and ins.a == REG_ZERO
        and ins.b == REG_ZERO
        and ins.c == REG_ZERO
        and ins.d == REG_ZERO
    )


def is_inert_nop_slot(op: dict, effects: set[str]) -> bool:
    """True when a slot is padding with no visible sample effect in the trace."""
    if not inert_nop_insn(op["insn"]):
        return False
    if effects & {"memwr", "memrd", "out_l", "out_r"}:
        return False
    if effects - {"const"}:
        return False
    return True


def dead_interior_slots(inert: list[bool]) -> set[int]:
    """Interior indices of runs of inert slots with length >= 3."""
    dead: set[int] = set()
    n = len(inert)
    i = 0
    while i < n:
        if not inert[i]:
            i += 1
            continue
        j = i
        while j < n and inert[j]:
            j += 1
        if j - i >= 3:
            for k in range(i + 1, j - 1):
                dead.add(k)
        i = j
    return dead


def retained_slots(machine: MachineIR, tr: Trace) -> set[int]:
    """Slot indices whose traced nodes are emitted."""
    effects = trace_slot_effects(tr)
    n = len(machine.ops)
    inert = [
        is_inert_nop_slot(machine.ops[i], effects.get(i, set()))
        for i in range(n)
    ]
    dead = dead_interior_slots(inert)
    return {i for i in range(n) if i not in dead}