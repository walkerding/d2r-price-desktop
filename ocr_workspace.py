"""Integrated screenshot recognition workspace for the price desktop."""
from __future__ import annotations

import re
import traceback
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QThread, Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import base_info
import core
import item_affixes
import item_identity
import item_states
import item_variables
import ocr_text
import set_query


@dataclass(frozen=True)
class EditableOCRField:
    key: str
    label: str
    minimum: int | None
    maximum: int | None
    recognized: str = ""


@dataclass
class OCRAnalysis:
    ocr: ocr_text.OCRResult
    identity: item_identity.IdentityResult
    variables: item_variables.VariableExtraction | None = None
    affixes: item_affixes.AffixExtraction | None = None
    base: base_info.BaseInfoExtraction | None = None
    states: item_states.ItemStateExtraction | None = None
    fixed: tuple[str, ...] = ()
    editable: tuple[EditableOCRField, ...] = ()
    editable_source: str = ""
    warnings: tuple[str, ...] = ()


class OCRWorkspaceWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, image_bytes: bytes) -> None:
        super().__init__()
        self.image_bytes = image_bytes

    def run(self) -> None:
        try:
            analysis = analyze_image(self.image_bytes)
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(analysis)


class OCRImagePreview(QLabel):
    imageDropped = Signal(QImage)

    def __init__(self) -> None:
        super().__init__("拖入装备截图，或使用上方按钮导入")
        self._image = QImage()
        self.setAcceptDrops(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(280, 360)
        self.setWordWrap(True)
        self.setStyleSheet(
            "background:#1d1d1b;color:#ded6c8;border:1px dashed #91836e;"
            "border-radius:8px;padding:12px;"
        )

    def set_image(self, image: QImage) -> None:
        self._image = QImage(image)
        self.setPixmap(QPixmap.fromImage(self._image).scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not self._image.isNull():
            self.set_image(self._image)

    def dragEnterEvent(self, event) -> None:
        mime = event.mimeData()
        if mime.hasImage() or (
            mime.hasUrls()
            and any(
                url.isLocalFile()
                and Path(url.toLocalFile()).suffix.lower()
                in ocr_text.SUPPORTED_SUFFIXES
                for url in mime.urls()
            )
        ):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        for url in event.mimeData().urls():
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


def _pil_image_to_qimage(image) -> QImage:
    rgba = image.convert("RGBA")
    data = rgba.tobytes("raw", "RGBA")
    qimage = QImage(
        data,
        rgba.width,
        rgba.height,
        rgba.width * 4,
        QImage.Format.Format_RGBA8888,
    )
    return qimage.copy()


def clipboard_image() -> tuple[QImage, str]:
    """Read common Windows screenshot clipboard formats in fallback order."""
    clipboard = QApplication.clipboard()
    mime = clipboard.mimeData()

    image = clipboard.image()
    if not image.isNull():
        return image, "qt-image"

    pixmap = clipboard.pixmap()
    if pixmap is not None and not pixmap.isNull():
        return pixmap.toImage(), "qt-pixmap"

    if mime is not None and mime.hasUrls():
        for url in mime.urls():
            if not url.isLocalFile():
                continue
            path = Path(url.toLocalFile())
            if path.suffix.lower() not in ocr_text.SUPPORTED_SUFFIXES:
                continue
            image = QImage(str(path))
            if not image.isNull():
                return image, "file-url"

    try:
        from PIL import ImageGrab
        grabbed = ImageGrab.grabclipboard()
    except Exception:
        grabbed = None
    if isinstance(grabbed, list):
        for filename in grabbed:
            path = Path(filename)
            if path.suffix.lower() not in ocr_text.SUPPORTED_SUFFIXES:
                continue
            image = QImage(str(path))
            if not image.isNull():
                return image, "pil-file"
    elif grabbed is not None:
        try:
            image = _pil_image_to_qimage(grabbed)
        except Exception:
            image = QImage()
        if not image.isNull():
            return image, "pil-image"
    return QImage(), ""


def _norm_key(text: str) -> str:
    return core.equipment_query._clean(text or "")


def _match_for_label(
    extraction: item_variables.VariableExtraction | None,
    label: str,
) -> item_variables.VariableMatch | None:
    if extraction is None:
        return None
    key = _norm_key(label)
    return next(
        (
            match for match in extraction.matches
            if _norm_key(match.definition.label) == key
        ),
        None,
    )


def _analysis_fields(
    identity: item_identity.IdentityResult,
    variables: item_variables.VariableExtraction | None,
    affixes: item_affixes.AffixExtraction | None,
    base: base_info.BaseInfoExtraction | None,
) -> tuple[tuple[str, ...], tuple[EditableOCRField, ...], str]:
    candidate = identity.candidates[0] if identity.candidates else None
    if candidate is not None and candidate.category.startswith("暗金"):
        detail = core.item_detail(candidate.key)
        editable = []
        for row in detail["variable"]:
            match = _match_for_label(variables, row["text"])
            recognized = (
                str(match.value)
                if match is not None
                and match.status == "matched"
                and match.value is not None
                else ""
            )
            editable.append(EditableOCRField(
                key=row["key"],
                label=(
                    row["text"]
                    .replace("{v1}", "X")
                    .replace("{v}", "X")
                ),
                minimum=row.get("minimum"),
                maximum=row.get("maximum"),
                recognized=recognized,
            ))
        return tuple(detail["fixed"]), tuple(editable), "暗金变量"

    if candidate is not None and candidate.category == "套装":
        item = set_query.item_for(candidate.key)
        editable = []
        for row in item.get("variables") or ():
            match = _match_for_label(variables, row["label"])
            recognized = (
                str(match.value)
                if match is not None
                and match.status == "matched"
                and match.value is not None
                else ""
            )
            editable.append(EditableOCRField(
                key=row["key"],
                label=row["label"],
                minimum=row.get("minimum"),
                maximum=row.get("maximum"),
                recognized=recognized,
            ))
        return tuple(item.get("fixed") or ()), tuple(editable), "套装变量"

    if candidate is not None and candidate.category == "符文之语":
        editable = []
        if base is not None:
            editable.extend(
                EditableOCRField(
                    key=field.key,
                    label=field.label,
                    minimum=None,
                    maximum=None,
                    recognized=field.value,
                )
                for field in base.fields
            )
        if variables is not None:
            matches = {
                _norm_key(match.definition.label): match
                for match in variables.matches
            }
            for definition in variables.definitions:
                match = matches.get(_norm_key(definition.label))
                editable.append(EditableOCRField(
                    key=_norm_key(definition.label),
                    label=definition.label,
                    minimum=definition.minimum,
                    maximum=definition.maximum,
                    recognized=(
                        str(match.value)
                        if match is not None
                        and match.status == "matched"
                        and match.value is not None
                        else ""
                    ),
                ))
        fixed = tuple(base.fixed_lines) if base is not None else ()
        return fixed, tuple(editable), "符文之语底材与变量"

    if affixes is not None and affixes.matches:
        editable = []
        for match in affixes.matches:
            editable.append(EditableOCRField(
                key=match.definition.key,
                label=match.definition.label,
                minimum=match.definition.minimum,
                maximum=match.definition.maximum,
                recognized=match.value_text,
            ))
        if base is not None:
            editable.extend(
                EditableOCRField(
                    key=field.key,
                    label=field.label,
                    minimum=None,
                    maximum=None,
                    recognized=field.value,
                )
                for field in base.fields
            )
        return (), tuple(editable), "装备词条与底材信息"

    if base is not None:
        editable = tuple(
            EditableOCRField(
                key=field.key,
                label=field.label,
                minimum=None,
                maximum=None,
                recognized=field.value,
            )
            for field in base.fields
        )
        return base.fixed_lines, editable, "底材规范化信息"
    return (), (), ""


def analyze_image(source: bytes | str | Path) -> OCRAnalysis:
    result = ocr_text.recognize_image(source)
    lines = tuple(line.text for line in result.lines)
    identity = item_identity.identify_lines(
        lines,
        colors=[line.color_name for line in result.lines],
    )
    variables = None
    affixes = None
    base = None
    states = None
    candidate = identity.candidates[0] if identity.candidates else None
    if candidate is not None:
        category = (
            "暗金"
            if candidate.category.startswith("暗金")
            else candidate.category
        )
        if category in {"暗金", "套装", "符文之语"}:
            variables = item_variables.extract_variables(
                candidate.key,
                candidate.name,
                category,
                lines,
                start_line=(
                    identity.base_line + 1
                    if identity.base_line is not None
                    else 1
                ),
                allow_pre_start_metadata=True,
            )
        if category in {"暗金", "套装"} and identity.base_name:
            states = item_states.extract_item_state(
                candidate.key,
                candidate.name,
                category,
                identity.base_name,
                lines,
                base_line=identity.base_line,
                variables=variables,
            )
        if category == "符文之语" and identity.base_name:
            base = base_info.extract_base_info(
                identity.base_name,
                lines,
                base_line=identity.base_line,
            )
    elif identity.quality in {
        "蓝装",
        "黄装",
        "手工装",
        "蓝装/黄装候选",
        "黄装/手工装候选",
        "蓝色护身符",
        "蓝色护身符/其他护身符",
        "黄色护身符",
        "手工护身符",
        "蓝色珠宝",
        "黄色珠宝",
    } and identity.base_name:
        affixes = item_affixes.extract_affixes(
            identity.base_name,
            lines,
            quality=identity.quality,
            base_line=identity.base_line,
        )
        base = base_info.extract_base_info(
            identity.base_name,
            lines,
            base_line=identity.base_line,
        )
    elif identity.category == "白装底材" and identity.base_name:
        base = base_info.extract_base_info(
            identity.base_name,
            lines,
            base_line=identity.base_line,
        )

    fixed, editable, source_name = _analysis_fields(
        identity,
        variables,
        affixes,
        base,
    )
    warnings = []
    if not identity.candidates and not editable:
        warnings.append("未识别出可规范化的装备或词条。")
    if affixes is not None:
        warnings.extend(
            f"未匹配：{line}" for line in affixes.unmatched_lines
        )
    if base is not None:
        warnings.extend(
            f"未匹配：{line}" for line in base.unmatched_lines
        )
    return OCRAnalysis(
        ocr=result,
        identity=identity,
        variables=variables,
        affixes=affixes,
        base=base,
        states=states,
        fixed=fixed,
        editable=editable,
        editable_source=source_name,
        warnings=tuple(warnings),
    )


class OCRWorkspace(QWidget):
    applyRequested = Signal(object)
    manualRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._image = QImage()
        self._analysis: OCRAnalysis | None = None
        self._worker: OCRWorkspaceWorker | None = None
        self._rows: list[tuple[EditableOCRField, QLineEdit]] = []
        self._state_combos: dict[str, QComboBox] = {}
        self._result_widget: QWidget | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(8)

        title_row = QHBoxLayout()
        title = QLabel("截图识别")
        title.setObjectName("detailTitle")
        title_row.addWidget(title)
        hint = QLabel("识别结果可直接修正，再带入查价设置")
        hint.setObjectName("meta")
        title_row.addWidget(hint, 1)
        self.paste_button = QPushButton("从剪贴板粘贴")
        self.paste_button.clicked.connect(self.paste_image)
        title_row.addWidget(self.paste_button)
        self.choose_button = QPushButton("选择图片")
        self.choose_button.clicked.connect(self.choose_image)
        title_row.addWidget(self.choose_button)
        self.run_button = QPushButton("开始识别")
        self.run_button.setObjectName("primaryButton")
        self.run_button.setEnabled(False)
        self.run_button.clicked.connect(self.start_recognition)
        title_row.addWidget(self.run_button)
        root.addLayout(title_row)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        self.preview = OCRImagePreview()
        self.preview.imageDropped.connect(self.set_image)
        splitter.addWidget(self.preview)

        self.result_panel = QFrame()
        self.result_panel.setObjectName("variableBlock")
        result_layout = QVBoxLayout(self.result_panel)
        result_layout.setContentsMargins(12, 10, 12, 10)
        result_layout.setSpacing(9)
        identity_card = QFrame()
        identity_card.setObjectName("ocrIdentityCard")
        identity_layout = QVBoxLayout(identity_card)
        identity_layout.setContentsMargins(12, 10, 12, 10)
        identity_layout.setSpacing(4)
        identity_head = QHBoxLayout()
        self.identity_name = QLabel("尚未识别")
        self.identity_name.setObjectName("ocrIdentityName")
        identity_head.addWidget(self.identity_name, 1)
        self.identity_confidence = QLabel("")
        self.identity_confidence.setObjectName("ocrConfidence")
        identity_head.addWidget(self.identity_confidence)
        identity_layout.addLayout(identity_head)
        self.identity_meta = QLabel("")
        self.identity_meta.setWordWrap(True)
        self.identity_meta.setObjectName("meta")
        identity_layout.addWidget(self.identity_meta)
        self.identity_label = QLabel(
            "识别后将在这里显示装备判断。"
        )
        self.identity_label.setWordWrap(True)
        result_layout.addWidget(identity_card)

        self.fixed_label = QLabel("固定词条")
        self.fixed_label.setWordWrap(True)
        self.fixed_label.setObjectName("ocrFixedBlock")
        result_layout.addWidget(self.fixed_label)

        self.editable_title = QLabel("可变词条")
        self.editable_title.setObjectName("section")
        result_layout.addWidget(self.editable_title)
        self.editable_table = QTableWidget(0, 3)
        self.editable_table.setHorizontalHeaderLabels([
            "词条 / 字段",
            "范围",
            "识别值（可修改）",
        ])
        self.editable_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.editable_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.editable_table.verticalHeader().setVisible(False)
        self.editable_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        self.editable_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents
        )
        self.editable_table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.Stretch
        )
        self.editable_table.setMinimumHeight(150)
        result_layout.addWidget(self.editable_table)

        self.state_title = QLabel("状态")
        self.state_title.setObjectName("section")
        result_layout.addWidget(self.state_title)
        self.state_table = QTableWidget(0, 2)
        self.state_table.setHorizontalHeaderLabels(["状态", "当前值"])
        self.state_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.state_table.verticalHeader().setVisible(False)
        self.state_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        self.state_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        self.state_table.setMaximumHeight(130)
        result_layout.addWidget(self.state_table)

        self.raw_text = QPlainTextEdit()
        self.raw_text.setReadOnly(True)
        self.raw_text.setPlaceholderText("原始 OCR 文字")
        self.raw_text.setMaximumHeight(115)
        self.raw_text.setVisible(False)
        result_layout.addWidget(self.raw_text)
        self.raw_toggle = QPushButton(
            "查看原始 OCR 文本（仅用于排查）"
        )
        self.raw_toggle.setCheckable(True)
        self.raw_toggle.setObjectName("utilityButton")
        self.raw_toggle.toggled.connect(self.raw_text.setVisible)
        result_layout.addWidget(self.raw_toggle)

        action_row = QHBoxLayout()
        self.status_label = QLabel("")
        self.status_label.setObjectName("meta")
        self.status_label.setWordWrap(True)
        action_row.addWidget(self.status_label, 1)
        self.manual_button = QPushButton("装备识别错误，手动查找")
        self.manual_button.setObjectName("utilityButton")
        self.manual_button.clicked.connect(self.manualRequested.emit)
        action_row.addWidget(self.manual_button)
        self.apply_button = QPushButton("带入查价设置")
        self.apply_button.setObjectName("primaryButton")
        self.apply_button.setEnabled(False)
        self.apply_button.clicked.connect(self.apply_results)
        action_row.addWidget(self.apply_button)
        result_layout.addLayout(action_row)

        splitter.addWidget(self.result_panel)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)
        splitter.setSizes([390, 720])
        root.addWidget(splitter, 1)
        self.setStyleSheet("""
            QFrame#ocrIdentityCard {
                background: palette(alternate-base);
                border: 1px solid palette(mid);
                border-radius: 8px;
            }
            QLabel#ocrIdentityName {
                font-size: 19px;
                font-weight: 700;
                color: palette(text);
            }
            QLabel#ocrConfidence {
                color: #2f6d48;
                background: rgba(47, 109, 72, 28);
                border-radius: 8px;
                padding: 3px 8px;
            }
            QLabel#ocrFixedBlock {
                background: palette(alternate-base);
                border-radius: 7px;
                padding: 9px;
            }
            QLineEdit[ocrValue="true"] {
                background: palette(base);
                border: 1px solid palette(mid);
                border-radius: 5px;
                min-height: 28px;
                padding: 2px 7px;
            }
        """)

    def _image_bytes(self) -> bytes:
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        self._image.save(buffer, "PNG")
        return bytes(buffer.data())

    def set_image(self, image: QImage) -> None:
        if image.isNull():
            return
        self._image = QImage(image)
        self.preview.set_image(self._image)
        self.run_button.setEnabled(True)
        self.apply_button.setEnabled(False)
        self.status_label.setText("图片已载入，点击“开始识别”。")

    def paste_image(self) -> None:
        image, source = clipboard_image()
        if not image.isNull():
            self.set_image(image)
            self.status_label.setText(
                f"已从剪贴板读取截图（{source}），点击“开始识别”。"
            )
            return
        QMessageBox.information(
            self,
            "剪贴板中没有图片",
            "没有读取到截图。请确认截图工具已经把图片复制到剪贴板，"
            "而不是只保存成文件。",
        )

    def choose_image(self) -> None:
        filename, _selected = QFileDialog.getOpenFileName(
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

    def start_recognition(self) -> None:
        if self._image.isNull() or (
            self._worker is not None and self._worker.isRunning()
        ):
            return
        self.run_button.setEnabled(False)
        self.apply_button.setEnabled(False)
        self.status_label.setText("正在本地识别…")
        self._worker = OCRWorkspaceWorker(self._image_bytes())
        self._worker.completed.connect(self._recognized)
        self._worker.failed.connect(self._failed)
        self._worker.finished.connect(self._stopped)
        self._worker.start()

    def _stopped(self) -> None:
        self.run_button.setEnabled(not self._image.isNull())

    def _failed(self, details: str) -> None:
        QMessageBox.critical(self, "识别失败", details.splitlines()[-1])
        self.status_label.setText("识别失败，请重试。")

    def _recognized(self, analysis: OCRAnalysis) -> None:
        self._analysis = analysis
        identity = analysis.identity
        status = "需确认" if identity.unresolved else "已识别"
        candidate = (
            identity.candidates[0]
            if identity.candidates
            else None
        )
        self.identity_name.setText(
            candidate.name if candidate is not None else status
        )
        self.identity_confidence.setText(
            f"置信度 {candidate.score:.0%}"
            if candidate is not None else status
        )
        meta = [
            identity.category,
            identity.quality,
            f"底材：{identity.base_name}" if identity.base_name else "",
        ]
        self.identity_meta.setText(
            " · ".join(value for value in meta if value)
        )
        can_apply = bool(
            candidate is not None
            or analysis.editable
            or identity.category == "通货"
        )
        self.identity_label.setText(
            " · ".join(filter(None, (
                identity.subject,
                "可带入查价设置"
                if can_apply
                else "当前结果可查看和修改",
            )))
        )
        self.fixed_label.setText(
            "固定词条：\n" + (
                "\n".join("• " + value for value in analysis.fixed)
                if analysis.fixed else "未提供或未识别"
            )
        )
        self.editable_title.setText(
            analysis.editable_source or "可变词条"
        )
        self._fill_editable_fields(analysis.editable)
        self._fill_states(analysis.states)
        self.raw_text.setPlainText(analysis.ocr.text)
        warning = "\n".join(analysis.warnings[:4])
        self.status_label.setText(
            warning or "识别完成。灰色数字为识别值，可直接覆盖修改。"
        )
        self.apply_button.setEnabled(can_apply)

    def _fill_editable_fields(
        self,
        fields: tuple[EditableOCRField, ...],
    ) -> None:
        self._rows = []
        self.editable_table.setRowCount(len(fields))
        for row, definition in enumerate(fields):
            self.editable_table.setItem(
                row, 0, QTableWidgetItem(definition.label)
            )
            range_text = (
                f"{definition.minimum}–{definition.maximum}"
                if definition.minimum is not None
                and definition.maximum is not None
                else ""
            )
            self.editable_table.setItem(
                row, 1, QTableWidgetItem(range_text)
            )
            edit = QLineEdit()
            edit.setPlaceholderText(definition.recognized)
            edit.setProperty("ocr_value", definition.recognized)
            edit.setProperty("ocrValue", "true")
            edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.editable_table.setCellWidget(row, 2, edit)
            self._rows.append((definition, edit))

    def _fill_states(
        self,
        states: item_states.ItemStateExtraction | None,
    ) -> None:
        self._state_combos = {}
        fields = states.fields if states is not None else ()
        self.state_table.setRowCount(len(fields))
        for row, field in enumerate(fields):
            self.state_table.setItem(
                row, 0, QTableWidgetItem(field.label)
            )
            combo = QComboBox()
            values = (
                ("有形", "无形")
                if field.key == "form"
                else ("未打孔", "已打孔")
                if field.key == "drilled"
                else ("未镶嵌", "已镶嵌")
                if field.key == "inlaid"
                else (field.value,)
            )
            for value in values:
                combo.addItem(value, value)
            index = combo.findData(field.value)
            if index < 0 and field.value:
                combo.addItem(field.value, field.value)
                index = combo.count() - 1
            if index >= 0:
                combo.setCurrentIndex(index)
            self.state_table.setCellWidget(row, 1, combo)
            self._state_combos[field.key] = combo

    def apply_results(self) -> None:
        if self._analysis is None:
            return
        values = {}
        for definition, edit in self._rows:
            text = edit.text().strip() or edit.placeholderText().strip()
            if text:
                values[definition.key] = text
        state_values = {
            key: combo.currentData()
            for key, combo in self._state_combos.items()
            if combo.currentData() not in {None, ""}
        }
        self.applyRequested.emit({
            "identity": self._analysis.identity,
            "variables": self._analysis.variables,
            "affixes": self._analysis.affixes,
            "states": self._analysis.states,
            "base": self._analysis.base,
            "lines": tuple(
                line.text for line in self._analysis.ocr.lines
            ),
            "values": values,
            "state_values": state_values,
        })
