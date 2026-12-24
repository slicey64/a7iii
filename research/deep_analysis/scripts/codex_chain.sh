#!/usr/bin/env bash
# codex_chain.sh -- run the A -> B -> C codex stages in order, per HANDOFF.md §7a.
#
#   A  docs/history/briefs/a_row19_direct_callers.md       who reads rt_t14[19] for the drive?
#   B  docs/history/briefs/b_sgc1_copy_call_trampoline.md  spec 0x638e482e to install-grade
#   C  docs/history/briefs/c_logging_hook_step2.md         HOOK_PLAN Steps 1+2, the logging hook
#
# The order was A -> C -> B until 2026-12-08; it was swapped to put the spec
# before the build, for three reasons worth keeping:
#
#   1. C already contains its own build review. HOOK_PLAN Step 1, which C
#      builds, runs the stock instruction window in Unicorn as a control and
#      asserts the hooked path matches it. So B-as-audit-of-C duplicated the
#      harness; B-as-spec-before-C duplicates nothing.
#   2. Two of B's answers are design inputs to C: how often the call fires
#      (one scratch slot or a ring?) and the complete register/stack contract
#      the trampoline must preserve. C would otherwise guess both.
#   3. B is allowed to conclude this window should not be the first injection
#      point on this body. Before C that saves C's whole stage; after C we have
#      built something we then should not install. B-first can save C; C-first
#      saves nothing.
#
# This only holds while 0x638e482e is C's likely target. If stage A finds a
# better hook point, B is auditing a window C is not targeting, B becomes an
# independent second candidate, and the B/C order stops mattering -- so decide
# at A. That is what --pause after A is for, and it is the right mode anyway,
# because the stage after A is the one that builds code.
#
# Each stage consumes the previous one's output, so a stage that dies makes the
# rest guesswork -- hence the hard stop on failure below.
#
# WHAT THIS SCRIPT CANNOT DO, and you should not pretend otherwise:
# §7a says "verify, do not relay" -- Claude checks codex's output against the
# firmware before it becomes a finding. An unattended chain runs B and C before
# that verification can happen. The briefs compensate by telling each stage to
# treat the previous reports as [Unverified-prior-stage] and re-derive anything
# load-bearing from av-cam.bin. That is a mitigation, not a substitute. Use
# --pause to stop after each stage for a real verification pass; prefer it when
# the next stage is going to build code.
#
# Usage:
#   ./research/deep_analysis/scripts/codex_chain.sh                 # A, B, C
#   ./research/deep_analysis/scripts/codex_chain.sh --pause         # stop after each stage
#   ./research/deep_analysis/scripts/codex_chain.sh --only B        # one stage
#   ./research/deep_analysis/scripts/codex_chain.sh --from B        # B then C
#   ./research/deep_analysis/scripts/codex_chain.sh --dry-run       # print the plan
#   ./research/deep_analysis/scripts/codex_chain.sh --timeout 7200  # per-stage seconds
#
# Run it detached, because the whole chain takes hours:
#   setsid nohup ./research/deep_analysis/scripts/codex_chain.sh \
#     > research/deep_analysis/runs/codex/chain.out 2>&1 &
#
# Completion detection is the .done sentinel codex_task.sh writes, and ONLY
# that. Do not add process polling: `codex exec` runs inside the long-lived
# `codex app-server` daemon, so there is no per-run process. `pgrep -x codex`
# matches that permanent daemon and `pgrep -f "codex exec"` matches the very
# shell doing the grep. Both have already reported a finished run as running.
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
BRIEFS="$REPO/research/deep_analysis/docs/history/briefs"
DOCS="$REPO/research/deep_analysis"
LOGDIR="$DOCS/runs/codex"
# CODEX_TASK exists so this script's own plumbing can be smoke-tested with a
# stub; leave it unset for real runs.
TASK="${CODEX_TASK:-$DOCS/scripts/codex_task.sh}"

# stage | brief | deliverable the stage must produce
STAGES=(
    "A|$BRIEFS/a_row19_direct_callers.md|$DOCS/docs/ROW19_CALLER_TRACE.md"
    "B|$BRIEFS/b_sgc1_copy_call_trampoline.md|$DOCS/docs/SGC1_TRAMPOLINE_TRACE.md"
    "C|$BRIEFS/c_logging_hook_step2.md|$DOCS/docs/LOGGING_HOOK_DESIGN.md"
)

PAUSE=0 DRY=0 ONLY="" FROM="" TIMEOUT=10800 POLL=30

while (( $# )); do
    case "$1" in
        --pause)    PAUSE=1; shift ;;
        --dry-run)  DRY=1; shift ;;
        --only)     ONLY="${2:-}"; shift 2 ;;
        --from)     FROM="${2:-}"; shift 2 ;;
        --timeout)  TIMEOUT="${2:-}"; shift 2 ;;
        --poll)     POLL="${2:-}"; shift 2 ;;
        -h|--help)  sed -n '2,40p' "${BASH_SOURCE[0]}"; exit 0 ;;
        *)          echo "unknown argument: $1" >&2; exit 2 ;;
    esac
done

CHAIN_STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
CHAIN_LOG="$LOGDIR/$CHAIN_STAMP-chain.log"
mkdir -p "$LOGDIR"

say() { printf '%s  %s\n' "$(date -u +%H:%M:%SZ)" "$*" | tee -a "$CHAIN_LOG"; }

# --- preflight ----------------------------------------------------------------
fail_preflight=0
[[ -x "$TASK" ]] || { echo "missing or not executable: $TASK" >&2; fail_preflight=1; }
command -v codex >/dev/null || { echo "codex not on PATH" >&2; fail_preflight=1; }
for entry in "${STAGES[@]}"; do
    IFS='|' read -r name brief _ <<< "$entry"
    [[ -f "$brief" ]] || { echo "stage $name: brief not found: $brief" >&2; fail_preflight=1; }
done
if [[ -n "$ONLY$FROM" ]]; then
    for want in $ONLY $FROM; do
        case "$want" in A|B|C) ;; *) echo "not a stage: $want (use A, B or C)" >&2; fail_preflight=1 ;; esac
    done
fi
(( fail_preflight )) && exit 2

# A camera plugged in is fine -- no stage touches it -- but say so once, because
# every brief tells codex to leave it alone and the operator should know we know.
if command -v lsusb >/dev/null && lsusb 2>/dev/null | grep -qi sony; then
    say "note  : a Sony USB device is present. No stage touches the camera; the briefs forbid it."
fi

say "chain : A -> B -> C   (spec before build; swapped 2026-12-08)"
say "repo  : $REPO at HEAD $(git -C "$REPO" rev-parse --short HEAD 2>/dev/null || echo unknown)"
say "log   : $CHAIN_LOG"
(( PAUSE )) && say "mode  : --pause, stopping after each stage for verification"
say "limit : ${TIMEOUT}s per stage, polling every ${POLL}s"

# --- stage selection ----------------------------------------------------------
started=0
PLAN=()
for entry in "${STAGES[@]}"; do
    IFS='|' read -r name _ _ <<< "$entry"
    if [[ -n "$ONLY" ]]; then
        [[ "$name" == "$ONLY" ]] && PLAN+=("$entry")
        continue
    fi
    if [[ -n "$FROM" && $started -eq 0 ]]; then
        [[ "$name" == "$FROM" ]] && started=1 || continue
    fi
    PLAN+=("$entry")
done

if (( ${#PLAN[@]} == 0 )); then say "nothing to run"; exit 2; fi

if (( DRY )); then
    for entry in "${PLAN[@]}"; do
        IFS='|' read -r name brief deliv <<< "$entry"
        say "would run stage $name: $(basename "$brief") -> $(basename "$deliv")"
    done
    exit 0
fi

# --- one stage ----------------------------------------------------------------
# Returns 0 only if the sentinel appeared AND the deliverable exists AND the log
# does not look truncated. Anything else is a failure the chain stops on.
run_stage() {
    local name="$1" brief="$2" deliv="$3"
    local deliv_before="absent"
    [[ -f "$deliv" ]] && deliv_before="$(stat -c %Y "$deliv")"

    say "stage $name: launching $(basename "$brief")"
    local launch log
    launch="$("$TASK" "$brief" 2>&1)" || { say "stage $name: launch FAILED"; printf '%s\n' "$launch" | tee -a "$CHAIN_LOG"; return 1; }
    printf '%s\n' "$launch" | tee -a "$CHAIN_LOG" >/dev/null
    log="$(printf '%s\n' "$launch" | sed -n 's/^log   : //p' | head -1)"
    if [[ -z "$log" ]]; then say "stage $name: could not parse the log path from codex_task.sh"; return 1; fi
    say "stage $name: log $(basename "$log")"

    # Wait on the sentinel. codex_task.sh writes "$log.done" when the run returns.
    local waited=0
    while [[ ! -f "$log.done" ]]; do
        if (( waited >= TIMEOUT )); then
            say "stage $name: TIMEOUT after ${waited}s with no .done sentinel"
            say "stage $name: log is $(wc -l < "$log" 2>/dev/null || echo 0) lines, last write $(( $(date +%s) - $(stat -c %Y "$log" 2>/dev/null || date +%s) ))s ago"
            say "stage $name: check with scripts/codex_status.sh '$log' before assuming it died"
            return 1
        fi
        sleep "$POLL"
        waited=$(( waited + POLL ))
        if (( waited % 900 == 0 )); then
            say "stage $name: still running, ${waited}s elapsed, $(wc -l < "$log" 2>/dev/null || echo 0) log lines"
        fi
    done

    local sentinel; sentinel="$(cat "$log.done")"
    say "stage $name: sentinel says $sentinel"
    # "exit N at <time>"; a non-zero N is codex failing, not the task answering "no".
    local rc; rc="$(printf '%s\n' "$sentinel" | awk '{print $2}')"
    if [[ "$rc" != "0" ]]; then say "stage $name: codex exited $rc -- FAILED"; return 1; fi

    # The deliverable. A stage that answers "no" still writes its report, so a
    # missing file means the run did not finish its job, whatever it exited.
    if [[ ! -f "$deliv" ]]; then
        say "stage $name: FAILED -- deliverable missing: $deliv"
        return 1
    fi
    if [[ "$deliv_before" != "absent" && "$(stat -c %Y "$deliv")" == "$deliv_before" ]]; then
        say "stage $name: FAILED -- deliverable $(basename "$deliv") was not rewritten (stale from an earlier run)"
        return 1
    fi
    say "stage $name: wrote $(basename "$deliv") ($(wc -l < "$deliv") lines)"

    # Cheap honesty checks on the report. These do not judge the firmware claims
    # -- that is Claude's job -- they only catch a report that skipped the rules.
    grep -q 'Proven-from-firmware\|Inferred' "$deliv" \
        || say "stage $name: WARNING -- no evidence tags in the report; §7a labelling was skipped"
    grep -qi 'PASS' "$log" || say "stage $name: WARNING -- no PASS lines in the log; check the gate suite ran"
    if grep -qi 'FAIL' "$log"; then
        say "stage $name: WARNING -- the log contains FAIL. Read it before trusting the report:"
        grep -in 'FAIL' "$log" | head -5 | tee -a "$CHAIN_LOG"
    fi
    if ! git -C "$REPO" diff --quiet || [[ -n "$(git -C "$REPO" status --porcelain)" ]]; then
        say "stage $name: working tree touched (expected; Claude reviews and commits):"
        git -C "$REPO" status --porcelain | sed 's/^/          /' | tee -a "$CHAIN_LOG"
    fi
    # A stage must not commit; §7a reserves that for Claude. Catch it loudly.
    local head_now; head_now="$(git -C "$REPO" rev-parse --short HEAD)"
    if [[ "$head_now" != "$CHAIN_HEAD" ]]; then
        say "stage $name: WARNING -- HEAD moved $CHAIN_HEAD -> $head_now. A stage committed; it was told not to."
    fi
    return 0
}

# --- the chain ----------------------------------------------------------------
CHAIN_HEAD="$(git -C "$REPO" rev-parse --short HEAD 2>/dev/null || echo unknown)"
DONE_STAGES=()
for i in "${!PLAN[@]}"; do
    IFS='|' read -r name brief deliv <<< "${PLAN[$i]}"

    if ! run_stage "$name" "$brief" "$deliv"; then
        say "chain : STOPPED at stage $name. Later stages read this one's report, so"
        say "chain : running them now would be guesswork. Fix or rerun with --from $name."
        (( ${#DONE_STAGES[@]} )) && say "chain : completed before the stop: ${DONE_STAGES[*]}"
        exit 1
    fi
    DONE_STAGES+=("$name")

    if (( i < ${#PLAN[@]} - 1 )); then
        IFS='|' read -r next_name _ _ <<< "${PLAN[$((i+1))]}"
        if (( PAUSE )); then
            say "chain : stage $name done. Paused before $next_name, as asked."
            say "chain : verify $(basename "$deliv") against av-cam.bin, then: $0 --from $next_name"
            exit 0
        fi
        say "chain : stage $name done, starting $next_name. Its report is UNVERIFIED;"
        say "chain : $next_name was told to re-derive anything load-bearing from the firmware."
    fi
done

say "chain : all stages finished: ${DONE_STAGES[*]}"
say "chain : nothing is a finding yet. Next, by §7a:"
say "chain :   1. verify each report against av-cam.bin -- do not relay"
say "chain :   2. check the gate counts yourself; codex has twice reported them wrong"
say "chain :   3. only then commit, and only what verification survived"
say "chain : reports: $DOCS/docs/ROW19_CALLER_TRACE.md, SGC1_TRAMPOLINE_TRACE.md, LOGGING_HOOK_DESIGN.md"
say "chain : no camera action is authorised by any of this. The operator decides that."
