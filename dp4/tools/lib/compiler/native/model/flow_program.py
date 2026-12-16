"""Stable model-level view of the signal-flow program.

``FlowProgram`` is produced by ``transforms.flow.emit``; this module keeps a
model-facing import path for callers that treat it as compiler output rather
than as part of the flow backend.
"""
from __future__ import annotations

from ..transforms.flow.emit import FlowProgram

__all__ = ["FlowProgram"]
