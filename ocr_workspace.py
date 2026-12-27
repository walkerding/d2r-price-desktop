"""Integrated screenshot recognition workspace for the price desktop."""
from __future__ import annotations

import re
from dataclasses import replace
from ocr_editor import DraftEditor, FormChoice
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
    importFailed = Signal(str)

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
        if mime.hasImage() or any(url.isLocalFile() for url in mime.urls()):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        mime = event.mimeData()
        for url in mime.urls():
            if not url.isLocalFile():
                continue
            path = Path(url.toLocalFile())
            if path.suffix.lower() not in ocr_text.SUPPORTED_SUFFIXES:
                continue
            image = QImage(str(path))
            if not image.isNull():
                self.imageDropped.emit(image)
                event.acceptProposedAction()
                return
        if mime.hasImage():
            image = mime.imageData()
            if isinstance(image, QPixmap):
                image = image.toImage()
            if isinstance(image, QImage) and not image.isNull():
                self.imageDropped.emit(image)
                event.acceptProposedAction()
                return
        event.ignore()
        self.importFailed.emit("图片导入失败，请检查文件是否损坏，或另存为 PNG、JPG 后重试。")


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
            if _norm_key(match.definition.label).lstrip("-") == key.lstrip("-")
        ),
        None,
    )


def _base_edit_value(field):
    # The extraction's "默认判断" remains diagnostic data, not confirmed input.
    if field.key == "form" and field.status != "已识别":
        return ""
    return field.value


def _analysis_fields(
    identity: item_identity.IdentityResult,
    variables: item_variables.VariableExtraction | None,
    affixes: item_affixes.AffixExtraction | None,
    base: base_info.BaseInfoExtraction | None,
) -> tuple[tuple[str, ...], tuple[EditableOCRField, ...], str]:
    def read(match):
        if match and match.status == "matched" and match.value is not None:
            return str(match.value)
        if match and match.status == "value_missing":
            raw = item_variables._number_candidates(match.line)
            if len(raw) == 1:
                return f"{raw[0]:g}"
        return ""

    candidate = identity.candidates[0] if identity.candidates else None
    if candidate is not None and candidate.category.startswith("暗金"):
        detail = core.item_detail(candidate.key)
        editable = []
        for row in detail["variable"]:
            match = _match_for_label(variables, row["text"])
            recognized = read(match)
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
        # Expose the recognized mutually-exclusive option for correction or
        # removal alongside ordinary variables (do not guess an unrecognized option).
        for match in getattr(variables, "matches", ()):
            choice = next((c for c in match.definition.choices if c.name == match.matched_text), None)
            if choice is not None:
                editable.append(EditableOCRField(
                    key=match.definition.key, label=choice.name,
                    minimum=choice.minimum, maximum=choice.maximum,
                    recognized=read(match),
                ))
        return tuple(detail["fixed"]), tuple(editable), "暗金变量"

    if candidate is not None and candidate.category == "套装":
        item = set_query.item_for(candidate.key)
        editable = []
        for row in item.get("variables") or ():
            match = _match_for_label(variables, row["label"])
            recognized = read(match)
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
                    recognized=_base_edit_value(field),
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
                metadata_only = (definition.key == "runeword_defense" and match is not None
                                 and item_variables.CANONICAL_METADATA_LINE.match(match.line))
                editable.append(EditableOCRField(
                    key=_norm_key(definition.label),
                    label=definition.label + (f"（标题提示 {read(match)}，请核对）" if metadata_only else ""),
                    minimum=definition.minimum,
                    maximum=definition.maximum,
                    recognized="" if metadata_only else read(match),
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
                    recognized=_base_edit_value(field),
                )
                for field in base.fields
                if field.key.removeprefix("base_skill:") not in {m.definition.key for m in affixes.matches}
                and field.key not in {"damage", "throw_damage", "durability"}
                and field.key != "task_sockets" and (field.value or field.key == "form")
            )
        return (), tuple(editable), "装备词条与底材信息"

    if base is not None:
        editable = tuple(
            EditableOCRField(
                key=field.key,
                label=field.label,
                minimum=None,
                maximum=None,
                recognized=_base_edit_value(field),
            )
            for field in base.fields
        )
        return base.fixed_lines, editable, "底材规范化信息"
    return (), (), ""


def analyze_image(source: bytes | str | Path) -> OCRAnalysis:
    result = ocr_text.recognize_image(source)
    return analyze_text(result)


def analyze_text(result, identity=None):
    lines = tuple(line.text for line in result.lines)
    identity = identity or item_identity.identify_lines(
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
    if states and states.item_key == "griffons-eye":
        fields = {f.key:f for f in states.fields}
        # Read labelled values directly even if the original-roll matcher rejected them.
        recovered = {}
        for line in lines[(identity.base_line or 0)+1:]:
            for key, pattern in ((core.griffon.RES,r"敌人(?:的)?闪电抗性"),(core.griffon.DMG,r"闪电技能伤害")):
                if re.search(pattern,line):
                    numbers = re.findall(r"(?<!\d)\d{2}(?!\d)",line)
                    if len(numbers)==1:
                        recovered.setdefault(key,set()).add(numbers[0])
        editable = tuple(replace(f,recognized=next(iter(recovered[f.key])))
                         if len(recovered.get(f.key,()))==1 else f for f in editable)
        over = any(f.key in core.griffon.FIELDS and f.recognized.isdigit()
                   and f.maximum < int(f.recognized) <= f.maximum+10 for f in editable)
        old = fields.get("inlaid")
        if not old or old.value == "待确认":
            fields["inlaid"] = item_states.ItemStateField("inlaid","镶嵌状态",
                "不限" if over else "未镶嵌","需人工确认")
        if over and fields.get("drilled") and fields["drilled"].status=="默认判断":
            fields.pop("drilled")
        states = replace(states,fields=tuple(fields.values()))
    if base:
        # Header facts describe the item, not searchable modifiers.
        fixed = list(fixed)
        for line in lines[(identity.base_line or 0) + 1:]:
            if re.match(r"^\s*(?:.*类\s*[-–—]\s*攻击速度|需要(?:力量|等级|敏捷)|(?:单手|双手|投掷)?伤害\s*(?:[:：]|\d)|耐久度|防御\s*[:：])", line):
                fixed.append(line)
        fixed = tuple(dict.fromkeys(fixed))
        positions = {m.definition.key:m.line_index for m in getattr(affixes,"matches",())}
        positions.update({f.key:f.line_index for f in base.fields if f.key not in positions})
        editable = tuple(sorted((f for f in editable if f.key not in {"damage","durability","throw_damage"}
                                 and (not affixes or (f.key != "task_sockets" and (f.key == "form" or f.recognized or f.key in positions and f.minimum is not None)))),
                                key=lambda f: (-1 if f.key=="form" else
                                               positions[f.key] if positions.get(f.key) is not None else 10000)))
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


class OCRWorkspace(QWidget, DraftEditor):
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
        self.preview.importFailed.connect(self._import_failed)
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
        self.editable_table = QTableWidget(0, 4)
        self.editable_table.setHorizontalHeaderLabels([
            "词条 / 字段",
            "范围",
            "当前值", "移除",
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
        self.editable_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.editable_table.setToolTip("双击随机词条名可替换，清空数值可取消条件")
        self.init_editor(result_layout)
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

    def _import_failed(self, message: str) -> None:
        if not self._image.isNull():
            message += " 已保留上一张图片。"
        self.status_label.setText(message)

    def set_image(self, image: QImage) -> bool:
        if image.isNull():
            self._import_failed("无法读取图片，请重新选择。")
            return False
        if self._worker and self._worker.isRunning():
            self.status_label.setText("正在识别上一张图片，请稍后再载入。")
            return False
        self._analysis = None
        self._original = None
        self._past.clear()
        self._future.clear()
        self._drafts.clear()
        self._rows.clear()
        self._state_combos.clear()
        self.editable_table.setRowCount(0)
        self.state_table.setRowCount(0)
        for label in (self.identity_name, self.identity_meta, self.identity_confidence, self.fixed_label, self.raw_text):
            label.clear()
        self._image = QImage(image)
        self.preview.set_image(self._image)
        self.run_button.setEnabled(True)
        self.apply_button.setEnabled(False)
        self.status_label.setText("图片已载入，点击“开始识别”。")
        return True

    def paste_image(self) -> None:
        image, source = clipboard_image()
        if not image.isNull():
            if not self.set_image(image):
                return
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
                self._import_failed("图片无法打开，请检查文件是否损坏或格式是否受支持。")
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
        self._original = analysis
        self._past.clear()
        self._future.clear()
        self._drafts.clear()
        self._render(analysis)

    def _render(self, analysis):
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
        self.fixed_label.setVisible(bool(analysis.fixed))
        self.fixed_label.setText(
            ("基础信息\n" if analysis.base else "固定词条\n") + (
                "\n".join("• " + value for value in analysis.fixed)
                if analysis.fixed else "未提供或未识别"
            )
        )
        self.editable_title.setText(
            analysis.editable_source or "可变词条"
        )
        self._fill_states(analysis.states)
        self._fill_editable_fields(analysis.editable)
        self.state_table.setVisible(bool(self._state_combos))
        self.state_title.setVisible(bool(self._state_combos))
        self.raw_text.setPlainText(analysis.ocr.text)
        warning = "\n".join(analysis.warnings[:4])
        self.status_label.setText(
            warning or "识别完成。双击随机词条名可替换，清空数值可取消条件。"
        )
        self.apply_button.setEnabled(can_apply)
        self.quality.setVisible(not identity.candidates and identity.category != "通货" and identity.base_name not in {"超大护身符", "小型护身符", "大型护身符"})
        self.quality.setCurrentIndex(self.quality.findText("白装底材" if identity.category == "白装底材" else identity.quality))
        self.add_btn.setEnabled(bool(analysis.affixes or analysis.editable_source))
        self._last = self.snapshot()
        for _, edit in self._rows:
            edit.textChanged.connect(self.field_changed)
        for combo in self._state_combos.values():
            combo.activated.connect(self.field_changed)

    def _fill_editable_fields(
        self,
        fields: tuple[EditableOCRField, ...],
    ) -> None:
        self._rows = []
        self.editable_table.setRowCount(0)
        self.editable_table.setRowCount(len(fields))
        for row, definition in enumerate(fields):
            self.editable_table.setItem(
                row, 0, QTableWidgetItem(("基础 · " if definition.key in {"defense", "form"} else "") + definition.label)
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
            if definition.key == "form":
                form = FormChoice(definition.recognized)
                self.editable_table.setCellWidget(row, 2, form)
                self._rows.append((definition, form))
                continue
            edit = QLineEdit()
            text = re.sub(r"^[+＋](?=\d)", "", definition.recognized)
            edit.setText(text)
            if definition.key in {"amplify_damage", "knockback"}:
                edit.setText("有")
                edit.setReadOnly(True)
                self.editable_table.item(row,1).setText("固定效果")
            elif definition.minimum is not None:
                def indicate(text, field=definition, box=edit, index=row):
                    low, high = self.field_limits(field)
                    self.editable_table.item(index,1).setText(f"{low}–{high}")
                    bad = bool(text) and not all(
                        re.fullmatch(r"[+-]?\d+(?:\.\d+)?", part)
                        and low <= float(part) <= high
                        for part in re.split("[–~]", text))
                    box.setStyleSheet("border: 1px solid #cc8128;" if bad else "")
                    box.setToolTip("超范围或格式异常，请核对原图" if bad else "")
                edit.textChanged.connect(indicate)
                indicate(text)
                if definition.key in core.griffon.FIELDS and "inlaid" in self._state_combos:
                    self._state_combos["inlaid"].currentIndexChanged.connect(
                        lambda _, fn=indicate, box=edit:fn(box.text()))
            edit.setPlaceholderText(edit.text())
            edit.textChanged.connect(lambda _, e=edit: e.setPlaceholderText(""))
            remove = QPushButton("×")
            remove.setToolTip("移除此条件")
            remove.clicked.connect(lambda _, n=row: self.remove_field(n))
            self.editable_table.setCellWidget(row, 3, remove)
            edit.setProperty("ocr_value", edit.text())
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
        self.state_table.setRowCount(0)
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
            if field.key == "inlaid" and states.item_key == "griffons-eye":
                values = (*values, "不限")
            else:
                combo.addItem("不限", "")
            for value in values:
                combo.addItem(value, value)
            if field.key in {"form", "drilled", "inlaid"} and field.status != "已识别":
                # A diagnostic default/uncertain state is not a filter until
                # the user explicitly chooses it in the OCR correction UI.
                index = combo.findData("")
                if index < 0:
                    index = combo.findData("不限")
                combo.setToolTip(f"原识别提示：{field.value or '未找到'}（{field.status}），请确认后选择。")
            else:
                index = combo.findData(field.value)
                if index < 0 and field.value:
                    combo.addItem(field.value, field.value)
                    index = combo.count() - 1
            if index >= 0:
                combo.setCurrentIndex(index)
            self.state_table.setCellWidget(row, 1, combo)
            self._state_combos[field.key] = combo

    def apply_results(self) -> None:
        if self._analysis is None or (self._worker and self._worker.isRunning()):
            return
        values = self.confirmed_values()
        if values is None:
            return
        affixes = self._analysis.affixes
        if affixes:
            affixes = replace(affixes, matches=tuple(
                replace(m, value=True, value_text="有", status="matched")
                if m.definition.key in {"amplify_damage", "knockback"} else
                replace(m, value=None, value_text="", status="pending")
                if m.definition.key in self.pending_fields else
                replace(m, value=float(values[m.definition.key].split("–")[0].split("~")[0]),
                        value_text=values[m.definition.key], status="matched")
                for m in affixes.matches if m.definition.key in self.pending_fields or m.definition.key in values
                and re.fullmatch(r"[+-]?\d+(?:\.\d+)?(?:[–~]\d+(?:\.\d+)?)?", values[m.definition.key])))
        state_values = {
            key: combo.currentData()
            for key, combo in self._state_combos.items()
            if combo.currentData() is not None
        }
        self.applyRequested.emit({
            "identity": self._analysis.identity,
            "variables": self._analysis.variables,
            "affixes": affixes,
            "confirmed": True,
            "states": self._analysis.states,
            "base": self._analysis.base,
            "lines": tuple(
                line.text for line in self._analysis.ocr.lines
            ),
            "values": values,
            "state_values": state_values,
        })
