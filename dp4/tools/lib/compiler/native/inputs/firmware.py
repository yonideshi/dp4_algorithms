"""Firmware-facing facade for the native compiler.

The modules behind this facade are imported on demand.  Keeping the imports
lazy is what lets ``lib.firmware.params`` and the compiler package import each
other's path definitions without a module-level cycle.  Compiler code should
use this module (or ``lib.firmware.*`` directly) instead of the old top-level
tool modules.
"""
from __future__ import annotations


def params():
    """Return the ``lib.firmware.params`` module."""
    from lib.firmware import params as module
    return module


def vm():
    """Return the ``lib.firmware.vm`` module."""
    from lib.firmware import vm as module
    return module


def sfg():
    """Return the shared program-data module (legacy name)."""
    from lib.compiler import program_data as module
    return module
