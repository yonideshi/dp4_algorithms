#!/bin/sh
# native_compiler_gate.sh - acceptance gate for the firmware-to-native compiler.
#
#   * dp4_native_render and dp4_render produce byte-identical WAVs for the
#     clean-room validation corpus (all 44 generated programs; 42/56/57/58
#     have no algorithm-table entry and are checked in record state only), in
#     factory-preset and record states where available, under imp/dc/random
#     sources;
#   * their --dump-gprs output is byte-identical too (loader level, engine
#     independent);
#   * engine_bench --mode compare: sample-by-sample float outputs and every
#     register the native engine holds (parameter GPRs before the first
#     sample, carried state after each sample) are bit-identical to dp4_render;
#   * the registry lists all 62 ROM slots and marks the validation corpus
#     available;
#   * both front ends expose the same CLI surface (--help, --list,
#     --list-params, --set/--raw-values and WAV options), resolve textual
#     program names identically, and agree on parameter dumps.
#
# The native backend is an exact signal-flow realization of the integer
# datapath (no pipeline/FIFO/flag model in the generated code): this gate uses
# cmp and bit-exact comparison, not a tolerance.  Output WAVs live under TMPDIR and are removed on exit.
#
# Run from anywhere:  dp4/tools/verify/native_compiler_gate.sh  (or make check-native)
set -eu

ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
C=$ROOT/dp4/c
BASE=${TMPDIR:-/tmp}
mkdir -p "$BASE"
OUT=$(mktemp -d "$BASE/dp4-native.XXXXXX")
trap 'rm -rf "$OUT"' EXIT HUP INT TERM
SAMPLES=${NATIVE_GATE_SAMPLES:-96000}
# New programs get a shorter exact run by default; override with
# NATIVE_GATE_EXTRA_SAMPLES for a longer soak.
EXTRA_SAMPLES=${NATIVE_GATE_EXTRA_SAMPLES:-4096}
CORE_PROGRAMS="1 2 3 5 10 12 16 21"
ALL_PROGRAMS="1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 19 20 21 22 23 24 25 26 27 28 38 39 40 41 42 45 46 47 48 50 53 54 55 56 57 58 59"
NO_PRESET_PROGRAMS="42 56 57 58"

is_in() {
    case " $2 " in
        *" $1 "*) return 0 ;;
        *) return 1 ;;
    esac
}

fail() { echo "native_compiler_gate: FAIL: $*" >&2; exit 1; }
note() { echo "native_compiler_gate: $*"; }

cd "$C"
make -s dp4_render dp4_native_render engine_bench

# ---- Separation: the native CLI has no ROM/interpreter symbols ------------
if nm -g dp4_native_render | grep -Eq \
    'dp4_rom_|dp4_program_|dp4_preset_|dp4_param_expand|es5510_|dp4_engine_|dp4_frontend_'; then
    fail "dp4_native_render references interpreter/ROM symbols"
fi
note "separation: dp4_native_render has no ROM/interpreter symbols"

# ---- Help surface -----------------------------------------------------------
for bin in dp4_render dp4_native_render; do
    ./$bin --help >"$OUT/help_${bin}.txt" 2>&1 \
        || fail "$bin --help exited non-zero"
    usage_line=$(awk '/^Usage:/ { print; exit }' "$OUT/help_${bin}.txt")
    case "$usage_line" in
        *"$bin"*) ;;
        *) fail "$bin --help does not name the binary in Usage: $usage_line" ;;
    esac
    case "$usage_line" in
        *"Hall Reverb"*) fail "$bin --help names a program instead of the binary: $usage_line" ;;
    esac
    for flag in --in --out --tail --rate --set --list-params --raw-values \
                --program --list --help; do
        grep -q -F -- "$flag" "$OUT/help_${bin}.txt" \
            || fail "$bin --help is missing common flag $flag"
    done
done
note "help: both front ends exit 0, name the binary, and list the common flags"

# ---- Registry inventory ----------------------------------------------------
./dp4_native_render --list >"$OUT/list.txt" 2>&1
entries=$(awk 'NF >= 2 && $1 ~ /^[0-9]+$/ && $1+0 >= 0 && $1+0 < 62 { n++ }
               END { print n+0 }' "$OUT/list.txt")
[ "$entries" -eq 62 ] || fail "registry listed $entries entries, expected 62"

check_available() {
    id=$1; display=$2; slug=$3
    line=$(awk -v id="$id" '$1 == id { print; exit }' "$OUT/list.txt")
    [ -n "$line" ] || fail "program $id missing from --list"
    lower=$(printf '%s\n' "$line" | tr '[:upper:]' '[:lower:]')
    case "$lower" in
        *"$display"*|*"$slug"*) ;;
        *) fail "program $id is not named '$display'/'$slug' in --list: $line" ;;
    esac
    case "$lower" in
        *unavailable*) fail "program $id is marked unavailable: $line" ;;
    esac
    case "$lower" in
        *available*) ;;
        *) fail "program $id has no available status: $line" ;;
    esac
}
check_available 1 "hall reverb" hall_reverb
check_available 2 "large room rev" large_room
check_available 3 "small room rev" small_room_rev
check_available 5 "large plate" large_plate
check_available 10 "dual delay" dual_delay
check_available 12 "parametric eq" parametric_eq
check_available 16 "rotating spkr" rotating_spkr
check_available 21 "8 voice chorus" eight_voice_chorus
for id in $ALL_PROGRAMS; do
    line=$(awk -v id="$id" '$1 == id { print; exit }' "$OUT/list.txt")
    [ -n "$line" ] || fail "program $id missing from --list"
    lower=$(printf '%s\n' "$line" | tr '[:upper:]' '[:lower:]')
    case "$lower" in
        *unavailable*) fail "program $id is marked unavailable: $line" ;;
        *available*) ;;
        *) fail "program $id has no available status: $line" ;;
    esac
done
note "registry: 62 entries, all 44 generated programs available"

# ---- --list parity ----------------------------------------------------------
# Both front ends print ID/Name/Slug/Status columns.  Slice them from the
# header's column positions so a name with spaces stays in the Name field.
list_columns() {
    awk '
        function trim(s) { sub(/^[[:space:]]+/, "", s); sub(/[[:space:]]+$/, "", s); return s }
        /^[[:space:]]*ID[[:space:]]+Name[[:space:]]+Slug[[:space:]]+Status[[:space:]]*$/ {
            name_at = index($0, "Name")
            slug_at = index($0, "Slug")
            status_at = index($0, "Status")
            header = 1
            next
        }
        header && $1 ~ /^[0-9]+$/ {
            id = trim(substr($0, 1, name_at - 1))
            name = trim(substr($0, name_at, slug_at - name_at))
            slug = trim(substr($0, slug_at, status_at - slug_at))
            status = trim(substr($0, status_at))
            print id "|" name "|" slug "|" status
        }
    ' "$1"
}

./dp4_render --list >"$OUT/generic_list.txt" 2>&1
list_columns "$OUT/list.txt" >"$OUT/native_cols.txt"
list_columns "$OUT/generic_list.txt" >"$OUT/generic_cols.txt"
generic_rows=$(awk 'END { print NR+0 }' "$OUT/generic_cols.txt")
native_rows=$(awk 'END { print NR+0 }' "$OUT/native_cols.txt")
[ "$generic_rows" -eq 62 ] || fail "generic --list has $generic_rows rows, expected 62"
[ "$native_rows" -eq 62 ] || fail "native --list has $native_rows rows, expected 62"

cut -d'|' -f1-3 "$OUT/generic_cols.txt" >"$OUT/generic_identity.txt"
cut -d'|' -f1-3 "$OUT/native_cols.txt" >"$OUT/native_identity.txt"
cmp -s "$OUT/generic_identity.txt" "$OUT/native_identity.txt" \
    || fail "--list ID/Name/Slug columns differ between the two front ends"
awk -F'|' '$4 !~ /^interpreter$/ { print }' "$OUT/generic_cols.txt" \
    >"$OUT/bad_generic_status.txt"
[ ! -s "$OUT/bad_generic_status.txt" ] \
    || fail "generic --list has a non-interpreter status: $(cat "$OUT/bad_generic_status.txt")"
awk -F'|' '$4 !~ /^(available|unavailable)$/ { print }' "$OUT/native_cols.txt" \
    >"$OUT/bad_native_status.txt"
[ ! -s "$OUT/bad_native_status.txt" ] \
    || fail "native --list has a non-available/unavailable status: $(cat "$OUT/bad_native_status.txt")"
note "--list parity: 62 rows, identical ID/Name/Slug columns, status vocabularies checked"

# ---- Exact interpreter vs native renders ----------------------------------
for prog in $ALL_PROGRAMS; do
    if is_in "$prog" "$CORE_PROGRAMS"; then
        samples=$SAMPLES
    else
        samples=$EXTRA_SAMPLES
    fi
    if is_in "$prog" "$NO_PRESET_PROGRAMS"; then
        states="record"
    else
        states="preset record"
    fi
    for state in $states; do
        extra=""
        [ "$state" = preset ] && extra="--preset factory"

        for src in imp dc random; do
            tag=${prog}_${state}_${src}
            # shellcheck disable=SC2086  # $extra is empty or one fixed flag
            ./dp4_render --program "$prog" --state "$state" $extra \
                --source "$src" --samples "$samples" --rom-dir "$ROOT" \
                "$OUT/ref_$tag.wav" >"$OUT/ref_$tag.log" 2>&1
            # shellcheck disable=SC2086
            ./dp4_native_render --program "$prog" --state "$state" $extra \
                --source "$src" --samples "$samples" \
                "$OUT/native_$tag.wav" >"$OUT/native_$tag.log" 2>&1
            cmp -s "$OUT/ref_$tag.wav" "$OUT/native_$tag.wav" \
                || fail "program $prog $state/$src WAV differs (not byte-identical)"
        done

        # shellcheck disable=SC2086
        ./dp4_render --program "$prog" --state "$state" $extra --dump-gprs \
            --rom-dir "$ROOT" >"$OUT/gprs_${prog}_${state}.txt" 2>&1
        # shellcheck disable=SC2086
        ./dp4_native_render --program "$prog" --state "$state" $extra --dump-gprs \
            >"$OUT/native_gprs_${prog}_${state}.txt" 2>&1
        cmp -s "$OUT/gprs_${prog}_${state}.txt" \
              "$OUT/native_gprs_${prog}_${state}.txt" \
            || fail "program $prog $state GPR dump differs"
        for src in imp dc random; do
            ./engine_bench --program "$prog" --mode compare --state "$state" \
                --source "$src" --samples "$samples" --rom-dir "$ROOT" \
                >"$OUT/bench_${prog}_${state}_${src}.txt" 2>&1 \
                || fail "program $prog $state/$src engine values/GPRs differ: $(cat "$OUT/bench_${prog}_${state}_${src}.txt")"
        done
        note "program $prog $state: imp/dc/random WAVs, GPR dump, engine values and held GPRs identical"
    done
done

# ---- Textual lookup and ambiguity ------------------------------------------
check_text() {
    prog=$1; spec=$2; idx=$3
    for bin in dp4_render dp4_native_render; do
        if [ "$bin" = dp4_render ]; then rom="--rom-dir $ROOT"; else rom=""; fi
        # shellcheck disable=SC2086
        ./$bin --program "$spec" --state preset --preset factory \
            --dump-gprs $rom \
            >"$OUT/text_${bin}_${prog}_${idx}.txt" 2>&1 \
            || fail "$bin --program '$spec' exited non-zero"
        cmp -s "$OUT/gprs_${prog}_preset.txt" "$OUT/text_${bin}_${prog}_${idx}.txt" \
            || fail "$bin --program '$spec' did not resolve to program $prog"
    done
}
check_text 1 "Hall Reverb" 1
check_text 1 hall_reverb 2
check_text 1 hall-reverb 3
note "program 1: canonical name, slug and normalised lookups agree on both front ends"
check_text 2 "Large Room Rev" 1
check_text 2 large_room 2
check_text 2 large-room-rev 3
note "program 2: canonical name, slug and normalised lookups agree on both front ends"
check_text 3 "Small Room Rev" 1
check_text 3 small_room_rev 2
check_text 3 small-room-rev 3
note "program 3: canonical name, slug and normalised lookups agree on both front ends"
check_text 5 "Large Plate" 1
check_text 5 large_plate 2
check_text 5 large-plate 3
note "program 5: canonical name, slug and normalised lookups agree on both front ends"
check_text 10 "Dual Delay" 1
check_text 10 dual_delay 2
check_text 10 dual-delay 3
note "program 10: canonical name, slug and normalised lookups agree on both front ends"
check_text 21 "8 Voice Chorus" 1
check_text 21 eight_voice_chorus 2
check_text 21 eight-voice-chorus 3
note "program 21: canonical name, slug and normalised lookups agree on both front ends"
check_text 12 "Parametric EQ" 1
check_text 12 parametric_eq 2
check_text 12 parametric-eq 3
note "program 12: canonical name, slug and normalised lookups agree on both front ends"

# "Pitch Shift 2U" is present twice in ROM; a textual lookup must not guess.
for bin in dp4_render dp4_native_render; do
    if [ "$bin" = dp4_render ]; then rom="--rom-dir $ROOT"; else rom=""; fi
    # shellcheck disable=SC2086
    if ./$bin --program "Pitch Shift 2U" --dump-gprs $rom \
            >"$OUT/ambiguous_${bin}.txt" 2>&1; then
        fail "$bin accepted an ambiguous program name"
    fi
    [ -s "$OUT/ambiguous_${bin}.txt" ] \
        || fail "$bin produced no diagnostic for an ambiguous program name"
done
note "ambiguous program name fails clearly on both front ends"

# ---- --list-params and --set parity ----------------------------------------
# Programs 3 and 16 deliberately keep the curated panel labels in the generic
# catalog; the native engines expose the ROM display templates verbatim.  Their
# parameter behavior is covered by the exhaustive adapter gates, so only the
# programs whose metadata is textually identical are compared here.
for prog in 1 2 5 10 12 21; do
    ./dp4_render --program "$prog" --list-params --rom-dir "$ROOT" \
        >"$OUT/params_${prog}_generic.txt" 2>&1 \
        || fail "dp4_render --program $prog --list-params failed"
    ./dp4_native_render --program "$prog" --list-params \
        >"$OUT/params_${prog}_native.txt" 2>&1 \
        || fail "dp4_native_render --program $prog --list-params failed"
    cmp -s "$OUT/params_${prog}_generic.txt" "$OUT/params_${prog}_native.txt" \
        || fail "--list-params differs for program $prog"
done
note "--list-params parity: programs 1/2/5/10/12/21 (3/16 use curated labels)"

# ---- --list-steps parity ---------------------------------------------------
list_steps_check() {
    prog=$1
    name=$2
    ./dp4_render --program "$prog" --list-steps "$name" --rom-dir "$ROOT" \
        >"$OUT/steps_${prog}_generic.txt" 2>&1 \
        || fail "dp4_render --program $prog --list-steps '$name' failed"
    ./dp4_native_render --program "$prog" --list-steps "$name" \
        >"$OUT/steps_${prog}_native.txt" 2>&1 \
        || fail "dp4_native_render --program $prog --list-steps '$name' failed"
    cmp -s "$OUT/steps_${prog}_generic.txt" "$OUT/steps_${prog}_native.txt" \
        || fail "--list-steps differs for program $prog ('$name')"
}
list_steps_check 10 "Left Input Delay Time (fine)"
list_steps_check 12 "Mid1 Fc"
list_steps_check 13 "Speaker Low Pass Cutoff"
list_steps_check 16 "Rotating Speaker Speed"
list_steps_check 17 "Compressor Ratio"
list_steps_check 24 "Left/Right LFO"
list_steps_check 55 "LowPass Fc"
note "--list-steps parity: programs 10/12/13/16/17/24/55"

# ---- --list-presets parity -------------------------------------------------
for prog in $ALL_PROGRAMS; do
    ./dp4_render --program "$prog" --list-presets --rom-dir "$ROOT" \
        >"$OUT/presets_${prog}_generic.txt" 2>&1 \
        || fail "dp4_render --program $prog --list-presets failed"
    ./dp4_native_render --program "$prog" --list-presets \
        >"$OUT/presets_${prog}_native.txt" 2>&1 \
        || fail "dp4_native_render --program $prog --list-presets failed"
    cmp -s "$OUT/presets_${prog}_generic.txt" "$OUT/presets_${prog}_native.txt" \
        || fail "--list-presets differs for program $prog"
done
note "--list-presets parity: all 44 available programs byte-identical"

set_dump() {
    bin=$1; mode=$2
    if [ "$bin" = dp4_render ]; then rom="--rom-dir $ROOT"; else rom=""; fi
    # shellcheck disable=SC2086
    if [ "$mode" = prefix ]; then
        ./$bin --program 1 --state preset --preset factory --dump-gprs \
            $rom --set "Decay=raw:47"
    else
        ./$bin --program 1 --state preset --preset factory --dump-gprs \
            $rom --raw-values --set "Decay=47"
    fi
}
for bin in dp4_render dp4_native_render; do
    for mode in prefix raw_values; do
        set_dump "$bin" "$mode" >"$OUT/set_${bin}_${mode}.txt" 2>&1 \
            || fail "$bin --set ($mode) failed"
    done
done
base="$OUT/set_dp4_render_prefix.txt"
for bin in dp4_render dp4_native_render; do
    for mode in prefix raw_values; do
        cmp -s "$base" "$OUT/set_${bin}_${mode}.txt" \
            || fail "--set parity failed for $bin ($mode)"
    done
done
note "--set parity: raw prefix and --raw-values agree on both front ends"

# Panel, 16-bit and value-table setters through the same block-expansion path.
for spec in "HF Damping=48" "Predelay Time=100" "Decay=2.0"; do
    ./dp4_render --program 1 --state preset --preset factory --dump-gprs \
        --rom-dir "$ROOT" --set "$spec" >"$OUT/set_ref_spec.txt" 2>&1 \
        || fail "dp4_render --set '$spec' failed"
    ./dp4_native_render --program 1 --state preset --preset factory \
        --dump-gprs --set "$spec" >"$OUT/set_native_spec.txt" 2>&1 \
        || fail "dp4_native_render --set '$spec' failed"
    cmp -s "$OUT/set_ref_spec.txt" "$OUT/set_native_spec.txt" \
        || fail "--set parity failed for '$spec'"
done
note "--set parity: panel, word16 and value-table setters agree"

# ---- Tool layout invariants -------------------------------------------------
TOOLS=$ROOT/dp4/tools
if find "$TOOLS" -maxdepth 1 -type f -name '*.py' | grep -q .; then
    fail "dp4/tools/ must contain only CLI family directories and lib/"
fi
if grep -R -n --include='*.py' 'sys\.path\.insert' "$TOOLS/lib"; then
    fail "shared library must not mutate sys.path"
fi
if grep -R -n --include='*.py' -E '(from|import) internal([. ]|$)' "$TOOLS"; then
    fail "stale internal package import"
fi
note "tool layout: CLI families only, library has no path hacks"

note "PASS"
