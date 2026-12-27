# Auto-updater for Dragobrat Snow Tracker (runs via Windows Task Scheduler every 3h)
# Updates live data & docs/ and pushes to GitHub Pages. Telegram notifications disabled per owner request.
$ErrorActionPreference = "Continue"
$repoDir = "D:\dragobrat-snow"
$logFile = Join-Path $repoDir "auto_update.log"

function Log($msg) {
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    Add-Content -Path $logFile -Value "[$ts] $msg" -Encoding UTF8
}

Set-Location $repoDir
Log "Starting Dragobrat auto-update (no Telegram notifications)..."

try {
    git pull --rebase --autostash origin main 2>&1 | Out-Null
    $out = python -m src.run_pipeline --docs-dir docs --notify never --dashboard-url "https://westgt.github.io/dragobrat-snow/" 2>&1
    Log ("Pipeline result: " + (($out | Out-String).Trim() -replace "\r?\n", " "))

    git add docs/
    $diff = git diff --cached --name-only
    if ($diff) {
        $utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-dd HH:mm UTC")
        git commit -m "Auto-update Dragobrat dashboard ($utc)" 2>&1 | Out-Null
        git push origin main 2>&1 | Out-Null
        Log "Pushed updated docs/ to origin/main."
    } else {
        Log "No docs/ changes to push."
    }
} catch {
    Log ("ERROR: " + $_.Exception.Message)
}
