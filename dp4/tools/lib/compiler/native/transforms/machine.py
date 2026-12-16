"""Neutral machine IR: decoded fields become explicit datapath operations.

The IR keeps the ES5510's issue/retire shape but stores no opcode dispatch.  A
backend can therefore emit fixed statements per slot while the pipeline pass
retains the proven timing facts.
"""
from __future__ import annotations

from typing import Any

from .decode import CompilerError
from ..model.ir import DecodedInsn, MachineIR


def lower_machine(instructions: tuple[DecodedInsn, ...]) -> MachineIR:
    """Lower decoded words to one generic machine operation per slot."""
    if not instructions:
        raise CompilerError("cannot lower an empty record")
    ops: list[dict[str, Any]] = []
    for ins in instructions:
        if ins.op > 0xF:
            raise CompilerError("slot %d: invalid ALU opcode %d"
                                % (ins.index, ins.op))
        if ins.sel > 0xF:
            raise CompilerError("slot %d: invalid operand selector %d"
                                % (ins.index, ins.sel))
        if ins.rc > 7:
            raise CompilerError("slot %d: invalid RAM control %d"
                                % (ins.index, ins.rc))
        op = dict(
            kind="end" if ins.op == 0xF else "alu_mac",
            slot=ins.index,
            insn=ins,
            ram=dict(
                cycle=ins.cycle,
                io=ins.io,
                kind=ins.kind,
                address_reg=ins.index,
            ),
            mac=dict(
                c_reg=ins.c, d_reg=ins.d,
                src=ins.mac_src, dst=ins.mac_dst,
                accumulate=bool(ins.acc), skippable=bool(ins.skip),
                retire=True,
            ),
            alu=dict(
                a_reg=ins.a, b_reg=ins.b, opcode=ins.op,
                src=ins.alu_src, dst=ins.alu_dst,
                skippable=bool(ins.skip),
                two_operand=ins.op <= 0x7,
                retire=ins.op != 0xF,
            ),
        )
        ops.append(op)
    return MachineIR(ops=ops, decoded=list(instructions))
