#!/usr/bin/env bash
# run_codex_k13.sh -- launch K13 (Stage 3B-0 cleanup, stack gate, wave 49/50, runbook) via codex_task.sh.
#
# Build brief: deliverables are mods/archive/route_f_stage3b0_mod/ plus the built .mod; the tail checks
# that the source contains no geometry-write constant and that the Unicorn selftest passes.
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
DOCS="$REPO/research/deep_analysis"
BRIEF="$DOCS/docs/history/briefs/k13_stage3b0_cleanup.md"
MOD="$DOCS/mods/archive/route_f_stage3b0_mod/build/RouteFStage3B0.mod"
TASK="${CODEX_TASK:-$DOCS/scripts/codex_task.sh}"
LOGDIR="$DOCS/runs/codex"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RUNLOG="$LOGDIR/$STAMP-k13-stage3b0-cleanup.log"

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
    [[ -f "$path" ]] || { say "K13: missing $path"; return 1; }
    got="$(sha256sum "$path" | awk '{print $1}')"
    [[ "$got" == "$want" ]] || { say "K13: digest mismatch for $path"; say "  want $want"; say "  got  $got"; return 1; }
    say "K13: pinned $(basename "$path") ok"
}
check /home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin \
      e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7 || exit 1
check /home/brennan/a7iii/nflasha15_ext/lib/libmpr.so \
      16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d || exit 1

say "K13: launching $(basename "$BRIEF")"
launch="$("$TASK" "$BRIEF" 2>&1)" || {
    say "K13: launch FAILED"; printf '%s\n' "$launch" | tee -a "$RUNLOG"; exit 1; }
printf '%s\n' "$launch" >> "$RUNLOG"
log="$(printf '%s\n' "$launch" | sed -n 's/^log   : //p' | head -1)"
[[ -n "$log" ]] || { say "K13: could not parse log path from codex_task.sh"; exit 1; }
say "K13: log $log"

if (( ASYNC )); then
    say "K13: launched detached; check with scripts/codex_status.sh '$log'"
    exit 0
fi

waited=0
while [[ ! -f "$log.done" ]]; do
    if (( waited >= TIMEOUT )); then
        say "K13: TIMEOUT after ${waited}s"
        exit 1
    fi
    sleep "$POLL"; waited=$(( waited + POLL ))
    (( waited % 900 == 0 )) && say "K13: still running, ${waited}s, $(wc -l < "$log" 2>/dev/null || echo 0) lines"
done

sentinel="$(cat "$log.done")"
say "K13: sentinel says $sentinel"
rc="$(printf '%s\n' "$sentinel" | awk '{print $2}')"
[[ "$rc" == "0" ]] || { say "K13: FAILED (rc=$rc)"; exit 1; }

# ---------------------------------------------------------------------------
# K13 tail checks. The brief's whole point is that K12's digests and selftest
# passed while three defects stood, so check the DEFECTS, not just the build.
# ---------------------------------------------------------------------------
PY="/home/brennan/.venv-a7iii/bin/python"     # the only env with pyelftools AND capstone
S3A_MOD="$DOCS/mods/archive/step3a_dump_mod/build/Step3ADump.mod"
S3A_SRC="$DOCS/mods/archive/step3a_dump_mod/step3a_dump.c"
S3A_BUILD="$DOCS/mods/archive/step3a_dump_mod/build_step3a_dump.py"
S3A_README="$DOCS/mods/archive/step3a_dump_mod/README.md"
REPLY="$DOCS/docs/history/handoffs/OPENGATE_HANDOFF_REPLY40.md"
RUNBOOK="$DOCS/docs/STAGE3B0_OPERATOR_RUNBOOK.md"
fail=0
note() { say "K13: $*"; }
bad()  { say "K13: FAIL  $*"; fail=1; }

[[ -x "$PY" ]] || { bad "missing interpreter $PY"; }

for m in "$MOD" "$S3A_MOD"; do
    if [[ -f "$m" ]]; then
        note "built $(basename "$m") ($(stat -c %s "$m") B, sha256 $(sha256sum "$m" | awk '{print $1}'))"
    else
        bad "missing built $m"
    fi
done

# Task A(1): st3scr must be gone and the array back to 7 entries (3 committed + 4 asked for).
if [[ -f "$S3A_SRC" ]]; then
    if grep -q 'st3scr' "$S3A_SRC"; then bad "st3scr still present in step3a_dump.c (§2.1)"; else note "st3scr removed"; fi
    n="$(grep -oP 'rawblk\[\K[0-9]+(?=\]\s*;|\]\s*$)' "$S3A_SRC" | head -1)"
    decl="$(grep -oP 'rawblk_t\s+rawblk\[\K[0-9]+' "$S3A_SRC" | head -1)"
    note "rawblk array declared as [${decl:-?}] (K12 was [12])"
    [[ "${decl:-12}" == "12" ]] && bad "rawblk still declared [12] - scope not reduced (§2.1)"
    for p in 0x09000d80 0x08700cc0 0x08700d80 0x85d7d4; do
        grep -qi -- "$p" "$S3A_SRC" && bad "step3a_dump.c mentions geometry constant $p"
    done
else
    bad "missing $S3A_SRC"
fi

# Task A(2): the stack gate must now NAME dump_rawblk. This is the blocking defect.
if [[ -f "$S3A_BUILD" ]]; then
    if grep -q 'dump_rawblk' "$S3A_BUILD"; then
        note "stack gate references dump_rawblk (§2.2)"
    else
        bad "build_step3a_dump.py still does not cover dump_rawblk - the 1024 B gate proves nothing (§2.2)"
    fi
    note "re-running the builder's stack gate verbatim"
    if "$PY" -I "$S3A_BUILD" 2>&1 | tee -a "$RUNLOG" | grep -i 'stack verified'; then
        note "stack gate PASSED"
    else
        bad "stack gate did not report 'Stack verified' - see $RUNLOG"
    fi
else
    bad "missing $S3A_BUILD"
fi

# Task A(3): the README must still carry the pre-existing sections K12 deleted.
if [[ -f "$S3A_README" ]]; then
    miss=()
    for s in SFMC_SINGLETON vt_imager_prod bss_cold_tail 988 '--python'; do
        grep -q -- "$s" "$S3A_README" || miss+=("$s")
    done
    if (( ${#miss[@]} )); then bad "README still missing: ${miss[*]} (§2.3)"; else note "README kept all 5 pre-existing markers"; fi
else
    bad "missing $S3A_README"
fi

# Task B: 3B-0 must stay write-free of geometry, and its Unicorn suite must pass.
SRC="$DOCS/mods/archive/route_f_stage3b0_mod/route_f_stage3b0.c"
if [[ -f "$SRC" ]]; then
    bad3b0=0
    for pat in 0x09000d80 0x08700cc0 0x08700d80 0x85d7d4 libmpr; do
        grep -qi -- "$pat" "$SRC" && { bad "route_f_stage3b0.c mentions '$pat'"; bad3b0=1; }
    done
    (( bad3b0 )) || note "3B-0 source mentions no geometry constant or libmpr - good"
else
    bad "missing $SRC"
fi
for t in "$DOCS/mods/archive/route_f_stage3b0_mod/test_route_f_stage3b0_unicorn.py" \
         "$DOCS/mods/archive/step3a_dump_mod/test_step3a_dump_unicorn.py"; do
    if [[ -f "$t" ]]; then
        note "running $(basename "$t")"
        if "$PY" -I "$t" 2>&1 | tee -a "$RUNLOG" | tail -6; then
            note "$(basename "$t") PASSED"
        else
            bad "$(basename "$t") FAILED"
        fi
    else
        bad "missing $t"
    fi
done

# Task C: both wave gates must now exit clean. wave50's baseline was 31 pass / 1 fail.
for w in wave49 wave50; do
    if [[ -f "$DOCS/scripts/$w.py" ]]; then
        note "running $w.py selftest"
        out="$("$PY" -I "$DOCS/scripts/$w.py" selftest 2>&1)"; rc=$?
        printf '%s\n' "$out" >> "$RUNLOG"
        printf '%s\n' "$out" | tail -4 | tee -a "$RUNLOG" >/dev/null
        printf '%s\n' "$out" | grep -qiE 'SELFTEST FAIL|Traceback' && bad "$w.py selftest still failing (rc=$rc) - see $RUNLOG"
        printf '%s\n' "$out" | grep -qiE 'skip' || note "WARNING $w.py output mentions no skipped sessions (§4 wanted them named)"
        printf '%s\n' "$out" | grep -qiE 'SELFTEST (OK|PASS)|all .* passed' && note "$w.py selftest PASSED"
    else
        bad "missing $DOCS/scripts/$w.py"
    fi
done

# Deliverables §5/§6.
[[ -s "$RUNBOOK" ]] && note "runbook written ($(wc -l < "$RUNBOOK") lines)" || bad "missing $RUNBOOK (§5)"
if [[ -s "$REPLY" ]]; then
    note "REPLY40 written ($(wc -l < "$REPLY") lines) - paste to the external model"
else
    bad "missing $REPLY (§6)"
fi

if (( fail )); then
    say "K13: one or more tail checks FAILED - do not arm anything; read $RUNLOG"
    exit 1
fi
say "K13: all tail checks passed"
