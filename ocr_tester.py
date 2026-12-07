"""Standalone local OCR tester for D2R item screenshots."""
from __future__ import annotations

import sys
import traceback
from html import escape
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QThread, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QImage, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import ocr_text
import base_info
import item_affixes
import item_identity
import item_states
import item_variables


class ImagePreview(QLabel):
    imageDropped = Signal(QImage)

    def __init__(self) -> None:
        super().__init__()
        self._image = QImage()
        self.setAcceptDrops(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(320, 360)
        self.setWordWrap(True)
        self.setText(
            "将装备截图拖到这里\n"
            "也可以点击“从剪贴板粘贴”或“选择图片”"
        )

    def set_image(self, image: QImage) -> None:
        self._image = QImage(image)
        pixmap = QPixmap.fromImage(self._image)
        self.setPixmap(pixmap.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ))

    def clear_image(self) -> None:
        self._image = QImage()
        self.setPixmap(QPixmap())
        self.setText("尚未选择装备截图")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not self._image.isNull():
            self.set_image(self._image)

    def dragEnterEvent(self, event) -> None:
        mime = event.mimeData()
        if mime.hasImage():
            event.acceptProposedAction()
            return
        if mime.hasUrls() and any(
            url.isLocalFile()
            and Path(url.toLocalFile()).suffix.lower()
            in ocr_text.SUPPORTED_SUFFIXES
            for url in mime.urls()
        ):
            event.acceptProposedAction()
            return
        event.ignore()

    def dropEvent(self, event) -> None:
        mime = event.mimeData()
        for url in mime.urls():
            path = Path(url.toLocalFile())
            if (
                url.isLocalFile()
                and path.suffix.lower() in ocr_text.SUPPORTED_SUFFIXES
            ):
                image = QImage(str(path))
                if not image.isNull():
                    self.imageDropped.emit(image)
                    event.acceptProposedAction()
                    return
        event.ignore()


class OCRWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, image_bytes: bytes) -> None:
        super().__init__()
        self.image_bytes = image_bytes

    def run(self) -> None:
        try:
            result = ocr_text.recognize_image(self.image_bytes)
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class OCRTesterWindow(QMainWindow):
    applyRequested = Signal(object)

    def __init__(self, *, apply_enabled: bool = False) -> None:
        super().__init__()
        self.apply_enabled = apply_enabled
        self.setWindowTitle("D2R 装备截图 OCR 测试器")
        self.resize(1280, 800)
        self._image = QImage()
        self._result: ocr_text.OCRResult | None = None
        self._identity: item_identity.IdentityResult | None = None
        self._variable_extraction: item_variables.VariableExtraction | None = None
        self._state_extraction: item_states.ItemStateExtraction | None = None
        self._affix_extraction: item_affixes.AffixExtraction | None = None
        self._base_info: base_info.BaseInfoExtraction | None = None
        self._worker: OCRWorker | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        heading = QLabel("D2R 装备截图 OCR 测试器")
        heading.setObjectName("heading")
        layout.addWidget(heading)
        note = QLabel(
            "本地离线识别，不上传截图。当前版本会识别文字并判断"
            "道具/装备身份、蓝黄词条和固定变量，但不会发起查价。"
        )
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)

        toolbar = QHBoxLayout()
        paste = QPushButton("从剪贴板粘贴")
        paste.clicked.connect(self.paste_image)
        toolbar.addWidget(paste)
        choose = QPushButton("选择图片")
        choose.clicked.connect(self.choose_image)
        toolbar.addWidget(choose)
        clear = QPushButton("清除")
        clear.clicked.connect(self.clear_image)
        toolbar.addWidget(clear)
        toolbar.addStretch(1)
        self.run_button = QPushButton("识别文字")
        self.run_button.setObjectName("primary")
        self.run_button.setEnabled(False)
        self.run_button.clicked.connect(self.start_ocr)
        toolbar.addWidget(self.run_button)
        layout.addLayout(toolbar)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        self.preview = ImagePreview()
        self.preview.imageDropped.connect(self.set_image)
        splitter.addWidget(self.preview)

        result_panel = QFrame()
        result_panel.setObjectName("panel")
        result_layout = QVBoxLayout(result_panel)
        result_layout.setContentsMargins(12, 10, 12, 10)
        result_title = QLabel("识别结果")
        result_title.setObjectName("section")
        result_layout.addWidget(result_title)
        self.meta = QLabel("识别后会按从上到下的顺序列出每一行文字。")
        self.meta.setObjectName("muted")
        self.meta.setWordWrap(True)
        result_layout.addWidget(self.meta)

        identity_frame = QFrame()
        identity_frame.setObjectName("identityPanel")
        identity_frame.setMinimumHeight(112)
        identity_layout = QVBoxLayout(identity_frame)
        identity_layout.setContentsMargins(10, 8, 10, 8)
        identity_layout.setSpacing(4)
        identity_title = QLabel("装备判断")
        identity_title.setObjectName("section")
        identity_layout.addWidget(identity_title)
        self.identity_label = QLabel(
            "完成文字识别后，这里会显示道具/装备分类、底材、"
            "装备候选和判断依据。"
        )
        self.identity_label.setObjectName("identityText")
        self.identity_label.setWordWrap(True)
        self.identity_label.setMinimumHeight(82)
        self.identity_label.setTextFormat(Qt.TextFormat.RichText)
        identity_layout.addWidget(self.identity_label)
        result_layout.addWidget(identity_frame)

        self.variable_frame = QFrame()
        self.variable_frame.setObjectName("variablePanel")
        variable_layout = QVBoxLayout(self.variable_frame)
        variable_layout.setContentsMargins(10, 8, 10, 8)
        variable_layout.setSpacing(4)
        self.variable_title = QLabel("变量识别")
        self.variable_title.setObjectName("section")
        variable_layout.addWidget(self.variable_title)
        self.variable_table = QTableWidget(0, 4)
        self.variable_table.setHorizontalHeaderLabels([
            "变量",
            "合法范围",
            "识别值",
            "状态",
        ])
        self.variable_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.variable_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.variable_table.setAlternatingRowColors(True)
        self.variable_table.verticalHeader().setVisible(False)
        self.variable_table.horizontalHeader().setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.Stretch,
        )
        for column in (1, 2, 3):
            self.variable_table.horizontalHeader().setSectionResizeMode(
                column,
                QHeaderView.ResizeMode.ResizeToContents,
            )
        self.variable_table.setMinimumHeight(150)
        variable_layout.addWidget(self.variable_table)
        self.variable_frame.setVisible(False)
        result_layout.addWidget(self.variable_frame)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([
            "行",
            "颜色",
            "置信度",
            "识别文字",
        ])
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.ResizeToContents,
        )
        self.table.horizontalHeader().setSectionResizeMode(
            1,
            QHeaderView.ResizeMode.ResizeToContents,
        )
        self.table.horizontalHeader().setSectionResizeMode(
            2,
            QHeaderView.ResizeMode.ResizeToContents,
        )
        self.table.horizontalHeader().setSectionResizeMode(
            3,
            QHeaderView.ResizeMode.Stretch,
        )
        result_layout.addWidget(self.table, 1)

        action_row = QHBoxLayout()
        self.copy_button = QPushButton("复制全部文字")
        self.copy_button.setEnabled(False)
        self.copy_button.clicked.connect(self.copy_text)
        action_row.addWidget(self.copy_button)
        self.apply_button = QPushButton("应用到查价器")
        self.apply_button.setObjectName("primary")
        self.apply_button.setEnabled(False)
        self.apply_button.setVisible(self.apply_enabled)
        self.apply_button.clicked.connect(self.apply_to_main)
        action_row.addWidget(self.apply_button)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        action_row.addWidget(self.status, 1)
        result_layout.addLayout(action_row)
        splitter.addWidget(result_panel)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([580, 650])
        layout.addWidget(splitter, 1)

        self.setStyleSheet("""
            QMainWindow, QWidget {
                background: #ebe7dd;
                color: #24231f;
                font-family: "Microsoft YaHei UI";
                font-size: 9pt;
            }
            QLabel#heading {
                font-size: 21px;
                font-weight: 700;
                color: #7b2f20;
            }
            QLabel#section {
                font-size: 13px;
                font-weight: 700;
                color: #5f2a20;
            }
            QLabel#muted { color: #6d675c; }
            QLabel {
                background: transparent;
            }
            QLabel[drag="true"] {
                background: #1d1d1b;
                border: 1px dashed #91836e;
                border-radius: 8px;
                color: #ded6c8;
                padding: 12px;
            }
            QFrame#panel {
                background: #fffdf8;
                border: 1px solid #d8d0c2;
                border-radius: 8px;
            }
            QFrame#identityPanel {
                background: #f5f0e7;
                border: 1px solid #ddcfba;
                border-radius: 7px;
            }
            QFrame#variablePanel {
                background: #f2f6ef;
                border: 1px solid #cfddc8;
                border-radius: 7px;
            }
            QLabel#identityText {
                color: #3d3831;
            }
            QPushButton {
                background: #f4eee5;
                border: 1px solid #c8bdaa;
                border-radius: 6px;
                min-height: 28px;
                padding: 4px 14px;
            }
            QPushButton:hover { background: #eee5d8; }
            QPushButton:disabled { color: #a49c90; }
            QPushButton#primary {
                background: #7b2f20;
                color: white;
                border: none;
                font-weight: 700;
                min-width: 108px;
            }
            QPushButton#primary:hover { background: #8c3a29; }
            QTableWidget {
                background: #fffdf8;
                alternate-background-color: #f8f5ee;
                border: 1px solid #d8d0c2;
                border-radius: 6px;
            }
            QHeaderView::section {
                background: #eee8dc;
                border: none;
                border-bottom: 1px solid #d8d0c2;
                padding: 6px;
                font-weight: 600;
            }
        """)
        self.preview.setProperty("drag", True)
        self.preview.setStyleSheet(
            "background: #1d1d1b; border: 1px dashed #91836e; "
            "border-radius: 8px; color: #ded6c8; padding: 12px;"
        )

    def set_image(self, image: QImage) -> None:
        if image.isNull():
            return
        self._image = QImage(image)
        self._result = None
        self._identity = None
        self._variable_extraction = None
        self._state_extraction = None
        self._affix_extraction = None
        self._base_info = None
        self.preview.set_image(self._image)
        self.table.setRowCount(0)
        self.copy_button.setEnabled(False)
        self.apply_button.setEnabled(False)
        self.run_button.setEnabled(True)
        self.status.setText("")
        self.identity_label.setText(
            "完成文字识别后，这里会显示装备判断结果。"
        )
        self.variable_frame.setVisible(False)
        self.variable_table.setRowCount(0)
        self.meta.setText(
            f"图片尺寸：{image.width()} × {image.height()}。"
            "点击“识别文字”开始本地识别。"
        )

    def paste_image(self) -> None:
        clipboard = QApplication.clipboard()
        mime = clipboard.mimeData()
        if mime.hasImage():
            image = clipboard.image()
            if not image.isNull():
                self.set_image(image)
                return
        for url in mime.urls():
            path = Path(url.toLocalFile())
            if (
                url.isLocalFile()
                and path.suffix.lower() in ocr_text.SUPPORTED_SUFFIXES
            ):
                image = QImage(str(path))
                if not image.isNull():
                    self.set_image(image)
                    return
        QMessageBox.information(
            self,
            "剪贴板中没有图片",
            "请先截图，或复制一个图片文件。",
        )

    def choose_image(self) -> None:
        filename, _selected_filter = QFileDialog.getOpenFileName(
            self,
            "选择装备截图",
            "",
            "图片 (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff)",
        )
        if filename:
            image = QImage(filename)
            if image.isNull():
                QMessageBox.warning(self, "图片无法打开", filename)
            else:
                self.set_image(image)

    def clear_image(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        self._image = QImage()
        self._result = None
        self._identity = None
        self._variable_extraction = None
        self._state_extraction = None
        self._affix_extraction = None
        self._base_info = None
        self.preview.clear_image()
        self.table.setRowCount(0)
        self.run_button.setEnabled(False)
        self.copy_button.setEnabled(False)
        self.apply_button.setEnabled(False)
        self.status.setText("")
        self.identity_label.setText(
            "完成文字识别后，这里会显示装备判断结果。"
        )
        self.variable_frame.setVisible(False)
        self.variable_table.setRowCount(0)
        self.meta.setText("识别后会按从上到下的顺序列出每一行文字。")

    def start_ocr(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        if self._image.isNull():
            return
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not self._image.save(buffer, "PNG"):
            return
        self.run_button.setEnabled(False)
        self.table.setRowCount(0)
        self.status.setText("正在加载本地 OCR 并识别文字…")
        self._worker = OCRWorker(bytes(buffer.data()))
        self._worker.completed.connect(self._finished)
        self._worker.failed.connect(self._failed)
        self._worker.finished.connect(self._stopped)
        self._worker.start()

    def _finished(self, result: ocr_text.OCRResult) -> None:
        self._result = result
        self._identity = item_identity.identify_lines(
            [line.text for line in result.lines],
            colors=[line.color_name for line in result.lines],
        )
        self.table.setRowCount(len(result.lines))
        for row, line in enumerate(result.lines):
            self.table.setItem(
                row,
                0,
                QTableWidgetItem(str(row + 1)),
            )
            color_labels = {
                "blue": "蓝色",
                "yellow": "黄色",
                "orange": "橙色",
                "green": "绿色",
                "red": "红色",
                "neutral": "灰白",
            }
            color_item = QTableWidgetItem(
                color_labels.get(line.color_name, "未知")
            )
            color_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if line.color_rgb is not None:
                color_item.setForeground(QBrush(QColor(*line.color_rgb)))
                color_item.setToolTip(f"RGB: {line.color_rgb}")
            else:
                color_item.setToolTip(f"识别类别：{line.color_name}")
            self.table.setItem(row, 1, color_item)
            confidence = QTableWidgetItem(f"{line.confidence:.1%}")
            confidence.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            color = (
                "#23633d"
                if line.confidence >= 0.9
                else "#8a5b12"
                if line.confidence >= 0.75
                else "#a23428"
            )
            confidence.setForeground(QBrush(QColor(color)))
            self.table.setItem(row, 2, confidence)
            text_item = QTableWidgetItem(line.text)
            text_item.setToolTip(
                f"原始识别：{line.raw_text}\n坐标：{line.box}"
            )
            self.table.setItem(row, 3, text_item)
        self.copy_button.setEnabled(bool(result.lines))
        self.meta.setText(
            f"识别到 {len(result.lines)} 行文字，"
            f"图片 {result.width} × {result.height}，"
            f"预处理放大 {result.scale:.2f} 倍。"
        )
        self.status.setText(
            f"识别完成，OCR 推理 {result.elapsed_ms} ms。"
        )
        self._render_identity(self._identity)
        self._render_variables(self._identity, result)
        self.apply_button.setEnabled(
            self.apply_enabled
            and self._identity.subject != "无法判断"
        )

    def _render_identity(
        self,
        identity: item_identity.IdentityResult,
    ) -> None:
        if identity.unresolved:
            status = "需人工确认"
            color = "#9a5c12"
        else:
            status = "已识别"
            color = "#23633d"
        lines = [
            f"<b style='color:{color}'>{escape(status)}</b> · "
            f"{escape(identity.subject)}"
        ]
        if identity.category:
            lines.append(
                f"分类：{escape(identity.category)}"
            )
        if identity.quality:
            lines.append(
                f"品质：{escape(identity.quality)}"
            )
        if identity.base_name:
            line_text = (
                f"（第 {identity.base_line + 1} 行）"
                if identity.base_line is not None
                else ""
            )
            lines.append(
                f"底材：<b>{escape(identity.base_name)}</b>{line_text}"
            )
        if identity.candidates:
            candidate_text = "；".join(
                f"{escape(candidate.name)} {candidate.score:.0%}"
                for candidate in identity.candidates[:3]
            )
            lines.append(f"候选：{candidate_text}")
        lines.append(f"置信度：{identity.confidence:.0%}")
        if identity.evidence:
            lines.append(
                "依据：" + escape("；".join(identity.evidence[:3]))
            )
        self.identity_label.setText("<br>".join(lines))

    def _render_variables(
        self,
        identity: item_identity.IdentityResult,
        result: ocr_text.OCRResult,
    ) -> None:
        self._variable_extraction = None
        self._state_extraction = None
        self._affix_extraction = None
        self._base_info = None
        self.variable_table.setRowCount(0)
        self.variable_frame.setVisible(False)
        lines = tuple(line.text for line in result.lines)
        charm_quality = identity.category == "护身符" and not identity.candidates
        if (
            identity.quality in {
            "蓝装",
            "黄装",
            "手工装",
            "蓝装/黄装候选",
            "黄装/手工装候选",
            }
            or (
                charm_quality
                and identity.quality in {
                    "蓝色护身符",
                    "黄色护身符",
                    "手工护身符",
                }
            )
        ) and identity.base_name:
            extraction = item_affixes.extract_affixes(
                identity.base_name,
                lines,
                quality=identity.quality,
                base_line=identity.base_line,
            )
            if extraction.matches or extraction.unmatched_lines:
                self._render_affix_extraction(extraction)
                return
        if identity.category == "白装底材" and identity.base_name:
            normalized = base_info.extract_base_info(
                identity.base_name,
                lines,
                base_line=identity.base_line,
            )
            self._render_base_info(normalized)
            return
        if identity.candidates:
            candidate = identity.candidates[0]
            category = (
                "暗金"
                if candidate.category.startswith("暗金")
                else candidate.category
            )
            extraction = item_variables.extract_variables(
                candidate.key,
                candidate.name,
                category,
                lines,
                start_line=(
                    identity.base_line + 1
                    if identity.base_line is not None
                    else 1
                    if category == "符文之语"
                    else 0
                ),
                allow_pre_start_metadata=True,
            )
        elif identity.base_name:
            extraction = item_variables.extract_base_variables(
                identity.base_name,
                lines,
                start_line=(
                    identity.base_line + 1
                    if identity.base_line is not None
                    else 0
                ),
            )
        else:
            return
        if not extraction.definitions:
            return
        self._variable_extraction = extraction
        self.variable_title.setText("变量识别")
        self.variable_table.setHorizontalHeaderLabels([
            "变量",
            "合法范围",
            "识别值",
            "状态",
        ])
        self.variable_frame.setVisible(True)
        self.variable_table.setRowCount(len(extraction.matches))
        status_labels = {
            "matched": "已识别",
            "missing": "未找到",
            "value_missing": "有词条但缺数值",
            "ambiguous": "数值有歧义",
        }
        for row, match in enumerate(extraction.matches):
            definition = match.definition
            self.variable_table.setItem(
                row,
                0,
                QTableWidgetItem(definition.label),
            )
            self.variable_table.setItem(
                row,
                1,
                QTableWidgetItem(
                    f"{definition.minimum}–{definition.maximum}"
                ),
            )
            value_text = ""
            if match.status == "matched":
                value_text = (
                    f"{match.value} · {match.matched_text}"
                    if match.matched_text
                    and match.matched_text != definition.label
                    else str(match.value)
                )
            value_item = QTableWidgetItem(value_text)
            if match.line:
                value_item.setToolTip(
                    f"第 {match.line_index + 1} 行：{match.line}"
                    if match.line_index is not None
                    else match.line
                )
            self.variable_table.setItem(row, 2, value_item)
            status_item = QTableWidgetItem(
                status_labels.get(match.status, match.status)
            )
            colors = {
                "matched": "#23633d",
                "missing": "#8a8175",
                "value_missing": "#9a5c12",
                "ambiguous": "#a23428",
            }
            status_item.setForeground(QBrush(QColor(
                colors.get(match.status, "#6d675c")
            )))
            self.variable_table.setItem(row, 3, status_item)
        state = item_states.extract_item_state(
            candidate.key,
            candidate.name,
            category,
            identity.base_name,
            lines,
            base_line=identity.base_line,
            variables=extraction,
        )
        if state.fields:
            self._state_extraction = state
            self.variable_title.setText("变量与状态识别")
            self.variable_table.setHorizontalHeaderLabels([
                "词条 / 状态",
                "范围 / 说明",
                "识别值",
                "状态",
            ])
            start_row = self.variable_table.rowCount()
            self.variable_table.setRowCount(start_row + len(state.fields))
            for offset, field in enumerate(state.fields):
                row = start_row + offset
                self.variable_table.setItem(
                    row,
                    0,
                    QTableWidgetItem(field.label),
                )
                self.variable_table.setItem(
                    row,
                    1,
                    QTableWidgetItem(""),
                )
                value_item = QTableWidgetItem(field.value)
                if field.line:
                    value_item.setToolTip(field.line)
                self.variable_table.setItem(row, 2, value_item)
                status_item = QTableWidgetItem(field.status)
                status_item.setForeground(QBrush(QColor(
                    {
                        "已识别": "#23633d",
                        "默认判断": "#5b6f8a",
                        "需人工确认": "#9a5c12",
                    }.get(field.status, "#6d675c")
                )))
                self.variable_table.setItem(row, 3, status_item)

    def _render_affix_extraction(
        self,
        extraction: item_affixes.AffixExtraction,
    ) -> None:
        self._affix_extraction = extraction
        self.variable_title.setText(
            f"{item_affixes.QUALITY_LABELS.get(extraction.quality, extraction.quality)}"
            f"词条识别 · 已识别 {len(extraction.matches)} 条"
        )
        self.variable_table.setHorizontalHeaderLabels([
            "词条",
            "部位范围",
            "OCR数值",
            "状态",
        ])
        rows = len(extraction.matches) + len(extraction.unmatched_lines)
        self.variable_table.setRowCount(rows)
        status_labels = {
            "matched": "已匹配",
            "outside": "超出该部位范围",
            "value_missing": "有词条但缺数值",
        }
        status_colors = {
            "matched": "#23633d",
            "outside": "#a23428",
            "value_missing": "#9a5c12",
        }
        row = 0
        for match in extraction.matches:
            definition = match.definition
            label_item = QTableWidgetItem(definition.label)
            label_item.setToolTip(
                f"类别：{definition.category}；"
                f"关键词：{match.matched_text}"
            )
            self.variable_table.setItem(row, 0, label_item)
            self.variable_table.setItem(
                row,
                1,
                QTableWidgetItem(
                    f"{definition.minimum}–{definition.maximum}"
                ),
            )
            value_item = QTableWidgetItem(match.value_text)
            if match.line_index is not None:
                value_item.setToolTip(
                    f"第 {match.line_index + 1} 行：{match.line}"
                )
            self.variable_table.setItem(row, 2, value_item)
            status_item = QTableWidgetItem(
                status_labels.get(match.status, match.status)
            )
            status_item.setForeground(QBrush(QColor(
                status_colors.get(match.status, "#6d675c")
            )))
            self.variable_table.setItem(row, 3, status_item)
            row += 1
        for line in extraction.unmatched_lines:
            label_item = QTableWidgetItem("未匹配 OCR 行")
            label_item.setForeground(QBrush(QColor("#8a8175")))
            self.variable_table.setItem(row, 0, label_item)
            self.variable_table.setItem(row, 1, QTableWidgetItem(""))
            self.variable_table.setItem(row, 2, QTableWidgetItem(line))
            status_item = QTableWidgetItem("需人工确认")
            status_item.setForeground(QBrush(QColor("#8a8175")))
            self.variable_table.setItem(row, 3, status_item)
            row += 1
        self.variable_frame.setVisible(True)
        if extraction.note:
            self.status.setText(extraction.note)

    def _render_base_info(
        self,
        extraction: base_info.BaseInfoExtraction,
    ) -> None:
        self._base_info = extraction
        recognized = sum(
            field.status in {"已识别", "默认判断"}
            for field in extraction.fields
        )
        self.variable_title.setText(
            f"底材规范化信息 · 已填充 {recognized}/{len(extraction.fields)}"
        )
        self.variable_table.setHorizontalHeaderLabels([
            "字段",
            "规范化值",
            "状态",
            "来源行",
        ])
        rows = len(extraction.fields) + len(extraction.unmatched_lines)
        self.variable_table.setRowCount(rows)
        status_colors = {
            "已识别": "#23633d",
            "默认判断": "#5b6f8a",
            "按底材计算": "#5b6f8a",
            "未找到": "#8a8175",
        }
        row = 0
        for field in extraction.fields:
            self.variable_table.setItem(
                row,
                0,
                QTableWidgetItem(field.label),
            )
            value_item = QTableWidgetItem(field.value)
            if field.line:
                value_item.setToolTip(field.line)
            self.variable_table.setItem(row, 1, value_item)
            status_item = QTableWidgetItem(field.status)
            status_item.setForeground(QBrush(QColor(
                status_colors.get(field.status, "#6d675c")
            )))
            self.variable_table.setItem(row, 2, status_item)
            source = ""
            if field.line_index is not None:
                source = (
                    f"第 {field.line_index + 1} 行："
                    f"{field.line}"
                )
            self.variable_table.setItem(
                row,
                3,
                QTableWidgetItem(source),
            )
            row += 1
        for line in extraction.unmatched_lines:
            label_item = QTableWidgetItem("未匹配 OCR 行")
            label_item.setForeground(QBrush(QColor("#8a8175")))
            self.variable_table.setItem(row, 0, label_item)
            self.variable_table.setItem(row, 1, QTableWidgetItem(""))
            status_item = QTableWidgetItem("需人工确认")
            status_item.setForeground(QBrush(QColor("#8a8175")))
            self.variable_table.setItem(row, 2, status_item)
            self.variable_table.setItem(row, 3, QTableWidgetItem(line))
            row += 1
        self.variable_frame.setVisible(True)

    def _failed(self, details: str) -> None:
        QMessageBox.critical(
            self,
            "OCR 识别失败",
            details.splitlines()[-1],
        )
        self.status.setText("识别失败，请重试或更换截图。")

    def _stopped(self) -> None:
        self.run_button.setEnabled(not self._image.isNull())

    def copy_text(self) -> None:
        if self._result is not None:
            QApplication.clipboard().setText(self._result.text)
            self.status.setText("全部识别文字已复制。")

    def apply_to_main(self) -> None:
        if self._result is None or self._identity is None:
            return
        self.applyRequested.emit({
            "identity": self._identity,
            "variables": self._variable_extraction,
            "affixes": self._affix_extraction,
            "base_info": self._base_info,
            "states": self._state_extraction,
            "lines": tuple(
                line.text for line in self._result.lines
            ),
        })


def main() -> int:
    app = QApplication(sys.argv)
    app.setFont(QFont("Microsoft YaHei UI", 9))
    window = OCRTesterWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
