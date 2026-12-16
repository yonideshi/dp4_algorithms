"""Generic DP/4 firmware -> native DSP compiler.

This package contains only generic machine/model logic.  Program numbers are
inputs, never branches in the compiler.  The two validation programs (1 and 10)
are selected by external CLI/gate code, not by anything in this package.

Public pipeline::

    load_program -> decode_record -> lower_machine -> flow.build_flow
                 -> compile_program (a ``FlowProgram`` for the C emitter)

The flow backend derives the signal-flow graph of one sample and emits only
that; it has no pipeline, FIFO or flag model.  ``evaluate_program`` renders the
same fixed-point datapath as ``dp4_render`` and is used to validate the program
before C emission.
"""
from __future__ import annotations

from .model.ir import (
    COMPILER_VERSION,
    DecodedInsn,
    MachineIR,
    ProgramInput,
)
from .model.flow_program import FlowProgram
from .transforms.decode import (
    CompilerError,
    decode_record,
    expand_preset,
    factory_block,
    load_program,
    preset_block,
)
from .transforms.machine import lower_machine
from .transforms.flow import build_flow
from .transforms.evaluator import evaluate_program


def compile_program(program: int) -> FlowProgram:
    """Compile one ROM program to its signal-flow form."""
    prog = load_program(program)
    decoded = decode_record([ins.raw for ins in prog.instructions])
    machine = lower_machine(decoded)
    return build_flow(prog, machine)


__all__ = [
    "COMPILER_VERSION",
    "CompilerError",
    "DecodedInsn",
    "FlowProgram",
    "MachineIR",
    "ProgramInput",
    "build_flow",
    "compile_program",
    "decode_record",
    "evaluate_program",
    "expand_preset",
    "factory_block",
    "load_program",
    "lower_machine",
    "preset_block",
]
