<#
run_wave.ps1 - unattended one-wave pipeline for the A7III av-cam deep-analysis grind (Windows).

Runs end-to-end so it survives you being away: verify firmware -> Codex trace/batch (non-interactive)
-> DeepSeek-label any new ready batches -> merge at gate 0.5 -> log. Keeps the PC awake for the run.

USAGE (from the repo root):
    $env:DEEPSEEK_API_KEY = "sk-..."                     # required
    $env:FW = "C:\path\to\av-cam.bin"                    # the 4.04 image (verified below)
    .\research\deep_analysis\scripts\run_wave.ps1 -Kickoff research\deep_analysis\handoffs\codex-kickoff-wave6.txt -Py .\.venv\Scripts\python.exe

Review the merged result with me (or read the Codex summary + FINDINGS.md) before launching the next wave.
#>
param(
  [Parameter(Mandatory=$true)][string]$Kickoff,
  [string]$Fw = $env:FW,
  [string]$Py = "python",
  [switch]$FullAuto   # Windows often can't enforce Codex's sandbox; -FullAuto uses its no-sandbox/no-approval mode (no guardrails)
)
$ErrorActionPreference = "Stop"
# PS 7.3+: don't treat a native tool's stderr / nonzero exit as a terminating error (no-op on 5.1).
$PSNativeCommandUseErrorActionPreference = $false

# repo root = three levels up from this script's dir (scripts -> deep_analysis -> research -> ROOT)
$repo = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
Set-Location $repo
# -Py may be given relative to the repo root; resolve to absolute NOW, before we Push-Location elsewhere.
if ($Py -ne "python" -and (Test-Path $Py)) { $Py = (Resolve-Path $Py).Path }
$da    = Join-Path $repo "research\deep_analysis"
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$log   = Join-Path $da "run-$stamp.log"
function Log($m){ $t = Get-Date -Format "HH:mm:ss"; ("$t  $m") | Tee-Object -FilePath $log -Append }

# keep Windows awake for the whole run (best-effort; never fatal).
# 0x80000001 (ES_CONTINUOUS|ES_SYSTEM_REQUIRED) overflows Int32, so pass the UInt32 decimal explicitly.
$keepAwake = $false; $Power = $null
try {
  $sig = '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint esFlags);'
  $Power = Add-Type -MemberDefinition $sig -Name Pwr -Namespace W32 -PassThru
  [void]$Power::SetThreadExecutionState([uint32]2147483649)   # 0x80000000 | 0x00000001
  $keepAwake = $true
} catch { Write-Host "note: wake-lock unavailable ($($_.Exception.Message)); rely on the power plan" }

try {
  Log "=== wave run start; repo=$repo; kickoff=$Kickoff ==="

  # 0) preconditions
  if (-not $env:DEEPSEEK_API_KEY) { Log "FATAL: set `$env:DEEPSEEK_API_KEY"; exit 2 }
  if (-not $env:DEEPSEEK_MODEL)   { $env:DEEPSEEK_MODEL = "deepseek-chat" }   # 'deepseek-flash*' ids are INVALID / 400
  Log "deepseek model: $env:DEEPSEEK_MODEL"

  # 1) verify firmware before any byte read
  $expect = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
  if (-not $Fw -or -not (Test-Path $Fw)) { Log "FATAL: firmware not found: '$Fw' (set -Fw or `$env:FW)"; exit 2 }
  $sha = (Get-FileHash $Fw -Algorithm SHA256).Hash.ToLower()
  if ($sha -ne $expect) { Log "FATAL: firmware SHA mismatch: $sha"; exit 2 }
  Log "firmware verified: $Fw"

  # From here on, external tools (codex wrapper + python) emit progress on stderr. Switch to Continue so
  # that stderr - even inside the codex.ps1 wrapper - can never terminate the run. We check $LASTEXITCODE.
  $ErrorActionPreference = 'Continue'

  # 2) Codex trace/batch pass, non-interactive (runs to completion, commits locally)
  if (-not (Test-Path $Kickoff)) { Log "FATAL: kickoff not found: $Kickoff"; exit 2 }
  # Prompt goes on STDIN (not as an arg) so PowerShell can't word-split the multi-line kickoff.
  if ($FullAuto) { $codexArgs = @('exec','--dangerously-bypass-approvals-and-sandbox') }
  else           { $codexArgs = @('exec','--approve-for-me') }
  # Tell Codex exactly where the inputs are so it doesn't search the disk and give up.
  $preamble = @"
LOCAL INPUT PATHS for this run (use these EXACT paths; do NOT search Downloads/Documents/Desktop):
- Firmware av-cam.bin: $Fw   (SHA-256 already verified == $expect)
- Repo root / working dir: $repo
- Existing maps are in: $da   (functions.json, dispatch.json, mmio.json, command_table.json, command_table_attributed.json)
- Write new batches to: $da\batches  (and touch <name>.ready); write av_command_table.json into: $da
- Repo venv python to invoke for capstone: $Py
All inputs above exist locally. Proceed with the jobs defined below now; do not ask for paths.

"@
  Log "launching: codex $($codexArgs -join ' ')  (prompt on stdin; watch live with: Get-Content '$log' -Wait -Tail 20)"
  ($preamble + (Get-Content -Raw $Kickoff)) | codex @codexArgs *>> $log
  Log "codex finished (exit $LASTEXITCODE)"

  # 3) label every batch whose .ready is newer than its label output (or has no output yet)
  Push-Location $da
  try {
    New-Item -ItemType Directory -Force labels | Out-Null
    Get-ChildItem batches\*.jsonl -ErrorAction SilentlyContinue | ForEach-Object {
      $name  = $_.BaseName
      $ready = "batches\$name.ready"
      $out   = "labels\$name.jsonl"
      if ((Test-Path $ready) -and (-not (Test-Path $out) -or (Get-Item $ready).LastWriteTime -gt (Get-Item $out).LastWriteTime)) {
        Log "labeling $name ..."
        & $Py scripts\label_batch.py "batches\$name.jsonl" "labels\$name.jsonl" *>> $log
        if ($LASTEXITCODE -eq 0) { New-Item -ItemType File -Force "labels\$name.done" | Out-Null; Log "  $name labeled" }
        else { Log "  $name FAILED (exit $LASTEXITCODE) - left for retry" }
      }
    }
    # 4) merge at the 0.5 gate this binary needs (RTTI names cap ~0.6)
    Log "merging at gate 0.5 ..."
    $env:MERGE_GATE = "0.5"
    & $Py scripts\merge_labels.py functions.json labels *>> $log
  } finally { Pop-Location }

  Log "=== wave run complete; log: $log ==="
}
finally {
  if ($keepAwake -and $Power) { try { [void]$Power::SetThreadExecutionState([uint32]2147483648) } catch {} }  # ES_CONTINUOUS release
}
