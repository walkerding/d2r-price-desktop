# Run in Windows PowerShell or PowerShell 7. Requires Python 3.12 x64.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$venv = Join-Path (Split-Path -Parent $root) ".venv-d2rprice"
$python = Join-Path $venv "Scripts\python.exe"
Push-Location $root
try {
    if (-not (Test-Path -LiteralPath $python)) {
        & py -3.12 -m venv $venv
        if ($LASTEXITCODE -ne 0) { throw "Python 3.12 environment creation failed." }
    }
    & $python -c 'import struct,sys; assert sys.version_info[:2] == (3,12) and struct.calcsize("P")==8, "Python 3.12 x64 required"'
    if ($LASTEXITCODE -ne 0) { throw "Please use Python 3.12 x64." }
    & $python -m pip install -r requirements-build.txt
    if ($LASTEXITCODE -ne 0) { throw "Dependencies could not be installed." }
    & .\release.ps1
    if (-not (Get-ChildItem -LiteralPath dist -Filter '*-portable-x64.zip')) { throw "Portable package not found." }
} finally {
    Pop-Location
}
