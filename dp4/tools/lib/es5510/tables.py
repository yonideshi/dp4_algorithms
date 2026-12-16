"""ES5510 operand-select and RAM-control tables.

These mirror the tables in ``dp4/ref/es5510.c`` and are shared by the generic
SFG derivation and the native compiler's record decoder.  No firmware or
compiler imports live here, so it is safe to import from any layer.
"""
from __future__ import annotations

# Operand paths: {alu_src, alu_dst, mac_src, mac_dst}.
PATH_REG, PATH_DELAY, PATH_BOTH = 1, 2, 3

OP_SEL = [
    (PATH_REG, PATH_REG, PATH_REG, PATH_REG),
    (PATH_REG, PATH_REG, PATH_REG, PATH_DELAY),
    (PATH_REG, PATH_REG, PATH_REG, PATH_BOTH),
    (PATH_REG, PATH_REG, PATH_DELAY, PATH_REG),
    (PATH_REG, PATH_REG, PATH_DELAY, PATH_BOTH),
    (PATH_REG, PATH_DELAY, PATH_REG, PATH_REG),
    (PATH_REG, PATH_DELAY, PATH_DELAY, PATH_REG),
    (PATH_REG, PATH_BOTH, PATH_REG, PATH_REG),
    (PATH_REG, PATH_BOTH, PATH_DELAY, PATH_REG),
    (PATH_DELAY, PATH_REG, PATH_REG, PATH_REG),
    (PATH_DELAY, PATH_REG, PATH_REG, PATH_DELAY),
    (PATH_DELAY, PATH_REG, PATH_REG, PATH_BOTH),
    (PATH_DELAY, PATH_REG, PATH_DELAY, PATH_REG),
    (PATH_DELAY, PATH_REG, PATH_DELAY, PATH_BOTH),
    (PATH_DELAY, PATH_BOTH, PATH_REG, PATH_REG),
    (PATH_DELAY, PATH_BOTH, PATH_DELAY, PATH_REG),
]

# RAM control: (cycle, io, kind).
RAM_READ, RAM_WRITE, RAM_DUMP = 0, 1, 2

RAM_TABLE = [
    (RAM_READ, 0, 0), (RAM_WRITE, 0, 0), (RAM_READ, 0, 1), (RAM_WRITE, 0, 1),
    (RAM_READ, 0, 2), (RAM_DUMP, 0, 0), (RAM_READ, 1, 3), (RAM_WRITE, 1, 3),
]
