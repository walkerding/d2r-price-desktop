# -*- coding: utf-8 -*-
"""GUI launcher that never fails silently."""
from __future__ import annotations

import ctypes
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
        pass


def main() -> int:
    try:
        from app import run
        return run()
    except BaseException:
        details = traceback.format_exc()
        runtime = Path(__file__).resolve().parent / "runtime"
        runtime.mkdir(exist_ok=True)
        log_path = runtime / "startup-error.log"
        log_path.write_text(
            datetime.now().isoformat(timespec="seconds") + "\n" + details,
            encoding="utf-8",
        )
        show_error(
            "程序没有成功启动。\n\n"
            f"错误已经写入：\n{log_path}\n\n"
            "请把该文件发给开发者。"
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

