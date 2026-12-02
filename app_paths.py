"""Stable resource and user-data paths for source and frozen builds."""
from __future__ import annotations

import os
import sys
from pathlib import Path


APP_NAME = "D2RPriceDesktop"
APP_DISPLAY_NAME = "D2R 国服查价器"
APP_VERSION = "0.1.10"

PROJECT_ROOT = Path(__file__).resolve().parent
IS_FROZEN = bool(getattr(sys, "frozen", False))
RESOURCE_ROOT = (
    Path(getattr(sys, "_MEIPASS", PROJECT_ROOT))
    if IS_FROZEN
    else PROJECT_ROOT
)
VENDOR_ROOT = RESOURCE_ROOT / "vendor"
ASSET_DIR = RESOURCE_ROOT / "assets"
APP_ICON = ASSET_DIR / "app.ico"

SOURCE_ROOT = Path(
    os.environ.get("D2R_PRICE_SOURCE", VENDOR_ROOT)
).resolve()
PRICING_PACKAGE_ROOT = SOURCE_ROOT / "d2rprice"
DATABASE_PATH = Path(
    os.environ.get(
        "D2R_PRICE_DATABASE",
        VENDOR_ROOT / "d2rprice_data" / "final_items_v3.json",
    )
).resolve()
CATALOG_PATH = Path(
    os.environ.get(
        "D2R_PRICE_CATALOG",
        VENDOR_ROOT / "d2rprice_data" / "dd373_catalog.json",
    )
).resolve()
SAMPLE_DIR = Path(
    os.environ.get(
        "D2R_PRICE_SAMPLES",
        VENDOR_ROOT / "d2rprice_data" / "samples",
    )
).resolve()

if IS_FROZEN:
    _local_app_data = Path(
        os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")
    )
    USER_DATA_ROOT = Path(
        os.environ.get(
            "D2R_PRICE_USER_DATA",
            _local_app_data / APP_NAME,
        )
    ).resolve()
else:
    USER_DATA_ROOT = Path(
        os.environ.get("D2R_PRICE_USER_DATA", PROJECT_ROOT / "runtime")
    ).resolve()

LOCAL_RUNTIME = USER_DATA_ROOT
LOCAL_CACHE = LOCAL_RUNTIME / "cache"


def ensure_user_data_dirs() -> None:
    LOCAL_RUNTIME.mkdir(parents=True, exist_ok=True)
    LOCAL_CACHE.mkdir(parents=True, exist_ok=True)


def validation_error() -> str:
    missing = [
        str(path)
        for path in (
            DATABASE_PATH,
            CATALOG_PATH,
            SAMPLE_DIR,
            PRICING_PACKAGE_ROOT,
        )
        if not path.exists()
    ]
    return (
        "应用数据不完整，缺少：\n" + "\n".join(missing)
        if missing
        else ""
    )
