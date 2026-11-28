"""Render the white weapon taxonomy in the desktop tree."""
from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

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
    white_node = None
    weapon_node = None
    bow_node = None
    polearm_node = None
    selected_sword_node = None
    wand_node = None
    scepter_node = None
    small_scepter_node = None
    dagger_node = None
    iterator = QTreeWidgetItemIterator(window.tree)
    while iterator.value():
        node = iterator.value()
        if node.text(0) == "白色底材":
            white_node = node
        elif white_node is not None and node.text(0) == "武器":
            weapon_node = node
        elif node.text(0) == "职业弓（亚马逊）":
            bow_node = node.child(0) if node.childCount() else node
        elif node.text(0) == "长柄武器（有效底材）":
            polearm_node = node
        elif node.text(0) == "剑（精选）":
            selected_sword_node = node
        elif node.text(0) == "手杖（技能底材）":
            wand_node = node
        elif node.text(0) == "匕首（技能底材）":
            dagger_node = node
        elif node.text(0) == "权杖":
            scepter_node = node.child(0) if node.childCount() else node
            if node.childCount() > 1:
                small_scepter_node = node.child(1)
        iterator += 1
    if white_node is None or weapon_node is None:
        raise RuntimeError("white weapon taxonomy was not built")
    parent = white_node.parent()
    while parent is not None:
        parent.setExpanded(True)
        parent = parent.parent()
    white_node.setExpanded(True)
    weapon_node.setExpanded(True)
    window.tree.scrollToItem(white_node)
    app.processEvents()
    output = (
        Path(__file__).resolve().parents[1]
        / "runtime"
        / "ui_white_weapon_taxonomy.png"
    )
    window.grab().save(str(output))
    if bow_node is not None:
        window.tree.setCurrentItem(bow_node)
        app.processEvents()
        window.grab().save(str(output.with_name("ui_elite_bow.png")))
    if polearm_node is not None:
        window.tree.setCurrentItem(polearm_node)
        app.processEvents()
        window.grab().save(str(output.with_name("ui_polearm.png")))
    if selected_sword_node is not None:
        window.tree.setCurrentItem(selected_sword_node)
        app.processEvents()
        window.grab().save(str(output.with_name("ui_selected_sword.png")))
    if wand_node is not None:
        window.tree.setCurrentItem(wand_node)
        app.processEvents()
        window.wand_skill_combo.setCurrentIndex(
            window.wand_skill_combo.findData("骨矛")
        )
        app.processEvents()
        window.grab().save(str(output.with_name("ui_wand.png")))
    if scepter_node is not None:
        window.tree.setCurrentItem(scepter_node)
        app.processEvents()
        window.grab().save(str(output.with_name("ui_scepter_hammer.png")))
        window.scepter_route_combo.setCurrentIndex(1)
        app.processEvents()
        window.grab().save(str(output.with_name("ui_scepter_fist.png")))
    if small_scepter_node is not None:
        window.tree.setCurrentItem(small_scepter_node)
        app.processEvents()
        window.grab().save(str(output.with_name("ui_scepter_three.png")))
    if dagger_node is not None:
        window.tree.setCurrentItem(dagger_node)
        app.processEvents()
        window.grab().save(str(output.with_name("ui_dagger.png")))
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
