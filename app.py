# -*- coding: utf-8 -*-
"""Launch the native D2R price desktop application."""
from __future__ import annotations

import sys
import ctypes
import os
import json
from pathlib import Path


def main() -> int:
    if "--verify-browser" in sys.argv:
        sys.argv.remove("--verify-browser")
        from verification_helper import main as verify_main

        return verify_main()

    import app_paths
    from app_paths import ensure_user_data_dirs, validation_error

    if "--smoke-test" in sys.argv:
        index = sys.argv.index("--smoke-test")
        try:
            output = Path(sys.argv[index + 1]).resolve()
        except IndexError:
            return 3
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ["D2R_PRICE_DISABLE_STARTUP_VERIFY"] = "1"
        ensure_user_data_dirs()
        payload = {"ok": False, "stage": "starting"}

        def write_stage(**values) -> None:
            payload.update(values)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        try:
            import core
            write_stage(stage="core-imported")
            from PySide6.QtWidgets import QApplication
            write_stage(stage="qt-imported")
            from ui import MainWindow
            write_stage(stage="ui-imported")

            app = QApplication.instance() or QApplication([])
            write_stage(stage="application-created")
            window = MainWindow()
            write_stage(stage="window-created")
            window.show()
            app.processEvents()
            window.open_ocr_tester()
            app.processEvents()
            if window.ocr_workspace is None:
                raise RuntimeError("integrated OCR workspace was not created")
            write_stage(stage="ocr-window-ready")
            import ocr_text
            ocr_text._get_engine()
            write_stage(stage="ocr-engine-ready")
            write_stage(
                stage="window-ready",
                ok=True,
                frozen=bool(getattr(sys, "frozen", False)),
                items=len(core.ITEMS),
                currency_cards=len(core.currency_cards()),
                window_title=window.windowTitle(),
                resource_root=str(app_paths.RESOURCE_ROOT),
                user_data_root=str(app_paths.USER_DATA_ROOT),
                validation_error=validation_error(),
            )
            window.close()
        except Exception as exc:
            write_stage(
                stage="failed",
                ok=False,
                error=f"{type(exc).__name__}: {exc}",
            )
        return 0 if payload.get("ok") else 4

    def show_error(message: str) -> None:
        if os.name == "nt":
            ctypes.windll.user32.MessageBoxW(
                None,
                message,
                "D2R 国服查价器",
                0x10,
            )
        else:
            print(message, file=sys.stderr)

    error = validation_error()
    if error:
        show_error(error)
        return 2
    try:
        ensure_user_data_dirs()
    except OSError as exc:
        show_error(
            "无法创建用户数据目录。\n\n"
            f"{app_paths.USER_DATA_ROOT}\n\n"
            f"{type(exc).__name__}: {exc}"
        )
        return 2

    from ui import run

    return run()


if __name__ == "__main__":
    raise SystemExit(main())

