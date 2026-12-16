#!/bin/sh
# separation_gate.sh - prove the native library and CLI are ROM-free.
#
#   1. no source under dp4/lib/{src,cli,generated} or any generated engine
#      includes an interpreter header;
#   2. the native archives, shared object and CLI reference no interpreter or
#      ROM symbols (defined or undefined);
#   3. the CLI embeds no ROM file names.
#
# Run from anywhere:  dp4/tools/verify/separation_gate.sh  (or make check-separation)
set -eu

ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
C=$ROOT/dp4/c

fail() { echo "separation_gate: FAIL: $*" >&2; exit 1; }
note() { echo "separation_gate: $*"; }

# ---- 1. Include graph -----------------------------------------------------
INCLUDE_RE='#[[:space:]]*include[[:space:]]*["<]([^">]*/)?(es5510|program|paramvm|engine|program_catalog|frontend|param_desc|rom)\.h[">]'

for dir in "$ROOT/dp4/lib/src" "$ROOT/dp4/lib/cli" "$ROOT/dp4/lib/generated"; do
    [ -d "$dir" ] || fail "missing directory $dir"
    hits=$(grep -R -n -E "$INCLUDE_RE" "$dir" --include='*.c' --include='*.h' || true)
    if [ -n "$hits" ]; then
        echo "$hits" >&2
        fail "interpreter header included from $dir"
    fi
done

alg_hits=$(grep -R -n -E "$INCLUDE_RE" "$ROOT/dp4/algorithms" \
    --include='*.c' --include='*.h' || true)
if [ -n "$alg_hits" ]; then
    echo "$alg_hits" >&2
    fail "interpreter header included from a generated engine"
fi
note "include graph: lib/ and generated engines include no interpreter header"

# ---- 2. Symbols -----------------------------------------------------------
SYM_RE='dp4_rom_|dp4_program_|dp4_preset_|dp4_param_expand|es5510_|dp4_engine_|dp4_frontend_'

check_symbols() {
    file=$1
    mode=$2
    [ -f "$file" ] || fail "missing build output $file (run make lib cli first)"
    if [ "$mode" = dynamic ]; then
        out=$(nm -D "$file" 2>/dev/null || true)
    else
        out=$(nm -g "$file" 2>/dev/null || true)
    fi
    leaked=$(printf '%s\n' "$out" | grep -E "$SYM_RE" || true)
    if [ -n "$leaked" ]; then
        echo "$leaked" >&2
        fail "interpreter/ROM symbol in $file"
    fi
    note "symbols: $(basename "$file") clean"
}

check_symbols "$C/libdp4native.a" static
check_symbols "$C/libdp4native.so.1.0.0" dynamic
check_symbols "$C/libdp4native_presets.a" static
check_symbols "$C/dp4_native_render" static

# ---- 3. No ROM filenames in the CLI ---------------------------------------
if grep -a -q -E 'DP4_V115|DP4_V115_(os|ucode)\.bin' "$C/dp4_native_render"; then
    fail "ROM filename string embedded in dp4_native_render"
fi
note "strings: dp4_native_render names no ROM image"

echo "separation_gate: PASS"
