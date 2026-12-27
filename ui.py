# -*- coding: utf-8 -*-
"""PySide6 desktop interface for the D2R price prototype."""
from __future__ import annotations

import affix_rules as rules

import sys
import query_report
import result_format
import result_criteria
import result_view
import item_capabilities as caps
import white_form_layout as white_forms
import quality_form_layout as quality_forms
import white_specific_skills as specific
import white_base_attributes
from skill_picker import GroupedSkillCombo
from skill_ui_groups import group_for
import window_layout
from query_task import QueryController, QueryTask
import re
import os
import traceback
import urllib.request
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QProcess, QSize, Qt, QThread, QTimer, Signal, QUrl
from PySide6.QtGui import (
    QBrush,
    QColor,
    QDesktopServices,
    QFont,
    QFontDatabase,
    QIcon,
    QIntValidator,
    QPalette,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QInputDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QTreeWidgetItemIterator,
    QVBoxLayout,
    QWidget,
)

import core
import app_paths
import barbarian_helm_query
import blue_accessory_query
import blue_armor_query
import blue_helmet_query
import blue_weapon_query
import blue_jewel_query
import body_armor_query
import body_armor_runeword_query
import base_info
import bow_query
import character_body_armor_query
import class_offhand_query
import claw_query
import currency_query
import crafted_query
import crafted_rules
import dagger_query
import druid_helm_query
import grand_charm_query
import helmet_base_logic
import helmet_query
import helmet_runeword_query
import offhand_shield_query
import polearm_query
import rare_jewel_query
import selected_weapon_query
import scepter_query
import set_query
import shield_runeword_query
import small_charm_query
import small_scepter_query
import wand_query
import yellow_accessory_query
import white_weapon_bases
import white_reference_query
import weapon_runeword_query
import ocr_query_apply


WEAPON_KIND_ORDER = (
    "斧", "剑", "钉头锤", "弓", "十字弓", "匕首", "长柄武器",
    "标枪", "权杖", "法杖", "爪子", "手杖", "长矛", "投掷武器", "法球",
)
HELMET_KIND_ORDER = (
    "通用头盔", "野蛮人专属", "德鲁伊专属",
)
HELMET_KIND_BY_SLOT = {
    "头盔": "通用头盔",
    "头盔（野蛮人专用）": "野蛮人专属",
    "头盔（德鲁伊专用）": "德鲁伊专属",
}
OFFHAND_KIND_ORDER = (
    "通用盾牌", "死灵专属", "术士专属", "圣骑士专属",
)
OFFHAND_KIND_BY_SLOT = {
    "副手（盾牌）": "通用盾牌",
    "副手（死灵专用）": "死灵专属",
    "副手（术士专用）": "术士专属",
    "副手（圣骑士专用）": "圣骑士专属",
}
VALUE_TIER_ORDER = ("high", "common", "valuable", "other")
VALUE_TIER_LABELS = {
    "high": "高价值",
    "common": "常用/日用",
    "valuable": "有价值",
    "other": "其他/无价值",
}
VALUE_TIER_COLORS = {
    "high": "#f3dfb5",
    "common": "#dceaf7",
    "valuable": "#e4efdc",
    "other": "#e8e5df",
}


def _condition_remove_button() -> QPushButton:
    button = QPushButton("×")
    button.setObjectName("conditionRemoveButton")
    button.setFixedSize(28, 28)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setToolTip("删除此词条")
    button.setAccessibleName("删除此词条")
    return button


class StartupSessionCheckWorker(QThread):
    completed = Signal(bool)

    def __init__(self, cookie_header: str) -> None:
        super().__init__()
        self.cookie_header = cookie_header

    def run(self) -> None:
        def opener(request, timeout):
            if self.cookie_header:
                request.add_unredirected_header("Cookie", self.cookie_header)
            return urllib.request.urlopen(request, timeout=timeout)

        try:
            fetcher = core.Fetcher(
                min_interval=0,
                timeout=10,
                retries=0,
                ttl=0,
                opener=opener,
            )
            result = fetcher.fetch(
                "https://www.dd373.com/s-rj8jp0.html"
            )
            self.completed.emit(
                not core.Fetcher._looks_like_waf(result.html)
            )
        except Exception:
            # A network outage is not an authentication failure.
            self.completed.emit(True)


class SkillConditionEditor(QWidget):
    """Reusable 1-3 rows of skill-plus-minimum-level filters."""

    changed = Signal()

    def __init__(
        self,
        skills: tuple[str, ...],
        *,
        limit: int = 3,
        explicit_add: bool = False,
        skill_groups: tuple[tuple[str, tuple[str, ...]], ...] = (),
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.explicit_add = True
        explicit_add = True
        self.skills = tuple(skills)
        self.skill_groups = tuple(skill_groups)
        self._group_skills = {
            group: tuple(group_skills)
            for group, group_skills in self.skill_groups
        }
        grouped_skills = {
            skill
            for group_skills in self._group_skills.values()
            for skill in group_skills
        }
        if self.skill_groups and grouped_skills != set(self.skills):
            raise ValueError("技能分组必须覆盖完整技能列表")
        self.limit = limit
        self.rows: list[dict] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        selectors = QHBoxLayout()
        selectors.setContentsMargins(0, 0, 0, 0)
        selectors.setSpacing(8)
        self.group_combo: QComboBox | None = None
        if self.skill_groups:
            group_box = QVBoxLayout()
            group_box.setContentsMargins(0, 0, 0, 0)
            group_box.addWidget(QLabel("技能系"))
            self.group_combo = QComboBox()
            self.group_combo.addItem("选择技能系…", "")
            for group, _group_skills in self.skill_groups:
                self.group_combo.addItem(group, group)
            group_box.addWidget(self.group_combo)
            selectors.addLayout(group_box)

        skill_box = QVBoxLayout()
        skill_box.setContentsMargins(0, 0, 0, 0)
        skill_box.addWidget(QLabel("具体技能"))
        self.combo = QComboBox()
        skill_box.addWidget(self.combo)
        selectors.addLayout(skill_box)
        if explicit_add:
            self.add_button = QPushButton("添加技能")
            selectors.addWidget(self.add_button, 0, Qt.AlignmentFlag.AlignBottom)
            self.add_button.clicked.connect(self._add_from_combo)
            self.combo.currentIndexChanged.connect(self._sync_button)
        selectors.addStretch(1)
        layout.addLayout(selectors)

        self.rows_layout = QVBoxLayout()
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(5)
        layout.addLayout(self.rows_layout)

        self._refresh_combo()
        if self.group_combo is not None:
            self.group_combo.currentIndexChanged.connect(
                self._refresh_skill_combo
            )
        if not explicit_add:
            self.combo.activated.connect(self._add_from_combo)

    def _sync_button(self, *_):
        self.add_button.setEnabled(bool(self.combo.currentData()) and len(self.rows)<self.limit)

    def _refresh_combo(self) -> None:
        full = len(self.rows) >= self.limit
        if self.group_combo is not None:
            self.group_combo.setEnabled(not full)
        self._refresh_skill_combo()
        if self.explicit_add:
            self._sync_button()

    def _refresh_skill_combo(self, _index: int = -1) -> None:
        selected = {row["skill"] for row in self.rows}
        self.combo.blockSignals(True)
        self.combo.clear()
        if len(self.rows) >= self.limit:
            self.combo.addItem(f"已达到 {self.limit} 条上限")
            self.combo.setEnabled(False)
        else:
            group = (
                self.group_combo.currentData()
                if self.group_combo is not None
                else ""
            )
            if self.group_combo is not None and not group:
                self.combo.addItem("请先选择技能系…", "")
                self.combo.setEnabled(False)
                self.combo.blockSignals(False)
                self._sync_button()
                return
            available = (
                self._group_skills.get(group, ())
                if self.group_combo is not None
                else self.skills
            )
            self.combo.addItem("选择具体技能…", "")
            for skill in available:
                if skill not in selected:
                    self.combo.addItem(skill, skill)
            self.combo.setCurrentIndex(0)
            self.combo.setEnabled(True)
        self.combo.blockSignals(False)
        self._sync_button()

    def _add_from_combo(self, _index: int) -> None:
        skill = self.combo.currentData() or ""
        if skill:
            self.add_skill(skill)

    def add_skill(self, skill: str, level: int = 3) -> bool:
        if skill not in self.skills:
            raise ValueError(f"未知技能：{skill}")
        if len(self.rows) >= self.limit:
            return False
        if any(row["skill"] == skill for row in self.rows):
            return False

        container = QFrame()
        row_layout = QHBoxLayout(container)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(6)

        remove_button = _condition_remove_button()
        row_layout.addWidget(remove_button)

        level_edit = QLineEdit(str(level))
        level_edit.setFixedWidth(48)
        level_edit.setValidator(QIntValidator(1, 3, level_edit))
        level_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if self.explicit_add:
            row_layout.addWidget(QLabel("+"))
        row_layout.addWidget(level_edit)

        skill_label = QLabel(skill)
        skill_label.setObjectName("skillConditionName")
        row_layout.addWidget(skill_label)
        row_layout.addStretch(1)

        row = {
            "skill": skill,
            "container": container,
            "level_edit": level_edit,
            "remove_button": remove_button,
        }
        self.rows.append(row)
        self.rows_layout.addWidget(container)
        remove_button.clicked.connect(
            lambda _checked=False, target=row: self._remove_row(target)
        )
        self._refresh_combo()
        self.changed.emit()
        return True

    def _remove_row(self, row: dict) -> None:
        if row not in self.rows:
            return
        self.rows.remove(row)
        row["container"].deleteLater()
        self._refresh_combo()
        self.changed.emit()

    def conditions(self) -> tuple[tuple[str, int], ...]:
        result = []
        for row in self.rows:
            text = row["level_edit"].text().strip()
            if not text:
                raise ValueError(f"{row['skill']}等级不能为空。")
            level = int(text)
            if not 1 <= level <= 3:
                raise ValueError(f"{row['skill']}等级必须在1–3之间。")
            result.append((row["skill"], level))
        return tuple(result)

    def clear_conditions(self) -> None:
        for row in self.rows:
            row["container"].deleteLater()
        self.rows.clear()
        self._refresh_combo()
        self.changed.emit()


def _verification_log(message: str) -> None:
    runtime = core.LOCAL_RUNTIME
    runtime.mkdir(parents=True, exist_ok=True)
    with (runtime / "verification.log").open("a", encoding="utf-8") as handle:
        handle.write(message.rstrip() + "\n")


def _append_runtime_log(filename: str, message: str) -> Path:
    runtime = core.LOCAL_RUNTIME
    runtime.mkdir(parents=True, exist_ok=True)
    path = runtime / filename
    stamp = datetime.now().isoformat(timespec="seconds")
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"\n[{stamp}]\n{message.rstrip()}\n")
    return path


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(app_paths.APP_DISPLAY_NAME)
        self.resize(1420, 900)
        self.setMinimumSize(900, 560)

        self.current_slug = ""
        self._nav_payload = None
        self.source_mode = "live"
        self.current_detail: dict | None = None
        self.current_result: dict | None = None
        self.current_mode = "equipment"
        self.selected_weapon_kind = "斧"
        self.current_set_key = ""
        self.current_runeword_key = ""
        self.current_helmet_runeword_key = ""
        self.current_body_runeword_key = ""
        self.current_weapon_runeword_key = ""
        self.current_currency_key = ""
        self.ocr_workspace = None
        self._ocr_previous_widget: QWidget | None = None
        self._ocr_previous_heading = None
        self.current_blue_accessory_slot = "ring"
        self.current_blue_armor_family = "body"
        self.current_blue_helmet_family = "circlet"
        self.current_blue_weapon_category = "法球"
        self.current_yellow_accessory_slot = "ring"
        self.current_yellow_weapon_category = ""
        self.current_crafted_mode = False
        self._yellow_background_pending = False
        self._yellow_partial_result: dict | None = None
        self._report_result = self._report_settings = None
        self.current_small_charm = False
        self.quality_filter = ""
        self.quality_buttons: list[QPushButton] = []
        self.worker: QueryTask | None = None
        self._query_epoch = 0
        self._pending_query = None
        self.queries = QueryController(self)
        self.queries.progress.connect(lambda *args: self._dispatch_query_callback(self._query_progress, *args))
        self.queries.completed.connect(lambda *args: self._dispatch_query_callback(self._query_finished, *args))
        self.queries.cancelled.connect(lambda *args: self._dispatch_query_callback(self._query_cancelled, *args))
        self.queries.failed.connect(lambda *args: self._dispatch_query_callback(self._query_failed, *args))
        self.queries.stopped.connect(self._worker_stopped)
        self.queries.notice.connect(lambda *args: self._dispatch_query_callback(self._yellow_accessory_fetch_notice, *args))
        self.queries.partial.connect(lambda *args: self._dispatch_query_callback(self._yellow_accessory_query_partial, *args))
        self._close_after_query = False
        self._waiting_buttons = set()
        self._query_buttons = []
        self.startup_check_worker: StartupSessionCheckWorker | None = None
        self.verification_process: QProcess | None = None
        self.variable_inputs: dict[str, tuple[QLineEdit, QLineEdit]] = {}
        self.mutex_combos: list[QComboBox] = []
        self.mutex_value_inputs: dict[
            int, tuple[QWidget, QLineEdit, QLineEdit]
        ] = {}
        self.state_combos: dict[str, QComboBox] = {}
        self._cookie_header = core.load_cookie_header(
            core.LOCAL_RUNTIME,
            filename="dd373-cookies-normal.txt",
            session_filename="dd373-session-normal.json",
        )

        self._build_ui()
        self.reference_page = QWidget()
        reference_layout = QVBoxLayout(self.reference_page)
        reference_note = QLabel("仅参考 · 此目录项暂不提供查价。请选择其他有效底材或装备重新查价。")
        reference_note.setWordWrap(True)
        reference_layout.addWidget(reference_note)
        reference_layout.addStretch(1)
        self.content_stack.addWidget(self.reference_page)
        self.white_reference_page = QWidget()
        simple_layout = QVBoxLayout(self.white_reference_page)
        simple_layout.setContentsMargins(0, 0, 0, 0)
        simple_layout.setSpacing(8)
        note = QLabel("此入口只按所选白色底材的本名及已收录翻译名/别名查找挂单，不增加词条范围或估价。")
        note.setWordWrap(True)
        simple_layout.addWidget(note)
        self.white_reference_terms = QLabel()
        self.white_reference_terms.setWordWrap(True)
        self.white_reference_terms.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        simple_layout.addWidget(self.white_reference_terms)
        simple_layout.addStretch(1)
        simple_actions = QHBoxLayout()
        self.white_reference_query_button = self._new_query_button()
        self.white_reference_query_button.setObjectName("primaryButton")
        self.white_reference_query_button.setMinimumWidth(104)
        self.white_reference_query_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.white_reference_query_button.clicked.connect(self.start_white_reference_query)
        self.white_reference_cancel_button = QPushButton("取消")
        self.white_reference_cancel_button.setObjectName("cancelButton")
        self.white_reference_cancel_button.setMinimumWidth(64)
        self.white_reference_cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.white_reference_cancel_button.setEnabled(False)
        self.white_reference_cancel_button.clicked.connect(self.cancel_query)
        self.white_reference_progress_label = QLabel("")
        self.white_reference_progress_label.setObjectName("status")
        self.white_reference_progress_label.setWordWrap(True)
        simple_actions.addWidget(self.white_reference_query_button)
        simple_actions.addWidget(self.white_reference_cancel_button)
        simple_actions.addWidget(self.white_reference_progress_label,1)
        simple_layout.addLayout(simple_actions)
        self.content_stack.addWidget(self.white_reference_page)
        self.white_reference_code = ""
        self.content_stack.currentChanged.connect(lambda _: self.open_listing_button.setVisible(self.content_stack.currentWidget() is not self.reference_page))
        static_widgets = []
        for value in vars(self).values():
            for widget in value if isinstance(value, (list,tuple)) else (value,):
                if isinstance(widget,(QLineEdit,QCheckBox,QComboBox)):
                    static_widgets.append(widget)
        self._static_editor_defaults = {
            page: [(widget, widget.text() if isinstance(widget,QLineEdit) else
                    widget.isChecked() if isinstance(widget,QCheckBox) else widget.currentData())
                   for widget in dict.fromkeys(static_widgets) if page.isAncestorOf(widget)]
            for page in self.editor_scrolls
        }
        self._install_capability_controls()
        white_forms.install(self)
        quality_forms.install(self)
        self._populate_realms()
        self.realm_combo.currentIndexChanged.connect(self._realm_changed)
        self._populate_tree()
        QTimer.singleShot(0, self.tree.scrollToTop)
        if os.environ.get("D2R_PRICE_DISABLE_STARTUP_VERIFY") != "1":
            QTimer.singleShot(300, self._check_startup_session)

    # ------------------------------------------------------------------ layout

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("appRoot")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(8)

        header_frame = QFrame()
        header_frame.setObjectName("topBar")
        header = QHBoxLayout(header_frame)
        header.setContentsMargins(14, 9, 14, 9)
        header.setSpacing(8)
        title = QLabel("D2R 国服查价器")
        title.setObjectName("appTitle")
        header.addWidget(title)
        subtitle = QLabel("通货 · 装备 · 底材 · 品质与词条联合查询")
        subtitle.setObjectName("subtitle")
        header.addWidget(subtitle)
        self.header_subtitle = subtitle
        header.addStretch(1)

        self.ocr_button = QPushButton("截图识别")
        self.ocr_button.setObjectName("utilityButton")
        self.ocr_button.setToolTip("识别 D2R 装备提示框并回填当前物品")
        self.ocr_button.clicked.connect(self.open_ocr_tester)
        header.addWidget(self.ocr_button)

        self.realm_combo = QComboBox()
        self.realm_combo.setMinimumWidth(175)
        realm_label = QLabel("区服")
        realm_label.setObjectName("fieldLabel")
        header.addWidget(realm_label)
        header.addWidget(self.realm_combo)

        outer.addWidget(header_frame)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(8)
        self.main_splitter = splitter
        outer.addWidget(splitter, 1)

        left = QWidget()
        left.setObjectName("sidePanel")
        left.setMinimumWidth(250)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(10, 10, 10, 10)
        left_layout.setSpacing(8)
        sidebar_title_row = QHBoxLayout()
        sidebar_title = QLabel("物品导航")
        sidebar_title.setObjectName("panelTitle")
        sidebar_title_row.addWidget(sidebar_title)
        sidebar_title_row.addStretch(1)
        sidebar_hint = QLabel("搜索、层级与品质筛选")
        sidebar_hint.setObjectName("meta")
        sidebar_title_row.addWidget(sidebar_hint)
        self.sidebar_hint = sidebar_hint
        self.sidebar_panel = left
        left.installEventFilter(self)
        left_layout.addLayout(sidebar_title_row)
        search_row = QHBoxLayout()
        search_row.setSpacing(6)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("搜索装备、别名或检索词")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._populate_tree)
        search_row.addWidget(self.search_edit, 1)
        self.expand_button = QPushButton("收起全部")
        self.expand_button.setMaximumWidth(92)
        self.expand_button.setObjectName("utilityButton")
        self.expand_button.clicked.connect(self.collapse_or_expand_tree)
        search_row.addWidget(self.expand_button)
        left_layout.addLayout(search_row)

        quality_row = QHBoxLayout()
        quality_row.setSpacing(5)
        quality_label = QLabel("品质")
        quality_label.setObjectName("meta")
        quality_row.addWidget(quality_label)
        for label, value in (
            ("全部", ""),
            ("普通", "普通"),
            ("扩展", "扩展"),
            ("精华", "精华"),
        ):
            button = QPushButton(label)
            button.setObjectName("qualityChip")
            button.setCheckable(True)
            button.setChecked(value == "")
            button.clicked.connect(
                lambda _checked=False, selected=value: self.set_quality_filter(selected)
            )
            quality_row.addWidget(button)
            self.quality_buttons.append(button)
        quality_row.addStretch(1)
        left_layout.addLayout(quality_row)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["分类 / 物品", "底材"])
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.header().setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.Stretch,
        )
        self.tree.header().setSectionResizeMode(
            1,
            QHeaderView.ResizeMode.Fixed,
        )
        self.tree.header().setStretchLastSection(False)
        self.tree.setColumnWidth(1, 86)
        self.tree.itemSelectionChanged.connect(self._on_tree_selection)
        self.tree.itemClicked.connect(self._on_tree_item_clicked)
        left_layout.addWidget(self.tree, 1)
        splitter.addWidget(left)

        right = QWidget()
        right.setObjectName("contentPanel")
        right.setMinimumWidth(460)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([310, 1090])
        splitter.handle(1).setToolTip("拖动分隔线调整导航和内容宽度")

        detail_header = QFrame()
        detail_header.setObjectName("detailHeader")
        detail_header_layout = QVBoxLayout(detail_header)
        detail_header_layout.setContentsMargins(14, 9, 14, 9)
        detail_header_layout.setSpacing(3)
        self.detail_title = QLabel("请选择一件物品")
        self.detail_title.setObjectName("detailTitle")
        self.detail_title.setWordWrap(True)
        detail_header_layout.addWidget(self.detail_title)

        self.detail_meta = QLabel("")
        self.detail_meta.setObjectName("meta")
        self.detail_meta.setWordWrap(True)
        detail_header_layout.addWidget(self.detail_meta)
        right_layout.addWidget(detail_header)

        self.content_stack = QStackedWidget()
        right_layout.addWidget(self.content_stack, 1)
        self.detail_page = QWidget()
        detail_page_layout = QVBoxLayout(self.detail_page)
        detail_page_layout.setContentsMargins(0, 0, 0, 0)
        detail_page_layout.setSpacing(8)
        self.detail_fields = QWidget()
        self.detail_layout = QVBoxLayout(self.detail_fields)
        self.detail_layout.setContentsMargins(0, 0, 4, 0)
        self.detail_layout.setSpacing(7)
        detail_page_layout.addWidget(self.detail_fields, 1)

        action_row = QHBoxLayout()
        self.query_button = self._new_query_button()
        self.query_button.setObjectName("primaryButton")
        self.query_button.clicked.connect(self.start_query)
        action_row.addWidget(self.query_button)

        self.cancel_button = QPushButton("取消")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_query)
        action_row.addWidget(self.cancel_button)

        self.progress_label = QLabel("")
        self.progress_label.setObjectName("status")
        action_row.addWidget(self.progress_label, 1)
        detail_page_layout.addLayout(action_row)
        self.content_stack.addWidget(self.detail_page)

        self.helmet_page = QWidget()
        helmet_page_layout = QVBoxLayout(self.helmet_page)
        helmet_page_layout.setContentsMargins(0, 0, 0, 0)
        helmet_page_layout.setSpacing(10)

        helmet_form, helmet_form_layout = self._new_block("variableBlock")
        helmet_intro = QLabel(
            "查询精华通用头盔底材。防御和底材 ED 分别填写最小值和最大值，"
            "定值查询时两框填写相同数字；底材可以指定，也可以跨底材查询。"
        )
        helmet_intro.setWordWrap(True)
        helmet_form_layout.addWidget(helmet_intro)

        defense_row = QHBoxLayout()
        defense_row.addWidget(QLabel("防御"))
        self.helmet_defense_min_edit = QLineEdit()
        self.helmet_defense_min_edit.setPlaceholderText("最小值")
        self.helmet_defense_min_edit.setValidator(
            QIntValidator(0, 9999, self.helmet_defense_min_edit)
        )
        defense_row.addWidget(self.helmet_defense_min_edit, 1)
        defense_row.addWidget(QLabel("–"))
        self.helmet_defense_max_edit = QLineEdit()
        self.helmet_defense_max_edit.setPlaceholderText("最大值")
        self.helmet_defense_max_edit.setValidator(
            QIntValidator(0, 9999, self.helmet_defense_max_edit)
        )
        defense_row.addWidget(self.helmet_defense_max_edit, 1)
        self.helmet_bounds_label = QLabel("")
        self.helmet_bounds_label.setObjectName("meta")
        defense_row.addWidget(self.helmet_bounds_label, 1)
        helmet_form_layout.addLayout(defense_row)

        helmet_ed_row = QHBoxLayout()
        helmet_ed_row.addWidget(QLabel("底材 ED"))
        self.helmet_ed_min_edit = QLineEdit()
        self.helmet_ed_min_edit.setValidator(
            QIntValidator(0, 15, self.helmet_ed_min_edit)
        )
        helmet_ed_row.addWidget(self.helmet_ed_min_edit, 1)
        helmet_ed_row.addWidget(QLabel("–"))
        self.helmet_ed_max_edit = QLineEdit()
        self.helmet_ed_max_edit.setValidator(
            QIntValidator(0, 15, self.helmet_ed_max_edit)
        )
        helmet_ed_row.addWidget(self.helmet_ed_max_edit, 1)
        self._set_defense_placeholders(
            self.helmet_ed_min_edit,
            self.helmet_ed_max_edit,
            0,
            15,
        )
        helmet_ed_row.addStretch(2)
        helmet_form_layout.addLayout(helmet_ed_row)

        base_row = QHBoxLayout()
        base_row.addWidget(QLabel("底材"))
        self.helmet_base_combo = QComboBox()
        self.helmet_base_combo.addItem("不限（全部精华通用头盔）", "")
        for base in helmet_base_logic.load_bases():
            self.helmet_base_combo.addItem(
                f"{base['name']}（力量 {base['required_strength']}）",
                base["code"],
            )
        base_row.addWidget(self.helmet_base_combo, 2)
        helmet_form_layout.addLayout(base_row)

        form_row = QHBoxLayout()
        form_row.addWidget(QLabel("形态"))
        self.helmet_form_combo = QComboBox()
        self.helmet_form_combo.addItem("无形（佣兵）", "无形")
        self.helmet_form_combo.addItem("有形（角色）", "有形")
        form_row.addWidget(self.helmet_form_combo, 2)
        helmet_form_layout.addLayout(form_row)
        helmet_page_layout.addWidget(helmet_form)

        helmet_note, helmet_note_layout = self._new_block("stateBlock")
        note = QLabel(
            "仅统计最大孔数至少 3 孔的精华通用头盔。"
            "普通、扩展、职业专属和已完成符文之语不会进入结果。"
        )
        note.setWordWrap(True)
        helmet_note_layout.addWidget(note)
        helmet_page_layout.addWidget(helmet_note)
        helmet_page_layout.addStretch(1)

        helmet_action_row = QHBoxLayout()
        self.helmet_query_button = self._new_query_button()
        self.helmet_query_button.setObjectName("primaryButton")
        self.helmet_query_button.clicked.connect(self.start_helmet_query)
        helmet_action_row.addWidget(self.helmet_query_button)
        self.helmet_cancel_button = QPushButton("取消")
        self.helmet_cancel_button.setEnabled(False)
        self.helmet_cancel_button.clicked.connect(self.cancel_query)
        helmet_action_row.addWidget(self.helmet_cancel_button)
        self.helmet_progress_label = QLabel("")
        self.helmet_progress_label.setObjectName("status")
        helmet_action_row.addWidget(self.helmet_progress_label, 1)
        helmet_page_layout.addLayout(helmet_action_row)

        self.helmet_base_combo.currentIndexChanged.connect(
            self._refresh_helmet_bounds
        )
        self.helmet_form_combo.currentIndexChanged.connect(
            self._refresh_helmet_bounds
        )
        self._refresh_helmet_bounds()
        self.content_stack.addWidget(self.helmet_page)

        self.barbarian_helmet_page = QWidget()
        barbarian_layout = QVBoxLayout(self.barbarian_helmet_page)
        barbarian_layout.setContentsMargins(0, 0, 0, 0)
        barbarian_layout.setSpacing(10)

        barbarian_form, barbarian_form_layout = self._new_block("mutexBlock")
        barbarian_intro = QLabel(
            "查询野蛮人专属头盔底材，可按技能筛选。"
            "默认要求基础+3 BO，可取消。当前为无孔或天然3孔；"
            "支持防御、ED、DUR区间筛选。"
        )
        barbarian_intro.setWordWrap(True)
        barbarian_form_layout.addWidget(barbarian_intro)

        socket_row = QHBoxLayout()
        socket_row.addWidget(QLabel("孔状态"))
        self.barbarian_socket_combo = QComboBox()
        self.barbarian_socket_combo.addItem(
            "不限（天然3孔或无孔/任务3孔）",
            "不限",
        )
        self.barbarian_socket_combo.addItem("天然3孔", "天然3孔")
        self.barbarian_socket_combo.addItem(
            "无孔/任务3孔",
            "无孔/任务3孔",
        )
        socket_row.addWidget(self.barbarian_socket_combo, 2)
        barbarian_form_layout.addLayout(socket_row)

        bonus_row = QHBoxLayout()
        # Legacy BC/FI checkboxes retained hidden for older code paths.
        self.barbarian_bc_check = QCheckBox("BC（战斗指挥）")
        self.barbarian_fi_check = QCheckBox("FI（寻找物品/寻物）")
        bonus_row.addWidget(self.barbarian_bc_check)
        bonus_row.addWidget(self.barbarian_fi_check)
        bonus_row.addWidget(QLabel("形态"))
        self.barbarian_form_combo = QComboBox()
        self.barbarian_form_combo.addItem("不限", "不限")
        self.barbarian_form_combo.addItem("有形", "有形")
        self.barbarian_form_combo.addItem("无形", "无形")
        bonus_row.addWidget(self.barbarian_form_combo)
        bonus_row.addStretch(1)
        barbarian_form_layout.addLayout(bonus_row)
        self.barbarian_bc_check.hide();self.barbarian_fi_check.hide()
        self.barbarian_bo_check=QCheckBox('基础技能 +3 BO（战斗命令）')
        self.barbarian_bo_check.setChecked(True)
        barbarian_form_layout.addWidget(self.barbarian_bo_check)
        groups=tuple((tree,tuple(n for n in values if n!='战斗命令')) for tree,values in specific.GROUPS['barbarian'])
        self.barbarian_skill_editor=SkillConditionEditor(tuple(n for _,values in groups for n in values),skill_groups=groups,explicit_add=True,limit=2)
        barbarian_form_layout.addWidget(self.barbarian_skill_editor)
        def update_barb_slots(_=False):
            editor=self.barbarian_skill_editor
            if self.barbarian_bo_check.isChecked() and len(editor.rows)>2:
                self.barbarian_bo_check.blockSignals(True)
                self.barbarian_bo_check.setChecked(False)
                self.barbarian_bo_check.blockSignals(False)
                self.footer_status.setText('基础3BO会占一个技能位置，请先移除一项其他技能')
                return
            editor.limit=3-int(self.barbarian_bo_check.isChecked())
            editor._refresh_combo()
        self.barbarian_bo_check.toggled.connect(update_barb_slots)

        barbarian_ed_row = QHBoxLayout()
        barbarian_ed_row.addWidget(QLabel("底材 ED"))
        self.barbarian_ed_min_edit = QLineEdit()
        self.barbarian_ed_min_edit.setValidator(
            QIntValidator(0, 15, self.barbarian_ed_min_edit)
        )
        barbarian_ed_row.addWidget(self.barbarian_ed_min_edit, 1)
        barbarian_ed_row.addWidget(QLabel("–"))
        self.barbarian_ed_max_edit = QLineEdit()
        self.barbarian_ed_max_edit.setValidator(
            QIntValidator(0, 15, self.barbarian_ed_max_edit)
        )
        barbarian_ed_row.addWidget(self.barbarian_ed_max_edit, 1)
        self._set_defense_placeholders(
            self.barbarian_ed_min_edit,
            self.barbarian_ed_max_edit,
            0,
            15,
        )
        barbarian_ed_row.addStretch(2)
        barbarian_form_layout.addLayout(barbarian_ed_row)
        barbarian_layout.addWidget(barbarian_form)

        barbarian_note, barbarian_note_layout = self._new_block("stateBlock")
        note = QLabel(
            "“5BO底材”会按基础3BO处理。1孔、2孔和已完成符文之语"
            "不会进入匹配结果；勾选3BO时最多再添加两项技能，取消时最多三项。"
        )
        note.setWordWrap(True)
        barbarian_note_layout.addWidget(note)
        barbarian_layout.addWidget(barbarian_note)
        barbarian_layout.addStretch(1)

        barbarian_action_row = QHBoxLayout()
        self.barbarian_query_button = self._new_query_button()
        self.barbarian_query_button.setObjectName("primaryButton")
        self.barbarian_query_button.clicked.connect(
            self.start_barbarian_helmet_query
        )
        barbarian_action_row.addWidget(self.barbarian_query_button)
        self.barbarian_cancel_button = QPushButton("取消")
        self.barbarian_cancel_button.setEnabled(False)
        self.barbarian_cancel_button.clicked.connect(self.cancel_query)
        barbarian_action_row.addWidget(self.barbarian_cancel_button)
        self.barbarian_progress_label = QLabel("")
        self.barbarian_progress_label.setObjectName("status")
        barbarian_action_row.addWidget(self.barbarian_progress_label, 1)
        barbarian_layout.addLayout(barbarian_action_row)
        self.content_stack.addWidget(self.barbarian_helmet_page)

        self.druid_helmet_page = QWidget()
        druid_layout = QVBoxLayout(self.druid_helmet_page)
        druid_layout.setContentsMargins(0, 0, 0, 0)
        druid_layout.setSpacing(10)

        druid_form, druid_form_layout = self._new_block("variableBlock")
        druid_intro = QLabel(
            "查询德鲁伊专属头盔底材：完整30项职业技能，"
            "本页保持+3技能查询；历史样本仅供参考，"
            "支持底材 ED 区间筛选。"
        )
        druid_intro.setWordWrap(True)
        druid_form_layout.addWidget(druid_intro)

        druid_skill_row = QHBoxLayout()
        druid_skill_row.addWidget(QLabel("主技能"))
        self.druid_skill_group_combo = QComboBox()
        druid_skill_row.addWidget(self.druid_skill_group_combo, 1)
        self.druid_skill_combo = GroupedSkillCombo(self.druid_skill_group_combo)
        self.druid_skill_combo.set_choices([
            (f"+3 {candidate['name']}（历史样本 {candidate['observed_listings'] if candidate['observed_listings'] is not None else '未统计'}）", candidate["name"], group_for(candidate["name"],family_hint="druid"))
            for candidate in druid_helm_query.SKILL_CHOICES
        ], ("不限（全部职业+3技能）", "不限"))
        druid_skill_row.addWidget(self.druid_skill_combo, 2)
        druid_form_layout.addLayout(druid_skill_row)

        druid_options = QHBoxLayout()
        druid_options.addWidget(QLabel("孔状态"))
        self.druid_socket_combo = QComboBox()
        self.druid_socket_combo.addItem(
            "不限（天然3孔或无孔/任务3孔）",
            "不限",
        )
        self.druid_socket_combo.addItem("天然3孔", "天然3孔")
        self.druid_socket_combo.addItem("无孔/任务3孔", "无孔/任务3孔")
        druid_options.addWidget(self.druid_socket_combo, 2)
        druid_options.addWidget(QLabel("形态"))
        self.druid_form_combo = QComboBox()
        self.druid_form_combo.addItem("不限", "不限")
        self.druid_form_combo.addItem("有形", "有形")
        self.druid_form_combo.addItem("无形", "无形")
        druid_options.addWidget(self.druid_form_combo, 1)
        druid_form_layout.addLayout(druid_options)

        druid_ed_row = QHBoxLayout()
        druid_ed_row.addWidget(QLabel("底材 ED"))
        self.druid_ed_min_edit = QLineEdit()
        self.druid_ed_min_edit.setValidator(
            QIntValidator(0, 15, self.druid_ed_min_edit)
        )
        druid_ed_row.addWidget(self.druid_ed_min_edit, 1)
        druid_ed_row.addWidget(QLabel("–"))
        self.druid_ed_max_edit = QLineEdit()
        self.druid_ed_max_edit.setValidator(
            QIntValidator(0, 15, self.druid_ed_max_edit)
        )
        druid_ed_row.addWidget(self.druid_ed_max_edit, 1)
        self._set_defense_placeholders(
            self.druid_ed_min_edit,
            self.druid_ed_max_edit,
            0,
            15,
        )
        druid_ed_row.addStretch(2)
        druid_form_layout.addLayout(druid_ed_row)
        druid_layout.addWidget(druid_form)

        druid_note, druid_note_layout = self._new_block("stateBlock")
        note = QLabel(
            "完整职业技能表不等于每种底材或物品等级均可生成全部技能，"
            "历史样本不限制选择，实际挂单词条与底材需核对。"
        )
        note.setWordWrap(True)
        druid_note_layout.addWidget(note)
        druid_layout.addWidget(druid_note)
        druid_layout.addStretch(1)

        druid_action_row = QHBoxLayout()
        self.druid_query_button = self._new_query_button()
        self.druid_query_button.setObjectName("primaryButton")
        self.druid_query_button.clicked.connect(self.start_druid_helmet_query)
        druid_action_row.addWidget(self.druid_query_button)
        self.druid_cancel_button = QPushButton("取消")
        self.druid_cancel_button.setEnabled(False)
        self.druid_cancel_button.clicked.connect(self.cancel_query)
        druid_action_row.addWidget(self.druid_cancel_button)
        self.druid_progress_label = QLabel("")
        self.druid_progress_label.setObjectName("status")
        druid_action_row.addWidget(self.druid_progress_label, 1)
        druid_layout.addLayout(druid_action_row)
        self.content_stack.addWidget(self.druid_helmet_page)

        self.body_armor_page = QWidget()
        body_layout = QVBoxLayout(self.body_armor_page)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(10)

        body_form, body_form_layout = self._new_block("fixedBlock")
        body_intro = QLabel(
            "查询佣兵使用的无形精华胸甲。防御和底材 ED 可填写最小值与最大值；"
            "底材可以指定，也可以跨全部精华胸甲查询。"
        )
        body_intro.setWordWrap(True)
        body_form_layout.addWidget(body_intro)

        bodystrength_row = QHBoxLayout()
        bodystrength_row.addWidget(QLabel("力量"))
        self.body_strength_combo = QComboBox()
        self.body_strength_combo.addItem("不超过200（默认）", "不超过200")
        self.body_strength_combo.addItem("包含高力量", "包含高力量")
        self.body_strength_combo.addItem("仅高力量（>200）", "仅高力量")
        bodystrength_row.addWidget(self.body_strength_combo, 2)
        body_form_layout.addLayout(bodystrength_row)

        bodysocket_row = QHBoxLayout()
        bodysocket_row.addWidget(QLabel("孔数"))
        self.body_socket_0_check = QCheckBox("0孔/任务4孔")
        self.body_socket_4_check = QCheckBox("4孔")
        self.body_socket_3_check = QCheckBox("3孔（少见）")
        bodysocket_row.addWidget(self.body_socket_0_check)
        bodysocket_row.addWidget(self.body_socket_4_check)
        bodysocket_row.addWidget(self.body_socket_3_check)
        bodysocket_row.addStretch(1)
        body_form_layout.addLayout(bodysocket_row)

        bodydefense_row = QHBoxLayout()
        bodydefense_row.addWidget(QLabel("防御"))
        self.body_defense_min_edit = QLineEdit()
        self.body_defense_min_edit.setPlaceholderText("最小值")
        self.body_defense_min_edit.setValidator(
            QIntValidator(0, 9999, self.body_defense_min_edit)
        )
        bodydefense_row.addWidget(self.body_defense_min_edit, 1)
        bodydefense_row.addWidget(QLabel("–"))
        self.body_defense_max_edit = QLineEdit()
        self.body_defense_max_edit.setPlaceholderText("最大值")
        self.body_defense_max_edit.setValidator(
            QIntValidator(0, 9999, self.body_defense_max_edit)
        )
        bodydefense_row.addWidget(self.body_defense_max_edit, 1)
        body_form_layout.addLayout(bodydefense_row)

        body_ed_row = QHBoxLayout()
        body_ed_row.addWidget(QLabel("底材 ED"))
        self.body_ed_min_edit = QLineEdit()
        self.body_ed_min_edit.setValidator(
            QIntValidator(0, 15, self.body_ed_min_edit)
        )
        body_ed_row.addWidget(self.body_ed_min_edit, 1)
        body_ed_row.addWidget(QLabel("–"))
        self.body_ed_max_edit = QLineEdit()
        self.body_ed_max_edit.setValidator(
            QIntValidator(0, 15, self.body_ed_max_edit)
        )
        body_ed_row.addWidget(self.body_ed_max_edit, 1)
        self._set_defense_placeholders(
            self.body_ed_min_edit,
            self.body_ed_max_edit,
            0,
            15,
        )
        body_ed_row.addStretch(2)
        body_form_layout.addLayout(body_ed_row)

        bodybase_row = QHBoxLayout()
        bodybase_row.addWidget(QLabel("底材"))
        self.body_base_combo = QComboBox()
        self.body_base_combo.addItem("不限（全部精华胸甲）", "")
        for base in body_armor_query.BASES:
            self.body_base_combo.addItem(
                f"{base['name']}（无形力量 {base['required_strength_ethereal']}）",
                base["code"],
            )
        bodybase_row.addWidget(self.body_base_combo, 2)
        body_form_layout.addLayout(bodybase_row)
        self.body_base_combo.currentIndexChanged.connect(
            self._refresh_body_bounds
        )
        self._refresh_body_bounds()
        body_layout.addWidget(body_form)

        body_note, body_note_layout = self._new_block("stateBlock")
        note = QLabel(
            "只保留精华胸甲，并且标题必须明确写无形。"
            "力量默认限制在无形后的200以内；超过200的底材仍可通过筛选查看。"
        )
        note.setWordWrap(True)
        body_note_layout.addWidget(note)
        body_layout.addWidget(body_note)
        body_layout.addStretch(1)

        body_action_row = QHBoxLayout()
        self.body_query_button = self._new_query_button()
        self.body_query_button.setObjectName("primaryButton")
        self.body_query_button.clicked.connect(self.start_body_armor_query)
        body_action_row.addWidget(self.body_query_button)
        self.body_cancel_button = QPushButton("取消")
        self.body_cancel_button.setEnabled(False)
        self.body_cancel_button.clicked.connect(self.cancel_query)
        body_action_row.addWidget(self.body_cancel_button)
        self.body_progress_label = QLabel("")
        self.body_progress_label.setObjectName("status")
        body_action_row.addWidget(self.body_progress_label, 1)
        body_layout.addLayout(body_action_row)
        self.content_stack.addWidget(self.body_armor_page)

        self.character_body_page = QWidget()
        character_body_layout = QVBoxLayout(self.character_body_page)
        character_body_layout.setContentsMargins(0, 0, 0, 0)
        character_body_layout.setSpacing(10)

        character_body_form, character_body_form_layout = self._new_block(
            "variableBlock"
        )
        character_body_intro = QLabel(
            "查询角色使用的有形胸甲。范围包含15种精华胸甲和扩展级法师之铠；"
            "1孔、2孔自动排除。"
        )
        character_body_intro.setWordWrap(True)
        character_body_form_layout.addWidget(character_body_intro)

        character_socket_row = QHBoxLayout()
        character_socket_row.addWidget(QLabel("孔数"))
        self.character_body_socket_0_check = QCheckBox("0孔/任务打孔")
        self.character_body_socket_3_check = QCheckBox("3孔")
        self.character_body_socket_4_check = QCheckBox("4孔")
        for checkbox in (
            self.character_body_socket_0_check,
            self.character_body_socket_3_check,
            self.character_body_socket_4_check,
        ):
            character_socket_row.addWidget(checkbox)
        character_socket_row.addStretch(1)
        character_body_form_layout.addLayout(character_socket_row)

        character_defense_row = QHBoxLayout()
        character_defense_row.addWidget(QLabel("防御"))
        self.character_body_defense_min_edit = QLineEdit()
        self.character_body_defense_min_edit.setPlaceholderText("最小值")
        self.character_body_defense_min_edit.setValidator(
            QIntValidator(0, 9999, self.character_body_defense_min_edit)
        )
        character_defense_row.addWidget(self.character_body_defense_min_edit, 1)
        character_defense_row.addWidget(QLabel("–"))
        self.character_body_defense_max_edit = QLineEdit()
        self.character_body_defense_max_edit.setPlaceholderText("最大值")
        self.character_body_defense_max_edit.setValidator(
            QIntValidator(0, 9999, self.character_body_defense_max_edit)
        )
        character_defense_row.addWidget(self.character_body_defense_max_edit, 1)
        character_body_form_layout.addLayout(character_defense_row)

        character_ed_row = QHBoxLayout()
        character_ed_row.addWidget(QLabel("底材 ED"))
        self.character_body_ed_min_edit = QLineEdit()
        self.character_body_ed_min_edit.setPlaceholderText("最小值")
        self.character_body_ed_min_edit.setValidator(
            QIntValidator(0, 15, self.character_body_ed_min_edit)
        )
        self.character_body_ed_min_edit.setPlaceholderText("0")
        self.character_body_ed_min_edit.setProperty("default_value", "0")
        character_ed_row.addWidget(self.character_body_ed_min_edit, 1)
        character_ed_row.addWidget(QLabel("–"))
        self.character_body_ed_max_edit = QLineEdit()
        self.character_body_ed_max_edit.setPlaceholderText("最大值")
        self.character_body_ed_max_edit.setValidator(
            QIntValidator(0, 15, self.character_body_ed_max_edit)
        )
        self.character_body_ed_max_edit.setPlaceholderText("15")
        self.character_body_ed_max_edit.setProperty("default_value", "15")
        character_ed_row.addWidget(self.character_body_ed_max_edit, 1)
        character_body_form_layout.addLayout(character_ed_row)

        character_durability_row = QHBoxLayout()
        character_durability_row.addWidget(QLabel("增强耐久"))
        self.character_body_durability_min_edit = QLineEdit()
        self.character_body_durability_min_edit.setPlaceholderText("最小值")
        self.character_body_durability_min_edit.setValidator(
            QIntValidator(
                0,
                15,
                self.character_body_durability_min_edit,
            )
        )
        self.character_body_durability_min_edit.setPlaceholderText("0")
        self.character_body_durability_min_edit.setProperty(
            "default_value",
            "0",
        )
        character_durability_row.addWidget(
            self.character_body_durability_min_edit,
            1,
        )
        character_durability_row.addWidget(QLabel("–"))
        self.character_body_durability_max_edit = QLineEdit()
        self.character_body_durability_max_edit.setPlaceholderText("最大值")
        self.character_body_durability_max_edit.setValidator(
            QIntValidator(
                0,
                15,
                self.character_body_durability_max_edit,
            )
        )
        self.character_body_durability_max_edit.setPlaceholderText("15")
        self.character_body_durability_max_edit.setProperty(
            "default_value",
            "15",
        )
        character_durability_row.addWidget(
            self.character_body_durability_max_edit,
            1,
        )
        character_body_form_layout.addLayout(character_durability_row)

        character_base_row = QHBoxLayout()
        character_base_row.addWidget(QLabel("底材"))
        self.character_body_base_combo = QComboBox()
        self.character_body_base_combo.addItem("不限（全部角色胸甲）", "")
        for base in character_body_armor_query.BASES:
            self.character_body_base_combo.addItem(
                f"{base['name']}（{base['grade']} / 最大{base['max_sockets']}孔）",
                base["code"],
            )
        character_base_row.addWidget(self.character_body_base_combo, 2)
        character_body_form_layout.addLayout(character_base_row)
        self.character_body_base_combo.currentIndexChanged.connect(
            self._refresh_character_body_bounds
        )
        self._refresh_character_body_bounds()
        character_body_layout.addWidget(character_body_form)

        character_note, character_note_layout = self._new_block("stateBlock")
        note = QLabel(
            "只保留有形角色胸甲。1孔和2孔绝对排除；"
            "防御必须能解析出唯一值，只有ED时按最大防御+1规则推导。"
        )
        note.setWordWrap(True)
        character_note_layout.addWidget(note)
        character_body_layout.addWidget(character_note)
        character_body_layout.addStretch(1)

        character_action_row = QHBoxLayout()
        self.character_body_query_button = self._new_query_button()
        self.character_body_query_button.setObjectName("primaryButton")
        self.character_body_query_button.clicked.connect(
            self.start_character_body_query
        )
        character_action_row.addWidget(self.character_body_query_button)
        self.character_body_cancel_button = QPushButton("取消")
        self.character_body_cancel_button.setEnabled(False)
        self.character_body_cancel_button.clicked.connect(self.cancel_query)
        character_action_row.addWidget(self.character_body_cancel_button)
        self.character_body_progress_label = QLabel("")
        self.character_body_progress_label.setObjectName("status")
        character_action_row.addWidget(self.character_body_progress_label, 1)
        character_body_layout.addLayout(character_action_row)
        self.content_stack.addWidget(self.character_body_page)

        self.monarch_shield_page = QWidget()
        monarch_layout = QVBoxLayout(self.monarch_shield_page)
        monarch_layout.setContentsMargins(0, 0, 0, 0)
        monarch_layout.setSpacing(10)

        monarch_form, monarch_form_layout = self._new_block("variableBlock")
        monarch_intro = QLabel(
            "查询通用盾牌中唯一保留的精华底材“统治者大盾”。"
            "支持君主盾、统盾、白统盾等市场称呼；防御、底材 ED 与孔状态均可筛选。"
        )
        monarch_intro.setWordWrap(True)
        monarch_form_layout.addWidget(monarch_intro)

        monarch_socket_row = QHBoxLayout()
        monarch_socket_row.addWidget(QLabel("孔数"))
        self.monarch_socket_0_check = QCheckBox("0孔/任务4孔")
        self.monarch_socket_3_check = QCheckBox("3孔")
        self.monarch_socket_4_check = QCheckBox("4孔")
        for checkbox in (
            self.monarch_socket_0_check,
            self.monarch_socket_3_check,
            self.monarch_socket_4_check,
        ):
            monarch_socket_row.addWidget(checkbox)
        monarch_socket_row.addStretch(1)
        monarch_form_layout.addLayout(monarch_socket_row)

        monarch_defense_row = QHBoxLayout()
        monarch_defense_row.addWidget(QLabel("防御"))
        self.monarch_defense_min_edit = QLineEdit()
        self.monarch_defense_min_edit.setPlaceholderText("最小值")
        self.monarch_defense_min_edit.setValidator(
            QIntValidator(0, 9999, self.monarch_defense_min_edit)
        )
        monarch_defense_row.addWidget(self.monarch_defense_min_edit, 1)
        monarch_defense_row.addWidget(QLabel("–"))
        self.monarch_defense_max_edit = QLineEdit()
        self.monarch_defense_max_edit.setPlaceholderText("最大值")
        self.monarch_defense_max_edit.setValidator(
            QIntValidator(0, 9999, self.monarch_defense_max_edit)
        )
        monarch_defense_row.addWidget(self.monarch_defense_max_edit, 1)
        self.monarch_bounds_label = QLabel("")
        self.monarch_bounds_label.setObjectName("meta")
        monarch_defense_row.addWidget(self.monarch_bounds_label, 1)
        monarch_form_layout.addLayout(monarch_defense_row)

        monarch_ed_row = QHBoxLayout()
        monarch_ed_row.addWidget(QLabel("底材 ED"))
        self.monarch_ed_min_edit = QLineEdit()
        self.monarch_ed_min_edit.setValidator(
            QIntValidator(0, 15, self.monarch_ed_min_edit)
        )
        monarch_ed_row.addWidget(self.monarch_ed_min_edit, 1)
        monarch_ed_row.addWidget(QLabel("–"))
        self.monarch_ed_max_edit = QLineEdit()
        self.monarch_ed_max_edit.setValidator(
            QIntValidator(0, 15, self.monarch_ed_max_edit)
        )
        monarch_ed_row.addWidget(self.monarch_ed_max_edit, 1)
        self._set_defense_placeholders(
            self.monarch_ed_min_edit,
            self.monarch_ed_max_edit,
            0,
            15,
        )
        monarch_ed_row.addStretch(2)
        monarch_form_layout.addLayout(monarch_ed_row)

        monarch_options = QHBoxLayout()
        monarch_options.addWidget(QLabel("形态"))
        self.monarch_form_combo = QComboBox()
        self.monarch_form_combo.addItem("不限", "不限")
        self.monarch_form_combo.addItem("有形", "有形")
        self.monarch_form_combo.addItem("无形", "无形")
        monarch_options.addWidget(self.monarch_form_combo, 1)
        monarch_options.addStretch(2)
        monarch_form_layout.addLayout(monarch_options)
        monarch_layout.addWidget(monarch_form)

        monarch_note, monarch_note_layout = self._new_block("stateBlock")
        note = QLabel(
            "“任务4孔”按当前无孔处理；天然孔按挂单当前孔数筛选。"
            "未写形态时按有形展示，只有查询无形时才会进入信息不足。"
        )
        note.setWordWrap(True)
        monarch_note_layout.addWidget(note)
        monarch_layout.addWidget(monarch_note)
        monarch_layout.addStretch(1)

        monarch_action_row = QHBoxLayout()
        self.monarch_query_button = self._new_query_button()
        self.monarch_query_button.setObjectName("primaryButton")
        self.monarch_query_button.clicked.connect(
            self.start_monarch_shield_query
        )
        monarch_action_row.addWidget(self.monarch_query_button)
        self.monarch_cancel_button = QPushButton("取消")
        self.monarch_cancel_button.setEnabled(False)
        self.monarch_cancel_button.clicked.connect(self.cancel_query)
        monarch_action_row.addWidget(self.monarch_cancel_button)
        self.monarch_progress_label = QLabel("")
        self.monarch_progress_label.setObjectName("status")
        monarch_action_row.addWidget(self.monarch_progress_label, 1)
        monarch_layout.addLayout(monarch_action_row)

        self.monarch_form_combo.currentIndexChanged.connect(
            self._refresh_monarch_bounds
        )
        self._refresh_monarch_bounds()
        self.content_stack.addWidget(self.monarch_shield_page)

        self.paladin_shield_page = QWidget()
        paladin_layout = QVBoxLayout(self.paladin_shield_page)
        paladin_layout.setContentsMargins(0, 0, 0, 0)
        paladin_layout.setSpacing(10)

        paladin_form, paladin_form_layout = self._new_block("fixedBlock")
        paladin_intro = QLabel(
            "查询5种精华圣骑士盾。主要变量为全抗；支持有形、无形，"
            "底材 ED，以及0孔、3孔、4孔筛选。"
        )
        paladin_intro.setWordWrap(True)
        paladin_form_layout.addWidget(paladin_intro)

        paladin_base_row = QHBoxLayout()
        paladin_base_row.addWidget(QLabel("底材"))
        self.paladin_shield_base_combo = QComboBox()
        self.paladin_shield_base_combo.addItem(
            "不限（全部精华圣骑士盾）",
            "",
        )
        for base in offhand_shield_query.ELITE_PALADIN_BASES:
            self.paladin_shield_base_combo.addItem(
                f"{base['name']}（力量 {base['required_strength']}）",
                base["code"],
            )
        paladin_base_row.addWidget(self.paladin_shield_base_combo, 2)
        paladin_form_layout.addLayout(paladin_base_row)

        paladin_ed_row = QHBoxLayout()
        paladin_ed_row.addWidget(QLabel("底材 ED"))
        self.paladin_ed_min_edit = QLineEdit()
        self.paladin_ed_min_edit.setValidator(
            QIntValidator(0, 15, self.paladin_ed_min_edit)
        )
        paladin_ed_row.addWidget(self.paladin_ed_min_edit, 1)
        paladin_ed_row.addWidget(QLabel("–"))
        self.paladin_ed_max_edit = QLineEdit()
        self.paladin_ed_max_edit.setValidator(
            QIntValidator(0, 15, self.paladin_ed_max_edit)
        )
        paladin_ed_row.addWidget(self.paladin_ed_max_edit, 1)
        self._set_defense_placeholders(
            self.paladin_ed_min_edit,
            self.paladin_ed_max_edit,
            0,
            15,
        )
        paladin_ed_row.addStretch(2)
        paladin_form_layout.addLayout(paladin_ed_row)

        paladin_resistance_row = QHBoxLayout()
        paladin_resistance_row.addWidget(QLabel("全抗"))
        self.paladin_resistance_min_edit = QLineEdit()
        self.paladin_resistance_min_edit.setPlaceholderText("0")
        self.paladin_resistance_min_edit.setValidator(
            QIntValidator(0, 45, self.paladin_resistance_min_edit)
        )
        self.paladin_resistance_min_edit.setProperty("default_value", "0")
        paladin_resistance_row.addWidget(
            self.paladin_resistance_min_edit,
            1,
        )
        paladin_resistance_row.addWidget(QLabel("–"))
        self.paladin_resistance_max_edit = QLineEdit()
        self.paladin_resistance_max_edit.setPlaceholderText("45")
        self.paladin_resistance_max_edit.setValidator(
            QIntValidator(0, 45, self.paladin_resistance_max_edit)
        )
        self.paladin_resistance_max_edit.setProperty("default_value", "45")
        paladin_resistance_row.addWidget(
            self.paladin_resistance_max_edit,
            1,
        )
        paladin_resistance_row.addWidget(
            QLabel("留空表示不以全抗限制"),
            1,
        )
        paladin_form_layout.addLayout(paladin_resistance_row)

        paladin_options = QHBoxLayout()
        paladin_options.addWidget(QLabel("孔数"))
        self.paladin_socket_0_check = QCheckBox("0孔/任务4孔")
        self.paladin_socket_3_check = QCheckBox("3孔")
        self.paladin_socket_4_check = QCheckBox("4孔")
        for checkbox in (
            self.paladin_socket_0_check,
            self.paladin_socket_3_check,
            self.paladin_socket_4_check,
        ):
            paladin_options.addWidget(checkbox)
        paladin_options.addWidget(QLabel("形态"))
        self.paladin_shield_form_combo = QComboBox()
        self.paladin_shield_form_combo.addItem("不限", "不限")
        self.paladin_shield_form_combo.addItem("有形", "有形")
        self.paladin_shield_form_combo.addItem("无形", "无形")
        paladin_options.addWidget(self.paladin_shield_form_combo, 1)
        paladin_form_layout.addLayout(paladin_options)
        paladin_layout.addWidget(paladin_form)

        paladin_note, paladin_note_layout = self._new_block("stateBlock")
        note = QLabel(
            "普通级和扩展级圣骑士盾不会进入精华查询；"
            "“纹章盾”“饰金盾”等旧称也不会被猜测成精华底材。"
        )
        note.setWordWrap(True)
        paladin_note_layout.addWidget(note)
        paladin_layout.addWidget(paladin_note)
        paladin_layout.addStretch(1)

        paladin_action_row = QHBoxLayout()
        self.paladin_query_button = self._new_query_button()
        self.paladin_query_button.setObjectName("primaryButton")
        self.paladin_query_button.clicked.connect(
            self.start_paladin_shield_query
        )
        paladin_action_row.addWidget(self.paladin_query_button)
        self.paladin_cancel_button = QPushButton("取消")
        self.paladin_cancel_button.setEnabled(False)
        self.paladin_cancel_button.clicked.connect(self.cancel_query)
        paladin_action_row.addWidget(self.paladin_cancel_button)
        self.paladin_progress_label = QLabel("")
        self.paladin_progress_label.setObjectName("status")
        paladin_action_row.addWidget(self.paladin_progress_label, 1)
        paladin_layout.addLayout(paladin_action_row)
        self.content_stack.addWidget(self.paladin_shield_page)

        self.warlock_book_page = QWidget()
        warlock_layout = QVBoxLayout(self.warlock_book_page)
        warlock_layout.setContentsMargins(0, 0, 0, 0)
        warlock_layout.setSpacing(10)

        warlock_form, warlock_form_layout = self._new_block("variableBlock")
        warlock_intro = QLabel(
            "术士书完整30项职业技能，保持+3技能查询；"
            "支持天然2孔或无孔/任务2孔；职业专属副手最多2孔。"
        )
        warlock_intro.setWordWrap(True)
        warlock_form_layout.addWidget(warlock_intro)

        warlock_skill_row = QHBoxLayout()
        warlock_skill_row.addWidget(QLabel("主技能"))
        self.warlock_skill_group_combo = QComboBox()
        warlock_skill_row.addWidget(self.warlock_skill_group_combo, 1)
        self.warlock_skill_combo = GroupedSkillCombo(self.warlock_skill_group_combo)
        self.warlock_skill_combo.set_choices([
            (candidate["name"], candidate["name"], group_for(candidate["name"],family_hint="warlock"))
            for candidate in class_offhand_query.FAMILIES["warlock_book"]["skill_choices"]
        ], ("不限（全部职业+3技能）", "不限"))
        warlock_skill_row.addWidget(self.warlock_skill_combo, 2)
        warlock_form_layout.addLayout(warlock_skill_row)

        warlock_options = QHBoxLayout()
        warlock_options.addWidget(QLabel("孔状态"))
        self.warlock_socket_combo = QComboBox()
        self.warlock_socket_combo.addItem(
            "不限（天然2孔或无孔/任务2孔）",
            "不限",
        )
        self.warlock_socket_combo.addItem("天然2孔", "天然2孔")
        self.warlock_socket_combo.addItem("无孔/任务2孔", "无孔/任务2孔")
        warlock_options.addWidget(self.warlock_socket_combo, 2)
        warlock_options.addWidget(QLabel("形态"))
        self.warlock_form_combo = QComboBox()
        self.warlock_form_combo.addItem("不限", "不限")
        self.warlock_form_combo.addItem("有形", "有形")
        self.warlock_form_combo.addItem("无形", "无形")
        warlock_options.addWidget(self.warlock_form_combo, 1)
        warlock_form_layout.addLayout(warlock_options)
        warlock_layout.addWidget(warlock_form)

        warlock_note, warlock_note_layout = self._new_block("stateBlock")
        note = QLabel(
            "完整技能表不等于所有底材和物品等级均可生成这些技能。"
            "底材名称经常缺失，因此不要求先选具体书类。"
        )
        note.setWordWrap(True)
        warlock_note_layout.addWidget(note)
        warlock_layout.addWidget(warlock_note)
        warlock_layout.addStretch(1)

        warlock_action_row = QHBoxLayout()
        self.warlock_query_button = self._new_query_button()
        self.warlock_query_button.setObjectName("primaryButton")
        self.warlock_query_button.clicked.connect(
            self.start_warlock_book_query
        )
        warlock_action_row.addWidget(self.warlock_query_button)
        self.warlock_cancel_button = QPushButton("取消")
        self.warlock_cancel_button.setEnabled(False)
        self.warlock_cancel_button.clicked.connect(self.cancel_query)
        warlock_action_row.addWidget(self.warlock_cancel_button)
        self.warlock_progress_label = QLabel("")
        self.warlock_progress_label.setObjectName("status")
        warlock_action_row.addWidget(self.warlock_progress_label, 1)
        warlock_layout.addLayout(warlock_action_row)
        self.content_stack.addWidget(self.warlock_book_page)

        self.necro_head_page = QWidget()
        necro_layout = QVBoxLayout(self.necro_head_page)
        necro_layout.setContentsMargins(0, 0, 0, 0)
        necro_layout.setSpacing(10)

        necro_form, necro_form_layout = self._new_block("mutexBlock")
        necro_intro = QLabel(
            "死灵首级完整30项职业技能，保持+3技能查询；"
            "支持天然2孔或无孔/任务2孔；职业专属副手最多2孔。"
        )
        necro_intro.setWordWrap(True)
        necro_form_layout.addWidget(necro_intro)

        necro_skill_row = QHBoxLayout()
        necro_skill_row.addWidget(QLabel("主技能"))
        self.necro_skill_group_combo = QComboBox()
        necro_skill_row.addWidget(self.necro_skill_group_combo, 1)
        self.necro_skill_combo = GroupedSkillCombo(self.necro_skill_group_combo)
        self.necro_skill_combo.set_choices([
            (candidate["name"], candidate["name"], group_for(candidate["name"],family_hint="necromancer"))
            for candidate in class_offhand_query.FAMILIES["necro_head"]["skill_choices"]
        ], ("不限（全部职业+3技能）", "不限"))
        necro_skill_row.addWidget(self.necro_skill_combo, 2)
        necro_form_layout.addLayout(necro_skill_row)

        necro_options = QHBoxLayout()
        necro_options.addWidget(QLabel("孔状态"))
        self.necro_socket_combo = QComboBox()
        self.necro_socket_combo.addItem(
            "不限（天然2孔或无孔/任务2孔）",
            "不限",
        )
        self.necro_socket_combo.addItem("天然2孔", "天然2孔")
        self.necro_socket_combo.addItem("无孔/任务2孔", "无孔/任务2孔")
        necro_options.addWidget(self.necro_socket_combo, 2)
        necro_options.addWidget(QLabel("形态"))
        self.necro_form_combo = QComboBox()
        self.necro_form_combo.addItem("不限", "不限")
        self.necro_form_combo.addItem("有形", "有形")
        self.necro_form_combo.addItem("无形", "无形")
        necro_options.addWidget(self.necro_form_combo, 1)
        necro_form_layout.addLayout(necro_options)
        necro_layout.addWidget(necro_form)

        necro_note, necro_note_layout = self._new_block("stateBlock")
        note = QLabel(
            "“尿壶”在市场上通常指暗金魔胎；本入口只处理白色死灵首级底材。"
            "完整技能表不等于所有底材和物品等级均可生成这些技能；历史“黑暗傀儡”名称待核。"
        )
        note.setWordWrap(True)
        necro_note_layout.addWidget(note)
        necro_layout.addWidget(necro_note)
        necro_layout.addStretch(1)

        necro_action_row = QHBoxLayout()
        self.necro_query_button = self._new_query_button()
        self.necro_query_button.setObjectName("primaryButton")
        self.necro_query_button.clicked.connect(
            self.start_necro_head_query
        )
        necro_action_row.addWidget(self.necro_query_button)
        self.necro_cancel_button = QPushButton("取消")
        self.necro_cancel_button.setEnabled(False)
        self.necro_cancel_button.clicked.connect(self.cancel_query)
        necro_action_row.addWidget(self.necro_cancel_button)
        self.necro_progress_label = QLabel("")
        self.necro_progress_label.setObjectName("status")
        necro_action_row.addWidget(self.necro_progress_label, 1)
        necro_layout.addLayout(necro_action_row)
        self.content_stack.addWidget(self.necro_head_page)

        self.bow_page = QWidget()
        bow_layout = QVBoxLayout(self.bow_page)
        bow_layout.setContentsMargins(0, 0, 0, 0)
        bow_layout.setSpacing(10)

        bow_form, bow_form_layout = self._new_block("fixedBlock")
        self.bow_intro = QLabel("精华弓 · 职业弓与其他精华弓")
        self.bow_intro.setWordWrap(True)
        bow_form_layout.addWidget(self.bow_intro)
        self.staff_mode = False

        self.bow_base_code = ""
        bow_skill_row = QHBoxLayout()
        self.bow_amazon_skill_check = QCheckBox("+3 弓和十字弓技能（亚马逊）")
        self.bow_amazon_skill_check.hide()
        bow_skill_row.addWidget(self.bow_amazon_skill_check)
        bow_skill_row.addStretch(1)
        bow_form_layout.addLayout(bow_skill_row)

        self.staff_panel = SkillConditionEditor(
            tuple(bow_query.STAFF_NAMES), skill_groups=bow_query.STAFF_GROUPS, explicit_add=True)
        self.staff_panel.hide()
        bow_form_layout.addWidget(self.staff_panel)
        bow_ed_row = QHBoxLayout()
        bow_ed_row.addWidget(QLabel("增强伤害 ED"))
        self.bow_ed_min_edit = QLineEdit()
        self.bow_ed_min_edit.setValidator(
            QIntValidator(0, 15, self.bow_ed_min_edit)
        )
        bow_ed_row.addWidget(self.bow_ed_min_edit, 1)
        bow_ed_row.addWidget(QLabel("–"))
        self.bow_ed_max_edit = QLineEdit()
        self.bow_ed_max_edit.setValidator(
            QIntValidator(0, 15, self.bow_ed_max_edit)
        )
        bow_ed_row.addWidget(self.bow_ed_max_edit, 1)
        self._set_defense_placeholders(
            self.bow_ed_min_edit,
            self.bow_ed_max_edit,
            0,
            15,
        )
        bow_form_layout.addLayout(bow_ed_row)

        bow_ar_row = QHBoxLayout()
        bow_ar_row.addWidget(QLabel("增加命中率 AR"))
        self.bow_ar_min_edit = QLineEdit()
        self.bow_ar_min_edit.setValidator(
            QIntValidator(0, 3, self.bow_ar_min_edit)
        )
        bow_ar_row.addWidget(self.bow_ar_min_edit, 1)
        bow_ar_row.addWidget(QLabel("–"))
        self.bow_ar_max_edit = QLineEdit()
        self.bow_ar_max_edit.setValidator(
            QIntValidator(0, 3, self.bow_ar_max_edit)
        )
        bow_ar_row.addWidget(self.bow_ar_max_edit, 1)
        self._set_defense_placeholders(
            self.bow_ar_min_edit,
            self.bow_ar_max_edit,
            0,
            3,
        )
        bow_form_layout.addLayout(bow_ar_row)

        bow_socket_row = QHBoxLayout()
        bow_socket_row.addWidget(QLabel("孔数"))
        self.bow_socket_combo = QComboBox()
        self.bow_socket_combo.addItem("不限", None)
        for value in range(7):
            self.bow_socket_combo.addItem(f"{value}孔",value)
        bow_socket_row.addWidget(self.bow_socket_combo,1)
        bow_form_layout.addLayout(bow_socket_row)
        bow_layout.addWidget(bow_form)

        bow_note, bow_note_layout = self._new_block("stateBlock")
        note = QLabel(
            "ED、AR和适用的DUR均采用最小值–最大值区间，只填一边时另一边自动使用灰色默认值。"
            "孔数按当前状态处理：无孔、明确0孔和任务N孔均归入0孔。"
        )
        note.setWordWrap(True)
        bow_note_layout.addWidget(note)
        bow_layout.addWidget(bow_note)
        bow_layout.addStretch(1)

        bow_action_row = QHBoxLayout()
        self.bow_query_button = self._new_query_button()
        self.bow_query_button.setObjectName("primaryButton")
        self.bow_query_button.clicked.connect(self.start_bow_query)
        bow_action_row.addWidget(self.bow_query_button)
        self.bow_cancel_button = QPushButton("取消")
        self.bow_cancel_button.setEnabled(False)
        self.bow_cancel_button.clicked.connect(self.cancel_query)
        bow_action_row.addWidget(self.bow_cancel_button)
        self.bow_progress_label = QLabel("")
        self.bow_progress_label.setObjectName("status")
        bow_action_row.addWidget(self.bow_progress_label, 1)
        bow_layout.addLayout(bow_action_row)
        self.content_stack.addWidget(self.bow_page)

        self.polearm_page = QWidget()
        polearm_layout = QVBoxLayout(self.polearm_page)
        polearm_layout.setContentsMargins(0, 0, 0, 0)
        polearm_layout.setSpacing(10)

        polearm_form, polearm_form_layout = self._new_block("variableBlock")
        polearm_intro = QLabel(
            "查询6种精华长柄武器，以及普通级镰刀。"
            "当前不处理技能词条，只按底材、形态、孔数、ED和AR筛选。"
        )
        polearm_intro.setWordWrap(True)
        polearm_form_layout.addWidget(polearm_intro)

        polearm_base_row = QHBoxLayout()
        polearm_base_row.addWidget(QLabel("底材"))
        self.polearm_base_combo = QComboBox()
        self.polearm_base_combo.addItem(
            "不限（6种精华 + 普通镰刀）",
            "",
        )
        for base in polearm_query.BASES:
            suffix = (
                "普通"
                if base["grade"] == "普通"
                else f"力量 {base['required_strength']} / 敏捷 {base['required_dexterity']}"
            )
            self.polearm_base_combo.addItem(
                f"{base['name']}（{suffix}）",
                base["code"],
            )
        polearm_base_row.addWidget(self.polearm_base_combo, 2)
        polearm_form_layout.addLayout(polearm_base_row)

        polearm_form_row = QHBoxLayout()
        polearm_form_row.addWidget(QLabel("形态"))
        self.polearm_form_combo = QComboBox()
        self.polearm_form_combo.addItem("不限", "不限")
        self.polearm_form_combo.addItem("有形", "有形")
        self.polearm_form_combo.addItem("无形", "无形")
        polearm_form_row.addWidget(self.polearm_form_combo, 1)
        polearm_form_row.addStretch(2)
        polearm_form_layout.addLayout(polearm_form_row)

        polearm_ed_row = QHBoxLayout()
        polearm_ed_row.addWidget(QLabel("增强伤害 ED"))
        self.polearm_ed_min_edit = QLineEdit()
        self.polearm_ed_min_edit.setValidator(
            QIntValidator(0, 15, self.polearm_ed_min_edit)
        )
        polearm_ed_row.addWidget(self.polearm_ed_min_edit, 1)
        polearm_ed_row.addWidget(QLabel("–"))
        self.polearm_ed_max_edit = QLineEdit()
        self.polearm_ed_max_edit.setValidator(
            QIntValidator(0, 15, self.polearm_ed_max_edit)
        )
        polearm_ed_row.addWidget(self.polearm_ed_max_edit, 1)
        self._set_defense_placeholders(
            self.polearm_ed_min_edit,
            self.polearm_ed_max_edit,
            0,
            15,
        )
        polearm_form_layout.addLayout(polearm_ed_row)

        polearm_ar_row = QHBoxLayout()
        polearm_ar_row.addWidget(QLabel("增加命中率 AR"))
        self.polearm_ar_min_edit = QLineEdit()
        self.polearm_ar_min_edit.setValidator(
            QIntValidator(0, 3, self.polearm_ar_min_edit)
        )
        polearm_ar_row.addWidget(self.polearm_ar_min_edit, 1)
        polearm_ar_row.addWidget(QLabel("–"))
        self.polearm_ar_max_edit = QLineEdit()
        self.polearm_ar_max_edit.setValidator(
            QIntValidator(0, 3, self.polearm_ar_max_edit)
        )
        polearm_ar_row.addWidget(self.polearm_ar_max_edit, 1)
        self._set_defense_placeholders(
            self.polearm_ar_min_edit,
            self.polearm_ar_max_edit,
            0,
            3,
        )
        polearm_form_layout.addLayout(polearm_ar_row)

        polearm_socket_row = QHBoxLayout()
        polearm_socket_row.addWidget(QLabel("孔数"))
        self.polearm_socket_checks: list[QCheckBox] = []
        for value in range(7):
            checkbox = QCheckBox(f"{value}孔")
            polearm_socket_row.addWidget(checkbox)
            self.polearm_socket_checks.append(checkbox)
        polearm_socket_row.addStretch(1)
        polearm_form_layout.addLayout(polearm_socket_row)
        polearm_layout.addWidget(polearm_form)

        polearm_note, polearm_note_layout = self._new_block("stateBlock")
        note = QLabel(
            "普通和扩展长柄只保留普通级镰刀；其他长柄底材不会进入结果。"
            "无孔、明确0孔和任务N孔均按当前0孔处理。"
        )
        note.setWordWrap(True)
        polearm_note_layout.addWidget(note)
        polearm_layout.addWidget(polearm_note)
        polearm_layout.addStretch(1)

        polearm_action_row = QHBoxLayout()
        self.polearm_query_button = self._new_query_button()
        self.polearm_query_button.setObjectName("primaryButton")
        self.polearm_query_button.clicked.connect(
            self.start_polearm_query
        )
        polearm_action_row.addWidget(self.polearm_query_button)
        self.polearm_cancel_button = QPushButton("取消")
        self.polearm_cancel_button.setEnabled(False)
        self.polearm_cancel_button.clicked.connect(self.cancel_query)
        polearm_action_row.addWidget(self.polearm_cancel_button)
        self.polearm_progress_label = QLabel("")
        self.polearm_progress_label.setObjectName("status")
        polearm_action_row.addWidget(self.polearm_progress_label, 1)
        polearm_layout.addLayout(polearm_action_row)
        self.content_stack.addWidget(self.polearm_page)

        self.selected_weapon_page = QWidget()
        selected_weapon_layout = QVBoxLayout(self.selected_weapon_page)
        selected_weapon_layout.setContentsMargins(0, 0, 0, 0)
        selected_weapon_layout.setSpacing(10)

        selected_form, selected_form_layout = self._new_block("fixedBlock")
        self.selected_weapon_intro = QLabel(
            "查询你从白名单中选出的武器底材。"
            "未入选的白色武器统一归入左侧“其他”。"
        )
        self.selected_weapon_intro.setWordWrap(True)
        selected_form_layout.addWidget(self.selected_weapon_intro)

        selected_base_row = QHBoxLayout()
        selected_base_row.addWidget(QLabel("底材"))
        self.selected_base_combo = QComboBox()
        selected_base_row.addWidget(self.selected_base_combo, 2)
        selected_form_layout.addLayout(selected_base_row)

        selected_form_row = QHBoxLayout()
        selected_form_row.addWidget(QLabel("形态"))
        self.selected_form_combo = QComboBox()
        self.selected_form_combo.addItem("不限", "不限")
        self.selected_form_combo.addItem("有形", "有形")
        self.selected_form_combo.addItem("无形", "无形")
        selected_form_row.addWidget(self.selected_form_combo, 1)
        selected_form_row.addStretch(2)
        selected_form_layout.addLayout(selected_form_row)

        selected_skill_row = QHBoxLayout()
        self.selected_amazon_skill_check = QCheckBox(
            "+3 长矛和标枪技能"
        )
        self.selected_amazon_skill_check.setEnabled(False)
        selected_skill_row.addWidget(self.selected_amazon_skill_check)
        selected_skill_row.addStretch(1)
        selected_form_layout.addLayout(selected_skill_row)

        selected_ed_row = QHBoxLayout()
        selected_ed_row.addWidget(QLabel("增强伤害 ED"))
        self.selected_ed_min_edit = QLineEdit()
        self.selected_ed_min_edit.setValidator(
            QIntValidator(0, 15, self.selected_ed_min_edit)
        )
        selected_ed_row.addWidget(self.selected_ed_min_edit, 1)
        selected_ed_row.addWidget(QLabel("–"))
        self.selected_ed_max_edit = QLineEdit()
        self.selected_ed_max_edit.setValidator(
            QIntValidator(0, 15, self.selected_ed_max_edit)
        )
        selected_ed_row.addWidget(self.selected_ed_max_edit, 1)
        self._set_defense_placeholders(
            self.selected_ed_min_edit,
            self.selected_ed_max_edit,
            0,
            15,
        )
        selected_form_layout.addLayout(selected_ed_row)

        selected_ar_row = QHBoxLayout()
        selected_ar_row.addWidget(QLabel("增加命中率 AR"))
        self.selected_ar_min_edit = QLineEdit()
        self.selected_ar_min_edit.setValidator(
            QIntValidator(0, 3, self.selected_ar_min_edit)
        )
        selected_ar_row.addWidget(self.selected_ar_min_edit, 1)
        selected_ar_row.addWidget(QLabel("–"))
        self.selected_ar_max_edit = QLineEdit()
        self.selected_ar_max_edit.setValidator(
            QIntValidator(0, 3, self.selected_ar_max_edit)
        )
        selected_ar_row.addWidget(self.selected_ar_max_edit, 1)
        self._set_defense_placeholders(
            self.selected_ar_min_edit,
            self.selected_ar_max_edit,
            0,
            3,
        )
        selected_form_layout.addLayout(selected_ar_row)

        selected_socket_row = QHBoxLayout()
        selected_socket_row.addWidget(QLabel("孔数"))
        self.selected_socket_checks: list[QCheckBox] = []
        for value in range(7):
            checkbox = QCheckBox(f"{value}孔")
            selected_socket_row.addWidget(checkbox)
            self.selected_socket_checks.append(checkbox)
        selected_socket_row.addStretch(1)
        selected_form_layout.addLayout(selected_socket_row)
        self.selected_base_combo.currentIndexChanged.connect(
            self._refresh_selected_weapon_inputs
        )
        selected_weapon_layout.addWidget(selected_form)

        selected_note, selected_note_layout = self._new_block("stateBlock")
        note = QLabel(
            "相位之刃不存在无形版本，选择它时形态固定为有形。"
            "女族长尖枪/女族长矛可选择+3长矛和标枪技能，其他精选底材没有技能项。"
        )
        note.setWordWrap(True)
        selected_note_layout.addWidget(note)
        selected_weapon_layout.addWidget(selected_note)
        selected_weapon_layout.addStretch(1)

        selected_action_row = QHBoxLayout()
        self.selected_query_button = self._new_query_button()
        self.selected_query_button.setObjectName("primaryButton")
        self.selected_query_button.clicked.connect(
            self.start_selected_weapon_query
        )
        selected_action_row.addWidget(self.selected_query_button)
        self.selected_cancel_button = QPushButton("取消")
        self.selected_cancel_button.setEnabled(False)
        self.selected_cancel_button.clicked.connect(self.cancel_query)
        selected_action_row.addWidget(self.selected_cancel_button)
        self.selected_progress_label = QLabel("")
        self.selected_progress_label.setObjectName("status")
        selected_action_row.addWidget(self.selected_progress_label, 1)
        selected_weapon_layout.addLayout(selected_action_row)
        self.content_stack.addWidget(self.selected_weapon_page)

        self.wand_page = QWidget()
        wand_layout = QVBoxLayout(self.wand_page)
        wand_layout.setContentsMargins(0, 0, 0, 0)
        wand_layout.setSpacing(10)

        wand_form, wand_form_layout = self._new_block("mutexBlock")
        wand_intro = QLabel(
            "手杖核心技能试验版。先选择骨矛或剧毒新星路线；"
            "骨矛路线同时查看骨矛和骨魂，手杖只接受0孔和2孔。"
        )
        wand_intro.setWordWrap(True)
        wand_form_layout.addWidget(wand_intro)

        wand_base_row = QHBoxLayout()
        wand_base_row.addWidget(QLabel("底材"))
        self.wand_base_combo = QComboBox()
        self.wand_base_combo.addItem("不限（全部12种手杖）", "")
        for base in wand_query.BASES:
            self.wand_base_combo.addItem(
                f"{base['name']}（{base['grade']}）",
                base["code"],
            )
        wand_base_row.addWidget(self.wand_base_combo, 2)
        wand_form_layout.addLayout(wand_base_row)

        wand_route_row = QHBoxLayout()
        wand_route_row.addWidget(QLabel("路线"))
        self.wand_skill_combo = QComboBox()
        self.wand_skill_combo.addItem("骨矛路线", "骨矛")
        self.wand_skill_combo.addItem("剧毒新星路线", "剧毒新星")
        wand_route_row.addWidget(self.wand_skill_combo, 2)
        wand_form_layout.addLayout(wand_route_row)

        wand_level_row = QHBoxLayout()
        self.wand_skill_1_label = QLabel("骨矛")
        wand_level_row.addWidget(self.wand_skill_1_label)
        self.wand_skill_1_edit = QLineEdit("3")
        self.wand_skill_1_edit.setValidator(
            QIntValidator(0, 3, self.wand_skill_1_edit)
        )
        wand_level_row.addWidget(self.wand_skill_1_edit, 1)
        self.wand_skill_2_label = QLabel("骨魂")
        wand_level_row.addWidget(self.wand_skill_2_label)
        self.wand_skill_2_edit = QLineEdit("3")
        self.wand_skill_2_edit.setValidator(
            QIntValidator(0, 3, self.wand_skill_2_edit)
        )
        wand_level_row.addWidget(self.wand_skill_2_edit, 1)
        wand_form_layout.addLayout(wand_level_row)

        wand_socket_row = QHBoxLayout()
        wand_socket_row.addWidget(QLabel("孔数"))
        self.wand_socket_0_check = QCheckBox("0孔/任务2孔")
        self.wand_socket_2_check = QCheckBox("2孔")
        wand_socket_row.addWidget(self.wand_socket_0_check)
        wand_socket_row.addWidget(self.wand_socket_2_check)
        wand_socket_row.addStretch(1)
        wand_form_layout.addLayout(wand_socket_row)
        self.wand_skill_combo.currentIndexChanged.connect(
            self._refresh_wand_route
        )
        wand_layout.addWidget(wand_form)

        wand_note, wand_note_layout = self._new_block("stateBlock")
        note = QLabel(
            "1孔没有用，3孔及以上不是手杖。"
            "骨矛与骨魂同时+3才作为高价值组合；单独+3骨矛或+3剧毒新星通常一般。"
        )
        note.setWordWrap(True)
        wand_note_layout.addWidget(note)
        wand_layout.addWidget(wand_note)
        wand_layout.addStretch(1)

        wand_action_row = QHBoxLayout()
        self.wand_query_button = self._new_query_button()
        self.wand_query_button.setObjectName("primaryButton")
        self.wand_query_button.clicked.connect(self.start_wand_query)
        wand_action_row.addWidget(self.wand_query_button)
        self.wand_cancel_button = QPushButton("取消")
        self.wand_cancel_button.setEnabled(False)
        self.wand_cancel_button.clicked.connect(self.cancel_query)
        wand_action_row.addWidget(self.wand_cancel_button)
        self.wand_progress_label = QLabel("")
        self.wand_progress_label.setObjectName("status")
        wand_action_row.addWidget(self.wand_progress_label, 1)
        wand_layout.addLayout(wand_action_row)
        self.content_stack.addWidget(self.wand_page)

        self.scepter_page = QWidget()
        scepter_layout = QVBoxLayout(self.scepter_page)
        scepter_layout.setContentsMargins(0, 0, 0, 0)
        scepter_layout.setSpacing(10)

        scepter_form, scepter_form_layout = self._new_block("fixedBlock")
        scepter_intro = QLabel(
            "只查询最大5孔的战争权杖、神圣权杖和使者杖。"
            "可按圣骑士三系选择最多三项技能；不添加则不限定技能。"
        )
        scepter_intro.setWordWrap(True)
        scepter_form_layout.addWidget(scepter_intro)

        scepter_base_row = QHBoxLayout()
        scepter_base_row.addWidget(QLabel("底材"))
        self.scepter_base_combo = QComboBox()
        self.scepter_base_combo.addItem("不限（3种最大5孔权杖）", "")
        for base in scepter_query.BASES:
            self.scepter_base_combo.addItem(
                f"{base['name']}（{base['grade']}）",
                base["code"],
            )
        scepter_base_row.addWidget(self.scepter_base_combo, 2)
        scepter_form_layout.addLayout(scepter_base_row)

        scepter_route_row = QHBoxLayout()
        scepter_route_row.addWidget(QLabel("路线"))
        self.scepter_route_combo = QComboBox()
        self.scepter_route_combo.addItem("祝福之锤", "祝福之锤")
        self.scepter_route_combo.addItem("天堂之拳", "天堂之拳")
        scepter_route_row.addWidget(self.scepter_route_combo, 2)
        scepter_form_layout.addLayout(scepter_route_row)

        scepter_skill_row = QHBoxLayout()
        self.scepter_skill_1_label = QLabel("祝福之锤")
        scepter_skill_row.addWidget(self.scepter_skill_1_label)
        self.scepter_skill_1_edit = QLineEdit("3")
        self.scepter_skill_1_edit.setValidator(
            QIntValidator(0, 3, self.scepter_skill_1_edit)
        )
        scepter_skill_row.addWidget(self.scepter_skill_1_edit, 1)
        self.scepter_skill_2_label = QLabel("专注")
        scepter_skill_row.addWidget(self.scepter_skill_2_label)
        self.scepter_skill_2_edit = QLineEdit("0")
        self.scepter_skill_2_edit.setValidator(
            QIntValidator(0, 3, self.scepter_skill_2_edit)
        )
        scepter_skill_row.addWidget(self.scepter_skill_2_edit, 1)
        scepter_form_layout.addLayout(scepter_skill_row)
        for row in (scepter_route_row,scepter_skill_row):
            for i in range(row.count()):
                if row.itemAt(i).widget():row.itemAt(i).widget().hide()
        self.scepter_route_combo.addItem('自定义技能','自定义技能')
        self.scepter_skill_editor=SkillConditionEditor(specific.names('paladin'),skill_groups=specific.GROUPS['paladin'],explicit_add=True)
        self.scepter_skill_editor.setToolTip("技能树名称用于检索，特殊技能及物等级的实际生成限制仍需核对。")
        scepter_form_layout.addWidget(self.scepter_skill_editor)

        scepter_socket_row = QHBoxLayout()
        scepter_socket_row.addWidget(QLabel("孔数"))
        self.scepter_socket_0_check = QCheckBox("0孔/任务打孔")
        self.scepter_socket_4_check = QCheckBox("4孔")
        self.scepter_socket_5_check = QCheckBox("5孔")
        self.scepter_socket_5_check.setVisible(False)
        scepter_socket_row.addWidget(self.scepter_socket_0_check)
        scepter_socket_row.addWidget(self.scepter_socket_4_check)
        scepter_socket_row.addWidget(self.scepter_socket_5_check)
        scepter_socket_row.addWidget(QLabel("形态"))
        self.scepter_form_combo = QComboBox()
        self.scepter_form_combo.addItem("不限", "不限")
        self.scepter_form_combo.addItem("有形", "有形")
        self.scepter_form_combo.addItem("无形", "无形")
        scepter_socket_row.addWidget(self.scepter_form_combo, 1)
        scepter_form_layout.addLayout(scepter_socket_row)
        self.scepter_route_combo.currentIndexChanged.connect(
            self._refresh_scepter_route
        )
        scepter_layout.addWidget(scepter_form)

        scepter_note, scepter_note_layout = self._new_block("stateBlock")
        note = QLabel(
            "指定技能按最低等级和同一挂牌共同匹配。"
            "0孔表示尚未打孔；特殊技能实际生成条件待核验。"
        )
        note.setWordWrap(True)
        scepter_note_layout.addWidget(note)
        scepter_layout.addWidget(scepter_note)
        scepter_layout.addStretch(1)

        scepter_action_row = QHBoxLayout()
        self.scepter_query_button = self._new_query_button()
        self.scepter_query_button.setObjectName("primaryButton")
        self.scepter_query_button.clicked.connect(self.start_scepter_query)
        scepter_action_row.addWidget(self.scepter_query_button)
        self.scepter_cancel_button = QPushButton("取消")
        self.scepter_cancel_button.setEnabled(False)
        self.scepter_cancel_button.clicked.connect(self.cancel_query)
        scepter_action_row.addWidget(self.scepter_cancel_button)
        self.scepter_progress_label = QLabel("")
        self.scepter_progress_label.setObjectName("status")
        scepter_action_row.addWidget(self.scepter_progress_label, 1)
        scepter_layout.addLayout(scepter_action_row)
        self.content_stack.addWidget(self.scepter_page)

        self.small_scepter_page = QWidget()
        small_scepter_layout = QVBoxLayout(self.small_scepter_page)
        small_scepter_layout.setContentsMargins(0, 0, 0, 0)
        small_scepter_layout.setSpacing(10)

        small_scepter_form, small_scepter_form_layout = self._new_block(
            "variableBlock"
        )
        intro = QLabel(
            "查询最大3孔的3种权杖，不处理技能组合。"
            "保留孔数、ED、AR、增强耐久和形态属性。"
        )
        intro.setWordWrap(True)
        small_scepter_form_layout.addWidget(intro)

        low_base_row = QHBoxLayout()
        low_base_row.addWidget(QLabel("底材"))
        self.small_scepter_base_combo = QComboBox()
        self.small_scepter_base_combo.addItem(
            "不限（3种最大3孔权杖）",
            "",
        )
        for base in small_scepter_query.BASES:
            self.small_scepter_base_combo.addItem(
                f"{base['name']}（{base['grade']}）",
                base["code"],
            )
        low_base_row.addWidget(self.small_scepter_base_combo, 2)
        small_scepter_form_layout.addLayout(low_base_row)

        low_socket_row = QHBoxLayout()
        low_socket_row.addWidget(QLabel("孔数"))
        self.small_scepter_socket_checks: list[QCheckBox] = []
        for value in range(4):
            checkbox = QCheckBox(f"{value}孔")
            low_socket_row.addWidget(checkbox)
            self.small_scepter_socket_checks.append(checkbox)
        low_socket_row.addWidget(QLabel("形态"))
        self.small_scepter_form_combo = QComboBox()
        self.small_scepter_form_combo.addItem("不限", "不限")
        self.small_scepter_form_combo.addItem("有形", "有形")
        self.small_scepter_form_combo.addItem("无形", "无形")
        low_socket_row.addWidget(self.small_scepter_form_combo, 1)
        small_scepter_form_layout.addLayout(low_socket_row)

        for label, prefix, maximum in (
            ("增强伤害 ED", "small_scepter_ed", 15),
            ("增加命中率 AR", "small_scepter_ar", 3),
            ("增强耐久", "small_scepter_durability", 15),
        ):
            row = QHBoxLayout()
            row.addWidget(QLabel(label))
            minimum_edit = QLineEdit()
            minimum_edit.setValidator(
                QIntValidator(0, maximum, minimum_edit)
            )
            row.addWidget(minimum_edit, 1)
            row.addWidget(QLabel("–"))
            maximum_edit = QLineEdit()
            maximum_edit.setValidator(
                QIntValidator(0, maximum, maximum_edit)
            )
            row.addWidget(maximum_edit, 1)
            self._set_defense_placeholders(
                minimum_edit,
                maximum_edit,
                0,
                maximum,
            )
            setattr(self, f"{prefix}_min_edit", minimum_edit)
            setattr(self, f"{prefix}_max_edit", maximum_edit)
            small_scepter_form_layout.addLayout(row)
        self.small_scepter_skill_editor=SkillConditionEditor(specific.names('paladin'),skill_groups=specific.GROUPS['paladin'],explicit_add=True)
        small_scepter_form_layout.addWidget(self.small_scepter_skill_editor)
        small_scepter_layout.addWidget(small_scepter_form)

        low_note, low_note_layout = self._new_block("stateBlock")
        note = QLabel(
            "该入口只做通用底材属性筛选。"
            "增强耐久和ED均按0–15处理，AR按0–3处理。"
        )
        note.setWordWrap(True)
        low_note_layout.addWidget(note)
        small_scepter_layout.addWidget(low_note)
        small_scepter_layout.addStretch(1)

        low_action_row = QHBoxLayout()
        self.small_scepter_query_button = self._new_query_button()
        self.small_scepter_query_button.setObjectName("primaryButton")
        self.small_scepter_query_button.clicked.connect(
            self.start_small_scepter_query
        )
        low_action_row.addWidget(self.small_scepter_query_button)
        self.small_scepter_cancel_button = QPushButton("取消")
        self.small_scepter_cancel_button.setEnabled(False)
        self.small_scepter_cancel_button.clicked.connect(self.cancel_query)
        low_action_row.addWidget(self.small_scepter_cancel_button)
        self.small_scepter_progress_label = QLabel("")
        self.small_scepter_progress_label.setObjectName("status")
        low_action_row.addWidget(self.small_scepter_progress_label, 1)
        small_scepter_layout.addLayout(low_action_row)
        self.content_stack.addWidget(self.small_scepter_page)

        self.dagger_page = QWidget()
        dagger_layout = QVBoxLayout(self.dagger_page)
        dagger_layout.setContentsMargins(0, 0, 0, 0)
        dagger_layout.setSpacing(10)

        dagger_form, dagger_form_layout = self._new_block("mutexBlock")
        dagger_intro = QLabel(
            "只查询6种最大3孔匕首。可自定义术士三系技能；"
            "孔数只保留0孔和3孔。"
        )
        dagger_intro.setWordWrap(True)
        dagger_form_layout.addWidget(dagger_intro)

        dagger_base_row = QHBoxLayout()
        dagger_base_row.addWidget(QLabel("底材"))
        self.dagger_base_combo = QComboBox()
        self.dagger_base_combo.addItem("不限（6种最大3孔匕首）", "")
        for base in dagger_query.BASES:
            self.dagger_base_combo.addItem(
                f"{base['name']}（{base['grade']}）",
                base["code"],
            )
        dagger_base_row.addWidget(self.dagger_base_combo, 2)
        dagger_form_layout.addLayout(dagger_base_row)

        dagger_skill_row = QHBoxLayout()
        dagger_skill_row.addWidget(QLabel("深渊等级"))
        self.dagger_abyss_edit = QLineEdit("3")
        self.dagger_abyss_edit.setValidator(
            QIntValidator(0, 3, self.dagger_abyss_edit)
        )
        dagger_skill_row.addWidget(self.dagger_abyss_edit, 1)
        dagger_skill_row.addWidget(QLabel("瘴气锁链等级"))
        self.dagger_chain_edit = QLineEdit("0")
        self.dagger_chain_edit.setValidator(
            QIntValidator(0, 3, self.dagger_chain_edit)
        )
        dagger_skill_row.addWidget(self.dagger_chain_edit, 1)
        dagger_skill_row.addWidget(QLabel("其他技能仅展示"))
        dagger_form_layout.addLayout(dagger_skill_row)
        for i in range(dagger_skill_row.count()):
            if dagger_skill_row.itemAt(i).widget():dagger_skill_row.itemAt(i).widget().hide()
        self.dagger_skill_editor=SkillConditionEditor(specific.names('warlock'),skill_groups=specific.GROUPS['warlock'],explicit_add=True)
        dagger_form_layout.addWidget(self.dagger_skill_editor)

        dagger_socket_row = QHBoxLayout()
        dagger_socket_row.addWidget(QLabel("孔数"))
        self.dagger_socket_0_check = QCheckBox("0孔/任务3孔")
        self.dagger_socket_3_check = QCheckBox("3孔")
        dagger_socket_row.addWidget(self.dagger_socket_0_check)
        dagger_socket_row.addWidget(self.dagger_socket_3_check)
        dagger_socket_row.addWidget(QLabel("形态"))
        self.dagger_form_combo = QComboBox()
        self.dagger_form_combo.addItem("不限", "不限")
        self.dagger_form_combo.addItem("有形", "有形")
        self.dagger_form_combo.addItem("无形", "无形")
        dagger_socket_row.addWidget(self.dagger_form_combo, 1)
        dagger_form_layout.addLayout(dagger_socket_row)
        dagger_layout.addWidget(dagger_form)

        dagger_note, dagger_note_layout = self._new_block("stateBlock")
        note = QLabel(
            "当前业务范围仅保留0孔与3孔。市场常把匕首写作“虚空底材/虚无底材”，"
            "联机时会结合DD373标签确认。"
        )
        note.setWordWrap(True)
        dagger_note_layout.addWidget(note)
        dagger_layout.addWidget(dagger_note)
        dagger_layout.addStretch(1)

        dagger_action_row = QHBoxLayout()
        self.dagger_query_button = self._new_query_button()
        self.dagger_query_button.setObjectName("primaryButton")
        self.dagger_query_button.clicked.connect(self.start_dagger_query)
        dagger_action_row.addWidget(self.dagger_query_button)
        self.dagger_cancel_button = QPushButton("取消")
        self.dagger_cancel_button.setEnabled(False)
        self.dagger_cancel_button.clicked.connect(self.cancel_query)
        dagger_action_row.addWidget(self.dagger_cancel_button)
        self.dagger_progress_label = QLabel("")
        self.dagger_progress_label.setObjectName("status")
        dagger_action_row.addWidget(self.dagger_progress_label, 1)
        dagger_layout.addLayout(dagger_action_row)
        self.content_stack.addWidget(self.dagger_page)

        self.claw_page = QWidget()
        claw_layout = QVBoxLayout(self.claw_page)
        claw_layout.setContentsMargins(0, 0, 0, 0)
        claw_layout.setSpacing(10)

        claw_form, claw_form_layout = self._new_block("variableBlock")
        claw_intro = QLabel(
            "先选择刺客技能系，再选择具体技能，添加 1–3 条词条并填写最低等级。"
            "挂单必须同时写明并满足这些技能等级。"
        )
        claw_intro.setWordWrap(True)
        claw_form_layout.addWidget(claw_intro)

        claw_base_row = QHBoxLayout()
        claw_base_row.addWidget(QLabel("底材"))
        self.claw_base_combo = QComboBox()
        self.claw_base_combo.addItem("不限", "")
        self.claw_base_combo.addItem(
            "巨鹰爪/符文爪",
            claw_query.FAST_BASE_CODE,
        )
        priority_labels = {
            "9tw": "巨鹰爪（大型刃爪）",
            "7tw": "符文爪（符文刃爪）",
        }
        for base in claw_query.PRIORITY_BASES:
            self.claw_base_combo.addItem(
                priority_labels[base["code"]],
                base["code"],
            )
        for base in claw_query.OTHER_BASES:
            self.claw_base_combo.addItem(
                f"{base['name']}（{base['grade']}）",
                base["code"],
            )
        claw_base_row.addWidget(self.claw_base_combo, 2)
        claw_form_layout.addLayout(claw_base_row)

        claw_skill_label = QLabel("技能词条（1–3条）")
        claw_skill_label.setObjectName("sectionTitle")
        claw_form_layout.addWidget(claw_skill_label)
        self.claw_skill_editor = SkillConditionEditor(
            claw_query.SKILL_NAMES,
            limit=3,
            skill_groups=claw_query.SKILL_TREES,
            parent=self.claw_page,
        )
        claw_form_layout.addWidget(self.claw_skill_editor)

        claw_socket_row = QHBoxLayout()
        claw_socket_row.addWidget(QLabel("孔数"))
        self.claw_socket_0_check = QCheckBox("0孔/任务3孔")
        self.claw_socket_3_check = QCheckBox("3孔")
        claw_socket_row.addWidget(self.claw_socket_0_check)
        claw_socket_row.addWidget(self.claw_socket_3_check)
        claw_socket_row.addWidget(QLabel("形态"))
        self.claw_form_combo = QComboBox()
        self.claw_form_combo.addItem("不限", "不限")
        self.claw_form_combo.addItem("有形", "有形")
        self.claw_form_combo.addItem("无形", "无形")
        claw_socket_row.addWidget(self.claw_form_combo, 1)
        claw_form_layout.addLayout(claw_socket_row)
        claw_layout.addWidget(claw_form)

        claw_note, claw_note_layout = self._new_block("stateBlock")
        note = QLabel(
            "巨鹰爪和符文爪是优先底材，其他爪子仍可在底材下拉框中选择。"
            "最大2孔的爪子已淘汰；技能条件按同一挂单同时满足处理，"
            "未写技能或等级会进入“信息不足”。"
        )
        note.setWordWrap(True)
        claw_note_layout.addWidget(note)
        claw_layout.addWidget(claw_note)
        claw_layout.addStretch(1)

        claw_action_row = QHBoxLayout()
        self.claw_query_button = self._new_query_button()
        self.claw_query_button.setObjectName("primaryButton")
        self.claw_query_button.setEnabled(False)
        self.claw_query_button.clicked.connect(self.start_claw_query)
        claw_action_row.addWidget(self.claw_query_button)
        self.claw_cancel_button = QPushButton("取消")
        self.claw_cancel_button.setEnabled(False)
        self.claw_cancel_button.clicked.connect(self.cancel_query)
        claw_action_row.addWidget(self.claw_cancel_button)
        self.claw_progress_label = QLabel("")
        self.claw_progress_label.setObjectName("status")
        claw_action_row.addWidget(self.claw_progress_label, 1)
        claw_layout.addLayout(claw_action_row)
        self.content_stack.addWidget(self.claw_page)
        self.claw_base_combo.currentIndexChanged.connect(self._refresh_claw_query_button)
        self.claw_skill_label = claw_skill_label
        self.claw_skill_editor.changed.connect(
            self._refresh_claw_query_button
        )

        self.set_item_page = QWidget()
        set_item_layout = QVBoxLayout(self.set_item_page)
        set_item_layout.setContentsMargins(0, 0, 0, 0)
        set_item_layout.setSpacing(10)

        set_form, set_form_layout = self._new_block("mutexBlock")
        self.set_item_title = QLabel("")
        self.set_item_title.setObjectName("sectionTitle")
        set_form_layout.addWidget(self.set_item_title)
        self.set_item_meta = QLabel("")
        self.set_item_meta.setObjectName("meta")
        self.set_item_meta.setWordWrap(True)
        set_form_layout.addWidget(self.set_item_meta)

        self.set_variable_area = QWidget()
        self.set_variable_layout = QVBoxLayout(self.set_variable_area)
        self.set_variable_layout.setContentsMargins(0, 0, 0, 0)
        self.set_variable_layout.setSpacing(5)
        set_var_title=QLabel("可变词条");set_var_title.setObjectName("panelSubTitle");set_form_layout.addWidget(set_var_title)
        set_form_layout.addWidget(self.set_variable_area)

        self.set_socket_container = QWidget()
        set_socket_row = QHBoxLayout(self.set_socket_container)
        set_socket_row.setContentsMargins(0, 0, 0, 0)
        set_socket_row.addWidget(QLabel("打孔"))
        self.set_socket_combo = QComboBox()
        self.set_socket_combo.addItem("不限", "不限")
        self.set_socket_combo.addItem("0孔/无孔", "0")
        self.set_socket_combo.addItem("1孔/已打孔", "1")
        set_socket_row.addWidget(self.set_socket_combo, 1)
        self.set_upgraded_check = QCheckBox("只看升级后的吉永之脸")
        set_socket_row.addWidget(self.set_upgraded_check)
        set_socket_row.addStretch(1)
        set_form_layout.addWidget(self.set_socket_container)
        set_item_layout.addWidget(set_form)

        set_fixed_block, set_fixed_layout = self._new_block("fixedBlock")
        self.set_fixed_label = QLabel("")
        self.set_fixed_label.setWordWrap(True)
        set_fixed_title=QLabel("固定词条");set_fixed_title.setObjectName("panelSubTitle");set_fixed_layout.addWidget(set_fixed_title)
        set_fixed_layout.addWidget(self.set_fixed_label)
        set_item_layout.insertWidget(0,set_fixed_block)

        self.set_bonus_block, set_bonus_layout = self._new_block(
            "setBonusBlock"
        )
        set_bonus_title = QLabel("套装加成 · 需搭配对应件数")
        set_bonus_title.setObjectName("panelSubTitle")
        set_bonus_layout.addWidget(set_bonus_title)
        self.set_bonus_label = QLabel("")
        self.set_bonus_label.setWordWrap(True)
        set_bonus_layout.addWidget(self.set_bonus_label)
        set_item_layout.addWidget(self.set_bonus_block)
        set_item_layout.addStretch(1)

        set_action_row = QHBoxLayout()
        self.set_query_button = self._new_query_button()
        self.set_query_button.setObjectName("primaryButton")
        self.set_query_button.clicked.connect(self.start_set_query)
        set_action_row.addWidget(self.set_query_button)
        self.set_cancel_button = QPushButton("取消")
        self.set_cancel_button.setEnabled(False)
        self.set_cancel_button.clicked.connect(self.cancel_query)
        set_action_row.addWidget(self.set_cancel_button)
        self.set_progress_label = QLabel("")
        self.set_progress_label.setObjectName("status")
        set_action_row.addWidget(self.set_progress_label, 1)
        set_item_layout.addLayout(set_action_row)
        self.content_stack.addWidget(self.set_item_page)

        self.shield_runeword_page = QWidget()
        runeword_layout = QVBoxLayout(self.shield_runeword_page)
        runeword_layout.setContentsMargins(0, 0, 0, 0)
        runeword_layout.setSpacing(10)

        runeword_form, runeword_form_layout = self._new_block(
            "variableBlock"
        )
        self.runeword_title = QLabel("")
        self.runeword_title.setObjectName("sectionTitle")
        runeword_form_layout.addWidget(self.runeword_title)
        self.runeword_meta = QLabel("")
        self.runeword_meta.setObjectName("meta")
        runeword_form_layout.addWidget(self.runeword_meta)

        runeword_base_type_row = QHBoxLayout()
        runeword_base_type_row.addWidget(QLabel("底材类型"))
        self.runeword_base_type_combo = QComboBox()
        runeword_base_type_row.addWidget(self.runeword_base_type_combo, 1)
        runeword_base_type_row.addWidget(QLabel("具体底材"))
        self.runeword_base_combo = QComboBox()
        runeword_base_type_row.addWidget(self.runeword_base_combo, 2)
        runeword_form_layout.addLayout(runeword_base_type_row)

        runeword_common_row = QHBoxLayout()
        runeword_common_row.addWidget(QLabel("形态"))
        self.runeword_form_combo = QComboBox()
        self.runeword_form_combo.addItem("不限", "不限")
        self.runeword_form_combo.addItem("有形", "有形")
        self.runeword_form_combo.addItem("无形", "无形")
        runeword_common_row.addWidget(self.runeword_form_combo, 1)
        runeword_common_row.addStretch(2)
        runeword_form_layout.addLayout(runeword_common_row)

        self.runeword_res_container = QWidget()
        runeword_res_row = QHBoxLayout(self.runeword_res_container)
        runeword_res_row.setContentsMargins(0, 0, 0, 0)
        runeword_res_row.addWidget(QLabel("底材全抗"))
        self.runeword_res_min_edit = QLineEdit()
        self.runeword_res_min_edit.setValidator(
            QIntValidator(0, 45, self.runeword_res_min_edit)
        )
        runeword_res_row.addWidget(self.runeword_res_min_edit, 1)
        runeword_res_row.addWidget(QLabel("–"))
        self.runeword_res_max_edit = QLineEdit()
        self.runeword_res_max_edit.setValidator(
            QIntValidator(0, 45, self.runeword_res_max_edit)
        )
        runeword_res_row.addWidget(self.runeword_res_max_edit, 1)
        runeword_res_row.addStretch(2)
        self._set_defense_placeholders(
            self.runeword_res_min_edit,
            self.runeword_res_max_edit,
            0,
            45,
        )
        runeword_form_layout.addWidget(self.runeword_res_container)

        runeword_ed_row = QHBoxLayout()
        runeword_ed_row.addWidget(QLabel("底材 ED"))
        self.runeword_base_ed_min_edit = QLineEdit()
        self.runeword_base_ed_min_edit.setValidator(
            QIntValidator(0, 15, self.runeword_base_ed_min_edit)
        )
        runeword_ed_row.addWidget(self.runeword_base_ed_min_edit, 1)
        runeword_ed_row.addWidget(QLabel("–"))
        self.runeword_base_ed_max_edit = QLineEdit()
        self.runeword_base_ed_max_edit.setValidator(
            QIntValidator(0, 15, self.runeword_base_ed_max_edit)
        )
        runeword_ed_row.addWidget(self.runeword_base_ed_max_edit, 1)
        self._set_defense_placeholders(
            self.runeword_base_ed_min_edit,
            self.runeword_base_ed_max_edit,
            0,
            15,
        )
        runeword_ed_row.addWidget(QLabel("增强耐久"))
        self.runeword_durability_min_edit = QLineEdit()
        self.runeword_durability_min_edit.setValidator(
            QIntValidator(0, 15, self.runeword_durability_min_edit)
        )
        runeword_ed_row.addWidget(self.runeword_durability_min_edit, 1)
        runeword_ed_row.addWidget(QLabel("–"))
        self.runeword_durability_max_edit = QLineEdit()
        self.runeword_durability_max_edit.setValidator(
            QIntValidator(0, 15, self.runeword_durability_max_edit)
        )
        runeword_ed_row.addWidget(self.runeword_durability_max_edit, 1)
        self._set_defense_placeholders(
            self.runeword_durability_min_edit,
            self.runeword_durability_max_edit,
            0,
            15,
        )
        runeword_form_layout.addLayout(runeword_ed_row)

        runeword_defense_row = QHBoxLayout()
        runeword_defense_row.addWidget(QLabel("防御"))
        self.runeword_def_min_edit = QLineEdit()
        self.runeword_def_min_edit.setValidator(
            QIntValidator(0, 9999, self.runeword_def_min_edit)
        )
        runeword_defense_row.addWidget(self.runeword_def_min_edit, 1)
        runeword_defense_row.addWidget(QLabel("–"))
        self.runeword_def_max_edit = QLineEdit()
        self.runeword_def_max_edit.setValidator(
            QIntValidator(0, 9999, self.runeword_def_max_edit)
        )
        runeword_defense_row.addWidget(self.runeword_def_max_edit, 1)
        runeword_defense_row.addStretch(2)
        runeword_form_layout.addLayout(runeword_defense_row)

        self.runeword_skill_container = QWidget()
        runeword_skill_row = QHBoxLayout(self.runeword_skill_container)
        runeword_skill_row.setContentsMargins(0, 0, 0, 0)
        runeword_skill_row.addWidget(QLabel("底材 +3 技能"))
        self.runeword_skill_group_combo = QComboBox()
        runeword_skill_row.addWidget(self.runeword_skill_group_combo, 1)
        self.runeword_skill_combo = GroupedSkillCombo(self.runeword_skill_group_combo)
        self.runeword_skill_combo.set_choices([])
        runeword_skill_row.addWidget(self.runeword_skill_combo, 2)
        runeword_form_layout.addWidget(self.runeword_skill_container)

        self.runeword_variable_area = QWidget()
        self.runeword_variable_layout = QVBoxLayout(
            self.runeword_variable_area
        )
        self.runeword_variable_layout.setContentsMargins(0, 0, 0, 0)
        self.runeword_variable_layout.setSpacing(5)
        runeword_form_layout.addWidget(self.runeword_variable_area)
        runeword_layout.addWidget(runeword_form)

        runeword_fixed_block, runeword_fixed_layout = self._new_block(
            "fixedBlock"
        )
        self.runeword_fixed_label = QLabel("")
        self.runeword_fixed_label.setWordWrap(True)
        runeword_fixed_layout.addWidget(self.runeword_fixed_label)
        runeword_layout.addWidget(runeword_fixed_block)
        self._group_runeword_page(
            runeword_layout,
            runeword_form,
            runeword_form_layout,
            self.runeword_variable_area,
            runeword_fixed_block,
        )
        runeword_layout.addStretch(1)

        runeword_action_row = QHBoxLayout()
        self.runeword_query_button = self._new_query_button()
        self.runeword_query_button.setObjectName("primaryButton")
        self.runeword_query_button.clicked.connect(
            self.start_shield_runeword_query
        )
        runeword_action_row.addWidget(self.runeword_query_button)
        self.runeword_cancel_button = QPushButton("取消")
        self.runeword_cancel_button.setEnabled(False)
        self.runeword_cancel_button.clicked.connect(self.cancel_query)
        runeword_action_row.addWidget(self.runeword_cancel_button)
        self.runeword_progress_label = QLabel("")
        self.runeword_progress_label.setObjectName("status")
        runeword_action_row.addWidget(self.runeword_progress_label, 1)
        runeword_layout.addLayout(runeword_action_row)
        self.content_stack.addWidget(self.shield_runeword_page)
        self.runeword_base_type_combo.currentIndexChanged.connect(
            self._refresh_runeword_bases
        )
        self.runeword_base_combo.currentIndexChanged.connect(
            self._refresh_runeword_defense_bounds
        )
        self.runeword_form_combo.currentIndexChanged.connect(
            self._refresh_runeword_defense_bounds
        )

        self.helmet_runeword_page = QWidget()
        helmet_rw_layout = QVBoxLayout(self.helmet_runeword_page)
        helmet_rw_layout.setContentsMargins(0, 0, 0, 0)
        helmet_rw_layout.setSpacing(10)
        helmet_rw_form, helmet_rw_form_layout = self._new_block(
            "mutexBlock"
        )
        self.helmet_runeword_title = QLabel("")
        self.helmet_runeword_title.setObjectName("sectionTitle")
        helmet_rw_form_layout.addWidget(self.helmet_runeword_title)
        self.helmet_runeword_meta = QLabel(
            "副手之外的头盔符文之语 · 底材、形态和变量联合筛选"
        )
        self.helmet_runeword_meta.setObjectName("meta")
        helmet_rw_form_layout.addWidget(self.helmet_runeword_meta)

        helmet_rw_base_row = QHBoxLayout()
        helmet_rw_base_row.addWidget(QLabel("底材类型"))
        self.helmet_runeword_base_type_combo = QComboBox()
        helmet_rw_base_row.addWidget(
            self.helmet_runeword_base_type_combo, 1
        )
        helmet_rw_base_row.addWidget(QLabel("具体底材"))
        self.helmet_runeword_base_combo = QComboBox()
        helmet_rw_base_row.addWidget(self.helmet_runeword_base_combo, 2)
        helmet_rw_form_layout.addLayout(helmet_rw_base_row)

        helmet_rw_form_row = QHBoxLayout()
        helmet_rw_form_row.addWidget(QLabel("形态"))
        self.helmet_runeword_form_combo = QComboBox()
        self.helmet_runeword_form_combo.addItem("不限", "不限")
        self.helmet_runeword_form_combo.addItem("有形", "有形")
        self.helmet_runeword_form_combo.addItem("无形", "无形")
        helmet_rw_form_row.addWidget(self.helmet_runeword_form_combo, 1)
        helmet_rw_form_row.addWidget(QLabel("底材 ED"))
        self.helmet_runeword_ed_min_edit = QLineEdit()
        self.helmet_runeword_ed_min_edit.setValidator(
            QIntValidator(0, 15, self.helmet_runeword_ed_min_edit)
        )
        helmet_rw_form_row.addWidget(self.helmet_runeword_ed_min_edit, 1)
        helmet_rw_form_row.addWidget(QLabel("–"))
        self.helmet_runeword_ed_max_edit = QLineEdit()
        self.helmet_runeword_ed_max_edit.setValidator(
            QIntValidator(0, 15, self.helmet_runeword_ed_max_edit)
        )
        helmet_rw_form_row.addWidget(self.helmet_runeword_ed_max_edit, 1)
        self._set_defense_placeholders(
            self.helmet_runeword_ed_min_edit,
            self.helmet_runeword_ed_max_edit,
            0,
            15,
        )
        helmet_rw_form_row.addWidget(QLabel("增强耐久"))
        self.helmet_runeword_durability_min_edit = QLineEdit()
        self.helmet_runeword_durability_min_edit.setValidator(
            QIntValidator(0, 15, self.helmet_runeword_durability_min_edit)
        )
        helmet_rw_form_row.addWidget(
            self.helmet_runeword_durability_min_edit, 1
        )
        helmet_rw_form_row.addWidget(QLabel("–"))
        self.helmet_runeword_durability_max_edit = QLineEdit()
        self.helmet_runeword_durability_max_edit.setValidator(
            QIntValidator(0, 15, self.helmet_runeword_durability_max_edit)
        )
        helmet_rw_form_row.addWidget(
            self.helmet_runeword_durability_max_edit, 1
        )
        self._set_defense_placeholders(
            self.helmet_runeword_durability_min_edit,
            self.helmet_runeword_durability_max_edit,
            0,
            15,
        )
        helmet_rw_form_layout.addLayout(helmet_rw_form_row)

        helmet_rw_def_row = QHBoxLayout()
        helmet_rw_def_row.addWidget(QLabel("防御"))
        self.helmet_runeword_def_min_edit = QLineEdit()
        self.helmet_runeword_def_min_edit.setValidator(
            QIntValidator(0, 9999, self.helmet_runeword_def_min_edit)
        )
        helmet_rw_def_row.addWidget(self.helmet_runeword_def_min_edit, 1)
        helmet_rw_def_row.addWidget(QLabel("–"))
        self.helmet_runeword_def_max_edit = QLineEdit()
        self.helmet_runeword_def_max_edit.setValidator(
            QIntValidator(0, 9999, self.helmet_runeword_def_max_edit)
        )
        helmet_rw_def_row.addWidget(self.helmet_runeword_def_max_edit, 1)
        helmet_rw_def_row.addStretch(2)
        helmet_rw_form_layout.addLayout(helmet_rw_def_row)

        self.helmet_runeword_skill_container = QWidget()
        helmet_rw_skill_row = QHBoxLayout(
            self.helmet_runeword_skill_container
        )
        helmet_rw_skill_row.setContentsMargins(0, 0, 0, 0)
        helmet_rw_skill_row.addWidget(QLabel("底材 +3 技能"))
        self.helmet_runeword_skill_group_combo = QComboBox()
        helmet_rw_skill_row.addWidget(self.helmet_runeword_skill_group_combo, 1)
        self.helmet_runeword_skill_combo = GroupedSkillCombo(self.helmet_runeword_skill_group_combo)
        self.helmet_runeword_skill_combo.set_choices([])
        helmet_rw_skill_row.addWidget(
            self.helmet_runeword_skill_combo, 2
        )
        helmet_rw_form_layout.addWidget(
            self.helmet_runeword_skill_container
        )

        self.helmet_runeword_variable_area = QWidget()
        self.helmet_runeword_variable_layout = QVBoxLayout(
            self.helmet_runeword_variable_area
        )
        self.helmet_runeword_variable_layout.setContentsMargins(0, 0, 0, 0)
        self.helmet_runeword_variable_layout.setSpacing(5)
        helmet_rw_form_layout.addWidget(
            self.helmet_runeword_variable_area
        )
        helmet_rw_layout.addWidget(helmet_rw_form)

        helmet_rw_fixed, helmet_rw_fixed_layout = self._new_block("fixedBlock")
        self.helmet_runeword_fixed_label = QLabel("")
        self.helmet_runeword_fixed_label.setWordWrap(True)
        helmet_rw_fixed_layout.addWidget(self.helmet_runeword_fixed_label)
        helmet_rw_layout.addWidget(helmet_rw_fixed)
        self._group_runeword_page(
            helmet_rw_layout,
            helmet_rw_form,
            helmet_rw_form_layout,
            self.helmet_runeword_variable_area,
            helmet_rw_fixed,
        )
        helmet_rw_layout.addStretch(1)

        helmet_rw_actions = QHBoxLayout()
        self.helmet_runeword_query_button = self._new_query_button()
        self.helmet_runeword_query_button.setObjectName("primaryButton")
        self.helmet_runeword_query_button.clicked.connect(
            self.start_helmet_runeword_query
        )
        helmet_rw_actions.addWidget(self.helmet_runeword_query_button)
        self.helmet_runeword_cancel_button = QPushButton("取消")
        self.helmet_runeword_cancel_button.setEnabled(False)
        self.helmet_runeword_cancel_button.clicked.connect(self.cancel_query)
        helmet_rw_actions.addWidget(self.helmet_runeword_cancel_button)
        self.helmet_runeword_progress_label = QLabel("")
        self.helmet_runeword_progress_label.setObjectName("status")
        helmet_rw_actions.addWidget(
            self.helmet_runeword_progress_label, 1
        )
        helmet_rw_layout.addLayout(helmet_rw_actions)
        self.content_stack.addWidget(self.helmet_runeword_page)
        self.helmet_runeword_base_type_combo.currentIndexChanged.connect(
            self._refresh_helmet_runeword_bases
        )
        self.helmet_runeword_base_combo.currentIndexChanged.connect(
            self._refresh_helmet_runeword_defense
        )
        self.helmet_runeword_form_combo.currentIndexChanged.connect(
            self._refresh_helmet_runeword_defense
        )

        self.body_runeword_page = QWidget()
        body_rw_layout = QVBoxLayout(self.body_runeword_page)
        body_rw_layout.setContentsMargins(0, 0, 0, 0)
        body_rw_layout.setSpacing(10)

        body_rw_form, body_rw_form_layout = self._new_block("variableBlock")
        self.body_runeword_title = QLabel("")
        self.body_runeword_title.setObjectName("sectionTitle")
        body_rw_form_layout.addWidget(self.body_runeword_title)
        self.body_runeword_meta = QLabel(
            "胸甲符文之语 · 底材、形态、防御和符文变量联合筛选"
        )
        self.body_runeword_meta.setObjectName("meta")
        body_rw_form_layout.addWidget(self.body_runeword_meta)

        body_rw_base_row = QHBoxLayout()
        body_rw_base_row.addWidget(QLabel("具体底材"))
        self.body_runeword_base_combo = QComboBox()
        body_rw_base_row.addWidget(self.body_runeword_base_combo, 2)
        body_rw_base_row.addWidget(QLabel("形态"))
        self.body_runeword_form_combo = QComboBox()
        self.body_runeword_form_combo.addItem("不限", "不限")
        self.body_runeword_form_combo.addItem("有形", "有形")
        self.body_runeword_form_combo.addItem("无形", "无形")
        body_rw_base_row.addWidget(self.body_runeword_form_combo, 1)
        body_rw_form_layout.addLayout(body_rw_base_row)

        body_rw_craft_row = QHBoxLayout()
        body_rw_craft_row.addWidget(QLabel("底材 ED"))
        self.body_runeword_ed_min_edit = QLineEdit()
        self.body_runeword_ed_min_edit.setValidator(
            QIntValidator(0, 15, self.body_runeword_ed_min_edit)
        )
        body_rw_craft_row.addWidget(self.body_runeword_ed_min_edit, 1)
        body_rw_craft_row.addWidget(QLabel("–"))
        self.body_runeword_ed_max_edit = QLineEdit()
        self.body_runeword_ed_max_edit.setValidator(
            QIntValidator(0, 15, self.body_runeword_ed_max_edit)
        )
        body_rw_craft_row.addWidget(self.body_runeword_ed_max_edit, 1)
        self._set_defense_placeholders(
            self.body_runeword_ed_min_edit,
            self.body_runeword_ed_max_edit,
            0,
            15,
        )
        body_rw_craft_row.addWidget(QLabel("增强耐久"))
        self.body_runeword_durability_min_edit = QLineEdit()
        self.body_runeword_durability_min_edit.setValidator(
            QIntValidator(0, 15, self.body_runeword_durability_min_edit)
        )
        body_rw_craft_row.addWidget(
            self.body_runeword_durability_min_edit, 1
        )
        body_rw_craft_row.addWidget(QLabel("–"))
        self.body_runeword_durability_max_edit = QLineEdit()
        self.body_runeword_durability_max_edit.setValidator(
            QIntValidator(0, 15, self.body_runeword_durability_max_edit)
        )
        body_rw_craft_row.addWidget(
            self.body_runeword_durability_max_edit, 1
        )
        self._set_defense_placeholders(
            self.body_runeword_durability_min_edit,
            self.body_runeword_durability_max_edit,
            0,
            15,
        )
        body_rw_form_layout.addLayout(body_rw_craft_row)

        body_rw_def_row = QHBoxLayout()
        body_rw_def_row.addWidget(QLabel("防御"))
        self.body_runeword_def_min_edit = QLineEdit()
        self.body_runeword_def_min_edit.setValidator(
            QIntValidator(0, 9999, self.body_runeword_def_min_edit)
        )
        body_rw_def_row.addWidget(self.body_runeword_def_min_edit, 1)
        body_rw_def_row.addWidget(QLabel("–"))
        self.body_runeword_def_max_edit = QLineEdit()
        self.body_runeword_def_max_edit.setValidator(
            QIntValidator(0, 9999, self.body_runeword_def_max_edit)
        )
        body_rw_def_row.addWidget(self.body_runeword_def_max_edit, 1)
        body_rw_def_row.addStretch(2)
        body_rw_form_layout.addLayout(body_rw_def_row)

        self.body_runeword_variable_area = QWidget()
        self.body_runeword_variable_layout = QVBoxLayout(
            self.body_runeword_variable_area
        )
        self.body_runeword_variable_layout.setContentsMargins(0, 0, 0, 0)
        self.body_runeword_variable_layout.setSpacing(5)
        body_rw_form_layout.addWidget(self.body_runeword_variable_area)
        body_rw_layout.addWidget(body_rw_form)

        body_rw_fixed, body_rw_fixed_layout = self._new_block("fixedBlock")
        self.body_runeword_fixed_label = QLabel("")
        self.body_runeword_fixed_label.setWordWrap(True)
        body_rw_fixed_layout.addWidget(self.body_runeword_fixed_label)
        body_rw_layout.addWidget(body_rw_fixed)
        self._group_runeword_page(
            body_rw_layout,
            body_rw_form,
            body_rw_form_layout,
            self.body_runeword_variable_area,
            body_rw_fixed,
        )
        body_rw_layout.addStretch(1)

        body_rw_actions = QHBoxLayout()
        self.body_runeword_query_button = self._new_query_button()
        self.body_runeword_query_button.setObjectName("primaryButton")
        self.body_runeword_query_button.clicked.connect(
            self.start_body_armor_runeword_query
        )
        body_rw_actions.addWidget(self.body_runeword_query_button)
        self.body_runeword_cancel_button = QPushButton("取消")
        self.body_runeword_cancel_button.setEnabled(False)
        self.body_runeword_cancel_button.clicked.connect(self.cancel_query)
        body_rw_actions.addWidget(self.body_runeword_cancel_button)
        self.body_runeword_progress_label = QLabel("")
        self.body_runeword_progress_label.setObjectName("status")
        body_rw_actions.addWidget(self.body_runeword_progress_label, 1)
        body_rw_layout.addLayout(body_rw_actions)
        self.content_stack.addWidget(self.body_runeword_page)
        self.body_runeword_base_combo.currentIndexChanged.connect(
            self._refresh_body_runeword_defense
        )
        self.body_runeword_form_combo.currentIndexChanged.connect(
            self._refresh_body_runeword_defense
        )

        self.weapon_runeword_page = QWidget()
        weapon_rw_layout = QVBoxLayout(self.weapon_runeword_page)
        weapon_rw_layout.setContentsMargins(0, 0, 0, 0)
        weapon_rw_layout.setSpacing(10)

        weapon_rw_form, weapon_rw_form_layout = self._new_block(
            "variableBlock"
        )
        self.weapon_runeword_title = QLabel("")
        self.weapon_runeword_title.setObjectName("sectionTitle")
        weapon_rw_form_layout.addWidget(self.weapon_runeword_title)
        self.weapon_runeword_meta = QLabel(
            "武器符文之语 · 底材、形态、ED、AR、耐久和符文变量联合筛选"
        )
        self.weapon_runeword_meta.setObjectName("meta")
        weapon_rw_form_layout.addWidget(self.weapon_runeword_meta)

        weapon_rw_base_row = QHBoxLayout()
        weapon_rw_base_row.addWidget(QLabel("武器类型"))
        self.weapon_runeword_kind_combo = QComboBox()
        weapon_rw_base_row.addWidget(self.weapon_runeword_kind_combo, 1)
        weapon_rw_base_row.addWidget(QLabel("具体底材"))
        self.weapon_runeword_base_combo = QComboBox()
        weapon_rw_base_row.addWidget(self.weapon_runeword_base_combo, 2)
        weapon_rw_form_layout.addLayout(weapon_rw_base_row)

        weapon_rw_form_row = QHBoxLayout()
        weapon_rw_form_row.addWidget(QLabel("形态"))
        self.weapon_runeword_form_combo = QComboBox()
        self.weapon_runeword_form_combo.addItem("不限", "不限")
        self.weapon_runeword_form_combo.addItem("有形", "有形")
        self.weapon_runeword_form_combo.addItem("无形", "无形")
        weapon_rw_form_row.addWidget(self.weapon_runeword_form_combo, 1)
        self.weapon_runeword_socket_label = QLabel("")
        self.weapon_runeword_socket_label.setObjectName("meta")
        weapon_rw_form_row.addWidget(
            self.weapon_runeword_socket_label,
            2,
        )
        weapon_rw_form_layout.addLayout(weapon_rw_form_row)

        weapon_rw_base_stats = QHBoxLayout()
        weapon_rw_base_stats.addWidget(QLabel("底材 ED"))
        self.weapon_runeword_ed_min_edit = QLineEdit()
        self.weapon_runeword_ed_min_edit.setValidator(
            QIntValidator(0, 15, self.weapon_runeword_ed_min_edit)
        )
        weapon_rw_base_stats.addWidget(
            self.weapon_runeword_ed_min_edit, 1
        )
        weapon_rw_base_stats.addWidget(QLabel("–"))
        self.weapon_runeword_ed_max_edit = QLineEdit()
        self.weapon_runeword_ed_max_edit.setValidator(
            QIntValidator(0, 15, self.weapon_runeword_ed_max_edit)
        )
        weapon_rw_base_stats.addWidget(
            self.weapon_runeword_ed_max_edit, 1
        )
        self._set_defense_placeholders(
            self.weapon_runeword_ed_min_edit,
            self.weapon_runeword_ed_max_edit,
            0,
            15,
        )
        weapon_rw_base_stats.addWidget(QLabel("底材 AR"))
        self.weapon_runeword_ar_min_edit = QLineEdit()
        self.weapon_runeword_ar_min_edit.setValidator(
            QIntValidator(0, 3, self.weapon_runeword_ar_min_edit)
        )
        weapon_rw_base_stats.addWidget(
            self.weapon_runeword_ar_min_edit, 1
        )
        weapon_rw_base_stats.addWidget(QLabel("–"))
        self.weapon_runeword_ar_max_edit = QLineEdit()
        self.weapon_runeword_ar_max_edit.setValidator(
            QIntValidator(0, 3, self.weapon_runeword_ar_max_edit)
        )
        weapon_rw_base_stats.addWidget(
            self.weapon_runeword_ar_max_edit, 1
        )
        self._set_defense_placeholders(
            self.weapon_runeword_ar_min_edit,
            self.weapon_runeword_ar_max_edit,
            0,
            3,
        )
        weapon_rw_form_layout.addLayout(weapon_rw_base_stats)

        weapon_rw_durability_row = QHBoxLayout()
        weapon_rw_durability_row.addWidget(QLabel("增强耐久"))
        self.weapon_runeword_durability_min_edit = QLineEdit()
        self.weapon_runeword_durability_min_edit.setValidator(
            QIntValidator(
                0,
                15,
                self.weapon_runeword_durability_min_edit,
            )
        )
        weapon_rw_durability_row.addWidget(
            self.weapon_runeword_durability_min_edit,
            1,
        )
        weapon_rw_durability_row.addWidget(QLabel("–"))
        self.weapon_runeword_durability_max_edit = QLineEdit()
        self.weapon_runeword_durability_max_edit.setValidator(
            QIntValidator(
                0,
                15,
                self.weapon_runeword_durability_max_edit,
            )
        )
        weapon_rw_durability_row.addWidget(
            self.weapon_runeword_durability_max_edit,
            1,
        )
        self._set_defense_placeholders(
            self.weapon_runeword_durability_min_edit,
            self.weapon_runeword_durability_max_edit,
            0,
            15,
        )
        weapon_rw_durability_row.addStretch(2)
        weapon_rw_form_layout.addLayout(weapon_rw_durability_row)

        self.weapon_runeword_base_skill_container = QWidget()
        weapon_rw_skill_row = QHBoxLayout(
            self.weapon_runeword_base_skill_container
        )
        weapon_rw_skill_row.setContentsMargins(0, 0, 0, 0)
        self.weapon_runeword_base_skill_check = QCheckBox(
            "只看底材 +3 弓技能"
        )
        weapon_rw_skill_row.addWidget(
            self.weapon_runeword_base_skill_check
        )
        weapon_rw_skill_row.addStretch(1)
        weapon_rw_form_layout.addWidget(
            self.weapon_runeword_base_skill_container
        )

        self.weapon_runeword_claw_skill_container = QWidget()
        weapon_rw_claw_row = QHBoxLayout(
            self.weapon_runeword_claw_skill_container
        )
        weapon_rw_claw_row.setContentsMargins(0, 0, 0, 0)
        weapon_rw_claw_row.addWidget(QLabel("底材 +3 技能"))
        self.weapon_runeword_claw_tree_combo = QComboBox()
        weapon_rw_claw_row.addWidget(
            self.weapon_runeword_claw_tree_combo, 1
        )
        self.weapon_runeword_claw_skill_combo = QComboBox()
        self.weapon_runeword_base_combo.currentIndexChanged.connect(self._on_runeword_base_change)
        weapon_rw_claw_row.addWidget(
            self.weapon_runeword_claw_skill_combo, 2
        )
        weapon_rw_form_layout.addWidget(
            self.weapon_runeword_claw_skill_container
        )

        self.weapon_runeword_variable_area = QWidget()
        self.weapon_runeword_variable_layout = QVBoxLayout(
            self.weapon_runeword_variable_area
        )
        self.weapon_runeword_variable_layout.setContentsMargins(0, 0, 0, 0)
        self.weapon_runeword_variable_layout.setSpacing(5)
        weapon_rw_form_layout.addWidget(
            self.weapon_runeword_variable_area
        )
        weapon_rw_layout.addWidget(weapon_rw_form)

        weapon_rw_fixed, weapon_rw_fixed_layout = self._new_block(
            "fixedBlock"
        )
        self.weapon_runeword_fixed_label = QLabel("")
        self.weapon_runeword_fixed_label.setWordWrap(True)
        weapon_rw_fixed_layout.addWidget(
            self.weapon_runeword_fixed_label
        )
        weapon_rw_layout.addWidget(weapon_rw_fixed)
        self._group_runeword_page(
            weapon_rw_layout,
            weapon_rw_form,
            weapon_rw_form_layout,
            self.weapon_runeword_variable_area,
            weapon_rw_fixed,
        )
        weapon_rw_layout.addStretch(1)

        weapon_rw_actions = QHBoxLayout()
        self.weapon_runeword_query_button = self._new_query_button()
        self.weapon_runeword_query_button.setObjectName("primaryButton")
        self.weapon_runeword_query_button.clicked.connect(
            self.start_weapon_runeword_query
        )
        weapon_rw_actions.addWidget(self.weapon_runeword_query_button)
        self.weapon_runeword_cancel_button = QPushButton("取消")
        self.weapon_runeword_cancel_button.setEnabled(False)
        self.weapon_runeword_cancel_button.clicked.connect(
            self.cancel_query
        )
        weapon_rw_actions.addWidget(self.weapon_runeword_cancel_button)
        self.weapon_runeword_progress_label = QLabel("")
        self.weapon_runeword_progress_label.setObjectName("status")
        weapon_rw_actions.addWidget(
            self.weapon_runeword_progress_label, 1
        )
        weapon_rw_layout.addLayout(weapon_rw_actions)
        self.content_stack.addWidget(self.weapon_runeword_page)
        self.weapon_runeword_kind_combo.currentIndexChanged.connect(
            self._refresh_weapon_runeword_bases
        )
        self.weapon_runeword_claw_tree_combo.currentIndexChanged.connect(
            self._refresh_weapon_runeword_claw_skills
        )

        self.currency_page = QWidget()
        currency_layout = QVBoxLayout(self.currency_page)
        currency_layout.setContentsMargins(0, 0, 0, 0)
        currency_layout.setSpacing(10)

        currency_form, currency_form_layout = self._new_block(
            "variableBlock"
        )
        self.currency_title = QLabel("")
        self.currency_title.setObjectName("sectionTitle")
        currency_form_layout.addWidget(self.currency_title)
        self.currency_meta = QLabel("")
        self.currency_meta.setObjectName("meta")
        currency_form_layout.addWidget(self.currency_meta)
        self.currency_description = QLabel(
            "按 DD373 当前区服抓取该通货分类。结果优先按单件/单颗价格排序，"
            "同时保留总价、数量、库存和卖家描述。"
        )
        self.currency_description.setWordWrap(True)
        currency_form_layout.addWidget(self.currency_description)
        currency_layout.addWidget(currency_form)
        currency_layout.addStretch(1)

        currency_actions = QHBoxLayout()
        self.currency_query_button = self._new_query_button()
        self.currency_query_button.setObjectName("primaryButton")
        self.currency_query_button.clicked.connect(
            self.start_currency_query
        )
        currency_actions.addWidget(self.currency_query_button)
        self.currency_cancel_button = QPushButton("取消")
        self.currency_cancel_button.setEnabled(False)
        self.currency_cancel_button.clicked.connect(self.cancel_query)
        currency_actions.addWidget(self.currency_cancel_button)
        self.currency_progress_label = QLabel("")
        self.currency_progress_label.setObjectName("status")
        currency_actions.addWidget(self.currency_progress_label, 1)
        currency_layout.addLayout(currency_actions)
        self.content_stack.addWidget(self.currency_page)

        self.grand_charm_page = QWidget()
        grand_charm_layout = QVBoxLayout(self.grand_charm_page)
        grand_charm_layout.setContentsMargins(0, 0, 0, 0)
        grand_charm_layout.setSpacing(10)

        grand_charm_form, grand_charm_form_layout = self._new_block(
            "variableBlock"
        )
        self.grand_charm_title = QLabel("蓝色超大护身符")
        self.grand_charm_title.setObjectName("sectionTitle")
        grand_charm_form_layout.addWidget(self.grand_charm_title)
        self.grand_charm_meta = QLabel(
            "GC超大护身符 · 可组合词条筛选"
        )
        self.grand_charm_meta.setObjectName("meta")
        grand_charm_form_layout.addWidget(self.grand_charm_meta)

        grand_charm_picker_row = QHBoxLayout()
        grand_charm_picker_row.addWidget(QLabel("词条分类"))
        self.grand_charm_category_combo = QComboBox()
        for category in grand_charm_query.AFFIX_GROUPS:
            self.grand_charm_category_combo.addItem(
                category,
                category,
            )
        grand_charm_picker_row.addWidget(
            self.grand_charm_category_combo, 1
        )
        self.grand_charm_profession_label = QLabel("职业")
        grand_charm_picker_row.addWidget(
            self.grand_charm_profession_label
        )
        self.grand_charm_profession_combo = QComboBox()
        for profession, _keys in grand_charm_query.PROFESSION_GROUPS:
            self.grand_charm_profession_combo.addItem(
                profession,
                profession,
            )
        grand_charm_picker_row.addWidget(
            self.grand_charm_profession_combo, 1
        )
        grand_charm_form_layout.addLayout(grand_charm_picker_row)

        grand_charm_affix_row = QHBoxLayout()
        grand_charm_affix_row.addWidget(QLabel("具体词条"))
        self.grand_charm_affix_combo = QComboBox()
        grand_charm_affix_row.addWidget(
            self.grand_charm_affix_combo, 2
        )
        self.grand_charm_add_button = QPushButton("确认添加")
        self.grand_charm_add_button.clicked.connect(
            self._add_grand_charm_condition
        )
        grand_charm_affix_row.addWidget(
            self.grand_charm_add_button
        )
        grand_charm_form_layout.addLayout(grand_charm_affix_row)

        self.grand_charm_condition_area = QWidget()
        self.grand_charm_condition_layout = QVBoxLayout(
            self.grand_charm_condition_area
        )
        self.grand_charm_condition_layout.setContentsMargins(0, 4, 0, 0)
        self.grand_charm_condition_layout.setSpacing(5)
        grand_charm_form_layout.addWidget(
            self.grand_charm_condition_area
        )

        grand_charm_note = QLabel(
            "选择分类和具体词条后点击“确认添加”。每个已选词条都有独立的"
            "最小/最大输入框和删除按钮，可组合技能、生命、伤害等多个条件。"
        )
        grand_charm_note.setObjectName("meta")
        grand_charm_note.setWordWrap(True)
        grand_charm_form_layout.addWidget(grand_charm_note)
        grand_charm_layout.addWidget(grand_charm_form)
        grand_charm_layout.addStretch(1)

        grand_charm_actions = QHBoxLayout()
        self.grand_charm_query_button = self._new_query_button()
        self.grand_charm_query_button.setObjectName("primaryButton")
        self.grand_charm_query_button.clicked.connect(
            self.start_grand_charm_query
        )
        grand_charm_actions.addWidget(self.grand_charm_query_button)
        self.grand_charm_cancel_button = QPushButton("取消")
        self.grand_charm_cancel_button.setEnabled(False)
        self.grand_charm_cancel_button.clicked.connect(self.cancel_query)
        grand_charm_actions.addWidget(self.grand_charm_cancel_button)
        self.grand_charm_progress_label = QLabel("")
        self.grand_charm_progress_label.setObjectName("status")
        grand_charm_actions.addWidget(
            self.grand_charm_progress_label, 1
        )
        grand_charm_layout.addLayout(grand_charm_actions)
        self.content_stack.addWidget(self.grand_charm_page)
        self.grand_charm_category_combo.currentIndexChanged.connect(
            self._refresh_grand_charm_professions
        )
        self.grand_charm_profession_combo.currentIndexChanged.connect(
            self._refresh_grand_charm_affix_options
        )
        self.grand_charm_affix_combo.currentIndexChanged.connect(
            self._refresh_grand_charm_add_button
        )

        self.small_charm_page = QWidget()
        small_charm_layout = QVBoxLayout(self.small_charm_page)
        small_charm_layout.setContentsMargins(0, 0, 0, 0)
        small_charm_layout.setSpacing(10)

        small_charm_form, small_charm_form_layout = self._new_block(
            "variableBlock"
        )
        self.small_charm_title = QLabel("蓝色小型护身符")
        self.small_charm_title.setObjectName("sectionTitle")
        small_charm_form_layout.addWidget(self.small_charm_title)
        self.small_charm_meta = QLabel(
            "SC小符咒 · 主词条服务端预筛 + 副词条本地组合"
        )
        self.small_charm_meta.setObjectName("meta")
        small_charm_form_layout.addWidget(self.small_charm_meta)

        small_charm_picker_row = QHBoxLayout()
        small_charm_picker_row.addWidget(QLabel("词条分类"))
        self.small_charm_category_combo = QComboBox()
        for category in small_charm_query.AFFIX_GROUPS:
            self.small_charm_category_combo.addItem(
                category,
                category,
            )
        small_charm_picker_row.addWidget(
            self.small_charm_category_combo, 1
        )
        small_charm_form_layout.addLayout(small_charm_picker_row)

        small_charm_affix_row = QHBoxLayout()
        small_charm_affix_row.addWidget(QLabel("具体词条"))
        self.small_charm_affix_combo = QComboBox()
        small_charm_affix_row.addWidget(
            self.small_charm_affix_combo, 2
        )
        self.small_charm_add_button = QPushButton("确认添加")
        self.small_charm_add_button.clicked.connect(
            self._add_small_charm_condition
        )
        small_charm_affix_row.addWidget(self.small_charm_add_button)
        small_charm_form_layout.addLayout(small_charm_affix_row)

        self.small_charm_condition_area = QWidget()
        self.small_charm_condition_layout = QVBoxLayout(
            self.small_charm_condition_area
        )
        self.small_charm_condition_layout.setContentsMargins(0, 4, 0, 0)
        self.small_charm_condition_layout.setSpacing(5)
        small_charm_form_layout.addWidget(
            self.small_charm_condition_area
        )

        small_charm_note = QLabel(
            "添加主词条后默认显示灰色 0–上限，可继续添加副词条。"
            "每条词条都有独立范围与删除按钮。"
        )
        small_charm_note.setObjectName("meta")
        small_charm_note.setWordWrap(True)
        small_charm_form_layout.addWidget(small_charm_note)
        small_charm_layout.addWidget(small_charm_form)
        small_charm_layout.addStretch(1)

        small_charm_actions = QHBoxLayout()
        self.small_charm_query_button = self._new_query_button()
        self.small_charm_query_button.setObjectName("primaryButton")
        self.small_charm_query_button.clicked.connect(
            self.start_small_charm_query
        )
        small_charm_actions.addWidget(self.small_charm_query_button)
        self.small_charm_cancel_button = QPushButton("取消")
        self.small_charm_cancel_button.setEnabled(False)
        self.small_charm_cancel_button.clicked.connect(
            self.cancel_query
        )
        small_charm_actions.addWidget(self.small_charm_cancel_button)
        self.small_charm_progress_label = QLabel("")
        self.small_charm_progress_label.setObjectName("status")
        small_charm_actions.addWidget(
            self.small_charm_progress_label, 1
        )
        small_charm_layout.addLayout(small_charm_actions)
        self.content_stack.addWidget(self.small_charm_page)
        self.small_charm_category_combo.currentIndexChanged.connect(
            self._refresh_small_charm_options
        )
        self.small_charm_affix_combo.currentIndexChanged.connect(
            self._refresh_small_charm_add_button
        )

        self.blue_jewel_page = QWidget()
        blue_jewel_layout = QVBoxLayout(self.blue_jewel_page)
        blue_jewel_layout.setContentsMargins(0, 0, 0, 0)
        blue_jewel_layout.setSpacing(10)
        blue_jewel_form, blue_jewel_form_layout = self._new_block(
            "variableBlock"
        )
        self.blue_jewel_title = QLabel("蓝色魔法珠宝")
        self.blue_jewel_title.setObjectName("sectionTitle")
        blue_jewel_form_layout.addWidget(self.blue_jewel_title)
        self.blue_jewel_meta = QLabel(
            "蓝色品质珠宝 · 主词条服务端预筛 + 副词条本地组合"
        )
        self.blue_jewel_meta.setObjectName("meta")
        blue_jewel_form_layout.addWidget(self.blue_jewel_meta)

        blue_jewel_category_row = QHBoxLayout()
        blue_jewel_category_row.addWidget(QLabel("词条分类"))
        self.blue_jewel_category_combo = QComboBox()
        for category in blue_jewel_query.AFFIX_GROUPS:
            self.blue_jewel_category_combo.addItem(
                category,
                category,
            )
        blue_jewel_category_row.addWidget(
            self.blue_jewel_category_combo, 1
        )
        blue_jewel_form_layout.addLayout(blue_jewel_category_row)

        blue_jewel_affix_row = QHBoxLayout()
        blue_jewel_affix_row.addWidget(QLabel("具体词条"))
        self.blue_jewel_affix_combo = QComboBox()
        blue_jewel_affix_row.addWidget(
            self.blue_jewel_affix_combo, 2
        )
        self.blue_jewel_add_button = QPushButton("确认添加")
        self.blue_jewel_add_button.clicked.connect(
            self._add_blue_jewel_condition
        )
        blue_jewel_affix_row.addWidget(self.blue_jewel_add_button)
        blue_jewel_form_layout.addLayout(blue_jewel_affix_row)

        self.blue_jewel_condition_area = QWidget()
        self.blue_jewel_condition_layout = QVBoxLayout(
            self.blue_jewel_condition_area
        )
        self.blue_jewel_condition_layout.setContentsMargins(0, 4, 0, 0)
        self.blue_jewel_condition_layout.setSpacing(5)
        blue_jewel_form_layout.addWidget(
            self.blue_jewel_condition_area
        )

        blue_jewel_note = QLabel(
            "添加词条后默认显示灰色 0–上限。可组合 ED、攻速、"
            "生命、抗性等多个条件，每条都可单独删除。"
        )
        blue_jewel_note.setObjectName("meta")
        blue_jewel_note.setWordWrap(True)
        blue_jewel_form_layout.addWidget(blue_jewel_note)
        blue_jewel_layout.addWidget(blue_jewel_form)
        blue_jewel_layout.addStretch(1)

        blue_jewel_actions = QHBoxLayout()
        self.blue_jewel_query_button = self._new_query_button()
        self.blue_jewel_query_button.setObjectName("primaryButton")
        self.blue_jewel_query_button.clicked.connect(
            self.start_blue_jewel_query
        )
        blue_jewel_actions.addWidget(self.blue_jewel_query_button)
        self.blue_jewel_cancel_button = QPushButton("取消")
        self.blue_jewel_cancel_button.setEnabled(False)
        self.blue_jewel_cancel_button.clicked.connect(
            self.cancel_query
        )
        blue_jewel_actions.addWidget(self.blue_jewel_cancel_button)
        self.blue_jewel_progress_label = QLabel("")
        self.blue_jewel_progress_label.setObjectName("status")
        blue_jewel_actions.addWidget(
            self.blue_jewel_progress_label, 1
        )
        blue_jewel_layout.addLayout(blue_jewel_actions)
        self.content_stack.addWidget(self.blue_jewel_page)
        self.blue_jewel_category_combo.currentIndexChanged.connect(
            self._refresh_blue_jewel_options
        )
        self.blue_jewel_affix_combo.currentIndexChanged.connect(
            self._refresh_blue_jewel_add_button
        )

        self.rare_jewel_page = QWidget()
        rare_jewel_layout = QVBoxLayout(self.rare_jewel_page)
        rare_jewel_layout.setContentsMargins(0, 0, 0, 0)
        rare_jewel_layout.setSpacing(10)
        rare_jewel_form, rare_jewel_form_layout = self._new_block(
            "variableBlock"
        )
        self.rare_jewel_title = QLabel("黄色亮金珠宝")
        self.rare_jewel_title.setObjectName("sectionTitle")
        rare_jewel_form_layout.addWidget(self.rare_jewel_title)
        self.rare_jewel_meta = QLabel(
            "亮金品质珠宝 · 最多4条词缀 · 主词条服务端预筛"
        )
        self.rare_jewel_meta.setObjectName("meta")
        rare_jewel_form_layout.addWidget(self.rare_jewel_meta)

        rare_jewel_category_row = QHBoxLayout()
        rare_jewel_category_row.addWidget(QLabel("词条分类"))
        self.rare_jewel_category_combo = QComboBox()
        for category in rare_jewel_query.AFFIX_GROUPS:
            self.rare_jewel_category_combo.addItem(
                category,
                category,
            )
        rare_jewel_category_row.addWidget(
            self.rare_jewel_category_combo, 1
        )
        rare_jewel_form_layout.addLayout(rare_jewel_category_row)

        rare_jewel_affix_row = QHBoxLayout()
        rare_jewel_affix_row.addWidget(QLabel("具体词条"))
        self.rare_jewel_affix_combo = QComboBox()
        rare_jewel_affix_row.addWidget(
            self.rare_jewel_affix_combo, 2
        )
        self.rare_jewel_add_button = QPushButton("确认添加")
        self.rare_jewel_add_button.clicked.connect(
            self._add_rare_jewel_condition
        )
        rare_jewel_affix_row.addWidget(self.rare_jewel_add_button)
        rare_jewel_form_layout.addLayout(rare_jewel_affix_row)

        self.rare_jewel_condition_area = QWidget()
        self.rare_jewel_condition_layout = QVBoxLayout(
            self.rare_jewel_condition_area
        )
        self.rare_jewel_condition_layout.setContentsMargins(0, 4, 0, 0)
        self.rare_jewel_condition_layout.setSpacing(5)
        rare_jewel_form_layout.addWidget(
            self.rare_jewel_condition_area
        )

        rare_jewel_note = QLabel(
            "最多组合4条词条。添加后默认显示灰色 0–上限；"
            "可筛选 ED、攻速、最小/最大伤害、抗性、恶魔/不死等组合。"
        )
        rare_jewel_note.setObjectName("meta")
        rare_jewel_note.setWordWrap(True)
        rare_jewel_form_layout.addWidget(rare_jewel_note)
        rare_jewel_layout.addWidget(rare_jewel_form)
        rare_jewel_layout.addStretch(1)

        rare_jewel_actions = QHBoxLayout()
        self.rare_jewel_query_button = self._new_query_button()
        self.rare_jewel_query_button.setObjectName("primaryButton")
        self.rare_jewel_query_button.clicked.connect(
            self.start_rare_jewel_query
        )
        rare_jewel_actions.addWidget(self.rare_jewel_query_button)
        self.rare_jewel_cancel_button = QPushButton("取消")
        self.rare_jewel_cancel_button.setEnabled(False)
        self.rare_jewel_cancel_button.clicked.connect(
            self.cancel_query
        )
        rare_jewel_actions.addWidget(self.rare_jewel_cancel_button)
        self.rare_jewel_progress_label = QLabel("")
        self.rare_jewel_progress_label.setObjectName("status")
        rare_jewel_actions.addWidget(
            self.rare_jewel_progress_label, 1
        )
        rare_jewel_layout.addLayout(rare_jewel_actions)
        self.content_stack.addWidget(self.rare_jewel_page)
        self.rare_jewel_category_combo.currentIndexChanged.connect(
            self._refresh_rare_jewel_options
        )
        self.rare_jewel_affix_combo.currentIndexChanged.connect(
            self._refresh_rare_jewel_add_button
        )

        self.blue_accessory_page = QWidget()
        blue_accessory_layout = QVBoxLayout(self.blue_accessory_page)
        blue_accessory_layout.setContentsMargins(0, 0, 0, 0)
        blue_accessory_layout.setSpacing(10)
        blue_accessory_form, blue_accessory_form_layout = self._new_block(
            "variableBlock"
        )
        self.blue_accessory_title = QLabel("蓝色魔法饰品")
        self.blue_accessory_title.setObjectName("sectionTitle")
        blue_accessory_form_layout.addWidget(self.blue_accessory_title)
        self.blue_accessory_meta = QLabel(
            "蓝色品质饰品 · 最多2条词缀 · 主词条服务端预筛"
        )
        self.blue_accessory_meta.setObjectName("meta")
        blue_accessory_form_layout.addWidget(self.blue_accessory_meta)

        blue_accessory_category_row = QHBoxLayout()
        blue_accessory_category_row.addWidget(QLabel("词条分类"))
        self.blue_accessory_category_combo = QComboBox()
        blue_accessory_category_row.addWidget(
            self.blue_accessory_category_combo, 1
        )
        blue_accessory_form_layout.addLayout(
            blue_accessory_category_row
        )

        blue_accessory_affix_row = QHBoxLayout()
        blue_accessory_affix_row.addWidget(QLabel("具体词条"))
        self.blue_accessory_affix_combo = QComboBox()
        blue_accessory_affix_row.addWidget(
            self.blue_accessory_affix_combo, 2
        )
        self.blue_accessory_add_button = QPushButton("确认添加")
        self.blue_accessory_add_button.clicked.connect(
            self._add_blue_accessory_condition
        )
        blue_accessory_affix_row.addWidget(
            self.blue_accessory_add_button
        )
        blue_accessory_form_layout.addLayout(blue_accessory_affix_row)

        self.blue_accessory_condition_area = QWidget()
        self.blue_accessory_condition_layout = QVBoxLayout(
            self.blue_accessory_condition_area
        )
        self.blue_accessory_condition_layout.setContentsMargins(0, 4, 0, 0)
        self.blue_accessory_condition_layout.setSpacing(5)
        blue_accessory_form_layout.addWidget(
            self.blue_accessory_condition_area
        )

        self.blue_accessory_note = blue_accessory_note = QLabel(
            "蓝色魔法饰品最多组合2条词缀。戒指关注 FCR、法力、"
            "全抗、MF、属性与双吸；项链还会开放技能树和职业全技能。"
        )
        blue_accessory_note.setObjectName("meta")
        blue_accessory_note.setWordWrap(True)
        blue_accessory_form_layout.addWidget(blue_accessory_note)
        blue_accessory_layout.addWidget(blue_accessory_form)
        blue_accessory_layout.addStretch(1)

        blue_accessory_actions = QHBoxLayout()
        self.blue_accessory_query_button = self._new_query_button()
        self.blue_accessory_query_button.setObjectName("primaryButton")
        self.blue_accessory_query_button.clicked.connect(
            self.start_blue_accessory_query
        )
        blue_accessory_actions.addWidget(
            self.blue_accessory_query_button
        )
        self.blue_accessory_cancel_button = QPushButton("取消")
        self.blue_accessory_cancel_button.setEnabled(False)
        self.blue_accessory_cancel_button.clicked.connect(
            self.cancel_query
        )
        blue_accessory_actions.addWidget(
            self.blue_accessory_cancel_button
        )
        self.blue_accessory_progress_label = QLabel("")
        self.blue_accessory_progress_label.setObjectName("status")
        blue_accessory_actions.addWidget(
            self.blue_accessory_progress_label, 1
        )
        blue_accessory_layout.addLayout(blue_accessory_actions)
        self.content_stack.addWidget(self.blue_accessory_page)
        self.blue_accessory_category_combo.currentIndexChanged.connect(
            self._refresh_blue_accessory_options
        )
        self.blue_accessory_affix_combo.currentIndexChanged.connect(
            self._refresh_blue_accessory_add_button
        )

        self.blue_armor_page = QWidget()
        blue_armor_layout = QVBoxLayout(self.blue_armor_page)
        blue_armor_layout.setContentsMargins(0, 0, 0, 0)
        blue_armor_layout.setSpacing(10)
        blue_armor_form, blue_armor_form_layout = self._new_block(
            "variableBlock"
        )
        self.blue_armor_title = QLabel("蓝色魔法装备")
        self.blue_armor_title.setObjectName("sectionTitle")
        blue_armor_form_layout.addWidget(self.blue_armor_title)
        self.blue_armor_meta = QLabel(
            "底材 + 孔数 + 防御 + 最多2条词缀 · 跟随全局区服"
        )
        self.blue_armor_meta.setObjectName("meta")
        blue_armor_form_layout.addWidget(self.blue_armor_meta)

        blue_armor_base_row = QHBoxLayout()
        blue_armor_base_row.addWidget(QLabel("底材"))
        self.blue_armor_base_combo = QComboBox()
        blue_armor_base_row.addWidget(self.blue_armor_base_combo, 2)
        blue_armor_base_row.addWidget(QLabel("孔数"))
        self.blue_armor_socket_combo = QComboBox()
        self.blue_armor_socket_combo.addItem("不限", None)
        for sockets in range(5):
            self.blue_armor_socket_combo.addItem(
                f"{sockets}孔",
                sockets,
            )
        blue_armor_base_row.addWidget(self.blue_armor_socket_combo, 1)
        blue_armor_base_row.addWidget(QLabel("形态")); self.blue_armor_form_combo=QComboBox()
        self.blue_armor_form_combo.addItem("不限","");self.blue_armor_form_combo.addItem("有形","有形");self.blue_armor_form_combo.addItem("无形","无形")
        blue_armor_base_row.addWidget(self.blue_armor_form_combo,1)
        blue_armor_form_layout.addLayout(blue_armor_base_row)

        blue_armor_defense_row = QHBoxLayout()
        blue_armor_defense_row.addWidget(QLabel("防御"))
        self.blue_armor_defense_min = QLineEdit()
        self.blue_armor_defense_min.setPlaceholderText("最小")
        self.blue_armor_defense_min.setValidator(
            QIntValidator(0, 9999, self.blue_armor_defense_min)
        )
        blue_armor_defense_row.addWidget(
            self.blue_armor_defense_min, 1
        )
        blue_armor_defense_row.addWidget(QLabel("–"))
        self.blue_armor_defense_max = QLineEdit()
        self.blue_armor_defense_max.setPlaceholderText("最大")
        self.blue_armor_defense_max.setValidator(
            QIntValidator(0, 9999, self.blue_armor_defense_max)
        )
        blue_armor_defense_row.addWidget(
            self.blue_armor_defense_max, 1
        )
        blue_armor_form_layout.addLayout(blue_armor_defense_row)

        blue_armor_category_row = QHBoxLayout()
        blue_armor_category_row.addWidget(QLabel("词条分类"))
        self.blue_armor_category_combo = QComboBox()
        blue_armor_category_row.addWidget(
            self.blue_armor_category_combo, 1
        )
        blue_armor_form_layout.addLayout(blue_armor_category_row)

        blue_armor_affix_row = QHBoxLayout()
        blue_armor_affix_row.addWidget(QLabel("具体词条"))
        self.blue_armor_affix_combo = QComboBox()
        blue_armor_affix_row.addWidget(
            self.blue_armor_affix_combo, 2
        )
        self.blue_armor_add_button = QPushButton("确认添加")
        self.blue_armor_add_button.clicked.connect(
            self._add_blue_armor_condition
        )
        blue_armor_affix_row.addWidget(self.blue_armor_add_button)
        blue_armor_form_layout.addLayout(blue_armor_affix_row)

        self.blue_armor_condition_area = QWidget()
        self.blue_armor_condition_layout = QVBoxLayout(
            self.blue_armor_condition_area
        )
        self.blue_armor_condition_layout.setContentsMargins(0, 4, 0, 0)
        self.blue_armor_condition_layout.setSpacing(5)
        blue_armor_form_layout.addWidget(self.blue_armor_condition_area)

        blue_armor_note = QLabel(
            "胸甲重点：4孔生命甲、24FHR稳定甲、75毒缩甲、减需甲。"
            "盾牌重点：珠宝匠偏向盾、圣骑士45全抗盾、减需盾。"
        )
        blue_armor_note.setObjectName("meta")
        blue_armor_note.setWordWrap(True)
        blue_armor_form_layout.addWidget(blue_armor_note)
        blue_armor_layout.addWidget(blue_armor_form)
        blue_armor_layout.addStretch(1)

        blue_armor_actions = QHBoxLayout()
        self.blue_armor_query_button = self._new_query_button()
        self.blue_armor_query_button.setObjectName("primaryButton")
        self.blue_armor_query_button.clicked.connect(
            self.start_blue_armor_query
        )
        blue_armor_actions.addWidget(self.blue_armor_query_button)
        self.blue_armor_cancel_button = QPushButton("取消")
        self.blue_armor_cancel_button.setEnabled(False)
        self.blue_armor_cancel_button.clicked.connect(self.cancel_query)
        blue_armor_actions.addWidget(self.blue_armor_cancel_button)
        self.blue_armor_progress_label = QLabel("")
        self.blue_armor_progress_label.setObjectName("status")
        blue_armor_actions.addWidget(
            self.blue_armor_progress_label, 1
        )
        blue_armor_layout.addLayout(blue_armor_actions)
        self.content_stack.addWidget(self.blue_armor_page)
        self.blue_armor_category_combo.currentIndexChanged.connect(
            self._refresh_blue_armor_options
        )
        self.blue_armor_affix_combo.currentIndexChanged.connect(
            self._refresh_blue_armor_add_button
        )

        self.blue_helmet_page = QWidget()
        blue_helmet_layout = QVBoxLayout(self.blue_helmet_page)
        blue_helmet_layout.setContentsMargins(0, 0, 0, 0)
        blue_helmet_layout.setSpacing(10)
        blue_helmet_form, blue_helmet_form_layout = self._new_block(
            "variableBlock"
        )
        self.blue_helmet_title = QLabel("蓝色魔法头盔")
        self.blue_helmet_title.setObjectName("sectionTitle")
        blue_helmet_form_layout.addWidget(self.blue_helmet_title)
        self.blue_helmet_meta = QLabel(
            "底材 + 孔数 + 最多2条词缀 · 跟随全局区服"
        )
        self.blue_helmet_meta.setObjectName("meta")
        blue_helmet_form_layout.addWidget(self.blue_helmet_meta)

        blue_helmet_base_row = QHBoxLayout()
        blue_helmet_base_row.addWidget(QLabel("底材"))
        self.blue_helmet_base_combo = QComboBox()
        blue_helmet_base_row.addWidget(self.blue_helmet_base_combo, 2)
        blue_helmet_base_row.addWidget(QLabel("孔数"))
        self.blue_helmet_socket_combo = QComboBox()
        self.blue_helmet_socket_combo.addItem("不限", None)
        for sockets in range(4):
            self.blue_helmet_socket_combo.addItem(
                f"{sockets}孔",
                sockets,
            )
        blue_helmet_base_row.addWidget(self.blue_helmet_socket_combo, 1)
        blue_helmet_base_row.addWidget(QLabel("形态")); self.blue_helmet_form_combo=QComboBox()
        self.blue_helmet_form_combo.addItem("不限","");self.blue_helmet_form_combo.addItem("有形","有形");self.blue_helmet_form_combo.addItem("无形","无形")
        blue_helmet_base_row.addWidget(self.blue_helmet_form_combo,1)
        blue_helmet_form_layout.addLayout(blue_helmet_base_row)

        blue_helmet_category_row = QHBoxLayout()
        blue_helmet_category_row.addWidget(QLabel("词条分类"))
        self.blue_helmet_category_combo = QComboBox()
        blue_helmet_category_row.addWidget(
            self.blue_helmet_category_combo, 1
        )
        blue_helmet_form_layout.addLayout(blue_helmet_category_row)

        self.blue_helmet_skill_tree_container = QWidget()
        blue_helmet_skill_tree_row = QHBoxLayout(self.blue_helmet_skill_tree_container)
        blue_helmet_skill_tree_row.setContentsMargins(0, 0, 0, 0)
        blue_helmet_skill_tree_row.addWidget(QLabel("技能系"))
        self.blue_helmet_skill_tree_combo = QComboBox()
        blue_helmet_skill_tree_row.addWidget(self.blue_helmet_skill_tree_combo, 1)
        blue_helmet_form_layout.addWidget(self.blue_helmet_skill_tree_container)
        self.blue_helmet_skill_tree_container.hide()
        self.blue_helmet_skill_tree_combo.currentIndexChanged.connect(self._refresh_blue_helmet_options)

        blue_helmet_affix_row = QHBoxLayout()
        blue_helmet_affix_row.addWidget(QLabel("具体词条"))
        self.blue_helmet_affix_combo = QComboBox()
        blue_helmet_affix_row.addWidget(
            self.blue_helmet_affix_combo, 2
        )
        self.blue_helmet_add_button = QPushButton("确认添加")
        self.blue_helmet_add_button.clicked.connect(
            self._add_blue_helmet_condition
        )
        blue_helmet_affix_row.addWidget(self.blue_helmet_add_button)
        blue_helmet_form_layout.addLayout(blue_helmet_affix_row)

        self.blue_helmet_condition_area = QWidget()
        self.blue_helmet_condition_layout = QVBoxLayout(
            self.blue_helmet_condition_area
        )
        self.blue_helmet_condition_layout.setContentsMargins(0, 4, 0, 0)
        self.blue_helmet_condition_layout.setSpacing(5)
        blue_helmet_form_layout.addWidget(
            self.blue_helmet_condition_area
        )

        blue_helmet_note = QLabel(
            "头环重点：技能树/职业全技能 + 20FCR、30高跑、全抗、生命。"
            "通用头重点：珠宝匠3孔 + 生命、属性、减需、毒缩。"
        )
        blue_helmet_note.setObjectName("meta")
        blue_helmet_note.setWordWrap(True)
        blue_helmet_form_layout.addWidget(blue_helmet_note)
        blue_helmet_layout.addWidget(blue_helmet_form)
        blue_helmet_layout.addStretch(1)

        blue_helmet_actions = QHBoxLayout()
        self.blue_helmet_query_button = self._new_query_button()
        self.blue_helmet_query_button.setObjectName("primaryButton")
        self.blue_helmet_query_button.clicked.connect(
            self.start_blue_helmet_query
        )
        blue_helmet_actions.addWidget(self.blue_helmet_query_button)
        self.blue_helmet_cancel_button = QPushButton("取消")
        self.blue_helmet_cancel_button.setEnabled(False)
        self.blue_helmet_cancel_button.clicked.connect(self.cancel_query)
        blue_helmet_actions.addWidget(self.blue_helmet_cancel_button)
        self.blue_helmet_progress_label = QLabel("")
        self.blue_helmet_progress_label.setObjectName("status")
        blue_helmet_actions.addWidget(
            self.blue_helmet_progress_label, 1
        )
        blue_helmet_layout.addLayout(blue_helmet_actions)
        self.content_stack.addWidget(self.blue_helmet_page)
        self.blue_helmet_category_combo.currentIndexChanged.connect(
            self._refresh_blue_helmet_options
        )
        self.blue_helmet_affix_combo.currentIndexChanged.connect(
            self._refresh_blue_helmet_add_button
        )

        self.blue_weapon_page = QWidget()
        blue_weapon_layout = QVBoxLayout(self.blue_weapon_page)
        blue_weapon_layout.setContentsMargins(0, 0, 0, 0)
        blue_weapon_form, blue_weapon_form_layout = self._new_block("variableBlock")
        self.blue_weapon_title = QLabel("蓝色魔法武器")
        self.blue_weapon_title.setObjectName("sectionTitle")
        blue_weapon_form_layout.addWidget(self.blue_weapon_title)
        self.blue_weapon_meta = QLabel("子类 + 底材 + 孔数 + 最多2条词缀 · 跟随全局区服")
        self.blue_weapon_meta.setObjectName("meta")
        blue_weapon_form_layout.addWidget(self.blue_weapon_meta)
        blue_weapon_base_row = QHBoxLayout()
        blue_weapon_base_row.addWidget(QLabel("底材"))
        self.blue_weapon_base_combo = QComboBox()
        blue_weapon_base_row.addWidget(self.blue_weapon_base_combo, 2)
        self.blue_weapon_socket_label = QLabel("孔数")
        blue_weapon_base_row.addWidget(self.blue_weapon_socket_label)
        self.blue_weapon_socket_combo = QComboBox()
        self.blue_weapon_socket_combo.addItem("不限", None)
        for sockets in range(7):
            self.blue_weapon_socket_combo.addItem(f"{sockets}孔", sockets)
        blue_weapon_base_row.addWidget(self.blue_weapon_socket_combo, 1)
        blue_weapon_base_row.addWidget(QLabel("形态")); self.blue_weapon_form_combo=QComboBox()
        self.blue_weapon_form_combo.addItem("不限","");self.blue_weapon_form_combo.addItem("有形","有形");self.blue_weapon_form_combo.addItem("无形","无形")
        blue_weapon_base_row.addWidget(self.blue_weapon_form_combo,1)
        blue_weapon_form_layout.addLayout(blue_weapon_base_row)
        blue_weapon_category_row = QHBoxLayout()
        blue_weapon_category_row.addWidget(QLabel("词条分类"))
        self.blue_weapon_category_combo = QComboBox()
        for category in blue_weapon_query.STAT_CATEGORIES:
            self.blue_weapon_category_combo.addItem(category, category)
        blue_weapon_category_row.addWidget(self.blue_weapon_category_combo, 1)
        blue_weapon_form_layout.addLayout(blue_weapon_category_row)
        self.blue_weapon_claw_tree_container = QWidget()
        blue_weapon_claw_tree_row = QHBoxLayout(
            self.blue_weapon_claw_tree_container
        )
        blue_weapon_claw_tree_row.setContentsMargins(0, 0, 0, 0)
        blue_weapon_claw_tree_row.addWidget(QLabel("技能系"))
        self.blue_weapon_claw_tree_combo = QComboBox()
        self.blue_weapon_claw_tree_combo.addItem("选择技能系…", "")
        for tree, _skills in claw_query.SKILL_TREES:
            self.blue_weapon_claw_tree_combo.addItem(tree, tree)
        blue_weapon_claw_tree_row.addWidget(
            self.blue_weapon_claw_tree_combo, 1
        )
        blue_weapon_form_layout.addWidget(
            self.blue_weapon_claw_tree_container
        )
        self.blue_weapon_claw_tree_container.setVisible(False)
        blue_weapon_affix_row = QHBoxLayout()
        blue_weapon_affix_row.addWidget(QLabel("具体词条"))
        self.blue_weapon_affix_combo = QComboBox()
        blue_weapon_affix_row.addWidget(self.blue_weapon_affix_combo, 2)
        self.blue_weapon_add_button = QPushButton("确认添加")
        self.blue_weapon_add_button.clicked.connect(self._add_blue_weapon_condition)
        blue_weapon_affix_row.addWidget(self.blue_weapon_add_button)
        blue_weapon_form_layout.addLayout(blue_weapon_affix_row)
        self.blue_weapon_condition_area = QWidget()
        self.blue_weapon_condition_layout = QVBoxLayout(self.blue_weapon_condition_area)
        self.blue_weapon_condition_layout.setContentsMargins(0, 4, 0, 0)
        blue_weapon_form_layout.addWidget(self.blue_weapon_condition_area)
        note = QLabel("技能树最高+3，职业全技能最高+2；法球、爪子、标枪、术士匕首、法杖/手杖和战吼武器为重点子类。")
        note.setObjectName("meta")
        note.setWordWrap(True)
        blue_weapon_form_layout.addWidget(note)
        blue_weapon_layout.addWidget(blue_weapon_form)
        blue_weapon_layout.addStretch(1)
        actions = QHBoxLayout()
        self.blue_weapon_query_button = self._new_query_button()
        self.blue_weapon_query_button.setObjectName("primaryButton")
        self.blue_weapon_query_button.clicked.connect(self.start_blue_weapon_query)
        actions.addWidget(self.blue_weapon_query_button)
        self.blue_weapon_cancel_button = QPushButton("取消")
        self.blue_weapon_cancel_button.setEnabled(False)
        self.blue_weapon_cancel_button.clicked.connect(self.cancel_query)
        actions.addWidget(self.blue_weapon_cancel_button)
        self.blue_weapon_progress_label = QLabel("")
        actions.addWidget(self.blue_weapon_progress_label, 1)
        blue_weapon_layout.addLayout(actions)
        self.content_stack.addWidget(self.blue_weapon_page)
        self.blue_weapon_base_combo.currentIndexChanged.connect(self._blue_base_changed)
        self.blue_weapon_category_combo.currentIndexChanged.connect(self._refresh_blue_weapon_options)
        self.blue_weapon_claw_tree_combo.currentIndexChanged.connect(
            self._refresh_blue_weapon_options
        )
        self.blue_weapon_affix_combo.currentIndexChanged.connect(self._refresh_blue_weapon_add_button)

        self.yellow_accessory_page = QWidget()
        yellow_layout = QVBoxLayout(self.yellow_accessory_page)
        yellow_form, yellow_form_layout = self._new_block("variableBlock")
        self.yellow_accessory_title = QLabel("黄色亮金饰品")
        self.yellow_accessory_title.setObjectName("sectionTitle")
        yellow_form_layout.addWidget(self.yellow_accessory_title)
        self.yellow_accessory_meta = QLabel("最多6条稀有词缀 · 跟随全局区服")
        self.yellow_accessory_meta.setObjectName("meta")
        yellow_form_layout.addWidget(self.yellow_accessory_meta)
        self.yellow_accessory_base_area = QWidget()
        base_row = QHBoxLayout(self.yellow_accessory_base_area)
        base_row.setContentsMargins(0, 0, 0, 0)
        base_row.addWidget(QLabel("底材"))
        self.yellow_accessory_base_combo = QComboBox(); base_row.addWidget(self.yellow_accessory_base_combo, 2)
        self.yellow_accessory_socket_label = QLabel("孔数"); base_row.addWidget(self.yellow_accessory_socket_label); self.yellow_accessory_socket_combo = QComboBox()
        self.yellow_accessory_socket_combo.addItem("不限",None)
        for sockets in range(7): self.yellow_accessory_socket_combo.addItem(f"{sockets}孔",sockets)
        base_row.addWidget(self.yellow_accessory_socket_combo,1)
        base_row.addWidget(QLabel("形态")); self.yellow_accessory_form_combo=QComboBox()
        self.yellow_accessory_form_combo.addItem("不限","");self.yellow_accessory_form_combo.addItem("有形","有形");self.yellow_accessory_form_combo.addItem("无形","无形")
        base_row.addWidget(self.yellow_accessory_form_combo,1)
        yellow_form_layout.addWidget(self.yellow_accessory_base_area)
        row = QHBoxLayout(); row.addWidget(QLabel("词条分类"))
        self.yellow_accessory_category_combo = QComboBox()
        row.addWidget(self.yellow_accessory_category_combo, 1); yellow_form_layout.addLayout(row)
        self.yellow_accessory_claw_tree_container = QWidget()
        yellow_claw_tree_row = QHBoxLayout(
            self.yellow_accessory_claw_tree_container
        )
        yellow_claw_tree_row.setContentsMargins(0, 0, 0, 0)
        yellow_claw_tree_row.addWidget(QLabel("技能系"))
        self.yellow_accessory_claw_tree_combo = QComboBox()
        self.yellow_accessory_claw_tree_combo.addItem("选择技能系…", "")
        for tree, _skills in claw_query.SKILL_TREES:
            self.yellow_accessory_claw_tree_combo.addItem(tree, tree)
        yellow_claw_tree_row.addWidget(
            self.yellow_accessory_claw_tree_combo, 1
        )
        yellow_form_layout.addWidget(
            self.yellow_accessory_claw_tree_container
        )
        self.yellow_accessory_claw_tree_container.setVisible(False)
        row = QHBoxLayout(); row.addWidget(QLabel("具体词条"))
        self.yellow_accessory_affix_combo = QComboBox(); row.addWidget(self.yellow_accessory_affix_combo, 2)
        self.yellow_accessory_add_button = QPushButton("确认添加")
        self.yellow_accessory_add_button.clicked.connect(self._add_yellow_accessory_condition)
        row.addWidget(self.yellow_accessory_add_button); yellow_form_layout.addLayout(row)
        self.yellow_accessory_condition_area = QWidget()
        self.yellow_accessory_condition_layout = QVBoxLayout(self.yellow_accessory_condition_area)
        self.yellow_accessory_condition_layout.setContentsMargins(0,4,0,0)
        yellow_form_layout.addWidget(self.yellow_accessory_condition_area)
        yellow_layout.addWidget(yellow_form); yellow_layout.addStretch(1)
        actions = QHBoxLayout()
        self.yellow_accessory_query_button = self._new_query_button(); self.yellow_accessory_query_button.setObjectName("primaryButton")
        self.yellow_accessory_query_button.clicked.connect(self.start_yellow_accessory_query)
        actions.addWidget(self.yellow_accessory_query_button)
        self.yellow_accessory_cancel_button = QPushButton("取消"); self.yellow_accessory_cancel_button.setEnabled(False)
        self.yellow_accessory_cancel_button.clicked.connect(self.cancel_query); actions.addWidget(self.yellow_accessory_cancel_button)
        self.yellow_accessory_progress_label = QLabel(""); actions.addWidget(self.yellow_accessory_progress_label, 1)
        yellow_layout.addLayout(actions); self.content_stack.addWidget(self.yellow_accessory_page)
        self.yellow_accessory_base_combo.currentIndexChanged.connect(self._yellow_base_changed)
        self.yellow_accessory_category_combo.currentIndexChanged.connect(self._refresh_yellow_accessory_options)
        self.yellow_accessory_claw_tree_combo.currentIndexChanged.connect(
            self._refresh_yellow_accessory_options
        )
        self.yellow_accessory_affix_combo.currentIndexChanged.connect(self._refresh_yellow_accessory_add_button)

        self.result_page = QWidget()
        result_layout = QVBoxLayout(self.result_page)
        result_layout.setContentsMargins(0, 0, 0, 0)
        result_layout.setSpacing(8)
        result_header = QFrame()
        result_header.setObjectName("sectionHeader")
        result_head_outer = QVBoxLayout(result_header)
        result_head_outer.setContentsMargins(12, 8, 12, 8)
        result_head_outer.setSpacing(4)
        result_head = QHBoxLayout()
        result_head_outer.addLayout(result_head)
        self.result_heading = QLabel("挂单结果")
        self.result_heading.setObjectName("sectionTitle")
        self.result_heading.setTextFormat(Qt.TextFormat.PlainText)
        self.result_heading.setWordWrap(True)
        result_head.addWidget(self.result_heading, 1)
        self.result_meta = QLabel("")
        self.result_meta.setObjectName("meta")
        self.result_meta.setWordWrap(True)
        self.result_meta.setTextFormat(Qt.TextFormat.PlainText)
        result_head_outer.addWidget(self.result_meta)
        self.result_cancel_button = QPushButton("取消查询")
        self.result_cancel_button.clicked.connect(self.cancel_query)
        self.result_cancel_button.hide()
        result_head.addWidget(self.result_cancel_button)
        self.report_button = QPushButton("反馈异常")
        self.report_button.setToolTip("选中一条挂单导出本地报告；无选择时仅导出查询概况")
        self.report_button.setEnabled(False)
        self.report_button.clicked.connect(self.export_query_report)
        result_head.addWidget(self.report_button)
        self.back_button = QPushButton("返回调整条件")
        self.back_button.clicked.connect(self.show_detail_view)
        result_head.addWidget(self.back_button)
        result_layout.addWidget(result_header)

        self.results = result_view.ResultView(self._describe_row, self.open_selected_listing)
        self.result_tabs = self.results.tabs
        self.result_tables = self.results.tables
        result_layout.addWidget(self.results, 1)
        self.content_stack.addWidget(self.result_page)

        footer_frame = QFrame()
        footer_frame.setObjectName("footerBar")
        footer = QHBoxLayout(footer_frame)
        footer.setContentsMargins(10, 6, 10, 6)
        footer.setSpacing(8)
        self.footer_status = QLabel("")
        self.footer_status.setObjectName("meta")
        footer.addWidget(self.footer_status, 1)
        self.verify_button = QPushButton("完成验证并继续")
        self.verify_button.setObjectName("utilityButton")
        self.verify_button.setVisible(False)
        self.verify_button.clicked.connect(self.complete_verification)
        footer.addWidget(self.verify_button)
        self.open_listing_button = open_button = QPushButton("打开选中挂单")
        open_button.clicked.connect(self.open_selected_listing)
        footer.addWidget(open_button)
        right_layout.addWidget(footer_frame)

        self._normalize_interface()
        self.editor_scrolls = {}
        for index in range(self.content_stack.count()):
            page = self.content_stack.widget(index)
            if page is self.result_page:
                continue
            self.editor_scrolls[page] = window_layout.install_editor_scroll(page, self._query_buttons)
            window_layout.normalize_combos(page)
        self.main_splitter.splitterMoved.connect(self._update_shell_density)
        self._update_shell_density()

        self.setStyleSheet("""
            QMainWindow, QWidget#appRoot { background: #ebe7dd; color: #24231f; }
            QWidget { color: #24231f; font-size: 9pt; }
            QFrame#topBar, QFrame#detailHeader, QFrame#sectionHeader,
            QFrame#footerBar, QFrame#editorActions, QWidget#sidePanel {
                background: #fffdf8;
                border: 1px solid #d8d0c2;
                border-radius: 8px;
            }
            QWidget#sidePanel { border-color: #d2c8b8; }
            QLabel#appTitle { font-size: 22px; font-weight: 700; color: #7b2f20; }
            QLabel#subtitle, QLabel#meta, QLabel#status { color: #6d675c; }
            QLabel#panelTitle { font-size: 13px; font-weight: 700; color: #5f2a20; }
            QLabel#panelSubTitle {
                font-size: 10pt;
                font-weight: 700;
                color: #4f493f;
            }
            QLabel#fieldLabel { color: #595249; font-weight: 600; }
            QLabel#detailTitle { font-size: 20px; font-weight: 700; color: #342f28; }
            QLabel#sectionTitle { font-size: 14px; font-weight: 700; color: #5f2a20; }
            QTreeWidget, QTableWidget {
                background: #fffdf8;
                alternate-background-color: #f8f5ee;
                border: 1px solid #d8d0c2;
                border-radius: 6px;
                outline: none;
            }
            QTreeWidget::item { min-height: 25px; padding: 3px 5px; }
            QTreeWidget::item:hover { background: #f1e8dc; }
            QTreeWidget::item:selected { background: #7b2f20; color: white; }
            QHeaderView::section {
                background: #eee8dc;
                color: #4b453c;
                border: none;
                border-bottom: 1px solid #d8d0c2;
                padding: 6px 8px;
                font-weight: 600;
            }
            QLineEdit, QComboBox {
                background: #fffdf8;
                border: 1px solid #cfc5b5;
                border-radius: 5px;
                min-height: 26px;
                padding: 3px 8px;
                selection-background-color: #7b2f20;
            }
            QLineEdit { placeholder-text-color: #948c81; }
            QLineEdit:focus, QComboBox:focus {
                border: 1px solid #9b5a45;
                background: #ffffff;
            }
            QLineEdit:disabled, QComboBox:disabled {
                color: #999185;
                background: #eeeae2;
                border-color: #ddd6ca;
            }
            QComboBox::drop-down {
                width: 22px;
                border-left: 1px solid #ded6ca;
            }
            QComboBox QAbstractItemView {
                background: #fffdf8;
                border: 1px solid #cfc5b5;
                selection-background-color: #7b2f20;
                selection-color: white;
            }
            QPushButton {
                background: #e8e0d3;
                border: 1px solid #c8bdaa;
                border-radius: 6px;
                min-height: 27px;
                padding: 4px 13px;
            }
            QPushButton:hover { background: #ddd2c1; }
            QPushButton:pressed { background: #d3c6b4; }
            QPushButton:disabled {
                color: #a49c90;
                background: #efebe4;
                border-color: #ddd6cb;
            }
            QPushButton#qualityChip {
                min-height: 24px;
                padding: 3px 11px;
                background: #fffdf8;
                border: 1px solid #c8bdaa;
            }
            QPushButton#qualityChip:checked {
                background: #7b2f20;
                color: white;
                border-color: #7b2f20;
            }
            QPushButton#primaryButton {
                background: #7b2f20;
                color: white;
                border: none;
                font-weight: 700;
                min-width: 104px;
                padding: 6px 18px;
            }
            QPushButton#primaryButton:hover { background: #8c3a29; }
            QPushButton#primaryButton:pressed { background: #68271b; }
            QPushButton#primaryButton:disabled {
                color: #c9bdb4;
                background: #9b766b;
                border: none;
            }
            QPushButton#cancelButton {
                min-width: 64px;
                background: #f5f0e8;
            }
            QPushButton#addButton, QPushButton#utilityButton,
            QPushButton#secondaryButton {
                background: #f7f2e9;
            }
            QPushButton#addButton:hover, QPushButton#utilityButton:hover,
            QPushButton#secondaryButton:hover {
                background: #eee5d8;
            }
            QPushButton#conditionRemoveButton {
                background: transparent;
                border: none;
                border-radius: 14px;
                color: #2f6f95;
                font-size: 18px;
                font-weight: 600;
                min-width: 28px;
                max-width: 28px;
                min-height: 28px;
                max-height: 28px;
                padding: 0;
            }
            QPushButton#conditionRemoveButton:hover {
                background: #e3eef5;
                color: #1f5878;
            }
            QPushButton#conditionRemoveButton:pressed {
                background: #cadde8;
                color: #173f56;
            }
            QLabel#skillConditionName { font-weight: 600; }
            QLabel#rangeSeparator {
                color: #746c61;
                padding: 0 2px;
            }
            QFrame#fixedBlock {
                background: #f8efe5;
                border: 1px solid #ead9c6;
                border-radius: 7px;
            }
            QFrame#variableBlock {
                background: #eff3e8;
                border: 1px solid #d9e1cf;
                border-radius: 7px;
            }
            QFrame#mutexBlock {
                background: #f6f0dc;
                border: 1px solid #e5dab9;
                border-radius: 7px;
            }
            QFrame#stateBlock {
                background: #edf1f3;
                border: 1px solid #d6dfe3;
                border-radius: 7px;
            }
            QFrame#setBonusBlock {
                background: #eaf4e7;
                border: 1px solid #cfe0c8;
                border-radius: 7px;
            }
            QFrame#runewordBaseBlock {
                background: #edf1f3;
                border: 1px solid #d1dce0;
                border-radius: 7px;
            }
            QFrame#runewordGroup {
                background: #f1ede4;
                border: 1px solid #ddd4c5;
                border-radius: 8px;
            }
            QFrame#runewordVariableBlock {
                background: #eff3e8;
                border: 1px solid #d9e1cf;
                border-radius: 7px;
            }
            QFrame#runewordFixedBlock {
                background: #f8efe5;
                border: 1px solid #ead9c6;
                border-radius: 7px;
            }
            QCheckBox { spacing: 7px; }
            QTabWidget::pane {
                border: 1px solid #d8d0c2;
                border-radius: 7px;
                background: #fffdf8;
                top: -1px;
            }
            QTabBar::tab {
                min-height: 26px;
                padding: 4px 14px;
                margin-right: 2px;
                background: #e8e0d3;
                border: 1px solid #d1c6b5;
                border-bottom: none;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
            }
            QTabBar::tab:selected {
                background: #fffdf8;
                color: #7b2f20;
                font-weight: 600;
            }
            QSplitter::handle { background: #d5cbbd; border-radius: 3px; }
            QSplitter::handle:hover { background: #a99580; }
            QScrollArea#editorScroll, QWidget#editorBody { background: transparent; }
            QScrollBar:vertical {
                background: transparent;
                width: 10px;
                margin: 2px;
            }
            QScrollBar::handle:vertical {
                background: #cfc5b5;
                border-radius: 4px;
                min-height: 28px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0;
            }
        """)

    def _update_shell_density(self, *_args):
        if not hasattr(self, "header_subtitle"):
            return
        self.header_subtitle.setVisible(self.width() >= 1330)
        self.sidebar_hint.setVisible(self.main_splitter.sizes()[0] >= 345)

    def eventFilter(self, watched, event):
        if watched is getattr(self, "sidebar_panel", None) and event.type() == QEvent.Type.Resize:
            self.sidebar_hint.setVisible(event.size().width() >= 345)
        return super().eventFilter(watched, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_shell_density()

    def _normalize_interface(self) -> None:
        """Apply shared sizing and action semantics across all editor pages."""
        for index in range(self.content_stack.count()):
            page = self.content_stack.widget(index)
            layout = page.layout()
            if layout is not None:
                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(8)

        for button in self.findChildren(QPushButton):
            text = button.text().strip()
            if text == "开始查价":
                button.setObjectName("primaryButton")
                button.setMinimumWidth(104)
            elif text == "取消":
                button.setObjectName("cancelButton")
                button.setMinimumWidth(64)
            elif text == "确认添加":
                button.setObjectName("addButton")
                button.setMinimumWidth(82)
            elif text == "打开选中挂单":
                button.setObjectName("utilityButton")
            elif text.startswith("返回"):
                button.setObjectName("secondaryButton")
            button.setCursor(Qt.CursorShape.PointingHandCursor)

        self._normalize_line_edits(self)
        for attribute in (
            "set_item_title", "set_item_meta",
            "runeword_title", "runeword_meta",
            "helmet_runeword_title", "helmet_runeword_meta",
            "body_runeword_title", "body_runeword_meta",
            "weapon_runeword_title", "weapon_runeword_meta",
            "currency_title", "currency_meta",
            "grand_charm_title", "grand_charm_meta",
            "small_charm_title", "small_charm_meta",
            "blue_jewel_title", "blue_jewel_meta",
            "rare_jewel_title", "rare_jewel_meta",
            "blue_accessory_title", "blue_accessory_meta",
            "blue_armor_title", "blue_armor_meta",
            "blue_helmet_title", "blue_helmet_meta",
            "blue_weapon_title", "blue_weapon_meta",
            "yellow_accessory_title", "yellow_accessory_meta",
        ):
            label = getattr(self, attribute, None)
            if label is not None:
                label.setVisible(False)

    @staticmethod
    def _group_runeword_page(
        page_layout: QVBoxLayout,
        base_frame: QFrame,
        base_layout: QVBoxLayout,
        variable_area: QWidget,
        fixed_frame: QFrame,
    ) -> None:
        """Split a runeword editor into base, variable, and fixed sections."""
        base_frame.setObjectName("runewordBaseBlock")
        base_title = QLabel("底材信息")
        base_title.setObjectName("panelSubTitle")
        base_layout.insertWidget(0, base_title)
        base_layout.removeWidget(variable_area)

        page_layout.removeWidget(fixed_frame)
        group = QFrame()
        group.setObjectName("runewordGroup")
        group_layout = QVBoxLayout(group)
        group_layout.setContentsMargins(8, 8, 8, 8)
        group_layout.setSpacing(6)

        variable_panel = QFrame()
        variable_panel.setObjectName("runewordVariableBlock")
        variable_layout = QVBoxLayout(variable_panel)
        variable_layout.setContentsMargins(12, 9, 12, 9)
        variable_layout.setSpacing(5)
        variable_title = QLabel("可变词条 · 填写最小值 / 最大值")
        variable_title.setObjectName("panelSubTitle")
        variable_layout.addWidget(variable_title)
        variable_layout.addWidget(variable_area)

        fixed_frame.setObjectName("runewordFixedBlock")
        fixed_title = QLabel("固定词条")
        fixed_title.setObjectName("panelSubTitle")
        fixed_layout = fixed_frame.layout()
        if fixed_layout is not None:
            fixed_layout.insertWidget(0, fixed_title)

        group_layout.addWidget(variable_panel)
        group_layout.addWidget(fixed_frame)
        page_layout.insertWidget(1, group)

    @staticmethod
    def _normalize_line_edits(widget: QWidget) -> None:
        window_layout.normalize_combos(widget)
        placeholder_color = QColor("#948c81")
        for edit in widget.findChildren(QLineEdit):
            palette = edit.palette()
            palette.setColor(
                QPalette.ColorRole.PlaceholderText,
                placeholder_color,
            )
            edit.setPalette(palette)
            if isinstance(edit.validator(), QIntValidator):
                edit.setMinimumWidth(64)
                if edit.maximumWidth() > 180:
                    edit.setMaximumWidth(180)

        layouts = [widget.layout()]
        layouts.extend(widget.findChildren(QHBoxLayout))
        seen_layouts = set()
        for layout in layouts:
            if layout is None or id(layout) in seen_layouts:
                continue
            seen_layouts.add(id(layout))
            for index in range(1, layout.count() - 1):
                separator_item = layout.itemAt(index)
                separator = (
                    separator_item.widget()
                    if separator_item is not None
                    else None
                )
                if (
                    not isinstance(separator, QLabel)
                    or separator.text() != "–"
                ):
                    continue
                before_item = layout.itemAt(index - 1)
                after_item = layout.itemAt(index + 1)
                before = (
                    before_item.widget()
                    if before_item is not None
                    else None
                )
                after = (
                    after_item.widget()
                    if after_item is not None
                    else None
                )
                if not (
                    isinstance(before, QLineEdit)
                    and isinstance(after, QLineEdit)
                ):
                    continue
                for edit in (before, after):
                    edit.setProperty("range_value", True)
                    edit.setFixedWidth(88)
                separator.setObjectName("rangeSeparator")
                separator.setAlignment(Qt.AlignmentFlag.AlignCenter)
                separator.setFixedWidth(16)
                layout.setStretch(index - 1, 0)
                layout.setStretch(index, 0)
                layout.setStretch(index + 1, 0)
                if index >= 2:
                    label_item = layout.itemAt(index - 2)
                    label = (
                        label_item.widget()
                        if label_item is not None
                        else None
                    )
                    if isinstance(label, QLabel):
                        label.setMinimumWidth(86)
                        if not before.accessibleName():
                            before.setAccessibleName(f"{label.text()} 最小值")
                        if not after.accessibleName():
                            after.setAccessibleName(f"{label.text()} 最大值")
                has_flexible_control = any(
                    isinstance(
                        layout.itemAt(item_index).widget(),
                        (QComboBox, QCheckBox),
                    )
                    for item_index in range(layout.count())
                    if layout.itemAt(item_index) is not None
                )
                if not has_flexible_control:
                    has_horizontal_spacer = any(
                        (
                            layout.itemAt(item_index).spacerItem()
                            .expandingDirections()
                            & Qt.Orientation.Horizontal
                        )
                        for item_index in range(layout.count())
                        if (
                            layout.itemAt(item_index) is not None
                            and layout.itemAt(item_index).spacerItem()
                            is not None
                        )
                    )
                    if not has_horizontal_spacer:
                        layout.addStretch(1)

    # ------------------------------------------------------------------ data

    def _populate_realms(self) -> None:
        default_index = 0
        for index, realm in enumerate(core.realms()):
            self.realm_combo.addItem(realm["label"], realm)
            if realm["is_default"]:
                default_index = index
        self.realm_combo.setCurrentIndex(default_index)

    def _group_for_slot(self, slot: str) -> str:
        if slot in {"USC", "ULC", "UGC"}:
            return "咒符"
        if slot == "镶嵌物":
            return "珠宝"
        return "穿戴装备"

    def set_quality_filter(self, value: str) -> None:
        self.quality_filter = value
        for button in self.quality_buttons:
            button.setChecked(button.text() == (value or "全部"))
        self._populate_tree()

    def _populate_tree(self) -> None:
        needle = self.search_edit.text().strip().lower() if hasattr(self, "search_edit") else ""
        matching_slugs = (
            {row["slug"] for row in core.search_items(needle)}
            if needle
            else None
        )
        previous_payload = self._nav_payload
        previous_signals = self.tree.blockSignals(True)

        def stable_label(node: QTreeWidgetItem) -> str:
            return re.sub(r"（\d+）$", "", node.text(0)).strip()

        def node_path(node: QTreeWidgetItem) -> tuple[str, ...]:
            labels = []
            current = node
            while current is not None:
                labels.append(stable_label(current))
                current = current.parent()
            return tuple(reversed(labels))

        expanded_paths = set()
        iterator = QTreeWidgetItemIterator(self.tree)
        while iterator.value():
            node = iterator.value()
            if node.isExpanded():
                expanded_paths.add(node_path(node))
            iterator += 1
        self.tree.clear()
        grade_filter = self.quality_filter

        def grade_ok(base: dict) -> bool:
            return not grade_filter or base["grade"] == grade_filter

        def branch(label: str, *, selectable: bool = False) -> QTreeWidgetItem:
            node = QTreeWidgetItem([label, ""])
            node.setFirstColumnSpanned(True)
            if not selectable:
                node.setFlags(node.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            font = node.font(0)
            font.setBold(True)
            node.setFont(0, font)
            return node

        currency_root = branch("通货")
        equipment_root = branch("装备道具")
        self.tree.addTopLevelItem(currency_root)
        self.tree.addTopLevelItem(equipment_root)

        for card in core.currency_cards():
            card_node = branch(card["name"])
            for chip in card["chips"]:
                label = chip["label"]
                if needle and needle not in f"{card['name']} {label}".lower():
                    continue
                leaf = QTreeWidgetItem([label, ""])
                leaf.setData(0, Qt.ItemDataRole.UserRole, {
                    "kind": "currency",
                    "item_key": f"{card['name']}::{label}",
                    "label": label,
                    "card": card["name"],
                    "type_id": chip["type_id"],
                    "sub_type_id": chip["sub_type_id"],
                    "keyword": chip["keyword"],
                })
                card_node.addChild(leaf)
            if card_node.childCount():
                currency_root.addChild(card_node)

        unique_node = branch("暗金")
        set_node = branch("套装")
        for set_entry in set_query.SETS:
            visible_items = [
                item for item in set_entry["items"]
                if not needle or any(
                    needle in alias.casefold()
                    for alias in (
                        *item.get("aliases", ()),
                        *item.get("search_terms", ()),
                    )
                )
            ]
            if not visible_items and needle:
                continue
            full_item = next(
                (
                    item for item in visible_items
                    if item["kind"] == "full_set"
                ),
                None,
            )
            family_node = branch(
                set_entry["name"],
                selectable=full_item is not None,
            )
            if full_item:
                family_node.setData(0, Qt.ItemDataRole.UserRole, {
                    "kind": "set_item",
                    "item_key": full_item["key"],
                })
            for item in visible_items:
                child = QTreeWidgetItem([
                    item["name"],
                    item["slot"],
                ])
                child.setData(0, Qt.ItemDataRole.UserRole, {
                    "kind": "set_item",
                    "item_key": item["key"],
                })
                child.setToolTip(
                    0,
                    "、".join(item.get("aliases") or ()),
                )
                family_node.addChild(child)
            if family_node.childCount():
                set_node.addChild(family_node)
        for item in (*set_query.STANDALONE, *set_query.WHOLE_ONLY):
            if needle and not any(
                needle in alias.casefold()
                for alias in (
                    *item.get("aliases", ()),
                    *item.get("search_terms", ()),
                )
            ):
                continue
            child = QTreeWidgetItem([
                item["name"],
                item["slot"],
            ])
            child.setData(0, Qt.ItemDataRole.UserRole, {
                "kind": "set_item",
                "item_key": item["key"],
            })
            child.setToolTip(
                0,
                "、".join(item.get("aliases") or ()),
            )
            set_node.addChild(child)

        runeword_node = branch("符文之语")
        helmet_runeword_group = branch("头盔")
        for runeword in helmet_runeword_query.ITEMS:
            if needle and not any(
                needle in alias.casefold()
                for alias in (
                    *runeword.get("aliases", ()),
                    *runeword.get("search_terms", ()),
                )
            ):
                continue
            child = QTreeWidgetItem([
                runeword["name"],
                f"{runeword['sockets']}孔头盔",
            ])
            child.setData(0, Qt.ItemDataRole.UserRole, {
                "kind": "helmet_runeword",
                "runeword_key": runeword["key"],
            })
            child.setToolTip(
                0,
                "、".join(runeword.get("aliases") or ()),
            )
            helmet_runeword_group.addChild(child)
        if helmet_runeword_group.childCount():
            helmet_runeword_group.setText(
                0,
                f"头盔（{helmet_runeword_group.childCount()}）",
            )
            runeword_node.addChild(helmet_runeword_group)
        body_runeword_group = branch("衣服")
        for runeword in body_armor_runeword_query.ITEMS:
            if needle and not any(
                needle in alias.casefold()
                for alias in (
                    *runeword.get("aliases", ()),
                    *runeword.get("search_terms", ()),
                )
            ):
                continue
            child = QTreeWidgetItem([
                runeword["name"],
                f"{runeword['sockets']}孔胸甲",
            ])
            child.setData(0, Qt.ItemDataRole.UserRole, {
                "kind": "body_runeword",
                "runeword_key": runeword["key"],
            })
            child.setToolTip(
                0,
                "、".join(runeword.get("aliases") or ()),
            )
            body_runeword_group.addChild(child)
        if body_runeword_group.childCount():
            body_runeword_group.setText(
                0,
                f"衣服（{body_runeword_group.childCount()}）",
            )
            runeword_node.addChild(body_runeword_group)
        weapon_runeword_group = branch("武器")
        for runeword in weapon_runeword_query.ITEMS:
            if needle and not any(
                needle in alias.casefold()
                for alias in (
                    *runeword.get("aliases", ()),
                    *runeword.get("search_terms", ()),
                )
            ):
                continue
            child = QTreeWidgetItem([
                runeword["name"]
                + (
                    "（仅非赛）"
                    if runeword.get("availability") == "non_season"
                    else ""
                ),
                f"{runeword['sockets']}孔武器",
            ])
            child.setData(0, Qt.ItemDataRole.UserRole, {
                "kind": "weapon_runeword",
                "runeword_key": runeword["key"],
            })
            child.setToolTip(
                0,
                "、".join(runeword.get("aliases") or ()),
            )
            weapon_runeword_group.addChild(child)
        if weapon_runeword_group.childCount():
            weapon_runeword_group.setText(
                0,
                f"武器（{weapon_runeword_group.childCount()}）",
            )
            runeword_node.addChild(weapon_runeword_group)
        shield_runeword_group = branch("副手")
        for runeword in shield_runeword_query.ITEMS:
            if needle and not any(
                needle in alias.casefold()
                for alias in (
                    *runeword.get("aliases", ()),
                    *runeword.get("search_terms", ()),
                )
            ):
                continue
            child = QTreeWidgetItem([
                runeword["name"],
                f"{runeword['sockets']}孔盾",
            ])
            child.setData(0, Qt.ItemDataRole.UserRole, {
                "kind": "shield_runeword",
                "runeword_key": runeword["key"],
            })
            child.setToolTip(
                0,
                "、".join(runeword.get("aliases") or ()),
            )
            shield_runeword_group.addChild(child)
        if shield_runeword_group.childCount():
            shield_runeword_group.setText(
                0,
                f"副手（{shield_runeword_group.childCount()}）",
            )
            runeword_node.addChild(shield_runeword_group)

        white_node = branch("白色底材")
        weapon_group = branch("武器")
        other_weapon_group = branch("其他")
        helmet_group = branch("头盔")
        body_group = branch("胸甲")
        offhand_group = branch("副手")

        staff_group = branch("双手法杖（最多6孔）")
        for code, base in bow_query.STAFFS.items():
            if grade_ok(base) and (not needle or needle in "双手法杖法师" or any(needle in x.casefold() for x in base["aliases"])):
                child = QTreeWidgetItem([base["name"],base["grade"]])
                child.setData(0,Qt.ItemDataRole.UserRole,{"kind":"bow_elite","base_code":code})
                staff_group.addChild(child)
        if staff_group.childCount():
            any_staff = QTreeWidgetItem(["不限","双手法杖"])
            any_staff.setData(0,Qt.ItemDataRole.UserRole,{"kind":"bow_elite","staff":True})
            staff_group.insertChild(0,any_staff)
            weapon_group.addChild(staff_group)
        visible_weapon_kinds = white_weapon_bases.matching_kinds(needle)
        if needle and (needle in "其他精华弓职业弓亚马逊" or any(
                needle in alias.casefold() for group in bow_query.ALIASES.values() for alias in group)):
            visible_weapon_kinds.add("弓")
        for kind in WEAPON_KIND_ORDER:
            if kind not in visible_weapon_kinds:
                continue
            bases = tuple(
                base for base in white_weapon_bases.BY_KIND[kind]
                if grade_ok(base)
            )
            if not bases:
                continue
            is_bow = kind == "弓"
            is_polearm = kind == "长柄武器"
            is_selected = kind in selected_weapon_query.BY_KIND
            is_wand = kind == "手杖"
            is_scepter = kind == "权杖"
            is_dagger = kind == "匕首"
            is_claw = kind == "爪子"
            if is_bow:
                bow_group = branch("精华弓")
                for label, professional in (("职业弓（亚马逊）",True),("其他精华弓",False)):
                    section = branch(label)
                    for base in bow_query.ELITE_BASES:
                        code = base["code"]
                        if not grade_ok(base) or (code in bow_query.AMAZON_SKILL_CODES) != professional:
                            continue
                        if needle and needle not in "精华弓" and needle not in label and not any(needle in x.casefold() for x in bow_query.ALIASES[code]):
                            continue
                        child = QTreeWidgetItem([base["name"], f'最多{base["max_sockets"]}孔'])
                        child.setData(0, Qt.ItemDataRole.UserRole, {"kind":"bow_elite","base_code":code})
                        section.addChild(child)
                    if section.childCount():
                        bow_group.addChild(section)
                if bow_group.childCount():
                    weapon_group.addChild(bow_group)
                continue
            kind_node = branch(
                kind,
                selectable=(
                    is_polearm or is_selected or is_wand
                    or is_dagger or is_claw
                ),
            )
            kind_node.setText(
                1,
                (
                    f"{sum(1 for base in polearm_query.BASES if grade_ok(base))} 类有效 / 共{len(bases)}类"
                    if is_polearm
                    else f"{len(bases)} 类 · 核心技能"
                    if is_wand
                    else f"{sum(1 for base in dagger_query.BASES if grade_ok(base))} 可用 / 共{len(bases)}类"
                    if is_dagger
                    else (
                        f"{sum(1 for base in claw_query.BASES if grade_ok(base))} 类 · 技能词条"
                    )
                    if is_claw
                    else (
                        f"{sum(1 for base in (*scepter_query.BASES, *small_scepter_query.BASES) if grade_ok(base))} 可用 / 共{len(bases)}类"
                    )
                    if is_scepter
                    else (
                        f"{sum(1 for base in selected_weapon_query.BY_KIND[kind] if grade_ok(base))} 精选 / "
                        f"共{len(bases)}类"
                        if is_selected
                        else f"{len(bases)} 类"
                        + (
                            " · 技能"
                            if kind in selected_weapon_query.SKILL_WEAPON_KINDS
                            else ""
                        )
                    )
                ),
            )
            if is_polearm:
                kind_node.setData(0, Qt.ItemDataRole.UserRole, {
                    "kind": "polearm_elite",
                })
                kind_node.setText(0, "长柄武器（有效底材）")
            elif is_wand:
                kind_node.setData(0, Qt.ItemDataRole.UserRole, {
                    "kind": "wand_skill",
                })
                kind_node.setText(0, "手杖（技能底材）")
            elif is_scepter:
                kind_node.setText(0, "权杖")
                for label,route,rows in (('权杖（5孔）','scepter_skill',scepter_query.BASES),('权杖（3孔）','small_scepter',small_scepter_query.BASES)):
                    group=branch(label)
                    node=QTreeWidgetItem(['不限','全部有效底材']);node.setData(0,Qt.ItemDataRole.UserRole,{'kind':route,'base_code':''})
                    if not grade_filter:group.addChild(node)
                    for base in rows:
                        if not grade_ok(base):continue
                        if needle and needle not in label and not any(needle in alias.casefold() for alias in base['aliases']):continue
                        node=QTreeWidgetItem([base['name'],base['grade']]);node.setData(0,Qt.ItemDataRole.UserRole,{'kind':route,'base_code':base['code']});group.addChild(node)
                    if group.childCount():kind_node.addChild(group)
            elif is_dagger:
                kind_node.setData(0, Qt.ItemDataRole.UserRole, {
                    "kind": "dagger_skill",
                })
                kind_node.setText(0, "匕首（技能底材）")
                excluded = tuple(
                    dagger_query.ALL_DAGGERS[code]
                    for code in dagger_query.EXCLUDED_CODES
                    if grade_ok(dagger_query.ALL_DAGGERS[code])
                )
                if excluded:
                    other_dagger = branch(f"其他（{len(excluded)}）")
                    for base in excluded:
                        if needle and not any(needle in alias.casefold() for alias in base["aliases"]):
                            continue
                        child = QTreeWidgetItem([base["name"], "名称查询 · 最大1孔"])
                        child.setData(0, Qt.ItemDataRole.UserRole, {"kind":"white_reference", "base_code":base["code"]})
                        child.setToolTip(0, "、".join(white_reference_query.terms_for_code(base["code"])))
                        other_dagger.addChild(child)
                    if other_dagger.childCount():kind_node.addChild(other_dagger)
            elif is_claw:
                kind_node.setData(0, Qt.ItemDataRole.UserRole, {
                    "kind": "claw_skill",
                })
                kind_node.setText(0, "爪子（技能底材）")
            elif is_selected:
                kind_node.setData(0, Qt.ItemDataRole.UserRole, {
                    "kind": "selected_weapon",
                    "weapon_kind": kind,
                })
                kind_node.setText(0, f"{kind}（精选）")
            detail_bases = tuple(
                base for base in (
                    polearm_query.BASES
                    if is_polearm
                    else selected_weapon_query.BY_KIND[kind]
                    if is_selected
                    else wand_query.BASES
                    if is_wand
                    else dagger_query.BASES
                    if is_dagger
                    else claw_query.BASES
                    if is_claw
                    else ()
                )
                if grade_ok(base)
            )
            detail_kind = (
                "polearm_elite"
                if is_polearm
                else "selected_weapon"
                if is_selected
                else "wand_skill"
                if is_wand
                else "dagger_skill"
                if is_dagger
                else "claw_skill"
                if is_claw
                else ""
            )
            if is_polearm or is_selected or is_wand or is_dagger or is_claw:
                payload={'kind': detail_kind or 'claw_skill','base_code':''}
                if is_selected:payload['weapon_kind']=kind
                unlimited=QTreeWidgetItem(['不限','全部有效底材'])
                unlimited.setData(0,Qt.ItemDataRole.UserRole,payload)
                unlimited.setToolTip(0,'在当前白名单全部有效底材中查询')
                if not grade_filter and detail_bases:kind_node.insertChild(0,unlimited)
                kind_node.setData(0,Qt.ItemDataRole.UserRole,None)
                kind_node.setFlags(kind_node.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            for base in detail_bases:
                if needle and not any(
                    needle in alias.casefold()
                    for alias in base["aliases"]
                ):
                    continue
                child = QTreeWidgetItem([
                    base["name"],
                    base["grade"],
                ])
                payload = {
                    "kind": detail_kind,
                    "base_code": base["code"],
                }
                if is_selected:
                    payload["weapon_kind"] = kind
                child.setData(0, Qt.ItemDataRole.UserRole, payload)
                child.setToolTip(0, "、".join(base["aliases"]))
                kind_node.addChild(child)
            if is_dagger:
                other=next((i for i in range(kind_node.childCount()) if kind_node.child(i).text(0).startswith('其他')),None)
                if other is not None:kind_node.addChild(kind_node.takeChild(other))
            kind_node.setToolTip(
                0,
                (
                    "精选底材："
                    + "、".join(
                        base["name"]
                        for base in selected_weapon_query.BY_KIND[kind]
                    )
                    + f"\n其余{len(bases) - len(selected_weapon_query.BY_KIND[kind])}类归入其他"
                    if is_selected
                    else "\n".join(
                        f"{grade}："
                        + "、".join(
                            base["name"]
                            for base in bases
                            if base["grade"] == grade
                        )
                        for grade in ("普通", "扩展", "精华")
                    )
                )
            )
            if (
                is_polearm or is_selected or is_wand
                or is_scepter or is_dagger or is_claw
            ):
                weapon_group.addChild(kind_node)
            else:
                other_weapon_group.addChild(kind_node)
            if is_polearm or is_selected:
                selected_codes = {
                    base["code"]
                    for base in (
                        polearm_query.BASES
                        if is_polearm
                        else selected_weapon_query.BY_KIND[kind]
                    )
                }
                remaining = tuple(
                    base for base in bases
                    if base["code"] not in selected_codes
                )
                if remaining and (
                    not needle
                    or any(
                        needle in alias.casefold()
                        for base in remaining
                        for alias in base["aliases"]
                    )
                ):
                    other_kind_node = branch(f"其他（{len(remaining)}）")
                    other_kind_node.setToolTip(
                        0,
                        "、".join(base["name"] for base in remaining),
                    )
                    for base in remaining:
                        if needle and not any(
                            needle in alias.casefold()
                            for alias in base["aliases"]
                        ):
                            continue
                        child = QTreeWidgetItem([
                            base["name"],
                            base["grade"] + " · 名称查询",
                        ])
                        child.setData(0, Qt.ItemDataRole.UserRole, {"kind":"white_reference", "base_code":base["code"]})
                        child.setToolTip(0, "、".join(white_reference_query.terms_for_code(base["code"])))
                        other_kind_node.addChild(child)
                    kind_node.addChild(other_kind_node)
        if other_weapon_group.childCount():
            weapon_group.addChild(other_weapon_group)

        helmet_search_node = QTreeWidgetItem(["通用头盔（精华）", "5 类"])
        helmet_search_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "helmet_base",
        })
        if (
            (not grade_filter or grade_filter == "精华")
            and (not needle or needle in "白色底材 头盔 通用头盔 精华")
        ):
            helmet_group.addChild(helmet_search_node)
        barbarian_helmet_node = QTreeWidgetItem(["野蛮人头盔", "15 类"])
        barbarian_helmet_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "barbarian_helmet",
        })
        if not needle or needle in "白色底材 头盔 野蛮人头盔 5bo 5波":
            helmet_group.addChild(barbarian_helmet_node)
        druid_helmet_node = QTreeWidgetItem(["德鲁伊头盔", "职业技能30项"])
        druid_helmet_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "druid_helmet",
        })
        if not needle or needle in "白色底材 头盔 德鲁伊头盔 技能":
            helmet_group.addChild(druid_helmet_node)
        body_armor_node = QTreeWidgetItem(["佣兵胸甲（无形）", "15 类"])
        body_armor_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "mercenary_body_armor",
        })
        if (
            (not grade_filter or grade_filter == "精华")
            and (not needle or needle in "白色底材 胸甲 衣服 佣兵 无形")
        ):
            body_group.addChild(body_armor_node)
        character_body_node = QTreeWidgetItem(["角色胸甲（有形）", "16 类"])
        character_body_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "character_body_armor",
        })
        if (
            (not grade_filter or grade_filter in {"扩展", "精华"})
            and (not needle or needle in "白色底材 胸甲 衣服 角色 有形")
        ):
            body_group.addChild(character_body_node)
        monarch_shield_node = QTreeWidgetItem([
            "统治者大盾（通用精华盾）",
            "君主盾 / 统盾",
        ])
        monarch_shield_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "monarch_shield",
        })
        if (
            (not grade_filter or grade_filter == "精华")
            and (not needle or needle in (
                "白色底材 副手 盾牌 统治者大盾 君主盾 统盾 白统盾"
            ))
        ):
            offhand_group.addChild(monarch_shield_node)
        paladin_shield_node = QTreeWidgetItem([
            "圣骑士盾（精华）",
            "骑士盾 / 5 类",
        ])
        paladin_shield_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "paladin_shield",
        })
        if (
            (not grade_filter or grade_filter == "精华")
            and (not needle or needle in (
                "白色底材 副手 盾牌 圣骑士盾 神圣小盾 "
                "骑士盾 神圣轻圆盾 库拉斯特盾 萨卡兰姆盾 漩涡盾"
            ))
        ):
            offhand_group.addChild(paladin_shield_node)
        warlock_book_node = QTreeWidgetItem([
            "术士书（核心技能试验）",
            "15 类 / 最多2孔",
        ])
        warlock_book_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "warlock_book",
        })
        if not needle or needle in (
            "白色底材 副手 书 魔典 法典 典籍 纲要 卷册 "
            "术士书 术士宝典 深渊 束缚恶魔"
        ):
            offhand_group.addChild(warlock_book_node)
        necro_head_node = QTreeWidgetItem([
            "死灵首级（核心技能试验）",
            "法球 / 最多2孔",
        ])
        necro_head_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "necro_head",
        })
        if not needle or needle in (
            "白色底材 副手 死灵 死灵法师 首级 尿壶 法球 "
            "骨矛 衰老 剧毒新星"
        ):
            offhand_group.addChild(necro_head_node)
        if weapon_group.childCount():
            white_node.addChild(weapon_group)
        if helmet_group.childCount():
            white_node.addChild(helmet_group)
        if body_group.childCount():
            white_node.addChild(body_group)
        if offhand_group.childCount():
            white_node.addChild(offhand_group)

        slot_groups = (
            ("武器", ("武器",)),
            ("头盔", ("头盔", "头盔（野蛮人专用）", "头盔（德鲁伊专用）")),
            ("副手", (
                "副手（盾牌）",
                "副手（术士专用）",
                "副手（死灵专用）",
                "副手（圣骑士专用）",
            )),
            ("衣服", ("衣服",)),
            ("腰带", ("腰带",)),
            ("手套", ("手套",)),
            ("鞋子", ("鞋子",)),
            ("戒指", ("戒指",)),
            ("项链", ("项链",)),
        )

        wear_children = {name: branch(name) for name, _slots in slot_groups}
        for node in wear_children.values():
            unique_node.addChild(node)
        weapon_node = wear_children["武器"]
        weapon_nodes = {
            name: branch(name)
            for name in WEAPON_KIND_ORDER
        }
        for node in weapon_nodes.values():
            weapon_node.addChild(node)
        helmet_node = wear_children["头盔"]
        helmet_nodes = {
            name: branch(name)
            for name in HELMET_KIND_ORDER
        }
        for node in helmet_nodes.values():
            helmet_node.addChild(node)
        offhand_node = wear_children["副手"]
        offhand_nodes = {
            name: branch(name)
            for name in OFFHAND_KIND_ORDER
        }
        for node in offhand_nodes.values():
            offhand_node.addChild(node)
        charm_node = branch("护身符")
        grand_charm_node = branch("超大护身符")
        grand_charm_unique_node = branch("暗金超大护身符")
        grand_charm_blue_node = QTreeWidgetItem([
            "蓝色超大护身符",
            "技能板与后缀",
        ])
        grand_charm_blue_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "grand_charm_blue",
        })
        large_charm_node = branch("大型护身符")
        small_charm_node = branch("小型护身符")
        small_charm_unique_node = branch("暗金小型护身符")
        small_charm_blue_node = QTreeWidgetItem([
            "蓝色小型护身符",
            "主词条与副词条",
        ])
        small_charm_blue_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "small_charm_blue",
        })
        grand_charm_node.addChild(grand_charm_unique_node)
        grand_charm_node.addChild(grand_charm_blue_node)
        small_charm_node.addChild(small_charm_unique_node)
        small_charm_node.addChild(small_charm_blue_node)
        charm_node.addChild(grand_charm_node)
        charm_node.addChild(large_charm_node)
        charm_node.addChild(small_charm_node)

        jewel_node = branch("珠宝")
        jewel_unique_node = branch("暗金珠宝")
        jewel_rare_node = QTreeWidgetItem([
            "黄色亮金珠宝",
            "最多4条词条",
        ])
        jewel_rare_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "rare_jewel",
        })
        jewel_blue_node = QTreeWidgetItem([
            "蓝色魔法珠宝",
            "ED / 攻速 / 抗性",
        ])
        jewel_blue_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "blue_jewel",
        })
        jewel_node.addChild(jewel_unique_node)
        jewel_node.addChild(jewel_rare_node)
        jewel_node.addChild(jewel_blue_node)
        def insert_equipment_root(index: int, node: QTreeWidgetItem) -> None:
            equipment_root.insertChild(
                min(index, equipment_root.childCount()),
                node,
            )

        insert_equipment_root(0, unique_node)
        if set_node.childCount():
            insert_equipment_root(1, set_node)
        if runeword_node.childCount():
            insert_equipment_root(2, runeword_node)
        if white_node.parent() is None and white_node.childCount():
            insert_equipment_root(3, white_node)
        blue_accessory_node = branch("蓝色魔法装备")
        for label, note in (
            ("腰带", "其他/无价值"),
            ("鞋子", "其他/无价值"),
        ):
            pending = QTreeWidgetItem([label, note])
            pending.setFlags(
                pending.flags() & ~Qt.ItemFlag.ItemIsSelectable
            )
            blue_accessory_node.addChild(pending)
        blue_weapon_node = branch("武器")
        blue_weapon_low_node = branch("其他价值较低")
        for category in blue_weapon_query.CATEGORY_ORDER:
            if category == "战吼武器":
                continue
            node = QTreeWidgetItem([category, "高价值" if category in blue_weapon_query.HOT_CATEGORIES else "其他"])
            node.setData(0, Qt.ItemDataRole.UserRole, {"kind": "blue_weapon", "category": category})
            if category in blue_weapon_query.HOT_CATEGORIES:
                blue_weapon_node.addChild(node)
            else:
                blue_weapon_low_node.addChild(node)
        shout = QTreeWidgetItem(["战吼辅助武器", "BO / BC / FI"])
        shout.setData(0, Qt.ItemDataRole.UserRole, {"kind": "blue_weapon", "category": "战吼武器"})
        blue_weapon_node.addChild(shout)
        blue_weapon_node.addChild(blue_weapon_low_node)
        blue_accessory_node.insertChild(0, blue_weapon_node)
        blue_helmet_node = branch("头盔")
        blue_circlet_node = QTreeWidgetItem([
            "头环",
            "技能 / FCR / 高跑",
        ])
        blue_circlet_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "blue_helmet",
            "family": "circlet",
        })
        blue_general_helmet_node = QTreeWidgetItem([
            "通用3孔头盔",
            "珠宝匠 / 生命 / 属性",
        ])
        blue_general_helmet_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "blue_helmet",
            "family": "general",
        })
        blue_helmet_node.addChild(blue_circlet_node)
        blue_helmet_node.addChild(blue_general_helmet_node)
        blue_barbarian_helmet_node = QTreeWidgetItem([
            "野蛮人头",
            "职业技能 / BO / BC / FI",
        ])
        blue_barbarian_helmet_node.setData(
            0, Qt.ItemDataRole.UserRole, {
                "kind": "blue_helmet",
                "family": "barbarian",
            }
        )
        blue_druid_helmet_node = QTreeWidgetItem([
            "德鲁伊头",
            "职业技能 / 底材技能",
        ])
        blue_druid_helmet_node.setData(
            0, Qt.ItemDataRole.UserRole, {
                "kind": "blue_helmet",
                "family": "druid",
            }
        )
        blue_helmet_node.addChild(blue_barbarian_helmet_node)
        blue_helmet_node.addChild(blue_druid_helmet_node)
        blue_accessory_node.insertChild(1, blue_helmet_node)
        blue_offhand_node = branch("副手")
        blue_shield_node = QTreeWidgetItem([
            "盾牌",
            "珠宝匠 / 偏向 / 全抗",
        ])
        blue_shield_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "blue_armor",
            "family": "shield",
        })
        blue_offhand_node.addChild(blue_shield_node)
        for label in ("术士书（后续）", "死灵首级（后续）"):
            pending = QTreeWidgetItem([label, ""])
            pending.setFlags(
                pending.flags() & ~Qt.ItemFlag.ItemIsSelectable
            )
            blue_offhand_node.addChild(pending)
        blue_accessory_node.insertChild(2, blue_offhand_node)
        blue_body_node = QTreeWidgetItem([
            "胸甲",
            "珠宝匠 / 血甲 / FHR",
        ])
        blue_body_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "blue_armor",
            "family": "body",
        })
        blue_accessory_node.insertChild(3, blue_body_node)
        blue_gloves_node = QTreeWidgetItem([
            "手套",
            "技能 / 20IAS",
        ])
        blue_gloves_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "blue_accessory",
            "slot": "gloves",
        })
        blue_ring_node = QTreeWidgetItem([
            "戒指",
            "FCR / 法力 / MF",
        ])
        blue_ring_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "blue_accessory",
            "slot": "ring",
        })
        blue_amulet_node = QTreeWidgetItem([
            "项链",
            "技能 / FCR / 抗性",
        ])
        blue_amulet_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "blue_accessory",
            "slot": "amulet",
        })
        blue_accessory_node.addChild(blue_gloves_node)
        blue_accessory_node.addChild(blue_ring_node)
        blue_accessory_node.addChild(blue_amulet_node)
        insert_equipment_root(4, blue_accessory_node)
        yellow_equipment_node = branch("黄色亮金装备")
        for label, slot in (
            ("武器","weapon"),("头盔","helmet"),("副手","offhand"),
            ("胸甲","body"),("腰带","belt"),("手套","gloves"),
            ("鞋子","boots"),("戒指","ring"),("项链","amulet"),
        ):
            if slot == "weapon":
                node = branch("武器")
                for category in blue_weapon_query.CATEGORY_ORDER:
                    if category == "战吼武器":
                        continue
                    child = QTreeWidgetItem([category, "稀有武器"])
                    child.setData(0, Qt.ItemDataRole.UserRole, {
                        "kind":"yellow_accessory","slot":"weapon",
                        "weapon_category":category,
                    })
                    node.addChild(child)
            else:
                node = QTreeWidgetItem([label, "最多6条词缀"])
                node.setData(0, Qt.ItemDataRole.UserRole, {"kind":"yellow_accessory","slot":slot})
            yellow_equipment_node.addChild(node)
        insert_equipment_root(5, yellow_equipment_node)
        crafted_node=branch("橙色手工")
        for slot, label in crafted_rules.SLOTS.items():
            node = QTreeWidgetItem([label, "手工装备"])
            node.setData(0, Qt.ItemDataRole.UserRole, {"kind":"crafted", "slot":slot})
            crafted_node.addChild(node)
        insert_equipment_root(6,crafted_node)
        equipment_root.addChild(charm_node)
        equipment_root.addChild(jewel_node)

        equipment_count = 0
        other_nodes: dict[int, QTreeWidgetItem] = {}
        section_nodes: dict[tuple[int, str], QTreeWidgetItem] = {}
        ordered_items = sorted(
            core.ITEMS,
            key=lambda row: (
                VALUE_TIER_ORDER.index(row["value_tier"])
                if row["value_tier"] in VALUE_TIER_ORDER else 4,
                row["name"],
            ),
        )
        for row in ordered_items:
            is_charm = row["slot"] in {"UGC", "ULC", "USC"}
            is_jewel = row["slot"] == "镶嵌物"
            special_slot = is_charm or is_jewel
            if (
                self.quality_filter
                and row["grade"] != self.quality_filter
                and not special_slot
            ):
                continue
            category_search = (
                not needle
                or (
                    is_charm
                    and any(
                        term in needle
                        for term in (
                            "护身符", "超大", "大型", "小型",
                            "暗金超", "暗金小",
                        )
                    )
                )
                or (
                    is_jewel
                    and any(term in needle for term in ("珠宝", "珠子"))
                )
            )
            if (
                matching_slugs is not None
                and row["slug"] not in matching_slugs
                and not category_search
            ):
                continue
            if is_charm:
                if row["slug"] == "hellfire-torch":
                    parent_node = large_charm_node
                elif row["slot"] == "USC":
                    parent_node = small_charm_unique_node
                else:
                    parent_node = grand_charm_unique_node
            elif is_jewel:
                parent_node = jewel_unique_node
            elif self._group_for_slot(row["slot"]) == "穿戴装备":
                slot = row["slot"]
                if slot == "武器":
                    parent_node = weapon_nodes.get(
                        row["weapon_kind"] or "",
                        weapon_node,
                    )
                elif slot.startswith("头盔"):
                    parent_node = helmet_nodes.get(
                        HELMET_KIND_BY_SLOT.get(slot, ""),
                        helmet_node,
                    )
                elif slot.startswith("副手"):
                    parent_node = offhand_nodes.get(
                        OFFHAND_KIND_BY_SLOT.get(slot, ""),
                        offhand_node,
                    )
                else:
                    parent_node = wear_children.get(slot, unique_node)
            else:
                continue

            tier = row["value_tier"]
            parent_key = id(parent_node)
            if tier == "other":
                if parent_key not in other_nodes:
                    other_node = branch("其他")
                    other_node.setBackground(
                        0,
                        QBrush(QColor(VALUE_TIER_COLORS["other"])),
                    )
                    parent_node.addChild(other_node)
                    other_nodes[parent_key] = other_node
                parent_node = other_nodes[parent_key]
            else:
                section_key = (parent_key, tier)
                if section_key not in section_nodes:
                    separator = QTreeWidgetItem([
                        f"── {VALUE_TIER_LABELS[tier]} ──",
                        "",
                    ])
                    separator.setFirstColumnSpanned(True)
                    separator.setFlags(
                        separator.flags() & ~Qt.ItemFlag.ItemIsSelectable
                    )
                    separator.setBackground(
                        0,
                        QBrush(QColor(VALUE_TIER_COLORS[tier])),
                    )
                    separator.setSizeHint(0, QSize(1, 22))
                    parent_node.addChild(separator)
                    section_nodes[section_key] = separator
            child = QTreeWidgetItem([
                row["name"],
                row["base"],
            ])
            child.setData(0, Qt.ItemDataRole.UserRole, {
                "kind": "equipment",
                "slug": row["slug"],
            })
            child.setToolTip(0, (
                f"{row['name_en']}\n原名：{row['canonical_name']}"
                f"\n底材：{row['base']}（{row['grade']}）"
                f"\n检索词：{row['search'] or '未配置'}"
            ))
            parent_node.addChild(child)
            equipment_count += 1

        def fixed_search_match(node: QTreeWidgetItem) -> bool:
            if not needle:
                return True
            text = f"{stable_label(node)} {node.text(1)}".casefold()
            if needle in text:
                return True
            aliases = {
                "项链": ("amulet", "项链"),
                "戒指": ("ring", "戒指"),
                "手套": ("gloves", "手套"),
                "腰带": ("belt", "腰带"),
                "鞋子": ("boots", "鞋子", "靴"),
                "头盔": ("helmet", "头盔"),
                "胸甲": ("body", "胸甲", "衣服"),
                "副手": ("offhand", "副手", "盾牌"),
                "武器": ("weapon", "武器"),
                "护身符": ("charm", "护身符", "神符"),
                "珠宝": ("jewel", "珠宝", "珠"),
            }
            for canonical, values in aliases.items():
                if canonical not in text:
                    continue
                if any(value.casefold() in needle for value in values):
                    return True
            return False

        def prune_fixed_search(
            node: QTreeWidgetItem,
            ancestor_matches: bool = False,
        ) -> bool:
            matches = ancestor_matches or fixed_search_match(node)
            for index in range(node.childCount() - 1, -1, -1):
                child = node.child(index)
                child_matches = prune_fixed_search(child, matches)
                payload = child.data(0, Qt.ItemDataRole.UserRole)
                if needle and not child.childCount() and not child_matches:
                    node.removeChild(child)
                elif (
                    needle
                    and not child.childCount()
                    and payload is None
                    and not child_matches
                ):
                    node.removeChild(child)
            return matches or node.childCount() > 0

        fixed_roots = (
            blue_accessory_node,
            yellow_equipment_node,
            crafted_node,
            charm_node,
            jewel_node,
        )
        if needle:
            for fixed_root in fixed_roots:
                prune_fixed_search(fixed_root)
                if not fixed_root.childCount():
                    parent = fixed_root.parent()
                    if parent is not None:
                        parent.removeChild(fixed_root)

        def recursive_count(node: QTreeWidgetItem) -> int:
            payload = node.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, dict) and payload.get("kind") in {
                "equipment", "currency", "set_item",
                "shield_runeword", "helmet_runeword", "body_runeword",
                "weapon_runeword", "grand_charm_blue",
                "small_charm_blue", "blue_jewel", "rare_jewel",
                "blue_accessory", "blue_armor", "blue_helmet",
                "blue_weapon", "yellow_accessory",
                "crafted", "helmet_base", "barbarian_helmet",
                "druid_helmet", "mercenary_body_armor",
                "character_body_armor", "monarch_shield",
                "paladin_shield", "warlock_book", "necro_head",
                "bow_elite", "polearm_elite", "selected_weapon",
                "wand_skill", "scepter_skill", "small_scepter",
                "dagger_skill", "claw_skill",
            }:
                return 1
            return sum(
                recursive_count(node.child(i))
                for i in range(node.childCount())
            )

        for node in other_nodes.values():
            node.setText(0, f"其他（{recursive_count(node)}）")
        unique_node.setText(0, f"暗金（{recursive_count(unique_node)}）")
        set_node.setText(0, f"套装（{recursive_count(set_node)}）")
        runeword_node.setText(
            0,
            f"符文之语（{recursive_count(runeword_node)}）",
        )
        for name, node in weapon_nodes.items():
            if node.childCount():
                node.setText(0, f"{name}（{recursive_count(node)}）")
            else:
                weapon_node.removeChild(node)
        weapon_node.setText(0, f"武器（{recursive_count(weapon_node)}）")
        for name, node in helmet_nodes.items():
            if node.childCount():
                node.setText(0, f"{name}（{recursive_count(node)}）")
            else:
                helmet_node.removeChild(node)
        helmet_node.setText(0, f"头盔（{recursive_count(helmet_node)}）")
        for name, node in offhand_nodes.items():
            if node.childCount():
                node.setText(0, f"{name}（{recursive_count(node)}）")
            else:
                offhand_node.removeChild(node)
        offhand_node.setText(0, f"副手（{recursive_count(offhand_node)}）")
        for name, node in wear_children.items():
            if node.childCount():
                node.setText(0, f"{name}（{recursive_count(node)}）")
            else:
                unique_node.removeChild(node)
        grand_charm_unique_node.setText(
            0,
            f"暗金超大护身符（{recursive_count(grand_charm_unique_node)}）",
        )
        small_charm_unique_node.setText(
            0,
            f"暗金小型护身符（{recursive_count(small_charm_unique_node)}）",
        )
        if not large_charm_node.childCount():
            large_charm_node.setText(0, "大型护身符（暂无）")
        else:
            large_charm_node.setText(
                0,
                f"大型护身符（{recursive_count(large_charm_node)}）",
            )
        grand_charm_node.setText(
            0,
            f"超大护身符（{recursive_count(grand_charm_node)}）",
        )
        small_charm_node.setText(
            0,
            f"小型护身符（{recursive_count(small_charm_node)}）",
        )
        charm_node.setText(0, f"护身符（{recursive_count(charm_node)}）")
        jewel_unique_node.setText(
            0,
            f"暗金珠宝（{recursive_count(jewel_unique_node)}）",
        )
        jewel_node.setText(0, f"珠宝（{recursive_count(jewel_node)}）")
        currency_count = sum(
            currency_root.child(i).childCount()
            for i in range(currency_root.childCount())
        )
        blue_accessory_node.setText(
            0,
            f"蓝色魔法装备（{recursive_count(blue_accessory_node)}）",
        )
        yellow_equipment_node.setText(0, f"黄色亮金装备（{recursive_count(yellow_equipment_node)}）")
        crafted_node.setText(0, f"橙色手工（{recursive_count(crafted_node)}）")
        if needle:
            for index in range(
                equipment_root.childCount() - 1,
                -1,
                -1,
            ):
                child = equipment_root.child(index)
                if recursive_count(child) == 0:
                    equipment_root.removeChild(child)
            if currency_count == 0:
                for index in range(self.tree.topLevelItemCount() - 1, -1, -1):
                    if self.tree.topLevelItem(index) is currency_root:
                        self.tree.takeTopLevelItem(index)
                        break
        currency_root.setText(0, f"通货（{currency_count}）")
        equipment_root.setText(
            0,
            f"装备道具（{recursive_count(equipment_root)}）",
        )
        if expanded_paths:
            iterator = QTreeWidgetItemIterator(self.tree)
            while iterator.value():
                node = iterator.value()
                if node_path(node) in expanded_paths:
                    node.setExpanded(True)
                iterator += 1
        else:
            currency_root.setExpanded(False)
            equipment_root.setExpanded(True)
            unique_node.setExpanded(False)
            blue_accessory_node.setExpanded(False)
            for node in wear_children.values():
                node.setExpanded(False)
            charm_node.setExpanded(False)
            jewel_node.setExpanded(False)
        self.expand_button.setText("收起全部")
        iterator = QTreeWidgetItemIterator(self.tree)
        while iterator.value():
            node = iterator.value()
            if node.parent() is not None and not node.childCount() and not (node.flags() & Qt.ItemFlag.ItemIsSelectable) and not isinstance(node.data(0,Qt.ItemDataRole.UserRole),dict):
                if node.text(0).startswith("──"):
                    node.setToolTip(0,"仅分组标题，不可查询")
                else:
                    original = node.text(1)
                    node.setText(1,"仅参考" + (" · " + original if original else ""))
                    node.setToolTip(0,"仅参考，此项暂不提供查价")
                    node.setToolTip(1,"仅参考，此项暂不提供查价")
                    node.setForeground(0,QBrush(QColor("#777777")))
                    path=[]; parent=node
                    while parent is not None:
                        path.insert(0, parent.text(0)); parent=parent.parent()
                    node.setData(0,Qt.ItemDataRole.UserRole,{"kind":"reference","label":node.text(0),"path":path})
                    node.setFlags(node.flags() | Qt.ItemFlag.ItemIsSelectable)
            iterator += 1

        if isinstance(previous_payload, dict):
            iterator = QTreeWidgetItemIterator(self.tree)
            while iterator.value():
                item = iterator.value()
                if item.data(0, Qt.ItemDataRole.UserRole) == previous_payload:
                    self.tree.setCurrentItem(item)
                    break
                iterator += 1
        self.tree.blockSignals(previous_signals)

    def collapse_or_expand_tree(self) -> None:
        iterator = QTreeWidgetItemIterator(self.tree)
        nodes = []
        while iterator.value():
            nodes.append(iterator.value())
            iterator += 1
        has_expanded = any(
            node.isExpanded() for node in nodes if node.childCount()
        )
        for node in nodes:
            node.setExpanded(not has_expanded)
        self.expand_button.setText("展开全部" if has_expanded else "收起全部")

    def _select_initial_item(self) -> None:
        preferred = "griffons-eye"
        if not self._select_slug(preferred):
            first = None
            for i in range(self.tree.topLevelItemCount()):
                root = self.tree.topLevelItem(i)
                if root.childCount():
                    first = root.child(0)
                    break
            if first:
                first.setSelected(True)

    def _select_slug(self, slug: str) -> bool:
        iterator = QTreeWidgetItemIterator(self.tree)
        while iterator.value():
            item = iterator.value()
            payload = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, dict) and payload.get("slug") == slug:
                self.tree.setCurrentItem(item)
                parent = item.parent()
                while parent is not None:
                    parent.setExpanded(True)
                    parent = parent.parent()
                return True
            iterator += 1
        return False

    def open_ocr_tester(self) -> None:
        from ocr_workspace import OCRWorkspace

        if self.ocr_workspace is None:
            workspace = OCRWorkspace()
            workspace.applyRequested.connect(self.apply_ocr_result)
            workspace.manualRequested.connect(
                self.return_to_manual_lookup
            )
            self.ocr_workspace = workspace
            self.content_stack.addWidget(workspace)
        current = self.content_stack.currentWidget()
        if current is not self.ocr_workspace:
            if self.queries.busy:
                self.show_detail_view()
                current = self.content_stack.currentWidget()
            self._ocr_previous_widget = current
            self._ocr_previous_heading = (self.detail_title.text(), self.detail_meta.text(), self.footer_status.text())
        self.detail_title.setText("截图识别")
        self.detail_meta.setText(
            "识别装备提示框，检查并可修改词条值后带入查价设置"
        )
        self.content_stack.setCurrentWidget(self.ocr_workspace)
        self.ocr_workspace.run_button.setFocus()

    def return_to_manual_lookup(self) -> None:
        target = self._ocr_previous_widget
        if target is None or self.content_stack.indexOf(target) < 0:
            target = self.detail_page
        self.content_stack.setCurrentWidget(target)
        if self._ocr_previous_heading:
            title, meta, footer = self._ocr_previous_heading
            self.detail_title.setText(title)
            self.detail_meta.setText(meta)
            self.footer_status.setText(footer)
        self.search_edit.setFocus()
        self.search_edit.selectAll()
        self._ocr_previous_widget = None
        self._ocr_previous_heading = None

    def _select_combo_data(self, combo: QComboBox, value) -> bool:
        if isinstance(combo, GroupedSkillCombo):
            return combo.select_data(value)
        index = combo.findData(value)
        if (
            index < 0
            and isinstance(value, str)
            and value.isdigit()
        ):
            index = combo.findData(int(value))
        if index < 0:
            return False
        combo.setCurrentIndex(index)
        return True

    def apply_ocr_result(self, payload: object) -> None:
        if not isinstance(payload, dict):
            return
        identity = payload.get("identity")
        quality = getattr(identity, "quality", "")
        if "手工" in quality and not ocr_query_apply.magic_route(getattr(identity, "base_name", ""), quality):
            QMessageBox.information(self, "手工装备暂不支持", "目前仅支持手工戒指、项链和符合配方的手套。原查价条件已保留。")
            return
        variables = payload.get("variables")
        states = payload.get("states")
        candidates = getattr(identity, "candidates", ())
        if not candidates:
            if (
                getattr(identity, "category", "") == "白装底材"
                and getattr(identity, "base_name", "")
            ):
                if self._apply_ocr_white_base(identity, payload):
                    self._clear_ocr_tree_selection()
                return
            if getattr(identity, "category", "") == "通货":
                if self._apply_ocr_currency(identity, payload):
                    self._clear_ocr_tree_selection()
                    return
            if payload.get("affixes") is not None:
                if self._apply_ocr_magic(identity, payload):
                    self._clear_ocr_tree_selection()
                    return
            QMessageBox.information(
                self,
                "OCR 未确定物品",
                "截图已识别，但没有确定到可回填的主程序物品。",
            )
            return
        candidate = candidates[0]
        applied = 0
        overrides = payload.get("values") or {}
        state_overrides = payload.get("state_values") or {}
        if candidate.category.startswith("暗金"):
            slug = candidate.key
            detail=core.item_detail(slug)
            try:
                core.validate_ranges(detail,{}, {"打孔":state_overrides.get("drilled"),"镶嵌":state_overrides.get("inlaid"),"形态":state_overrides.get("form")})
            except ValueError as exc:
                QMessageBox.information(self,"请核对OCR状态",str(exc));return
            if not self._select_slug(slug):
                self.search_edit.clear()
                self._populate_tree()
                if not self._select_slug(slug):
                    self._clear_ocr_tree_selection()
            # Re-selecting the same tree item does not emit currentItemChanged.
            # A new screenshot must not inherit filters from the previous item.
            self.show_item(slug)
            if payload.get("confirmed"):
                for key, text in overrides.items():
                    if key in self.variable_inputs:
                        low, high = self.variable_inputs[key]
                        text = str(text) if text is not None else ""
                        low.setText(text)
                        high.setText(text)
                        applied += bool(text)
            elif variables is not None:
                for match in variables.matches:
                    key = core.equipment_query._clean(
                        match.definition.label
                    )
                    value = overrides.get(key)
                    if value is None:
                        if payload.get("confirmed"):
                            continue
                        if match.status != "matched" or match.value is None:
                            continue
                        value = match.value
                    fields = self.variable_inputs.get(
                        key
                    )
                    if fields is None:
                        continue
                    low, high = fields
                    text = str(value)
                    low.setText(text)
                    high.setText(text)
                    applied += 1
            # A recognized OCR choice is routed to the existing manual
            # mutex selection; a cleared value means no selected option.
            for match in getattr(variables, "matches", ()):
                if not getattr(match.definition, "choices", ()):
                    continue
                chosen = next((c for c in match.definition.choices
                               if c.name == match.matched_text), None)
                if chosen is None:
                    continue
                value = ocr_query_apply.field_text(overrides, match.definition.key)
                if not value and not payload.get("confirmed") and match.status == "matched":
                    value = str(match.value) if match.value is not None else ""
                if not value:
                    continue
                options = []
                for combo in self.mutex_combos:
                    if isinstance(combo, GroupedSkillCombo):
                        for option in combo.all_data():
                            if core.equipment_query._clean(option["name"]) == core.equipment_query._clean(chosen.name):
                                options.append((combo, None, option))
                        continue
                    for index in range(combo.count()):
                        option = combo.itemData(index)
                        if isinstance(option, dict) and core.equipment_query._clean(option["name"]) == core.equipment_query._clean(chosen.name):
                            options.append((combo, index, option))
                if len(options) != 1:
                    continue
                combo, index, option = options[0]
                if isinstance(combo, GroupedSkillCombo):
                    combo.select_data(option)
                else:
                    combo.setCurrentIndex(index)
                if option["minimum"] != option["maximum"]:
                    _, low, high = self.mutex_value_inputs[id(combo)]
                    low.setText(value)
                    high.setText(value)
                applied += 1
            if states is not None:
                for field in states.fields:
                    combo = self.state_combos.get({
                        "form": "形态",
                        "drilled": "打孔",
                        "inlaid": "镶嵌",
                    }.get(field.key, ""))
                    value = state_overrides.get(field.key, "" if payload.get("confirmed") else field.value)
                    if field.key == "form" and value == "有形" and combo is not None and combo.findData("有型") >= 0:
                        value = "有型"
                    if field.key == "inlaid" and slug == "griffons-eye" and not value:
                        value = "不限"
                    if combo is not None and self._select_combo_data(
                        combo,
                        value,
                    ):
                        applied += 1
        elif candidate.category == "套装":
            self.show_set_item(candidate.key)
            applied += self._fill_ocr_variables(self.set_variable_inputs, variables, payload)
            if states is not None:
                socket_field = next(
                    (
                        field for field in states.fields
                        if field.key in {"drilled", "socket_count"}
                    ),
                    None,
                )
                if socket_field is not None:
                    socket_state = state_overrides.get(
                        socket_field.key,
                        "" if payload.get("confirmed") else socket_field.value,
                    )
                    count = re.search(r"\d+", socket_state)
                    socket_value = (
                        count.group(0)
                        if count
                        else "1"
                        if socket_state == "已打孔"
                        else "0"
                        if socket_state == "未打孔"
                        else ""
                    )
                    if socket_value and self._select_combo_data(
                        self.set_socket_combo,
                        socket_value,
                    ):
                        applied += 1
        elif candidate.category == "符文之语":
            route = ocr_query_apply.runeword_route(candidate.key)
            if route:
                modules = {"weapon": weapon_runeword_query, "shield": shield_runeword_query,
                           "body_armor": body_armor_runeword_query, "helmet": helmet_runeword_query}
                recipe = modules[route.runeword_group].item_for(route.runeword_key)
                base_row = base_info._base_row(getattr(identity,"base_name","")) or {}
                code = str(base_row.get("code") or "")
                form = ocr_query_apply.field_text(overrides, "form")
                socket_text = ocr_query_apply.field_text(overrides, "sockets", "socket_count")
                count = re.search(r"\d+", socket_text)
                expected = recipe.get("sockets")
                try:
                    if code:
                        caps.validate_form_selection([code], "white", form)
                        if isinstance(expected,int) and caps.impossible_socket(code,"white","",expected):
                            raise ValueError("OCR底材达不到符文之语要求孔数")
                    elif route.runeword_group == "weapon":
                        caps.validate_form_selection([r["base_code"] for r in weapon_runeword_query.allowed_base_rows(route.runeword_key)],"white",form)
                    if count and isinstance(expected,int) and int(count.group()) != expected:
                        raise ValueError("OCR孔数与符文之语要求孔数矛盾")
                except ValueError as exc:
                    QMessageBox.information(self,"请核对OCR状态",str(exc));return
            applied = self._apply_ocr_runeword(
                candidate,
                variables,
                payload,
            )
        else:
            QMessageBox.information(
                self,
                "OCR 结果已保留",
                f"已识别为“{candidate.name}”（{candidate.category}）。\n\n"
                "没有找到对应的查价页面。",
            )
            return
        if not candidate.category.startswith("暗金"):
            self._clear_ocr_tree_selection()
        else:
            self._ocr_previous_widget = self._ocr_previous_heading = None
        self.footer_status.setText(
            f"OCR 已回填 {candidate.name}：{applied} 项"
        )

    def _clear_ocr_tree_selection(self):
        previous = self.tree.blockSignals(True)
        self._nav_payload = None
        self.tree.setCurrentItem(None)
        self.tree.clearSelection()
        self.tree.blockSignals(previous)
        self._ocr_previous_widget = self._ocr_previous_heading = None

    def _apply_ocr_white_base(
        self,
        identity,
        payload: dict,
    ) -> bool:
        base_name = identity.base_name
        values = payload.get("values") or {}
        form = ocr_query_apply.field_text(values, "form")
        if form == "有型":
            form = "有形"
        route = ocr_query_apply.white_base_route(base_name, form=form)
        if route is None:
            QMessageBox.information(
                self, "白装结果已识别",
                f"已识别为“{base_name}”，但这个底材不在现有查价页面中。",
            )
            return False
        # These established pages impose form as part of the actual query.
        # Never enter one on the strength of an empty OCR form (even if only
        # one of the two body-armor pages supports this particular base).
        required_form = {
            "helmet_base": ("有形", "无形"),
            "character_body_armor": ("有形",),
            "mercenary_body_armor": ("无形",),
        }.get(route.mode)
        if route.mode == "selected_weapon" and route.base_code in selected_weapon_query.NO_ETHEREAL_CODES:
            required_form = ("有形",)
        if required_form and form not in required_form:
            supported = "或".join(required_form)
            QMessageBox.information(
                self, "请先确认装备形态",
                f"“{base_name}”的现有查价页面必须明确形态（该页支持：{supported}）。"
                "请在截图识别的形态栏核对并选择后重新带入；"
                "若当前底材与形态没有对应查询页面，请改用手动查找。"
                "此次未修改原查询条件。",
            )
            return False
        sockets = ocr_query_apply.field_text(values, "sockets")
        ed = ocr_query_apply.field_text(values, "enhanced_defense", "enhanced_damage")
        edur = ocr_query_apply.field_text(values, "enhanced_durability")
        defense = ocr_query_apply.field_text(values, "defense")
        ar = ocr_query_apply.field_text(values, "attack_rating")
        resistance = ocr_query_apply.field_text(values, "all_resistance")
        skills = self._ocr_base_skill_levels(payload)
        reason = caps.impossible_listing(route.base_code,'white','',int(sockets) if sockets.isdigit() else None,form)
        if not reason and edur and edur != "0" and white_base_attributes.no_durability(route.base_code):
            reason = "该底材没有增强耐久属性"
        if not reason and route.mode=='claw_skill' and claw_query.is_low_claw(route.base_code) and skills:
            reason = '该爪子底材不能天然携带具体技能'
        if reason:
            QMessageBox.information(self,'请核对截图条件',reason+'。请修正后重新带入；原查询条件未修改。')
            return False
        applied = 0

        def set_pair(
            low,
            high,
            value: str,
        ) -> None:
            nonlocal applied
            if not value:
                return
            low.setText(value)
            high.setText(value)
            applied += 1

        def select(combo, value: str) -> None:
            nonlocal applied
            if value and self._select_combo_data(combo, value):
                applied += 1

        def check_socket(checks, value: str, zero_label="0孔") -> None:
            nonlocal applied
            if not value.isdigit():
                return
            number = int(value)
            if 0 <= number < len(checks):
                checks[number].setChecked(True)
                applied += 1

        if route.mode == "helmet_base":
            self.show_helmet_search()
            select(self.helmet_base_combo, route.base_code)
            select(self.helmet_form_combo, form)
            if sockets.isdigit():select(self.helmet_socket_combo,int(sockets))
            set_pair(self.helmet_defense_min_edit, self.helmet_defense_max_edit, defense)
            set_pair(self.helmet_ed_min_edit, self.helmet_ed_max_edit, ed)
        elif route.mode == "barbarian_helmet":
            self.show_barbarian_helmet_search()
            select(self.barbarian_form_combo, form)
            if sockets == "3":
                select(self.barbarian_socket_combo, "天然3孔")
            elif sockets == "0":
                select(self.barbarian_socket_combo, "无孔/任务3孔")
            set_pair(self.barbarian_ed_min_edit, self.barbarian_ed_max_edit, ed)
            bo=next((v for n,v in skills.items() if specific.canonical('barbarian',n)=='战斗命令'),0)
            self.barbarian_bo_check.setChecked(bo>=3)
            for name,level in skills.items():
                key=specific.canonical('barbarian',name)
                if key and key!='战斗命令' and 1<=level<=3:self.barbarian_skill_editor.add_skill(key,level)
        elif route.mode == "druid_helmet":
            self.show_druid_helmet_search()
            for name, level in skills.items():
                if level < 3:
                    continue
                if self._select_combo_data(self.druid_skill_combo, name):
                    applied += 1
                    break
            select(self.druid_socket_combo, "天然3孔" if sockets == "3" else "无孔/任务3孔" if sockets == "0" else "")
            select(self.druid_form_combo, form)
            set_pair(self.druid_ed_min_edit, self.druid_ed_max_edit, ed)
        elif route.mode == "mercenary_body_armor":
            self.show_body_armor_search()
            select(self.body_base_combo, route.base_code)
            set_pair(self.body_defense_min_edit, self.body_defense_max_edit, defense)
            set_pair(self.body_ed_min_edit, self.body_ed_max_edit, ed)
            if sockets == "0":
                self.body_socket_0_check.setChecked(True)
                applied += 1
            elif sockets == "3":
                self.body_socket_3_check.setChecked(True)
                applied += 1
            elif sockets == "4":
                self.body_socket_4_check.setChecked(True)
                applied += 1
        elif route.mode == "character_body_armor":
            self.show_character_body_search()
            select(self.character_body_base_combo, route.base_code)
            set_pair(self.character_body_defense_min_edit, self.character_body_defense_max_edit, defense)
            set_pair(self.character_body_ed_min_edit, self.character_body_ed_max_edit, ed)
            set_pair(self.character_body_durability_min_edit, self.character_body_durability_max_edit, edur)
            if sockets == "0":
                self.character_body_socket_0_check.setChecked(True)
                applied += 1
            elif sockets == "3":
                self.character_body_socket_3_check.setChecked(True)
                applied += 1
            elif sockets == "4":
                self.character_body_socket_4_check.setChecked(True)
                applied += 1
        elif route.mode == "monarch_shield":
            self.show_monarch_shield_search()
            select(self.monarch_form_combo, form)
            set_pair(self.monarch_defense_min_edit, self.monarch_defense_max_edit, defense)
            set_pair(self.monarch_ed_min_edit, self.monarch_ed_max_edit, ed)
            for value, checkbox in (
                ("0", self.monarch_socket_0_check),
                ("3", self.monarch_socket_3_check),
                ("4", self.monarch_socket_4_check),
            ):
                if sockets == value:
                    checkbox.setChecked(True)
                    applied += 1
        elif route.mode == "paladin_shield":
            self.show_paladin_shield_search()
            select(self.paladin_shield_base_combo, route.base_code)
            select(self.paladin_shield_form_combo, form)
            set_pair(self.paladin_resistance_min_edit, self.paladin_resistance_max_edit, resistance)
            set_pair(self.paladin_ed_min_edit, self.paladin_ed_max_edit, ed)
            for value, checkbox in (
                ("0", self.paladin_socket_0_check),
                ("3", self.paladin_socket_3_check),
                ("4", self.paladin_socket_4_check),
            ):
                if sockets == value:
                    checkbox.setChecked(True)
                    applied += 1
        elif route.mode == "warlock_book":
            self.show_warlock_book_search()
            self._select_first_skill(self.warlock_skill_combo, skills)
            select(self.warlock_socket_combo, "天然2孔" if sockets == "2" else "无孔/任务2孔" if sockets == "0" else "")
            select(self.warlock_form_combo, form)
        elif route.mode == "necro_head":
            self.show_necro_head_search()
            self._select_first_skill(self.necro_skill_combo, skills)
            select(self.necro_socket_combo, "天然2孔" if sockets == "2" else "无孔/任务2孔" if sockets == "0" else "")
            select(self.necro_form_combo, form)
        elif route.mode == "bow_elite":
            self.show_bow_search(route.base_code)
            if self.staff_mode:
                for skill, level in skills.items():
                    if skill in bow_query.STAFF_NAMES and 1 <= level <= 3:
                        self.staff_panel.add_skill(skill,level)
            self.bow_amazon_skill_check.setChecked(
                route.base_code in bow_query.AMAZON_SKILL_CODES and self._ocr_skill(skills, "弓") >= 3)
            set_pair(self.bow_ed_min_edit, self.bow_ed_max_edit, ed)
            set_pair(self.bow_ar_min_edit, self.bow_ar_max_edit, ar)
            if sockets.isdigit():
                self._select_combo_data(self.bow_socket_combo, int(sockets))
            select(self.bow_form_combo, form)
        elif route.mode == "polearm_elite":
            self.show_polearm_search(route.base_code)
            select(self.polearm_form_combo, form)
            set_pair(self.polearm_ed_min_edit, self.polearm_ed_max_edit, ed)
            set_pair(self.polearm_ar_min_edit, self.polearm_ar_max_edit, ar)
            check_socket(self.polearm_socket_checks, sockets)
        elif route.mode == "selected_weapon":
            self.show_selected_weapon_search(route.weapon_kind, route.base_code)
            select(self.selected_form_combo, form)
            self.selected_amazon_skill_check.setChecked(self._ocr_skill(skills, "标枪", "长矛") >= 3)
            set_pair(self.selected_ed_min_edit, self.selected_ed_max_edit, ed)
            set_pair(self.selected_ar_min_edit, self.selected_ar_max_edit, ar)
            check_socket(self.selected_socket_checks, sockets)
        elif route.mode == "wand_skill":
            self.show_wand_search(route.base_code)
            select(self.wand_form_combo, form)
            poison = self._ocr_skill(skills, "剧毒新星")
            if poison > 0 and self._ocr_skill(skills, "骨矛") == 0:
                select(self.wand_skill_combo, "剧毒新星")
                self.wand_skill_1_edit.setText(str(poison))
            else:
                select(self.wand_skill_combo, "骨矛")
                self.wand_skill_1_edit.setText(str(self._ocr_skill(skills, "骨矛") or ""))
                self.wand_skill_2_edit.setText(str(self._ocr_skill(skills, "骨魂")))
            self.wand_socket_0_check.setChecked(sockets == "0")
            self.wand_socket_2_check.setChecked(sockets == "2")
        elif route.mode == "scepter_skill":
            self.show_scepter_search(route.base_code)
            for name,level in skills.items():
                key=specific.canonical('paladin',name)
                if key and 1<=level<=3:self.scepter_skill_editor.add_skill(key,level)
            self.scepter_socket_0_check.setChecked(sockets == "0")
            self.scepter_socket_4_check.setChecked(sockets == "4")
            self.scepter_socket_5_check.setChecked(sockets == "5")
            select(self.scepter_form_combo, form)
        elif route.mode == "small_scepter":
            self.show_small_scepter_search(route.base_code)
            for name,level in skills.items():
                key=specific.canonical('paladin',name)
                if key and 1<=level<=3:self.small_scepter_skill_editor.add_skill(key,level)
            select(self.small_scepter_form_combo, form)
            check_socket(self.small_scepter_socket_checks, sockets)
            set_pair(self.small_scepter_ed_min_edit, self.small_scepter_ed_max_edit, ed)
            set_pair(self.small_scepter_ar_min_edit, self.small_scepter_ar_max_edit, ar)
            set_pair(self.small_scepter_durability_min_edit, self.small_scepter_durability_max_edit, edur)
        elif route.mode == "dagger_skill":
            self.show_dagger_search(route.base_code)
            for name,level in skills.items():
                key=specific.canonical('warlock',name)
                if key and 1<=level<=3:self.dagger_skill_editor.add_skill(key,level)
            self.dagger_socket_0_check.setChecked(sockets == "0")
            self.dagger_socket_3_check.setChecked(sockets == "3")
            select(self.dagger_form_combo, form)
        elif route.mode == "claw_skill":
            self.show_claw_search(route.base_code)
            for name, level in list(skills.items())[:3]:
                if name in claw_query.SKILL_NAME_SET:
                    self.claw_skill_editor.add_skill(name, max(1, level))
            select(self.claw_form_combo, form)
            self.claw_socket_0_check.setChecked(sockets == "0")
            self.claw_socket_3_check.setChecked(sockets == "3")
        white_forms.apply_extras(self,route.mode,ed,ar,edur,defense,route.base_code)
        self.current_mode = {
            "helmet_base": "helmet",
        }.get(route.mode, route.mode)
        self.footer_status.setText(
            f"OCR 已带入白装底材：{base_name}"
            + (f"，{applied} 项" if applied else "")
        )
        return True

    def _ocr_base_skill_levels(self, payload: dict) -> dict[str, int]:
        result = {}
        base = payload.get("base")
        for field in getattr(base, "fields", ()):
            if not field.label.startswith("底材技能"):
                continue
            name = field.label.split(" · ", 1)[-1].strip()
            text = (payload.get("values") or {}).get(field.key, "" if payload.get("confirmed") else field.value)
            value = re.search(r"\d+", str(text if text is not None else ""))
            if name and value:
                result[name] = int(value.group(0))
        for key, text in (payload.get("values") or {}).items():
            if not str(key).startswith("base_skill:"):
                continue
            value = re.search(r"\d+", str(text or ""))
            if value is None:
                continue
            suffix = str(key).split(":",3)[-1] if str(key).startswith("base_skill:staff_skill:") else str(key).rsplit(":", 1)[-1]
            name = {
                "bc": "战斗指挥 BC",
                "bo": "战斗命令 BO",
                "fi": "寻找物品 FI",
                "speed": "增强速度",
                "blessed_hammer":"祝福之锤","concentration":"专注","fist_of_heaven":"天堂之拳","holy_bolt":"圣光弹",
            }.get(suffix, suffix)
            result.setdefault(name, int(value.group(0)))
        return result

    @staticmethod
    def _ocr_skill(skills: dict[str, int], *aliases: str) -> int:
        for name, value in skills.items():
            if any(alias in name for alias in aliases):
                return value
        return 0

    def _select_first_skill(
        self,
        combo: QComboBox,
        skills: dict[str, int],
    ) -> None:
        for name, level in skills.items():
            if level < 3:
                continue
            if self._select_combo_data(combo, name):
                return

    @staticmethod
    def _fill_ocr_variables(mapping, variables, payload):
        """Confirmed values use the same variable key/label as manual editor."""
        overrides = payload.get("values") or {}
        matches = getattr(variables, "matches", ())
        total = 0
        for key, (low, high, definition) in mapping.items():
            label = core.equipment_query._clean(definition.get("label") or "")
            value = ocr_query_apply.field_text(overrides, key, label)
            if not value and not payload.get("confirmed"):
                match = next((m for m in matches
                              if core.equipment_query._clean(m.definition.label) == label
                              and m.status == "matched" and m.value is not None), None)
                if match:
                    value = str(match.value)
            if value == "":
                continue
            low.setText(value)
            high.setText(value)
            total += 1
        return total

    def _apply_ocr_runeword(
        self,
        candidate,
        variables,
        payload: dict,
    ) -> int:
        route = ocr_query_apply.runeword_route(candidate.key)
        if route is None:
            return 0
        identity = payload.get("identity")
        base_name = getattr(identity, "base_name", "")
        values = payload.get("values") or {}
        base_row = base_info._base_row(base_name) or {}
        base_code = str(base_row.get("code") or "")
        form = ocr_query_apply.field_text(values, "form")
        ed = ocr_query_apply.field_text(values, "enhanced_defense", "enhanced_damage")
        edur = ocr_query_apply.field_text(values, "enhanced_durability")
        defense = ocr_query_apply.field_text(values, "defense")
        resistance = ocr_query_apply.field_text(values, "all_resistance")
        ar = ocr_query_apply.field_text(values, "attack_rating")
        skills = self._ocr_base_skill_levels(payload)

        def pair(low, high, value: str) -> None:
            if value:
                low.setText(value)
                high.setText(value)

        def fill_variables(mapping) -> int:
            return self._fill_ocr_variables(mapping, variables, payload)

        if route.mode == "shield_runeword":
            self.show_shield_runeword(route.runeword_key)
            if base_code == str(offhand_shield_query.MONARCH_BASE["code"]):
                base_type = "monarch"
            elif base_code in ocr_query_apply.PALADIN_SHIELD_CODES:
                base_type = "paladin_elite"
            elif base_code in ocr_query_apply.NECRO_HEAD_CODES:
                base_type = "necro_head"
            elif base_code in ocr_query_apply.WARLOCK_BOOK_CODES:
                base_type = "warlock_book"
            elif base_code:
                base_type = "general3" if int(base_row.get("max_sockets") or 0) >= 3 else "general2"
            else:
                base_type = "不限"
            self._select_combo_data(self.runeword_base_type_combo, base_type)
            self._refresh_runeword_bases()
            self._select_combo_data(self.runeword_base_combo, base_code)
            self._select_combo_data(self.runeword_form_combo, form)
            pair(self.runeword_res_min_edit, self.runeword_res_max_edit, resistance)
            pair(self.runeword_base_ed_min_edit, self.runeword_base_ed_max_edit, ed)
            pair(self.runeword_durability_min_edit, self.runeword_durability_max_edit, edur)
            pair(self.runeword_def_min_edit, self.runeword_def_max_edit, defense)
            self._select_first_skill(self.runeword_skill_combo, skills)
            return fill_variables(self.runeword_variable_inputs) + 6
        if route.mode == "helmet_runeword":
            self.show_helmet_runeword(route.runeword_key)
            base_type = (
                "barbarian"
                if base_code in ocr_query_apply.BARBARIAN_HELMET_CODES
                else "druid"
                if base_code in ocr_query_apply.DRUID_HELMET_CODES
                else "general" if base_code else "不限"
            )
            self._select_combo_data(
                self.helmet_runeword_base_type_combo,
                base_type,
            )
            self._refresh_helmet_runeword_bases()
            self._select_combo_data(
                self.helmet_runeword_base_combo,
                base_code,
            )
            self._select_combo_data(
                self.helmet_runeword_form_combo,
                form,
            )
            pair(
                self.helmet_runeword_ed_min_edit,
                self.helmet_runeword_ed_max_edit,
                ed,
            )
            pair(
                self.helmet_runeword_durability_min_edit,
                self.helmet_runeword_durability_max_edit,
                edur,
            )
            pair(
                self.helmet_runeword_def_min_edit,
                self.helmet_runeword_def_max_edit,
                defense,
            )
            self._select_first_skill(
                self.helmet_runeword_skill_combo,
                skills,
            )
            return fill_variables(
                self.helmet_runeword_variable_inputs
            ) + 4
        if route.mode == "body_runeword":
            self.show_body_runeword(route.runeword_key)
            self._select_combo_data(
                self.body_runeword_base_combo,
                base_code,
            )
            self._select_combo_data(
                self.body_runeword_form_combo,
                form,
            )
            pair(
                self.body_runeword_ed_min_edit,
                self.body_runeword_ed_max_edit,
                ed,
            )
            pair(
                self.body_runeword_durability_min_edit,
                self.body_runeword_durability_max_edit,
                edur,
            )
            pair(
                self.body_runeword_def_min_edit,
                self.body_runeword_def_max_edit,
                defense,
            )
            return fill_variables(
                self.body_runeword_variable_inputs
            ) + 3
        if route.mode == "weapon_runeword":
            self.show_weapon_runeword(route.runeword_key)
            weapon = next(
                (
                    row for row in white_weapon_bases.ALL_BASES
                    if row.get("code") == base_code
                ),
                None,
            )
            kind = str((weapon or {}).get("weapon_kind") or "")
            self._select_combo_data(
                self.weapon_runeword_kind_combo,
                kind,
            )
            self._refresh_weapon_runeword_bases()
            self._select_combo_data(
                self.weapon_runeword_base_combo,
                base_code,
            )
            self._select_combo_data(
                self.weapon_runeword_form_combo,
                form,
            )
            pair(
                self.weapon_runeword_ed_min_edit,
                self.weapon_runeword_ed_max_edit,
                ed,
            )
            pair(
                self.weapon_runeword_ar_min_edit,
                self.weapon_runeword_ar_max_edit,
                ar,
            )
            pair(
                self.weapon_runeword_durability_min_edit,
                self.weapon_runeword_durability_max_edit,
                edur,
            )
            amazon = self._ocr_skill(skills, "弓")
            if self.weapon_runeword_base_skill_container.isVisible():
                self.weapon_runeword_base_skill_check.setChecked(
                    amazon >= 3
                )
            for name, level in skills.items():
                if name in claw_query.SKILL_NAME_SET and level >= 3:
                    tree = next(
                        (
                            tree_name
                            for tree_name, names
                            in claw_query.SKILL_NAMES_BY_TREE.items()
                            if name in names
                        ),
                        "",
                    )
                    self._select_combo_data(
                        self.weapon_runeword_claw_tree_combo,
                        tree,
                    )
                    self._refresh_weapon_runeword_claw_skills()
                    self._select_combo_data(
                        self.weapon_runeword_claw_skill_combo,
                        name,
                    )
                    break
            return fill_variables(
                self.weapon_runeword_variable_inputs
            ) + 4
        return 0

    def _apply_ocr_magic(
        self,
        identity,
        payload: dict,
    ) -> bool:
        affixes = payload.get("affixes")
        matches = tuple(getattr(affixes, "matches", ()))
        route = ocr_query_apply.magic_route(
            getattr(identity, "base_name", ""),
            getattr(identity, "quality", ""),
            condition_count=len(matches),
        )
        if route is None:
            return False
        base = payload.get("base")
        values = payload.get("values") or {}
        form = ocr_query_apply.field_text(values, "form")
        sockets = ocr_query_apply.field_text(values, "sockets")
        defense = ocr_query_apply.field_text(values, "defense")
        quality = 'crafted' if route.mode=='crafted' else 'yellow' if route.mode in {'yellow_accessory','rare_jewel'} else 'blue'
        reason = caps.impossible_listing(route.base_code,quality,route.slot,int(sockets) if sockets.isdigit() else None,form)
        if reason:
            QMessageBox.information(self,'请核对截图条件',reason+'。请修正后重新带入；原查询条件未修改。')
            return False
        if route.mode == "grand_charm_blue":
            self.show_grand_charm()
        elif route.mode == "small_charm_blue":
            self.show_small_charm()
        elif route.mode == "blue_jewel":
            self.show_blue_jewel()
        elif route.mode == "rare_jewel":
            self.show_rare_jewel()
        elif route.mode == "blue_accessory":
            self.show_blue_accessory(route.slot)
        elif route.mode == "blue_armor":
            self.show_blue_armor(route.family)
            self._select_combo_data(self.blue_armor_base_combo, route.base_code)
            self._select_combo_data(self.blue_armor_form_combo, form)
            self._select_combo_data(self.blue_armor_socket_combo, int(sockets) if sockets.isdigit() else None)
            self.blue_armor_defense_min.clear()
            self.blue_armor_defense_max.clear()
            if defense:
                self.blue_armor_defense_min.setText(defense)
                self.blue_armor_defense_max.setText(defense)
        elif route.mode == "blue_helmet":
            self.show_blue_helmet(route.family)
            self._select_combo_data(self.blue_helmet_base_combo, route.base_code)
            self._select_combo_data(self.blue_helmet_form_combo, form)
            self._select_combo_data(self.blue_helmet_socket_combo, int(sockets) if sockets.isdigit() else None)
        elif route.mode == "blue_weapon":
            self.show_blue_weapon(route.weapon_kind)
            self._select_combo_data(self.blue_weapon_base_combo, route.base_code)
            self._select_combo_data(self.blue_weapon_form_combo, form)
            self._select_combo_data(self.blue_weapon_socket_combo, int(sockets) if sockets.isdigit() else None)
        elif route.mode in {"yellow_accessory", "crafted"}:
            if route.mode == "crafted":
                self.show_crafted(route.slot, route.weapon_kind)
            else:
                self.show_yellow_accessory(route.slot, route.weapon_kind)
            self._select_combo_data(
                self.yellow_accessory_base_combo,
                route.base_code,
            )
            if route.mode != "crafted":
                self._select_combo_data(self.yellow_accessory_form_combo, form)
                self._select_combo_data(self.yellow_accessory_socket_combo, int(sockets) if sockets.isdigit() else None)
        else:
            return False
        if route.mode in {"blue_helmet", "blue_armor", "blue_weapon", "yellow_accessory", "crafted"}:
            matches = tuple(m for m in matches if m.definition.key != "sockets")
        applied = self._ocr_add_magic_conditions(
            route.mode,
            matches,
            values,
        )
        self.footer_status.setText(
            f"OCR 已带入魔法/亮金装备：{getattr(identity, 'base_name', '')}"
            + (f"，带入 {applied}/{len(matches)} 条词条" if matches else "，请核对底材和孔数")
            + ("，其余条件未找到唯一对应项，请核对" if applied < len(matches) else "")
        )
        return True

    def _ocr_add_magic_conditions(
        self,
        mode: str,
        matches,
        overrides: dict,
    ) -> int:
        if mode == "grand_charm_blue":
            return self._ocr_add_from_page(
                self.grand_charm_category_combo,
                self.grand_charm_affix_combo,
                self.grand_charm_add_button,
                self.grand_charm_condition_widgets,
                self._refresh_grand_charm_affix_options,
                lambda category: grand_charm_query.affixes_for_category(
                    category,
                    self.grand_charm_profession_combo.currentData() or "",
                ),
                matches,
                overrides,
                prepare=self._ocr_prepare_grand_charm,
            )
        if mode == "small_charm_blue":
            return self._ocr_add_from_page(
                self.small_charm_category_combo,
                self.small_charm_affix_combo,
                self.small_charm_add_button,
                self.small_charm_condition_widgets,
                self._refresh_small_charm_options,
                small_charm_query.affixes_for_category,
                matches,
                overrides,
            )
        if mode == "blue_jewel":
            return self._ocr_add_from_page(
                self.blue_jewel_category_combo,
                self.blue_jewel_affix_combo,
                self.blue_jewel_add_button,
                self.blue_jewel_condition_widgets,
                self._refresh_blue_jewel_options,
                blue_jewel_query.affixes_for_category,
                matches,
                overrides,
            )
        if mode == "rare_jewel":
            return self._ocr_add_from_page(
                self.rare_jewel_category_combo,
                self.rare_jewel_affix_combo,
                self.rare_jewel_add_button,
                self.rare_jewel_condition_widgets,
                self._refresh_rare_jewel_options,
                rare_jewel_query.affixes_for_category,
                matches,
                overrides,
            )
        if mode == "blue_accessory":
            return self._ocr_add_from_page(
                self.blue_accessory_category_combo,
                self.blue_accessory_affix_combo,
                self.blue_accessory_add_button,
                self.blue_accessory_condition_widgets,
                self._refresh_blue_accessory_options,
                lambda category: blue_accessory_query.affixes_for_category(
                    self.current_blue_accessory_slot,
                    category,
                ),
                matches,
                overrides,
            )
        if mode == "blue_armor":
            return self._ocr_add_from_page(
                self.blue_armor_category_combo,
                self.blue_armor_affix_combo,
                self.blue_armor_add_button,
                self.blue_armor_condition_widgets,
                self._refresh_blue_armor_options,
                lambda category: blue_armor_query.affixes_for_category(
                    self.current_blue_armor_family,
                    category,
                ),
                matches,
                overrides,
            )
        if mode == "blue_helmet":
            return self._ocr_add_from_page(
                self.blue_helmet_category_combo,
                self.blue_helmet_affix_combo,
                self.blue_helmet_add_button,
                self.blue_helmet_condition_widgets,
                self._refresh_blue_helmet_options,
                lambda category: blue_helmet_query.affixes_for_category(
                    self.current_blue_helmet_family,
                    category,
                ),
                matches,
                overrides,
            )
        if mode == "blue_weapon":
            return self._ocr_add_from_page(
                self.blue_weapon_category_combo,
                self.blue_weapon_affix_combo,
                self.blue_weapon_add_button,
                self.blue_weapon_condition_widgets,
                self._refresh_blue_weapon_options,
                self._blue_options,
                matches,
                overrides,
            )
        if mode in {"yellow_accessory", "crafted"}:
            return self._ocr_add_from_page(
                self.yellow_accessory_category_combo,
                self.yellow_accessory_affix_combo,
                self.yellow_accessory_add_button,
                self.yellow_accessory_condition_widgets,
                self._refresh_yellow_accessory_options,
                self._yellow_options,
                matches,
                overrides,
            )
        return 0

    def _ocr_add_from_page(
        self,
        category_combo: QComboBox,
        affix_combo: QComboBox,
        add_button,
        widgets: dict,
        refresh,
        provider,
        matches,
        overrides: dict,
        *,
        prepare=None,
    ) -> int:
        added = 0
        for match in matches:
            if match.status != "pending" and (match.status != "matched" or match.value is None):
                continue
            # Resolve across all categories before committing any condition.
            ranked = []
            for category_index in range(category_combo.count()):
                category = category_combo.itemData(category_index) or ""
                if prepare is not None:
                    category_combo.setCurrentIndex(category_index)
                    prepare(match, category)
                for candidate in provider(category):
                    score = ocr_query_apply.condition_match_score(match, candidate)
                    if score >= 50:
                        ranked.append((score, category_index, candidate["key"]))
            if not ranked:
                continue
            top = max(row[0] for row in ranked)
            winners = {(index, key) for score, index, key in ranked if score == top}
            if len({key for _, key in winners}) != 1:
                continue
            index, key = min(winners)
            category_combo.setCurrentIndex(index)
            if prepare is not None:
                prepare(match, category_combo.currentData() or "")
            refresh()
            if affix_combo.property("staffGrouping"):
                selector = next((g for c,g in (
                    (self.blue_helmet_affix_combo,self.blue_helmet_skill_tree_combo),
                    (self.blue_weapon_affix_combo,self.blue_weapon_claw_tree_combo),
                    (self.yellow_accessory_affix_combo,self.yellow_accessory_claw_tree_combo),
                ) if c is affix_combo), None)
                candidate = next((row for row in provider(category_combo.currentData() or "") if row["key"]==key),None)
                if selector is not None and candidate:
                    selector.setCurrentIndex(selector.findData(group_for(candidate["label"],key,candidate.get("skill_family",""))))
                    refresh()
            option = affix_combo.findData(key)
            if option < 0:
                continue
            affix_combo.setCurrentIndex(option)
            add_button.click()
            data = widgets.get(key)
            if data is None:
                continue
            if key in {"amplify_damage", "knockback"}:
                added += 1
                continue
            text = ocr_query_apply.field_text(overrides, match.definition.key)
            if not text:
                text = match.value_text or str(match.value)
            number = re.search(r"[-+]?\d+(?:\.\d+)?", text)
            if number is None:
                number_text = str(match.value)
            else:
                number_text = number.group(0).lstrip("+")
            high_text = re.split("[–~]", text)[-1].lstrip("+") if re.search("[–~]", text) else number_text
            if match.status == "pending":
                number_text = high_text = ""
            if len(data) == 3 and isinstance(data[1], dict):
                component_inputs = data[1]
                for component_key, inputs in component_inputs.items():
                    component_definition = inputs[2]
                    if ocr_query_apply.condition_match_score(
                        match,
                        component_definition,
                    ) >= 50:
                        inputs[0].setText(number_text)
                        inputs[1].setText(high_text)
                        break
            else:
                data[1].setText(number_text)
                data[2].setText(high_text)
            added += 1
        return added

    def _ocr_prepare_grand_charm(self, match, category: str) -> None:
        if category != "技能类":
            return
        source = getattr(match.definition, "key", "")
        if source.startswith("skill_tab:"):
            source = source.split(":", 1)[1]
        prefix = source.split("_", 1)[0]
        profession = {
            "amazon": "亚马逊",
            "sorceress": "法师",
            "necromancer": "死灵法师",
            "paladin": "圣骑士",
            "barbarian": "野蛮人",
            "druid": "德鲁伊",
            "assassin": "刺客",
            "warlock": "术士",
        }.get(prefix, "")
        if profession:
            self._select_combo_data(
                self.grand_charm_profession_combo,
                profession,
            )

    def _apply_ocr_currency(
        self,
        identity,
        payload: dict,
    ) -> bool:
        route = ocr_query_apply.currency_route(
            payload.get("lines") or ()
        )
        if route is None:
            return False
        item = currency_query.item_for(route.currency_key)
        self.show_currency({
            "item_key": item["key"],
            "card": item["card"],
            "label": item["label"],
        })
        self.footer_status.setText(f"OCR 已带入通货：{item['label']}")
        return True

    def _on_tree_item_clicked(
        self,
        item: QTreeWidgetItem,
        _column: int,
    ) -> None:
        if item.childCount():
            item.setExpanded(not item.isExpanded())

    def _on_tree_selection(self) -> None:
        selected = self.tree.selectedItems()
        if not selected:
            return
        payload = selected[0].data(0, Qt.ItemDataRole.UserRole)
        if not isinstance(payload, dict):
            return
        if payload == self._nav_payload:
            if self.content_stack.currentWidget() is self.ocr_workspace:
                self.return_to_manual_lookup()
            return
        self._nav_payload = dict(payload)
        self._discard_query()
        if payload.get("kind") == "white_reference":
            self.show_white_reference(payload["base_code"])
            return
        if payload.get("kind") == "reference":
            self.current_slug = ""
            self.current_detail = None
            self.current_mode = "reference"
            self.query_button.setEnabled(False)
            self.detail_title.setText(payload["label"] + " · 仅参考")
            self.detail_meta.setText("此目录项暂不提供查价，请选择有效装备或底材。")
            self.footer_status.setText("仅参考，不会提交上一件装备的查询")
            self.content_stack.setCurrentWidget(self.reference_page)
            return
        if payload.get("kind") == "equipment":
            slug = payload.get("slug") or ""
            if not slug:
                return
            self.current_slug = slug
            self.show_item(slug)
        elif payload.get("kind") == "helmet_base":
            self.current_slug = ""
            self.current_mode = "helmet"
            self.show_helmet_search()
        elif payload.get("kind") == "barbarian_helmet":
            self.current_slug = ""
            self.current_mode = "barbarian_helmet"
            self.show_barbarian_helmet_search()
        elif payload.get("kind") == "druid_helmet":
            self.current_slug = ""
            self.current_mode = "druid_helmet"
            self.show_druid_helmet_search()
        elif payload.get("kind") == "mercenary_body_armor":
            self.current_slug = ""
            self.current_mode = "mercenary_body_armor"
            self.show_body_armor_search()
        elif payload.get("kind") == "character_body_armor":
            self.current_slug = ""
            self.current_mode = "character_body_armor"
            self.show_character_body_search()
        elif payload.get("kind") == "monarch_shield":
            self.current_slug = ""
            self.current_mode = "monarch_shield"
            self.show_monarch_shield_search()
        elif payload.get("kind") == "paladin_shield":
            self.current_slug = ""
            self.current_mode = "paladin_shield"
            self.show_paladin_shield_search()
        elif payload.get("kind") == "warlock_book":
            self.current_slug = ""
            self.current_mode = "warlock_book"
            self.show_warlock_book_search()
        elif payload.get("kind") == "necro_head":
            self.current_slug = ""
            self.current_mode = "necro_head"
            self.show_necro_head_search()
        elif payload.get("kind") == "bow_elite":
            self.current_slug = ""
            self.current_mode = "bow_elite"
            self.show_bow_search(payload.get("base_code") or "", staff=payload.get("staff",False))
        elif payload.get("kind") == "polearm_elite":
            self.current_slug = ""
            self.current_mode = "polearm_elite"
            self.show_polearm_search(payload.get("base_code") or "")
        elif payload.get("kind") == "selected_weapon":
            self.current_slug = ""
            self.current_mode = "selected_weapon"
            self.show_selected_weapon_search(
                payload.get("weapon_kind") or "斧",
                payload.get("base_code") or "",
            )
        elif payload.get("kind") == "wand_skill":
            self.current_slug = ""
            self.current_mode = "wand_skill"
            self.show_wand_search(payload.get("base_code") or "")
        elif payload.get("kind") == "scepter_skill":
            self.current_slug = ""
            self.current_mode = "scepter_skill"
            self.show_scepter_search(payload.get("base_code") or "")
        elif payload.get("kind") == "small_scepter":
            self.current_slug = ""
            self.current_mode = "small_scepter"
            self.show_small_scepter_search(payload.get("base_code") or "")
        elif payload.get("kind") == "dagger_skill":
            self.current_slug = ""
            self.current_mode = "dagger_skill"
            self.show_dagger_search(payload.get("base_code") or "")
        elif payload.get("kind") == "claw_skill":
            self.current_slug = ""
            self.current_mode = "claw_skill"
            self.show_claw_search(payload.get("base_code") or "")
        elif payload.get("kind") == "set_item":
            self.current_slug = ""
            self.current_mode = "set_item"
            self.show_set_item(payload.get("item_key") or "")
        elif payload.get("kind") == "shield_runeword":
            self.current_slug = ""
            self.current_mode = "shield_runeword"
            self.show_shield_runeword(
                payload.get("runeword_key") or ""
            )
        elif payload.get("kind") == "helmet_runeword":
            self.current_slug = ""
            self.current_mode = "helmet_runeword"
            self.show_helmet_runeword(
                payload.get("runeword_key") or ""
            )
        elif payload.get("kind") == "body_runeword":
            self.current_slug = ""
            self.current_mode = "body_runeword"
            self.show_body_runeword(
                payload.get("runeword_key") or ""
            )
        elif payload.get("kind") == "weapon_runeword":
            self.current_slug = ""
            self.current_mode = "weapon_runeword"
            self.show_weapon_runeword(
                payload.get("runeword_key") or ""
            )
        elif payload.get("kind") == "currency":
            self.current_slug = ""
            self.current_mode = "currency"
            self.show_currency(payload)
        elif payload.get("kind") == "grand_charm_blue":
            self.current_slug = ""
            self.current_mode = "grand_charm_blue"
            self.show_grand_charm()
        elif payload.get("kind") == "small_charm_blue":
            self.current_slug = ""
            self.current_mode = "small_charm_blue"
            self.show_small_charm()
        elif payload.get("kind") == "blue_jewel":
            self.current_slug = ""
            self.current_mode = "blue_jewel"
            self.show_blue_jewel()
        elif payload.get("kind") == "rare_jewel":
            self.current_slug = ""
            self.current_mode = "rare_jewel"
            self.show_rare_jewel()
        elif payload.get("kind") == "blue_accessory":
            self.current_slug = ""
            self.current_mode = "blue_accessory"
            self.show_blue_accessory(payload.get("slot") or "ring")
        elif payload.get("kind") == "blue_armor":
            self.current_slug = ""
            self.current_mode = "blue_armor"
            self.show_blue_armor(payload.get("family") or "body")
        elif payload.get("kind") == "blue_helmet":
            self.current_slug = ""
            self.current_mode = "blue_helmet"
            self.show_blue_helmet(payload.get("family") or "circlet")
        elif payload.get("kind") == "blue_weapon":
            self.current_slug = ""
            self.current_mode = "blue_weapon"
            self.show_blue_weapon(payload.get("category") or "法球")
        elif payload.get("kind") == "yellow_accessory":
            self.current_slug = ""
            self.current_mode = "yellow_accessory"
            self.show_yellow_accessory(
                payload.get("slot") or "ring",
                payload.get("weapon_category") or "",
            )
        elif payload.get("kind") == "crafted":
            self.current_slug=""
            self.current_mode="crafted"
            self.show_crafted(payload.get("slot") or "ring",payload.get("weapon_category") or "")

    # ------------------------------------------------------------------ detail

    def _clear_detail(self) -> None:
        while self.detail_layout.count():
            item = self.detail_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.variable_inputs.clear()
        self.mutex_combos.clear()
        self.mutex_value_inputs.clear()
        self.state_combos.clear()

    def _new_block(self, object_name: str) -> tuple[QFrame, QVBoxLayout]:
        frame = QFrame()
        frame.setObjectName(object_name)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(5)
        return frame, layout

    def _update_mutex_value_inputs(self, combo: QComboBox) -> None:
        widgets = self.mutex_value_inputs.get(id(combo))
        if widgets is None:
            return
        container, low, high = widgets
        option = combo.currentData()
        variable = (
            isinstance(option, dict)
            and isinstance(option.get("minimum"), int)
            and isinstance(option.get("maximum"), int)
            and option["minimum"] != option["maximum"]
        )
        container.setVisible(variable)
        if not variable:
            return
        minimum = option["minimum"]
        maximum = option["maximum"]
        low.setText("")
        high.setText("")
        low.setPlaceholderText(str(minimum))
        high.setPlaceholderText(str(maximum))
        low.setProperty("default_value", str(minimum))
        high.setProperty("default_value", str(maximum))

    def _populate_grouped_affix_combo(
        self,
        combo: QComboBox,
        affixes,
    ) -> None:
        combo.clear()
        current_group = ""
        for affix in affixes:
            group = affix.get("group") or ""
            if group and group != current_group:
                combo.addItem(f"──────── {group} ────────", None)
                item = combo.model().item(combo.count() - 1)
                if item is not None:
                    item.setEnabled(False)
                current_group = group
            combo.addItem(affix["label"], affix["key"])
        first = next((i for i in range(combo.count()) if combo.itemData(i) not in (None,"")), -1)
        if first >= 0:
            combo.setCurrentIndex(first)

    def _refresh_grand_charm_professions(self, *_args) -> None:
        is_skill = (
            self.grand_charm_category_combo.currentData()
            == "技能类"
        )
        self.grand_charm_profession_label.setVisible(is_skill)
        self.grand_charm_profession_combo.setVisible(is_skill)
        self._refresh_grand_charm_affix_options()

    def _refresh_grand_charm_affix_options(self, *_args) -> None:
        category = self.grand_charm_category_combo.currentData() or ""
        profession = (
            self.grand_charm_profession_combo.currentData() or ""
            if category == "技能类"
            else ""
        )
        self.grand_charm_affix_combo.clear()
        for affix in grand_charm_query.affixes_for_category(
            category,
            profession,
        ):
            self.grand_charm_affix_combo.addItem(
                affix["label"],
                affix["key"],
            )
        self._refresh_grand_charm_add_button()

    def _refresh_grand_charm_add_button(self, *_args) -> None:
        key = self.grand_charm_affix_combo.currentData() or ""
        definition = grand_charm_query.AFFIX_BY_KEY.get(key)
        has_skill = any(
            grand_charm_query.AFFIX_BY_KEY[item_key]["kind"] == "skill"
            for item_key in getattr(
                self,
                "grand_charm_condition_widgets",
                {},
            )
        )
        self.grand_charm_add_button.setEnabled(
            bool(key) and key not in getattr(
                self,
                "grand_charm_condition_widgets",
                {},
            )
            and not (
                definition
                and definition["kind"] == "skill"
                and has_skill
            )
        )

    def _clear_grand_charm_conditions(self) -> None:
        self.grand_charm_condition_widgets = {}
        while self.grand_charm_condition_layout.count():
            item = self.grand_charm_condition_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def _remove_grand_charm_condition(self, key: str) -> None:
        widgets = self.grand_charm_condition_widgets.pop(key, None)
        if widgets is None:
            return
        container = widgets[0]
        container.setParent(None)
        container.deleteLater()
        self._refresh_grand_charm_add_button()

    def _add_grand_charm_condition(self) -> None:
        key = self.grand_charm_affix_combo.currentData() or ""
        if not key or key in self.grand_charm_condition_widgets:
            return
        affix = grand_charm_query.affix_definition(key)
        container = QFrame()
        container.setObjectName("variableBlock")
        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(8, 5, 8, 5)
        container_layout.setSpacing(4)
        remove = _condition_remove_button()
        remove.clicked.connect(
            lambda _checked=False, item_key=key: (
                self._remove_grand_charm_condition(item_key)
            )
        )
        component_keys = affix.get("components") or (key,)
        if affix["kind"] == "composite":
            header = QHBoxLayout()
            header.addWidget(remove)
            label = QLabel(affix["label"])
            label.setMinimumWidth(150)
            header.addWidget(label)
            header.addStretch(1)
            container_layout.addLayout(header)
            component_inputs = {}
            for component_key in component_keys:
                component = grand_charm_query.affix_definition(
                    component_key
                )
                row = QHBoxLayout()
                row.addSpacing(30)
                row.addWidget(QLabel(component["label"]))
                low = QLineEdit()
                low.setValidator(QIntValidator(
                    component["minimum"],
                    component["maximum"],
                    low,
                ))
                row.addWidget(low, 1)
                row.addWidget(QLabel("–"))
                high = QLineEdit()
                high.setValidator(QIntValidator(
                    component["minimum"],
                    component["maximum"],
                    high,
                ))
                row.addWidget(high, 1)
                self._set_defense_placeholders(
                    low,
                    high,
                    component["minimum"],
                    component["maximum"],
                )
                container_layout.addLayout(row)
                component_inputs[component_key] = (
                    low,
                    high,
                    component,
                )
            widget_data = (container, component_inputs, affix)
        else:
            row = QHBoxLayout()
            row.addWidget(remove)
            label = QLabel(affix["label"])
            label.setMinimumWidth(150)
            row.addWidget(label)
            low = QLineEdit()
            low.setValidator(QIntValidator(
                affix["minimum"], affix["maximum"], low
            ))
            row.addWidget(low)
            row.addWidget(QLabel("–"))
            high = QLineEdit()
            high.setValidator(QIntValidator(
                affix["minimum"], affix["maximum"], high
            ))
            row.addWidget(high)
            row.addStretch(1)
            self._set_defense_placeholders(
                low,
                high,
                affix["minimum"],
                affix["maximum"],
            )
            container_layout.addLayout(row)
            widget_data = (container, low, high, affix)
        self._normalize_line_edits(container)
        self.grand_charm_condition_layout.addWidget(container)
        self.grand_charm_condition_widgets[key] = widget_data
        self._refresh_grand_charm_add_button()

    def show_grand_charm(self) -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_detail = None
        self.current_result = None
        self.current_mode = "grand_charm_blue"
        self.detail_title.setText("蓝色超大护身符")
        self.detail_meta.setText(
            "护身符 · 超大护身符 · 可组合词条"
        )
        self._clear_grand_charm_conditions()
        self.grand_charm_category_combo.setCurrentIndex(0)
        self.grand_charm_profession_combo.setCurrentIndex(0)
        self._refresh_grand_charm_professions()
        self.grand_charm_query_button.setText("开始查价")
        self._enable_when_idle(self.grand_charm_query_button)
        self.grand_charm_progress_label.setText("")
        self.footer_status.setText("护身符 · 蓝色超大护身符")
        self.content_stack.setCurrentWidget(self.grand_charm_page)

    def _refresh_small_charm_options(self, *_args) -> None:
        category = self.small_charm_category_combo.currentData() or ""
        self.small_charm_affix_combo.clear()
        for affix in small_charm_query.affixes_for_category(category):
            self.small_charm_affix_combo.addItem(
                affix["label"],
                affix["key"],
            )
        self._refresh_small_charm_add_button()

    def _refresh_small_charm_add_button(self, *_args) -> None:
        key = self.small_charm_affix_combo.currentData() or ""
        self.small_charm_add_button.setEnabled(
            bool(key)
            and key not in getattr(
                self,
                "small_charm_condition_widgets",
                {},
            )
        )

    def _clear_small_charm_conditions(self) -> None:
        self.small_charm_condition_widgets = {}
        while self.small_charm_condition_layout.count():
            item = self.small_charm_condition_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def _remove_small_charm_condition(self, key: str) -> None:
        widgets = self.small_charm_condition_widgets.pop(key, None)
        if widgets is None:
            return
        container = widgets[0]
        container.setParent(None)
        container.deleteLater()
        self._refresh_small_charm_add_button()

    def _add_small_charm_condition(self) -> None:
        key = self.small_charm_affix_combo.currentData() or ""
        if not key or key in self.small_charm_condition_widgets:
            return
        affix = small_charm_query.affix_definition(key)
        container = QFrame()
        container.setObjectName("variableBlock")
        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(8, 5, 8, 5)
        container_layout.setSpacing(4)
        remove = _condition_remove_button()
        remove.clicked.connect(
            lambda _checked=False, item_key=key: (
                self._remove_small_charm_condition(item_key)
            )
        )
        components = affix.get("components") or (key,)
        if affix["kind"] == "composite":
            header = QHBoxLayout()
            header.addWidget(remove)
            label = QLabel(affix["label"])
            label.setMinimumWidth(150)
            header.addWidget(label)
            header.addStretch(1)
            container_layout.addLayout(header)
            component_inputs = {}
            for component_key in components:
                component = small_charm_query.affix_definition(
                    component_key
                )
                low_bound, high_bound = (
                    affix.get("component_limits", {})
                    .get(
                        component_key,
                        (
                            component["minimum"],
                            component["maximum"],
                        ),
                    )
                )
                row = QHBoxLayout()
                row.addSpacing(30)
                row.addWidget(QLabel(component["label"]))
                low = QLineEdit()
                low.setValidator(QIntValidator(
                    low_bound,
                    high_bound,
                    low,
                ))
                row.addWidget(low, 1)
                row.addWidget(QLabel("–"))
                high = QLineEdit()
                high.setValidator(QIntValidator(
                    low_bound,
                    high_bound,
                    high,
                ))
                row.addWidget(high, 1)
                self._set_defense_placeholders(
                    low,
                    high,
                    low_bound,
                    high_bound,
                )
                container_layout.addLayout(row)
                component_inputs[component_key] = (
                    low,
                    high,
                    {
                        **component,
                        "minimum": low_bound,
                        "maximum": high_bound,
                    },
                )
            widget_data = (container, component_inputs, affix)
        else:
            row = QHBoxLayout()
            row.addWidget(remove)
            label = QLabel(affix["label"])
            label.setMinimumWidth(150)
            row.addWidget(label)
            low = QLineEdit()
            low.setValidator(QIntValidator(
                affix["minimum"], affix["maximum"], low
            ))
            row.addWidget(low)
            row.addWidget(QLabel("–"))
            high = QLineEdit()
            high.setValidator(QIntValidator(
                affix["minimum"], affix["maximum"], high
            ))
            row.addWidget(high)
            row.addStretch(1)
            self._set_defense_placeholders(
                low,
                high,
                affix["minimum"],
                affix["maximum"],
            )
            container_layout.addLayout(row)
            widget_data = (container, low, high, affix)
        self._normalize_line_edits(container)
        self.small_charm_condition_layout.addWidget(container)
        self.small_charm_condition_widgets[key] = widget_data
        self._refresh_small_charm_add_button()

    def show_small_charm(self) -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_detail = None
        self.current_result = None
        self.current_mode = "small_charm_blue"
        self.detail_title.setText("蓝色小型护身符")
        self.detail_meta.setText(
            "护身符 · 小型护身符 · 可组合词条"
        )
        self._clear_small_charm_conditions()
        self.small_charm_category_combo.setCurrentIndex(0)
        self._refresh_small_charm_options()
        self.small_charm_query_button.setText("开始查价")
        self._enable_when_idle(self.small_charm_query_button)
        self.small_charm_progress_label.setText("")
        self.footer_status.setText("护身符 · 蓝色小型护身符")
        self.content_stack.setCurrentWidget(self.small_charm_page)

    def _refresh_blue_jewel_options(self, *_args) -> None:
        category = self.blue_jewel_category_combo.currentData() or ""
        self.blue_jewel_affix_combo.clear()
        for affix in blue_jewel_query.affixes_for_category(category):
            self.blue_jewel_affix_combo.addItem(
                affix["label"],
                affix["key"],
            )
        self._refresh_blue_jewel_add_button()

    def _refresh_blue_jewel_add_button(self, *_args) -> None:
        key = self.blue_jewel_affix_combo.currentData() or ""
        self.blue_jewel_add_button.setEnabled(
            bool(key)
            and key not in getattr(
                self,
                "blue_jewel_condition_widgets",
                {},
            )
        )

    def _clear_blue_jewel_conditions(self) -> None:
        self.blue_jewel_condition_widgets = {}
        while self.blue_jewel_condition_layout.count():
            item = self.blue_jewel_condition_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def _remove_blue_jewel_condition(self, key: str) -> None:
        widgets = self.blue_jewel_condition_widgets.pop(key, None)
        if widgets is None:
            return
        container = widgets[0]
        container.setParent(None)
        container.deleteLater()
        self._refresh_blue_jewel_add_button()

    def _add_blue_jewel_condition(self) -> None:
        key = self.blue_jewel_affix_combo.currentData() or ""
        if not key or key in self.blue_jewel_condition_widgets:
            return
        affix = blue_jewel_query.affix_definition(key)
        container = QFrame()
        container.setObjectName("variableBlock")
        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(8, 5, 8, 5)
        container_layout.setSpacing(4)
        remove = _condition_remove_button()
        remove.clicked.connect(
            lambda _checked=False, item_key=key: (
                self._remove_blue_jewel_condition(item_key)
            )
        )
        components = affix.get("components") or (key,)
        if affix["kind"] == "composite":
            header = QHBoxLayout()
            header.addWidget(remove)
            label = QLabel(affix["label"])
            label.setMinimumWidth(170)
            header.addWidget(label)
            header.addStretch(1)
            container_layout.addLayout(header)
            component_inputs = {}
            for component_key in components:
                component = blue_jewel_query.affix_definition(
                    component_key
                )
                row = QHBoxLayout()
                row.addSpacing(30)
                row.addWidget(QLabel(component["label"]))
                low = QLineEdit()
                low.setValidator(QIntValidator(
                    component["minimum"],
                    component["maximum"],
                    low,
                ))
                row.addWidget(low, 1)
                row.addWidget(QLabel("–"))
                high = QLineEdit()
                high.setValidator(QIntValidator(
                    component["minimum"],
                    component["maximum"],
                    high,
                ))
                row.addWidget(high, 1)
                self._set_defense_placeholders(
                    low,
                    high,
                    component["minimum"],
                    component["maximum"],
                )
                container_layout.addLayout(row)
                component_inputs[component_key] = (
                    low,
                    high,
                    component,
                )
            widget_data = (container, component_inputs, affix)
        else:
            row = QHBoxLayout()
            row.addWidget(remove)
            label = QLabel(affix["label"])
            label.setMinimumWidth(170)
            row.addWidget(label)
            low = QLineEdit()
            low.setValidator(QIntValidator(
                affix["minimum"], affix["maximum"], low
            ))
            row.addWidget(low)
            row.addWidget(QLabel("–"))
            high = QLineEdit()
            high.setValidator(QIntValidator(
                affix["minimum"], affix["maximum"], high
            ))
            row.addWidget(high)
            row.addStretch(1)
            self._set_defense_placeholders(
                low,
                high,
                affix["minimum"],
                affix["maximum"],
            )
            container_layout.addLayout(row)
            widget_data = (container, low, high, affix)
        self._normalize_line_edits(container)
        self.blue_jewel_condition_layout.addWidget(container)
        self.blue_jewel_condition_widgets[key] = widget_data
        self._refresh_blue_jewel_add_button()

    def show_blue_jewel(self) -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_detail = None
        self.current_result = None
        self.current_mode = "blue_jewel"
        self.detail_title.setText("蓝色魔法珠宝")
        self.detail_meta.setText(
            "珠宝 · 蓝色品质 · 主词条与副词条"
        )
        self._clear_blue_jewel_conditions()
        self.blue_jewel_category_combo.setCurrentIndex(0)
        self._refresh_blue_jewel_options()
        self.blue_jewel_query_button.setText("开始查价")
        self._enable_when_idle(self.blue_jewel_query_button)
        self.blue_jewel_progress_label.setText("")
        self.footer_status.setText("珠宝 · 蓝色魔法珠宝")
        self.content_stack.setCurrentWidget(self.blue_jewel_page)

    def _refresh_blue_accessory_options(self, *_args) -> None:
        category = self.blue_accessory_category_combo.currentData() or ""
        self._populate_grouped_affix_combo(
            self.blue_accessory_affix_combo,
            blue_accessory_query.affixes_for_category(
                self.current_blue_accessory_slot,
                category,
            ),
        )
        self._refresh_blue_accessory_add_button()

    def _refresh_blue_accessory_add_button(self, *_args) -> None:
        key = self.blue_accessory_affix_combo.currentData() or ""
        selected = getattr(
            self,
            "blue_accessory_condition_widgets",
            {},
        )
        self.blue_accessory_add_button.setEnabled(
            bool(key) and key not in selected and len(selected) < 2
        )

    def _clear_blue_accessory_conditions(self) -> None:
        self.blue_accessory_condition_widgets = {}
        while self.blue_accessory_condition_layout.count():
            item = self.blue_accessory_condition_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def _remove_blue_accessory_condition(self, key: str) -> None:
        widgets = self.blue_accessory_condition_widgets.pop(key, None)
        if widgets is None:
            return
        container = widgets[0]
        container.setParent(None)
        container.deleteLater()
        self._refresh_blue_accessory_add_button()

    def _add_blue_accessory_condition(self) -> None:
        key = self.blue_accessory_affix_combo.currentData() or ""
        if (
            not key
            or key in self.blue_accessory_condition_widgets
            or len(self.blue_accessory_condition_widgets) >= 2
        ):
            return
        affix = blue_accessory_query.affix_definition(
            key,
            self.current_blue_accessory_slot,
        )
        container = QFrame()
        container.setObjectName("variableBlock")
        container_layout = QHBoxLayout(container)
        container_layout.setContentsMargins(8, 5, 8, 5)
        container_layout.setSpacing(4)
        remove = _condition_remove_button()
        remove.clicked.connect(
            lambda _checked=False, item_key=key: (
                self._remove_blue_accessory_condition(item_key)
            )
        )
        container_layout.addWidget(remove)
        label = QLabel(affix["label"])
        label.setMinimumWidth(210)
        container_layout.addWidget(label)
        low = QLineEdit()
        low.setValidator(QIntValidator(
            affix["minimum"], affix["maximum"], low
        ))
        container_layout.addWidget(low, 1)
        container_layout.addWidget(QLabel("–"))
        high = QLineEdit()
        high.setValidator(QIntValidator(
            affix["minimum"], affix["maximum"], high
        ))
        container_layout.addWidget(high, 1)
        self._set_defense_placeholders(
            low,
            high,
            affix["minimum"],
            affix["maximum"],
        )
        self._normalize_line_edits(container)
        self.blue_accessory_condition_layout.addWidget(container)
        self.blue_accessory_condition_widgets[key] = (
            container, low, high, affix
        )
        self._refresh_blue_accessory_add_button()

    def show_blue_accessory(self, slot: str) -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_detail = None
        self.current_result = None
        self.current_mode = "blue_accessory"
        self.current_blue_accessory_slot = slot
        title = blue_accessory_query.slot_label(slot)
        self.detail_title.setText(title)
        self.detail_meta.setText(
            "蓝色魔法装备 · 最多2条词缀"
        )
        self.blue_accessory_title.setText(title)
        self.blue_accessory_meta.setText(
            "蓝色品质 · 单前缀 + 单后缀 · 跟随全局区服选择"
        )
        self._clear_blue_accessory_conditions()
        self.blue_accessory_category_combo.blockSignals(True)
        self.blue_accessory_category_combo.clear()
        for category in blue_accessory_query.CATEGORY_ORDER[slot]:
            self.blue_accessory_category_combo.addItem(
                category,
                category,
            )
        self.blue_accessory_category_combo.setCurrentIndex(0)
        self.blue_accessory_category_combo.blockSignals(False)
        self.blue_accessory_note.setText({"ring":"蓝色戒指：最多组合2条合法词缀，可筛法力、施法、抗性等。", "amulet":"蓝色项链：最多组合2条合法词缀，可筛职业/技能树、施法、抗性等。", "gloves":"蓝色手套：最多组合2条合法词缀，可筛攻速、允许的技能树、属性和抗性；以当前词条菜单为准。"}[slot])
        self._refresh_blue_accessory_options()
        self.blue_accessory_query_button.setText("开始查价")
        self._enable_when_idle(self.blue_accessory_query_button)
        self.blue_accessory_progress_label.setText("")
        self.footer_status.setText(f"蓝色魔法装备 · {title}")
        self.content_stack.setCurrentWidget(self.blue_accessory_page)

    def _refresh_blue_armor_options(self, *_args) -> None:
        category = self.blue_armor_category_combo.currentData() or ""
        self.blue_armor_affix_combo.clear()
        for affix in blue_armor_query.affixes_for_category(
            self.current_blue_armor_family,
            category,
        ):
            self.blue_armor_affix_combo.addItem(
                affix["label"],
                affix["key"],
            )
        self._refresh_blue_armor_add_button()

    def _refresh_blue_armor_add_button(self, *_args) -> None:
        key = self.blue_armor_affix_combo.currentData() or ""
        selected = getattr(self, "blue_armor_condition_widgets", {})
        self.blue_armor_add_button.setEnabled(
            bool(key) and key not in selected and len(selected) < 2
        )

    def _clear_blue_armor_conditions(self) -> None:
        self.blue_armor_condition_widgets = {}
        while self.blue_armor_condition_layout.count():
            item = self.blue_armor_condition_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def _remove_blue_armor_condition(self, key: str) -> None:
        widgets = self.blue_armor_condition_widgets.pop(key, None)
        if widgets is None:
            return
        container = widgets[0]
        container.setParent(None)
        container.deleteLater()
        self._refresh_blue_armor_add_button()

    def _add_blue_armor_condition(self) -> None:
        key = self.blue_armor_affix_combo.currentData() or ""
        if (
            not key
            or key in self.blue_armor_condition_widgets
            or len(self.blue_armor_condition_widgets) >= 2
        ):
            return
        affix = blue_armor_query.affix_definition(
            key,
            self.current_blue_armor_family,
        )
        container = QFrame()
        container.setObjectName("variableBlock")
        layout = QHBoxLayout(container)
        layout.setContentsMargins(8, 5, 8, 5)
        remove = _condition_remove_button()
        remove.clicked.connect(
            lambda _checked=False, item_key=key: (
                self._remove_blue_armor_condition(item_key)
            )
        )
        layout.addWidget(remove)
        label = QLabel(affix["label"])
        label.setMinimumWidth(200)
        layout.addWidget(label)
        low = QLineEdit()
        low.setValidator(QIntValidator(
            affix["minimum"], affix["maximum"], low
        ))
        layout.addWidget(low, 1)
        layout.addWidget(QLabel("–"))
        high = QLineEdit()
        high.setValidator(QIntValidator(
            affix["minimum"], affix["maximum"], high
        ))
        layout.addWidget(high, 1)
        self._set_defense_placeholders(
            low,
            high,
            affix["minimum"],
            affix["maximum"],
        )
        self._normalize_line_edits(container)
        self.blue_armor_condition_layout.addWidget(container)
        self.blue_armor_condition_widgets[key] = (
            container, low, high, affix
        )
        self._refresh_blue_armor_add_button()

    def show_blue_armor(self, family: str) -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_detail = None
        self.current_result = None
        self.current_mode = "blue_armor"
        self.current_blue_armor_family = family
        title = blue_armor_query.family_label(family)
        self.detail_title.setText(title)
        self.detail_meta.setText(
            "蓝色魔法装备 · 底材、孔数与词条联合筛选"
        )
        self.blue_armor_title.setText(title)
        self.blue_armor_base_combo.clear()
        self.blue_armor_base_combo.addItem("不限", "")
        for base in blue_armor_query.base_options(family):
            self.blue_armor_base_combo.addItem(
                f"{base['name']}（{base['grade']}）",
                base["code"],
            )
        self.blue_armor_socket_combo.setCurrentIndex(0)
        self.blue_armor_form_combo.setCurrentIndex(0)
        self.blue_armor_defense_min.clear()
        self.blue_armor_defense_max.clear()
        self._clear_blue_armor_conditions()
        self.blue_armor_category_combo.clear()
        for category in blue_armor_query.STAT_GROUPS[family]:
            self.blue_armor_category_combo.addItem(category, category)
        self._refresh_blue_armor_options()
        self.blue_armor_query_button.setText("开始查价")
        self._enable_when_idle(self.blue_armor_query_button)
        self.blue_armor_progress_label.setText("")
        self.footer_status.setText(f"蓝色魔法装备 · {title}")
        self._refresh_capabilities("blue_armor")
        self.content_stack.setCurrentWidget(self.blue_armor_page)

    @staticmethod
    def _staff_group_choices(container, group_combo, affix_combo, affixes, active):
        # Bow/javelin class skill tabs are fixed group affixes, not individual spells.
        use_groups = active and bool(affixes) and any(
            row["key"] not in {"bow_staff","javelin_staff"} for row in affixes)
        container.setVisible(use_groups)
        affix_combo.setProperty("staffGrouping", use_groups)
        if not use_groups:
            return affixes
        by_group = {}
        for row in affixes:
            by_group.setdefault(group_for(row["label"], row["key"], row.get("skill_family","")), []).append(row)
        groups = tuple(by_group)
        previous = group_combo.currentData() or ""
        if tuple(group_combo.itemData(i) for i in range(1, group_combo.count())) != groups:
            group_combo.blockSignals(True)
            group_combo.clear()
            group_combo.addItem("选择技能系…", "")
            for group in groups:
                group_combo.addItem(group, group)
            group_combo.setCurrentIndex(max(0, group_combo.findData(previous)))
            group_combo.blockSignals(False)
        tree = group_combo.currentData() or ""
        return tuple(by_group.get(tree, ()))

    def _refresh_blue_helmet_options(self, *_args) -> None:
        category = self.blue_helmet_category_combo.currentData() or ""
        combo = self.blue_helmet_affix_combo
        combo.clear()
        affixes = blue_helmet_query.affixes_for_category(self.current_blue_helmet_family, category)
        affixes = self._staff_group_choices(self.blue_helmet_skill_tree_container,
            self.blue_helmet_skill_tree_combo, combo, affixes, category == "底材技能")
        if combo.property("staffGrouping"):
            combo.addItem("选择具体技能…" if affixes else "请先选择技能系…", "")
        for affix in affixes:
            combo.addItem(affix["label"], affix["key"])
        self._refresh_blue_helmet_add_button()

    def _refresh_blue_helmet_add_button(self, *_args) -> None:
        key = self.blue_helmet_affix_combo.currentData() or ""
        selected = getattr(self, "blue_helmet_condition_widgets", {})
        self.blue_helmet_add_button.setEnabled(
            bool(key) and key not in selected and len(selected) < 2
        )

    def _clear_blue_helmet_conditions(self) -> None:
        self.blue_helmet_condition_widgets = {}
        while self.blue_helmet_condition_layout.count():
            item = self.blue_helmet_condition_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def _remove_blue_helmet_condition(self, key: str) -> None:
        widgets = self.blue_helmet_condition_widgets.pop(key, None)
        if widgets is None:
            return
        container = widgets[0]
        container.setParent(None)
        container.deleteLater()
        self._refresh_blue_helmet_add_button()

    def _add_blue_helmet_condition(self) -> None:
        key = self.blue_helmet_affix_combo.currentData() or ""
        if (
            not key
            or key in self.blue_helmet_condition_widgets
            or len(self.blue_helmet_condition_widgets) >= 2
        ):
            return
        affix = blue_helmet_query.affix_definition(
            key,
            self.current_blue_helmet_family,
        )
        container = QFrame()
        container.setObjectName("variableBlock")
        layout = QHBoxLayout(container)
        layout.setContentsMargins(8, 5, 8, 5)
        remove = _condition_remove_button()
        remove.clicked.connect(
            lambda _checked=False, item_key=key: (
                self._remove_blue_helmet_condition(item_key)
            )
        )
        layout.addWidget(remove)
        label = QLabel(affix["label"])
        label.setMinimumWidth(200)
        layout.addWidget(label)
        low = QLineEdit()
        low.setValidator(QIntValidator(
            affix["minimum"], affix["maximum"], low
        ))
        layout.addWidget(low, 1)
        layout.addWidget(QLabel("–"))
        high = QLineEdit()
        high.setValidator(QIntValidator(
            affix["minimum"], affix["maximum"], high
        ))
        layout.addWidget(high, 1)
        self._set_defense_placeholders(
            low, high, affix["minimum"], affix["maximum"]
        )
        self._normalize_line_edits(container)
        self.blue_helmet_condition_layout.addWidget(container)
        self.blue_helmet_condition_widgets[key] = (
            container, low, high, affix
        )
        self._refresh_blue_helmet_add_button()

    def show_blue_helmet(self, family: str) -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_detail = None
        self.current_result = None
        self.current_mode = "blue_helmet"
        self.current_blue_helmet_family = family
        title = blue_helmet_query.family_label(family)
        self.detail_title.setText(title)
        self.detail_meta.setText(
            "蓝色魔法头盔 · 底材、孔数与词条联合筛选"
        )
        self.blue_helmet_title.setText(title)
        self.blue_helmet_base_combo.clear()
        self.blue_helmet_base_combo.addItem("不限", "")
        for base in blue_helmet_query.base_options(family):
            self.blue_helmet_base_combo.addItem(
                f"{base['name']}（{base['grade']}）",
                base["code"],
            )
        self.blue_helmet_socket_combo.setCurrentIndex(0)
        self.blue_helmet_form_combo.setCurrentIndex(0)
        self._clear_blue_helmet_conditions()
        self.blue_helmet_category_combo.clear()
        for category in blue_helmet_query.CATEGORY_ORDER[family]:
            self.blue_helmet_category_combo.addItem(category, category)
        self._refresh_blue_helmet_options()
        self.blue_helmet_query_button.setText("开始查价")
        self._enable_when_idle(self.blue_helmet_query_button)
        self.blue_helmet_progress_label.setText("")
        self.footer_status.setText(f"蓝色魔法装备 · {title}")
        self._refresh_capabilities("blue_helmet")
        self.content_stack.setCurrentWidget(self.blue_helmet_page)

    @staticmethod
    def _sync_skill_groups(combo, groups, provider):
        previous = combo.currentData()
        blocked = combo.blockSignals(True)
        try:
            combo.clear()
            for group in groups:
                if group in {"技能词条", "底材技能", "配方词条"} and not provider(group):
                    continue
                combo.addItem(group, group)
            combo.setCurrentIndex(max(0, combo.findData(previous)))
        finally:
            combo.blockSignals(blocked)

    def _blue_options(self, group):
        return blue_weapon_query.affixes_for_category(
            group, self.current_blue_weapon_category, self.blue_weapon_base_combo.currentData() or ""
        )

    def _blue_base_changed(self, *_args):
        self._sync_skill_groups(self.blue_weapon_category_combo, blue_weapon_query.STAT_CATEGORIES,
                                self._blue_options)
        self._refresh_blue_weapon_options()
        valid = {row['key'] for group in blue_weapon_query.STAT_CATEGORIES for row in self._blue_options(group)}
        widgets = getattr(self, 'blue_weapon_condition_widgets', {})
        removed = [key for key in widgets if key not in valid]
        labels = [widgets[key][3].get("label",key) for key in removed]
        for key in removed:
            self._remove_blue_weapon_condition(key)
        if labels:
            self.footer_status.setText('已移除与新底材不兼容的词条：' + '、'.join(labels))

    def _yellow_options(self, group):
        module = crafted_query if self.current_crafted_mode else yellow_accessory_query
        return module.affixes_for_category(
            group, self.current_yellow_accessory_slot, self.current_yellow_weapon_category,
            self.yellow_accessory_base_combo.currentData() or ""
        )

    def _yellow_base_changed(self, *_args):
        module = crafted_query if self.current_crafted_mode else yellow_accessory_query
        self._sync_skill_groups(self.yellow_accessory_category_combo, module.GROUPS, self._yellow_options)
        self._refresh_yellow_accessory_options()
        valid = {row['key'] for group in module.GROUPS for row in self._yellow_options(group)}
        widgets = getattr(self, 'yellow_accessory_condition_widgets', {})
        removed = [key for key in widgets if key not in valid]
        labels = [widgets[key][3].get("label",key) for key in removed]
        for key in removed:
            self._remove_yellow_accessory_condition(key)
        if labels:
            self.footer_status.setText('已移除与新底材/配方不兼容的词条：' + '、'.join(labels))

    def _refresh_blue_weapon_options(self, *_args) -> None:
        category = self.blue_weapon_category_combo.currentData() or ""
        combo = self.blue_weapon_affix_combo
        combo.clear()
        affixes = self._staff_group_choices(self.blue_weapon_claw_tree_container,
            self.blue_weapon_claw_tree_combo, combo, self._blue_options(category), category == "底材技能")
        if combo.property("staffGrouping"):
            combo.addItem("选择具体技能…" if affixes else "请先选择技能系…", "")
        for affix in affixes:
            combo.addItem(affix["label"], affix["key"])
        self._refresh_blue_weapon_add_button()

    def _refresh_blue_weapon_add_button(self, *_args) -> None:
        key = self.blue_weapon_affix_combo.currentData() or ""
        selected = getattr(self, "blue_weapon_condition_widgets", {})
        definition = (
            blue_weapon_query.affix_definition(key) if key else {}
        )
        staff_count = sum(
            widgets[3]["kind"] == "staff_skill"
            for widgets in selected.values()
        )
        nonstaff_count = len(selected) - staff_count
        allowed = (
            bool(key)
            and key not in selected
            and len(selected) < 3
            and (
                definition.get("kind") != "staff_skill"
                or staff_count < 1
            )
            and (
                definition.get("kind") == "staff_skill"
                or nonstaff_count < 2
            )
        )
        if definition.get("kind") in {"skill_tab", "class_skill"}:
            allowed = allowed and not self._has_random_skill(selected)
        self.blue_weapon_add_button.setEnabled(allowed)

    def _clear_blue_weapon_conditions(self) -> None:
        self.blue_weapon_condition_widgets = {}
        while self.blue_weapon_condition_layout.count():
            item = self.blue_weapon_condition_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def _remove_blue_weapon_condition(self, key: str) -> None:
        widgets = self.blue_weapon_condition_widgets.pop(key, None)
        if widgets is None:
            return
        widgets[0].deleteLater()
        self._refresh_blue_weapon_add_button()

    def _add_blue_weapon_condition(self) -> None:
        key = self.blue_weapon_affix_combo.currentData() or ""
        if not key or key in self.blue_weapon_condition_widgets or len(self.blue_weapon_condition_widgets) >= 3:
            return
        affix = blue_weapon_query.affix_definition(key)
        container = QFrame()
        container.setObjectName("variableBlock")
        row = QHBoxLayout(container)
        remove = _condition_remove_button()
        remove.clicked.connect(lambda _checked=False, item_key=key: self._remove_blue_weapon_condition(item_key))
        row.addWidget(remove)
        label = QLabel(affix["label"])
        label.setMinimumWidth(210)
        row.addWidget(label)
        low, high = QLineEdit(), QLineEdit()
        low.setValidator(QIntValidator(affix["minimum"], affix["maximum"], low))
        high.setValidator(QIntValidator(affix["minimum"], affix["maximum"], high))
        row.addWidget(low, 1)
        row.addWidget(QLabel("–"))
        row.addWidget(high, 1)
        self._set_defense_placeholders(low, high, affix["minimum"], affix["maximum"])
        self._normalize_line_edits(container)
        self.blue_weapon_condition_layout.addWidget(container)
        self.blue_weapon_condition_widgets[key] = (container, low, high, affix)
        self._refresh_blue_weapon_add_button()

    def show_blue_weapon(self, category: str) -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_detail = None
        self.current_result = None
        self.current_mode = "blue_weapon"
        self.current_blue_weapon_category = category
        title = f"蓝色魔法武器 · {category}"
        self.detail_title.setText(title)
        self.detail_meta.setText("蓝色武器 · 子类、底材、孔数与词条联合筛选")
        self.blue_weapon_title.setText(title)
        self.blue_weapon_base_combo.clear()
        self.blue_weapon_base_combo.addItem("不限", "")
        for base in blue_weapon_query.base_options(category):
            self.blue_weapon_base_combo.addItem(blue_weapon_query.base_label(base), base["code"])
        self.blue_weapon_socket_combo.setCurrentIndex(0)
        self.blue_weapon_form_combo.setCurrentIndex(0)
        self._clear_blue_weapon_conditions()
        self.blue_weapon_category_combo.setCurrentIndex(0)
        self._blue_base_changed()
        self.blue_weapon_claw_tree_combo.blockSignals(True)
        self.blue_weapon_claw_tree_combo.setCurrentIndex(0)
        self.blue_weapon_claw_tree_combo.blockSignals(False)
        self._refresh_blue_weapon_options()
        self._enable_when_idle(self.blue_weapon_query_button)
        self.blue_weapon_progress_label.setText("")
        self.footer_status.setText(title)
        self._refresh_capabilities("blue_weapon")
        self.content_stack.setCurrentWidget(self.blue_weapon_page)

    def _refresh_yellow_accessory_options(self, *_args) -> None:
        category = self.yellow_accessory_category_combo.currentData() or ""
        combo = self.yellow_accessory_affix_combo
        combo.clear()
        affixes = self._staff_group_choices(self.yellow_accessory_claw_tree_container,
            self.yellow_accessory_claw_tree_combo, combo, self._yellow_options(category), category == "底材技能")
        if combo.property("staffGrouping"):
            combo.addItem("选择具体技能…" if affixes else "请先选择技能系…", "")
            for affix in affixes:
                combo.addItem(affix["label"], affix["key"])
        else:
            self._populate_grouped_affix_combo(combo, affixes)
        self._refresh_yellow_accessory_add_button()

    @staticmethod
    def _has_random_skill(selected):
        return any(row[3].get("kind") in {"skill_tab", "class_skill"} for row in selected.values())

    def _refresh_yellow_accessory_add_button(self, *_args) -> None:
        key = self.yellow_accessory_affix_combo.currentData() or ""
        selected = getattr(self, "yellow_accessory_condition_widgets", {})
        conflict = (self.yellow_accessory_category_combo.currentData() == "技能词条"
                    and self._has_random_skill(selected))
        self.yellow_accessory_add_button.setToolTip("职业全技能和技能树最多选择一项" if conflict else "")
        self.yellow_accessory_add_button.setEnabled(bool(key) and key not in selected and len(selected) < 6 and not conflict)

    def _clear_yellow_accessory_conditions(self) -> None:
        self.yellow_accessory_condition_widgets = {}
        while self.yellow_accessory_condition_layout.count():
            item = self.yellow_accessory_condition_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()

    def _remove_yellow_accessory_condition(self, key: str) -> None:
        widgets = self.yellow_accessory_condition_widgets.pop(key, None)
        if widgets:
            widgets[0].deleteLater(); self._refresh_yellow_accessory_add_button()

    def _add_yellow_accessory_condition(self) -> None:
        key = self.yellow_accessory_affix_combo.currentData() or ""
        if not key or key in self.yellow_accessory_condition_widgets or len(self.yellow_accessory_condition_widgets) >= 6:
            return
        affix = (crafted_query.affix_definition(key,self.current_yellow_accessory_slot) if self.current_crafted_mode else yellow_accessory_query.affix_definition(key,self.current_yellow_accessory_slot))
        container = QFrame(); container.setObjectName("variableBlock")
        row = QHBoxLayout(container); remove = _condition_remove_button()
        remove.clicked.connect(lambda _c=False,k=key:self._remove_yellow_accessory_condition(k))
        row.addWidget(remove)
        label = QLabel(affix["label"])
        label.setMinimumWidth(230)
        row.addWidget(label)
        if affix.get("presence"):
            low = high = None
            row.addWidget(QLabel("必备"))
        else:
            low,high=QLineEdit(),QLineEdit()
            for box in (low,high):
                box.setValidator(QIntValidator(affix["minimum"],affix["maximum"],box))
            row.addWidget(low)
            row.addWidget(QLabel("–"))
            row.addWidget(high)
            self._set_defense_placeholders(low,high,affix["minimum"],affix["maximum"])
        row.addStretch(1)
        self._normalize_line_edits(container)
        self.yellow_accessory_condition_layout.addWidget(container)
        self.yellow_accessory_condition_widgets[key]=(container,low,high,affix)
        self._refresh_yellow_accessory_add_button()

    def show_yellow_accessory(self, slot: str, weapon_category: str = "") -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_detail = None
        self.current_crafted_mode = False
        self.current_yellow_accessory_slot=slot; self.current_yellow_weapon_category=weapon_category; self.current_mode="yellow_accessory"
        for idx in range(2, self.yellow_accessory_base_area.layout().count()):
            self.yellow_accessory_base_area.layout().itemAt(idx).widget().show()
        title=yellow_accessory_query.LABELS[slot] + (f" · {weapon_category}" if weapon_category else "")
        self.detail_title.setText(title); self.detail_meta.setText("黄色亮金装备 · 最多6条稀有词缀")
        self.yellow_accessory_title.setText(title); self._clear_yellow_accessory_conditions()
        self.yellow_accessory_base_area.setVisible(slot not in {"ring","amulet"})
        self.yellow_accessory_base_combo.clear(); self.yellow_accessory_base_combo.addItem("不限","")
        previous = ""
        for base in yellow_accessory_query.base_options_for(slot,weapon_category):
            section = base.get("section","")
            if section and section != previous:
                self.yellow_accessory_base_combo.insertSeparator(self.yellow_accessory_base_combo.count())
                previous = section
            label = blue_weapon_query.base_label(base)
            self.yellow_accessory_base_combo.addItem(f"{section} · {label}" if section else label, base["code"])
        self.yellow_accessory_socket_combo.setCurrentIndex(0)
        self.yellow_accessory_form_combo.setCurrentIndex(0)
        self.yellow_accessory_category_combo.setCurrentIndex(0)
        self._yellow_base_changed()
        self.yellow_accessory_claw_tree_combo.blockSignals(True)
        self.yellow_accessory_claw_tree_combo.setCurrentIndex(0)
        self.yellow_accessory_claw_tree_combo.blockSignals(False)
        self._refresh_yellow_accessory_options()
        self._enable_when_idle(self.yellow_accessory_query_button)
        self.yellow_accessory_progress_label.setText("")
        self._refresh_capabilities("yellow_accessory")
        self.content_stack.setCurrentWidget(self.yellow_accessory_page)

    def show_crafted(self, slot: str, weapon_category: str = "") -> None:
        self._discard_query()
        self.current_slug = ""
        if slot not in crafted_query.LABELS:
            raise ValueError("手工查价仅支持戒指、项链和手套。")
        self.show_yellow_accessory(slot)
        self.current_crafted_mode = True
        self.current_mode = "crafted"
        title = crafted_query.LABELS[slot]
        self.detail_title.setText(title)
        self.yellow_accessory_title.setText(title)
        self.detail_meta.setText("橙色手工装备 · 配方属性与随机词缀")
        if slot == "gloves":
            layout = self.yellow_accessory_base_area.layout()
            for idx in range(2, layout.count()):
                layout.itemAt(idx).widget().hide()
            combo = self.yellow_accessory_base_combo
            combo.blockSignals(True)
            combo.clear()
            combo.addItem("不限", "")
            for code, family in crafted_rules.FAMILY.items():
                base = yellow_accessory_query.BASE_BY_CODE[slot][code]
                combo.addItem(f"{family} · {blue_weapon_query.base_label(base)}", code)
            combo.blockSignals(False)
        self._yellow_base_changed()
        self._refresh_capabilities("yellow_accessory")

    def _refresh_rare_jewel_options(self, *_args) -> None:
        category = self.rare_jewel_category_combo.currentData() or ""
        self.rare_jewel_affix_combo.clear()
        for affix in rare_jewel_query.affixes_for_category(category):
            self.rare_jewel_affix_combo.addItem(
                affix["label"],
                affix["key"],
            )
        self._refresh_rare_jewel_add_button()

    def _refresh_rare_jewel_add_button(self, *_args) -> None:
        key = self.rare_jewel_affix_combo.currentData() or ""
        selected = getattr(self, "rare_jewel_condition_widgets", {})
        self.rare_jewel_add_button.setEnabled(
            bool(key) and key not in selected and len(selected) < 4
        )

    def _clear_rare_jewel_conditions(self) -> None:
        self.rare_jewel_condition_widgets = {}
        while self.rare_jewel_condition_layout.count():
            item = self.rare_jewel_condition_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def _remove_rare_jewel_condition(self, key: str) -> None:
        widgets = self.rare_jewel_condition_widgets.pop(key, None)
        if widgets is None:
            return
        container = widgets[0]
        container.setParent(None)
        container.deleteLater()
        self._refresh_rare_jewel_add_button()

    def _add_rare_jewel_condition(self) -> None:
        key = self.rare_jewel_affix_combo.currentData() or ""
        if (
            not key
            or key in self.rare_jewel_condition_widgets
            or len(self.rare_jewel_condition_widgets) >= 4
        ):
            return
        affix = rare_jewel_query.affix_definition(key)
        container = QFrame()
        container.setObjectName("variableBlock")
        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(8, 5, 8, 5)
        container_layout.setSpacing(4)
        remove = _condition_remove_button()
        remove.clicked.connect(
            lambda _checked=False, item_key=key: (
                self._remove_rare_jewel_condition(item_key)
            )
        )
        components = affix.get("components") or (key,)
        if affix["kind"] == "composite":
            header = QHBoxLayout()
            header.addWidget(remove)
            label = QLabel(affix["label"])
            label.setMinimumWidth(190)
            header.addWidget(label)
            header.addStretch(1)
            container_layout.addLayout(header)
            component_inputs = {}
            for component_key in components:
                component = rare_jewel_query.affix_definition(
                    component_key
                )
                row = QHBoxLayout()
                row.addSpacing(30)
                row.addWidget(QLabel(component["label"]))
                low = QLineEdit()
                low.setValidator(QIntValidator(
                    component["minimum"],
                    component["maximum"],
                    low,
                ))
                row.addWidget(low, 1)
                row.addWidget(QLabel("–"))
                high = QLineEdit()
                high.setValidator(QIntValidator(
                    component["minimum"],
                    component["maximum"],
                    high,
                ))
                row.addWidget(high, 1)
                self._set_defense_placeholders(
                    low,
                    high,
                    component["minimum"],
                    component["maximum"],
                )
                container_layout.addLayout(row)
                component_inputs[component_key] = (
                    low,
                    high,
                    component,
                )
            widget_data = (container, component_inputs, affix)
        else:
            row = QHBoxLayout()
            row.addWidget(remove)
            label = QLabel(affix["label"])
            label.setMinimumWidth(190)
            row.addWidget(label)
            low = QLineEdit()
            low.setValidator(QIntValidator(
                affix["minimum"], affix["maximum"], low
            ))
            row.addWidget(low)
            row.addWidget(QLabel("–"))
            high = QLineEdit()
            high.setValidator(QIntValidator(
                affix["minimum"], affix["maximum"], high
            ))
            row.addWidget(high)
            row.addStretch(1)
            self._set_defense_placeholders(
                low,
                high,
                affix["minimum"],
                affix["maximum"],
            )
            container_layout.addLayout(row)
            widget_data = (container, low, high, affix)
        self._normalize_line_edits(container)
        self.rare_jewel_condition_layout.addWidget(container)
        self.rare_jewel_condition_widgets[key] = widget_data
        self._refresh_rare_jewel_add_button()

    def show_rare_jewel(self) -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_detail = None
        self.current_result = None
        self.current_mode = "rare_jewel"
        self.detail_title.setText("黄色亮金珠宝")
        self.detail_meta.setText(
            "珠宝 · 亮金品质 · 最多4条词缀"
        )
        self._clear_rare_jewel_conditions()
        self.rare_jewel_category_combo.setCurrentIndex(0)
        self._refresh_rare_jewel_options()
        self.rare_jewel_query_button.setText("开始查价")
        self._enable_when_idle(self.rare_jewel_query_button)
        self.rare_jewel_progress_label.setText("")
        self.footer_status.setText("珠宝 · 黄色亮金珠宝")
        self.content_stack.setCurrentWidget(self.rare_jewel_page)

    def show_currency(self, payload: dict) -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_detail = None
        self.current_result = None
        item_key = payload.get("item_key") or (
            f"{payload.get('card', '')}::{payload.get('label', '')}"
        )
        item = currency_query.item_for(item_key)
        self.current_mode = "currency"
        self.current_currency_key = item["key"]
        self.detail_title.setText(item["label"])
        self.detail_meta.setText(
            f"通货 · {item['card']} · "
            f"{'关键词查询' if item['keyword'] else '类目查询'}"
        )
        self.currency_title.setText(item["label"])
        self.currency_meta.setText(
            f"{item['card']} · "
            f"{'关键词：' + item['keyword'] if item['keyword'] else '指定类目'}"
        )
        self.currency_query_button.setText("开始查价")
        self._enable_when_idle(self.currency_query_button)
        self.currency_progress_label.setText("")
        self.footer_status.setText(f"通货 · {item['card']} · {item['label']}")
        self.content_stack.setCurrentWidget(self.currency_page)

    def show_detail_view(self) -> None:
        # Leaving a running query to edit is distinct from explicit cancel
        # (which retains a partial result). Do not let a late result reappear.
        if self.queries.busy:
            self._discard_query()
            self.footer_status.setText("正在结束上一查询，可调整条件")
        elif self.content_stack.currentWidget() is self.result_page:
            self._discard_query()
        if self.current_mode == "white_reference":
            self.content_stack.setCurrentWidget(self.white_reference_page)
            self.white_reference_query_button.setText("开始查价")
            self._enable_when_idle(self.white_reference_query_button)
        elif self.current_mode == "reference":
            self.content_stack.setCurrentWidget(self.reference_page)
        elif self.current_mode == "blue_jewel":
            self.content_stack.setCurrentWidget(self.blue_jewel_page)
            self.blue_jewel_query_button.setText("开始查价")
            self._enable_when_idle(self.blue_jewel_query_button)
        elif self.current_mode == "rare_jewel":
            self.content_stack.setCurrentWidget(self.rare_jewel_page)
            self.rare_jewel_query_button.setText("开始查价")
            self._enable_when_idle(self.rare_jewel_query_button)
        elif self.current_mode == "blue_accessory":
            self.content_stack.setCurrentWidget(self.blue_accessory_page)
            self.blue_accessory_query_button.setText("开始查价")
            self._enable_when_idle(self.blue_accessory_query_button)
        elif self.current_mode == "blue_armor":
            self.content_stack.setCurrentWidget(self.blue_armor_page)
            self.blue_armor_query_button.setText("开始查价")
            self._enable_when_idle(self.blue_armor_query_button)
        elif self.current_mode == "blue_helmet":
            self.content_stack.setCurrentWidget(self.blue_helmet_page)
            self.blue_helmet_query_button.setText("开始查价")
            self._enable_when_idle(self.blue_helmet_query_button)
        elif self.current_mode == "blue_weapon":
            self.content_stack.setCurrentWidget(self.blue_weapon_page)
            self.blue_weapon_query_button.setText("开始查价")
            self._enable_when_idle(self.blue_weapon_query_button)
        elif self.current_mode == "yellow_accessory":
            self.content_stack.setCurrentWidget(self.yellow_accessory_page)
            self._enable_when_idle(self.yellow_accessory_query_button)
        elif self.current_mode == "crafted":
            self.content_stack.setCurrentWidget(self.yellow_accessory_page)
            self._enable_when_idle(self.yellow_accessory_query_button)
        elif self.current_mode == "small_charm_blue":
            self.content_stack.setCurrentWidget(self.small_charm_page)
            self.small_charm_query_button.setText("开始查价")
            self._enable_when_idle(self.small_charm_query_button)
        elif self.current_mode == "grand_charm_blue":
            self.content_stack.setCurrentWidget(self.grand_charm_page)
            self.grand_charm_query_button.setText("开始查价")
            self._enable_when_idle(self.grand_charm_query_button)
        elif self.current_mode == "currency":
            self.content_stack.setCurrentWidget(self.currency_page)
            self.currency_query_button.setText("开始查价")
            self._enable_when_idle(self.currency_query_button)
        elif self.current_mode == "weapon_runeword":
            self.content_stack.setCurrentWidget(self.weapon_runeword_page)
            self.weapon_runeword_query_button.setText("开始查价")
            self._enable_when_idle(self.weapon_runeword_query_button)
        elif self.current_mode == "body_runeword":
            self.content_stack.setCurrentWidget(self.body_runeword_page)
            self.body_runeword_query_button.setText("开始查价")
            self._enable_when_idle(self.body_runeword_query_button)
        elif self.current_mode == "helmet_runeword":
            self.content_stack.setCurrentWidget(self.helmet_runeword_page)
            self.helmet_runeword_query_button.setText("开始查价")
            self._enable_when_idle(self.helmet_runeword_query_button)
        elif self.current_mode == "shield_runeword":
            self.content_stack.setCurrentWidget(self.shield_runeword_page)
            self.runeword_query_button.setText("开始查价")
            self._enable_when_idle(self.runeword_query_button)
        elif self.current_mode == "set_item":
            self.content_stack.setCurrentWidget(self.set_item_page)
            self.set_query_button.setText("开始查价")
            self._enable_when_idle(self.set_query_button)
        elif self.current_mode == "claw_skill":
            self.content_stack.setCurrentWidget(self.claw_page)
            self.claw_query_button.setText("开始查价")
            self._refresh_claw_query_button()
        elif self.current_mode == "dagger_skill":
            self.content_stack.setCurrentWidget(self.dagger_page)
            self.dagger_query_button.setText("开始查价")
            self._enable_when_idle(self.dagger_query_button)
        elif self.current_mode == "small_scepter":
            self.content_stack.setCurrentWidget(self.small_scepter_page)
            self.small_scepter_query_button.setText("开始查价")
            self._enable_when_idle(self.small_scepter_query_button)
        elif self.current_mode == "scepter_skill":
            self.content_stack.setCurrentWidget(self.scepter_page)
            self.scepter_query_button.setText("开始查价")
            self._enable_when_idle(self.scepter_query_button)
        elif self.current_mode == "wand_skill":
            self.content_stack.setCurrentWidget(self.wand_page)
            self.wand_query_button.setText("开始查价")
            self._enable_when_idle(self.wand_query_button)
        elif self.current_mode == "selected_weapon":
            self.content_stack.setCurrentWidget(self.selected_weapon_page)
            self.selected_query_button.setText("开始查价")
            self._enable_when_idle(self.selected_query_button)
        elif self.current_mode == "polearm_elite":
            self.content_stack.setCurrentWidget(self.polearm_page)
            self.polearm_query_button.setText("开始查价")
            self._enable_when_idle(self.polearm_query_button)
        elif self.current_mode == "bow_elite":
            self.content_stack.setCurrentWidget(self.bow_page)
            self.bow_query_button.setText("开始查价")
            self._enable_when_idle(self.bow_query_button)
        elif self.current_mode == "necro_head":
            self.content_stack.setCurrentWidget(self.necro_head_page)
            self.necro_query_button.setText("开始查价")
            self._enable_when_idle(self.necro_query_button)
        elif self.current_mode == "warlock_book":
            self.content_stack.setCurrentWidget(self.warlock_book_page)
            self.warlock_query_button.setText("开始查价")
            self._enable_when_idle(self.warlock_query_button)
        elif self.current_mode == "paladin_shield":
            self.content_stack.setCurrentWidget(self.paladin_shield_page)
            self.paladin_query_button.setText("开始查价")
            self._enable_when_idle(self.paladin_query_button)
        elif self.current_mode == "monarch_shield":
            self.content_stack.setCurrentWidget(self.monarch_shield_page)
            self.monarch_query_button.setText("开始查价")
            self._enable_when_idle(self.monarch_query_button)
        elif self.current_mode == "character_body_armor":
            self.content_stack.setCurrentWidget(self.character_body_page)
            self.character_body_query_button.setText("开始查价")
            self._enable_when_idle(self.character_body_query_button)
        elif self.current_mode == "mercenary_body_armor":
            self.content_stack.setCurrentWidget(self.body_armor_page)
            self.body_query_button.setText("开始查价")
            self._enable_when_idle(self.body_query_button)
        elif self.current_mode == "druid_helmet":
            self.content_stack.setCurrentWidget(self.druid_helmet_page)
            self.druid_query_button.setText("开始查价")
            self._enable_when_idle(self.druid_query_button)
        elif self.current_mode == "barbarian_helmet":
            self.content_stack.setCurrentWidget(self.barbarian_helmet_page)
            self.barbarian_query_button.setText("开始查价")
            self._enable_when_idle(self.barbarian_query_button)
        elif self.current_mode == "helmet":
            self.content_stack.setCurrentWidget(self.helmet_page)
            self.helmet_query_button.setText("开始查价")
            self._enable_when_idle(self.helmet_query_button)
        else:
            self.content_stack.setCurrentWidget(self.detail_page)
            self.query_button.setText("开始查价")
            if self.current_slug:
                self._enable_when_idle(self.query_button)
            else:
                self.query_button.setEnabled(False)

    def _refresh_helmet_bounds(self, *_args) -> None:
        if not hasattr(self, "helmet_bounds_label"):
            return
        form = self.helmet_form_combo.currentData() or "无形"
        code = self.helmet_base_combo.currentData() or ""
        codes = (code,) if code else ()
        bounds = helmet_base_logic.defense_bounds(form, codes)
        self.helmet_bounds_label.setText(
            f"可能范围：{bounds.minimum}–{bounds.maximum}"
        )
        self._set_defense_placeholders(
            self.helmet_defense_min_edit,
            self.helmet_defense_max_edit,
            bounds.minimum,
            bounds.maximum,
        )

    @staticmethod
    def _set_defense_placeholders(
        minimum_edit: QLineEdit,
        maximum_edit: QLineEdit,
        minimum: int,
        maximum: int,
    ) -> None:
        minimum_edit.setPlaceholderText(str(minimum))
        maximum_edit.setPlaceholderText(str(maximum))
        minimum_edit.setProperty("default_value", str(minimum))
        maximum_edit.setProperty("default_value", str(maximum))

    def _refresh_griffon_bounds(self, *_args):
        mode = self.state_combos["镶嵌"].currentData()
        for var in self.current_detail["variable"]:
            key = var["key"]
            if key in core.griffon.FIELDS:
                limits = core.griffon.bounds(key, var["minimum"], var["maximum"], mode)
                self._set_defense_placeholders(*self.variable_inputs[key], *limits)

    def _refresh_implicit_defense_bounds(self, *_args) -> None:
        detail = self.current_detail or {}
        bounds = detail.get("defense_bounds") or {}
        widgets = self.variable_inputs.get("防御")
        if not bounds or widgets is None:
            return
        form_combo = self.state_combos.get("形态")
        form = form_combo.currentData() if form_combo is not None else ""
        if form == "有型":
            form = "有形"
        selected = bounds.get(form or "不限") or bounds.get("不限") or []
        if len(selected) != 2:
            return
        self._set_defense_placeholders(
            widgets[0],
            widgets[1],
            int(selected[0]),
            int(selected[1]),
        )

    @staticmethod
    def _parse_optional_defense(
        minimum_edit: QLineEdit,
        maximum_edit: QLineEdit,
        label: str = "防御",
    ) -> tuple[int, int] | None:
        minimum_text = minimum_edit.text().strip()
        maximum_text = maximum_edit.text().strip()
        if not minimum_text and not maximum_text:
            return None
        minimum = int(
            minimum_text or minimum_edit.property("default_value")
        )
        maximum = int(
            maximum_text or maximum_edit.property("default_value")
        )
        if minimum > maximum:
            raise ValueError(f"{label}范围的低值不能大于高值。")
        return minimum, maximum

    def _refresh_body_bounds(self, *_args) -> None:
        code = self.body_base_combo.currentData() or ""
        minimum, maximum = body_armor_query.defense_bounds(code)
        self._set_defense_placeholders(
            self.body_defense_min_edit,
            self.body_defense_max_edit,
            minimum,
            maximum,
        )

    def _refresh_character_body_bounds(self, *_args) -> None:
        code = self.character_body_base_combo.currentData() or ""
        minimum, maximum = character_body_armor_query.defense_bounds(code)
        self._set_defense_placeholders(
            self.character_body_defense_min_edit,
            self.character_body_defense_max_edit,
            minimum,
            maximum,
        )

    def _refresh_monarch_bounds(self, *_args) -> None:
        if not hasattr(self, "monarch_bounds_label"):
            return
        form = self.monarch_form_combo.currentData() or "不限"
        minimum, maximum = offhand_shield_query.monarch_defense_bounds(
            form
        )
        self.monarch_bounds_label.setText(
            f"可能范围：{minimum}–{maximum}"
        )
        self._set_defense_placeholders(
            self.monarch_defense_min_edit,
            self.monarch_defense_max_edit,
            minimum,
            maximum,
        )

    def _refresh_selected_weapon_inputs(self, *_args) -> None:
        if not hasattr(self, "selected_base_combo"):
            return
        code = self.selected_base_combo.currentData() or ""
        amazon_enabled = (
            self.selected_weapon_kind == "长矛"
            and code in selected_weapon_query.AMAZON_SPEAR_CODES
        )
        self.selected_amazon_skill_check.setVisible(amazon_enabled)
        self.selected_amazon_skill_check.setEnabled(amazon_enabled)
        if not amazon_enabled:
            self.selected_amazon_skill_check.setChecked(False)
        no_eth = code in selected_weapon_query.NO_ETHEREAL_CODES
        i = self.selected_form_combo.findData('无形')
        if i >= 0:self.selected_form_combo.model().item(i).setEnabled(not no_eth)
        if no_eth:
            self.selected_form_combo.setCurrentIndex(self.selected_form_combo.findData('有形'))
        self.selected_form_combo.setEnabled(True)
        if self.current_mode == "selected_weapon":
            n=len(selected_weapon_query.BY_KIND[self.selected_weapon_kind])
            alias={"ame":" · 别名：女杰长枪 / 女族长之长矛","amd":" · 别名：女杰长矛 / 女族长之矛"}.get(code,"")
            self.detail_meta.setText(f"白色武器 · {n}种精选底材 · 形态/孔数/ED/AR/DUR"+alias)

    def _refresh_claw_query_button(self) -> None:
        if not hasattr(self, "claw_query_button"):
            return
        low = claw_query.is_low_claw(self.claw_base_combo.currentData() or '')
        if low and self.claw_skill_editor.rows:
            self.claw_skill_editor.clear_conditions()
        self.claw_skill_editor.setVisible(not low)
        self.claw_skill_editor.setEnabled(not low)
        self.claw_skill_label.setVisible(not low)
        self.claw_skill_label.setText('技能词条（1–3条）')
        self.claw_query_button.setEnabled(self._can_start_query() and (low or bool(self.claw_skill_editor.rows)))

    def _refresh_wand_route(self, *_args) -> None:
        if not hasattr(self, "wand_skill_1_edit"):
            return
        self.wand_socket_0_check.setChecked(False)
        self.wand_socket_2_check.setChecked(False)
        route = self.wand_skill_combo.currentData() or "骨矛"
        if route == "骨矛":
            self.wand_skill_1_label.setText("骨矛")
            self.wand_skill_2_label.setText("骨魂")
            self.wand_skill_2_label.setVisible(True)
            self.wand_skill_1_edit.setText("3")
            self.wand_skill_2_edit.setText("3")
            self.wand_skill_2_edit.setVisible(True)
        else:
            self.wand_skill_1_label.setText("剧毒新星")
            self.wand_skill_2_label.setText("无额外核心")
            self.wand_skill_2_label.setVisible(False)
            self.wand_skill_1_edit.setText("3")
            self.wand_skill_2_edit.setText("0")
            self.wand_skill_2_edit.setVisible(False)

    def _refresh_scepter_route(self, *_args) -> None:
        if not hasattr(self, "scepter_route_combo"):
            return
        self.scepter_socket_0_check.setChecked(False)
        self.scepter_socket_4_check.setChecked(False)
        self.scepter_socket_5_check.setChecked(False)
        route = self.scepter_route_combo.currentData() or "祝福之锤"
        if route == "祝福之锤":
            self.scepter_skill_1_label.setText("祝福之锤")
            self.scepter_skill_2_label.setText("专注")
            self.scepter_skill_1_edit.setText("3")
            self.scepter_skill_2_edit.setText("0")
            self.scepter_socket_5_check.setVisible(False)
        else:
            self.scepter_skill_1_label.setText("天堂之拳")
            self.scepter_skill_2_label.setText("圣光弹")
            self.scepter_skill_1_edit.setText("3")
            self.scepter_skill_2_edit.setText("0")
            self.scepter_socket_5_check.setVisible(True)
        self.scepter_skill_2_label.hide();self.scepter_skill_2_edit.hide()
        white_forms.reset(self,'scepter')
        white_forms.refresh(self,'scepter')

    def _install_capability_controls(self):
        self._capability_choices = {}
        self._capability_check_labels = {}
        for prefix in ("blue_armor","blue_helmet","blue_weapon","yellow_accessory","polearm","selected","wand","small_scepter","claw","dagger","scepter","body","character_body","paladin_shield"):
            combo = getattr(self,prefix + "_base_combo",None)
            if combo is not None:
                combo.currentIndexChanged.connect(lambda _index,p=prefix:self._refresh_capabilities(p))

    def _cap_codes(self, prefix):
        if prefix == "bow":
            return (self.bow_base_code,) if self.bow_base_code else tuple(bow_query.STAFFS if self.staff_mode else bow_query.ELITE_BY_CODE)
        combo = getattr(self,prefix + "_base_combo")
        selected = combo.currentData()
        if isinstance(selected,str) and selected:
            if prefix == "claw" and selected == claw_query.FAST_BASE_CODE:
                return tuple(claw_query.PRIORITY_CODES)
            return (selected,)
        return tuple(combo.itemData(i) for i in range(combo.count()) if isinstance(combo.itemData(i),str) and combo.itemData(i) in caps.ROWS)

    def _restrict_capability_combo(self, combo, allowed, fallback_index=0):
        original = self._capability_choices.setdefault(combo,tuple((combo.itemText(i),combo.itemData(i)) for i in range(combo.count())))
        choices = tuple((label,value) for label,value in original if allowed(value))
        if choices == tuple((combo.itemText(i),combo.itemData(i)) for i in range(combo.count())):
            return
        previous = combo.currentData()
        blocked = combo.blockSignals(True)
        combo.clear()
        for label,value in choices: combo.addItem(label,value)
        index = combo.findData(previous)
        combo.setCurrentIndex(index if index >= 0 else fallback_index)
        combo.blockSignals(blocked)

    def _refresh_capabilities(self,prefix):
        if not hasattr(self,"_capability_choices"): return
        codes = self._cap_codes(prefix)
        quality = "crafted" if prefix == "yellow_accessory" and self.current_crafted_mode else "yellow" if prefix == "yellow_accessory" else "blue" if prefix.startswith("blue_") else "white"
        slot = self.current_yellow_accessory_slot if prefix == "yellow_accessory" else ""
        cap = caps.union_socket_cap(codes,quality,slot)
        sockets = getattr(self,prefix + "_socket_combo",None)
        if sockets is not None:
            self._restrict_capability_combo(sockets,lambda value:not isinstance(value,int) or cap is None or value <= cap)
            sockets.setToolTip("底材许可上限：" + (str(cap)+"孔" if cap is not None else "未确认"))
            label = getattr(self,prefix+"_socket_label",None)
            if label is not None:
                # Non-socketable gear has no user-selectable socket condition.
                visible = cap != 0 and quality != "crafted"
                sockets.setVisible(visible);label.setVisible(visible)
                if not visible:sockets.setCurrentIndex(0)
        checks = getattr(self,prefix + "_socket_checks",None)
        if checks is None:
            checks = [getattr(self,prefix+f"_socket_{n}_check",None) for n in range(7)]
        for n,checkbox in enumerate(checks):
            if checkbox is None:continue
            original=self._capability_check_labels.setdefault(checkbox,checkbox.text())
            if n==0 and cap is not None and "任务" in original:
                import re
                task=re.search(r"任务(\d+)孔",original)
                checkbox.setText(f"0孔（底材上限{cap}孔）" if task and int(task.group(1))>cap else original)
            valid = cap is None or n <= cap
            if not valid:checkbox.setChecked(False)
            checkbox.setEnabled(valid)
            if prefix != "scepter":checkbox.setVisible(valid)
        form = getattr(self,prefix + "_form_combo",None)
        if form is not None and prefix in {"blue_armor","blue_helmet","blue_weapon","yellow_accessory"}:
            allow = caps.union_allows_ethereal(codes,quality)
            if prefix in {"blue_weapon","yellow_accessory"}:
                category = self.current_blue_weapon_category if prefix=="blue_weapon" else self.current_yellow_weapon_category
                if category in {"弓","十字弓"}:allow=False
            self._restrict_capability_combo(form,lambda value:value != "无形" or allow)
        white_forms.refresh(self,prefix)

    def _reset_static_editor(self, page):
        for widget, value in self._static_editor_defaults.get(page, ()):
            if isinstance(widget, QLineEdit):
                widget.setText(value)
            elif isinstance(widget, QCheckBox):
                widget.setChecked(value)
            else:
                self._select_combo_data(widget,value)

    def show_helmet_search(self) -> None:
        self._discard_query()
        white_forms.reset_extras(self,'helmet')
        self.current_slug = ""
        self.current_mode = "helmet"
        self._reset_static_editor(self.helmet_page)
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("精华通用头盔")
        self.detail_meta.setText(
            "白色底材 · 仅包含最大孔数至少3孔的精华通用头盔"
        )
        self.footer_status.setText("白色底材 · 精华通用头盔查询")
        self.content_stack.setCurrentWidget(self.helmet_page)
        self._refresh_helmet_bounds()
        self.helmet_socket_combo.setCurrentIndex(0)

    def show_barbarian_helmet_search(self) -> None:
        self._discard_query()
        white_forms.reset_extras(self,'barbarian')
        self.barbarian_base_combo.setCurrentIndex(0)
        self.current_slug = ""
        self.current_mode = "barbarian_helmet"
        self.barbarian_skill_editor.clear_conditions()
        self._reset_static_editor(self.barbarian_helmet_page)
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("野蛮人头盔 · 技能底材")
        self.detail_meta.setText(
            "白色底材 · 可选基础3BO及其他技能 · 当前无孔或天然3孔"
        )
        self.footer_status.setText("白色底材 · 野蛮人头盔技能查询")
        self.content_stack.setCurrentWidget(self.barbarian_helmet_page)
        self.barbarian_skill_editor.clear_conditions()

    def show_druid_helmet_search(self) -> None:
        self._discard_query()
        white_forms.reset_extras(self,'druid')
        self.druid_base_combo.setCurrentIndex(0)
        self.current_slug = ""
        self.current_mode = "druid_helmet"
        self._reset_static_editor(self.druid_helmet_page)
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("德鲁伊头盔 · 职业+3技能")
        self.detail_meta.setText(
            "白色底材 · 完整职业技能，历史样本仅作参考"
        )
        self.footer_status.setText("白色底材 · 德鲁伊头盔候选技能查询")
        self.content_stack.setCurrentWidget(self.druid_helmet_page)

    def show_body_armor_search(self) -> None:
        self._discard_query()
        white_forms.reset_extras(self,'body')
        self.current_slug = ""
        self.current_mode = "mercenary_body_armor"
        self._reset_static_editor(self.body_armor_page)
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("佣兵胸甲 · 无形精华")
        self.detail_meta.setText(
            "白色底材 · 精华胸甲 · 固定筛选明确无形的挂单"
        )
        self.footer_status.setText("白色底材 · 佣兵无形胸甲查询")
        for checkbox in (
            self.body_socket_0_check,
            self.body_socket_3_check,
            self.body_socket_4_check,
        ):
            checkbox.setChecked(False)
        self._refresh_capabilities("body")
        self.content_stack.setCurrentWidget(self.body_armor_page)
        white_forms.reset(self,'body')
        white_forms.refresh(self,'body')

    def show_character_body_search(self) -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_mode = "character_body_armor"
        self._reset_static_editor(self.character_body_page)
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("角色胸甲 · 有形")
        self.detail_meta.setText(
            "白色底材 · 15种精华胸甲 + 扩展级法师之铠"
        )
        self.footer_status.setText("白色底材 · 角色有形胸甲查询")
        for checkbox in (
            self.character_body_socket_0_check,
            self.character_body_socket_3_check,
            self.character_body_socket_4_check,
        ):
            checkbox.setChecked(False)
        self._refresh_capabilities("character_body")
        self.content_stack.setCurrentWidget(self.character_body_page)
        white_forms.reset(self,'character_body')
        white_forms.refresh(self,'character_body')

    def show_monarch_shield_search(self) -> None:
        self._discard_query()
        white_forms.reset_extras(self,'monarch')
        self.current_slug = ""
        self.current_mode = "monarch_shield"
        self._reset_static_editor(self.monarch_shield_page)
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("统治者大盾 · 通用精华盾")
        self.detail_meta.setText(
            "白色底材 · 君主盾 / 统盾 / 白统盾 · 防御、孔数与形态可筛选"
        )
        self.footer_status.setText("白色底材 · 统治者大盾查询")
        for checkbox in (
            self.monarch_socket_0_check,
            self.monarch_socket_3_check,
            self.monarch_socket_4_check,
        ):
            checkbox.setChecked(False)
        self.content_stack.setCurrentWidget(self.monarch_shield_page)
        self._refresh_monarch_bounds()
        white_forms.reset(self,'monarch')
        white_forms.refresh(self,'monarch')

    def show_paladin_shield_search(self) -> None:
        self._discard_query()
        white_forms.reset_extras(self,'paladin_shield')
        self.current_slug = ""
        self.current_mode = "paladin_shield"
        self._reset_static_editor(self.paladin_shield_page)
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("圣骑士盾 · 精华")
        self.detail_meta.setText(
            "白色底材 · 5种精华圣骑士盾 · 全抗、孔数、形态与底材可筛选"
        )
        self.footer_status.setText("白色底材 · 精华圣骑士盾查询")
        for checkbox in (
            self.paladin_socket_0_check,
            self.paladin_socket_3_check,
            self.paladin_socket_4_check,
        ):
            checkbox.setChecked(False)
        self._refresh_capabilities("paladin_shield")
        self.content_stack.setCurrentWidget(self.paladin_shield_page)
        white_forms.reset(self,'paladin_shield')
        white_forms.refresh(self,'paladin_shield')

    def show_warlock_book_search(self) -> None:
        self._discard_query()
        white_forms.reset_extras(self,'warlock')
        self.warlock_base_combo.setCurrentIndex(0)
        self.current_slug = ""
        self.current_mode = "warlock_book"
        self._reset_static_editor(self.warlock_book_page)
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("术士书 · 职业+3技能")
        self.detail_meta.setText(
            "白色底材 · 15种书类底材 · 核心+3技能 · 最多2孔"
        )
        self.footer_status.setText("白色底材 · 术士书核心技能查询")
        self.content_stack.setCurrentWidget(self.warlock_book_page)

    def show_necro_head_search(self) -> None:
        self._discard_query()
        white_forms.reset_extras(self,'necro')
        self.necro_base_combo.setCurrentIndex(0)
        self.current_slug = ""
        self.current_mode = "necro_head"
        self._reset_static_editor(self.necro_head_page)
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("死灵首级 · 职业+3技能")
        self.detail_meta.setText(
            "白色底材 · 30项职业技能 · 最多2孔"
        )
        self.footer_status.setText("白色底材 · 死灵首级核心技能查询")
        self.content_stack.setCurrentWidget(self.necro_head_page)

    def show_bow_search(self, base_code: str = "", *, staff=False) -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_detail = self.current_result = None
        self.current_mode = "bow_elite"
        self.query_button.setEnabled(False)
        self.staff_mode = staff or base_code in bow_query.STAFFS
        self.bow_base_code = base_code
        self.staff_panel.clear_conditions()
        self.staff_panel.setVisible(self.staff_mode)
        self.bow_amazon_skill_check.setChecked(False)
        self.bow_amazon_skill_check.setVisible(base_code in bow_query.AMAZON_SKILL_CODES)
        for edit in (self.bow_ar_min_edit,self.bow_ar_max_edit,self.bow_ed_min_edit,self.bow_ed_max_edit):
            edit.clear()
        title = "双手法杖" if self.staff_mode else "精华弓"
        bases = bow_query.STAFFS if self.staff_mode else bow_query.ELITE_BY_CODE
        name = bases[base_code]["name"] if base_code else "不限"
        self.detail_title.setText(f"{title} · {name}")
        self.detail_meta.setText("白色武器"+{"amb":" · 别名：女杰之弓 / 女族长之弓（女族长）","amc":" · 别名：大院长之弓 / 主母之弓（大院长）"}.get(base_code,""))
        self.bow_intro.setText(f"底材 · {name}" + ("   最多添加 3 个技能，按等级精确匹配" if self.staff_mode else ""))
        self.footer_status.setText(title+"底材查询")
        self.bow_socket_combo.setCurrentIndex(0)
        self._refresh_capabilities("bow")
        self.content_stack.setCurrentWidget(self.bow_page)
        white_forms.reset_extras(self,'bow')
        self.bow_form_combo.setCurrentIndex(0)
        white_forms.refresh(self,'bow')

    def show_polearm_search(self, base_code: str = "") -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_mode = "polearm_elite"
        self._reset_static_editor(self.polearm_page)
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("长柄武器底材")
        self.detail_meta.setText(
            "白色武器 · 6种精华长柄 + 普通镰刀 · 形态/孔数/ED/AR筛选"
        )
        self.footer_status.setText("白色武器 · 长柄武器底材查询")
        if base_code:
            index = self.polearm_base_combo.findData(base_code)
            if index >= 0:
                self.polearm_base_combo.setCurrentIndex(index)
        else:
            self.polearm_base_combo.setCurrentIndex(0)
        for checkbox in self.polearm_socket_checks:
            checkbox.setChecked(False)
        self._refresh_capabilities("polearm")
        self.polearm_base_combo.setEnabled(not bool(base_code))
        self.polearm_base_combo.setToolTip('已由左侧具体底材确定；选左侧分类可更换' if base_code else '')
        self.content_stack.setCurrentWidget(self.polearm_page)
        white_forms.reset(self,'polearm')
        white_forms.refresh(self,'polearm')
        white_forms.reset_extras(self,'polearm')

    def show_selected_weapon_search(
        self,
        weapon_kind: str,
        base_code: str = "",
    ) -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_mode = "selected_weapon"
        self._reset_static_editor(self.selected_weapon_page)
        self.current_detail = None
        self.current_result = None
        self.selected_weapon_kind = weapon_kind
        self.query_button.setEnabled(False)
        self.detail_title.setText(f"{weapon_kind} · 精选武器底材")
        selected = selected_weapon_query.BY_KIND[weapon_kind]
        self.detail_meta.setText(
            f"白色武器 · {len(selected)}种精选底材 · 形态/孔数/ED/AR/DUR" + {"ame":" · 别名：女杰长枪 / 女族长之长矛","amd":" · 别名：女杰长矛 / 女族长之矛"}.get(base_code,"")
        )
        self.footer_status.setText(f"白色武器 · 精选{weapon_kind}查询")

        combo = self.selected_base_combo
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(f"不限（全部{len(selected)}种精选{weapon_kind}）", "")
        for base in selected:
            suffix = ""
            if base["code"] in selected_weapon_query.AMAZON_SPEAR_CODES:
                suffix = " / 亚马逊+3长矛标枪"
            elif base["code"] in selected_weapon_query.NO_ETHEREAL_CODES:
                suffix = " / 仅有形"
            elif base["grade"] == "普通":
                suffix = " / 普通"
            self.selected_base_combo.addItem(
                f"{base['name']}（力量 {base['required_strength']}"
                f" / 敏捷 {base['required_dexterity']}{suffix}）",
                base["code"],
            )
        combo.setCurrentIndex(
            self.selected_base_combo.findData(base_code)
            if base_code
            else 0
        )
        combo.blockSignals(False)
        self.selected_form_combo.setCurrentIndex(
            self.selected_form_combo.findData("不限")
        )
        for checkbox in self.selected_socket_checks:
            checkbox.setChecked(False)
        self._refresh_selected_weapon_inputs()
        self._refresh_capabilities("selected")
        self.selected_base_combo.setEnabled(not bool(base_code))
        self.selected_base_combo.setToolTip('已由左侧具体底材确定；选左侧分类可更换' if base_code else '')
        self.content_stack.setCurrentWidget(self.selected_weapon_page)
        white_forms.reset(self,'selected')
        white_forms.refresh(self,'selected')
        white_forms.reset_extras(self,'selected')

    def show_wand_search(self, base_code: str = "") -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_mode = "wand_skill"
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("手杖 · 核心技能试验版")
        self.detail_meta.setText(
            "白色武器 · 12种手杖 · +3剧毒新星/骨矛 · 0/2孔"
        )
        self.footer_status.setText("白色武器 · 手杖核心技能查询")
        self.wand_base_combo.setCurrentIndex(
            self.wand_base_combo.findData(base_code)
            if base_code
            else 0
        )
        self.wand_skill_combo.setCurrentIndex(0)
        self._refresh_wand_route()
        self._refresh_capabilities("wand")
        self.wand_base_combo.setEnabled(not bool(base_code))
        self.wand_base_combo.setToolTip('已由左侧具体底材确定；选左侧分类可更换' if base_code else '')
        self.content_stack.setCurrentWidget(self.wand_page)
        white_forms.reset(self,'wand')
        white_forms.refresh(self,'wand')
        white_forms.reset_extras(self,'wand')
        self.wand_form_combo.setCurrentIndex(0)
        white_forms.refresh(self,'wand')

    def show_scepter_search(self, base_code: str = "") -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_mode = "scepter_skill"
        self._reset_static_editor(self.scepter_page)
        self.scepter_base_combo.setCurrentIndex(max(0,self.scepter_base_combo.findData(base_code)))
        self.scepter_base_combo.setEnabled(not bool(base_code))
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("权杖 · 自定义技能")
        self.detail_meta.setText(
            "白色武器 · 仅战争权杖/神圣权杖/使者杖 · 三系技能与孔数查询"
        )
        self.footer_status.setText("白色武器 · 权杖技能底材查询")
        self.scepter_route_combo.setCurrentIndex(self.scepter_route_combo.findData("自定义技能"))
        self.scepter_form_combo.setCurrentIndex(0)
        self._refresh_scepter_route()
        self._refresh_capabilities("scepter")
        self.content_stack.setCurrentWidget(self.scepter_page)
        white_forms.reset(self,'scepter')
        white_forms.refresh(self,'scepter')
        white_forms.reset_extras(self,'scepter')
        self.scepter_skill_editor.clear_conditions()

    def show_small_scepter_search(self, base_code: str = "") -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_mode = "small_scepter"
        self._reset_static_editor(self.small_scepter_page)
        self.small_scepter_base_combo.setCurrentIndex(max(0,self.small_scepter_base_combo.findData(base_code)))
        self.small_scepter_base_combo.setEnabled(not bool(base_code))
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("权杖 · 最大3孔")
        self.detail_meta.setText(
            "白色武器 · 大权杖/圣水礼杖/炽天使杖 · 通用底材属性"
        )
        self.footer_status.setText("白色武器 · 最大3孔权杖查询")
        self.small_scepter_form_combo.setCurrentIndex(0)
        for checkbox in self.small_scepter_socket_checks:
            checkbox.setChecked(False)
        self._refresh_capabilities("small_scepter")
        self.content_stack.setCurrentWidget(self.small_scepter_page)
        white_forms.reset(self,'small_scepter')
        white_forms.refresh(self,'small_scepter')
        self.small_scepter_skill_editor.clear_conditions()

    def show_dagger_search(self, base_code: str = "") -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_mode = "dagger_skill"
        self._reset_static_editor(self.dagger_page)
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("匕首 · 自定义技能底材")
        self.detail_meta.setText(
            "白色武器 · 6种最大3孔匕首 · 0/3孔 · 技能与形态筛选"
        )
        self.footer_status.setText("白色武器 · 匕首技能底材查询")
        idx = self.dagger_base_combo.findData(base_code)
        self.dagger_base_combo.setCurrentIndex(max(0,idx))
        self.dagger_base_combo.setEnabled(not bool(base_code))
        self.dagger_base_combo.setToolTip("由具体底材入口确定；选择分类可更换" if base_code else "")
        self.dagger_abyss_edit.setText("3")
        self.dagger_chain_edit.setText("0")
        self.dagger_form_combo.setCurrentIndex(0)
        self.dagger_socket_0_check.setChecked(False)
        self.dagger_socket_3_check.setChecked(False)
        self._refresh_capabilities("dagger")
        self.content_stack.setCurrentWidget(self.dagger_page)
        white_forms.reset(self,'dagger')
        white_forms.refresh(self,'dagger')
        white_forms.reset_extras(self,'dagger')
        self.dagger_skill_editor.clear_conditions()

    def show_claw_search(self, base_code: str = "") -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_mode = "claw_skill"
        self._reset_static_editor(self.claw_page)
        self.claw_skill_editor.clear_conditions()
        self.current_detail = None
        self.current_result = None
        for index in range(self.realm_combo.count()):
            realm = self.realm_combo.itemData(index) or {}
            if (
                realm.get("season") == "非赛季"
                and realm.get("mode") == "普通"
                and realm.get("version") == "术士君临"
            ):
                self.realm_combo.setCurrentIndex(index)
                break
        self.query_button.setEnabled(False)
        self.detail_title.setText("爪子 · 自定义技能词条")
        self.detail_meta.setText(
            "白色武器 · 巨鹰爪/符文爪优先 · 可组合1–3条技能等级"
        )
        self.footer_status.setText("白色武器 · 爪子多技能词条查询")
        index = self.claw_base_combo.findData(base_code)
        self.claw_base_combo.setCurrentIndex(index if index >= 0 else 0)
        self.claw_base_combo.setEnabled(not bool(base_code))
        self.claw_base_combo.setToolTip("左侧具体底材已锁定；选择不限可更换" if base_code else "")
        self.claw_form_combo.setCurrentIndex(0)
        self.claw_socket_0_check.setChecked(False)
        self.claw_socket_3_check.setChecked(False)
        self.claw_progress_label.setText("")
        self._refresh_capabilities("claw")
        self.content_stack.setCurrentWidget(self.claw_page)
        self._refresh_claw_query_button()
        white_forms.reset(self,'claw')
        white_forms.refresh(self,'claw')
        white_forms.reset_extras(self,'claw')

    def _clear_set_variable_rows(self) -> None:
        while self.set_variable_layout.count():
            item = self.set_variable_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
            elif item.layout() is not None:
                while item.layout().count():
                    child = item.layout().takeAt(0)
                    if child.widget() is not None:
                        child.widget().deleteLater()

    def show_set_item(self, item_key: str) -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_detail = None
        self.current_result = None
        self.current_mode = "set_item"
        item = set_query.item_for(item_key)
        self.current_set_key = item_key
        self.set_item_title.setText(
            item.get("canonical_name") or item["name"]
        )
        family = item.get("set_name") or next(
            (
                entry["name"]
                for entry in set_query.SETS
                if any(
                    candidate["key"] == item_key
                    for candidate in entry["items"]
                )
            ),
            "",
        )
        self.set_item_meta.setText(
            " · ".join(filter(None, (
                family,
                item.get("slot"),
                f"底材：{item.get('base')}" if item.get("base") else "",
                "整套匹配" if item["kind"] == "full_set" else "",
            )))
        )
        self.detail_title.setText(self.set_item_title.text())
        self.detail_meta.setText(self.set_item_meta.text())
        self._clear_set_variable_rows()
        self.set_variable_inputs = {}
        variables = item.get("variables") or []
        if not variables:
            label = QLabel(
                "整套按套装名称和完整件数匹配。"
                if item["kind"] == "full_set"
                else "该物品没有可填写的数值变量。"
            )
            self.set_variable_layout.addWidget(label)
        for variable in variables:
            row = QHBoxLayout()
            label = QLabel(variable["label"])
            label.setMinimumWidth(110)
            row.addWidget(label)
            minimum_edit = QLineEdit()
            minimum_edit.setValidator(
                QIntValidator(
                    variable["minimum"],
                    variable["maximum"],
                    minimum_edit,
                )
            )
            minimum_edit.setPlaceholderText(str(variable["minimum"]))
            row.addWidget(minimum_edit)
            row.addWidget(QLabel("–"))
            maximum_edit = QLineEdit()
            maximum_edit.setValidator(
                QIntValidator(
                    variable["minimum"],
                    variable["maximum"],
                    maximum_edit,
                )
            )
            maximum_edit.setPlaceholderText(str(variable["maximum"]))
            row.addWidget(maximum_edit)
            row.addStretch(1)
            container = QWidget()
            container.setLayout(row)
            self.set_variable_layout.addWidget(container)
            self.set_variable_inputs[variable["key"]] = (
                minimum_edit,
                maximum_edit,
                variable,
            )
            self._normalize_line_edits(container)

        fixed = item.get("fixed") or []
        self.set_fixed_label.setText(
            "\n".join("• " + value for value in fixed)
            if fixed
            else "固定属性将在后续数据补全。"
        )
        set_bonuses = item.get("set_bonuses") or []
        self.set_bonus_label.setText("\n".join(
            f"• {bonus['pieces']} 件：{bonus['text']}"
            for bonus in set_bonuses
        ))
        self.set_bonus_block.setVisible(bool(set_bonuses))
        self.set_socket_combo.setCurrentIndex(0)
        self.set_socket_combo.setVisible(bool(item.get("max_sockets")))
        self.set_socket_container.setVisible(
            bool(item.get("max_sockets")) or item_key == "orphan_helm"
        )
        self.set_upgraded_check.setVisible(item_key == "orphan_helm")
        self.set_upgraded_check.setChecked(False)
        self.set_progress_label.setText("")
        self.content_stack.setCurrentWidget(self.set_item_page)

    def _refresh_runeword_bases(self, *_args) -> None:
        if not hasattr(self, "runeword_base_combo"):
            return
        runeword = shield_runeword_query.item_for(
            self.current_runeword_key
        )
        selected_type = self.runeword_base_type_combo.currentData() or "不限"
        self.runeword_base_combo.blockSignals(True)
        self.runeword_base_combo.clear()
        self.runeword_base_combo.addItem("不限", "")
        if selected_type == "monarch":
            rows = (shield_runeword_query.BASE_ROWS["uit"],)
        elif selected_type == "paladin_elite":
            rows = shield_runeword_query.ELITE_PALADIN_BASES
        elif selected_type == "general3":
            rows = tuple(
                base for base in shield_runeword_query.GENERAL_BASES
                if base["max_sockets"] >= 3
            )
        elif selected_type == "general2":
            rows = tuple(
                base for base in shield_runeword_query.GENERAL_BASES
                if base["max_sockets"] >= 2
            )
        elif selected_type == "necro_head":
            rows = shield_runeword_query.NECRO_BASES
        elif selected_type == "warlock_book":
            rows = shield_runeword_query.WARLOCK_BASES
        else:
            rows = ()
        for base in rows:
            self.runeword_base_combo.addItem(
                f"{base['name']}（{base['grade']}）",
                base["code"],
            )
        self.runeword_base_combo.blockSignals(False)

        paladin = selected_type == "paladin_elite"
        self.runeword_res_container.setVisible(paladin)
        self._set_defense_placeholders(
            self.runeword_res_min_edit,
            self.runeword_res_max_edit,
            0,
            45,
        )

        skills = ()
        if selected_type == "necro_head":
            skills = class_offhand_query.FAMILIES[
                "necro_head"
            ]["candidate_names"]
        elif selected_type == "warlock_book":
            skills = class_offhand_query.FAMILIES[
                "warlock_book"
            ]["candidate_names"]
        self.runeword_skill_combo.set_choices([(skill, skill, group_for(skill,family_hint="necromancer" if selected_type=="necro_head" else "warlock")) for skill in skills])
        self.runeword_skill_container.setVisible(
            runeword["key"] == "splendor"
            and selected_type in {"necro_head", "warlock_book"}
        )
        self._refresh_runeword_defense_bounds()

    def _refresh_runeword_defense_bounds(self, *_args) -> None:
        if not hasattr(self, "runeword_def_min_edit"):
            return
        minimum, maximum = shield_runeword_query.defense_bounds(
            self.current_runeword_key,
            self.runeword_base_type_combo.currentData() or "不限",
            self.runeword_base_combo.currentData() or "",
            self.runeword_form_combo.currentData() or "不限",
        )
        self._set_defense_placeholders(
            self.runeword_def_min_edit,
            self.runeword_def_max_edit,
            minimum,
            maximum,
        )

    def _clear_runeword_variable_rows(self) -> None:
        while self.runeword_variable_layout.count():
            item = self.runeword_variable_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
            elif item.layout() is not None:
                while item.layout().count():
                    child = item.layout().takeAt(0)
                    if child.widget() is not None:
                        child.widget().deleteLater()

    def show_shield_runeword(self, runeword_key: str) -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_detail = None
        self.current_result = None
        self.current_mode = "shield_runeword"
        self.current_runeword_key = runeword_key
        runeword = shield_runeword_query.item_for(runeword_key)
        self.detail_title.setText(
            f"{runeword['name']} · {runeword['sockets']}孔盾"
        )
        self.detail_meta.setText(
            "符文之语 · 副手 · 底材、形态和符文变量联合筛选"
        )
        self.footer_status.setText(f"符文之语 · 副手 · {runeword['name']}")
        self.runeword_title.setText(
            f"{runeword['name']} · {runeword['sockets']}孔盾"
        )
        self.runeword_meta.setText(
            "副手符文之语 · 底材、形态和符文变量联合筛选"
        )

        self.runeword_base_type_combo.blockSignals(True)
        self.runeword_base_type_combo.clear()
        self.runeword_base_type_combo.addItem("不限", "不限")
        for base_type in runeword["base_types"]:
            self.runeword_base_type_combo.addItem(
                shield_runeword_query.BASE_TYPE_LABELS[base_type],
                base_type,
            )
        self.runeword_base_type_combo.setCurrentIndex(0)
        self.runeword_base_type_combo.blockSignals(False)

        self._clear_runeword_variable_rows()
        self.runeword_variable_inputs = {}
        for variable in runeword.get("variables") or ():
            row = QHBoxLayout()
            label = QLabel(variable["label"])
            label.setMinimumWidth(110)
            row.addWidget(label)
            low = QLineEdit()
            low.setValidator(QIntValidator(
                variable["minimum"], variable["maximum"], low
            ))
            low.setPlaceholderText(str(variable["minimum"]))
            row.addWidget(low)
            row.addWidget(QLabel("–"))
            high = QLineEdit()
            high.setValidator(QIntValidator(
                variable["minimum"], variable["maximum"], high
            ))
            high.setPlaceholderText(str(variable["maximum"]))
            row.addWidget(high)
            row.addStretch(1)
            container = QWidget()
            container.setLayout(row)
            self.runeword_variable_layout.addWidget(container)
            self.runeword_variable_inputs[variable["key"]] = (
                low,
                high,
                variable,
            )
        self._normalize_line_edits(self.runeword_variable_area)
        self.runeword_fixed_label.setText(
            "\n".join("• " + value for value in runeword["fixed"])
        )
        self._refresh_runeword_bases()
        self.runeword_form_combo.setCurrentIndex(0)
        self.runeword_res_min_edit.clear()
        self.runeword_res_max_edit.clear()
        self.runeword_base_ed_min_edit.clear()
        self.runeword_base_ed_max_edit.clear()
        self.runeword_durability_min_edit.clear()
        self.runeword_durability_max_edit.clear()
        self.runeword_def_min_edit.clear()
        self.runeword_def_max_edit.clear()
        self.runeword_progress_label.setText("")
        self.content_stack.setCurrentWidget(self.shield_runeword_page)

    def _refresh_helmet_runeword_bases(self, *_args) -> None:
        if not hasattr(self, "helmet_runeword_base_combo"):
            return
        selected_type = (
            self.helmet_runeword_base_type_combo.currentData() or "不限"
        )
        self.helmet_runeword_base_combo.blockSignals(True)
        self.helmet_runeword_base_combo.clear()
        self.helmet_runeword_base_combo.addItem("不限", "")
        for base in helmet_runeword_query.allowed_base_rows(
            selected_type,
            "",
        ):
            self.helmet_runeword_base_combo.addItem(
                f"{base['name']}（{base['grade']}）",
                base["base_code"],
            )
        self.helmet_runeword_base_combo.blockSignals(False)

        if selected_type == "barbarian":
            skills = helmet_runeword_query.BARBARIAN_SKILLS
        elif selected_type == "druid":
            skills = helmet_runeword_query.DRUID_SKILLS
        else:
            skills = ()
        self.helmet_runeword_skill_combo.set_choices([(skill, skill, group_for(skill,family_hint=selected_type)) for skill in skills])
        self.helmet_runeword_skill_container.setVisible(bool(skills))
        self._refresh_helmet_runeword_defense()

    def _refresh_helmet_runeword_defense(self, *_args) -> None:
        if not hasattr(self, "helmet_runeword_def_min_edit"):
            return
        minimum, maximum = helmet_runeword_query.defense_bounds(
            self.current_helmet_runeword_key,
            self.helmet_runeword_base_type_combo.currentData() or "不限",
            self.helmet_runeword_base_combo.currentData() or "",
            self.helmet_runeword_form_combo.currentData() or "不限",
        )
        self._set_defense_placeholders(
            self.helmet_runeword_def_min_edit,
            self.helmet_runeword_def_max_edit,
            minimum,
            maximum,
        )

    def _clear_helmet_runeword_variables(self) -> None:
        while self.helmet_runeword_variable_layout.count():
            item = self.helmet_runeword_variable_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
            elif item.layout() is not None:
                while item.layout().count():
                    child = item.layout().takeAt(0)
                    if child.widget() is not None:
                        child.widget().deleteLater()

    def show_helmet_runeword(self, runeword_key: str) -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_detail = None
        self.current_result = None
        self.current_mode = "helmet_runeword"
        self.current_helmet_runeword_key = runeword_key
        runeword = helmet_runeword_query.item_for(runeword_key)
        self.detail_title.setText(
            f"{runeword['name']} · {runeword['sockets']}孔头盔"
        )
        self.detail_meta.setText(
            "符文之语 · 头盔 · 底材、形态和符文变量联合筛选"
        )
        self.footer_status.setText(f"符文之语 · 头盔 · {runeword['name']}")
        self.helmet_runeword_title.setText(
            f"{runeword['name']} · {runeword['sockets']}孔头盔"
        )
        type_combo = self.helmet_runeword_base_type_combo
        type_combo.blockSignals(True)
        type_combo.clear()
        type_combo.addItem("不限", "不限")
        for value, label in helmet_runeword_query.BASE_TYPE_LABELS.items():
            type_combo.addItem(label, value)
        type_combo.setCurrentIndex(0)
        type_combo.blockSignals(False)
        self._clear_helmet_runeword_variables()
        self.helmet_runeword_variable_inputs = {}
        for variable in runeword.get("variables") or ():
            row = QHBoxLayout()
            label = QLabel(variable["label"])
            label.setMinimumWidth(120)
            row.addWidget(label)
            low = QLineEdit()
            low.setValidator(QIntValidator(
                variable["minimum"], variable["maximum"], low
            ))
            low.setPlaceholderText(str(variable["minimum"]))
            row.addWidget(low)
            row.addWidget(QLabel("–"))
            high = QLineEdit()
            high.setValidator(QIntValidator(
                variable["minimum"], variable["maximum"], high
            ))
            high.setPlaceholderText(str(variable["maximum"]))
            row.addWidget(high)
            row.addStretch(1)
            container = QWidget()
            container.setLayout(row)
            self.helmet_runeword_variable_layout.addWidget(container)
            self.helmet_runeword_variable_inputs[variable["key"]] = (
                low,
                high,
                variable,
            )
        self._normalize_line_edits(self.helmet_runeword_variable_area)
        self.helmet_runeword_fixed_label.setText(
            "\n".join("• " + value for value in runeword["fixed"])
        )
        self.helmet_runeword_form_combo.setCurrentIndex(0)
        self.helmet_runeword_ed_min_edit.clear()
        self.helmet_runeword_ed_max_edit.clear()
        self.helmet_runeword_durability_min_edit.clear()
        self.helmet_runeword_durability_max_edit.clear()
        self.helmet_runeword_def_min_edit.clear()
        self.helmet_runeword_def_max_edit.clear()
        self._refresh_helmet_runeword_bases()
        self.helmet_runeword_progress_label.setText("")
        self.content_stack.setCurrentWidget(self.helmet_runeword_page)

    def _refresh_body_runeword_defense(self, *_args) -> None:
        if not hasattr(self, "body_runeword_def_min_edit"):
            return
        minimum, maximum = body_armor_runeword_query.defense_bounds(
            self.current_body_runeword_key,
            self.body_runeword_base_combo.currentData() or "",
            self.body_runeword_form_combo.currentData() or "不限",
        )
        self._set_defense_placeholders(
            self.body_runeword_def_min_edit,
            self.body_runeword_def_max_edit,
            minimum,
            maximum,
        )

    def _clear_body_runeword_variables(self) -> None:
        while self.body_runeword_variable_layout.count():
            item = self.body_runeword_variable_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
            elif item.layout() is not None:
                while item.layout().count():
                    child = item.layout().takeAt(0)
                    if child.widget() is not None:
                        child.widget().deleteLater()

    def show_body_runeword(self, runeword_key: str) -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_detail = None
        self.current_result = None
        self.current_mode = "body_runeword"
        self.current_body_runeword_key = runeword_key
        runeword = body_armor_runeword_query.item_for(runeword_key)
        self.detail_title.setText(
            f"{runeword['name']} · {runeword['sockets']}孔胸甲"
        )
        self.detail_meta.setText(
            "符文之语 · 衣服 · 底材、形态、防御和变量联合筛选"
        )
        self.footer_status.setText(f"符文之语 · 衣服 · {runeword['name']}")
        self.body_runeword_title.setText(
            f"{runeword['name']} · {runeword['sockets']}孔胸甲"
        )

        combo = self.body_runeword_base_combo
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("不限", "")
        for base in body_armor_runeword_query.allowed_base_rows(
            runeword_key
        ):
            combo.addItem(
                f"{base['name']}（{base['grade']}）",
                base["base_code"],
            )
        combo.setCurrentIndex(0)
        combo.blockSignals(False)

        self._clear_body_runeword_variables()
        self.body_runeword_variable_inputs = {}
        for variable in runeword.get("variables") or ():
            row = QHBoxLayout()
            label = QLabel(variable["label"])
            label.setMinimumWidth(120)
            row.addWidget(label)
            low = QLineEdit()
            low.setValidator(QIntValidator(
                variable["minimum"], variable["maximum"], low
            ))
            low.setPlaceholderText(str(variable["minimum"]))
            row.addWidget(low)
            row.addWidget(QLabel("–"))
            high = QLineEdit()
            high.setValidator(QIntValidator(
                variable["minimum"], variable["maximum"], high
            ))
            high.setPlaceholderText(str(variable["maximum"]))
            row.addWidget(high)
            row.addStretch(1)
            container = QWidget()
            container.setLayout(row)
            self.body_runeword_variable_layout.addWidget(container)
            self.body_runeword_variable_inputs[variable["key"]] = (
                low,
                high,
                variable,
            )
        self._normalize_line_edits(self.body_runeword_variable_area)
        self.body_runeword_fixed_label.setText(
            "\n".join("• " + value for value in runeword["fixed"])
        )
        self.body_runeword_form_combo.setCurrentIndex(0)
        self.body_runeword_ed_min_edit.clear()
        self.body_runeword_ed_max_edit.clear()
        self.body_runeword_durability_min_edit.clear()
        self.body_runeword_durability_max_edit.clear()
        self.body_runeword_def_min_edit.clear()
        self.body_runeword_def_max_edit.clear()
        self._refresh_body_runeword_defense()
        self.body_runeword_progress_label.setText("")
        self.content_stack.setCurrentWidget(self.body_runeword_page)

    def _refresh_weapon_runeword_bases(self, *_args) -> None:
        if not hasattr(self, "weapon_runeword_base_combo"):
            return
        weapon_kind = (
            self.weapon_runeword_kind_combo.currentData() or "不限"
        )
        self.weapon_runeword_base_combo.blockSignals(True)
        self.weapon_runeword_base_combo.clear()
        self.weapon_runeword_base_combo.addItem("不限", "")
        for base in weapon_runeword_query.allowed_base_rows(
            self.current_weapon_runeword_key,
            weapon_kind,
        ):
            self.weapon_runeword_base_combo.addItem(
                f"{base['name']}（{base['grade']}）",
                base["base_code"],
            )
        self.weapon_runeword_base_combo.blockSignals(False)
        self._on_runeword_base_change()

    def _on_runeword_base_change(self, *_args):
        code = self.weapon_runeword_base_combo.currentData()
        if hasattr(self,"_capability_choices"):
            allowed = weapon_runeword_query.allowed_base_rows(self.current_weapon_runeword_key,self.weapon_runeword_kind_combo.currentData() or "不限",code or "")
            can_eth = caps.union_allows_ethereal([base["base_code"] for base in allowed],"white")
            self._restrict_capability_combo(self.weapon_runeword_form_combo,lambda value:value!="无形" or can_eth)
        supported = rules.item_type(claw_query.ALL_BASES.get(code, {})) != "h2h"
        self.weapon_runeword_claw_skill_container.setEnabled(supported)
        if not supported:
            self.weapon_runeword_claw_tree_combo.setCurrentIndex(0)
            self.weapon_runeword_claw_skill_combo.setCurrentIndex(0)

    def _refresh_weapon_runeword_claw_skills(self, *_args) -> None:
        self.weapon_runeword_claw_skill_combo.blockSignals(True)
        self.weapon_runeword_claw_skill_combo.clear()
        self.weapon_runeword_claw_skill_combo.addItem("不限", "不限")
        tree = self.weapon_runeword_claw_tree_combo.currentData() or ""
        for skill in claw_query.SKILL_NAMES_BY_TREE.get(tree, ()):
            self.weapon_runeword_claw_skill_combo.addItem(skill, skill)
        self.weapon_runeword_claw_skill_combo.setCurrentIndex(0)
        self.weapon_runeword_claw_skill_combo.blockSignals(False)

    def _clear_weapon_runeword_variables(self) -> None:
        while self.weapon_runeword_variable_layout.count():
            item = self.weapon_runeword_variable_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
            elif item.layout() is not None:
                while item.layout().count():
                    child = item.layout().takeAt(0)
                    if child.widget() is not None:
                        child.widget().deleteLater()

    def show_weapon_runeword(self, runeword_key: str) -> None:
        self._discard_query()
        self.current_slug = ""
        self.current_detail = None
        self.current_result = None
        self.current_mode = "weapon_runeword"
        self.current_weapon_runeword_key = runeword_key
        runeword = weapon_runeword_query.item_for(runeword_key)
        self.detail_title.setText(
            f"{runeword['name']} · {runeword['sockets']}孔武器"
        )
        self.detail_meta.setText(
            "符文之语 · 武器 · 底材、形态、ED、AR、耐久和变量联合筛选"
        )
        self.footer_status.setText(f"符文之语 · 武器 · {runeword['name']}")
        self.weapon_runeword_title.setText(
            f"{runeword['name']} · {runeword['sockets']}孔武器"
        )
        self.weapon_runeword_socket_label.setText(
            f"固定孔数：{runeword['sockets']}孔"
        )

        kind_combo = self.weapon_runeword_kind_combo
        kind_combo.blockSignals(True)
        kind_combo.clear()
        kind_combo.addItem("不限", "不限")
        item_kinds = {
            weapon_runeword_query.BASE_ROWS[code]["weapon_kind"]
            for code in runeword["base_codes"]
        }
        for kind in weapon_runeword_query.KIND_ORDER:
            if kind in item_kinds:
                kind_combo.addItem(kind, kind)
        kind_combo.setCurrentIndex(0)
        kind_combo.blockSignals(False)

        self._clear_weapon_runeword_variables()
        self.weapon_runeword_variable_inputs = {}
        for variable in runeword.get("variables") or ():
            row = QHBoxLayout()
            label = QLabel(variable["label"])
            label.setMinimumWidth(120)
            row.addWidget(label)
            low = QLineEdit()
            low.setValidator(QIntValidator(
                variable["minimum"], variable["maximum"], low
            ))
            low.setPlaceholderText(str(variable["minimum"]))
            row.addWidget(low)
            row.addWidget(QLabel("–"))
            high = QLineEdit()
            high.setValidator(QIntValidator(
                variable["minimum"], variable["maximum"], high
            ))
            high.setPlaceholderText(str(variable["maximum"]))
            row.addWidget(high)
            row.addStretch(1)
            container = QWidget()
            container.setLayout(row)
            self.weapon_runeword_variable_layout.addWidget(container)
            self.weapon_runeword_variable_inputs[variable["key"]] = (
                low,
                high,
                variable,
            )
        self._normalize_line_edits(self.weapon_runeword_variable_area)
        self.weapon_runeword_fixed_label.setText(
            "\n".join("• " + value for value in runeword["fixed"])
        )
        self.weapon_runeword_form_combo.setCurrentIndex(0)
        self.weapon_runeword_ed_min_edit.clear()
        self.weapon_runeword_ed_max_edit.clear()
        self.weapon_runeword_ar_min_edit.clear()
        self.weapon_runeword_ar_max_edit.clear()
        self.weapon_runeword_durability_min_edit.clear()
        self.weapon_runeword_durability_max_edit.clear()
        self.weapon_runeword_base_skill_check.setChecked(False)
        self.weapon_runeword_base_skill_container.setVisible(
            runeword.get("base_skill") == "amazon_bow"
        )
        self.weapon_runeword_claw_tree_combo.blockSignals(True)
        self.weapon_runeword_claw_tree_combo.clear()
        self.weapon_runeword_claw_tree_combo.addItem(
            "先选技能系（可不限）", ""
        )
        if runeword.get("base_skill") == "claw":
            for tree, _skills in claw_query.SKILL_TREES:
                self.weapon_runeword_claw_tree_combo.addItem(tree, tree)
        self.weapon_runeword_claw_tree_combo.setCurrentIndex(0)
        self.weapon_runeword_claw_tree_combo.blockSignals(False)
        self._refresh_weapon_runeword_claw_skills()
        self.weapon_runeword_claw_skill_container.setVisible(
            runeword.get("base_skill") == "claw"
        )
        if runeword.get("availability") == "non_season":
            self.weapon_runeword_meta.setText(
                "马赛克仅支持非赛季 · 可筛选底材 +3 爪类技能"
            )
            self.detail_meta.setText(
                "符文之语 · 武器 · 仅非赛季 · 底材技能与符文变量联合筛选"
            )
        self._refresh_weapon_runeword_bases()
        self.weapon_runeword_progress_label.setText("")
        self.content_stack.setCurrentWidget(self.weapon_runeword_page)

    def show_item(self, slug: str) -> None:
        self._discard_query()
        self.current_slug = slug
        self.current_mode = "equipment"
        detail = core.item_detail(slug)
        self.current_detail = detail
        self.current_result = None
        self._clear_detail()
        self.content_stack.setCurrentWidget(self.detail_page)
        self._enable_when_idle(self.query_button)
        self.query_button.setText("开始查价")

        self.detail_title.setText(detail["name"])
        fetch_note = "特殊渠道配置" if detail["fetch"] else "按物品检索词"
        self.detail_meta.setText(
            f"{detail['name_en']} · {detail['base']}（{detail['grade']}）"
            f" · 部位：{detail['slot']} · {fetch_note}"
            + (
                f" · 原名：{detail['canonical_name']}"
                if detail["canonical_name"] != detail["name"]
                else ""
            )
        )

        fixed_box, fixed_layout = self._new_block("fixedBlock")
        fixed_title=QLabel("固定词条");fixed_title.setObjectName("panelSubTitle");fixed_layout.addWidget(fixed_title)
        if detail["fixed"]:
            text = QLabel("\n".join("• " + value for value in detail["fixed"]))
            text.setWordWrap(True)
            fixed_layout.addWidget(text)
        else:
            fixed_layout.addWidget(QLabel("无固定词条"))
        self.detail_layout.addWidget(fixed_box)

        variable_box = QFrame()
        variable_box.setObjectName("variableBlock")
        variable_outer = QVBoxLayout(variable_box)
        variable_outer.setContentsMargins(12, 9, 12, 9)
        variable_layout = QVBoxLayout()
        variable_outer.addLayout(variable_layout)
        variable_layout.setContentsMargins(12, 9, 12, 9)
        variable_layout.setSpacing(5)
        var_title=QLabel("可变词条");var_title.setObjectName("panelSubTitle");variable_layout.addWidget(var_title)
        counted_variables = [row for row in detail["variable"] if row["counted"]]
        if not detail["variable"]:
            variable_layout.addWidget(QLabel("无可变词条"))
        for variable in detail["variable"]:
            range_row = QWidget()
            range_layout = QHBoxLayout(range_row)
            range_layout.setContentsMargins(0, 0, 0, 0)
            range_layout.setSpacing(6)
            display = variable["text"].replace("{v1}", "X").replace("{v}", "X")
            name_label = QLabel(display)
            name_label.setMinimumWidth(220)
            range_layout.addWidget(name_label)
            range_layout.addWidget(QLabel("min"))
            low = QLineEdit()
            high = QLineEdit()
            low.setMaximumWidth(118)
            high.setMaximumWidth(118)
            low.setValidator(QIntValidator(-999, 9999, low))
            high.setValidator(QIntValidator(-999, 9999, high))
            if variable["counted"]:
                low.setPlaceholderText(str(variable["minimum"]))
                high.setPlaceholderText(str(variable["maximum"]))
                low.setProperty("default_value", str(variable["minimum"]))
                high.setProperty("default_value", str(variable["maximum"]))
            else:
                low.setEnabled(False)
                high.setEnabled(False)
                low.setPlaceholderText("暂不参与筛选")
                high.setPlaceholderText("暂不参与筛选")
            range_layout.addWidget(low)
            range_layout.addWidget(QLabel("–"))
            range_layout.addWidget(high)
            range_layout.addWidget(QLabel("max"))
            range_layout.addStretch(1)
            variable_layout.addWidget(range_row)
            self.variable_inputs[variable["key"]] = (low, high)

        if not counted_variables:
            hint = QLabel(
                "区间变量请在下方互斥词条组中填写；"
                "未选择的组不会参与筛选。"
                if detail["groups"] else
                "这件物品暂无参与区间比对的变量；"
                "查价将按物品身份和当前样本进行比较。"
            )
            hint.setWordWrap(True)
            variable_layout.addWidget(hint)
        self.detail_layout.addWidget(variable_box)

        if detail["groups"]:
            mutex_box, mutex_layout = self._new_block("mutexBlock")
            mutex_title=QLabel("互斥词条");mutex_title.setObjectName("panelSubTitle");mutex_layout.addWidget(mutex_title)
            for row_index, group in enumerate(detail["groups"]):
                grouped = any(option.get("group") for option in group["options"])
                if grouped:
                    tree_combo = QComboBox()
                    row_layout = QHBoxLayout()
                    row_layout.addWidget(QLabel("技能系"))
                    row_layout.addWidget(tree_combo, 1)
                    row_layout.addWidget(QLabel("具体技能"))
                    combo = GroupedSkillCombo(tree_combo)
                    all_choices = []
                else:
                    combo = QComboBox()
                option_summary = " / ".join(
                    option.get("display") or option.get("name") or ""
                    for option in group["options"]
                    if option.get("name") != "任意"
                )
                visible_options = [
                    option
                    for option in group["options"]
                    if option.get("name") != "任意"
                ]
                if len(visible_options) > 8:
                    option_summary = f"{len(visible_options)} 个可选技能"
                unlimited = (f"组 {row_index + 1} · 不限（{option_summary}）", None)
                if not grouped:
                    combo.addItem(*unlimited)
                selected_index = 0
                current_group = ""
                for option in group["options"]:
                    option_name = option.get("name") or option.get("text") or ""
                    display = option.get("display") or option_name
                    if option_name == "任意":
                        continue
                    option_group = option.get("group") or ""
                    if not grouped and option_group and option_group != current_group:
                        combo.addItem(f"── {option_group} ──", None)
                        combo.model().item(combo.count() - 1).setEnabled(False)
                        current_group = option_group
                    minimum = option.get("minimum")
                    maximum = option.get("maximum")
                    if isinstance(minimum, int) and isinstance(maximum, int):
                        if minimum == maximum:
                            label = f"{display}（固定 {minimum}）"
                        else:
                            label = f"{display}（{minimum}–{maximum}）"
                    else:
                        label = display
                    value = {"name": option_name, "minimum": minimum, "maximum": maximum}
                    if grouped:
                        all_choices.append((label, value, option_group or "其他选项"))
                    else:
                        combo.addItem(label, value)
                        if option["default"]:
                            selected_index = combo.count() - 1
                if grouped:
                    combo.set_choices(all_choices, unlimited)
                    row_layout.addWidget(combo, 2)
                    mutex_layout.addLayout(row_layout)
                else:
                    combo.setCurrentIndex(selected_index)
                    mutex_layout.addWidget(combo)

                value_container = QWidget()
                value_row = QHBoxLayout(value_container)
                value_row.setContentsMargins(28, 0, 0, 6)
                value_row.setSpacing(8)
                value_row.addWidget(QLabel("min"))
                low = QLineEdit()
                low.setValidator(QIntValidator(-999, 9999, low))
                value_row.addWidget(low, 1)
                value_row.addWidget(QLabel("max"))
                high = QLineEdit()
                high.setValidator(QIntValidator(-999, 9999, high))
                value_row.addWidget(high, 1)
                value_container.setVisible(False)
                mutex_layout.addWidget(value_container)

                self.mutex_combos.append(combo)
                self.mutex_value_inputs[id(combo)] = (
                    value_container, low, high
                )
                combo.currentIndexChanged.connect(
                    lambda _index, box=combo: self._update_mutex_value_inputs(box)
                )
                self._update_mutex_value_inputs(combo)
            self.detail_layout.addWidget(mutex_box)

        if detail["states"]:
            state_box, state_layout = self._new_block("stateBlock")
            state_title=QLabel("装备状态");state_title.setObjectName("panelSubTitle");state_layout.addWidget(state_title)
            state_row = QHBoxLayout()
            state_row.setSpacing(8)
            for state in detail["states"]:
                key = state.get("key") or "状态"
                state_row.addWidget(QLabel(key))
                combo = QComboBox()
                if key == "镶嵌" and detail.get("slug") == "griffons-eye":
                    for option in ("未镶嵌", "已镶嵌", "不限"):
                        combo.addItem(option, option)
                    combo.currentIndexChanged.connect(self._refresh_griffon_bounds)
                elif key == "打孔" and detail.get("socket_locked"):
                    combo.addItem("由装备自带孔位", "")
                    combo.setEnabled(False)
                elif key == "打孔":
                    combo.addItem("不限", "")
                    combo.addItem("未打孔", "未打孔")
                    combo.addItem("已打孔", "已打孔")
                else:
                    combo.addItem("不限", "")
                    for option in state.get("options") or []:
                        combo.addItem(option, option)
                state_row.addWidget(combo, 1)
                self.state_combos[key] = combo
            if (
                detail.get("implicit_defense")
                and "形态" in self.state_combos
            ):
                self.state_combos["形态"].currentIndexChanged.connect(
                    self._refresh_implicit_defense_bounds
                )
            if not detail.get("socket_locked") and {"打孔","镶嵌"} <= self.state_combos.keys():
                self.state_combos["打孔"].currentIndexChanged.connect(lambda *_:self._sync_socket_states("打孔"))
                self.state_combos["镶嵌"].currentIndexChanged.connect(lambda *_:self._sync_socket_states("镶嵌"))
            state_layout.addLayout(state_row)
            self.detail_layout.addWidget(state_box)
            self._refresh_implicit_defense_bounds()

        fetch_box, fetch_layout = self._new_block("stateBlock")
        words = " / ".join(detail["search"]) or "未配置检索词"
        fetch = QLabel(f"检索词：{words}")
        if detail.get("slug") == "rainbow-facet":
            def refresh_terms(*_):
                selected = tuple((c.currentData() or {}).get("name") for c in self.mutex_combos)
                terms = core._preferred_search_terms("rainbow-facet", selected)
                fetch.setText("检索词：" + (" / ".join(terms) if terms else words))
            for c in self.mutex_combos:
                c.currentIndexChanged.connect(refresh_terms)
            refresh_terms()
        fetch.setObjectName("meta")
        fetch.setWordWrap(True)
        fetch_layout.addWidget(fetch)
        self.detail_layout.addWidget(fetch_box)
        self.detail_layout.addStretch(1)
        self._normalize_line_edits(self.detail_fields)
        for combo in self.detail_fields.findChildren(QComboBox):quality_forms._combo(combo,220)

        self.results.reset()
        self.progress_label.setText("")
        self.footer_status.setText(
            f"已加载 {len(core.ITEMS)} 件暗金物品"
            + (f" · 当前：{detail['name']}" if detail else "")
        )

    # ------------------------------------------------------------------ query

    def cookie_header(self) -> str:
        return self._cookie_header

    def _check_startup_session(self) -> None:
        if (
            self.startup_check_worker is not None
            and self.startup_check_worker.isRunning()
        ):
            return
        if not self._cookie_header:
            self.footer_status.setText("首次使用，正在准备 DD373 验证…")
            QTimer.singleShot(0, self.open_verification_dialog)
            return
        self.footer_status.setText("正在检查 DD373 登录会话…")
        worker = StartupSessionCheckWorker(self._cookie_header)
        worker.completed.connect(self._startup_session_checked)
        self.startup_check_worker = worker
        worker.start()

    def _startup_session_checked(self, valid: bool) -> None:
        worker = self.startup_check_worker
        self.startup_check_worker = None
        if worker is not None:
            worker.deleteLater()
        if valid:
            self.footer_status.setText("DD373 登录会话有效")
            return
        self.footer_status.setText("DD373 会话需要验证，正在打开 Edge…")
        QTimer.singleShot(0, self.open_verification_dialog)

    def open_verification_dialog(self) -> None:
        if (
            self.verification_process is not None
            and self.verification_process.state() != QProcess.ProcessState.NotRunning
        ):
            self.verify_button.setVisible(True)
            self.footer_status.setText(
                "请在 Edge 中验证，手动关闭整个 Edge 后再继续"
            )
            return
        runtime = core.LOCAL_RUNTIME
        runtime.mkdir(parents=True, exist_ok=True)
        cookie_file = runtime / "dd373-cookies-normal.txt"
        done_file = runtime / "verification.done"
        if cookie_file.exists():
            cookie_file.unlink()
        if done_file.exists():
            done_file.unlink()
        url = (
            (self.current_result or {}).get("verification_url")
            or "https://www.dd373.com/s-rj8jp0.html"
        )
        process = QProcess(self)
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        # A QObject receiver disconnects automatically when the window is destroyed.
        process.finished.connect(self._verification_process_done)
        process.errorOccurred.connect(
            lambda error: _verification_log(f"process error {error}")
        )
        arguments = [
            "--verify-browser",
            "--profile-dir",
            str(runtime / "dd373-session-normal"),
            "--output",
            str(cookie_file),
            "--url",
            url,
        ]
        if not app_paths.IS_FROZEN:
            arguments.insert(0, str(app_paths.PROJECT_ROOT / "app.py"))
        self.verification_process = process
        self.verify_button.setEnabled(True)
        self.verify_button.setVisible(True)
        self.progress_label.setText(
            "已打开 DD373 验证窗口，验证后请关闭 Edge 并继续…"
        )
        self.footer_status.setText(
            "请在 Edge 中验证，手动关闭整个 Edge 后再继续"
        )
        _verification_log("starting helper process")
        process.start(sys.executable, arguments)

    def complete_verification(self) -> None:
        if (
            self.verification_process is None
            or self.verification_process.state()
            == QProcess.ProcessState.NotRunning
        ):
            return
        answer = QMessageBox.question(
            self,
            "确认已关闭 Edge",
            "请确认已完成真人验证，并且已经手动关闭整个 Microsoft Edge "
            "窗口。\n\n只有正常关闭 Edge，验证 Cookie 才会写入磁盘。",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        marker = core.LOCAL_RUNTIME / "verification.done"
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("DONE\n", encoding="utf-8")
        self.verify_button.setEnabled(False)
        self.footer_status.setText(
            "正在读取已经关闭的 Edge 验证会话，请稍候…"
        )

    def _verification_process_done(self, exit_code: int, _status) -> None:
        self._verification_finished(exit_code, core.LOCAL_RUNTIME / "dd373-cookies-normal.txt")

    def _verification_finished(self, exit_code: int, cookie_file: Path) -> None:
        self.verification_process = None
        self.verify_button.setEnabled(True)
        self.verify_button.setVisible(False)
        from_helper = (
            cookie_file.read_text(encoding="utf-8").strip()
            if cookie_file.is_file()
            else ""
        )
        self._cookie_header = from_helper
        if self._cookie_header:
            self.progress_label.setText(
                "验证会话已更新，请再次点击“开始查价”"
            )
            self.footer_status.setText(
                "DD373 验证会话已保存，可以重新开始查价"
            )
        else:
            self.progress_label.setText("验证窗口未完成")
            self.footer_status.setText(
                "未能读取 DD373 验证会话，请重新开始查价后再试"
            )
            _verification_log(
                f"helper exit={exit_code} "
                f"cookies={cookie_file.is_file()}"
            )

    @staticmethod
    def _read_interval(name, low, high):
        try:
            return int(low), int(high)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"「{name}」请填写整数范围") from exc

    def _sync_socket_states(self,changed):
        drilled=self.state_combos.get("打孔");inlaid=self.state_combos.get("镶嵌")
        if drilled is None or inlaid is None or not caps.contradictory_states(drilled.currentData(),inlaid.currentData()):return
        other=inlaid if changed=="打孔" else drilled
        index=other.findData("")
        if index<0:index=other.findData("不限")
        if index>=0:other.setCurrentIndex(index)
        self.footer_status.setText("已清除与所选孔/镶嵌状态矛盾的另一条件，请核对。")

    def _collect_settings(self) -> core.QuerySettings:
        ranges: dict[str, tuple[float, float]] = {}
        for variable in (self.current_detail or {}).get("variable") or []:
            if not variable["counted"]:
                continue
            low_input, high_input = self.variable_inputs[variable["key"]]
            low_text = low_input.text().strip()
            high_text = high_input.text().strip()
            # The range shown in a placeholder is informational. Only an
            # explicitly entered bound turns that field into a filter.
            if low_text or high_text:
                key = variable["key"]
                ranges[key] = self._read_interval(
                    key, low_text or low_input.property("default_value"),
                    high_text or high_input.property("default_value"))

        states = {}
        for key, combo in self.state_combos.items():
            if combo.currentData():
                states[key] = combo.currentData()

        realm = self.realm_combo.currentData() or {}
        mutex_filters: list[str] = []
        for combo in self.mutex_combos:
            option = combo.currentData()
            if not isinstance(option, dict):
                continue
            option_name = option.get("name") or ""
            if not option_name:
                continue
            mutex_filters.append(option_name)
            minimum = option.get("minimum")
            maximum = option.get("maximum")
            if (
                not isinstance(minimum, int)
                or not isinstance(maximum, int)
                or minimum == maximum
            ):
                continue
            widgets = self.mutex_value_inputs.get(id(combo))
            if widgets is None:
                continue
            _container, low_input, high_input = widgets
            key = core.equipment_query._clean(option_name)
            low_text = low_input.text().strip()
            high_text = high_input.text().strip()
            if low_text or high_text:
                ranges[key] = self._read_interval(key, low_text or minimum, high_text or maximum)

        core.validate_ranges(self.current_detail, ranges, states)
        return core.QuerySettings(
            source=self.source_mode,
            max_pages=None,
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            ranges=ranges,
            mine=None,
            mutex=tuple(mutex_filters),
            states=states,
            cookie_header=self.cookie_header(),
        )

    def _new_query_button(self):
        button = QPushButton("开始查价")
        self._query_buttons.append(button)
        return button

    @staticmethod
    def _settings_realm(settings):
        return tuple(getattr(settings, key, "") or "" for key in ("season", "version", "mode"))

    def _selected_realm(self):
        realm = self.realm_combo.currentData() or {}
        return tuple(realm.get(key, "") for key in ("season", "version", "mode"))

    def _task_matches_realm(self, task):
        if task is None:
            return False
        return self._settings_realm(task.settings) == self._selected_realm()

    def _task_is_current(self):
        return (self.worker is not None
                and getattr(self.worker, "ui_epoch", None) == self._query_epoch
                and self._task_matches_realm(self.worker)
                and not self.queries.discarded)

    def _dispatch_query_callback(self, handler, *args):
        if self._task_is_current():
            handler(*args)

    def _realm_changed(self, *_args):
        # Invalidate all results and reports from the old realm, including
        # already queued partial/final callbacks and a pending retry.
        if self.content_stack.currentWidget() is self.result_page:
            self.show_detail_view()
        else:
            self._discard_query()
            if self.queries.busy and self.content_stack.currentWidget() is not self.ocr_workspace:
                self.show_detail_view()
        label = self.realm_combo.currentText()
        if self.queries.busy:
            self.footer_status.setText(f"已切换区服：{label}；正在结束旧查询，可点击开始查价排队")
        else:
            self.footer_status.setText(f"已切换区服：{label}；旧结果已清除")

    def _can_start_query(self):
        return (self._pending_query is None
                and (not self.queries.busy or self.queries.discarded)
                and not self._close_after_query)

    def _enable_when_idle(self, button):
        button.setEnabled(self._can_start_query())
        if self.queries.busy:
            self._waiting_buttons.add(button)

    def _launch_query(self, task, button, cancel, progress, heading, message):
        if not self._can_start_query() or not self._task_matches_realm(task):
            return
        task.ui_epoch = self._query_epoch
        if self.queries.busy:
            # Freeze the new settings at click time, but do not overlap the
            # network requests of the discarded worker and its replacement.
            self._pending_query = (task, button, cancel, progress, heading, message)
            button.setEnabled(False)
            self._waiting_buttons.add(button)
            progress.setText("已排队，等待旧查询结束…")
            self.footer_status.setText("已排队新查询 · 旧查询停止后将从第一页开始")
            return
        self.worker = task
        self._start_result_worker(button, cancel, progress, heading, message)

    def _start_result_worker(self, button, cancel, progress, heading, message):
        self._active_cancel = cancel
        self._active_progress = progress
        self._waiting_buttons.update(b for b in self._query_buttons if b.isEnabled())
        self._waiting_buttons.add(button)
        for waiting in self._waiting_buttons:
            waiting.setEnabled(False)
        cancel.setEnabled(True)
        self.result_cancel_button.setEnabled(True)
        self.result_cancel_button.show()
        self._yellow_background_pending = False
        self._yellow_partial_result = None
        self.current_result = self._report_result = self._report_settings = None
        self.report_button.setEnabled(False)
        self.results.reset()
        self.result_meta.setToolTip("")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText(heading + " · " + " / ".join(self._settings_realm(self.worker.settings)))
        self._active_progress.setText(message)
        self.result_meta.setText(message)
        self.queries.start(self.worker)

    def _query_progress(self, text):
        self._active_progress.setText(text)
        if self._yellow_partial_result is None:
            self.result_meta.setText(text)

    def start_query(self) -> None:
        if not self.current_slug or not self._can_start_query():
            return
        self.current_mode = "equipment"
        try:
            settings = self._collect_settings()
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "输入有误", str(exc))
            return

        self._launch_query(
            QueryTask(core.run_query, settings, slug=self.current_slug),
            self.query_button, self.cancel_button, self.progress_label,
            f"{self.current_detail['name']} · 挂单结果", '准备查价…',
        )

    def start_helmet_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            armor_extra = white_forms.extra_settings(self,'helmet')
            defense = self._parse_optional_defense(
                self.helmet_defense_min_edit,
                self.helmet_defense_max_edit,
            )
            enhanced_defense = self._parse_optional_defense(
                self.helmet_ed_min_edit,
                self.helmet_ed_max_edit,
                "底材 ED",
            )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "防御范围有误", str(exc))
            return
        form = self.helmet_form_combo.currentData() or "无形"
        base_code = self.helmet_base_combo.currentData() or ""
        if defense:
            try:
                helmet_base_logic.validate_defense_input(
                    defense[0],
                    defense[1],
                    form,
                    (base_code,) if base_code else (),
                )
            except ValueError as exc:
                QMessageBox.warning(self, "防御范围有误", str(exc))
                return

        realm = self.realm_combo.currentData() or {}
        settings = helmet_query.HelmetQuerySettings(
            source=self.source_mode,
            sockets=self.helmet_socket_combo.currentData(),
            form=form,
            base_code=base_code,
            defense=defense,
            enhanced_defense=enhanced_defense,
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            **armor_extra,
            max_pages=None,
        )
        self.current_mode = "helmet"
        self._launch_query(
            QueryTask(helmet_query.run_query, settings),
            self.helmet_query_button, self.helmet_cancel_button, self.helmet_progress_label,
            '精华通用头盔 · 挂单结果', '准备扫描精华头盔挂单…',
        )

    def start_barbarian_helmet_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            armor_extra = white_forms.extra_settings(self,'barbarian')
            enhanced_defense = self._parse_optional_defense(
                self.barbarian_ed_min_edit,
                self.barbarian_ed_max_edit,
                "底材 ED",
            )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "底材 ED 范围有误", str(exc))
            return
        try:
            conditions=self.barbarian_skill_editor.conditions()
        except (ValueError,TypeError) as exc:
            QMessageBox.warning(self,'技能等级有误',str(exc));return
        realm = self.realm_combo.currentData() or {}
        settings = barbarian_helm_query.BarbarianHelmetQuerySettings(
            source=self.source_mode,
            form=self.barbarian_form_combo.currentData() or "不限",
            socket_mode=self.barbarian_socket_combo.currentData() or "不限",
            require_bo=self.barbarian_bo_check.isChecked(),
            skill_conditions=conditions,
            enhanced_defense=enhanced_defense,
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            **armor_extra,
            base_code=self.barbarian_base_combo.currentData() or "",
            max_pages=None,
        )
        self.current_mode = "barbarian_helmet"
        self._launch_query(
            QueryTask(barbarian_helm_query.run_query, settings),
            self.barbarian_query_button, self.barbarian_cancel_button, self.barbarian_progress_label,
            '野蛮人头盔 · 技能底材挂单', '准备扫描野蛮人头盔挂单…',
        )

    def start_druid_helmet_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            armor_extra = white_forms.extra_settings(self,'druid')
            enhanced_defense = self._parse_optional_defense(
                self.druid_ed_min_edit,
                self.druid_ed_max_edit,
                "底材 ED",
            )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "底材 ED 范围有误", str(exc))
            return
        realm = self.realm_combo.currentData() or {}
        settings = druid_helm_query.DruidHelmetQuerySettings(
            source=self.source_mode,
            primary_skill=self.druid_skill_combo.currentData() or "不限",
            socket_mode=self.druid_socket_combo.currentData() or "不限",
            form=self.druid_form_combo.currentData() or "不限",
            enhanced_defense=enhanced_defense,
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            **armor_extra,
            base_code=self.druid_base_combo.currentData() or "",
            max_pages=None,
        )
        self.current_mode = "druid_helmet"
        self._launch_query(
            QueryTask(druid_helm_query.run_query, settings),
            self.druid_query_button, self.druid_cancel_button, self.druid_progress_label,
            '德鲁伊头盔 · 候选技能挂单', '准备扫描德鲁伊头盔挂单…',
        )

    def start_body_armor_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            armor_extra = white_forms.extra_settings(self,'body')
            defense = self._parse_optional_defense(
                self.body_defense_min_edit,
                self.body_defense_max_edit,
            )
            enhanced_defense = self._parse_optional_defense(
                self.body_ed_min_edit,
                self.body_ed_max_edit,
                "底材 ED",
            )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "防御范围有误", str(exc))
            return
        sockets = white_forms.values(self,'body')
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        base_code = self.body_base_combo.currentData() or ""
        if defense:
            allowed_minimum, allowed_maximum = body_armor_query.defense_bounds(
                base_code
            )
            if (
                defense[0] < allowed_minimum
                or defense[1] > allowed_maximum
            ):
                QMessageBox.warning(
                    self,
                    "防御范围有误",
                    f"当前底材允许的防御范围为 "
                    f"{allowed_minimum}–{allowed_maximum}。",
                )
                return
        realm = self.realm_combo.currentData() or {}
        settings = body_armor_query.BodyArmorQuerySettings(
            socket_unrestricted=(self.white_socket_combos['body'][0].currentData() is None),
            source=self.source_mode,
            strength_mode=self.body_strength_combo.currentData() or "不超过200",
            sockets=tuple(sockets),
            defense=defense,
            enhanced_defense=enhanced_defense,
            base_code=base_code,
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            **armor_extra,
            max_pages=None,
        )
        self.current_mode = "mercenary_body_armor"
        self._launch_query(
            QueryTask(body_armor_query.run_query, settings),
            self.body_query_button, self.body_cancel_button, self.body_progress_label,
            '佣兵胸甲 · 无形精华挂单', '准备扫描佣兵胸甲挂单…',
        )

    def start_character_body_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            defense = self._parse_optional_defense(
                self.character_body_defense_min_edit,
                self.character_body_defense_max_edit,
            )
            enhanced_defense = self._parse_optional_defense(
                self.character_body_ed_min_edit,
                self.character_body_ed_max_edit,
                "底材 ED",
            )
            enhanced_durability = self._parse_optional_defense(
                self.character_body_durability_min_edit,
                self.character_body_durability_max_edit,
                "增强耐久",
            )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "范围有误", str(exc))
            return
        sockets = white_forms.values(self,'character_body')
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        base_code = self.character_body_base_combo.currentData() or ""
        if defense:
            allowed_minimum, allowed_maximum = (
                character_body_armor_query.defense_bounds(base_code)
            )
            if (
                defense[0] < allowed_minimum
                or defense[1] > allowed_maximum
            ):
                QMessageBox.warning(
                    self,
                    "防御范围有误",
                    f"当前底材允许的防御范围为 "
                    f"{allowed_minimum}–{allowed_maximum}。",
                )
                return
        realm = self.realm_combo.currentData() or {}
        settings = character_body_armor_query.CharacterBodyArmorQuerySettings(
            socket_unrestricted=(self.white_socket_combos['character_body'][0].currentData() is None),
            source=self.source_mode,
            sockets=tuple(sockets),
            defense=defense,
            enhanced_defense=enhanced_defense,
            enhanced_durability=enhanced_durability,
            base_code=base_code,
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "character_body_armor"
        self._launch_query(
            QueryTask(character_body_armor_query.run_query, settings),
            self.character_body_query_button, self.character_body_cancel_button, self.character_body_progress_label,
            '角色胸甲 · 有形挂单', '准备扫描角色胸甲挂单…',
        )

    def start_monarch_shield_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            armor_extra = white_forms.extra_settings(self,'monarch')
            defense = self._parse_optional_defense(
                self.monarch_defense_min_edit,
                self.monarch_defense_max_edit,
            )
            enhanced_defense = self._parse_optional_defense(
                self.monarch_ed_min_edit,
                self.monarch_ed_max_edit,
                "底材 ED",
            )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "防御范围有误", str(exc))
            return
        sockets = white_forms.values(self,'monarch')
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        form = self.monarch_form_combo.currentData() or "不限"
        if defense:
            try:
                minimum, maximum = (
                    offhand_shield_query.monarch_defense_bounds(form)
                )
                if defense[0] < minimum or defense[1] > maximum:
                    raise ValueError(
                        f"当前形态允许的防御范围为 "
                        f"{minimum}–{maximum}。"
                    )
            except ValueError as exc:
                QMessageBox.warning(self, "防御范围有误", str(exc))
                return
        realm = self.realm_combo.currentData() or {}
        settings = offhand_shield_query.MonarchShieldQuerySettings(
            socket_unrestricted=(self.white_socket_combos['monarch'][0].currentData() is None),
            source=self.source_mode,
            form=form,
            sockets=tuple(sockets),
            defense=defense,
            enhanced_defense=enhanced_defense,
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            **armor_extra,
            max_pages=None,
        )
        self.current_mode = "monarch_shield"
        self._launch_query(
            QueryTask(offhand_shield_query.run_monarch_query, settings),
            self.monarch_query_button, self.monarch_cancel_button, self.monarch_progress_label,
            '统治者大盾 · 挂单结果', '准备扫描统治者大盾挂单…',
        )

    def start_paladin_shield_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            armor_extra = white_forms.extra_settings(self,'paladin_shield')
            resistance = self._parse_optional_defense(
                self.paladin_resistance_min_edit,
                self.paladin_resistance_max_edit,
                "全抗",
            )
            enhanced_defense = self._parse_optional_defense(
                self.paladin_ed_min_edit,
                self.paladin_ed_max_edit,
                "底材 ED",
            )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "全抗范围有误", str(exc))
            return
        sockets = white_forms.values(self,'paladin_shield')
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        if resistance and (
            resistance[0] < 0 or resistance[1] > 45
        ):
            QMessageBox.warning(
                self,
                "全抗范围有误",
                "圣骑士盾全抗范围应在0–45之间。",
            )
            return
        realm = self.realm_combo.currentData() or {}
        settings = offhand_shield_query.PaladinShieldQuerySettings(
            socket_unrestricted=(self.white_socket_combos['paladin_shield'][0].currentData() is None),
            source=self.source_mode,
            form=self.paladin_shield_form_combo.currentData() or "不限",
            sockets=tuple(sockets),
            resistance=resistance,
            enhanced_defense=enhanced_defense,
            base_code=self.paladin_shield_base_combo.currentData() or "",
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            **armor_extra,
            max_pages=None,
        )
        self.current_mode = "paladin_shield"
        self._launch_query(
            QueryTask(offhand_shield_query.run_paladin_query, settings),
            self.paladin_query_button, self.paladin_cancel_button, self.paladin_progress_label,
            '圣骑士盾 · 精华挂单', '准备扫描精华圣骑士盾挂单…',
        )

    def start_warlock_book_query(self) -> None:
        self._start_class_offhand_query(
            family="warlock_book",
            skill=self.warlock_skill_combo.currentData() or "不限",
            socket_mode=self.warlock_socket_combo.currentData() or "不限",
            form=self.warlock_form_combo.currentData() or "不限",
            button=self.warlock_query_button,
            cancel_button=self.warlock_cancel_button,
            progress_label=self.warlock_progress_label,
            heading="术士书 · 核心技能挂单结果",
        )

    def start_necro_head_query(self) -> None:
        self._start_class_offhand_query(
            family="necro_head",
            skill=self.necro_skill_combo.currentData() or "不限",
            socket_mode=self.necro_socket_combo.currentData() or "不限",
            form=self.necro_form_combo.currentData() or "不限",
            button=self.necro_query_button,
            cancel_button=self.necro_cancel_button,
            progress_label=self.necro_progress_label,
            heading="死灵首级 · 核心技能挂单结果",
        )

    def _start_class_offhand_query(
        self,
        *,
        family: str,
        skill: str,
        socket_mode: str,
        form: str,
        button: QPushButton,
        cancel_button: QPushButton,
        progress_label: QLabel,
        heading: str,
    ) -> None:
        if self.queries.busy:
            return
        prefix = 'warlock' if family=='warlock_book' else 'necro'
        try:
            armor_extra = white_forms.extra_settings(self,prefix)
        except (TypeError,ValueError) as exc:
            QMessageBox.warning(self,'防具属性范围有误',str(exc));return
        realm = self.realm_combo.currentData() or {}
        settings = class_offhand_query.ClassOffhandQuerySettings(
            family=family,
            source=self.source_mode,
            primary_skill=skill,
            socket_mode=socket_mode,
            form=form,
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
            **armor_extra,
            base_code=getattr(self,prefix+"_base_combo").currentData() or "",
        )
        self.current_mode = family
        self._launch_query(
            QueryTask(class_offhand_query.run_query, settings),
            button, cancel_button, progress_label,
            heading, '准备扫描职业专属副手挂单…',
        )

    def start_bow_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            extra = white_forms.extra_settings(self,'bow')
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self,'属性范围有误',str(exc));return
        try:
            enhanced_damage = self._parse_optional_defense(
                self.bow_ed_min_edit,
                self.bow_ed_max_edit,
                "增强伤害",
            )
            attack_rating = self._parse_optional_defense(
                self.bow_ar_min_edit,
                self.bow_ar_max_edit,
                "增加命中率",
            )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "属性范围有误", str(exc))
            return
        count = self.bow_socket_combo.currentData()
        sockets = tuple(self.bow_socket_combo.itemData(i) for i in range(self.bow_socket_combo.count()) if isinstance(self.bow_socket_combo.itemData(i),int)) if count is None else (count,)
        realm = self.realm_combo.currentData() or {}
        try:
            skills = self.staff_panel.conditions() if self.staff_mode else ()
        except ValueError as exc:
            QMessageBox.warning(self,"技能等级有误",str(exc))
            return
        settings = bow_query.BowQuerySettings(
            socket_unrestricted=(self.bow_socket_combo.currentData() is None),
            **extra,
            form=self.bow_form_combo.currentData() or "不限",
            staff=self.staff_mode, skill_conditions=skills,
            source=self.source_mode,
            base_code=self.bow_base_code,
            require_amazon_skill_3=self.bow_amazon_skill_check.isChecked(),
            enhanced_damage=enhanced_damage,
            attack_rating=attack_rating,
            sockets=sockets,
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "bow_elite"
        self._launch_query(
            QueryTask(bow_query.run_query, settings),
            self.bow_query_button, self.bow_cancel_button, self.bow_progress_label,
            ('双手法杖' if self.staff_mode else '精华弓') + ' · 挂单结果', '准备扫描底材挂单…',
        )

    def start_polearm_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            extra = white_forms.extra_settings(self,'polearm')
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self,'属性范围有误',str(exc));return
        try:
            enhanced_damage = self._parse_optional_defense(
                self.polearm_ed_min_edit,
                self.polearm_ed_max_edit,
                "增强伤害",
            )
            attack_rating = self._parse_optional_defense(
                self.polearm_ar_min_edit,
                self.polearm_ar_max_edit,
                "增加命中率",
            )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "属性范围有误", str(exc))
            return
        sockets = white_forms.values(self,'polearm')
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        realm = self.realm_combo.currentData() or {}
        settings = polearm_query.PolearmQuerySettings(
            socket_unrestricted=(self.white_socket_combos['polearm'][0].currentData() is None),
            **extra,
            source=self.source_mode,
            base_code=self.polearm_base_combo.currentData() or "",
            form=self.polearm_form_combo.currentData() or "不限",
            sockets=sockets,
            enhanced_damage=enhanced_damage,
            attack_rating=attack_rating,
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "polearm_elite"
        self._launch_query(
            QueryTask(polearm_query.run_query, settings),
            self.polearm_query_button, self.polearm_cancel_button, self.polearm_progress_label,
            '长柄武器 · 挂单结果', '准备扫描长柄武器挂单…',
        )

    def show_white_reference(self, code):
        base=white_reference_query.ALL[code]
        self.current_slug=""
        self.current_detail=None
        self.current_mode="white_reference"
        self.white_reference_code=code
        self.detail_title.setText(base["name"] + " · 白色底材")
        self.detail_meta.setText(base["weapon_kind"] + " · " + base["grade"] + " · 名称查询")
        self.white_reference_terms.setText("查询关键词（逐词检索）：" + "、".join(white_reference_query.terms_for_code(code)))
        self.white_reference_progress_label.clear()
        self.footer_status.setText("白色底材 · 名称查询")
        self.content_stack.setCurrentWidget(self.white_reference_page)
        self._enable_when_idle(self.white_reference_query_button)

    def start_white_reference_query(self):
        if self.current_mode!="white_reference" or not self._can_start_query():return
        realm=self.realm_combo.currentData() or {}
        settings=white_reference_query.WhiteReferenceSettings(base_code=self.white_reference_code,source=self.source_mode,season=realm.get("season",""),mode=realm.get("mode",""),version=realm.get("version",""),cookie_header=self.cookie_header())
        self._launch_query(QueryTask(white_reference_query.run_query,settings),self.white_reference_query_button,self.white_reference_cancel_button,self.white_reference_progress_label,white_reference_query.ALL[settings.base_code]["name"]+" · 白色底材挂单","准备按名称查询…")

    def start_selected_weapon_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            extra = white_forms.extra_settings(self,'selected')
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self,'属性范围有误',str(exc));return
        try:
            enhanced_damage = self._parse_optional_defense(
                self.selected_ed_min_edit,
                self.selected_ed_max_edit,
                "增强伤害",
            )
            attack_rating = self._parse_optional_defense(
                self.selected_ar_min_edit,
                self.selected_ar_max_edit,
                "增加命中率",
            )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "属性范围有误", str(exc))
            return
        sockets = white_forms.values(self,'selected')
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        realm = self.realm_combo.currentData() or {}
        settings = selected_weapon_query.SelectedWeaponQuerySettings(
            socket_unrestricted=(self.white_socket_combos['selected'][0].currentData() is None),
            **extra,
            source=self.source_mode,
            weapon_kind=self.selected_weapon_kind,
            base_code=self.selected_base_combo.currentData() or "",
            form=self.selected_form_combo.currentData() or "不限",
            sockets=sockets,
            enhanced_damage=enhanced_damage,
            attack_rating=attack_rating,
            require_amazon_skill_3=self.selected_amazon_skill_check.isChecked(),
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "selected_weapon"
        self._launch_query(
            QueryTask(selected_weapon_query.run_query, settings),
            self.selected_query_button, self.selected_cancel_button, self.selected_progress_label,
            f'{self.selected_weapon_kind} · 精选武器挂单', '准备扫描精选武器挂单…',
        )

    def start_wand_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            extra = white_forms.extra_settings(self,'wand')
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self,'属性范围有误',str(exc));return
        route = self.wand_skill_combo.currentData() or "骨矛"
        try:
            primary_level = int(self.wand_skill_1_edit.text() or "0")
            secondary_level = int(self.wand_skill_2_edit.text() or "0")
        except ValueError:
            QMessageBox.warning(
                self,
                "技能等级有误",
                "技能等级必须是0–3的整数。",
            )
            return
        if primary_level < 1:
            QMessageBox.warning(
                self,
                "核心技能等级有误",
                "核心技能等级至少为+1。",
            )
            return
        sockets = white_forms.values(self,'wand')
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        realm = self.realm_combo.currentData() or {}
        settings = wand_query.WandQuerySettings(
            socket_unrestricted=(self.white_socket_combos['wand'][0].currentData() is None),
            **extra,
            form=self.wand_form_combo.currentData() or "不限",
            source=self.source_mode,
            base_code=self.wand_base_combo.currentData() or "",
            primary_skill=route,
            primary_level=primary_level,
            secondary_level=secondary_level if route == "骨矛" else 0,
            sockets=tuple(sockets),
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "wand_skill"
        self._launch_query(
            QueryTask(wand_query.run_query, settings),
            self.wand_query_button, self.wand_cancel_button, self.wand_progress_label,
            '手杖 · 核心技能挂单', '准备扫描手杖挂单…',
        )

    def start_scepter_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            extra = white_forms.extra_settings(self,'scepter')
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self,'属性范围有误',str(exc));return
        try:
            conditions=self.scepter_skill_editor.conditions()
        except (ValueError,TypeError) as exc:
            QMessageBox.warning(self,'技能等级有误',str(exc));return
        sockets = white_forms.values(self,'scepter')
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        realm = self.realm_combo.currentData() or {}
        settings = scepter_query.ScepterQuerySettings(
            socket_unrestricted=(self.white_socket_combos['scepter'][0].currentData() is None),
            **extra,
            skill_conditions=conditions,
            source=self.source_mode,
            base_code=self.scepter_base_combo.currentData() or "",
            sockets=tuple(sockets),
            form=self.scepter_form_combo.currentData() or "不限",
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "scepter_skill"
        self._launch_query(
            QueryTask(scepter_query.run_query, settings),
            self.scepter_query_button, self.scepter_cancel_button, self.scepter_progress_label,
            '权杖 · 自定义技能挂单', '准备扫描权杖挂单…',
        )

    def start_small_scepter_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            conditions=self.small_scepter_skill_editor.conditions()
            enhanced_damage = self._parse_optional_defense(
                self.small_scepter_ed_min_edit,
                self.small_scepter_ed_max_edit,
                "增强伤害",
            )
            attack_rating = self._parse_optional_defense(
                self.small_scepter_ar_min_edit,
                self.small_scepter_ar_max_edit,
                "增加命中率",
            )
            durability = self._parse_optional_defense(
                self.small_scepter_durability_min_edit,
                self.small_scepter_durability_max_edit,
                "增强耐久",
            )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "属性范围有误", str(exc))
            return
        sockets = white_forms.values(self,'small_scepter')
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        realm = self.realm_combo.currentData() or {}
        settings = small_scepter_query.SmallScepterQuerySettings(
            socket_unrestricted=(self.white_socket_combos['small_scepter'][0].currentData() is None),
            skill_conditions=conditions,
            source=self.source_mode,
            base_code=self.small_scepter_base_combo.currentData() or "",
            sockets=sockets,
            enhanced_damage=enhanced_damage,
            attack_rating=attack_rating,
            enhanced_durability=durability,
            form=self.small_scepter_form_combo.currentData() or "不限",
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "small_scepter"
        self._launch_query(
            QueryTask(small_scepter_query.run_query, settings),
            self.small_scepter_query_button, self.small_scepter_cancel_button, self.small_scepter_progress_label,
            '权杖 · 最大3孔挂单', '准备扫描3孔权杖…',
        )

    def start_dagger_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            extra = white_forms.extra_settings(self,'dagger')
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self,'属性范围有误',str(exc));return
        try:
            conditions=self.dagger_skill_editor.conditions()
        except (ValueError,TypeError) as exc:
            QMessageBox.warning(self,'技能等级有误',str(exc));return
        sockets = white_forms.values(self,'dagger')
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        realm = self.realm_combo.currentData() or {}
        settings = dagger_query.DaggerQuerySettings(
            socket_unrestricted=(self.white_socket_combos['dagger'][0].currentData() is None),
            **extra,
            skill_conditions=conditions,
            source=self.source_mode,
            base_code=self.dagger_base_combo.currentData() or "",
            sockets=tuple(sockets),
            form=self.dagger_form_combo.currentData() or "不限",
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "dagger_skill"
        self._launch_query(
            QueryTask(dagger_query.run_query, settings),
            self.dagger_query_button, self.dagger_cancel_button, self.dagger_progress_label,
            '匕首 · 自定义技能挂单', '准备扫描匕首挂单…',
        )

    def start_claw_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            extra = white_forms.extra_settings(self,'claw')
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self,'属性范围有误',str(exc));return
        try:
            conditions = self.claw_skill_editor.conditions()
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "技能条件有误", str(exc))
            return
        if not conditions and not claw_query.is_low_claw(self.claw_base_combo.currentData() or ""):
            QMessageBox.warning(
                self,
                "未选择技能",
                "至少选择1条技能词条。",
            )
            return
        sockets = white_forms.values(self,'claw')
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        realm = self.realm_combo.currentData() or {}
        settings = claw_query.ClawQuerySettings(
            socket_unrestricted=(self.white_socket_combos['claw'][0].currentData() is None),
            **extra,
            source=self.source_mode,
            base_code=self.claw_base_combo.currentData() or "",
            skill_conditions=conditions,
            sockets=tuple(sockets),
            form=self.claw_form_combo.currentData() or "不限",
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "claw_skill"
        self._launch_query(
            QueryTask(claw_query.run_query, settings),
            self.claw_query_button, self.claw_cancel_button, self.claw_progress_label,
            '爪子 · 自定义技能挂单', '准备扫描爪子挂单…',
        )

    def start_set_query(self) -> None:
        if not self._can_start_query():
            return
        item = set_query.item_for(self.current_set_key)
        ranges = {}
        try:
            for key, (low_edit, high_edit, variable) in (
                self.set_variable_inputs.items()
            ):
                low_text = low_edit.text().strip()
                high_text = high_edit.text().strip()
                if not low_text and not high_text:
                    continue
                low = int(low_text or variable["minimum"])
                high = int(high_text or variable["maximum"])
                if not (
                    variable["minimum"] <= low <= variable["maximum"]
                    and variable["minimum"] <= high <= variable["maximum"]
                ):
                    raise ValueError(
                        f"{variable['label']}范围必须在"
                        f"{variable['minimum']}–{variable['maximum']}之间。"
                    )
                if low > high:
                    raise ValueError(
                        f"{variable['label']}低值不能大于高值。"
                    )
                ranges[key] = (low, high)
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "变量范围有误", str(exc))
            return

        realm = self.realm_combo.currentData() or {}
        settings = set_query.SetQuerySettings(
            source=self.source_mode,
            item_key=item["key"],
            ranges=ranges,
            socket_mode=self.set_socket_combo.currentData() or "不限",
            upgraded_only=self.set_upgraded_check.isChecked(),
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "set_item"
        self._launch_query(
            QueryTask(set_query.run_query, settings),
            self.set_query_button, self.set_cancel_button, self.set_progress_label,
            f"{item['name']} · 挂单结果", '准备扫描套装挂单…',
        )

    def start_shield_runeword_query(self) -> None:
        if not self._can_start_query():
            return
        runeword = shield_runeword_query.item_for(
            self.current_runeword_key
        )
        ranges = {}
        try:
            for key, (low_edit, high_edit, variable) in (
                self.runeword_variable_inputs.items()
            ):
                low_text = low_edit.text().strip()
                high_text = high_edit.text().strip()
                if not low_text and not high_text:
                    continue
                low = int(low_text or variable["minimum"])
                high = int(high_text or variable["maximum"])
                if low > high:
                    raise ValueError(
                        f"{variable['label']}低值不能大于高值。"
                    )
                ranges[key] = (low, high)
            defense = self._parse_optional_defense(
                self.runeword_def_min_edit,
                self.runeword_def_max_edit,
                "防御",
            )
            base_ed = self._parse_optional_defense(
                self.runeword_base_ed_min_edit,
                self.runeword_base_ed_max_edit,
                "底材 ED",
            )
            durability = self._parse_optional_defense(
                self.runeword_durability_min_edit,
                self.runeword_durability_max_edit,
                "增强耐久",
            )
            resistance = (
                self._parse_optional_defense(
                    self.runeword_res_min_edit,
                    self.runeword_res_max_edit,
                    "底材全抗",
                )
                if (
                    self.runeword_base_type_combo.currentData()
                    == "paladin_elite"
                )
                else None
            )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "筛选范围有误", str(exc))
            return
        realm = self.realm_combo.currentData() or {}
        settings = shield_runeword_query.ShieldRunewordSettings(
            source=self.source_mode,
            runeword_key=runeword["key"],
            base_type=self.runeword_base_type_combo.currentData() or "不限",
            base_code=self.runeword_base_combo.currentData() or "",
            form=self.runeword_form_combo.currentData() or "不限",
            base_enhanced_defense=base_ed,
            base_enhanced_durability=durability,
            defense=defense,
            all_resistance=resistance,
            required_skill=self.runeword_skill_combo.currentData() or "不限",
            ranges=ranges,
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "shield_runeword"
        self._launch_query(
            QueryTask(shield_runeword_query.run_query, settings),
            self.runeword_query_button, self.runeword_cancel_button, self.runeword_progress_label,
            f"{runeword['name']}盾 · 挂单结果", '准备扫描盾牌符文之语…',
        )

    def start_helmet_runeword_query(self) -> None:
        if not self._can_start_query():
            return
        runeword = helmet_runeword_query.item_for(
            self.current_helmet_runeword_key
        )
        ranges = {}
        try:
            for key, (low_edit, high_edit, variable) in (
                self.helmet_runeword_variable_inputs.items()
            ):
                low_text = low_edit.text().strip()
                high_text = high_edit.text().strip()
                if not low_text and not high_text:
                    continue
                low = int(low_text or variable["minimum"])
                high = int(high_text or variable["maximum"])
                if low > high:
                    raise ValueError(f"{variable['label']}低值不能大于高值。")
                ranges[key] = (low, high)
            defense = self._parse_optional_defense(
                self.helmet_runeword_def_min_edit,
                self.helmet_runeword_def_max_edit,
                "防御",
            )
            enhanced = self._parse_optional_defense(
                self.helmet_runeword_ed_min_edit,
                self.helmet_runeword_ed_max_edit,
                "底材 ED",
            )
            durability = self._parse_optional_defense(
                self.helmet_runeword_durability_min_edit,
                self.helmet_runeword_durability_max_edit,
                "增强耐久",
            )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "筛选范围有误", str(exc))
            return
        realm = self.realm_combo.currentData() or {}
        settings = helmet_runeword_query.HelmetRunewordSettings(
            source=self.source_mode,
            runeword_key=runeword["key"],
            base_type=(
                self.helmet_runeword_base_type_combo.currentData()
                or "不限"
            ),
            base_code=self.helmet_runeword_base_combo.currentData() or "",
            form=self.helmet_runeword_form_combo.currentData() or "不限",
            defense=defense,
            enhanced_defense=enhanced,
            enhanced_durability=durability,
            required_skill=(
                self.helmet_runeword_skill_combo.currentData() or "不限"
            ),
            ranges=ranges,
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "helmet_runeword"
        self._launch_query(
            QueryTask(helmet_runeword_query.run_query, settings),
            self.helmet_runeword_query_button, self.helmet_runeword_cancel_button, self.helmet_runeword_progress_label,
            f"{runeword['name']}头 · 挂单结果", '准备扫描头盔符文之语…',
        )

    def start_body_armor_runeword_query(self) -> None:
        if not self._can_start_query():
            return
        runeword = body_armor_runeword_query.item_for(
            self.current_body_runeword_key
        )
        ranges = {}
        try:
            for key, (low_edit, high_edit, variable) in (
                self.body_runeword_variable_inputs.items()
            ):
                low_text = low_edit.text().strip()
                high_text = high_edit.text().strip()
                if not low_text and not high_text:
                    continue
                low = int(low_text or variable["minimum"])
                high = int(high_text or variable["maximum"])
                if low > high:
                    raise ValueError(
                        f"{variable['label']}低值不能大于高值。"
                    )
                ranges[key] = (low, high)
            defense = self._parse_optional_defense(
                self.body_runeword_def_min_edit,
                self.body_runeword_def_max_edit,
                "防御",
            )
            enhanced = self._parse_optional_defense(
                self.body_runeword_ed_min_edit,
                self.body_runeword_ed_max_edit,
                "底材 ED",
            )
            durability = self._parse_optional_defense(
                self.body_runeword_durability_min_edit,
                self.body_runeword_durability_max_edit,
                "增强耐久",
            )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "筛选范围有误", str(exc))
            return
        realm = self.realm_combo.currentData() or {}
        settings = body_armor_runeword_query.BodyArmorRunewordSettings(
            source=self.source_mode,
            runeword_key=runeword["key"],
            base_code=self.body_runeword_base_combo.currentData() or "",
            form=self.body_runeword_form_combo.currentData() or "不限",
            defense=defense,
            base_enhanced_defense=enhanced,
            base_enhanced_durability=durability,
            ranges=ranges,
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "body_runeword"
        self._launch_query(
            QueryTask(body_armor_runeword_query.run_query, settings),
            self.body_runeword_query_button, self.body_runeword_cancel_button, self.body_runeword_progress_label,
            f"{runeword['name']}胸甲 · 挂单结果", '准备扫描胸甲符文之语…',
        )

    def start_weapon_runeword_query(self) -> None:
        if not self._can_start_query():
            return
        runeword = weapon_runeword_query.item_for(
            self.current_weapon_runeword_key
        )
        ranges = {}
        try:
            for key, (low_edit, high_edit, variable) in (
                self.weapon_runeword_variable_inputs.items()
            ):
                low_text = low_edit.text().strip()
                high_text = high_edit.text().strip()
                if not low_text and not high_text:
                    continue
                low = int(low_text or variable["minimum"])
                high = int(high_text or variable["maximum"])
                if low > high:
                    raise ValueError(
                        f"{variable['label']}低值不能大于高值。"
                    )
                ranges[key] = (low, high)
            enhanced = self._parse_optional_defense(
                self.weapon_runeword_ed_min_edit,
                self.weapon_runeword_ed_max_edit,
                "底材 ED",
            )
            attack_rating = self._parse_optional_defense(
                self.weapon_runeword_ar_min_edit,
                self.weapon_runeword_ar_max_edit,
                "底材 AR",
            )
            durability = self._parse_optional_defense(
                self.weapon_runeword_durability_min_edit,
                self.weapon_runeword_durability_max_edit,
                "增强耐久",
            )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "筛选范围有误", str(exc))
            return
        realm = self.realm_combo.currentData() or {}
        if (
            runeword.get("availability") == "non_season"
            and self.source_mode == "live"
            and realm.get("season") != "非赛季"
        ):
            QMessageBox.warning(
                self,
                "仅支持非赛季",
                f"{runeword['name']}只能在非赛季查询。",
            )
            return
        settings = weapon_runeword_query.WeaponRunewordSettings(
            source=self.source_mode,
            runeword_key=runeword["key"],
            weapon_kind=(
                self.weapon_runeword_kind_combo.currentData() or "不限"
            ),
            base_code=self.weapon_runeword_base_combo.currentData() or "",
            form=self.weapon_runeword_form_combo.currentData() or "不限",
            enhanced_damage=enhanced,
            attack_rating=attack_rating,
            enhanced_durability=durability,
            required_base_skill=(
                bool(runeword.get("base_skill"))
                and self.weapon_runeword_base_skill_check.isChecked()
            ),
            required_claw_skill=(
                self.weapon_runeword_claw_skill_combo.currentData()
                or "不限"
            ),
            ranges=ranges,
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "weapon_runeword"
        self._launch_query(
            QueryTask(weapon_runeword_query.run_query, settings),
            self.weapon_runeword_query_button, self.weapon_runeword_cancel_button, self.weapon_runeword_progress_label,
            f"{runeword['name']}武器 · 挂单结果", '准备扫描武器符文之语…',
        )

    def start_currency_query(self) -> None:
        if not self._can_start_query():
            return
        item = currency_query.item_for(self.current_currency_key)
        realm = self.realm_combo.currentData() or {}
        settings = currency_query.CurrencyQuerySettings(
            source="live",
            item_key=item["key"],
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "currency"
        self._launch_query(
            QueryTask(currency_query.run_query, settings),
            self.currency_query_button, self.currency_cancel_button, self.currency_progress_label,
            f"{item['label']} · 挂单结果", '准备扫描通货挂单…',
        )

    def start_grand_charm_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            conditions = []
            for key, widget_data in (
                self.grand_charm_condition_widgets.items()
            ):
                affix = (
                    widget_data[2]
                    if len(widget_data) == 3
                    else widget_data[3]
                )
                if affix["kind"] == "composite":
                    component_ranges = []
                    for component_key, (
                        low_edit,
                        high_edit,
                        component,
                    ) in widget_data[1].items():
                        low = int(
                            low_edit.text().strip()
                            or component["minimum"]
                        )
                        high = int(
                            high_edit.text().strip()
                            or component["maximum"]
                        )
                        if low > high:
                            raise ValueError(
                                f"{component['label']}低值不能大于高值。"
                            )
                        component_ranges.append((
                            component_key,
                            low,
                            high,
                        ))
                    conditions.append(
                        grand_charm_query.GrandCharmCondition(
                            key=key,
                            minimum=component_ranges[0][1],
                            maximum=component_ranges[0][2],
                            component_ranges=tuple(component_ranges),
                        )
                    )
                else:
                    low = int(
                        widget_data[1].text().strip()
                        or affix["minimum"]
                    )
                    high = int(
                        widget_data[2].text().strip()
                        or affix["maximum"]
                    )
                    if low > high:
                        raise ValueError(
                            f"{affix['label']}低值不能大于高值。"
                        )
                    conditions.append(
                        grand_charm_query.GrandCharmCondition(
                            key=key,
                            minimum=low,
                            maximum=high,
                        )
                    )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "词条范围有误", str(exc))
            return
        realm = self.realm_combo.currentData() or {}
        settings = grand_charm_query.GrandCharmQuerySettings(
            source=self.source_mode,
            conditions=tuple(conditions),
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "grand_charm_blue"
        self._launch_query(
            QueryTask(grand_charm_query.run_query, settings),
            self.grand_charm_query_button, self.grand_charm_cancel_button, self.grand_charm_progress_label,
            '蓝色超大护身符 · 挂单结果', '准备扫描蓝色超大护身符…',
        )

    def start_small_charm_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            conditions = []
            for key, widget_data in (
                self.small_charm_condition_widgets.items()
            ):
                affix = (
                    widget_data[2]
                    if len(widget_data) == 3
                    else widget_data[3]
                )
                if affix["kind"] == "composite":
                    component_ranges = []
                    for component_key, (
                        low_edit,
                        high_edit,
                        component,
                    ) in widget_data[1].items():
                        low = int(
                            low_edit.text().strip()
                            or component["minimum"]
                        )
                        high = int(
                            high_edit.text().strip()
                            or component["maximum"]
                        )
                        if low > high:
                            raise ValueError(
                                f"{component['label']}低值不能大于高值。"
                            )
                        component_ranges.append((
                            component_key,
                            low,
                            high,
                        ))
                    conditions.append(
                        small_charm_query.SmallCharmCondition(
                            key=key,
                            minimum=component_ranges[0][1],
                            maximum=component_ranges[0][2],
                            component_ranges=tuple(component_ranges),
                        )
                    )
                else:
                    low = int(
                        widget_data[1].text().strip()
                        or affix["minimum"]
                    )
                    high = int(
                        widget_data[2].text().strip()
                        or affix["maximum"]
                    )
                    if low > high:
                        raise ValueError(
                            f"{affix['label']}低值不能大于高值。"
                        )
                    conditions.append(
                        small_charm_query.SmallCharmCondition(
                            key=key,
                            minimum=low,
                            maximum=high,
                        )
                    )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "词条范围有误", str(exc))
            return
        realm = self.realm_combo.currentData() or {}
        settings = small_charm_query.SmallCharmQuerySettings(
            source=self.source_mode,
            conditions=tuple(conditions),
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "small_charm_blue"
        self._launch_query(
            QueryTask(small_charm_query.run_query, settings),
            self.small_charm_query_button, self.small_charm_cancel_button, self.small_charm_progress_label,
            '蓝色小型护身符 · 挂单结果', '准备扫描蓝色小型护身符…',
        )

    def start_blue_jewel_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            conditions = []
            for key, widget_data in (
                self.blue_jewel_condition_widgets.items()
            ):
                affix = (
                    widget_data[2]
                    if len(widget_data) == 3
                    else widget_data[3]
                )
                if affix["kind"] == "composite":
                    component_ranges = []
                    for component_key, (
                        low_edit,
                        high_edit,
                        component,
                    ) in widget_data[1].items():
                        low = int(
                            low_edit.text().strip()
                            or component["minimum"]
                        )
                        high = int(
                            high_edit.text().strip()
                            or component["maximum"]
                        )
                        if low > high:
                            raise ValueError(
                                f"{component['label']}低值不能大于高值。"
                            )
                        component_ranges.append((
                            component_key,
                            low,
                            high,
                        ))
                    conditions.append(
                        blue_jewel_query.BlueJewelCondition(
                            key=key,
                            minimum=component_ranges[0][1],
                            maximum=component_ranges[0][2],
                            component_ranges=tuple(component_ranges),
                        )
                    )
                else:
                    low = int(
                        widget_data[1].text().strip()
                        or affix["minimum"]
                    )
                    high = int(
                        widget_data[2].text().strip()
                        or affix["maximum"]
                    )
                    if low > high:
                        raise ValueError(
                            f"{affix['label']}低值不能大于高值。"
                        )
                    conditions.append(
                        blue_jewel_query.BlueJewelCondition(
                            key=key,
                            minimum=low,
                            maximum=high,
                        )
                    )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "词条范围有误", str(exc))
            return
        realm = self.realm_combo.currentData() or {}
        settings = blue_jewel_query.BlueJewelQuerySettings(
            source=self.source_mode,
            conditions=tuple(conditions),
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "blue_jewel"
        self._launch_query(
            QueryTask(blue_jewel_query.run_query, settings),
            self.blue_jewel_query_button, self.blue_jewel_cancel_button, self.blue_jewel_progress_label,
            '蓝色魔法珠宝 · 挂单结果', '准备扫描蓝色魔法珠宝…',
        )

    def start_rare_jewel_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            conditions = []
            for key, widget_data in (
                self.rare_jewel_condition_widgets.items()
            ):
                affix = (
                    widget_data[2]
                    if len(widget_data) == 3
                    else widget_data[3]
                )
                if affix["kind"] == "composite":
                    component_ranges = []
                    for component_key, (
                        low_edit,
                        high_edit,
                        component,
                    ) in widget_data[1].items():
                        low = int(
                            low_edit.text().strip()
                            or component["minimum"]
                        )
                        high = int(
                            high_edit.text().strip()
                            or component["maximum"]
                        )
                        if low > high:
                            raise ValueError(
                                f"{component['label']}低值不能大于高值。"
                            )
                        component_ranges.append((
                            component_key,
                            low,
                            high,
                        ))
                    conditions.append(
                        rare_jewel_query.RareJewelCondition(
                            key=key,
                            minimum=component_ranges[0][1],
                            maximum=component_ranges[0][2],
                            component_ranges=tuple(component_ranges),
                        )
                    )
                else:
                    low = int(
                        widget_data[1].text().strip()
                        or affix["minimum"]
                    )
                    high = int(
                        widget_data[2].text().strip()
                        or affix["maximum"]
                    )
                    if low > high:
                        raise ValueError(
                            f"{affix['label']}低值不能大于高值。"
                        )
                    conditions.append(
                        rare_jewel_query.RareJewelCondition(
                            key=key,
                            minimum=low,
                            maximum=high,
                        )
                    )
            if len(conditions) > 4:
                raise ValueError("黄色亮金珠宝最多只能组合4条词条。")
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "词条范围有误", str(exc))
            return
        realm = self.realm_combo.currentData() or {}
        settings = rare_jewel_query.RareJewelQuerySettings(
            source=self.source_mode,
            conditions=tuple(conditions),
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "rare_jewel"
        self._launch_query(
            QueryTask(rare_jewel_query.run_query, settings),
            self.rare_jewel_query_button, self.rare_jewel_cancel_button, self.rare_jewel_progress_label,
            '黄色亮金珠宝 · 挂单结果', '准备扫描黄色亮金珠宝…',
        )

    def start_blue_accessory_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            conditions = []
            for key, widget_data in (
                self.blue_accessory_condition_widgets.items()
            ):
                affix = widget_data[3]
                low = int(
                    widget_data[1].text().strip()
                    or affix["minimum"]
                )
                high = int(
                    widget_data[2].text().strip()
                    or affix["maximum"]
                )
                if low > high:
                    raise ValueError(
                        f"{affix['label']}低值不能大于高值。"
                    )
                conditions.append(
                    blue_accessory_query.BlueAccessoryCondition(
                        key=key,
                        minimum=low,
                        maximum=high,
                    )
                )
            if len(conditions) > 2:
                raise ValueError("蓝色魔法饰品最多只能组合2条词缀。")
            skill_count = sum(
                blue_accessory_query.affix_definition(
                    condition.key,
                    self.current_blue_accessory_slot,
                )["kind"] in {"skill_tab", "class_skill"}
                for condition in conditions
            )
            if skill_count > 1:
                raise ValueError(
                    "技能树和职业全技能最多只能选择一项。"
                )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "词条范围有误", str(exc))
            return
        realm = self.realm_combo.currentData() or {}
        settings = blue_accessory_query.BlueAccessoryQuerySettings(
            slot=self.current_blue_accessory_slot,
            source=self.source_mode,
            conditions=tuple(conditions),
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        title = blue_accessory_query.slot_label(settings.slot)
        self.current_mode = "blue_accessory"
        self._launch_query(
            QueryTask(blue_accessory_query.run_query, settings),
            self.blue_accessory_query_button, self.blue_accessory_cancel_button, self.blue_accessory_progress_label,
            f'{title} · 挂单结果', f'准备扫描{title}…',
        )

    def start_blue_armor_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            conditions = []
            for key, widget_data in self.blue_armor_condition_widgets.items():
                affix = widget_data[3]
                low = int(
                    widget_data[1].text().strip()
                    or affix["minimum"]
                )
                high = int(
                    widget_data[2].text().strip()
                    or affix["maximum"]
                )
                if low > high:
                    raise ValueError(
                        f"{affix['label']}低值不能大于高值。"
                    )
                conditions.append(
                    blue_armor_query.BlueArmorCondition(
                        key=key,
                        minimum=low,
                        maximum=high,
                    )
                )
            if len(conditions) > 2:
                raise ValueError("蓝色魔法装备最多只能组合2条词缀。")
            defense_min_text = (
                self.blue_armor_defense_min.text().strip()
            )
            defense_max_text = (
                self.blue_armor_defense_max.text().strip()
            )
            defense_min = int(defense_min_text) if defense_min_text else None
            defense_max = int(defense_max_text) if defense_max_text else None
            if (
                defense_min is not None
                and defense_max is not None
                and defense_min > defense_max
            ):
                raise ValueError("防御最小值不能大于最大值。")
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "查询条件有误", str(exc))
            return
        realm = self.realm_combo.currentData() or {}
        settings = blue_armor_query.BlueArmorQuerySettings(
            family=self.current_blue_armor_family,
            base_code=self.blue_armor_base_combo.currentData() or "",
            form=self.blue_armor_form_combo.currentData() or "",
            sockets=self.blue_armor_socket_combo.currentData(),
            defense_min=defense_min,
            defense_max=defense_max,
            source=self.source_mode,
            conditions=tuple(conditions),
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        title = blue_armor_query.family_label(settings.family)
        self.current_mode = "blue_armor"
        self._launch_query(
            QueryTask(blue_armor_query.run_query, settings),
            self.blue_armor_query_button, self.blue_armor_cancel_button, self.blue_armor_progress_label,
            f'{title} · 挂单结果', f'准备扫描{title}…',
        )

    def start_blue_helmet_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            conditions = []
            for key, widget_data in (
                self.blue_helmet_condition_widgets.items()
            ):
                affix = widget_data[3]
                low = int(
                    widget_data[1].text().strip()
                    or affix["minimum"]
                )
                high = int(
                    widget_data[2].text().strip()
                    or affix["maximum"]
                )
                if low > high:
                    raise ValueError(
                        f"{affix['label']}低值不能大于高值。"
                    )
                conditions.append(
                    blue_helmet_query.BlueHelmetCondition(
                        key=key,
                        minimum=low,
                        maximum=high,
                    )
                )
            if len(conditions) > 2:
                raise ValueError("蓝色魔法头盔最多只能组合2条词缀。")
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "词条范围有误", str(exc))
            return
        realm = self.realm_combo.currentData() or {}
        settings = blue_helmet_query.BlueHelmetQuerySettings(
            family=self.current_blue_helmet_family,
            base_code=self.blue_helmet_base_combo.currentData() or "",
            form=self.blue_helmet_form_combo.currentData() or "",
            sockets=self.blue_helmet_socket_combo.currentData(),
            source=self.source_mode,
            conditions=tuple(conditions),
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        title = blue_helmet_query.family_label(settings.family)
        self.current_mode = "blue_helmet"
        self._launch_query(
            QueryTask(blue_helmet_query.run_query, settings),
            self.blue_helmet_query_button, self.blue_helmet_cancel_button, self.blue_helmet_progress_label,
            f'{title} · 挂单结果', f'准备扫描{title}…',
        )

    def start_blue_weapon_query(self) -> None:
        if not self._can_start_query():
            return
        try:
            conditions = []
            for key, widgets in self.blue_weapon_condition_widgets.items():
                affix = widgets[3]
                low = int(widgets[1].text().strip() or affix["minimum"])
                high = int(widgets[2].text().strip() or affix["maximum"])
                if low > high:
                    raise ValueError(f"{affix['label']}低值不能大于高值。")
                conditions.append(blue_weapon_query.BlueWeaponCondition(key, low, high))
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "词条范围有误", str(exc))
            return
        realm = self.realm_combo.currentData() or {}
        settings = blue_weapon_query.BlueWeaponQuerySettings(
            category=self.current_blue_weapon_category,
            base_code=self.blue_weapon_base_combo.currentData() or "",
            form=self.blue_weapon_form_combo.currentData() or "",
            sockets=self.blue_weapon_socket_combo.currentData(),
            source=self.source_mode,
            conditions=tuple(conditions),
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        try:
            blue_weapon_query.evaluate_rows([], settings)
        except ValueError as exc:
            QMessageBox.warning(self, "查询条件有误", str(exc))
            return
        self.current_mode = "blue_weapon"
        self._launch_query(
            QueryTask(blue_weapon_query.run_query, settings),
            self.blue_weapon_query_button, self.blue_weapon_cancel_button, self.blue_weapon_progress_label,
            f'蓝色魔法武器 · {settings.category} · 挂单结果', '准备扫描蓝色武器…',
        )

    def start_yellow_accessory_query(self) -> None:
        if not self._can_start_query(): return
        try:
            conditions=[]
            for key,w in self.yellow_accessory_condition_widgets.items():
                affix=w[3]
                if affix.get("presence"):
                    low = high = 1
                else:
                    low=int(w[1].text().strip() or affix["minimum"])
                    high=int(w[2].text().strip() or affix["maximum"])
                if low>high: raise ValueError(f"{affix['label']}低值不能大于高值。")
                if self.current_crafted_mode:conditions.append(crafted_query.CraftedCondition(key,low,high))
                else:conditions.append(yellow_accessory_query.YellowAccessoryCondition(key,low,high))
        except (TypeError,ValueError) as exc:
            QMessageBox.warning(self,"词条范围有误",str(exc)); return
        realm=self.realm_combo.currentData() or {}
        if self.current_crafted_mode:
            settings=crafted_query.CraftedSettings(slot=self.current_yellow_accessory_slot,base_code=self.yellow_accessory_base_combo.currentData() or "",form=self.yellow_accessory_form_combo.currentData() or "",sockets=self.yellow_accessory_socket_combo.currentData(),source=self.source_mode,conditions=tuple(conditions),season=realm.get("season",""),mode=realm.get("mode",""),version=realm.get("version",""),cookie_header=self.cookie_header())
            title=crafted_query.LABELS[settings.slot]
        else:
            settings=yellow_accessory_query.YellowAccessorySettings(slot=self.current_yellow_accessory_slot,weapon_category=self.current_yellow_weapon_category,base_code=self.yellow_accessory_base_combo.currentData() or "",form=self.yellow_accessory_form_combo.currentData() or "",sockets=self.yellow_accessory_socket_combo.currentData(),source=self.source_mode,conditions=tuple(conditions),season=realm.get("season",""),mode=realm.get("mode",""),version=realm.get("version",""),cookie_header=self.cookie_header())
            title=yellow_accessory_query.LABELS[settings.slot]
        try:
            module = crafted_query if self.current_crafted_mode else yellow_accessory_query
            module.evaluate_rows([], settings)
        except ValueError as exc:
            QMessageBox.warning(self, "查询条件有误", str(exc))
            return
        self.current_mode = "crafted" if self.current_crafted_mode else "yellow_accessory"
        self._launch_query(
            (QueryTask(crafted_query.run_query, settings) if self.current_crafted_mode
             else QueryTask(yellow_accessory_query.run_query_batched, settings, batched=True)),
            self.yellow_accessory_query_button, self.yellow_accessory_cancel_button, self.yellow_accessory_progress_label,
            f'{title} · 挂单结果', f'准备扫描{title}…',
        )

    def cancel_query(self) -> None:
        if self.queries.cancel():
            self._active_cancel.setEnabled(False)
            self.result_cancel_button.setEnabled(False)
            self._active_progress.setText("正在取消…")
            self.result_meta.setText("正在取消…")

    def _discard_query(self):
        self._query_epoch += 1
        if self._pending_query is not None:
            self._pending_query[3].clear()
        self._pending_query = None
        active_progress = getattr(self, "_active_progress", None)
        if active_progress is not None:
            active_progress.clear()
        self.current_result = self._report_result = self._report_settings = None
        self.report_button.setEnabled(False)
        self.results.reset()
        self.result_meta.clear()
        self.result_meta.setToolTip("")
        self._yellow_background_pending = False
        self._yellow_partial_result = None
        # Navigating to another base (even within the same family) invalidates
        # queued batches as well as the final response.
        if self.queries.busy:
            self.queries.cancel(discard=True)
            self._yellow_background_pending = False
            self._yellow_partial_result = None
            self.current_result = None
            self.report_button.setEnabled(False)
            self._active_cancel.setEnabled(False)
            self._active_progress.clear()
            self.result_cancel_button.hide()

    def closeEvent(self, event):
        if self.queries.busy:
            self._close_after_query = True
            self._discard_query()
            self.footer_status.setText("正在结束查询，完成后将自动关闭…")
            event.ignore()
            return
        super().closeEvent(event)

    def _worker_stopped(self) -> None:
        self.result_cancel_button.hide()
        self._active_cancel.setEnabled(False)
        for button in self._waiting_buttons:
            button.setEnabled(button is not self.query_button or self.current_mode == "equipment")
        self._waiting_buttons.clear()
        self._refresh_claw_query_button()
        if not self.queries.discarded and self.worker is not None:
            self.footer_status.setText(
                f"{self.footer_status.text()} · 耗时 {self.worker.elapsed_seconds:.1f} 秒")
        if self._close_after_query:
            self._pending_query = None
            self._close_after_query = False
            QTimer.singleShot(0, self.close)
            return
        pending, self._pending_query = self._pending_query, None
        if pending is not None:
            task = pending[0]
            if getattr(task, "ui_epoch", None) == self._query_epoch and self._task_matches_realm(task):
                self._launch_query(*pending)
                return
        if self.queries.discarded and any(text in self.footer_status.text() for text in ("正在结束旧查询", "正在结束上一查询", "等待旧查询结束")):
            self.footer_status.setText(f"旧查询已结束 · 当前区服：{self.realm_combo.currentText()} · 可以开始查价")

    def _query_cancelled(self, result=None):
        self._yellow_background_pending = False
        partial = self._yellow_partial_result
        if partial is not None:
            self.current_result = dict(partial, cancelled=True, verification_required=False)
            self._report_result = self.current_result
            message = "已取消 · 保留首批结果"
        else:
            self.current_result = dict(result or {}, cancelled=True, verification_required=False)
            message = "已取消"
        self._active_progress.setText(message)
        self.result_meta.setText(message)
        self.footer_status.setText(message)

    def _query_failed(self, details: str) -> None:
        self._yellow_background_pending = False
        message = "查价失败" if self._yellow_partial_result is None else "查价失败 · 保留首批结果"
        self._active_progress.setText(message)
        self.result_meta.setText(message)
        self.footer_status.setText(message)
        short = details.strip().splitlines()[-1] if details.strip() else "未知错误"
        log_path = _append_runtime_log("query-error.log", details)
        QMessageBox.critical(self, "查价失败", f"{short}\n\n详细信息已写入：\n{log_path}")

    def _schedule_query_verification(self):
        task = self.worker
        def verify_if_current():
            if self.worker is task and self._task_is_current() and self.current_result is not None:
                self.open_verification_dialog()
        QTimer.singleShot(0, verify_if_current)

    def _query_finished(self, result: dict) -> None:
        if self.worker.batched and self._yellow_background_pending and not result.get("cancelled"):
            self._yellow_accessory_query_finished(result)
            return
        if result.get("cancelled"):
            self._query_cancelled(result)
            return
        self.current_result = result
        self._active_progress.setText(
            "联机抓取受限" if result.get("fetch_errors")
            else f"候选 {result.get('pool_size', 0)} 条")
        self._render_result(result)
        if result.get("verification_required"):
            self._schedule_query_verification()

    def _yellow_accessory_fetch_notice(self, info: dict) -> None:
        self._yellow_background_pending = True
        initial_pages = int(info.get("initial_pages") or 0)
        total_pages = int(info.get("total_pages") or 0)
        QMessageBox.information(
            self,
            "挂单数量较多",
            (
                f"当前条件约需分析 {total_pages} 页挂单，数量较多。\n\n"
                f"程序会先分析前 {initial_pages} 页并立即展示，"
                "其余页面将在后台逐步处理。你可以先查看首批结果。"
            ),
        )

    def _yellow_accessory_query_partial(self, result: dict) -> None:
        self._yellow_partial_result = result
        self.current_result = result
        self._render_result(result)
        batch = result.get("fetch_batch") or {}
        analyzed = int(batch.get("analyzed_pages") or 0)
        total = int(batch.get("total_pages") or 0)
        remaining = int(batch.get("remaining_pages") or 0)
        if remaining:
            self.yellow_accessory_progress_label.setText(
                f"首批 {analyzed}/{total} 页已展示 · "
                f"剩余 {remaining} 页后台分析中"
            )
        else:
            self.yellow_accessory_progress_label.setText(
                f"已完成 {analyzed}/{total} 页"
            )

    def _yellow_accessory_query_finished(self, result: dict) -> None:
        batch = result.get("fetch_batch") or {}
        if self._yellow_background_pending:
            partial = self._yellow_partial_result
            if batch.get("complete"):
                task = self.worker
                epoch = self._query_epoch
                answer = QMessageBox.question(
                    self,
                    "后台分析完成",
                    (
                        f"数据已处理完成，一共 {result.get('pool_size', 0)} 条挂单。\n\n"
                        "是否现在更新为完整结果？"
                    ),
                    QMessageBox.StandardButton.Yes
                    | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                )
                if self.worker is not task or self._query_epoch != epoch or (getattr(task, "ui_epoch", None) is not None and not self._task_is_current()):
                    return
                if answer == QMessageBox.StandardButton.Yes:
                    self.current_result = result
                    self._render_result(result)
                    self.yellow_accessory_progress_label.setText(
                        f"候选 {result.get('pool_size', 0)} 条 · 后台分析完成"
                    )
                else:
                    if partial is not None:
                        self.current_result = partial
                        self._render_result(partial)
                    analyzed = int(batch.get("analyzed_pages") or 0)
                    total = int(batch.get("total_pages") or 0)
                    self.yellow_accessory_progress_label.setText(
                        f"保留首批结果 · 完整结果未应用（{analyzed}/{total} 页）"
                    )
            else:
                if partial is not None:
                    self.current_result = partial
                    self._render_result(partial)
                else:
                    self.current_result = result
                    self._render_result(result)
                self.yellow_accessory_progress_label.setText(
                    "后台分析未完成 · 已保留当前结果"
                )
            self._yellow_background_pending = False
        else:
            self.current_result = result
            self.yellow_accessory_progress_label.setText(
                "联机抓取受限"
                if result.get("fetch_errors")
                else f"候选 {result.get('pool_size', 0)} 条"
            )
            self._render_result(result)
        if result.get("verification_required"):
            self._schedule_query_verification()

    # ------------------------------------------------------------------ result

    _describe_row = staticmethod(result_format.describe_row)

    def export_query_report(self) -> None:
        result = self.current_result
        if not result or result is not self._report_result:
            QMessageBox.information(self, "反馈异常", "请等待当前查询完成后再导出。")
            return
        group, row = self.results.selected()
        note, ok = QInputDialog.getText(
            self, "反馈异常", ("导出所选挂单" if row else "仅导出查询概况") +
            "。请描述问题或预期结果（可留空，请勿填写联系方式）。")
        if not ok:
            return
        try:
            content = query_report.make_report(result, self._report_settings, group, row, note)
            preview = QMessageBox(self)
            preview.setWindowTitle("确认保存诊断报告")
            preview.setText("仅保存到本机。请展开详细信息核对标题和备注，分享前删除私人信息。")
            preview.setDetailedText(content)
            preview.setStandardButtons(QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Cancel)
            preview.setDefaultButton(QMessageBox.StandardButton.Cancel)
            if preview.exec() != QMessageBox.StandardButton.Save:
                return
            name = datetime.now().strftime("D2R-report-%Y%m%d-%H%M%S.json")
            path, _ = QFileDialog.getSaveFileName(self, "保存诊断报告", name, "JSON (*.json)")
            if path:
                Path(path).write_text(content, encoding="utf-8")
                self.footer_status.setText("诊断报告已保存到本机，未上传。")
        except (OSError, TypeError, ValueError) as exc:
            QMessageBox.warning(self, "报告保存失败", str(exc))

    def _render_result(self, result: dict) -> None:
        keep = self._report_result is not None and self._report_result is self._yellow_partial_result
        self._report_result = result
        self._report_settings = getattr(self.worker, "settings", None)
        self.report_button.setEnabled(True)
        realm = self._settings_realm(self._report_settings)
        self.result_heading.setText(result["name"] + (" · " + " / ".join(realm) if all(realm) else ""))
        labels, criteria = self._result_criteria()
        self.result_meta.setText(result_view.summary(result) + ("\n" + criteria if criteria else ""))
        stats = result.get("standardization") or {}
        self.result_meta.setToolTip(
            f"{result['route']} · 已结构化 {stats.get('structured', 0)} 条"
            f" · 冲突 {(stats.get('counts') or {}).get('conflict', 0)} 条"
            + ("\n" + str((result.get("search_plan") or {}).get("coverage") or "") if result.get("search_plan") else ""))
        self.results.display(result["groups"], labels, keep=keep)
        errors = result.get("fetch_errors") or []
        message = str(result["route"])
        if errors:
            log_path = _append_runtime_log(
                "fetch-error.log",
                "\n".join(errors),
            )
            message += f" · 抓取错误 {len(errors)} 个（见 {log_path.name}）"
            for error in errors:
                print("FETCH:", error)
        self.footer_status.setText(message)

    def _result_criteria(self):
        return result_criteria.criteria(self._report_settings)

    def open_selected_listing(self, *_args) -> None:
        _, row = self.results.selected()
        if row and row.get("url"):
            QDesktopServices.openUrl(QUrl(row["url"]))


def run() -> int:
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("D2R Price Native")
    app.setStyle("Fusion")
    # Prefer the standard Windows Chinese UI font. Qt's offscreen diagnostic
    # backend has no font database, so loading the file explicitly also makes
    # generated previews faithful to the real desktop window.
    font_path = Path(r"C:\Windows\Fonts\msyh.ttc")
    if font_path.is_file():
        QFontDatabase.addApplicationFont(str(font_path))
        app.setFont(QFont("Microsoft YaHei UI", 9))
    if app_paths.APP_ICON.is_file():
        app.setWindowIcon(QIcon(str(app_paths.APP_ICON)))
    window = MainWindow()
    window.show()
    return app.exec()

