param(
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path (Split-Path -Parent $root) ".venv-d2rprice\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $python)) {
    throw "Python environment not found: $python"
}

Push-Location $root
try {
    if (-not $SkipTests) {
        $env:QT_QPA_PLATFORM = "offscreen"
        & $python -B -m unittest discover -q
        if ($LASTEXITCODE -ne 0) {
            throw "Tests failed; build stopped."
        }
    }

    & $python -m PyInstaller --noconfirm --clean "D2RPriceDesktop.spec"
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller build failed."
    }

    $buildInfo = @(
        "Product: D2R 国服查价器",
        "Version: 0.1.10",
        "Built: $((Get-Date).ToString('yyyy-MM-dd HH:mm:ss K'))",
        "Python: $(& $python -c 'import platform; print(platform.python_version())')",
        "Target: Windows x64"
    ) -join [Environment]::NewLine
    $buildInfo | Set-Content -LiteralPath "dist\D2RPriceDesktop\BUILD-INFO.txt" -Encoding utf8

    Write-Host ""
    Write-Host "Build completed: $root\dist\D2RPriceDesktop"
}
finally {
    Pop-Location
}
