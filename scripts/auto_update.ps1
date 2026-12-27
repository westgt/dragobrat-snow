# Auto-updater for Dragobrat Snow Tracker (runs via Windows Task Scheduler every 1h)
# Pulls code updates from main, runs pipeline into docs/, and deploys via orphan gh-pages branch.
# Telegram notifications disabled per owner request (--notify never).
$ErrorActionPreference = "Continue"
$repoDir = "D:\dragobrat-snow"
$logFile = Join-Path $repoDir "auto_update.log"

function Log($msg) {
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    Add-Content -Path $logFile -Value "[$ts] $msg" -Encoding UTF8
}

Set-Location $repoDir
Log "Starting Dragobrat auto-update (gh-pages deploy, no Telegram)..."

try {
    $pullOut = git pull --ff-only origin main 2>&1
    if ($LASTEXITCODE -ne 0) {
        Log ("git pull --ff-only warning (exit $LASTEXITCODE): " + (($pullOut | Out-String).Trim() -replace "\r?\n", " "))
    }

    $pipeOut = python -m src.run_pipeline --docs-dir docs --notify never --dashboard-url "https://westgt.github.io/dragobrat-snow/" 2>&1
    $pipeExit = $LASTEXITCODE
    Log ("Pipeline (exit $pipeExit): " + (($pipeOut | Out-String).Trim() -replace "\r?\n", " "))
    if ($pipeExit -ne 0) {
        Log "Pipeline FAILED - skipping deploy_pages.ps1 (previous live site stays intact)."
        exit 1
    }

    $deployScript = Join-Path $repoDir "scripts\deploy_pages.ps1"
    $deployOut = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $deployScript 2>&1
    $deployExit = $LASTEXITCODE
    if ($deployExit -ne 0) {
        Log ("Deploy FAILED (exit $deployExit): " + (($deployOut | Out-String).Trim() -replace "\r?\n", " "))
        exit 1
    }
    Log "Deployed gh-pages successfully."
} catch {
    Log ("ERROR: " + $_.Exception.Message)
    exit 1
}
