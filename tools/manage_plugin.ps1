# Install, uninstall or inspect the local pixelated_array KLayout Salt package.
#
#   powershell -ExecutionPolicy Bypass -File tools\manage_plugin.ps1 -Action status
#   powershell -ExecutionPolicy Bypass -File tools\manage_plugin.ps1 -Action install
#   powershell -ExecutionPolicy Bypass -File tools\manage_plugin.ps1 -Action uninstall
#
# Optional:
#   -KLayoutHome <dir>   override the KLayout home (default: $env:KLAYOUT_HOME or ~\KLayout)
#   -Source <repo>       override the repository root (default: parent of this script)
#   -Force               allow install/uninstall while KLayout is running
[CmdletBinding()]
param(
    [ValidateSet('status', 'install', 'uninstall')]
    [string]$Action = 'status',
    [string]$KLayoutHome,
    [string]$Source,
    [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$PluginName = 'pixelated_array'
$ExcludedDirs = @('.git', 'out', '__pycache__', '.tmp', '.vscode', '.idea')
$ExcludedExtensions = @('.pyc', '.pyo', '.gds', '.oas', '.lyrdb')

function Resolve-FullPath([string]$Path) {
    return [IO.Path]::GetFullPath($Path).TrimEnd('\', '/')
}

function Test-IsExcluded([string]$RelativePath) {
    $parts = $RelativePath -split '[\\/]'
    foreach ($part in $parts) {
        if ($ExcludedDirs -contains $part) {
            return $true
        }
    }
    $ext = [IO.Path]::GetExtension($RelativePath).ToLowerInvariant()
    return ($ExcludedExtensions -contains $ext)
}

function Get-SourceFiles {
    $prefix = $Source + [IO.Path]::DirectorySeparatorChar
    $list = New-Object System.Collections.Generic.List[object]
    foreach ($f in Get-ChildItem -LiteralPath $Source -Recurse -File -Force) {
        if (-not $f.FullName.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
            continue
        }
        $rel = $f.FullName.Substring($prefix.Length)
        if (Test-IsExcluded $rel) {
            continue
        }
        $list.Add([pscustomobject]@{
            FullName = $f.FullName
            RelativePath = $rel
            Length = $f.Length
        }) | Out-Null
    }
    return $list
}

function Get-KLayoutProcesses {
    return @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
        $_.ProcessName -match '^klayout'
    })
}

function Get-InstalledInfo {
    if (-not (Test-Path -LiteralPath $Target -PathType Container)) {
        return $null
    }
    $version = $null
    $grain = Join-Path $Target 'grain.xml'
    if (Test-Path -LiteralPath $grain -PathType Leaf) {
        try {
            [xml]$doc = Get-Content -LiteralPath $grain -Raw -ErrorAction Stop
            $version = [string]$doc.'salt-grain'.version
        } catch {
            $version = 'unknown'
        }
    }
    $sourceFiles = @(Get-SourceFiles)
    $missing = 0
    $different = 0
    foreach ($f in $sourceFiles) {
        $dest = Join-Path $Target $f.RelativePath
        if (-not (Test-Path -LiteralPath $dest -PathType Leaf)) {
            $missing++
            continue
        }
        $srcHash = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash
        $dstHash = (Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash
        if ($srcHash -ne $dstHash) {
            $different++
        }
    }
    return [pscustomobject]@{
        Version = $version
        SourceFiles = $sourceFiles.Count
        Missing = $missing
        Different = $different
    }
}

function Assert-TargetSafe {
    $leaf = Split-Path -Leaf $Target
    $parent = Resolve-FullPath (Split-Path -Parent $Target)
    if ($leaf -ne $PluginName -or $parent -ne (Resolve-FullPath $SaltDir)) {
        throw "Refusing to operate on unexpected path: $Target"
    }
}

if (-not $Source) {
    $Source = Split-Path -Parent $PSScriptRoot
}
$Source = Resolve-FullPath $Source
if (-not (Test-Path -LiteralPath (Join-Path $Source 'grain.xml') -PathType Leaf)) {
    throw "Source does not look like the pixelated_array package (missing grain.xml): $Source"
}
if (-not (Test-Path -LiteralPath (Join-Path $Source 'python\design100\__init__.py') -PathType Leaf)) {
    throw "Source does not contain python\design100\__init__.py: $Source"
}

if (-not $KLayoutHome) {
    if ($env:KLAYOUT_HOME) {
        $KLayoutHome = $env:KLAYOUT_HOME
    } else {
        $KLayoutHome = Join-Path $env:USERPROFILE 'KLayout'
    }
}
$KLayoutHome = Resolve-FullPath $KLayoutHome
$SaltDir = Join-Path $KLayoutHome 'salt'
$Target = Join-Path $SaltDir $PluginName
Assert-TargetSafe

$procs = @(Get-KLayoutProcesses)
$runningText = ''
if ($procs.Count -gt 0) {
    $runningText = ($procs | ForEach-Object { "$($_.ProcessName)(pid=$($_.Id))" }) -join ', '
}

if ($Action -eq 'status') {
    Write-Host "Source       : $Source"
    Write-Host "KLayout home : $KLayoutHome"
    Write-Host "Install path : $Target"
    $info = Get-InstalledInfo
    if ($null -eq $info) {
        Write-Host 'Status       : NOT INSTALLED'
    } else {
        Write-Host "Status       : INSTALLED (version $($info.Version))"
        if ($info.Missing -eq 0 -and $info.Different -eq 0) {
            Write-Host "Matches source: YES ($($info.SourceFiles) source files)"
        } else {
            Write-Host "Matches source: NO (missing=$($info.Missing), different=$($info.Different))"
        }
    }
    if ($procs.Count -gt 0) {
        Write-Host "KLayout running: $runningText (restart KLayout after install/uninstall)"
    }
    exit 0
}

if ($procs.Count -gt 0) {
    if (-not $Force) {
        throw "KLayout is running ($runningText). Close it first, or pass -Force."
    }
    Write-Warning "KLayout is running ($runningText); continuing because -Force was given."
}

if ($Action -eq 'install') {
    $sourceFiles = @(Get-SourceFiles)
    if ($sourceFiles.Count -eq 0) {
        throw "No source files found in $Source"
    }
    New-Item -ItemType Directory -Path $SaltDir -Force | Out-Null
    $token = [Guid]::NewGuid().ToString('N').Substring(0, 8)
    $staging = Join-Path $SaltDir (".$PluginName.staging-$token")
    $backup = Join-Path $SaltDir (".$PluginName.backup-$token")
    $hadOld = Test-Path -LiteralPath $Target -PathType Container
    if ($hadOld -and (Test-Path -LiteralPath (Join-Path $Target 'out'))) {
        Write-Warning "Replacing the existing installation; its generated out\ files will be removed."
    }
    try {
        New-Item -ItemType Directory -Path $staging -Force | Out-Null
        foreach ($f in $sourceFiles) {
            $dest = Join-Path $staging $f.RelativePath
            $destDir = Split-Path -Parent $dest
            if (-not (Test-Path -LiteralPath $destDir -PathType Container)) {
                New-Item -ItemType Directory -Path $destDir -Force | Out-Null
            }
            Copy-Item -LiteralPath $f.FullName -Destination $dest -Force
        }
        if (-not (Test-Path -LiteralPath (Join-Path $staging 'grain.xml') -PathType Leaf)) {
            throw 'Staging copy is missing grain.xml'
        }
        if ($hadOld) {
            Move-Item -LiteralPath $Target -Destination $backup
        }
        try {
            Move-Item -LiteralPath $staging -Destination $Target
        } catch {
            if ($hadOld -and (Test-Path -LiteralPath $backup -PathType Container)) {
                Move-Item -LiteralPath $backup -Destination $Target -ErrorAction SilentlyContinue
            }
            throw
        }
        if ($hadOld -and (Test-Path -LiteralPath $backup)) {
            Remove-Item -LiteralPath $backup -Recurse -Force -ErrorAction SilentlyContinue
            if (Test-Path -LiteralPath $backup) {
                Write-Warning "Old installation backup left at $backup"
            }
        }
        Write-Host "Installed $($sourceFiles.Count) files to $Target"
        Write-Host "Restart KLayout to load the plugin. Look for Tools > Pixelated Array..."
    } catch {
        if (Test-Path -LiteralPath $staging) {
            Remove-Item -LiteralPath $staging -Recurse -Force -ErrorAction SilentlyContinue
        }
        throw
    }
    exit 0
}

if ($Action -eq 'uninstall') {
    if (-not (Test-Path -LiteralPath $Target)) {
        Write-Host "Not installed: $Target"
        exit 0
    }
    Remove-Item -LiteralPath $Target -Recurse -Force
    if (Test-Path -LiteralPath $Target) {
        throw "Failed to remove $Target"
    }
    Write-Host "Uninstalled $Target"
    Write-Host 'Restart KLayout if it is running.'
    exit 0
}
