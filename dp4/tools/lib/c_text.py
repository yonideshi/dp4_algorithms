"""Shared C text helpers used by the SFG and native C emitters.

Kept free of firmware and compiler imports so both emitters can use it without
creating an import cycle.
"""
from __future__ import annotations


def c_string(text) -> str:
    """JSON-compatible escaped C string literal from arbitrary metadata."""
    s = "" if text is None else str(text)
    out = ['"']
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif ord(ch) < 32 or ord(ch) == 127:
            out.append("\\x%02X" % ord(ch))
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def comment(text) -> str:
    """Make arbitrary metadata safe to place inside a C block comment."""
    return str(text).replace("*/", "* /")
