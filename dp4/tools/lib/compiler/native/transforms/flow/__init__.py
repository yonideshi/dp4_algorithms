"""Signal-flow native backend.

``trace`` derives the sample's dataflow graph once, ``graph`` folds and shares
nodes, and ``emit`` renders only the live part as straight-line C.  This
package is independent of the SFG emitter: it consumes only the decoded record and
machine IR from ``decode.py`` / ``machine.py``.
"""
from __future__ import annotations

from .emit import FlowProgram, build_flow

__all__ = ["FlowProgram", "build_flow"]
