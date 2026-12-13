<#
.SYNOPSIS
    Publish this repository to GitHub.

.DESCRIPTION
    Sets (or updates) the `origin` remote, pushes the current branch, and prints the
    remote heads so the result can be verified in the same run.

.PARAMETER Remote
    Repository URL, e.g. https://github.com/<you>/pixelated_array.git

.PARAMETER Branch
    Branch to push (default: main).

.PARAMETER Git
    Git executable to use (default: git from PATH).

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File push.ps1 -Remote https://github.com/you/pixelated_array.git
#>
param(
    [Parameter(Mandatory = $true)][string]$Remote,
    [string]$Branch = 'main',
    [string]$Git = 'git'
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command $Git -ErrorAction SilentlyContinue)) {
    throw "git not found on PATH; pass -Git <path to git.exe>"
}

Push-Location $PSScriptRoot
try {
    $status = & $Git status --porcelain
    if ($status) {
        Write-Warning "working tree is not clean - commit or stash before publishing:"
        $status | ForEach-Object { Write-Host "  $_" }
    }

    $remotes = & $Git remote
    if ($remotes -contains 'origin') {
        & $Git remote set-url origin $Remote
    } else {
        & $Git remote add origin $Remote
    }
    Write-Host ("origin -> " + (& $Git remote get-url origin))

    & $Git push -u origin $Branch
    if ($LASTEXITCODE -ne 0) { throw "git push failed (exit $LASTEXITCODE)" }

    Write-Host ""
    Write-Host "remote heads:"
    & $Git ls-remote --heads origin
} finally {
    Pop-Location
}
