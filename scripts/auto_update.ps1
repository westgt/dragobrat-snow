# Auto-updater for Dragobrat Snow Tracker (runs via Windows Task Scheduler every 3h)
# Loads Telegram secrets in memory without printing/storing them, builds docs/, pushes to GitHub Pages.
$ErrorActionPreference = "Continue"
$repoDir = "D:\dragobrat-snow"
$logFile = Join-Path $repoDir "auto_update.log"
$secretsFile = "C:\ClaudeOrchestrator\config\telegram_secrets.env"

function Log($msg) {
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    Add-Content -Path $logFile -Value "[$ts] $msg" -Encoding UTF8
}

Set-Location $repoDir
Log "Starting Dragobrat auto-update..."

# Load Telegram credentials silently into process env only
if (Test-Path $secretsFile) {
    foreach ($line in Get-Content $secretsFile) {
        $t = $line.Trim()
        if (-not $t -or $t.StartsWith("#")) { continue }
        $idx = $t.IndexOf("=")
        if ($idx -gt 0) {
            $k = $t.Substring(0, $idx).Trim()
            $v = $t.Substring($idx + 1).Trim().Trim('"').Trim("'")
            if ($k -eq "TELEGRAM_BOT_TOKEN") { $env:TELEGRAM_BOT_TOKEN = $v }
            if ($k -eq "TELEGRAM_ALLOWED_CHAT_ID" -or $k -eq "TELEGRAM_CHAT_ID") { $env:TELEGRAM_CHAT_ID = $v }
        }
    }
}

try {
    git pull --rebase --autostash origin main 2>&1 | Out-Null
    $out = python -m src.run_pipeline --docs-dir docs --notify auto --dashboard-url "https://westgt.github.io/dragobrat-snow/" 2>&1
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
} finally {
    Remove-Item Env:\TELEGRAM_BOT_TOKEN -ErrorAction SilentlyContinue
    Remove-Item Env:\TELEGRAM_CHAT_ID -ErrorAction SilentlyContinue
}
