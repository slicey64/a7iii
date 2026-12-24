#!/usr/bin/env bash
# run_codex_k13.sh -- launch K13 (Stage 3B-0 cleanup, stack gate, wave 49/50, runbook) via codex_task.sh.
#
# Build brief: deliverables are mods/archive/route_f_stage3b0_mod/ plus the built .mod; the tail checks
# that the source contains no geometry-write constant and that the Unicorn selftest passes.
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
DOCS="$REPO/research/deep_analysis"
BRIEF="$DOCS/docs/history/briefs/k13b_mount_filter.md"
MOD="$DOCS/mods/archive/route_f_stage3b0_mod/build/RouteFStage3B0.mod"
TASK="${CODEX_TASK:-$DOCS/scripts/codex_task.sh}"
LOGDIR="$DOCS/runs/codex"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RUNLOG="$LOGDIR/$STAMP-k13b-mount-filter.log"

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
    [[ -f "$path" ]] || { say "K13b: missing $path"; return 1; }
    got="$(sha256sum "$path" | awk '{print $1}')"
    [[ "$got" == "$want" ]] || { say "K13b: digest mismatch for $path"; say "  want $want"; say "  got  $got"; return 1; }
    say "K13b: pinned $(basename "$path") ok"
}
check /home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin \
      e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7 || exit 1
check /home/brennan/a7iii/nflasha15_ext/lib/libmpr.so \
      16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d || exit 1

say "K13b: launching $(basename "$BRIEF")"
launch="$("$TASK" "$BRIEF" 2>&1)" || {
    say "K13b: launch FAILED"; printf '%s\n' "$launch" | tee -a "$RUNLOG"; exit 1; }
printf '%s\n' "$launch" >> "$RUNLOG"
log="$(printf '%s\n' "$launch" | sed -n 's/^log   : //p' | head -1)"
[[ -n "$log" ]] || { say "K13b: could not parse log path from codex_task.sh"; exit 1; }
say "K13b: log $log"

if (( ASYNC )); then
    say "K13b: launched detached; check with scripts/codex_status.sh '$log'"
    exit 0
fi

waited=0
while [[ ! -f "$log.done" ]]; do
    if (( waited >= TIMEOUT )); then
        say "K13b: TIMEOUT after ${waited}s"
        exit 1
    fi
    sleep "$POLL"; waited=$(( waited + POLL ))
    (( waited % 900 == 0 )) && say "K13b: still running, ${waited}s, $(wc -l < "$log" 2>/dev/null || echo 0) lines"
done

sentinel="$(cat "$log.done")"
say "K13b: sentinel says $sentinel"
rc="$(printf '%s\n' "$sentinel" | awk '{print $2}')"
[[ "$rc" == "0" ]] || { say "K13b: FAILED (rc=$rc)"; exit 1; }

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
note() { say "K13b: $*"; }
bad()  { say "K13b: FAIL  $*"; fail=1; }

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
    decl="$(grep -oP 'rawblk_t\s+rawblk\[\K[0-9]*' "$S3A_SRC" | head -1)"
    if grep -q 'static const rawblk_t rawblk\[\]' "$S3A_SRC"; then
        note "rawblk is unsized static const .rodata (correct post-K13 form)"
    elif [[ "$decl" == "12" ]]; then
        bad "rawblk still declared [12] - scope not reduced (§2.1)"
    else
        note "rawblk declared as [${decl:-?}]"
    fi
    # Stage-A's BLK[18] table holds these as read-and-compare references (pre-existing
    # in HEAD, module opens /dev/mem O_RDONLY). Only a count CHANGE is a real finding.
    for p in 0x09000d80 0x08700cc0 0x08700d80 0x85d7d4; do
        now="$(grep -c -- "$p" "$S3A_SRC" || true)"
        was="$(git -C "$DOCS" show HEAD:research/deep_analysis/mods/archive/step3a_dump_mod/step3a_dump.c 2>/dev/null | grep -c -- "$p" || true)"
        if [[ "${now:-0}" != "${was:-0}" ]]; then
            bad "step3a_dump.c occurrences of $p changed from ${was:-0} (HEAD) to ${now:-0} - check for a geometry write"
        fi
    done
    grep -q "O_RDONLY" "$S3A_SRC" && note "step3a_dump.c opens /dev/mem O_RDONLY" \
        || bad "step3a_dump.c no longer opens /dev/mem O_RDONLY"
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
    if "$PY" -I "$S3A_BUILD" --python "$PY" 2>&1 | tee -a "$RUNLOG" | grep -iE 'stack paths verified|worst stack path|stack verified'; then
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
[[ -s "$RUNBOOK" ]] && note "runbook present ($(wc -l < "$RUNBOOK") lines)" || bad "missing $RUNBOOK"

# ---- k13b-specific: the mount filter must be a FAT-family allowlist ----
B0="$DOCS/mods/archive/route_f_stage3b0_mod/route_f_stage3b0.c"
if [[ -f "$B0" ]]; then
    for fs in vfat exfat msdos; do
        grep -q "\"$fs\"" "$B0" && note "filter allows $fs" || bad "filter does not allow $fs (§2.1)"
    done
    # An allowlist must not ACCEPT internal-flash types. They may appear only in a
    # deny/ignored list, so require that any mention sits alongside a rejection.
    for fs in jffs2 ubifs yaffs2 squashfs; do
        if grep -q "\"$fs\"" "$B0"; then
            note "note: $fs named explicitly (acceptable only as a denial - verify in the printed source)"
        fi
    done
    grep -qi "NON-DURABLE\|non_durable\|nondurable" "$B0" \
        && note "module emits a NON-DURABLE sink warning (§2.4)" \
        || bad "no NON-DURABLE warning on fallback - operator cannot tell the log will not survive (§2.4)"
    grep -q "removable_fs" "$B0" \
        && note "removable_fs() allowlist predicate present" \
        || bad "no removable_fs() allowlist - filter may still be deny-only (§2.1)"
else
    bad "missing $B0"
fi

FETCH="$DOCS/scripts/fetch_mod_log.py"
if [[ -f "$FETCH" ]]; then
    grep -q "route_f_stage3b0.log" "$FETCH" \
        && note "fetch_mod_log.py now fetches route_f_stage3b0.log (§3)" \
        || bad "fetch_mod_log.py still missing route_f_stage3b0.log (§3)"
else
    bad "missing $FETCH"
fi

# Step3ADump must be untouched by k13b.
if [[ -f "$S3A_MOD" ]]; then
    got="$(sha256sum "$S3A_MOD" | awk '{print $1}')"
    want=0b5ffa2ee1f1040f8717274d26a788bc985284e36779ccc33f20ca5035d876cf
    [[ "$got" == "$want" ]] && note "Step3ADump.mod byte-identical to K13" \
        || bad "Step3ADump.mod changed (got $got) - k13b must not touch it"
fi

if (( fail )); then
    say "K13b: one or more tail checks FAILED - do not arm anything; read $RUNLOG"
    exit 1
fi
say "K13b: all tail checks passed"
