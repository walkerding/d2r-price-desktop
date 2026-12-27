# -*- coding: utf-8 -*-
"""GUI launcher that never fails silently."""
from __future__ import annotations

import ctypes
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path


def show_error(message: str) -> None:
    try:
        ctypes.windll.user32.MessageBoxW(
            None,
            message,
            "D2R 查价器启动失败",
            0x10,
        )
    except Exception:
        print(message, file=sys.stderr)


def main() -> int:
    try:
        from app import main as start_desktop
        return start_desktop()
    except BaseException:
        details = traceback.format_exc()
        try:
            try:
                from app_paths import USER_DATA_ROOT as runtime
            except Exception:
                runtime = Path(os.environ.get("D2R_PRICE_USER_DATA", Path(__file__).resolve().parent / "runtime"))
            runtime.mkdir(parents=True, exist_ok=True)
            log_path = runtime / "startup-error.log"
            log_path.write_text(
                datetime.now().isoformat(timespec="seconds") + "\n" + details,
                encoding="utf-8",
            )
        except Exception:
            show_error("程序没有成功启动，且错误日志无法保存。\n\n" + details.strip().splitlines()[-1])
        else:
            show_error("程序没有成功启动。\n\n"
                       f"错误已经写入：\n{log_path}\n\n请把该文件发给开发者。")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

