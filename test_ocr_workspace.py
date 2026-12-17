# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QColor

import item_identity
import item_states
import item_variables
import base_info
import ocr_text
import ocr_workspace


class OCRWorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_variable_rows_show_recognized_placeholder_and_apply_edits(self):
        lines = (
            "雷击",
            "女族长标枪",
            "+4 标枪和长矛技能",
            "+200% 强化伤害",
        )
        identity = item_identity.identify_lines(lines)
        candidate = identity.candidates[0]
        variables = item_variables.extract_variables(
            candidate.key,
            candidate.name,
            "暗金",
            lines,
            start_line=identity.base_line + 1,
        )
        states = item_states.extract_item_state(
            candidate.key,
            candidate.name,
            "暗金",
            identity.base_name,
            lines,
            base_line=identity.base_line,
            variables=variables,
        )
        box = ((0, 0), (10, 0), (10, 10), (0, 10))
        ocr = ocr_text.OCRResult(
            lines=tuple(
                ocr_text.OCRTextLine(
                    text=line,
                    raw_text=line,
                    confidence=0.99,
                    box=box,
                )
                for line in lines
            ),
            width=500,
            height=300,
            scale=1,
            elapsed_ms=1,
        )
        fixed, editable, source = ocr_workspace._analysis_fields(
            identity,
            variables,
            None,
            None,
        )
        analysis = ocr_workspace.OCRAnalysis(
            ocr=ocr,
            identity=identity,
            variables=variables,
            states=states,
            fixed=fixed,
            editable=editable,
            editable_source=source,
        )
        workspace = ocr_workspace.OCRWorkspace()
        received = []
        workspace.applyRequested.connect(received.append)
        workspace._recognized(analysis)
        self.assertEqual(workspace.editable_table.rowCount(), 2)
        placeholders = [
            edit.placeholderText()
            for _field, edit in workspace._rows
        ]
        self.assertIn("4", placeholders)
        self.assertIn("200", placeholders)
        for field, edit in workspace._rows:
            if field.key == "强化伤害":
                edit.setText("190")
        workspace.apply_results()
        self.assertEqual(received[0]["values"]["强化伤害"], "190")
        workspace.deleteLater()

    def test_clipboard_image_reader_accepts_qt_image(self):
        image = QImage(20, 12, QImage.Format.Format_RGB32)
        image.fill(QColor("#336699"))
        QApplication.clipboard().setImage(image)
        loaded, source = ocr_workspace.clipboard_image()
        self.assertFalse(loaded.isNull())
        self.assertEqual((loaded.width(), loaded.height()), (20, 12))
        self.assertIn(source, {"qt-image", "qt-pixmap"})

    def test_runeword_workspace_contains_base_and_runeword_values(self):
        lines = (
            "精神",
            "神圣小盾",
            "防御:150",
            "+45 所有抗性",
            "+15% 强化防御",
            "4孔",
            "+89 法力",
        )
        identity = item_identity.identify_lines(
            lines,
            colors=[
                "blue", "neutral", "blue", "blue",
                "blue", "blue", "blue",
            ],
        )
        candidate = identity.candidates[0]
        variables = item_variables.extract_variables(
            candidate.key,
            candidate.name,
            "符文之语",
            lines,
            start_line=identity.base_line + 1,
        )
        base = base_info.extract_base_info(
            identity.base_name,
            lines,
            base_line=identity.base_line,
        )
        _fixed, editable, source = ocr_workspace._analysis_fields(
            identity,
            variables,
            None,
            base,
        )
        fields = {field.key: field.recognized for field in editable}
        self.assertEqual(source, "符文之语底材与变量")
        self.assertEqual(fields["all_resistance"], "45")
        self.assertEqual(fields["法力"], "89")


if __name__ == "__main__":
    unittest.main()
