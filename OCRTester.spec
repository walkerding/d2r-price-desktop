# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_all


project_root = Path(SPECPATH)
product_version = os.environ.get("OCR_TESTER_VERSION", "dev")
product_name = f"D2R-OCR-Tester-{product_version}"
rapidocr_datas, rapidocr_binaries, rapidocr_hidden = collect_all("rapidocr")

datas = [
    (str(project_root / "requirements-ocr-tester.txt"), "."),
    (str(project_root / "data"), "data"),
    (
        str(
            project_root
            / "vendor"
            / "d2rprice_data"
            / "final_items_v3.json"
        ),
        "vendor/d2rprice_data",
    ),
]
datas.extend(rapidocr_datas)

a = Analysis(
    [str(project_root / "ocr_tester.py")],
    pathex=[
        str(project_root),
    ],
    binaries=rapidocr_binaries,
    datas=datas,
    hiddenimports=rapidocr_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebEngineQuick",
    ],
    noarchive=False,
    optimize=1,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="D2R-OCR-Tester",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(project_root / "assets" / "app.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=product_name,
)
