#!/usr/bin/env bash
# run_codex_k13.sh -- launch K13 (Stage 3B-0 cleanup, stack gate, wave 49/50, runbook) via codex_task.sh.
#
# Build brief: deliverables are mods/archive/route_f_stage3b0_mod/ plus the built .mod; the tail checks
# that the source contains no geometry-write constant and that the Unicorn selftest passes.
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
DOCS="$REPO/research/deep_analysis"
BRIEF="$DOCS/docs/history/briefs/k14_route_f_stage3b1.md"
MOD="$DOCS/mods/archive/route_f_stage3b1_mod/build/RouteFStage3B1.mod"
TASK="${CODEX_TASK:-$DOCS/scripts/codex_task.sh}"
LOGDIR="$DOCS/runs/codex"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RUNLOG="$LOGDIR/$STAMP-k14-route-f-stage3b1.log"

ASYNC=0 TIMEOUT=14400 POLL=30
while (( $# )); do
    case "$1" in
        --async)   ASYNC=1; shift ;;
        --timeout) TIMEOUT="${2:-}"; shift 2 ;;
        --poll)    POLL="${2:-}"; shift 2 ;;
        *)         echo "unknown argument: $1" >&2; exit 2 ;;
    esac
done

mkdir -p "$LOGDIR"
say() { printf '%s  %s\n' "$(date -u +%H:%M:%SZ)" "$*" | tee -a "$RUNLOG"; }

[[ -x "$TASK" ]] || { echo "missing or not executable: $TASK" >&2; exit 2; }
[[ -f "$BRIEF" ]] || { echo "missing brief: $BRIEF" >&2; exit 2; }
command -v codex >/dev/null || { echo "codex not on PATH" >&2; exit 2; }

# Pin the binaries the brief depends on before spending a run on them.
check() {
    local path="$1" want="$2" got
    [[ -f "$path" ]] || { say "K14: missing $path"; return 1; }
    got="$(sha256sum "$path" | awk '{print $1}')"
    [[ "$got" == "$want" ]] || { say "K14: digest mismatch for $path"; say "  want $want"; say "  got  $got"; return 1; }
    say "K14: pinned $(basename "$path") ok"
}
check /home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin \
      e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7 || exit 1
check /home/brennan/a7iii/nflasha15_ext/lib/libmpr.so \
      16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d || exit 1

say "K14: launching $(basename "$BRIEF")"
launch="$("$TASK" "$BRIEF" 2>&1)" || {
    say "K14: launch FAILED"; printf '%s\n' "$launch" | tee -a "$RUNLOG"; exit 1; }
printf '%s\n' "$launch" >> "$RUNLOG"
log="$(printf '%s\n' "$launch" | sed -n 's/^log   : //p' | head -1)"
[[ -n "$log" ]] || { say "K14: could not parse log path from codex_task.sh"; exit 1; }
say "K14: log $log"

if (( ASYNC )); then
    say "K14: launched detached; check with scripts/codex_status.sh '$log'"
    exit 0
fi

waited=0
while [[ ! -f "$log.done" ]]; do
    if (( waited >= TIMEOUT )); then
        say "K14: TIMEOUT after ${waited}s"
        exit 1
    fi
    sleep "$POLL"; waited=$(( waited + POLL ))
    (( waited % 900 == 0 )) && say "K14: still running, ${waited}s, $(wc -l < "$log" 2>/dev/null || echo 0) lines"
done

sentinel="$(cat "$log.done")"
say "K14: sentinel says $sentinel"
rc="$(printf '%s\n' "$sentinel" | awk '{print $2}')"
[[ "$rc" == "0" ]] || { say "K14: FAILED (rc=$rc)"; exit 1; }

# ---------------------------------------------------------------------------
# K14 tail checks. 3B-1 is the first build that WRITES geometry, so these
# check the blast radius: what must change, and what must NOT.
# ---------------------------------------------------------------------------
PY="/home/brennan/.venv-a7iii/bin/python"
SRC="$DOCS/mods/archive/route_f_stage3b1_mod/route_f_stage3b1.c"
BUILD="$DOCS/mods/archive/route_f_stage3b1_mod/build_route_f_stage3b1.py"
TEST="$DOCS/mods/archive/route_f_stage3b1_mod/test_route_f_stage3b1_unicorn.py"
FETCH="$DOCS/scripts/fetch_mod_log.py"
RUNBOOK="$DOCS/docs/STAGE3B1_OPERATOR_RUNBOOK.md"
REPLY="$DOCS/docs/history/handoffs/OPENGATE_HANDOFF_REPLY42.md"
S3A_MOD="$DOCS/mods/archive/step3a_dump_mod/build/Step3ADump.mod"
B0_MOD="$DOCS/mods/archive/route_f_stage3b0_mod/build/RouteFStage3B0.mod"
fail=0
note() { say "K14: $*"; }
bad()  { say "K14: FAIL  $*"; fail=1; }

[[ -x "$PY" ]] || bad "missing interpreter $PY"

if [[ -f "$MOD" ]]; then
    note "built $(basename "$MOD") ($(stat -c %s "$MOD") B, sha256 $(sha256sum "$MOD" | awk '{print $1}'))"
else
    bad "missing built $MOD"
fi

# Prior modules must be untouched (§0 scope rule).
check_same() {
    local path="$1" want="$2" label="$3" got
    [[ -f "$path" ]] || { bad "missing $label"; return; }
    got="$(sha256sum "$path" | awk '{print $1}')"
    if [[ "$got" == "$want" ]]; then note "$label byte-identical (unchanged)"
    else bad "$label CHANGED (got $got) - k14 must not touch it"; fi
}
check_same "$S3A_MOD" 0b5ffa2ee1f1040f8717274d26a788bc985284e36779ccc33f20ca5035d876cf "Step3ADump.mod"
check_same "$B0_MOD"  748dcf068310142c882421960f0b80e0607e1491ec859eb61feffbce7c0b8494 "RouteFStage3B0.mod"

if [[ -f "$SRC" ]]; then
    # The 12 pre-verified .rodata targets must all be present.
    missing=0
    for a in 0x63e34058 0x63e340bc 0x63e34120 0x63e34184 0x63e341e8 0x63e3424c \
             0x63e389f0 0x63e38a18 0x63e38a40 0x63e38a68 0x63e38a90 0x63e38ab8; do
        grep -qi -- "$a" "$SRC" || { bad "rodata target $a absent from source (§0.2)"; missing=1; }
    done
    (( missing )) || note "all 12 pre-verified .rodata targets present"

    # Geometry values: the new target must appear; 3456x2160 for ValidSize too.
    grep -qi -- "0x09000d80" "$SRC" && note "writes 0x09000d80 (3456x2304)" || bad "0x09000d80 absent (§2)"
    grep -qi -- "0x08700d80" "$SRC" && note "writes 0x08700d80 (3456x2160 ValidSize)" || bad "0x08700d80 absent (§2)"

    # libmpr: patch 0x85d7d4, and 0x85d7d8 / 0x94d584 must be left alone.
    grep -qi -- "0x85d7d4" "$SRC" && note "patches libmpr 0x85d7d4" || bad "libmpr 0x85d7d4 absent (§0.2)"
    if grep -qiE '0x85d7d8|0x6307f44f' "$SRC"; then
        note "note: 0x85d7d8 named - acceptable ONLY as a must-stay-stock assertion; verify in source"
    fi
    grep -qi -- "0x94d584" "$SRC" && bad "source references 0x94d584 - Wave 83 says leave it untouched"

    # Only FOUR .data pointers: st3vsy must NOT be hooked (Wave 84: dead / 3432 pointless calls).
    for a in 0x64717978 0x64717984 0x64717b64; do
        grep -qi -- "$a" "$SRC" && bad "source hooks $a - §2.1 allows ONLY st3cch[6] 0x64717b58"
    done
    grep -qi -- "0x64717b58" "$SRC" && note "hooks st3cch[6] 0x64717b58 only" || bad "st3cch[6] 0x64717b58 absent (§2.1)"

    # Mount filter must be source-device based now, not type-only.
    for t in mmcblk nflasha proc_mounts_rw; do
        grep -qi -- "$t" "$SRC" && note "mount filter references '$t'" || bad "mount filter missing '$t' (§2.3)"
    done
    grep -qiE 'NON-DURABLE|non_durable' "$SRC" && note "NON-DURABLE path retained" || bad "no NON-DURABLE warning (§2.3)"
else
    bad "missing $SRC"
fi

# Stack gate must name every path.
if [[ -f "$BUILD" ]]; then
    note "re-running the builder's gates verbatim"
    if "$PY" -I "$BUILD" 2>&1 | tee -a "$RUNLOG" | grep -iE 'stack .*verified|worst stack path|largest frame'; then
        note "stack gate reported a result"
    else
        bad "builder produced no stack verdict - see $RUNLOG"
    fi
else
    bad "missing $BUILD"
fi

if [[ -f "$TEST" ]]; then
    note "running $(basename "$TEST")"
    out="$("$PY" -I "$TEST" 2>&1)"; rc=$?
    printf '%s\n' "$out" >> "$RUNLOG"
    printf '%s\n' "$out" | tail -8
    (( rc == 0 )) || bad "Unicorn suite exited rc=$rc"
    printf '%s\n' "$out" | grep -qiE 'nflasha' \
        && note "suite exercises the /dev/nflasha10 rejection case" \
        || bad "suite does not test the /dev/nflasha10 rejection (§3.2)"
    printf '%s\n' "$out" | grep -qiE 'FAIL|Traceback' && bad "Unicorn suite reports a failure"
else
    bad "missing $TEST"
fi

[[ -f "$FETCH" ]] && { grep -q "route_f_stage3b1.log" "$FETCH" \
    && note "fetch_mod_log.py fetches route_f_stage3b1.log" \
    || bad "fetch_mod_log.py missing route_f_stage3b1.log (§3.3)"; } || bad "missing $FETCH"

[[ -s "$RUNBOOK" ]] && note "runbook written ($(wc -l < "$RUNBOOK") lines)" || bad "missing $RUNBOOK (§3.4)"
if [[ -s "$REPLY" ]]; then
    b=$(wc -c < "$REPLY")
    note "REPLY42 written ($b B, $(wc -l < "$REPLY") lines)"
    (( b > 40000 )) && note "WARNING REPLY42 is ${b} B - §4 asked for ~12-14 KB; it may bury its findings"
else
    bad "missing $REPLY (§4)"
fi

if (( fail )); then
    say "K14: one or more tail checks FAILED - do NOT arm on the camera; read $RUNLOG"
    exit 1
fi
say "K14: all tail checks passed"
