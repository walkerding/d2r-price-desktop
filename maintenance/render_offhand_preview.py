"""Render the two white shield query pages for visual inspection."""
from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QFont, QFontDatabase  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QTreeWidgetItemIterator,
)

import ui  # noqa: E402


def main() -> int:
    app = QApplication.instance() or QApplication([])
    font_path = Path(r"C:\Windows\Fonts\msyh.ttc")
    if font_path.is_file():
        QFontDatabase.addApplicationFont(str(font_path))
        app.setFont(QFont("Microsoft YaHei UI", 9))
    window = ui.MainWindow()
    window.show()
    monarch = None
    paladin = None
    warlock = None
    necro = None
    iterator = QTreeWidgetItemIterator(window.tree)
    while iterator.value():
        node = iterator.value()
        payload = node.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(payload, dict):
            if payload.get("kind") == "monarch_shield":
                monarch = node
            elif payload.get("kind") == "paladin_shield":
                paladin = node
            elif payload.get("kind") == "warlock_book":
                warlock = node
            elif payload.get("kind") == "necro_head":
                necro = node
        iterator += 1
    if (
        monarch is None
        or paladin is None
        or warlock is None
        or necro is None
    ):
        raise RuntimeError("shield entries were not built")

    runtime = Path(__file__).resolve().parents[1] / "runtime"
    window.tree.setCurrentItem(monarch)
    app.processEvents()
    window.grab().save(str(runtime / "ui_monarch_shield.png"))
    window.tree.setCurrentItem(paladin)
    app.processEvents()
    window.grab().save(str(runtime / "ui_paladin_shield.png"))
    window.tree.setCurrentItem(warlock)
    app.processEvents()
    window.grab().save(str(runtime / "ui_warlock_book.png"))
    window.tree.setCurrentItem(necro)
    app.processEvents()
    window.grab().save(str(runtime / "ui_necro_head.png"))
    print(runtime / "ui_monarch_shield.png")
    print(runtime / "ui_paladin_shield.png")
    print(runtime / "ui_warlock_book.png")
    print(runtime / "ui_necro_head.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
