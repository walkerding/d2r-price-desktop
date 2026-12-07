# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
import sys

from PyInstaller.utils.hooks import collect_all, collect_submodules


project_root = Path(SPECPATH)
vendor_root = project_root / "vendor"
sys.path.insert(0, str(vendor_root))

d2rprice_hidden = collect_submodules("d2rprice")
rapidocr_datas, rapidocr_binaries, rapidocr_hidden = collect_all("rapidocr")

datas = [
    (str(project_root / "assets"), "assets"),
    (str(project_root / "data"), "data"),
    (str(project_root / "vendor"), "vendor"),
    (str(project_root / "README.md"), "."),
    (str(project_root / "README-USER.txt"), "."),
    (str(project_root / "THIRD_PARTY_NOTICES.md"), "."),
    (str(project_root / "requirements.txt"), "."),
]
datas.extend(rapidocr_datas)

hiddenimports = [
    *d2rprice_hidden,
    *rapidocr_hidden,
    "ocr_alias_resolver",
    "ocr_text",
    "ocr_workspace",
    "item_affixes",
    "item_identity",
    "item_states",
    "item_variables",
    "base_info",
]

a = Analysis(
    [str(project_root / "app.py")],
    pathex=[
        str(project_root),
        str(vendor_root),
    ],
    binaries=rapidocr_binaries,
    datas=datas,
    hiddenimports=hiddenimports,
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
    name="D2RPriceDesktop",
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
    version=str(project_root / "assets" / "version_info.txt"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="D2RPriceDesktop",
)
