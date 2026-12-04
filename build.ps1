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

    # Test fixtures stay in source control, but production packages are
    # live-only and must not ship the historical sample directory.
    $appRoot = Join-Path $root "dist\D2RPriceDesktop"
    $sampleDirs = @(
        (Join-Path $appRoot "_internal\vendor\d2rprice_data\samples"),
        (Join-Path $appRoot "vendor\d2rprice_data\samples")
    )
    foreach ($sampleDir in $sampleDirs) {
        if (-not (Test-Path -LiteralPath $sampleDir)) {
            continue
        }
        $resolved = (Resolve-Path -LiteralPath $sampleDir).Path
        if (-not $resolved.StartsWith(
            (Resolve-Path -LiteralPath $appRoot).Path,
            [StringComparison]::OrdinalIgnoreCase
        )) {
            throw "Refusing to remove unexpected sample path: $resolved"
        }
        Remove-Item -LiteralPath $resolved -Recurse -Force
    }

    $buildInfo = @(
        "Product: D2R 国服查价器",
        "Version: 0.1.16",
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
