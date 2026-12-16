"""Signal-flow graph for one DP/4 sample.

Nodes are pure value computations (24-bit words held as sign-extended Python
ints, a 48-bit MAC accumulator held as a Python int) plus a few ordered memory
effects.  Constants fold at construction time and identical pure nodes are
shared, so the graph that reaches the emitter only contains work that can
change an audio sample.

Word conventions (shared with the emitted C):

* a *word* is a 24-bit two's-complement value stored sign-extended, so the
  range is -0x800000..0x7FFFFF;
* the MAC accumulator is the machine's unsaturated guard-extended sum kept in
  a wide integer; ``mach_read`` applies the overflow saturation used for both a
  multiplier destination (C register/DOL) and an ALU read of MACH/MACL, while
  ``mach`` extracts the raw bits 47..24;
* delay RAM words are 16-bit and read back shifted left by 8.
"""
from __future__ import annotations

M24 = 0xFFFFFF
WORD_MIN, WORD_MAX = -0x800000, 0x7FFFFF


def sext24(v: int) -> int:
    v &= M24
    return v - 0x1000000 if v & 0x800000 else v


def sat24(v: int) -> int:
    return WORD_MAX if v > WORD_MAX else (WORD_MIN if v < WORD_MIN else v)


def mach(res: int) -> int:
    """Raw MACH (bits 47..24), sign-extended (no overflow saturation)."""
    return sext24(res >> 24)


def macwr(old: int, v: int) -> int:
    new = ((v & M24) << 24) | (old & M24)
    return new - (1 << 48) if new & (1 << 47) else new


def maclwr(old: int, v: int) -> int:
    new = (old & (M24 << 24)) | (v & M24)
    return new - (1 << 48) if new & (1 << 47) else new


def macl(res: int) -> int:
    """Low 24 bits of the accumulator, saturated exactly like es5510.c."""
    if res < -(1 << 47) or res >= (1 << 47):
        return 0 if res < 0 else M24
    return sext24(res)


def macovf(res: int) -> int:
    """The es5510.c ``mac_overflow`` latch value produced by one MAC retire."""
    return 1 if (res < -(1 << 47) or res >= (1 << 47)) else 0


def mach_read(res: int, ovf: int) -> int:
    """MACH output: the overflow condition saturates the high half."""
    if ovf:
        return WORD_MIN if res < 0 else WORD_MAX
    return res >> 24


def macl_read(res: int, ovf: int) -> int:
    """MACL output: the overflow condition saturates the low half."""
    if ovf:
        return 0 if res < 0 else M24
    return sext24(res)


# op name -> (python evaluator, C result type)
PURE = {
    "add_sat": (lambda a, b: sat24(a + b), "word"),
    "sub_sat": (lambda a, b: sat24(a - b), "word"),
    "add":     (lambda a, b: sext24(a + b), "word"),
    "sub":     (lambda a, b: sext24(a - b), "word"),
    "and":     (lambda a, b: a & b, "word"),
    "or":      (lambda a, b: a | b, "word"),
    "xor":     (lambda a, b: a ^ b, "word"),
    "abs":     (lambda b: ~b if b < 0 else b, "word"),
    "asl2":    (lambda b: sat24(b * 4), "word"),
    "asl8":    (lambda b: sat24(b * 256), "word"),
    "shl15":   (lambda b: ((b & M24) << 15) & 0x7FFFFF, "word"),
    "qmax":    (lambda b: sext24(WORD_MAX - b), "word"),
    "ror1":    (lambda b: b >> 1, "word"),
    "mach":    (mach, "word"),
    "mach_r":  (mach_read, "word"),
    "macl_r":  (macl_read, "word"),
    "macovf":  (macovf, "word"),
    "sertrunc": (lambda v: v & -256, "word"),
    "sra8":    (lambda v: v >> 8, "dol"),
    "sra16":   (lambda v: v >> 16, "dol"),
    "shl16":   (lambda v: (v & 0xFF) << 16, "word"),
    "and_fc":  (lambda v: v & 0xFC, "word"),
    "and_f8":  (lambda v: v & 0xF8, "word"),
    "macwr":   (macwr, "i64"),
    "maclwr":  (maclwr, "i64"),
    "macl":    (macl, "word"),
    "select":  (lambda c, a, b: a if c else b, "word"),
    "select64": (lambda c, a, b: a if c else b, "i64"),
    "nz":      (lambda v: 1 if v else 0, "word"),
    "min2":    (lambda v: 2 if v > 2 else v, "word"),
    "ge2":     (lambda v: 1 if v >= 2 else 0, "word"),
    "u24":     (lambda v: v & M24, "u32"),
    "s24":     (lambda v: sext24(v), "word"),
    "skipcond": (lambda ccr, cmr:
                 1 if ((((ccr & cmr) & 0xF8) != 0) ^ ((cmr & 0x04) != 0))
                 else 0, "word"),
}

# Result C types of the ops that are built by dedicated constructors.
CTYPE = {name: spec[1] for name, spec in PURE.items()}
CTYPE.update({"const": "word", "in": "word", "host": "word", "dbase": "u32",
              "abase": "u32", "bbase": "u32", "ccr": "word", "cmr": "word",
              "dbasew": "word", "macin": "i64", "mac": "i64",
              "macovfin": "word",
              "addr": "u32", "taddr": "u32", "memrd": "word",
              "memrd_b": "word", "aluflags": "word"})

ALU_OPS = {
    0x0: "add_sat", 0x1: "sub_sat", 0x2: "add", 0x3: "sub", 0x5: "and",
    0x6: "or", 0x7: "xor", 0x8: "abs", 0xA: "asl2", 0xB: "asl8",
    0xC: "shl15", 0xD: "qmax", 0xE: "ror1",
}


class Node:
    __slots__ = ("id", "op", "args", "imm", "slot")

    def __init__(self, nid: int, op: str, args: tuple, imm, slot: int):
        self.id, self.op, self.args, self.imm, self.slot = \
            nid, op, args, imm, slot

    def __repr__(self) -> str:  # debugging aid
        return "n%d:%s%s%s" % (self.id, self.op, list(a.id for a in self.args),
                               "" if self.imm is None else "#%r" % (self.imm,))


class Graph:
    def __init__(self) -> None:
        self.nodes: list[Node] = []
        self.slot = -1
        self._cse: dict = {}
        self._inputs: dict = {}

    # -- construction -----------------------------------------------------
    def _new(self, op: str, args: tuple, imm=None) -> Node:
        n = Node(len(self.nodes), op, args, imm, self.slot)
        self.nodes.append(n)
        return n

    def const(self, v: int) -> Node:
        key = ("const", v)
        n = self._cse.get(key)
        if n is None:
            n = self._cse[key] = self._new("const", (), v)
        return n

    @staticmethod
    def is_const(n: Node) -> bool:
        return n.op == "const"

    def leaf(self, op: str, imm=None) -> Node:
        """A boundary input (state register, host sample, DBASE, MAC)."""
        key = (op, imm)
        n = self._inputs.get(key)
        if n is None:
            n = self._inputs[key] = self._new(op, (), imm)
        return n

    def pure(self, op: str, *args: Node, imm=None) -> Node:
        if op in PURE and all(a.op == "const" for a in args):
            return self.const(PURE[op][0](*[a.imm for a in args]))
        key = (op, tuple(a.id for a in args), imm)
        n = self._cse.get(key)
        if n is None:
            n = self._cse[key] = self._new(op, args, imm)
        return n

    def mac(self, c: Node, d: Node, acc: Node | None, shift: int) -> Node:
        """Product (c * d << shift) plus an optional accumulator node."""
        if c.op == "const" and d.op == "const":
            prod = (c.imm * d.imm) << shift
            if acc is None:
                return self.const(prod)
            if acc.op == "const":
                return self.const(prod + acc.imm)
            if prod == 0:
                return acc
        elif (c.op == "const" and c.imm == 0) or \
                (d.op == "const" and d.imm == 0):
            return acc if acc is not None else self.const(0)
        args = (c, d) if acc is None else (c, d, acc)
        key = ("mac", tuple(a.id for a in args), shift)
        n = self._cse.get(key)
        if n is None:
            n = self._cse[key] = self._new("mac", args, shift)
        return n

    def effect(self, op: str, *args: Node, imm=None) -> Node:
        """An ordered node (delay RAM access): never shared or reordered."""
        return self._new(op, args, imm)

    # -- analysis ---------------------------------------------------------
    def reach(self, roots) -> set[int]:
        seen: set[int] = set()
        stack = [r for r in roots]
        while stack:
            n = stack.pop()
            if n.id in seen:
                continue
            seen.add(n.id)
            stack.extend(n.args)
        return seen
