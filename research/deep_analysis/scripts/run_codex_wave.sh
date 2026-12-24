#!/usr/bin/env bash
# run_codex_wave.sh - Fail-closed Codex (GPT-6 Luna) + REA + Ghidra 12.2 runner on Linux.
#
# Enforces all guardrails from HANDOFF_ANTIGRAVITY.md §2/§4/§8 and REA skill rules:
#   1. Verifies git branch, clean tree, av-cam.bin SHA-256, Capstone Python, and REA + Ghidra
#      readiness BEFORE launching Codex.
#   2. Automatically wires REA MCP (`mcp_servers.rea`) into `codex exec` via `-c` overrides
#      (without editing ~/.codex/config.toml) pointing at Ghidra 12.2 and the existing
#      a7iii_opengate.gpr project (`av-cam with 0x635c6000 base`), with CLI fallback paths.
#   3. Creates safety git tag `pre-wave-<stamp>` before Codex runs.
#   4. Runs Codex in an isolated process group with a watchdog timeout (kills ONLY Codex's
#      process group, never unrelated python/java processes).
#   5. Runs post-flight validation (never trusts exit code 0 alone): checks selftests,
#      clean tree, forbidden files, and FINDINGS.md non-truncation.
#   6. On any failure/timeout, quarantines partial work to `quarantine/wave-<stamp>` +
#      `failed-<stamp>.patch` and (with --auto-rollback) cleanly resets `deep-analysis`.
#
# Usage:
#   ./research/deep_analysis/scripts/run_codex_wave.sh \
#     --kickoff research/deep_analysis/docs/history/handoffs/codex-kickoff-wave25-vdispatch.txt \
#     --auto-rollback
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DA_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
REPO_ROOT="$(cd "$DA_DIR/../.." && pwd)"

KICKOFF=""
FW="${FW:-$HOME/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin}"
A7III_DIR="${A7III_DIR:-$HOME/a7iii}"
GHIDRA_DIR="${GHIDRA_INSTALL_DIR:-$HOME/ghidra_12.2_PUBLIC_20261016/ghidra_12.2_PUBLIC}"
GHIDRA_PROJECT="${REA_GHIDRA_PROJECT_PATH:-$HOME/a7iii/ghidra_work/a7iii_opengate.gpr}"
GHIDRA_PROGRAM="${REA_GHIDRA_PROGRAM_NAME:-av-cam with 0x635c6000 base}"
PY="${PY:-}"
REA_BIN="${REA_BIN:-}"
MODEL="${CODEX_MODEL:-}"
TIMEOUT_MIN=120
FULL_AUTO=0
ALLOW_DIRTY=0
AUTO_ROLLBACK=0
RUN_DEEPSEEK=0
SKIP_REA_CHECK=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --kickoff)        KICKOFF="$2"; shift 2 ;;
    --fw)             FW="$2"; shift 2 ;;
    --ghidra-dir)     GHIDRA_DIR="$2"; shift 2 ;;
    --ghidra-project) GHIDRA_PROJECT="$2"; shift 2 ;;
    --ghidra-program) GHIDRA_PROGRAM="$2"; shift 2 ;;
    --py)             PY="$2"; shift 2 ;;
    --rea-bin)        REA_BIN="$2"; shift 2 ;;
    --model)          MODEL="$2"; shift 2 ;;
    --timeout-min)    TIMEOUT_MIN="$2"; shift 2 ;;
    --full-auto)      FULL_AUTO=1; shift ;;
    --allow-dirty)    ALLOW_DIRTY=1; shift ;;
    --auto-rollback)  AUTO_ROLLBACK=1; shift ;;
    --run-deepseek)   RUN_DEEPSEEK=1; shift ;;
    --skip-rea-check) SKIP_REA_CHECK=1; shift ;;
    -h|--help)
      sed -n '2,30p' "$0"
      exit 0
      ;;
    *) echo "Unknown arg: $1" >&2; exit 2 ;;
  esac
done

[[ -n "$KICKOFF" ]] || { echo "FATAL: --kickoff is required" >&2; exit 2; }
[[ -f "$KICKOFF" ]] || { echo "FATAL: kickoff not found: $KICKOFF" >&2; exit 2; }
KICKOFF_ABS="$(realpath "$KICKOFF")"

# Resolve Python with capstone on Linux (repo's .venv/ was copied from Windows)
if [[ -z "$PY" ]]; then
  for cand in "$REPO_ROOT/.venv-linux/bin/python3" "$REPO_ROOT/.venv/bin/python3" "$(command -v python3)"; do
    if [[ -x "$cand" ]] && "$cand" -I -c "import capstone" >/dev/null 2>&1; then
      PY="$cand"
      break
    fi
  done
fi
if [[ -z "$PY" ]]; then
  PY="$(command -v python3)"
fi

# Resolve REA binary (installed rea or cached rea-agents@7.0.0)
if [[ -z "$REA_BIN" ]]; then
  if command -v rea >/dev/null 2>&1; then
    REA_BIN="$(command -v rea)"
  else
    REA_CACHE="$(ls -1 $HOME/.npm/_npx/*/node_modules/.bin/rea 2>/dev/null | head -n 1 || true)"
    if [[ -n "$REA_CACHE" && -x "$REA_CACHE" ]]; then
      REA_BIN="$REA_CACHE"
    fi
  fi
fi

STAMP="$(date +%Y%m%d-%H%M%S)"
LOG="$DA_DIR/run-codex-$STAMP.log"
LAST_MSG="$DA_DIR/codex-last-$STAMP.md"
PROMPT_TMP="$(mktemp "/tmp/codex-prompt-$STAMP.XXXXXX")"
GUARD="$DA_DIR/scripts/verify_wave_guard.py"

log() {
  printf '%s  %s\n' "$(date +%H:%M:%S)" "$*" | tee -a "$LOG"
}

cleanup() {
  rm -f "$PROMPT_TMP"
}
trap cleanup EXIT

cd "$REPO_ROOT"

log "=== codex wave start; repo=$REPO_ROOT; kickoff=$KICKOFF_ABS; timeout=${TIMEOUT_MIN}m ==="
log "paths: FW=$FW | GHIDRA=$GHIDRA_DIR | GPR=$GHIDRA_PROJECT | REA=$REA_BIN | PY=$PY"

if [[ "$RUN_DEEPSEEK" -eq 1 && -z "${DEEPSEEK_API_KEY:-}" ]]; then
  log "FATAL: --run-deepseek requires DEEPSEEK_API_KEY"
  exit 2
fi

if [[ -z "${JAVA_HOME:-}" ]] && command -v java >/dev/null 2>&1; then
  JAVA_BIN="$(readlink -f "$(command -v java)")"
  JAVA_HOME="$(dirname "$(dirname "$JAVA_BIN")")"
fi

export FW GHIDRA_INSTALL_DIR="$GHIDRA_DIR"
export REA_GHIDRA_STARTUP_TIMEOUT_MS="${REA_GHIDRA_STARTUP_TIMEOUT_MS:-1800000}"
# NOTE: Do NOT export REA_GHIDRA_PROJECT_PATH / REA_GHIDRA_PROGRAM_NAME globally:
# REA 7.0.0 rejects existing-project mode on raw-binary targets like av-cam.bin.
[[ -n "${JAVA_HOME:-}" ]] && export JAVA_HOME

# 1) Pre-flight verification
PRE_ARGS=(-I "$GUARD" pre --fw "$FW" --py "$PY")
[[ "$ALLOW_DIRTY" -eq 1 ]] && PRE_ARGS+=(--allow-dirty)
if [[ "$SKIP_REA_CHECK" -eq 0 ]]; then
  PRE_ARGS+=(--require-rea --rea-bin "${REA_BIN:-rea}" --ghidra-dir "$GHIDRA_DIR" --ghidra-project "$GHIDRA_PROJECT")
fi

if ! python3 "${PRE_ARGS[@]}" >>"$LOG" 2>&1; then
  log "FATAL: pre-flight guard failed. See $LOG:"
  tail -n 30 "$LOG"
  exit 2
fi

PRE_SHA="$(git -C "$REPO_ROOT" rev-parse HEAD)"
PRE_TAG="pre-wave-$STAMP"
git -C "$REPO_ROOT" tag "$PRE_TAG" "$PRE_SHA"
log "created safety tag $PRE_TAG at $PRE_SHA"

# 2) Build prompt preamble with verified Linux paths + REA instructions
VCD_FW="$A7III_DIR/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/codec/vcd_firmware.bin"
DF_SO="$A7III_DIR/nflasha15_ext/lib/dataflowInfraFramework.so"
LIBMPR_SO="$A7III_DIR/nflasha15_ext/lib/libmpr.so"
{
  cat <<EOF
LOCAL LINUX ENVIRONMENT & REA/GHIDRA PATHS (pre-verified by run_codex_wave.sh):
- Repo root / cwd: $REPO_ROOT  (branch: deep-analysis, base commit: $PRE_SHA)
- Deep-analysis dir: $DA_DIR
- Python executable (ALWAYS invoke with -I): $PY
- Firmware av-cam.bin: $FW
  (SHA-256 verified == e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7)
- Companion firmware / ELF libs:
  - vcd_firmware.bin: $VCD_FW
  - dataflowInfraFramework.so: $DF_SO
  - libmpr.so / nflasha15_ext: $A7III_DIR/nflasha15_ext/
- Ghidra 12.2 install: $GHIDRA_DIR
- Pre-existing Windows Ghidra project (reference only, NOT usable via REA_GHIDRA_PROJECT_PATH):
  - $GHIDRA_PROJECT (program: $GHIDRA_PROGRAM)
  - Note: REA 7.0.0 rejects REA_GHIDRA_PROJECT_PATH on raw-binary targets (av-cam.bin), so
    REA_GHIDRA_PROJECT_PATH is intentionally UNSET for the wired \`rea\` MCP server.
- REA (Reverse Engineer Anything):
  - Skill guide: $HOME/.agents/skills/reverse-engineer-anything/SKILL.md
  - MCP server \`rea\` is wired for this run without REA_GHIDRA_PROJECT_PATH. Open av-cam.bin ONCE
    in the MCP session using:
    \`open_binary(path="$FW", provider_id="ghidra", format="raw-binary", architecture="arm", architecture_variant="armv7e-m", base_address="0x635c6000", entry_point="0x635c6000")\`
  - Expect the FIRST Ghidra operation in the MCP session to take ~7 minutes (~425s) for cold
    auto-analysis; keep using that single open MCP session for all subsequent calls (\`list_procedures\`,
    \`analyze_function\`, \`procedure_pseudo_code\`, \`inspect_analysis_view\`, \`read_bytes\`, etc.).
  - NEVER run repeated one-shot \`rea\` CLI commands on av-cam.bin: each CLI call repeats the ~7m
    cold import (\`--snapshot\` only caches query outputs, not the Ghidra Program), and sandboxed
    CLI calls fail on \`ReaGhidraBridge\` Unix socket bind unless escalated.
  - For standalone ELFs (\`libmpr.so\`, \`dataflowInfraFramework.so\`), use target-free ELF tools
    (\`inspect_native_exports\`, \`inspect_elf_dependencies\`) or a separate target.
  - Always cross-check REA pseudocode against raw \`av-cam.bin\` bytes and cite REA \`evidence_id\`s.
- Post-run guard will verify all selftests, clean git tree, and zero forbidden files.

EOF
  cat "$KICKOFF_ABS"
} > "$PROMPT_TMP"

# 3) Build codex exec command with REA MCP config injection (if not already in ~/.codex/config.toml)
CODEX_ARGS=(exec -C "$REPO_ROOT" -o "$LAST_MSG")
if [[ "$FULL_AUTO" -eq 1 ]]; then
  CODEX_ARGS+=(--dangerously-bypass-approvals-and-sandbox)
else
  CODEX_ARGS+=(--approve-for-me --add-dir "$A7III_DIR" --add-dir "$HOME/ghidra_12.2_PUBLIC_20261016")
fi
[[ -n "$MODEL" ]] && CODEX_ARGS+=(-m "$MODEL")

if [[ -n "$REA_BIN" ]] && ! grep -q '^\[mcp_servers\.rea\]' "${HOME}/.codex/config.toml" 2>/dev/null; then
  NODE_BIN="$(command -v node)"
  CODEX_ARGS+=(
    -c "mcp_servers.rea.command=\"$NODE_BIN\""
    -c "mcp_servers.rea.args=[\"$REA_BIN\",\"mcp\"]"
    -c "mcp_servers.rea.tool_timeout_sec=900"
    -c "mcp_servers.rea.startup_timeout_sec=120"
    -c "mcp_servers.rea.env.GHIDRA_INSTALL_DIR=\"$GHIDRA_DIR\""
    -c "mcp_servers.rea.env.REA_GHIDRA_STARTUP_TIMEOUT_MS=\"1800000\""
  )
  if [[ -n "${JAVA_HOME:-}" ]]; then
    CODEX_ARGS+=(-c "mcp_servers.rea.env.JAVA_HOME=\"$JAVA_HOME\"")
  fi
fi

# 4) Launch Codex in its own process group with PID-scoped watchdog timeout
log "launching: codex ${CODEX_ARGS[*]}"
set +e
setsid codex "${CODEX_ARGS[@]}" < "$PROMPT_TMP" >>"$LOG" 2>&1 &
CODEX_PID=$!

DEADLINE=$(( $(date +%s) + TIMEOUT_MIN * 60 ))
TIMED_OUT=0
while kill -0 "$CODEX_PID" 2>/dev/null; do
  if [[ $(date +%s) -ge $DEADLINE ]]; then
    TIMED_OUT=1
    log "ERROR: Codex PGID $CODEX_PID exceeded ${TIMEOUT_MIN}m timeout; terminating Codex process group"
    kill -TERM -"$CODEX_PID" 2>/dev/null || true
    sleep 5
    kill -KILL -"$CODEX_PID" 2>/dev/null || true
    break
  fi
  sleep 3
done
wait "$CODEX_PID"
CODEX_RC=$?
set -e
log "codex finished (rc=$CODEX_RC, timed_out=$TIMED_OUT)"

# 5) Post-flight guard (never trust exit code 0 alone)
POST_RC=0
if ! python3 -I "$GUARD" post --fw "$FW" --py "$PY" --base-rev "$PRE_SHA" >>"$LOG" 2>&1; then
  POST_RC=1
fi

if [[ "$TIMED_OUT" -eq 1 || "$CODEX_RC" -ne 0 || "$POST_RC" -ne 0 ]]; then
  log "FAILURE DETECTED (codex_rc=$CODEX_RC, timed_out=$TIMED_OUT, post_guard=$POST_RC)"
  CUR_SHA="$(git -C "$REPO_ROOT" rev-parse HEAD)"
  Q_BRANCH="quarantine/wave-$STAMP"
  PATCH_FILE="$DA_DIR/failed-$STAMP.patch"
  git -C "$REPO_ROOT" branch -f "$Q_BRANCH" "$CUR_SHA"
  git -C "$REPO_ROOT" diff "$PRE_SHA" > "$PATCH_FILE" || true
  log "quarantined commit $CUR_SHA on branch '$Q_BRANCH' and saved diff to $PATCH_FILE"

  if [[ "$AUTO_ROLLBACK" -eq 1 ]]; then
    log "auto-rollback enabled: resetting deep-analysis to $PRE_SHA ($PRE_TAG)"
    git -C "$REPO_ROOT" checkout -f deep-analysis >/dev/null 2>&1 || true
    git -C "$REPO_ROOT" reset --hard "$PRE_SHA" >/dev/null 2>&1
    log "rollback complete. Inspect '$Q_BRANCH' and $PATCH_FILE before retrying."
  else
    log "To roll back manually: git checkout deep-analysis && git reset --hard $PRE_TAG"
  fi
  exit 1
fi

# 6) Optional DeepSeek batch labeling + merge (skips 0-byte empty batches)
if [[ "$RUN_DEEPSEEK" -eq 1 ]]; then
  pushd "$DA_DIR" >/dev/null
  mkdir -p datasets/labels
  export DEEPSEEK_MODEL="${DEEPSEEK_MODEL:-deepseek-chat}"
  for batch in datasets/batches/*.jsonl; do
    [[ -e "$batch" ]] || continue
    [[ -s "$batch" ]] || { log "skipping empty batch $batch"; continue; }
    name="$(basename "$batch" .jsonl)"
    ready="datasets/batches/$name.ready"
    out="datasets/labels/$name.jsonl"
    donef="datasets/labels/$name.done"
    if [[ -f "$ready" ]] && { [[ ! -s "$out" ]] || [[ ! -f "$donef" ]] || [[ "$ready" -nt "$out" ]]; }; then
      log "labeling $name ..."
      if "$PY" scripts/label_batch.py "$batch" "$out" >>"$LOG" 2>&1; then
        : > "$donef"
        log "  $name labeled"
      else
        log "  $name FAILED - left for retry"
      fi
    fi
  done
  log "merging at gate 0.5 ..."
  MERGE_GATE=0.5 "$PY" scripts/merge_labels.py functions.json datasets/labels >>"$LOG" 2>&1
  popd >/dev/null
fi

log "=== codex wave COMPLETE & VERIFIED; log: $LOG; last_msg: $LAST_MSG ==="
