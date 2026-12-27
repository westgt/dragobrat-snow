# Deploy D:\dragobrat-snow\docs to orphan gh-pages branch via external staging directory.
# Keeps main branch completely free of auto-commit binary bloat and retains exactly 1 commit on gh-pages.
param(
    [string]$RepoDir = "D:\dragobrat-snow",
    [string]$PagesDir = "D:\dragobrat-snow-pages",
    [string]$BackupsDir = "D:\dragobrat-snow-backups",
    [string]$RemoteUrl = "https://github.com/westgt/dragobrat-snow.git"
)

$ErrorActionPreference = "Stop"
$docsDir = Join-Path $RepoDir "docs"
$lockFile = Join-Path $RepoDir ".deploy.lock"
$logFile = Join-Path $RepoDir "auto_update.log"

function Write-DeployLog($msg) {
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    $line = "[$ts] [deploy_pages] $msg"
    Write-Output $line
    Add-Content -Path $logFile -Value $line -Encoding UTF8
}

# 1. Lockfile guard (stale > 30 minutes is reclaimed)
if (Test-Path $lockFile) {
    $ageMin = ((Get-Date) - (Get-Item $lockFile).LastWriteTime).TotalMinutes
    if ($ageMin -lt 30) {
        Write-DeployLog ("Another deploy is active (lock age {0:N1} min). Skipping." -f $ageMin)
        exit 0
    }
    Write-DeployLog ("Removing stale lock file ({0:N1} min old)." -f $ageMin)
    Remove-Item $lockFile -Force
}

$lockAcquired = $false
try {
    Set-Content -Path $lockFile -Value ("PID=$PID started=" + (Get-Date).ToString("o")) -Encoding UTF8
    $lockAcquired = $true

    # 2. Pre-deploy gate checks (never push a broken build!)
    $indexPath = Join-Path $docsDir "index.html"
    $swPath = Join-Path $docsDir "sw.js"
    if (-not (Test-Path $indexPath)) { throw "Gate failed: docs\index.html missing" }
    $indexSize = (Get-Item $indexPath).Length
    if ($indexSize -lt 50000) { throw "Gate failed: docs\index.html too small ($indexSize bytes)" }
    $indexText = Get-Content -Path $indexPath -Raw -Encoding UTF8
    if ($indexText -notmatch "__REPORT__") { throw "Gate failed: docs\index.html missing __REPORT__" }
    if ($indexText -match "__REPORT_JSON__") { throw "Gate failed: docs\index.html still has unreplaced __REPORT_JSON__" }
    if (-not (Test-Path $swPath)) { throw "Gate failed: docs\sw.js missing" }
    $swText = Get-Content -Path $swPath -Raw -Encoding UTF8
    if ($swText -match "__SW_VERSION__") { throw "Gate failed: docs\sw.js still has unreplaced __SW_VERSION__" }

    # 3. Daily rolling backup of docs\data (keep last 7 daily archives)
    $dataDir = Join-Path $docsDir "data"
    if (Test-Path $dataDir) {
        if (-not (Test-Path $BackupsDir)) { New-Item -ItemType Directory -Path $BackupsDir -Force | Out-Null }
        $dayTag = (Get-Date).ToString("yyyyMMdd")
        $dayZip = Join-Path $BackupsDir "data-$dayTag.zip"
        if (-not (Test-Path $dayZip)) {
            Compress-Archive -Path (Join-Path $dataDir "*") -DestinationPath $dayZip -Force
            Write-DeployLog "Created daily data backup: $dayZip"
            Get-ChildItem -Path $BackupsDir -Filter "data-*.zip" |
                Sort-Object LastWriteTime -Descending |
                Select-Object -Skip 7 |
                Remove-Item -Force
        }
    }

    # 4. Initialize external staging repo if needed
    if (-not (Test-Path $PagesDir)) {
        New-Item -ItemType Directory -Path $PagesDir -Force | Out-Null
    }
    if (-not (Test-Path (Join-Path $PagesDir ".git"))) {
        Push-Location $PagesDir
        try {
            $ErrorActionPreference = "Continue"
            git init -q 2>&1 | Out-Null
            if ($LASTEXITCODE -ne 0) { throw "git init failed in $PagesDir" }
            git remote add origin $RemoteUrl 2>&1 | Out-Null
            $uName = (git -C $RepoDir config user.name)
            $uEmail = (git -C $RepoDir config user.email)
            if ($uName) { git config user.name $uName }
            if ($uEmail) { git config user.email $uEmail }
            $ErrorActionPreference = "Stop"
        } finally {
            Pop-Location
        }
        Write-DeployLog "Initialized staging git repo at $PagesDir"
    }

    # 5. Mirror docs/ -> staging dir (exclude .git, notify_state.json, *.log)
    $ErrorActionPreference = "Continue"
    & robocopy $docsDir $PagesDir /MIR /XD .git /XF notify_state.json *.log /NFL /NDL /NJH /NJS /NC /NS | Out-Null
    $rc = $LASTEXITCODE
    $ErrorActionPreference = "Stop"
    if ($rc -ge 8) {
        throw "robocopy failed with exit code $rc"
    }

    # Ensure .nojekyll exists at root of gh-pages
    $nojekyll = Join-Path $PagesDir ".nojekyll"
    if (-not (Test-Path $nojekyll)) {
        New-Item -ItemType File -Path $nojekyll -Force | Out-Null
    }

    # 6. Create single fresh orphan commit & force-push gh-pages
    Push-Location $PagesDir
    try {
        $ErrorActionPreference = "Continue"
        $utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-dd HH:mm UTC")

        # Clean up leftover _tmp branch if a previous run crashed mid-way
        git show-ref --verify --quiet refs/heads/_tmp
        if ($LASTEXITCODE -eq 0) { git branch -D _tmp 2>&1 | Out-Null }

        $out = git checkout --orphan _tmp 2>&1
        if ($LASTEXITCODE -ne 0) { throw "git checkout --orphan _tmp failed: $out" }

        $out = git add -A 2>&1
        if ($LASTEXITCODE -ne 0) { throw "git add -A failed: $out" }

        $out = git commit -q -m "Pages build $utc" 2>&1
        if ($LASTEXITCODE -ne 0) { throw "git commit failed: $out" }

        git show-ref --verify --quiet refs/heads/gh-pages
        if ($LASTEXITCODE -eq 0) {
            git branch -D gh-pages 2>&1 | Out-Null
        }

        $out = git branch -m gh-pages 2>&1
        if ($LASTEXITCODE -ne 0) { throw "git branch -m gh-pages failed: $out" }

        $pushOut = git push -f origin gh-pages 2>&1
        if ($LASTEXITCODE -ne 0) { throw "git push -f origin gh-pages failed: $pushOut" }

        # Keep staging repo tiny locally too (1 commit only)
        git reflog expire --expire=now --all 2>&1 | Out-Null
        git gc --prune=now -q 2>&1 | Out-Null
        $ErrorActionPreference = "Stop"

        Write-DeployLog ("Deployed gh-pages ({0}, index={1:N1} KB)" -f $utc, ($indexSize / 1024))
    } finally {
        Pop-Location
    }
} catch {
    Write-DeployLog ("ERROR: " + $_.Exception.Message)
    exit 1
} finally {
    if ($lockAcquired -and (Test-Path $lockFile)) {
        Remove-Item $lockFile -Force -ErrorAction SilentlyContinue
    }
}
