"""Immutable/mutable IR containers shared by every compiler pass.

These containers feed the flow backend (``flow/``), the C emitter and the
registry generator.  No pass in this package contains an algorithm
or program-number branch.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

COMPILER_VERSION = "dp4-native-0.2"


@dataclass(frozen=True)
class DecodedInsn:
    """One ES5510 48-bit word after field and operand-path decoding."""

    index: int
    raw: tuple[int, ...]
    d: int
    c: int
    b: int
    a: int
    op: int
    sel: int
    rc: int
    acc: int
    skip: int
    alu_src: int
    alu_dst: int
    mac_src: int
    mac_dst: int
    cycle: int
    io: int
    kind: int


@dataclass(frozen=True)
class ProgramInput:
    """All external facts about one program record.

    ``memory`` contains the resolved machine geometry (MEMSIZ, DLENGTH, ...),
    ``ports`` the numeric in_l/in_r/out_l/out_r registers and ``params`` the OS
    parameter records.  ``cfg`` keeps the SFG resolution dictionary so the
    backend can reuse its generic symbol/path conventions.
    """

    program: int
    name: str
    slug: str
    prefix: str
    record_offset: int
    bank: int
    descriptor: int
    param_table: int
    instructions: tuple[DecodedInsn, ...]
    writes: tuple[tuple[int, int], ...]
    memory: dict[str, Any]
    ports: dict[str, int]
    params: tuple[dict[str, Any], ...]
    sha256_record: bytes
    cfg: dict[str, Any]
    dram_dest: int = 0
    dram_init: tuple[int, ...] = ()


@dataclass
class MachineIR:
    """Field-neutral semantic operations, one group per firmware slot."""

    ops: list[dict[str, Any]] = field(default_factory=list)
    decoded: list[DecodedInsn] = field(default_factory=list)
