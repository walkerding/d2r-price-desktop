param(
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path (Split-Path -Parent $root) ".venv-d2rprice\Scripts\python.exe"
$appDir = Join-Path $root "dist\D2RPriceDesktop"
$portable = Join-Path $root "dist\D2RPriceDesktop-0.2.7-portable-x64.zip"
$checksum = "$portable.sha256"

Push-Location $root
try {
    if (-not $SkipBuild) {
        & .\build.ps1
        if ($LASTEXITCODE -ne 0) {
            throw "Build failed."
        }
    }

    if (-not (Test-Path -LiteralPath (Join-Path $appDir "D2RPriceDesktop.exe"))) {
        throw "Built application not found: $appDir"
    }

    Copy-Item -LiteralPath "README-USER.txt" -Destination $appDir -Force
    Copy-Item -LiteralPath "THIRD_PARTY_NOTICES.md" -Destination $appDir -Force
    & $python collect_dependency_notices.py (Join-Path $appDir "THIRD-PARTY-LICENSES")
    if ($LASTEXITCODE -ne 0) { throw "Dependency notice collection failed." }
    if (Test-Path -LiteralPath $portable) {
        Remove-Item -LiteralPath $portable -Force
    }
    Compress-Archive -LiteralPath $appDir -DestinationPath $portable -CompressionLevel Optimal

    $hash = Get-FileHash -LiteralPath $portable -Algorithm SHA256
    "$($hash.Hash.ToLower())  $([IO.Path]::GetFileName($portable))" |
        Set-Content -LiteralPath $checksum -Encoding ascii

    Write-Host "Portable release: $portable"
    Write-Host "SHA-256: $($hash.Hash.ToLower())"
}
finally {
    Pop-Location
}
