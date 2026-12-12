# Run every headless smoke test with the KLayout application.
#
#     powershell -ExecutionPolicy Bypass -File tests\run_all.ps1
#
# Exit code 0 = all tests passed.  Tests that only make sense inside KLayout are all
# executed with `klayout -b -r`; the venv variant of smoke_checks is optional and can be
# run separately (it exercises the gdstk branch).
param(
    [string]$KLayout = (Join-Path $env:APPDATA 'KLayout\klayout_app.exe')
)

$ErrorActionPreference = 'Stop'
$env:QT_QPA_PLATFORM = 'offscreen'
$env:PYTHONIOENCODING = 'utf-8'

if (-not (Test-Path $KLayout)) {
    Write-Error "KLayout not found: $KLayout"
}

$results = @()
Get-ChildItem $PSScriptRoot -Filter 'smoke_*.py' | Sort-Object Name | ForEach-Object {
    $name = $_.Name
    $output = & $KLayout -b -r $_.FullName 2>&1 | Out-String
    $code = $LASTEXITCODE
    $tail = ($output -split "`n" | Where-Object { $_.Trim() -ne '' } | Select-Object -Last 1).Trim()
    $results += [pscustomobject]@{ Test = $name; Exit = $code; Last = $tail }
    Write-Host ("{0,-24} exit={1}  {2}" -f $name, $code, $tail)
}

$failed = ($results | Where-Object { $_.Exit -ne 0 } | Measure-Object).Count
Write-Host ""
Write-Host ("{0} tests, {1} failed" -f $results.Count, $failed)
if ($failed -eq 0) { exit 0 } else { exit 1 }
