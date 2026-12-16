#!/bin/sh
# program_gate.sh - generic S7 acceptance entry point.
#
# Usage:
#   dp4/tools/verify/program_gate.sh <program>      # id, name, slug or alias
#   dp4/tools/verify/program_gate.sh --list         # supported programs
#   dp4/tools/verify/program_gate.sh all            # every per-program S7 gate
#
# Examples:
#   dp4/tools/verify/program_gate.sh 1
#   dp4/tools/verify/program_gate.sh hall_reverb
#   dp4/tools/verify/program_gate.sh "Large Room Rev"
#   dp4/tools/verify/program_gate.sh 21
#
# The cross-program WAV-input gate (wav_input_gate.sh / make check-wav)
# remains separate.
# Run from anywhere.
set -eu

ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
exec python3 "$ROOT/dp4/tools/verify/program_gate.py" "$@"
