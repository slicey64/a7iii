<#
run_wave.ps1 - unattended one-wave pipeline for the A7III av-cam deep-analysis grind (Windows).

Runs end-to-end so it survives you being away: verify firmware -> Codex trace/batch (non-interactive)
-> DeepSeek-label any new ready batches -> merge at gate 0.5 -> log. Keeps the PC awake for the run.

USAGE (from the repo root):
    $env:DEEPSEEK_API_KEY = "sk-..."                     # required
    $env:FW = "C:\path\to\av-cam.bin"                    # the 4.04 image (verified below)
    .\research\deep_analysis\scripts\run_wave.ps1 -Kickoff research\deep_analysis\handoffs\codex-kickoff-wave6.txt

Review the merged result with me (or read the Codex summary + FINDINGS.md) before launching the next wave.
#>
param(
  [Parameter(Mandatory=$true)][string]$Kickoff,
  [string]$Fw = $env:FW,
  [string]$Py = "python"
)
$ErrorActionPreference = "Stop"

# repo root = three levels up from this script (scripts -> deep_analysis -> research -> root)
$repo = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSCommandPath))
Set-Location $repo
$da    = Join-Path $repo "research\deep_analysis"
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$log   = Join-Path $da "run-$stamp.log"
function Log($m){ $t = Get-Date -Format "HH:mm:ss"; ("$t  $m") | Tee-Object -FilePath $log -Append }

# keep Windows awake for the whole run (released at the end)
$sig = '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint esFlags);'
$Power = Add-Type -MemberDefinition $sig -Name Pwr -Namespace W32 -PassThru
[void]$Power::SetThreadExecutionState(0x80000001)   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED

try {
  Log "=== wave run start; kickoff=$Kickoff ==="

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

  # 2) Codex trace/batch pass, non-interactive (runs to completion, commits locally)
  if (-not (Test-Path $Kickoff)) { Log "FATAL: kickoff not found: $Kickoff"; exit 2 }
  $prompt = Get-Content -Raw $Kickoff
  Log "launching codex exec ... (if your Codex build uses a different non-interactive/approval flag, see 'codex exec --help')"
  codex exec $prompt 2>&1 | Tee-Object -FilePath $log -Append
  Log "codex finished (exit $LASTEXITCODE)"

  # 3) label every batch that has a .ready newer than its label output (or no output yet)
  Push-Location $da
  New-Item -ItemType Directory -Force labels | Out-Null
  Get-ChildItem batches\*.jsonl -ErrorAction SilentlyContinue | ForEach-Object {
    $name  = $_.BaseName
    $ready = "batches\$name.ready"
    $out   = "labels\$name.jsonl"
    if ((Test-Path $ready) -and (-not (Test-Path $out) -or (Get-Item $ready).LastWriteTime -gt (Get-Item $out).LastWriteTime)) {
      Log "labeling $name ..."
      & $Py scripts\label_batch.py "batches\$name.jsonl" "labels\$name.jsonl" 2>&1 | Tee-Object -FilePath $log -Append
      if ($LASTEXITCODE -eq 0) { New-Item -ItemType File -Force "labels\$name.done" | Out-Null; Log "  $name labeled" }
      else { Log "  $name FAILED (exit $LASTEXITCODE) - left for retry" }
    }
  }

  # 4) merge at the 0.5 gate this binary needs (RTTI names cap ~0.6)
  Log "merging at gate 0.5 ..."
  $env:MERGE_GATE = "0.5"
  & $Py scripts\merge_labels.py functions.json labels 2>&1 | Tee-Object -FilePath $log -Append
  Pop-Location

  Log "=== wave run complete; log: $log ==="
}
finally {
  [void]$Power::SetThreadExecutionState(0x80000000)   # ES_CONTINUOUS (release sleep lock)
}
