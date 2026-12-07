param(
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path (Split-Path -Parent $root) ".venv-d2rprice\Scripts\python.exe"
$version = "0.2.15"
$output = Join-Path $root "dist\D2R-OCR-Tester-$version"
$portable = Join-Path $root "dist\D2R-OCR-Tester-$version-portable-x64.zip"

if (-not (Test-Path -LiteralPath $python)) {
    throw "Python environment not found: $python"
}

Push-Location $root
try {
    if (-not $SkipTests) {
        $env:QT_QPA_PLATFORM = "offscreen"
        & $python -B -m unittest -q test_ocr_text test_ocr_alias_resolver test_base_info test_item_identity test_item_variables test_item_affixes test_item_states
        if ($LASTEXITCODE -ne 0) {
            throw "OCR tests failed; build stopped."
        }
    }
    $env:OCR_TESTER_VERSION = $version
    & $python -m PyInstaller --noconfirm --clean "OCRTester.spec"
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller build failed."
    }
    if (-not (Test-Path -LiteralPath (Join-Path $output "D2R-OCR-Tester.exe"))) {
        throw "Built OCR tester not found: $output"
    }
    $buildInfo = @(
        "Product: D2R 装备截图 OCR 测试器",
        "Version: $version",
        "Built: $((Get-Date).ToString('yyyy-MM-dd HH:mm:ss K'))",
        "Engine: RapidOCR / ONNX Runtime",
        "Target: Windows x64"
    ) -join [Environment]::NewLine
    $buildInfo | Set-Content -LiteralPath (Join-Path $output "BUILD-INFO.txt") -Encoding utf8
    if (Test-Path -LiteralPath $portable) {
        Remove-Item -LiteralPath $portable -Force
    }
    Compress-Archive -LiteralPath $output -DestinationPath $portable -CompressionLevel Optimal
    $hash = Get-FileHash -LiteralPath $portable -Algorithm SHA256
    "$($hash.Hash.ToLower())  $([IO.Path]::GetFileName($portable))" |
        Set-Content -LiteralPath "$portable.sha256" -Encoding ascii
    Write-Host "OCR tester: $portable"
    Write-Host "SHA-256: $($hash.Hash.ToLower())"
}
finally {
    Pop-Location
}
