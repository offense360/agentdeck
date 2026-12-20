<#
Install the offense360/agentdeck main branch on a Windows PC.
  .\scripts\setup-windows.ps1 -UseSharedConfig
  .\scripts\setup-windows.ps1 -Update -UseSharedConfig
Existing config.json is kept unless -UseSharedConfig is specified (a backup is saved).
Requires Git and Python 3.12 (py launcher or uv). Close Ulanzi Studio first.
#>
param([switch]$Update, [switch]$UseSharedConfig, [switch]$NoStart)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$TaskName = 'agentdeck-dashboard'

function Invoke-RepoGit {
    & git -C $Root @args
    if ($LASTEXITCODE -ne 0) { throw "git $args failed" }
}

# Do not accidentally track the original repository's main branch.
$Branch = Invoke-RepoGit branch --show-current
if ($Branch -ne 'main') { throw 'Switch to main before setup (git switch main).' }
$ForkRemote = $null
foreach ($RemoteName in (Invoke-RepoGit remote)) {
    $RemoteUrl = Invoke-RepoGit remote get-url $RemoteName
    if ($RemoteUrl -match '^(https://github\.com/|git@github\.com:)offense360/agentdeck(?:\.git)?/?$') {
        $ForkRemote = $RemoteName
        break
    }
}
if (-not $ForkRemote) { throw 'Add the fork first: git remote add fork https://github.com/offense360/agentdeck.git' }
if ($Update) {
    if (Invoke-RepoGit status --porcelain) { throw 'Save or commit local source changes before updating.' }
    Invoke-RepoGit fetch --no-tags $ForkRemote "refs/heads/main:refs/remotes/$ForkRemote/main"
    & git -C $Root merge-base --is-ancestor HEAD "$ForkRemote/main"
    if ($LASTEXITCODE -ne 0) { throw 'Local main diverged from the fork; resolve it before updating.' }
}

$Py = Join-Path $Root '.venv\Scripts\python.exe'
$UvCommand = Get-Command uv -ErrorAction SilentlyContinue
if (-not (Test-Path -LiteralPath $Py)) {
    if ($UvCommand) { & $UvCommand.Source venv (Join-Path $Root '.venv') --python 3.12 }
    else { & py -3.12 -m venv (Join-Path $Root '.venv') }
    if ($LASTEXITCODE -ne 0) { throw 'Could not create .venv. Install Python 3.12 or uv first.' }
}
& $Py -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)'
if ($LASTEXITCODE -ne 0) { throw 'Use a Python 3.12 virtual environment for the shared Windows setup.' }

$Config = Join-Path $Root 'config.json'
$SharedConfig = Join-Path $Root 'config.windows.example.json'
# Check the existing configuration before stopping the dashboard.
if ((Test-Path -LiteralPath $Config) -and -not $UseSharedConfig) {
    Get-Content -Raw -Encoding UTF8 -LiteralPath $Config | ConvertFrom-Json | Out-Null
}
$Task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($Task) {
    $ExpectedPyw = Join-Path $Root '.venv\Scripts\pythonw.exe'
    # The task may store an 8.3 path (JOHNDO~1) for the same executable.
    & $Py -c 'import os,sys; sys.exit(0 if os.path.isfile(sys.argv[1]) and os.path.samefile(sys.argv[1], sys.argv[2]) else 1)' $Task.Actions.Execute $ExpectedPyw
    if ($LASTEXITCODE -ne 0) {
        throw "The dashboard task belongs to another checkout ($($Task.Actions.Execute)); expected $ExpectedPyw. Remove its task before setting up this folder."
    }
    Stop-ScheduledTask -TaskName $TaskName
    $Deadline = (Get-Date).AddSeconds(15)
    while ((Get-ScheduledTask -TaskName $TaskName).State -eq 'Running') {
        if ((Get-Date) -gt $Deadline) { throw 'Dashboard did not stop; setup was cancelled.' }
        Start-Sleep -Milliseconds 200
    }
}

if ($Update) { Invoke-RepoGit merge --ff-only "$ForkRemote/main" }
Invoke-RepoGit branch "--set-upstream-to=$ForkRemote/main" main
Get-Content -Raw -Encoding UTF8 -LiteralPath $SharedConfig | ConvertFrom-Json | Out-Null
if ($UseSharedConfig -or -not (Test-Path -LiteralPath $Config)) {
    if (Test-Path -LiteralPath $Config) {
        $Backup = "$Config.$((Get-Date).ToString('yyyyMMdd-HHmmss-fffffff')).bak"
        Copy-Item -LiteralPath $Config -Destination $Backup
        Write-Output "Config backup: $Backup"
    }
    Copy-Item -LiteralPath $SharedConfig -Destination $Config
} else { Write-Output 'Keeping config.json; use -UseSharedConfig to apply the common profile.' }

# Registers the task and installs the pinned dependencies; starts only after hooks succeed.
& (Join-Path $PSScriptRoot 'install-task.ps1')
& $Py -X utf8 (Join-Path $PSScriptRoot 'install-hooks.py') --codex --statusline
if ($LASTEXITCODE -ne 0) { throw 'Hook installation failed; the dashboard task remains stopped.' }
if ($UvCommand) { & $UvCommand.Source pip check --python $Py }
else { & $Py -m pip check }
if ($LASTEXITCODE -ne 0) { throw 'Dependency check failed; the dashboard task remains stopped.' }
if (-not $NoStart) { Start-ScheduledTask -TaskName $TaskName }

Write-Output "Update source: $ForkRemote/main"
Write-Output "Commit: $(Invoke-RepoGit rev-parse HEAD)"
Write-Output "Config SHA256: $((Get-FileHash -LiteralPath $Config -Algorithm SHA256).Hash)"
& $Py --version
if ($UvCommand) { & $UvCommand.Source pip freeze --python $Py }
else { & $Py -m pip freeze }
Write-Output "Log: $env:USERPROFILE\.cache\d200\dashboard.log"
