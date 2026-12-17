# -*- coding: utf-8 -*-
"""PySide6 desktop interface for the D2R price prototype."""
from __future__ import annotations

import sys
import re
import os
import traceback
import urllib.request
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QProcess, QSize, Qt, QThread, QTimer, Signal, QUrl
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
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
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
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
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


class QueryWorker(QThread):
    completed = Signal(object, object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, slug: str, settings: core.QuerySettings) -> None:
        super().__init__()
        self.slug = slug
        self.settings = settings

    def run(self) -> None:
        try:
            result = core.run_query(
                self.slug,
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(self.slug, result)


class HelmetQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, settings: helmet_query.HelmetQuerySettings) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = helmet_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class BarbarianHelmetQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: barbarian_helm_query.BarbarianHelmetQuerySettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = barbarian_helm_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class DruidHelmetQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: druid_helm_query.DruidHelmetQuerySettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = druid_helm_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class BodyArmorQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, settings: body_armor_query.BodyArmorQuerySettings) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = body_armor_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class CharacterBodyArmorQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: character_body_armor_query.CharacterBodyArmorQuerySettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = character_body_armor_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class MonarchShieldQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: offhand_shield_query.MonarchShieldQuerySettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = offhand_shield_query.run_monarch_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class PaladinShieldQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: offhand_shield_query.PaladinShieldQuerySettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = offhand_shield_query.run_paladin_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class ClassOffhandQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: class_offhand_query.ClassOffhandQuerySettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = class_offhand_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class BowQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, settings: bow_query.BowQuerySettings) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = bow_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class PolearmQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: polearm_query.PolearmQuerySettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = polearm_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class SelectedWeaponQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: selected_weapon_query.SelectedWeaponQuerySettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = selected_weapon_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class WandQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, settings: wand_query.WandQuerySettings) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = wand_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class ScepterQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, settings: scepter_query.ScepterQuerySettings) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = scepter_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class SmallScepterQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: small_scepter_query.SmallScepterQuerySettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = small_scepter_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class DaggerQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, settings: dagger_query.DaggerQuerySettings) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = dagger_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class ClawQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, settings: claw_query.ClawQuerySettings) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = claw_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class SetQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, settings: set_query.SetQuerySettings) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = set_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class ShieldRunewordQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: shield_runeword_query.ShieldRunewordSettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = shield_runeword_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class HelmetRunewordQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: helmet_runeword_query.HelmetRunewordSettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = helmet_runeword_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class BodyArmorRunewordQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: body_armor_runeword_query.BodyArmorRunewordSettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = body_armor_runeword_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class WeaponRunewordQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: weapon_runeword_query.WeaponRunewordSettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = weapon_runeword_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class CurrencyQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: currency_query.CurrencyQuerySettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = currency_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class GrandCharmQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: grand_charm_query.GrandCharmQuerySettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = grand_charm_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class SmallCharmQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: small_charm_query.SmallCharmQuerySettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = small_charm_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class BlueJewelQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: blue_jewel_query.BlueJewelQuerySettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = blue_jewel_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class BlueAccessoryQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: blue_accessory_query.BlueAccessoryQuerySettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = blue_accessory_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class BlueArmorQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: blue_armor_query.BlueArmorQuerySettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = blue_armor_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class BlueHelmetQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: blue_helmet_query.BlueHelmetQuerySettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = blue_helmet_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class BlueWeaponQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, settings: blue_weapon_query.BlueWeaponQuerySettings) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = blue_weapon_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class YellowAccessoryQueryWorker(QThread):
    completed = Signal(object)
    partial = Signal(object)
    notice = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, settings) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = yellow_accessory_query.run_query_batched(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
                partial_callback=self.partial.emit,
                notice_callback=self.notice.emit,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class CraftedQueryWorker(QThread):
    completed=Signal(object);failed=Signal(str);progress=Signal(str)
    def __init__(self,settings):super().__init__();self.settings=settings
    def run(self):
        try:r=crafted_query.run_query(self.settings,progress=self.progress.emit,cancelled=self.isInterruptionRequested)
        except Exception:self.failed.emit(traceback.format_exc());return
        self.completed.emit(r)


class RareJewelQueryWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(
        self,
        settings: rare_jewel_query.RareJewelQuerySettings,
    ) -> None:
        super().__init__()
        self.settings = settings

    def run(self) -> None:
        try:
            result = rare_jewel_query.run_query(
                self.settings,
                progress=self.progress.emit,
                cancelled=self.isInterruptionRequested,
            )
        except Exception:
            self.failed.emit(traceback.format_exc())
            return
        self.completed.emit(result)


class SkillConditionEditor(QWidget):
    """Reusable 1-3 rows of skill-plus-minimum-level filters."""

    changed = Signal()

    def __init__(
        self,
        skills: tuple[str, ...],
        *,
        limit: int = 3,
        skill_groups: tuple[tuple[str, tuple[str, ...]], ...] = (),
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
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
            selectors.addLayout(group_box, 1)

        skill_box = QVBoxLayout()
        skill_box.setContentsMargins(0, 0, 0, 0)
        skill_box.addWidget(QLabel("具体技能"))
        self.combo = QComboBox()
        skill_box.addWidget(self.combo)
        selectors.addLayout(skill_box, 2)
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
        self.combo.activated.connect(self._add_from_combo)

    def _refresh_combo(self) -> None:
        full = len(self.rows) >= self.limit
        if self.group_combo is not None:
            self.group_combo.setEnabled(not full)
        self._refresh_skill_combo()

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
        self.setMinimumSize(1050, 700)

        self.current_slug = ""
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
        self.current_blue_accessory_slot = "ring"
        self.current_blue_armor_family = "body"
        self.current_blue_helmet_family = "circlet"
        self.current_blue_weapon_category = "法球"
        self.current_yellow_accessory_slot = "ring"
        self.current_yellow_weapon_category = ""
        self.current_crafted_mode = False
        self._yellow_background_pending = False
        self._yellow_partial_result: dict | None = None
        self.current_small_charm = False
        self.quality_filter = ""
        self.quality_buttons: list[QPushButton] = []
        self.worker: QueryWorker | HelmetQueryWorker | None = None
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
        self._populate_realms()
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
        header.addStretch(1)

        self.ocr_button = QPushButton("截图识别")
        self.ocr_button.setObjectName("utilityButton")
        self.ocr_button.setToolTip("识别 D2R 装备提示框并回填当前物品")
        self.ocr_button.clicked.connect(self.open_ocr_tester)
        header.addWidget(self.ocr_button)

        self.realm_combo = QComboBox()
        self.realm_combo.setMinimumWidth(240)
        realm_label = QLabel("区服")
        realm_label.setObjectName("fieldLabel")
        header.addWidget(realm_label)
        header.addWidget(self.realm_combo)

        outer.addWidget(header_frame)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(8)
        outer.addWidget(splitter, 1)

        left = QWidget()
        left.setObjectName("sidePanel")
        left.setMinimumWidth(360)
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
        right.setMinimumWidth(620)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([390, 1010])

        detail_header = QFrame()
        detail_header.setObjectName("detailHeader")
        detail_header_layout = QVBoxLayout(detail_header)
        detail_header_layout.setContentsMargins(14, 9, 14, 9)
        detail_header_layout.setSpacing(3)
        self.detail_title = QLabel("请选择一件物品")
        self.detail_title.setObjectName("detailTitle")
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
        self.query_button = QPushButton("开始查价")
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
        self.helmet_query_button = QPushButton("开始查价")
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
            "查询用于制作 5BO 头的野蛮人专属头盔底材。"
            "只接受基础技能达到 3BO，并且当前为无孔或天然3孔的底材；"
            "支持底材 ED 区间筛选。"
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
        bonus_row.addWidget(QLabel("加分技能"))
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
            "不会进入匹配结果；形态可按需选择，其他野蛮人技能只展示，不参与加分。"
        )
        note.setWordWrap(True)
        barbarian_note_layout.addWidget(note)
        barbarian_layout.addWidget(barbarian_note)
        barbarian_layout.addStretch(1)

        barbarian_action_row = QHBoxLayout()
        self.barbarian_query_button = QPushButton("开始查价")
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
            "查询德鲁伊专属头盔底材。当前主技能候选来自真实 DD373 挂单，"
            "只覆盖已经观察到的 11 个 +3 技能，不是完整 staffmod 表；"
            "支持底材 ED 区间筛选。"
        )
        druid_intro.setWordWrap(True)
        druid_form_layout.addWidget(druid_intro)

        druid_skill_row = QHBoxLayout()
        druid_skill_row.addWidget(QLabel("主技能"))
        self.druid_skill_combo = QComboBox()
        self.druid_skill_combo.addItem("不限（全部已观察候选）", "不限")
        for candidate in druid_helm_query.CANDIDATE_DATA["items"]:
            self.druid_skill_combo.addItem(
                f"+3 {candidate['name']}（样本 {candidate['observed_listings']}）",
                candidate["name"],
            )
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
            "试验版：未进入候选表的德鲁伊 +3 技能不会作为主技能入口，"
            "但仍会在标题解析中记录；后续补全 staffmod 表后再扩展。"
        )
        note.setWordWrap(True)
        druid_note_layout.addWidget(note)
        druid_layout.addWidget(druid_note)
        druid_layout.addStretch(1)

        druid_action_row = QHBoxLayout()
        self.druid_query_button = QPushButton("开始查价")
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
        self.body_query_button = QPushButton("开始查价")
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
        self.character_body_query_button = QPushButton("开始查价")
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
        self.monarch_query_button = QPushButton("开始查价")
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
        self.paladin_query_button = QPushButton("开始查价")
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
            "术士书核心技能试验版。只识别当前核心技能表中的+3技能，"
            "支持天然2孔或无孔/任务2孔；职业专属副手最多2孔。"
        )
        warlock_intro.setWordWrap(True)
        warlock_form_layout.addWidget(warlock_intro)

        warlock_skill_row = QHBoxLayout()
        warlock_skill_row.addWidget(QLabel("主技能"))
        self.warlock_skill_combo = QComboBox()
        self.warlock_skill_combo.addItem("不限（全部核心候选）", "不限")
        for candidate in class_offhand_query.WARLOCK_CANDIDATE_DATA["items"]:
            self.warlock_skill_combo.addItem(candidate["name"], candidate["name"])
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
            "候选技能来自当前市场观察和已确认玩法方向，不是完整staffmod概率表。"
            "底材名称经常缺失，因此不要求先选具体书类。"
        )
        note.setWordWrap(True)
        warlock_note_layout.addWidget(note)
        warlock_layout.addWidget(warlock_note)
        warlock_layout.addStretch(1)

        warlock_action_row = QHBoxLayout()
        self.warlock_query_button = QPushButton("开始查价")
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
            "死灵首级/法球核心技能试验版。只识别当前核心技能表中的+3技能，"
            "支持天然2孔或无孔/任务2孔；职业专属副手最多2孔。"
        )
        necro_intro.setWordWrap(True)
        necro_form_layout.addWidget(necro_intro)

        necro_skill_row = QHBoxLayout()
        necro_skill_row.addWidget(QLabel("主技能"))
        self.necro_skill_combo = QComboBox()
        self.necro_skill_combo.addItem("不限（全部核心候选）", "不限")
        for candidate in class_offhand_query.NECRO_CANDIDATE_DATA["items"]:
            self.necro_skill_combo.addItem(candidate["name"], candidate["name"])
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
            "候选技能仍为试验版，后续再补充完整staffmod表。"
        )
        note.setWordWrap(True)
        necro_note_layout.addWidget(note)
        necro_layout.addWidget(necro_note)
        necro_layout.addStretch(1)

        necro_action_row = QHBoxLayout()
        self.necro_query_button = QPushButton("开始查价")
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
        bow_intro = QLabel(
            "查询女杰/女族长弓与大院长/仕女长之弓两种职业弓。"
            "其余普通、扩展和精华弓统一归入左侧“其他”。"
        )
        bow_intro.setWordWrap(True)
        bow_form_layout.addWidget(bow_intro)

        bow_base_row = QHBoxLayout()
        bow_base_row.addWidget(QLabel("底材"))
        self.bow_base_combo = QComboBox()
        self.bow_base_combo.addItem("不限（两种职业弓）", "")
        ordered_bases = [
            bow_query.ELITE_BY_CODE["amc"],
            bow_query.ELITE_BY_CODE["amb"],
            *(
                base for base in bow_query.ELITE_BASES
                if base["code"] not in {"amc", "amb"}
            ),
        ]
        for base in ordered_bases:
            if base["code"] == "amc":
                suffix = "大院长 / 主母 / 亚马逊弓技能"
            elif base["code"] == "amb":
                suffix = "女杰 / 亚马逊弓技能"
            else:
                suffix = f"力量 {base['required_strength']} / 敏捷 {base['required_dexterity']}"
            self.bow_base_combo.addItem(
                f"{base['name']}（{suffix}）",
                base["code"],
            )
        bow_base_row.addWidget(self.bow_base_combo, 2)
        bow_form_layout.addLayout(bow_base_row)

        bow_skill_row = QHBoxLayout()
        self.bow_amazon_skill_check = QCheckBox("+3 亚马逊技能")
        self.bow_amazon_skill_check.setEnabled(False)
        bow_skill_row.addWidget(self.bow_amazon_skill_check)
        bow_skill_row.addStretch(1)
        bow_form_layout.addLayout(bow_skill_row)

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
        self.bow_socket_checks: list[QCheckBox] = []
        for value in range(7):
            checkbox = QCheckBox(f"{value}孔")
            bow_socket_row.addWidget(checkbox)
            self.bow_socket_checks.append(checkbox)
        bow_socket_row.addStretch(1)
        bow_form_layout.addLayout(bow_socket_row)
        self.bow_base_combo.currentIndexChanged.connect(
            self._refresh_bow_skill_input
        )
        self._refresh_bow_skill_input()
        bow_layout.addWidget(bow_form)

        bow_note, bow_note_layout = self._new_block("stateBlock")
        note = QLabel(
            "ED和AR采用最小值–最大值区间，只填一边时另一边自动使用灰色默认值。"
            "孔数按当前状态处理：无孔、明确0孔和任务N孔均归入0孔。"
        )
        note.setWordWrap(True)
        bow_note_layout.addWidget(note)
        bow_layout.addWidget(bow_note)
        bow_layout.addStretch(1)

        bow_action_row = QHBoxLayout()
        self.bow_query_button = QPushButton("开始查价")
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
        self.polearm_query_button = QPushButton("开始查价")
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
        self.selected_query_button = QPushButton("开始查价")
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
        self.wand_query_button = QPushButton("开始查价")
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
            "先选择用途路线，再填写技能等级与孔数。"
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
            "祝福之锤路线重点看祝福之锤与专注；天堂之拳路线核心为+3天堂之拳，"
            "圣光弹是唯一明确加分技能。0孔表示尚未打孔，可用于赌孔。"
        )
        note.setWordWrap(True)
        scepter_note_layout.addWidget(note)
        scepter_layout.addWidget(scepter_note)
        scepter_layout.addStretch(1)

        scepter_action_row = QHBoxLayout()
        self.scepter_query_button = QPushButton("开始查价")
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
        self.small_scepter_query_button = QPushButton("开始查价")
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
            "只查询6种最大3孔匕首。核心变量为+3深渊；"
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
            "1孔和2孔没有价值。市场常把匕首写作“虚空底材/虚无底材”，"
            "联机时会结合DD373标签确认。"
        )
        note.setWordWrap(True)
        dagger_note_layout.addWidget(note)
        dagger_layout.addWidget(dagger_note)
        dagger_layout.addStretch(1)

        dagger_action_row = QHBoxLayout()
        self.dagger_query_button = QPushButton("开始查价")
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
        self.claw_query_button = QPushButton("开始查价")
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
        set_fixed_layout.addWidget(self.set_fixed_label)
        set_item_layout.addWidget(set_fixed_block)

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
        self.set_query_button = QPushButton("开始查价")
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
        self.runeword_skill_combo = QComboBox()
        self.runeword_skill_combo.addItem("不限", "不限")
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
        self.runeword_query_button = QPushButton("开始查价")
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
        self.helmet_runeword_skill_combo = QComboBox()
        self.helmet_runeword_skill_combo.addItem("不限", "不限")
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
        self.helmet_runeword_query_button = QPushButton("开始查价")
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
        self.body_runeword_query_button = QPushButton("开始查价")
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
        self.weapon_runeword_query_button = QPushButton("开始查价")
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
        self.currency_query_button = QPushButton("开始查价")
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
        self.grand_charm_query_button = QPushButton("开始查价")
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
        self.small_charm_query_button = QPushButton("开始查价")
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
        self.blue_jewel_query_button = QPushButton("开始查价")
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
        self.rare_jewel_query_button = QPushButton("开始查价")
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

        blue_accessory_note = QLabel(
            "蓝色魔法饰品最多组合2条词缀。戒指关注 FCR、法力、"
            "全抗、MF、属性与双吸；项链还会开放技能树和职业全技能。"
        )
        blue_accessory_note.setObjectName("meta")
        blue_accessory_note.setWordWrap(True)
        blue_accessory_form_layout.addWidget(blue_accessory_note)
        blue_accessory_layout.addWidget(blue_accessory_form)
        blue_accessory_layout.addStretch(1)

        blue_accessory_actions = QHBoxLayout()
        self.blue_accessory_query_button = QPushButton("开始查价")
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
        self.blue_armor_query_button = QPushButton("开始查价")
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
        self.blue_helmet_query_button = QPushButton("开始查价")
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
        blue_weapon_base_row.addWidget(QLabel("孔数"))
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
        blue_weapon_claw_tree_row.addWidget(QLabel("爪类技能系"))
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
        self.blue_weapon_query_button = QPushButton("开始查价")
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
        base_row.addWidget(QLabel("孔数")); self.yellow_accessory_socket_combo = QComboBox()
        self.yellow_accessory_socket_combo.addItem("不限",None)
        for sockets in range(7): self.yellow_accessory_socket_combo.addItem(f"{sockets}孔",sockets)
        base_row.addWidget(self.yellow_accessory_socket_combo,1)
        base_row.addWidget(QLabel("形态")); self.yellow_accessory_form_combo=QComboBox()
        self.yellow_accessory_form_combo.addItem("不限","");self.yellow_accessory_form_combo.addItem("有形","有形");self.yellow_accessory_form_combo.addItem("无形","无形")
        base_row.addWidget(self.yellow_accessory_form_combo,1)
        self.yellow_accessory_recipe_area=QWidget(); recipe_row=QHBoxLayout(self.yellow_accessory_recipe_area);recipe_row.setContentsMargins(0,0,0,0)
        recipe_row.addWidget(QLabel("手工配方"));self.yellow_accessory_recipe_combo=QComboBox()
        recipe_row.addWidget(self.yellow_accessory_recipe_combo,1);yellow_form_layout.addWidget(self.yellow_accessory_recipe_area)
        yellow_form_layout.addWidget(self.yellow_accessory_base_area)
        self.yellow_accessory_recipe_combo.currentIndexChanged.connect(self._refresh_crafted_recipe_bases)
        row = QHBoxLayout(); row.addWidget(QLabel("词条分类"))
        self.yellow_accessory_category_combo = QComboBox()
        row.addWidget(self.yellow_accessory_category_combo, 1); yellow_form_layout.addLayout(row)
        self.yellow_accessory_claw_tree_container = QWidget()
        yellow_claw_tree_row = QHBoxLayout(
            self.yellow_accessory_claw_tree_container
        )
        yellow_claw_tree_row.setContentsMargins(0, 0, 0, 0)
        yellow_claw_tree_row.addWidget(QLabel("爪类技能系"))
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
        self.yellow_accessory_query_button = QPushButton("开始查价"); self.yellow_accessory_query_button.setObjectName("primaryButton")
        self.yellow_accessory_query_button.clicked.connect(self.start_yellow_accessory_query)
        actions.addWidget(self.yellow_accessory_query_button)
        self.yellow_accessory_cancel_button = QPushButton("取消"); self.yellow_accessory_cancel_button.setEnabled(False)
        self.yellow_accessory_cancel_button.clicked.connect(self.cancel_query); actions.addWidget(self.yellow_accessory_cancel_button)
        self.yellow_accessory_progress_label = QLabel(""); actions.addWidget(self.yellow_accessory_progress_label, 1)
        yellow_layout.addLayout(actions); self.content_stack.addWidget(self.yellow_accessory_page)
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
        result_head = QHBoxLayout(result_header)
        result_head.setContentsMargins(12, 8, 12, 8)
        self.result_heading = QLabel("挂单结果")
        self.result_heading.setObjectName("sectionTitle")
        result_head.addWidget(self.result_heading)
        self.result_meta = QLabel("")
        self.result_meta.setObjectName("meta")
        result_head.addWidget(self.result_meta, 1)
        self.back_button = QPushButton("返回查看装备信息")
        self.back_button.clicked.connect(self.show_detail_view)
        result_head.addWidget(self.back_button)
        result_layout.addWidget(result_header)

        self.result_tabs = QTabWidget()
        result_layout.addWidget(self.result_tabs, 1)
        self.result_tables: dict[str, QTableWidget] = {}
        for key, label in (
            ("matched", "匹配"),
            ("outside", "区间外"),
            ("unknown", "信息不足"),
            ("over", "超范围"),
            ("unrecognised", "未识别"),
            ("blind", "未鉴定/盲盒"),
            ("bundle", "套餐/搭售"),
        ):
            table = self._build_result_table()
            table.doubleClicked.connect(self.open_selected_listing)
            self.result_tabs.addTab(table, label)
            self.result_tables[key] = table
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
        open_button = QPushButton("打开选中挂单")
        open_button.clicked.connect(self.open_selected_listing)
        footer.addWidget(open_button)
        right_layout.addWidget(footer_frame)

        self._normalize_interface()

        self.setStyleSheet("""
            QMainWindow, QWidget#appRoot { background: #ebe7dd; color: #24231f; }
            QWidget { color: #24231f; font-size: 9pt; }
            QFrame#topBar, QFrame#detailHeader, QFrame#sectionHeader,
            QFrame#footerBar, QWidget#sidePanel {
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
            QSplitter::handle { background: transparent; }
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
        variable_title = QLabel("可变词条 · 填写 min / max")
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

    def _build_result_table(self) -> QTableWidget:
        table = QTableWidget(0, 5)
        table.setHorizontalHeaderLabels(["价格", "标准化信息", "状态", "挂单标题", "店铺号"])
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setAlternatingRowColors(True)
        table.setShowGrid(False)
        table.setWordWrap(True)
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(32)
        table.horizontalHeader().setHighlightSections(False)
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        return table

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
        previous = self.current_slug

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

        visible_weapon_kinds = white_weapon_bases.matching_kinds(needle)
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
                bow_group = branch("职业弓（亚马逊）")
                professional_bases = tuple(
                    base for base in bow_query.ELITE_BASES
                    if grade_ok(base)
                )
                bow_group.setText(
                    1,
                    f"{len(professional_bases)} / 共{len(bases)}类",
                )
                for base in professional_bases:
                    if needle and not any(
                        needle in alias.casefold()
                        for alias in base["aliases"]
                    ):
                        continue
                    child = QTreeWidgetItem([base["name"], "亚马逊弓技能"])
                    child.setData(0, Qt.ItemDataRole.UserRole, {
                        "kind": "bow_elite",
                        "base_code": base["code"],
                    })
                    child.setToolTip(
                        0,
                        "、".join(base["aliases"]),
                    )
                    bow_group.addChild(child)
                professional_codes = {
                    base["code"] for base in bow_query.ELITE_BASES
                }
                remaining_bows = tuple(
                    base for base in bases
                    if base["code"] not in professional_codes
                )
                if remaining_bows and (
                    not needle
                    or any(
                        needle in alias.casefold()
                        for base in remaining_bows
                        for alias in base["aliases"]
                    )
                ):
                    other_bow_node = branch(f"其他（{len(remaining_bows)}）")
                    other_bow_node.setToolTip(
                        0,
                        "、".join(base["name"] for base in remaining_bows),
                    )
                    bow_group.addChild(other_bow_node)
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
                five = QTreeWidgetItem(["权杖（5孔）", "技能底材"])
                five.setData(0, Qt.ItemDataRole.UserRole, {
                    "kind": "scepter_skill",
                })
                kind_node.addChild(five)
                three = QTreeWidgetItem(["权杖（3孔）", "通用底材"])
                three.setData(0, Qt.ItemDataRole.UserRole, {
                    "kind": "small_scepter",
                })
                kind_node.addChild(three)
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
                        child = QTreeWidgetItem([
                            base["name"],
                            "最大1孔",
                        ])
                        child.setFlags(
                            child.flags() & ~Qt.ItemFlag.ItemIsSelectable
                        )
                        other_dagger.addChild(child)
                    kind_node.addChild(other_dagger)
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
                else ""
            )
            if is_polearm:
                unlimited = QTreeWidgetItem([
                    "不限（全部有效底材）",
                    "全部有效底材",
                ])
                unlimited.setData(
                    0,
                    Qt.ItemDataRole.UserRole,
                    {
                        "kind": "polearm_elite",
                        "base_code": "",
                    },
                )
                unlimited.setToolTip(
                    0,
                    "在全部有效长柄武器底材中查询",
                )
                kind_node.addChild(unlimited)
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
                            base["grade"],
                        ])
                        child.setFlags(
                            child.flags() & ~Qt.ItemFlag.ItemIsSelectable
                        )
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
        barbarian_helmet_node = QTreeWidgetItem(["野蛮人头盔（5BO）", "15 类"])
        barbarian_helmet_node.setData(0, Qt.ItemDataRole.UserRole, {
            "kind": "barbarian_helmet",
        })
        if not needle or needle in "白色底材 头盔 野蛮人头盔 5bo 5波":
            helmet_group.addChild(barbarian_helmet_node)
        druid_helmet_node = QTreeWidgetItem(["德鲁伊头盔（试验）", "候选技能11项"])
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
        crafted_other_node=branch("其他（当前无挂单公式）")
        for label,slot in (("武器","weapon"),("头盔","helmet"),("副手","offhand"),("胸甲","body"),("腰带","belt"),("手套","gloves"),("鞋子","boots"),("戒指","ring"),("项链","amulet")):
            if slot=="weapon":
                node=QTreeWidgetItem(["武器","4类配方"])
                node.setData(0,Qt.ItemDataRole.UserRole,{"kind":"crafted","slot":"weapon"})
            else:
                node=QTreeWidgetItem([label,"手工装备"])
                node.setData(0,Qt.ItemDataRole.UserRole,{"kind":"crafted","slot":slot})
            (crafted_other_node if slot in {"offhand","body"} else crafted_node).addChild(node)
        crafted_node.addChild(crafted_other_node)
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

        if previous and not self._select_slug(previous):
            # The active item may be hidden by the new quality/search filter.
            # Keep its detail page open instead of jumping to an unrelated item.
            self.tree.clearSelection()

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
            self._ocr_previous_widget = current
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
        self.search_edit.setFocus()
        self.search_edit.selectAll()
        self.footer_status.setText("已切换到手动查找")

    def _select_combo_data(self, combo: QComboBox, value) -> bool:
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
        variables = payload.get("variables")
        states = payload.get("states")
        candidates = getattr(identity, "candidates", ())
        if not candidates:
            if (
                getattr(identity, "category", "") == "白装底材"
                and getattr(identity, "base_name", "")
            ):
                self._apply_ocr_white_base(identity, payload)
                return
            if getattr(identity, "category", "") == "通货":
                if self._apply_ocr_currency(identity, payload):
                    return
            if payload.get("affixes") is not None:
                if self._apply_ocr_magic(identity, payload):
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
            if not self._select_slug(slug):
                self.search_edit.clear()
                self._populate_tree()
                self._select_slug(slug)
            if self.current_slug != slug:
                self.show_item(slug)
            if variables is not None:
                for match in variables.matches:
                    key = core.equipment_query._clean(
                        match.definition.label
                    )
                    value = overrides.get(key)
                    if value is None:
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
            if states is not None:
                for field in states.fields:
                    combo = self.state_combos.get({
                        "form": "形态",
                        "drilled": "打孔",
                        "inlaid": "镶嵌",
                    }.get(field.key, ""))
                    value = state_overrides.get(field.key, field.value)
                    if combo is not None and self._select_combo_data(
                        combo,
                        value,
                    ):
                        applied += 1
        elif candidate.category == "套装":
            self.show_set_item(candidate.key)
            if variables is not None:
                for match in variables.matches:
                    for low, high, definition in (
                        self.set_variable_inputs.values()
                    ):
                        if (
                            core.equipment_query._clean(
                                definition.get("label") or ""
                            )
                            != core.equipment_query._clean(
                                match.definition.label
                            )
                        ):
                            continue
                        value = overrides.get(definition.get("key"))
                        if value is None:
                            if (
                                match.status != "matched"
                                or match.value is None
                            ):
                                continue
                            value = match.value
                        text = str(int(float(value)))
                        low.setText(text)
                        high.setText(text)
                        applied += 1
                        break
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
                        socket_field.value,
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
        self.footer_status.setText(
            f"OCR 已回填 {candidate.name}：{applied} 项"
        )

    def _apply_ocr_white_base(
        self,
        identity,
        payload: dict,
    ) -> None:
        base_name = identity.base_name
        values = payload.get("values") or {}
        route = ocr_query_apply.white_base_route(
            base_name,
            form=str(values.get("form") or ""),
        )
        if route is None:
            QMessageBox.information(
                self,
                "白装结果已识别",
                f"已识别为“{base_name}”，但这个底材不在现有查价页面中。",
            )
            return
        form = str(values.get("form") or "有形")
        sockets = str(values.get("sockets") or "")
        ed = str(values.get("enhanced_defense") or values.get("enhanced_damage") or "")
        edur = str(values.get("enhanced_durability") or "")
        defense = str(values.get("defense") or "")
        ar = str(values.get("attack_rating") or "")
        resistance = str(values.get("all_resistance") or "")
        skills = self._ocr_base_skill_levels(payload)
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
            self.barbarian_bc_check.setChecked(self._ocr_skill(skills, "战斗指挥", "BC") > 0)
            self.barbarian_fi_check.setChecked(self._ocr_skill(skills, "寻找物品", "FI") > 0)
        elif route.mode == "druid_helmet":
            self.show_druid_helmet_search()
            for name, level in skills.items():
                index = self.druid_skill_combo.findData(name)
                if index >= 0:
                    self.druid_skill_combo.setCurrentIndex(index)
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
            self.bow_amazon_skill_check.setChecked(self._ocr_skill(skills, "弓") >= 3)
            set_pair(self.bow_ed_min_edit, self.bow_ed_max_edit, ed)
            set_pair(self.bow_ar_min_edit, self.bow_ar_max_edit, ar)
            check_socket(self.bow_socket_checks, sockets)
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
            poison = self._ocr_skill(skills, "剧毒新星")
            if poison > 0 and self._ocr_skill(skills, "骨矛") == 0:
                select(self.wand_skill_combo, "剧毒新星")
            else:
                select(self.wand_skill_combo, "骨矛")
                self.wand_skill_1_edit.setText(str(self._ocr_skill(skills, "骨矛") or 3))
                self.wand_skill_2_edit.setText(str(self._ocr_skill(skills, "骨魂") or 3))
            self.wand_socket_0_check.setChecked(sockets == "0")
            self.wand_socket_2_check.setChecked(sockets == "2")
        elif route.mode == "scepter_skill":
            self.show_scepter_search()
            select(self.scepter_base_combo, route.base_code)
            hammer = self._ocr_skill(skills, "祝福之锤")
            fist = self._ocr_skill(skills, "天堂之拳")
            if fist > 0 and hammer == 0:
                select(self.scepter_route_combo, "天堂之拳")
                self.scepter_skill_1_edit.setText(str(fist or 3))
                self.scepter_skill_2_edit.setText(str(self._ocr_skill(skills, "圣光弹")))
            else:
                select(self.scepter_route_combo, "祝福之锤")
                self.scepter_skill_1_edit.setText(str(hammer or 3))
                self.scepter_skill_2_edit.setText(str(self._ocr_skill(skills, "专注")))
            self.scepter_socket_0_check.setChecked(sockets == "0")
            self.scepter_socket_4_check.setChecked(sockets == "4")
            self.scepter_socket_5_check.setChecked(sockets == "5")
            select(self.scepter_form_combo, form)
        elif route.mode == "small_scepter":
            self.show_small_scepter_search()
            select(self.small_scepter_base_combo, route.base_code)
            select(self.small_scepter_form_combo, form)
            check_socket(self.small_scepter_socket_checks, sockets)
            set_pair(self.small_scepter_ed_min_edit, self.small_scepter_ed_max_edit, ed)
            set_pair(self.small_scepter_ar_min_edit, self.small_scepter_ar_max_edit, ar)
            set_pair(self.small_scepter_durability_min_edit, self.small_scepter_durability_max_edit, edur)
        elif route.mode == "dagger_skill":
            self.show_dagger_search()
            select(self.dagger_base_combo, route.base_code)
            self.dagger_abyss_edit.setText(str(self._ocr_skill(skills, "深渊") or 3))
            self.dagger_chain_edit.setText(str(self._ocr_skill(skills, "瘴气锁链")))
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
        self.current_mode = {
            "helmet_base": "helmet",
        }.get(route.mode, route.mode)
        self.footer_status.setText(
            f"OCR 已带入白装底材：{base_name}"
            + (f"，{applied} 项" if applied else "")
        )

    def _ocr_base_skill_levels(self, payload: dict) -> dict[str, int]:
        result = {}
        base = payload.get("base")
        for field in getattr(base, "fields", ()):
            if not field.label.startswith("底材技能"):
                continue
            name = field.label.split(" · ", 1)[-1].strip()
            value = re.search(r"\d+", field.value or "")
            if name and value:
                result[name] = int(value.group(0))
        for key, text in (payload.get("values") or {}).items():
            if not str(key).startswith("base_skill:"):
                continue
            value = re.search(r"\d+", str(text or ""))
            if value is None:
                continue
            suffix = str(key).rsplit(":", 1)[-1]
            name = {
                "bc": "战斗指挥 BC",
                "bo": "战斗命令 BO",
                "fi": "寻找物品 FI",
                "speed": "增强速度",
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
        for name in skills:
            index = combo.findData(name)
            if index >= 0:
                combo.setCurrentIndex(index)
                return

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
        form = str(values.get("form") or "有形")
        ed = str(values.get("enhanced_defense") or values.get("enhanced_damage") or "")
        edur = str(values.get("enhanced_durability") or "")
        defense = str(values.get("defense") or "")
        resistance = str(values.get("all_resistance") or "")
        ar = str(values.get("attack_rating") or "")
        skills = self._ocr_base_skill_levels(payload)

        def pair(low, high, value: str) -> None:
            if value:
                low.setText(value)
                high.setText(value)

        def fill_variables(mapping) -> int:
            total = 0
            if variables is None:
                return total
            for low, high, definition in mapping.values():
                label = core.equipment_query._clean(
                    definition.get("label") or ""
                )
                match = next(
                    (
                        row for row in variables.matches
                        if core.equipment_query._clean(
                            row.definition.label
                        ) == label
                    ),
                    None,
                )
                if match is None:
                    continue
                value = (payload.get("values") or {}).get(label)
                if value is None and match.status == "matched":
                    value = match.value
                if value is None:
                    continue
                low.setText(str(value))
                high.setText(str(value))
                total += 1
            return total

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
            elif int(base_row.get("max_sockets") or 0) >= 3:
                base_type = "general3"
            else:
                base_type = "general2"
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
                else "general"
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
            for name in skills:
                if name in claw_query.SKILL_NAME_SET:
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
        form = str(values.get("form") or "有形")
        sockets = str(values.get("sockets") or "")
        defense = str(values.get("defense") or "")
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
            self._select_combo_data(self.blue_armor_socket_combo, sockets)
            self.blue_armor_defense_min.clear()
            self.blue_armor_defense_max.clear()
            if defense:
                self.blue_armor_defense_min.setText(defense)
                self.blue_armor_defense_max.setText(defense)
        elif route.mode == "blue_helmet":
            self.show_blue_helmet(route.family)
            self._select_combo_data(self.blue_helmet_base_combo, route.base_code)
            self._select_combo_data(self.blue_helmet_form_combo, form)
            self._select_combo_data(self.blue_helmet_socket_combo, sockets)
        elif route.mode == "blue_weapon":
            self.show_blue_weapon(route.weapon_kind)
            self._select_combo_data(self.blue_weapon_base_combo, route.base_code)
            self._select_combo_data(self.blue_weapon_form_combo, form)
            self._select_combo_data(self.blue_weapon_socket_combo, sockets)
        elif route.mode in {"yellow_accessory", "crafted"}:
            if route.mode == "crafted":
                self.show_crafted(route.slot, route.weapon_kind)
            else:
                self.show_yellow_accessory(route.slot, route.weapon_kind)
            self._select_combo_data(
                self.yellow_accessory_base_combo,
                route.base_code,
            )
            self._select_combo_data(
                self.yellow_accessory_form_combo,
                form,
            )
            self._select_combo_data(
                self.yellow_accessory_socket_combo,
                sockets,
            )
        else:
            return False
        applied = self._ocr_add_magic_conditions(
            route.mode,
            matches,
            values,
        )
        self.footer_status.setText(
            f"OCR 已带入魔法/亮金装备：{getattr(identity, 'base_name', '')}"
            f"，{applied} 条词条"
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
                lambda category: blue_weapon_query.affixes_for_category(
                    category,
                    self.current_blue_weapon_category,
                ),
                matches,
                overrides,
            )
        if mode in {"yellow_accessory", "crafted"}:
            provider = (
                crafted_query.affixes_for_category
                if mode == "crafted"
                else yellow_accessory_query.affixes_for_category
            )
            return self._ocr_add_from_page(
                self.yellow_accessory_category_combo,
                self.yellow_accessory_affix_combo,
                self.yellow_accessory_add_button,
                self.yellow_accessory_condition_widgets,
                self._refresh_yellow_accessory_options,
                lambda category: provider(
                    category,
                    self.current_yellow_accessory_slot,
                    self.current_yellow_weapon_category,
                ),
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
            if match.status != "matched" or match.value is None:
                continue
            selected = False
            for category_index in range(category_combo.count()):
                category_combo.setCurrentIndex(category_index)
                category = category_combo.currentData() or ""
                if prepare is not None:
                    prepare(match, category)
                refresh()
                candidates = tuple(provider(category))
                best = None
                best_index = -1
                for option_index in range(affix_combo.count()):
                    key = affix_combo.itemData(option_index)
                    candidate = next(
                        (
                            row for row in candidates
                            if row.get("key") == key
                        ),
                        None,
                    )
                    if candidate is None:
                        continue
                    score = ocr_query_apply.condition_match_score(
                        match,
                        candidate,
                    )
                    if best is None or score > best[0]:
                        best = (score, candidate)
                        best_index = option_index
                if best is None or best[0] <= 0:
                    continue
                affix_combo.setCurrentIndex(best_index)
                add_button.click()
                data = widgets.get(best[1]["key"])
                if data is None:
                    continue
                text = (
                    overrides.get(match.definition.key)
                    or match.value_text
                    or str(match.value)
                )
                number = re.search(r"[-+]?\d+(?:\.\d+)?", text)
                if number is None:
                    number_text = str(match.value)
                else:
                    number_text = number.group(0).lstrip("+")
                if len(data) == 3 and isinstance(data[1], dict):
                    component_inputs = data[1]
                    for component_key, inputs in component_inputs.items():
                        component_definition = inputs[2]
                        if ocr_query_apply.condition_match_score(
                            match,
                            component_definition,
                        ) > 0:
                            inputs[0].setText(number_text)
                            inputs[1].setText(number_text)
                            break
                else:
                    data[1].setText(number_text)
                    data[2].setText(number_text)
                added += 1
                selected = True
                break
            if not selected:
                continue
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
        if payload.get("kind") == "equipment":
            slug = payload.get("slug") or ""
            if not slug or slug == self.current_slug:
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
            self.show_bow_search(payload.get("base_code") or "")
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
            self.show_scepter_search()
        elif payload.get("kind") == "small_scepter":
            self.current_slug = ""
            self.current_mode = "small_scepter"
            self.show_small_scepter_search()
        elif payload.get("kind") == "dagger_skill":
            self.current_slug = ""
            self.current_mode = "dagger_skill"
            self.show_dagger_search()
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
        self.grand_charm_query_button.setEnabled(
            not (self.worker and self.worker.isRunning())
        )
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
        self.small_charm_query_button.setEnabled(
            not (self.worker and self.worker.isRunning())
        )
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
        self.blue_jewel_query_button.setEnabled(
            not (self.worker and self.worker.isRunning())
        )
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
        self._refresh_blue_accessory_options()
        self.blue_accessory_query_button.setText("开始查价")
        self.blue_accessory_query_button.setEnabled(
            not (self.worker and self.worker.isRunning())
        )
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
        self.blue_armor_query_button.setEnabled(
            not (self.worker and self.worker.isRunning())
        )
        self.blue_armor_progress_label.setText("")
        self.footer_status.setText(f"蓝色魔法装备 · {title}")
        self.content_stack.setCurrentWidget(self.blue_armor_page)

    def _refresh_blue_helmet_options(self, *_args) -> None:
        category = self.blue_helmet_category_combo.currentData() or ""
        self.blue_helmet_affix_combo.clear()
        for affix in blue_helmet_query.affixes_for_category(
            self.current_blue_helmet_family,
            category,
        ):
            self.blue_helmet_affix_combo.addItem(
                affix["label"],
                affix["key"],
            )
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
        self.blue_helmet_query_button.setEnabled(
            not (self.worker and self.worker.isRunning())
        )
        self.blue_helmet_progress_label.setText("")
        self.footer_status.setText(f"蓝色魔法装备 · {title}")
        self.content_stack.setCurrentWidget(self.blue_helmet_page)

    def _refresh_blue_weapon_options(self, *_args) -> None:
        category = self.blue_weapon_category_combo.currentData() or ""
        self.blue_weapon_affix_combo.clear()
        claw_staff = (
            category == "底材技能"
            and self.current_blue_weapon_category == "爪子"
        )
        self.blue_weapon_claw_tree_container.setVisible(claw_staff)
        affixes = blue_weapon_query.affixes_for_category(
            category,
            self.current_blue_weapon_category,
        )
        if claw_staff:
            tree = self.blue_weapon_claw_tree_combo.currentData() or ""
            if not tree:
                self.blue_weapon_affix_combo.addItem(
                    "请先选择技能系…",
                    "",
                )
                self._refresh_blue_weapon_add_button()
                return
            allowed = {
                f"claw:{skill}"
                for skill in claw_query.SKILL_NAMES_BY_TREE.get(tree, ())
            }
            affixes = tuple(
                affix for affix in affixes
                if affix["key"] in allowed
            )
        for affix in affixes:
            self.blue_weapon_affix_combo.addItem(affix["label"], affix["key"])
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
        self.blue_weapon_category_combo.blockSignals(True)
        self.blue_weapon_category_combo.clear()
        for affix_category in blue_weapon_query.STAT_CATEGORIES:
            if (
                affix_category == "底材技能"
                and not blue_weapon_query.affixes_for_category(
                    affix_category,
                    category,
                )
            ):
                continue
            self.blue_weapon_category_combo.addItem(
                affix_category,
                affix_category,
            )
        self.blue_weapon_category_combo.setCurrentIndex(0)
        self.blue_weapon_category_combo.blockSignals(False)
        self.blue_weapon_claw_tree_combo.blockSignals(True)
        self.blue_weapon_claw_tree_combo.setCurrentIndex(0)
        self.blue_weapon_claw_tree_combo.blockSignals(False)
        self._refresh_blue_weapon_options()
        self.blue_weapon_query_button.setEnabled(not (self.worker and self.worker.isRunning()))
        self.blue_weapon_progress_label.setText("")
        self.footer_status.setText(title)
        self.content_stack.setCurrentWidget(self.blue_weapon_page)

    def _refresh_yellow_accessory_options(self, *_args) -> None:
        category = self.yellow_accessory_category_combo.currentData() or ""
        self.yellow_accessory_affix_combo.clear()
        claw_staff = (
            category == "底材技能"
            and self.current_yellow_accessory_slot == "weapon"
            and self.current_yellow_weapon_category == "爪子"
        )
        self.yellow_accessory_claw_tree_container.setVisible(claw_staff)
        if self.current_crafted_mode:
            affixes=crafted_query.affixes_for_category(category,self.current_yellow_accessory_slot,self.current_yellow_weapon_category)
        else:
            affixes=yellow_accessory_query.affixes_for_category(category,self.current_yellow_accessory_slot,self.current_yellow_weapon_category)
        if claw_staff:
            tree = self.yellow_accessory_claw_tree_combo.currentData() or ""
            if not tree:
                self.yellow_accessory_affix_combo.addItem(
                    "请先选择技能系…",
                    "",
                )
                self._refresh_yellow_accessory_add_button()
                return
            allowed = {
                f"claw:{skill}"
                for skill in claw_query.SKILL_NAMES_BY_TREE.get(tree, ())
            }
            affixes = tuple(
                affix for affix in affixes
                if affix["key"] in allowed
            )
        self._populate_grouped_affix_combo(
            self.yellow_accessory_affix_combo,
            affixes,
        )
        self._refresh_yellow_accessory_add_button()

    def _refresh_yellow_accessory_add_button(self, *_args) -> None:
        key = self.yellow_accessory_affix_combo.currentData() or ""
        selected = getattr(self, "yellow_accessory_condition_widgets", {})
        self.yellow_accessory_add_button.setEnabled(bool(key) and key not in selected and len(selected) < 6)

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
        low,high=QLineEdit(),QLineEdit(); low.setValidator(QIntValidator(affix["minimum"],affix["maximum"],low)); high.setValidator(QIntValidator(affix["minimum"],affix["maximum"],high))
        row.addWidget(low)
        row.addWidget(QLabel("–"))
        row.addWidget(high)
        row.addStretch(1)
        self._set_defense_placeholders(low,high,affix["minimum"],affix["maximum"])
        self._normalize_line_edits(container)
        self.yellow_accessory_condition_layout.addWidget(container)
        self.yellow_accessory_condition_widgets[key]=(container,low,high,affix)
        self._refresh_yellow_accessory_add_button()

    def show_yellow_accessory(self, slot: str, weapon_category: str = "") -> None:
        self.current_crafted_mode = False
        self.current_yellow_accessory_slot=slot; self.current_yellow_weapon_category=weapon_category; self.current_mode="yellow_accessory"
        self.yellow_accessory_recipe_area.setVisible(False)
        title=yellow_accessory_query.LABELS[slot] + (f" · {weapon_category}" if weapon_category else "")
        self.detail_title.setText(title); self.detail_meta.setText("黄色亮金装备 · 最多6条稀有词缀")
        self.yellow_accessory_title.setText(title); self._clear_yellow_accessory_conditions()
        self.yellow_accessory_base_area.setVisible(slot not in {"ring","amulet"})
        self.yellow_accessory_base_combo.clear(); self.yellow_accessory_base_combo.addItem("不限","")
        for base in yellow_accessory_query.base_options_for(slot,weapon_category):
            self.yellow_accessory_base_combo.addItem(blue_weapon_query.base_label(base),base["code"])
        self.yellow_accessory_socket_combo.setCurrentIndex(0)
        self.yellow_accessory_form_combo.setCurrentIndex(0)
        self.yellow_accessory_category_combo.clear()
        for category in yellow_accessory_query.GROUPS:
            if category=="底材技能" and not yellow_accessory_query.affixes_for_category(category,slot,weapon_category):
                continue
            self.yellow_accessory_category_combo.addItem(category,category)
        self.yellow_accessory_claw_tree_combo.blockSignals(True)
        self.yellow_accessory_claw_tree_combo.setCurrentIndex(0)
        self.yellow_accessory_claw_tree_combo.blockSignals(False)
        self._refresh_yellow_accessory_options()
        self.yellow_accessory_query_button.setEnabled(not(self.worker and self.worker.isRunning()))
        self.yellow_accessory_progress_label.setText(""); self.content_stack.setCurrentWidget(self.yellow_accessory_page)

    def show_crafted(self, slot: str, weapon_category: str = "") -> None:
        self.show_yellow_accessory(slot,weapon_category)
        self.current_crafted_mode=True; self.current_mode="crafted"
        title=crafted_query.LABELS[slot]+(f" · {weapon_category}" if weapon_category else "")
        self.detail_title.setText(title); self.yellow_accessory_title.setText(title)
        self.detail_meta.setText("橙色手工装备 · 固定配方词条 + 最多4条随机词缀")
        self.yellow_accessory_recipe_area.setVisible(slot=="weapon")
        self.yellow_accessory_recipe_combo.blockSignals(True);self.yellow_accessory_recipe_combo.clear()
        if slot=="weapon":
            for recipe,row in crafted_query.RECIPES.items():
                self.yellow_accessory_recipe_combo.addItem(recipe,recipe)
            self.yellow_accessory_recipe_combo.setCurrentIndex(0)
        self.yellow_accessory_recipe_combo.blockSignals(False)
        self.yellow_accessory_category_combo.clear()
        for category in crafted_query.GROUPS:
            if category=="底材技能" and not crafted_query.affixes_for_category(category,slot,weapon_category):
                continue
            self.yellow_accessory_category_combo.addItem(category,category)
        self._refresh_yellow_accessory_options()
        if slot=="weapon":self._refresh_crafted_recipe_bases()

    def _refresh_crafted_recipe_bases(self,*_args)->None:
        if not self.current_crafted_mode or self.current_yellow_accessory_slot!="weapon":return
        recipe=self.yellow_accessory_recipe_combo.currentData() or ""
        self.yellow_accessory_base_combo.clear();self.yellow_accessory_base_combo.addItem("不限","")
        for base in crafted_query.recipe_base_options(recipe):
            self.yellow_accessory_base_combo.addItem(blue_weapon_query.base_label(base),base["code"])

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
        self.rare_jewel_query_button.setEnabled(
            not (self.worker and self.worker.isRunning())
        )
        self.rare_jewel_progress_label.setText("")
        self.footer_status.setText("珠宝 · 黄色亮金珠宝")
        self.content_stack.setCurrentWidget(self.rare_jewel_page)

    def show_currency(self, payload: dict) -> None:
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
        self.currency_query_button.setEnabled(
            not (self.worker and self.worker.isRunning())
        )
        self.currency_progress_label.setText("")
        self.footer_status.setText(f"通货 · {item['card']} · {item['label']}")
        self.content_stack.setCurrentWidget(self.currency_page)

    def show_detail_view(self) -> None:
        if self.current_mode == "blue_jewel":
            self.content_stack.setCurrentWidget(self.blue_jewel_page)
            self.blue_jewel_query_button.setText("开始查价")
            self.blue_jewel_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "rare_jewel":
            self.content_stack.setCurrentWidget(self.rare_jewel_page)
            self.rare_jewel_query_button.setText("开始查价")
            self.rare_jewel_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "blue_accessory":
            self.content_stack.setCurrentWidget(self.blue_accessory_page)
            self.blue_accessory_query_button.setText("开始查价")
            self.blue_accessory_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "blue_armor":
            self.content_stack.setCurrentWidget(self.blue_armor_page)
            self.blue_armor_query_button.setText("开始查价")
            self.blue_armor_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "blue_helmet":
            self.content_stack.setCurrentWidget(self.blue_helmet_page)
            self.blue_helmet_query_button.setText("开始查价")
            self.blue_helmet_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "blue_weapon":
            self.content_stack.setCurrentWidget(self.blue_weapon_page)
            self.blue_weapon_query_button.setText("开始查价")
            self.blue_weapon_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "yellow_accessory":
            self.content_stack.setCurrentWidget(self.yellow_accessory_page)
            self.yellow_accessory_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "crafted":
            self.content_stack.setCurrentWidget(self.yellow_accessory_page)
            self.yellow_accessory_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "small_charm_blue":
            self.content_stack.setCurrentWidget(self.small_charm_page)
            self.small_charm_query_button.setText("开始查价")
            self.small_charm_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "grand_charm_blue":
            self.content_stack.setCurrentWidget(self.grand_charm_page)
            self.grand_charm_query_button.setText("开始查价")
            self.grand_charm_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "currency":
            self.content_stack.setCurrentWidget(self.currency_page)
            self.currency_query_button.setText("开始查价")
            self.currency_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "weapon_runeword":
            self.content_stack.setCurrentWidget(self.weapon_runeword_page)
            self.weapon_runeword_query_button.setText("开始查价")
            self.weapon_runeword_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "body_runeword":
            self.content_stack.setCurrentWidget(self.body_runeword_page)
            self.body_runeword_query_button.setText("开始查价")
            self.body_runeword_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "helmet_runeword":
            self.content_stack.setCurrentWidget(self.helmet_runeword_page)
            self.helmet_runeword_query_button.setText("开始查价")
            self.helmet_runeword_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "shield_runeword":
            self.content_stack.setCurrentWidget(self.shield_runeword_page)
            self.runeword_query_button.setText("开始查价")
            self.runeword_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "set_item":
            self.content_stack.setCurrentWidget(self.set_item_page)
            self.set_query_button.setText("开始查价")
            self.set_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "claw_skill":
            self.content_stack.setCurrentWidget(self.claw_page)
            self.claw_query_button.setText("开始查价")
            self._refresh_claw_query_button()
        elif self.current_mode == "dagger_skill":
            self.content_stack.setCurrentWidget(self.dagger_page)
            self.dagger_query_button.setText("开始查价")
            self.dagger_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "small_scepter":
            self.content_stack.setCurrentWidget(self.small_scepter_page)
            self.small_scepter_query_button.setText("开始查价")
            self.small_scepter_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "scepter_skill":
            self.content_stack.setCurrentWidget(self.scepter_page)
            self.scepter_query_button.setText("开始查价")
            self.scepter_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "wand_skill":
            self.content_stack.setCurrentWidget(self.wand_page)
            self.wand_query_button.setText("开始查价")
            self.wand_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "selected_weapon":
            self.content_stack.setCurrentWidget(self.selected_weapon_page)
            self.selected_query_button.setText("开始查价")
            self.selected_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "polearm_elite":
            self.content_stack.setCurrentWidget(self.polearm_page)
            self.polearm_query_button.setText("开始查价")
            self.polearm_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "bow_elite":
            self.content_stack.setCurrentWidget(self.bow_page)
            self.bow_query_button.setText("开始查价")
            self.bow_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "necro_head":
            self.content_stack.setCurrentWidget(self.necro_head_page)
            self.necro_query_button.setText("开始查价")
            self.necro_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "warlock_book":
            self.content_stack.setCurrentWidget(self.warlock_book_page)
            self.warlock_query_button.setText("开始查价")
            self.warlock_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "paladin_shield":
            self.content_stack.setCurrentWidget(self.paladin_shield_page)
            self.paladin_query_button.setText("开始查价")
            self.paladin_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "monarch_shield":
            self.content_stack.setCurrentWidget(self.monarch_shield_page)
            self.monarch_query_button.setText("开始查价")
            self.monarch_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "character_body_armor":
            self.content_stack.setCurrentWidget(self.character_body_page)
            self.character_body_query_button.setText("开始查价")
            self.character_body_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "mercenary_body_armor":
            self.content_stack.setCurrentWidget(self.body_armor_page)
            self.body_query_button.setText("开始查价")
            self.body_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "druid_helmet":
            self.content_stack.setCurrentWidget(self.druid_helmet_page)
            self.druid_query_button.setText("开始查价")
            self.druid_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "barbarian_helmet":
            self.content_stack.setCurrentWidget(self.barbarian_helmet_page)
            self.barbarian_query_button.setText("开始查价")
            self.barbarian_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        elif self.current_mode == "helmet":
            self.content_stack.setCurrentWidget(self.helmet_page)
            self.helmet_query_button.setText("开始查价")
            self.helmet_query_button.setEnabled(
                not (self.worker and self.worker.isRunning())
            )
        else:
            self.content_stack.setCurrentWidget(self.detail_page)
            self.query_button.setText("开始查价")
            self.query_button.setEnabled(bool(self.current_slug))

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

    def _refresh_bow_skill_input(self, *_args) -> None:
        if not hasattr(self, "bow_amazon_skill_check"):
            return
        code = self.bow_base_combo.currentData() or ""
        enabled = code in bow_query.AMAZON_SKILL_CODES
        self.bow_amazon_skill_check.setEnabled(enabled)
        if not enabled:
            self.bow_amazon_skill_check.setChecked(False)

    def _refresh_selected_weapon_inputs(self, *_args) -> None:
        if not hasattr(self, "selected_base_combo"):
            return
        code = self.selected_base_combo.currentData() or ""
        amazon_enabled = (
            self.selected_weapon_kind == "长矛"
            and code in selected_weapon_query.AMAZON_SPEAR_CODES
        )
        self.selected_amazon_skill_check.setEnabled(amazon_enabled)
        if not amazon_enabled:
            self.selected_amazon_skill_check.setChecked(False)
        if code in selected_weapon_query.NO_ETHEREAL_CODES:
            self.selected_form_combo.setCurrentIndex(
                self.selected_form_combo.findData("有形")
            )
            self.selected_form_combo.setEnabled(False)
        else:
            self.selected_form_combo.setEnabled(True)

    def _refresh_claw_query_button(self) -> None:
        if not hasattr(self, "claw_query_button"):
            return
        self.claw_query_button.setEnabled(
            not (self.worker and self.worker.isRunning())
            and bool(self.claw_skill_editor.rows)
        )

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

    def show_helmet_search(self) -> None:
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

    def show_barbarian_helmet_search(self) -> None:
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("野蛮人头盔 · 5BO底材")
        self.detail_meta.setText(
            "白色底材 · 基础3BO · 当前无孔或天然3孔"
        )
        self.footer_status.setText("白色底材 · 野蛮人5BO头盔查询")
        self.content_stack.setCurrentWidget(self.barbarian_helmet_page)

    def show_druid_helmet_search(self) -> None:
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("德鲁伊头盔 · 候选技能试验版")
        self.detail_meta.setText(
            "白色底材 · 当前候选来自 DD373 已观察 +3 技能，尚未补全 staffmod 表"
        )
        self.footer_status.setText("白色底材 · 德鲁伊头盔候选技能查询")
        self.content_stack.setCurrentWidget(self.druid_helmet_page)

    def show_body_armor_search(self) -> None:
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
        self.content_stack.setCurrentWidget(self.body_armor_page)

    def show_character_body_search(self) -> None:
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
        self.content_stack.setCurrentWidget(self.character_body_page)

    def show_monarch_shield_search(self) -> None:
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

    def show_paladin_shield_search(self) -> None:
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
        self.content_stack.setCurrentWidget(self.paladin_shield_page)

    def show_warlock_book_search(self) -> None:
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("术士书 · 核心技能试验版")
        self.detail_meta.setText(
            "白色底材 · 15种书类底材 · 核心+3技能 · 最多2孔"
        )
        self.footer_status.setText("白色底材 · 术士书核心技能查询")
        self.content_stack.setCurrentWidget(self.warlock_book_page)

    def show_necro_head_search(self) -> None:
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("死灵首级 · 核心技能试验版")
        self.detail_meta.setText(
            "白色底材 · 12种核心技能候选 · 法球类副手 · 最多2孔"
        )
        self.footer_status.setText("白色底材 · 死灵首级核心技能查询")
        self.content_stack.setCurrentWidget(self.necro_head_page)

    def show_bow_search(self, base_code: str = "") -> None:
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("精华弓底材")
        self.detail_meta.setText(
            "白色武器 · 女杰/女族长弓与大院长/仕女长之弓"
        )
        self.footer_status.setText("白色武器 · 精华弓底材查询")
        if base_code:
            index = self.bow_base_combo.findData(base_code)
            if index >= 0:
                self.bow_base_combo.setCurrentIndex(index)
        else:
            self.bow_base_combo.setCurrentIndex(0)
        for checkbox in self.bow_socket_checks:
            checkbox.setChecked(False)
        self.content_stack.setCurrentWidget(self.bow_page)

    def show_polearm_search(self, base_code: str = "") -> None:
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
        self.content_stack.setCurrentWidget(self.polearm_page)

    def show_selected_weapon_search(
        self,
        weapon_kind: str,
        base_code: str = "",
    ) -> None:
        self.current_detail = None
        self.current_result = None
        self.selected_weapon_kind = weapon_kind
        self.query_button.setEnabled(False)
        self.detail_title.setText(f"{weapon_kind} · 精选武器底材")
        selected = selected_weapon_query.BY_KIND[weapon_kind]
        self.detail_meta.setText(
            f"白色武器 · {len(selected)}种精选底材 · 形态/孔数/ED/AR"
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
        self.content_stack.setCurrentWidget(self.selected_weapon_page)

    def show_wand_search(self, base_code: str = "") -> None:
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
        self.content_stack.setCurrentWidget(self.wand_page)

    def show_scepter_search(self) -> None:
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("权杖 · 祝福之锤/天堂之拳")
        self.detail_meta.setText(
            "白色武器 · 仅战争权杖/神圣权杖/使者杖 · 简化技能与孔数查询"
        )
        self.footer_status.setText("白色武器 · 权杖技能底材查询")
        self.scepter_route_combo.setCurrentIndex(0)
        self.scepter_form_combo.setCurrentIndex(0)
        self._refresh_scepter_route()
        self.content_stack.setCurrentWidget(self.scepter_page)

    def show_small_scepter_search(self) -> None:
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("权杖 · 最大3孔")
        self.detail_meta.setText(
            "白色武器 · 大权杖/圣水礼杖/炽天使杖 · 通用底材属性"
        )
        self.footer_status.setText("白色武器 · 最大3孔权杖查询")
        self.small_scepter_base_combo.setCurrentIndex(0)
        self.small_scepter_form_combo.setCurrentIndex(0)
        for checkbox in self.small_scepter_socket_checks:
            checkbox.setChecked(False)
        self.content_stack.setCurrentWidget(self.small_scepter_page)

    def show_dagger_search(self) -> None:
        self.current_detail = None
        self.current_result = None
        self.query_button.setEnabled(False)
        self.detail_title.setText("匕首 · +3深渊技能底材")
        self.detail_meta.setText(
            "白色武器 · 6种最大3孔匕首 · 0/3孔 · 技能与形态筛选"
        )
        self.footer_status.setText("白色武器 · 匕首技能底材查询")
        self.dagger_base_combo.setCurrentIndex(0)
        self.dagger_abyss_edit.setText("3")
        self.dagger_chain_edit.setText("0")
        self.dagger_form_combo.setCurrentIndex(0)
        self.dagger_socket_0_check.setChecked(False)
        self.dagger_socket_3_check.setChecked(False)
        self.content_stack.setCurrentWidget(self.dagger_page)

    def show_claw_search(self, base_code: str = "") -> None:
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
        self.claw_form_combo.setCurrentIndex(0)
        self.claw_socket_0_check.setChecked(False)
        self.claw_socket_3_check.setChecked(False)
        self.claw_progress_label.setText("")
        self.content_stack.setCurrentWidget(self.claw_page)
        self._refresh_claw_query_button()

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
        self.runeword_skill_combo.clear()
        self.runeword_skill_combo.addItem("不限", "不限")
        for skill in skills:
            self.runeword_skill_combo.addItem(skill, skill)
        self.runeword_skill_combo.setEnabled(bool(skills))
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

        self.helmet_runeword_skill_combo.clear()
        self.helmet_runeword_skill_combo.addItem("不限", "不限")
        if selected_type == "barbarian":
            skills = helmet_runeword_query.BARBARIAN_SKILLS
        elif selected_type == "druid":
            skills = helmet_runeword_query.DRUID_SKILLS
        else:
            skills = ()
        for skill in skills:
            self.helmet_runeword_skill_combo.addItem(skill, skill)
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
        self.current_slug = slug
        self.current_mode = "equipment"
        detail = core.item_detail(slug)
        self.current_detail = detail
        self.current_result = None
        self._clear_detail()
        self.content_stack.setCurrentWidget(self.detail_page)
        self.query_button.setEnabled(True)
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
            for row_index, group in enumerate(detail["groups"]):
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
                combo.addItem(
                    f"组 {row_index + 1} · 不限（{option_summary}）",
                    None,
                )
                selected_index = 0
                current_group = ""
                for option in group["options"]:
                    option_name = option.get("name") or option.get("text") or ""
                    display = option.get("display") or option_name
                    if option_name == "任意":
                        continue
                    option_group = option.get("group") or ""
                    if option_group and option_group != current_group:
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
                    combo.addItem(label, {
                        "name": option_name,
                        "minimum": minimum,
                        "maximum": maximum,
                    })
                    if option["default"]:
                        selected_index = combo.count() - 1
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
            state_row = QHBoxLayout()
            state_row.setSpacing(8)
            for state in detail["states"]:
                key = state.get("key") or "状态"
                state_row.addWidget(QLabel(key))
                combo = QComboBox()
                if key == "打孔" and detail.get("socket_locked"):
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
            state_layout.addLayout(state_row)
            self.detail_layout.addWidget(state_box)
            self._refresh_implicit_defense_bounds()

        fetch_box, fetch_layout = self._new_block("stateBlock")
        words = " / ".join(detail["search"]) or "未配置检索词"
        fetch = QLabel(f"检索词：{words}")
        fetch.setObjectName("meta")
        fetch.setWordWrap(True)
        fetch_layout.addWidget(fetch)
        self.detail_layout.addWidget(fetch_box)
        self.detail_layout.addStretch(1)
        self._normalize_line_edits(self.detail_fields)

        for table in self.result_tables.values():
            table.setRowCount(0)
            self.result_tabs.setTabText(
                self.result_tabs.indexOf(table),
                {
                    "matched": "匹配",
                    "outside": "区间外",
                    "unknown": "信息不足",
                    "over": "超范围",
                    "unrecognised": "未识别",
                    "blind": "未鉴定/盲盒",
                    "bundle": "套餐/搭售",
                }[next(key for key, value in self.result_tables.items() if value is table)],
            )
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
        process.finished.connect(
            lambda exit_code, _status: self._verification_finished(exit_code, cookie_file)
        )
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
                low = float(low_text or low_input.property("default_value"))
                high = float(high_text or high_input.property("default_value"))
                if variable.get("implicit"):
                    form_combo = self.state_combos.get("形态")
                    form = (
                        form_combo.currentData()
                        if form_combo is not None
                        else ""
                    )
                    if form == "有型":
                        form = "有形"
                    allowed = (
                        (self.current_detail or {})
                        .get("defense_bounds", {})
                        .get(form or "不限")
                    )
                    if low > high:
                        raise ValueError("防御范围的低值不能大于高值。")
                    if (
                        isinstance(allowed, list)
                        and len(allowed) == 2
                        and (low < allowed[0] or high > allowed[1])
                    ):
                        raise ValueError(
                            "防御范围超出当前形态允许值："
                            f"{allowed[0]}–{allowed[1]}。"
                        )
                ranges[variable["key"]] = (low, high)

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
                ranges[key] = (
                    float(low_text or minimum),
                    float(high_text or maximum),
                )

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

    def start_query(self) -> None:
        if not self.current_slug or (self.worker and self.worker.isRunning()):
            return
        self.current_mode = "equipment"
        try:
            settings = self._collect_settings()
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "输入有误", str(exc))
            return

        self.query_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.progress_label.setText("准备查价…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText(f"{self.current_detail['name']} · 挂单结果")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = QueryWorker(self.current_slug, settings)
        self.worker.progress.connect(self.progress_label.setText)
        self.worker.completed.connect(self._query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_helmet_query(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        try:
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
            form=form,
            base_code=base_code,
            defense=defense,
            enhanced_defense=enhanced_defense,
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "helmet"
        self.current_result = None
        self.helmet_query_button.setEnabled(False)
        self.helmet_cancel_button.setEnabled(True)
        self.helmet_progress_label.setText("准备扫描精华头盔挂单…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText("精华通用头盔 · 挂单结果")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = HelmetQueryWorker(settings)
        self.worker.progress.connect(self.helmet_progress_label.setText)
        self.worker.completed.connect(self._helmet_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_barbarian_helmet_query(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        try:
            enhanced_defense = self._parse_optional_defense(
                self.barbarian_ed_min_edit,
                self.barbarian_ed_max_edit,
                "底材 ED",
            )
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "底材 ED 范围有误", str(exc))
            return
        realm = self.realm_combo.currentData() or {}
        settings = barbarian_helm_query.BarbarianHelmetQuerySettings(
            source=self.source_mode,
            form=self.barbarian_form_combo.currentData() or "不限",
            socket_mode=self.barbarian_socket_combo.currentData() or "不限",
            require_bc=self.barbarian_bc_check.isChecked(),
            require_fi=self.barbarian_fi_check.isChecked(),
            enhanced_defense=enhanced_defense,
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "barbarian_helmet"
        self.current_result = None
        self.barbarian_query_button.setEnabled(False)
        self.barbarian_cancel_button.setEnabled(True)
        self.barbarian_progress_label.setText("准备扫描野蛮人头盔挂单…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText("野蛮人头盔 · 5BO底材挂单")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = BarbarianHelmetQueryWorker(settings)
        self.worker.progress.connect(self.barbarian_progress_label.setText)
        self.worker.completed.connect(self._barbarian_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_druid_helmet_query(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        try:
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
            max_pages=None,
        )
        self.current_mode = "druid_helmet"
        self.current_result = None
        self.druid_query_button.setEnabled(False)
        self.druid_cancel_button.setEnabled(True)
        self.druid_progress_label.setText("准备扫描德鲁伊头盔挂单…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText("德鲁伊头盔 · 候选技能挂单")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = DruidHelmetQueryWorker(settings)
        self.worker.progress.connect(self.druid_progress_label.setText)
        self.worker.completed.connect(self._druid_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_body_armor_query(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        try:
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
        sockets = []
        if self.body_socket_0_check.isChecked():
            sockets.append(0)
        if self.body_socket_4_check.isChecked():
            sockets.append(4)
        if self.body_socket_3_check.isChecked():
            sockets.append(3)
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
            max_pages=None,
        )
        self.current_mode = "mercenary_body_armor"
        self.current_result = None
        self.body_query_button.setEnabled(False)
        self.body_cancel_button.setEnabled(True)
        self.body_progress_label.setText("准备扫描佣兵胸甲挂单…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText("佣兵胸甲 · 无形精华挂单")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = BodyArmorQueryWorker(settings)
        self.worker.progress.connect(self.body_progress_label.setText)
        self.worker.completed.connect(self._body_armor_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_character_body_query(self) -> None:
        if self.worker and self.worker.isRunning():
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
        sockets = []
        if self.character_body_socket_0_check.isChecked():
            sockets.append(0)
        if self.character_body_socket_3_check.isChecked():
            sockets.append(3)
        if self.character_body_socket_4_check.isChecked():
            sockets.append(4)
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
        self.current_result = None
        self.character_body_query_button.setEnabled(False)
        self.character_body_cancel_button.setEnabled(True)
        self.character_body_progress_label.setText("准备扫描角色胸甲挂单…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText("角色胸甲 · 有形挂单")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = CharacterBodyArmorQueryWorker(settings)
        self.worker.progress.connect(self.character_body_progress_label.setText)
        self.worker.completed.connect(self._character_body_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_monarch_shield_query(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        try:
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
        sockets = []
        if self.monarch_socket_0_check.isChecked():
            sockets.append(0)
        if self.monarch_socket_3_check.isChecked():
            sockets.append(3)
        if self.monarch_socket_4_check.isChecked():
            sockets.append(4)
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
            source=self.source_mode,
            form=form,
            sockets=tuple(sockets),
            defense=defense,
            enhanced_defense=enhanced_defense,
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "monarch_shield"
        self.current_result = None
        self.monarch_query_button.setEnabled(False)
        self.monarch_cancel_button.setEnabled(True)
        self.monarch_progress_label.setText("准备扫描统治者大盾挂单…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText("统治者大盾 · 挂单结果")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = MonarchShieldQueryWorker(settings)
        self.worker.progress.connect(self.monarch_progress_label.setText)
        self.worker.completed.connect(self._monarch_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_paladin_shield_query(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        try:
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
        sockets = []
        if self.paladin_socket_0_check.isChecked():
            sockets.append(0)
        if self.paladin_socket_3_check.isChecked():
            sockets.append(3)
        if self.paladin_socket_4_check.isChecked():
            sockets.append(4)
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
            max_pages=None,
        )
        self.current_mode = "paladin_shield"
        self.current_result = None
        self.paladin_query_button.setEnabled(False)
        self.paladin_cancel_button.setEnabled(True)
        self.paladin_progress_label.setText("准备扫描精华圣骑士盾挂单…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText("圣骑士盾 · 精华挂单")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = PaladinShieldQueryWorker(settings)
        self.worker.progress.connect(self.paladin_progress_label.setText)
        self.worker.completed.connect(self._paladin_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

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
        if self.worker and self.worker.isRunning():
            return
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
        )
        self.current_mode = family
        self.current_result = None
        button.setEnabled(False)
        cancel_button.setEnabled(True)
        progress_label.setText("准备扫描职业专属副手挂单…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText(heading)
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = ClassOffhandQueryWorker(settings)
        self.worker.progress.connect(progress_label.setText)
        self.worker.completed.connect(self._class_offhand_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_bow_query(self) -> None:
        if self.worker and self.worker.isRunning():
            return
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
        sockets = tuple(
            value
            for value, checkbox in enumerate(self.bow_socket_checks)
            if checkbox.isChecked()
        )
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        realm = self.realm_combo.currentData() or {}
        settings = bow_query.BowQuerySettings(
            source=self.source_mode,
            base_code=self.bow_base_combo.currentData() or "",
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
        self.current_result = None
        self.bow_query_button.setEnabled(False)
        self.bow_cancel_button.setEnabled(True)
        self.bow_progress_label.setText("准备扫描精华弓挂单…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText("精华弓 · 挂单结果")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = BowQueryWorker(settings)
        self.worker.progress.connect(self.bow_progress_label.setText)
        self.worker.completed.connect(self._bow_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_polearm_query(self) -> None:
        if self.worker and self.worker.isRunning():
            return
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
        sockets = tuple(
            value
            for value, checkbox in enumerate(self.polearm_socket_checks)
            if checkbox.isChecked()
        )
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        realm = self.realm_combo.currentData() or {}
        settings = polearm_query.PolearmQuerySettings(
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
        self.current_result = None
        self.polearm_query_button.setEnabled(False)
        self.polearm_cancel_button.setEnabled(True)
        self.polearm_progress_label.setText("准备扫描长柄武器挂单…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText("长柄武器 · 挂单结果")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = PolearmQueryWorker(settings)
        self.worker.progress.connect(self.polearm_progress_label.setText)
        self.worker.completed.connect(self._polearm_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_selected_weapon_query(self) -> None:
        if self.worker and self.worker.isRunning():
            return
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
        sockets = tuple(
            value
            for value, checkbox in enumerate(self.selected_socket_checks)
            if checkbox.isChecked()
        )
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        realm = self.realm_combo.currentData() or {}
        settings = selected_weapon_query.SelectedWeaponQuerySettings(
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
        self.current_result = None
        self.selected_query_button.setEnabled(False)
        self.selected_cancel_button.setEnabled(True)
        self.selected_progress_label.setText("准备扫描精选武器挂单…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText(
            f"{self.selected_weapon_kind} · 精选武器挂单"
        )
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = SelectedWeaponQueryWorker(settings)
        self.worker.progress.connect(self.selected_progress_label.setText)
        self.worker.completed.connect(self._selected_weapon_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_wand_query(self) -> None:
        if self.worker and self.worker.isRunning():
            return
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
        sockets = []
        if self.wand_socket_0_check.isChecked():
            sockets.append(0)
        if self.wand_socket_2_check.isChecked():
            sockets.append(2)
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        realm = self.realm_combo.currentData() or {}
        settings = wand_query.WandQuerySettings(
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
        self.current_result = None
        self.wand_query_button.setEnabled(False)
        self.wand_cancel_button.setEnabled(True)
        self.wand_progress_label.setText("准备扫描手杖挂单…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText("手杖 · 核心技能挂单")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = WandQueryWorker(settings)
        self.worker.progress.connect(self.wand_progress_label.setText)
        self.worker.completed.connect(self._wand_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_scepter_query(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        route = self.scepter_route_combo.currentData() or "祝福之锤"
        try:
            skill_1 = int(self.scepter_skill_1_edit.text() or "0")
            skill_2 = int(self.scepter_skill_2_edit.text() or "0")
        except ValueError:
            QMessageBox.warning(
                self,
                "技能等级有误",
                "技能等级必须是0–3的整数。",
            )
            return
        if skill_1 < 1:
            QMessageBox.warning(
                self,
                "核心技能等级有误",
                "核心技能等级至少为+1。",
            )
            return
        sockets = []
        if self.scepter_socket_0_check.isChecked():
            sockets.append(0)
        if self.scepter_socket_4_check.isChecked():
            sockets.append(4)
        if self.scepter_socket_5_check.isVisible() and self.scepter_socket_5_check.isChecked():
            sockets.append(5)
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        realm = self.realm_combo.currentData() or {}
        settings = scepter_query.ScepterQuerySettings(
            source=self.source_mode,
            base_code=self.scepter_base_combo.currentData() or "",
            route=route,
            blessing_hammer=skill_1 if route == "祝福之锤" else 3,
            focus=skill_2 if route == "祝福之锤" else 0,
            fist_of_heavens=skill_1 if route == "天堂之拳" else 3,
            holy_bolt=skill_2 if route == "天堂之拳" else 0,
            sockets=tuple(sockets),
            form=self.scepter_form_combo.currentData() or "不限",
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "scepter_skill"
        self.current_result = None
        self.scepter_query_button.setEnabled(False)
        self.scepter_cancel_button.setEnabled(True)
        self.scepter_progress_label.setText("准备扫描权杖挂单…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText(f"权杖 · {route}挂单")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = ScepterQueryWorker(settings)
        self.worker.progress.connect(self.scepter_progress_label.setText)
        self.worker.completed.connect(self._scepter_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_small_scepter_query(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        try:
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
        sockets = tuple(
            value
            for value, checkbox in enumerate(self.small_scepter_socket_checks)
            if checkbox.isChecked()
        )
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        realm = self.realm_combo.currentData() or {}
        settings = small_scepter_query.SmallScepterQuerySettings(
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
        self.current_result = None
        self.small_scepter_query_button.setEnabled(False)
        self.small_scepter_cancel_button.setEnabled(True)
        self.small_scepter_progress_label.setText("准备扫描3孔权杖…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText("权杖 · 最大3孔挂单")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = SmallScepterQueryWorker(settings)
        self.worker.progress.connect(
            self.small_scepter_progress_label.setText
        )
        self.worker.completed.connect(self._small_scepter_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_dagger_query(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        try:
            abyss_level = int(self.dagger_abyss_edit.text() or "0")
            chain_level = int(self.dagger_chain_edit.text() or "0")
        except ValueError:
            QMessageBox.warning(
                self,
                "技能等级有误",
                "深渊等级必须是0–3的整数。",
            )
            return
        if abyss_level < 1:
            QMessageBox.warning(
                self,
                "核心技能等级有误",
                "深渊等级至少为+1。",
            )
            return
        sockets = []
        if self.dagger_socket_0_check.isChecked():
            sockets.append(0)
        if self.dagger_socket_3_check.isChecked():
            sockets.append(3)
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        realm = self.realm_combo.currentData() or {}
        settings = dagger_query.DaggerQuerySettings(
            source=self.source_mode,
            base_code=self.dagger_base_combo.currentData() or "",
            abyss_level=abyss_level,
            miasma_chains_level=chain_level,
            sockets=tuple(sockets),
            form=self.dagger_form_combo.currentData() or "不限",
            season=realm.get("season", ""),
            mode=realm.get("mode", ""),
            version=realm.get("version", ""),
            cookie_header=self.cookie_header(),
            max_pages=None,
        )
        self.current_mode = "dagger_skill"
        self.current_result = None
        self.dagger_query_button.setEnabled(False)
        self.dagger_cancel_button.setEnabled(True)
        self.dagger_progress_label.setText("准备扫描匕首挂单…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText("匕首 · +3深渊挂单")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = DaggerQueryWorker(settings)
        self.worker.progress.connect(self.dagger_progress_label.setText)
        self.worker.completed.connect(self._dagger_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_claw_query(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        try:
            conditions = self.claw_skill_editor.conditions()
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "技能条件有误", str(exc))
            return
        if not conditions:
            QMessageBox.warning(
                self,
                "未选择技能",
                "至少选择1条技能词条。",
            )
            return
        sockets = []
        if self.claw_socket_0_check.isChecked():
            sockets.append(0)
        if self.claw_socket_3_check.isChecked():
            sockets.append(3)
        if not sockets:
            QMessageBox.warning(self, "孔数未选择", "至少选择一个孔数。")
            return
        realm = self.realm_combo.currentData() or {}
        settings = claw_query.ClawQuerySettings(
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
        self.current_result = None
        self.claw_query_button.setEnabled(False)
        self.claw_cancel_button.setEnabled(True)
        self.claw_progress_label.setText("准备扫描爪子挂单…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText("爪子 · 自定义技能挂单")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = ClawQueryWorker(settings)
        self.worker.progress.connect(self.claw_progress_label.setText)
        self.worker.completed.connect(self._claw_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_set_query(self) -> None:
        if self.worker and self.worker.isRunning():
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
        self.current_result = None
        self.set_query_button.setEnabled(False)
        self.set_cancel_button.setEnabled(True)
        self.set_progress_label.setText("准备扫描套装挂单…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText(f"{item['name']} · 挂单结果")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = SetQueryWorker(settings)
        self.worker.progress.connect(self.set_progress_label.setText)
        self.worker.completed.connect(self._set_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_shield_runeword_query(self) -> None:
        if self.worker and self.worker.isRunning():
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
        self.current_result = None
        self.runeword_query_button.setEnabled(False)
        self.runeword_cancel_button.setEnabled(True)
        self.runeword_progress_label.setText("准备扫描盾牌符文之语…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText(f"{runeword['name']}盾 · 挂单结果")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = ShieldRunewordQueryWorker(settings)
        self.worker.progress.connect(self.runeword_progress_label.setText)
        self.worker.completed.connect(self._shield_runeword_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_helmet_runeword_query(self) -> None:
        if self.worker and self.worker.isRunning():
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
        self.current_result = None
        self.helmet_runeword_query_button.setEnabled(False)
        self.helmet_runeword_cancel_button.setEnabled(True)
        self.helmet_runeword_progress_label.setText("准备扫描头盔符文之语…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText(f"{runeword['name']}头 · 挂单结果")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = HelmetRunewordQueryWorker(settings)
        self.worker.progress.connect(
            self.helmet_runeword_progress_label.setText
        )
        self.worker.completed.connect(
            self._helmet_runeword_query_finished
        )
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_body_armor_runeword_query(self) -> None:
        if self.worker and self.worker.isRunning():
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
        self.current_result = None
        self.body_runeword_query_button.setEnabled(False)
        self.body_runeword_cancel_button.setEnabled(True)
        self.body_runeword_progress_label.setText(
            "准备扫描胸甲符文之语…"
        )
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText(
            f"{runeword['name']}胸甲 · 挂单结果"
        )
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = BodyArmorRunewordQueryWorker(settings)
        self.worker.progress.connect(
            self.body_runeword_progress_label.setText
        )
        self.worker.completed.connect(
            self._body_runeword_query_finished
        )
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_weapon_runeword_query(self) -> None:
        if self.worker and self.worker.isRunning():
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
        self.current_result = None
        self.weapon_runeword_query_button.setEnabled(False)
        self.weapon_runeword_cancel_button.setEnabled(True)
        self.weapon_runeword_progress_label.setText(
            "准备扫描武器符文之语…"
        )
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText(
            f"{runeword['name']}武器 · 挂单结果"
        )
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = WeaponRunewordQueryWorker(settings)
        self.worker.progress.connect(
            self.weapon_runeword_progress_label.setText
        )
        self.worker.completed.connect(
            self._weapon_runeword_query_finished
        )
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_currency_query(self) -> None:
        if self.worker and self.worker.isRunning():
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
        self.current_result = None
        self.currency_query_button.setEnabled(False)
        self.currency_cancel_button.setEnabled(True)
        self.currency_progress_label.setText("准备扫描通货挂单…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText(f"{item['label']} · 挂单结果")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = CurrencyQueryWorker(settings)
        self.worker.progress.connect(
            self.currency_progress_label.setText
        )
        self.worker.completed.connect(self._currency_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_grand_charm_query(self) -> None:
        if self.worker and self.worker.isRunning():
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
        self.current_result = None
        self.grand_charm_query_button.setEnabled(False)
        self.grand_charm_cancel_button.setEnabled(True)
        self.grand_charm_progress_label.setText(
            "准备扫描蓝色超大护身符…"
        )
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText("蓝色超大护身符 · 挂单结果")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = GrandCharmQueryWorker(settings)
        self.worker.progress.connect(
            self.grand_charm_progress_label.setText
        )
        self.worker.completed.connect(
            self._grand_charm_query_finished
        )
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_small_charm_query(self) -> None:
        if self.worker and self.worker.isRunning():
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
        self.current_result = None
        self.small_charm_query_button.setEnabled(False)
        self.small_charm_cancel_button.setEnabled(True)
        self.small_charm_progress_label.setText(
            "准备扫描蓝色小型护身符…"
        )
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText("蓝色小型护身符 · 挂单结果")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = SmallCharmQueryWorker(settings)
        self.worker.progress.connect(
            self.small_charm_progress_label.setText
        )
        self.worker.completed.connect(
            self._small_charm_query_finished
        )
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_blue_jewel_query(self) -> None:
        if self.worker and self.worker.isRunning():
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
        self.current_result = None
        self.blue_jewel_query_button.setEnabled(False)
        self.blue_jewel_cancel_button.setEnabled(True)
        self.blue_jewel_progress_label.setText(
            "准备扫描蓝色魔法珠宝…"
        )
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText("蓝色魔法珠宝 · 挂单结果")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = BlueJewelQueryWorker(settings)
        self.worker.progress.connect(
            self.blue_jewel_progress_label.setText
        )
        self.worker.completed.connect(
            self._blue_jewel_query_finished
        )
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_rare_jewel_query(self) -> None:
        if self.worker and self.worker.isRunning():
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
        self.current_result = None
        self.rare_jewel_query_button.setEnabled(False)
        self.rare_jewel_cancel_button.setEnabled(True)
        self.rare_jewel_progress_label.setText(
            "准备扫描黄色亮金珠宝…"
        )
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText("黄色亮金珠宝 · 挂单结果")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = RareJewelQueryWorker(settings)
        self.worker.progress.connect(
            self.rare_jewel_progress_label.setText
        )
        self.worker.completed.connect(
            self._rare_jewel_query_finished
        )
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_blue_accessory_query(self) -> None:
        if self.worker and self.worker.isRunning():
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
        self.current_result = None
        self.blue_accessory_query_button.setEnabled(False)
        self.blue_accessory_cancel_button.setEnabled(True)
        self.blue_accessory_progress_label.setText(
            f"准备扫描{title}…"
        )
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText(f"{title} · 挂单结果")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = BlueAccessoryQueryWorker(settings)
        self.worker.progress.connect(
            self.blue_accessory_progress_label.setText
        )
        self.worker.completed.connect(
            self._blue_accessory_query_finished
        )
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_blue_armor_query(self) -> None:
        if self.worker and self.worker.isRunning():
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
        self.current_result = None
        self.blue_armor_query_button.setEnabled(False)
        self.blue_armor_cancel_button.setEnabled(True)
        self.blue_armor_progress_label.setText(f"准备扫描{title}…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText(f"{title} · 挂单结果")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = BlueArmorQueryWorker(settings)
        self.worker.progress.connect(
            self.blue_armor_progress_label.setText
        )
        self.worker.completed.connect(self._blue_armor_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_blue_helmet_query(self) -> None:
        if self.worker and self.worker.isRunning():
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
        self.current_result = None
        self.blue_helmet_query_button.setEnabled(False)
        self.blue_helmet_cancel_button.setEnabled(True)
        self.blue_helmet_progress_label.setText(f"准备扫描{title}…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText(f"{title} · 挂单结果")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = BlueHelmetQueryWorker(settings)
        self.worker.progress.connect(
            self.blue_helmet_progress_label.setText
        )
        self.worker.completed.connect(self._blue_helmet_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_blue_weapon_query(self) -> None:
        if self.worker and self.worker.isRunning():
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
        self.current_mode = "blue_weapon"
        self.current_result = None
        self.blue_weapon_query_button.setEnabled(False)
        self.blue_weapon_cancel_button.setEnabled(True)
        self.blue_weapon_progress_label.setText("准备扫描蓝色武器…")
        self.content_stack.setCurrentWidget(self.result_page)
        self.result_heading.setText(f"蓝色魔法武器 · {settings.category} · 挂单结果")
        self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values():
            table.setRowCount(0)
        self.worker = BlueWeaponQueryWorker(settings)
        self.worker.progress.connect(self.blue_weapon_progress_label.setText)
        self.worker.completed.connect(self._blue_weapon_query_finished)
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        self.worker.start()

    def start_yellow_accessory_query(self) -> None:
        if self.worker and self.worker.isRunning(): return
        try:
            conditions=[]
            for key,w in self.yellow_accessory_condition_widgets.items():
                affix=w[3]; low=int(w[1].text().strip() or affix["minimum"]); high=int(w[2].text().strip() or affix["maximum"])
                if low>high: raise ValueError(f"{affix['label']}低值不能大于高值。")
                if self.current_crafted_mode:conditions.append(crafted_query.CraftedCondition(key,low,high))
                else:conditions.append(yellow_accessory_query.YellowAccessoryCondition(key,low,high))
        except (TypeError,ValueError) as exc:
            QMessageBox.warning(self,"词条范围有误",str(exc)); return
        realm=self.realm_combo.currentData() or {}
        if self.current_crafted_mode:
            settings=crafted_query.CraftedSettings(slot=self.current_yellow_accessory_slot,recipe=self.yellow_accessory_recipe_combo.currentData() or "",weapon_category=self.current_yellow_weapon_category,base_code=self.yellow_accessory_base_combo.currentData() or "",form=self.yellow_accessory_form_combo.currentData() or "",sockets=self.yellow_accessory_socket_combo.currentData(),source=self.source_mode,conditions=tuple(conditions),season=realm.get("season",""),mode=realm.get("mode",""),version=realm.get("version",""),cookie_header=self.cookie_header())
            title=crafted_query.LABELS[settings.slot]
        else:
            settings=yellow_accessory_query.YellowAccessorySettings(slot=self.current_yellow_accessory_slot,weapon_category=self.current_yellow_weapon_category,base_code=self.yellow_accessory_base_combo.currentData() or "",form=self.yellow_accessory_form_combo.currentData() or "",sockets=self.yellow_accessory_socket_combo.currentData(),source=self.source_mode,conditions=tuple(conditions),season=realm.get("season",""),mode=realm.get("mode",""),version=realm.get("version",""),cookie_header=self.cookie_header())
            title=yellow_accessory_query.LABELS[settings.slot]
        self.current_mode="crafted" if self.current_crafted_mode else "yellow_accessory"; self.current_result=None
        self._yellow_background_pending=False; self._yellow_partial_result=None
        self.yellow_accessory_query_button.setEnabled(False); self.yellow_accessory_cancel_button.setEnabled(True); self.yellow_accessory_progress_label.setText(f"准备扫描{title}…")
        self.content_stack.setCurrentWidget(self.result_page); self.result_heading.setText(f"{title} · 挂单结果"); self.result_meta.setText("正在抓取并整理挂单，请稍候…")
        for table in self.result_tables.values(): table.setRowCount(0)
        self.worker = (
            CraftedQueryWorker(settings)
            if self.current_crafted_mode
            else YellowAccessoryQueryWorker(settings)
        )
        self.worker.progress.connect(self.yellow_accessory_progress_label.setText)
        self.worker.completed.connect(
            self._crafted_query_finished
            if self.current_crafted_mode
            else self._yellow_accessory_query_finished
        )
        self.worker.failed.connect(self._query_failed)
        self.worker.finished.connect(self._worker_stopped)
        if not self.current_crafted_mode:
            self.worker.partial.connect(self._yellow_accessory_query_partial)
            self.worker.notice.connect(self._yellow_accessory_fetch_notice)
        self.worker.start()

    def cancel_query(self) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.requestInterruption()
            self.progress_label.setText("正在取消…")
            self.helmet_progress_label.setText("正在取消…")
            self.barbarian_progress_label.setText("正在取消…")
            self.druid_progress_label.setText("正在取消…")
            self.body_progress_label.setText("正在取消…")
            self.character_body_progress_label.setText("正在取消…")
            self.monarch_progress_label.setText("正在取消…")
            self.paladin_progress_label.setText("正在取消…")
            self.warlock_progress_label.setText("正在取消…")
            self.necro_progress_label.setText("正在取消…")
            self.bow_progress_label.setText("正在取消…")
            self.polearm_progress_label.setText("正在取消…")
            self.selected_progress_label.setText("正在取消…")
            self.wand_progress_label.setText("正在取消…")
            self.scepter_progress_label.setText("正在取消…")
            self.small_scepter_progress_label.setText("正在取消…")
            self.dagger_progress_label.setText("正在取消…")
            self.claw_progress_label.setText("正在取消…")
            self.set_progress_label.setText("正在取消…")
            self.runeword_progress_label.setText("正在取消…")
            self.helmet_runeword_progress_label.setText("正在取消…")
            self.body_runeword_progress_label.setText("正在取消…")
            self.weapon_runeword_progress_label.setText("正在取消…")
            self.currency_progress_label.setText("正在取消…")
            self.grand_charm_progress_label.setText("正在取消…")
            self.small_charm_progress_label.setText("正在取消…")
            self.blue_jewel_progress_label.setText("正在取消…")
            self.rare_jewel_progress_label.setText("正在取消…")
            self.blue_accessory_progress_label.setText("正在取消…")
            self.blue_armor_progress_label.setText("正在取消…")
            self.blue_helmet_progress_label.setText("正在取消…")
            self.blue_weapon_progress_label.setText("正在取消…")
            self.yellow_accessory_progress_label.setText("正在取消…")

    def _worker_stopped(self) -> None:
        self.query_button.setEnabled(True)
        self.cancel_button.setEnabled(False)
        self.helmet_query_button.setEnabled(True)
        self.helmet_cancel_button.setEnabled(False)
        self.barbarian_query_button.setEnabled(True)
        self.barbarian_cancel_button.setEnabled(False)
        self.druid_query_button.setEnabled(True)
        self.druid_cancel_button.setEnabled(False)
        self.body_query_button.setEnabled(True)
        self.body_cancel_button.setEnabled(False)
        self.character_body_query_button.setEnabled(True)
        self.character_body_cancel_button.setEnabled(False)
        self.monarch_query_button.setEnabled(True)
        self.monarch_cancel_button.setEnabled(False)
        self.paladin_query_button.setEnabled(True)
        self.paladin_cancel_button.setEnabled(False)
        self.warlock_query_button.setEnabled(True)
        self.warlock_cancel_button.setEnabled(False)
        self.necro_query_button.setEnabled(True)
        self.necro_cancel_button.setEnabled(False)
        self.bow_query_button.setEnabled(True)
        self.bow_cancel_button.setEnabled(False)
        self.polearm_query_button.setEnabled(True)
        self.polearm_cancel_button.setEnabled(False)
        self.selected_query_button.setEnabled(True)
        self.selected_cancel_button.setEnabled(False)
        self.wand_query_button.setEnabled(True)
        self.wand_cancel_button.setEnabled(False)
        self.scepter_query_button.setEnabled(True)
        self.scepter_cancel_button.setEnabled(False)
        self.small_scepter_query_button.setEnabled(True)
        self.small_scepter_cancel_button.setEnabled(False)
        self.dagger_query_button.setEnabled(True)
        self.dagger_cancel_button.setEnabled(False)
        self.claw_cancel_button.setEnabled(False)
        self._refresh_claw_query_button()
        self.set_query_button.setEnabled(True)
        self.set_cancel_button.setEnabled(False)
        self.runeword_query_button.setEnabled(True)
        self.runeword_cancel_button.setEnabled(False)
        self.helmet_runeword_query_button.setEnabled(True)
        self.helmet_runeword_cancel_button.setEnabled(False)
        self.body_runeword_query_button.setEnabled(True)
        self.body_runeword_cancel_button.setEnabled(False)
        self.weapon_runeword_query_button.setEnabled(True)
        self.weapon_runeword_cancel_button.setEnabled(False)
        self.currency_query_button.setEnabled(True)
        self.currency_cancel_button.setEnabled(False)
        self.grand_charm_query_button.setEnabled(True)
        self.grand_charm_cancel_button.setEnabled(False)
        self.small_charm_query_button.setEnabled(True)
        self.small_charm_cancel_button.setEnabled(False)
        self.blue_jewel_query_button.setEnabled(True)
        self.blue_jewel_cancel_button.setEnabled(False)
        self.rare_jewel_query_button.setEnabled(True)
        self.rare_jewel_cancel_button.setEnabled(False)
        self.blue_accessory_query_button.setEnabled(True)
        self.blue_accessory_cancel_button.setEnabled(False)
        self.blue_armor_query_button.setEnabled(True)
        self.blue_armor_cancel_button.setEnabled(False)
        self.blue_helmet_query_button.setEnabled(True)
        self.blue_helmet_cancel_button.setEnabled(False)
        self.blue_weapon_query_button.setEnabled(True)
        self.blue_weapon_cancel_button.setEnabled(False)
        self.yellow_accessory_query_button.setEnabled(True)
        self.yellow_accessory_cancel_button.setEnabled(False)

    def _query_failed(self, details: str) -> None:
        self.progress_label.setText("查价失败")
        self.result_meta.setText("查价失败")
        short = details.strip().splitlines()[-1] if details.strip() else "未知错误"
        log_path = _append_runtime_log("query-error.log", details)
        QMessageBox.critical(
            self,
            "查价失败",
            f"{short}\n\n详细信息已写入：\n{log_path}",
        )
        print(details)

    def _query_finished(self, slug: str, result: dict) -> None:
        if slug != self.current_slug:
            return
        self.current_result = result
        if result.get("fetch_errors"):
            self.progress_label.setText("联机抓取受限")
        else:
            self.progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _helmet_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.helmet_progress_label.setText("联机抓取受限")
        else:
            self.helmet_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _barbarian_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.barbarian_progress_label.setText("联机抓取受限")
        else:
            self.barbarian_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _druid_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.druid_progress_label.setText("联机抓取受限")
        else:
            self.druid_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _body_armor_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.body_progress_label.setText("联机抓取受限")
        else:
            self.body_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _character_body_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.character_body_progress_label.setText("联机抓取受限")
        else:
            self.character_body_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _monarch_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.monarch_progress_label.setText("联机抓取受限")
        else:
            self.monarch_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _paladin_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.paladin_progress_label.setText("联机抓取受限")
        else:
            self.paladin_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _class_offhand_query_finished(self, result: dict) -> None:
        self.current_result = result
        label = (
            self.warlock_progress_label
            if result.get("name", "").startswith("术士书")
            else self.necro_progress_label
        )
        if result.get("fetch_errors"):
            label.setText("联机抓取受限")
        else:
            label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _bow_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.bow_progress_label.setText("联机抓取受限")
        else:
            self.bow_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _polearm_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.polearm_progress_label.setText("联机抓取受限")
        else:
            self.polearm_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _selected_weapon_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.selected_progress_label.setText("联机抓取受限")
        else:
            self.selected_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _wand_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.wand_progress_label.setText("联机抓取受限")
        else:
            self.wand_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _scepter_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.scepter_progress_label.setText("联机抓取受限")
        else:
            self.scepter_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _small_scepter_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.small_scepter_progress_label.setText("联机抓取受限")
        else:
            self.small_scepter_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _dagger_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.dagger_progress_label.setText("联机抓取受限")
        else:
            self.dagger_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _claw_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.claw_progress_label.setText("联机抓取受限")
        else:
            self.claw_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _set_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.set_progress_label.setText("联机抓取受限")
        else:
            self.set_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _shield_runeword_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.runeword_progress_label.setText("联机抓取受限")
        else:
            self.runeword_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _helmet_runeword_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.helmet_runeword_progress_label.setText("联机抓取受限")
        else:
            self.helmet_runeword_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _body_runeword_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.body_runeword_progress_label.setText("联机抓取受限")
        else:
            self.body_runeword_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _weapon_runeword_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.weapon_runeword_progress_label.setText("联机抓取受限")
        else:
            self.weapon_runeword_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _currency_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.currency_progress_label.setText("联机抓取受限")
        else:
            self.currency_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _grand_charm_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.grand_charm_progress_label.setText("联机抓取受限")
        else:
            self.grand_charm_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _small_charm_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.small_charm_progress_label.setText("联机抓取受限")
        else:
            self.small_charm_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _blue_jewel_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.blue_jewel_progress_label.setText("联机抓取受限")
        else:
            self.blue_jewel_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _rare_jewel_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.rare_jewel_progress_label.setText("联机抓取受限")
        else:
            self.rare_jewel_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _blue_accessory_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.blue_accessory_progress_label.setText("联机抓取受限")
        else:
            self.blue_accessory_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _blue_armor_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.blue_armor_progress_label.setText("联机抓取受限")
        else:
            self.blue_armor_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _blue_helmet_query_finished(self, result: dict) -> None:
        self.current_result = result
        if result.get("fetch_errors"):
            self.blue_helmet_progress_label.setText("联机抓取受限")
        else:
            self.blue_helmet_progress_label.setText(
                f"候选 {result['pool_size']} 条"
                + (" · 已取消" if result.get("cancelled") else "")
            )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

    def _blue_weapon_query_finished(self, result: dict) -> None:
        self.current_result = result
        self.blue_weapon_progress_label.setText(
            "联机抓取受限" if result.get("fetch_errors")
            else f"候选 {result['pool_size']} 条"
        )
        self._render_result(result)
        if result.get("verification_required"):
            QTimer.singleShot(0, self.open_verification_dialog)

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
            QTimer.singleShot(0, self.open_verification_dialog)

    def _crafted_query_finished(self, result: dict) -> None:
        self.current_result=result
        self.yellow_accessory_progress_label.setText("联机抓取受限" if result.get("fetch_errors") else f"候选 {result['pool_size']} 条")
        self._render_result(result)
        if result.get("verification_required"):QTimer.singleShot(0,self.open_verification_dialog)

    # ------------------------------------------------------------------ result

    def _render_row(self, table: QTableWidget, row: dict) -> None:
        values = row.get("values") or {}
        mutex = " / ".join(row.get("mutex") or [])
        comparison = row.get("comparison") or {}
        derived_bits = []
        for key, value in (row.get("derived") or {}).items():
            if not value or key in {"珠减抗", "珠加伤"}:
                continue
            if key in {"形态", "打孔", "镶嵌", "镶嵌物"}:
                derived_bits.append(str(value))
            else:
                derived_bits.append(f"{key}={value}")
        derived = " / ".join(derived_bits)
        bits = []
        if row.get("module") in {"yellow_accessory","crafted"}:
            module=crafted_query if row.get("module")=="crafted" else yellow_accessory_query
            bits.append(module.LABELS[row.get("slot") or "ring"])
            if row.get("base"): bits.append(f"底材：{row['base']}（{row.get('base_grade') or '未知'}）")
            if row.get("form") and row.get("slot") not in {"ring","amulet"}: bits.append(f"形态：{row['form']}")
            if row.get("sockets") is not None:
                text=f"孔数：{row['sockets']}"
                if row.get("task_sockets") is not None:text+=f"（任务可赌{row['task_sockets']}孔）"
                bits.append(text)
            values=row.get("values") or {}
            if values:
                labels={r["key"]:r["label"] for r in yellow_accessory_query.AFFIXES}
                if row.get("module") == "crafted":
                    labels.update({r["key"]:r["label"] for r in crafted_query.EXTRA_AFFIXES})
                bits.append("词条：" + " / ".join(f"{labels.get(k,k)}={v}" for k,v in values.items()))
            for k,v in (row.get("skills") or {}).items():
                if k in blue_accessory_query.SKILL_BY_KEY: bits.append(f"技能树：{blue_accessory_query.SKILL_BY_KEY[k]['label']} +{v}")
            for k,v in (row.get("classes") or {}).items():
                if k in blue_accessory_query.CLASS_BY_KEY: bits.append(f"职业全技能：{blue_accessory_query.CLASS_BY_KEY[k]['label']} +{v}")
            for k,v in (row.get("staff") or {}).items():
                bits.append(f"底材技能：{k.upper()} +{v}")
        elif row.get("module") == "blue_weapon":
            bits.append(f"蓝色魔法武器 · {row.get('category') or ''}")
            if row.get("base"):
                bits.append(f"底材：{row['base']}（{row.get('base_grade') or '未知'}）")
            if row.get("sockets") is not None:
                text = f"孔数：{row['sockets']}"
                if row.get("task_sockets") is not None:
                    text += f"（任务可赌{row['task_sockets']}孔）"
                bits.append(text)
            values = row.get("values") or {}
            if values:
                labels = {item["key"]: item["label"] for item in blue_weapon_query.AFFIXES}
                bits.append("词条：" + " / ".join(f"{labels.get(k, k)}={v}" for k, v in values.items()))
            for key, value in (row.get("skills") or {}).items():
                if key in blue_accessory_query.SKILL_BY_KEY:
                    bits.append(f"技能树：{blue_accessory_query.SKILL_BY_KEY[key]['label']} +{value}")
            for key, value in (row.get("classes") or {}).items():
                if key in blue_accessory_query.CLASS_BY_KEY:
                    bits.append(f"职业全技能：{blue_accessory_query.CLASS_BY_KEY[key]['label']} +{value}")
            for key, value in (row.get("staff") or {}).items():
                try:
                    label = blue_weapon_query.affix_definition(key)["label"]
                except ValueError:
                    label = key.upper()
                bits.append(f"底材技能：{label} +{value}")
        elif row.get("module") == "blue_helmet":
            bits.append(
                blue_helmet_query.family_label(
                    row.get("family") or "circlet"
                )
            )
            if row.get("base"):
                bits.append(
                    f"底材：{row['base']}（{row.get('base_grade') or '未知'}）"
                )
            if row.get("sockets") is not None:
                socket_text = f"孔数：{row['sockets']}"
                if row.get("task_sockets") is not None:
                    socket_text += (
                        f"（任务可赌{row['task_sockets']}孔）"
                    )
                bits.append(socket_text)
            values = row.get("values") or {}
            if values:
                labels = {
                    item["key"]: item["label"]
                    for item in blue_helmet_query.AFFIXES
                }
                bits.append("词条：" + " / ".join(
                    f"{labels.get(key, key)}={value}"
                    for key, value in values.items()
                ))
            for key, value in (row.get("skills") or {}).items():
                skill = blue_accessory_query.SKILL_BY_KEY[key]
                bits.append(
                    f"技能树：{skill['label']}"
                    + (f" +{value}" if value is not None else "")
                )
            for key, value in (row.get("classes") or {}).items():
                skill = blue_accessory_query.CLASS_BY_KEY[key]
                bits.append(
                    f"职业全技能：{skill['label']}"
                    + (f" +{value}" if value is not None else "")
                )
            for key, value in (row.get("staff") or {}).items():
                try:
                    definition = blue_helmet_query.affix_definition(
                        key, row.get("family") or "barbarian"
                    )
                    label = definition["label"]
                except ValueError:
                    label = key
                bits.append(f"底材技能：{label} +{value}")
        elif row.get("module") == "blue_armor":
            bits.append(
                blue_armor_query.family_label(
                    row.get("family") or "body"
                )
            )
            if row.get("base"):
                bits.append(
                    f"底材：{row['base']}（{row.get('base_grade') or '未知'}）"
                )
            if row.get("sockets") is not None:
                bits.append(f"孔数：{row['sockets']}")
            if row.get("defense") is not None:
                bits.append(f"防御：{row['defense']}")
            values = row.get("values") or {}
            if values:
                labels = {
                    item["key"]: item["label"]
                    for item in blue_armor_query.AFFIXES
                }
                bits.append("词条：" + " / ".join(
                    f"{labels.get(key, key)}={value}"
                    for key, value in values.items()
                ))
        elif row.get("module") == "blue_accessory":
            bits.append(
                blue_accessory_query.slot_label(row.get("slot") or "ring")
            )
            values = row.get("values") or {}
            if values:
                labels = {
                    item["key"]: item["label"]
                    for item in blue_accessory_query.AFFIXES
                }
                bits.append("词条：" + " / ".join(
                    f"{labels.get(key, key)}={value}"
                    for key, value in values.items()
                ))
            for key, value in (row.get("skills") or {}).items():
                skill = blue_accessory_query.SKILL_BY_KEY[key]
                bits.append(
                    f"技能树：{skill['label']}"
                    + (f" +{value}" if value is not None else "")
                )
            for key, value in (row.get("classes") or {}).items():
                skill = blue_accessory_query.CLASS_BY_KEY[key]
                bits.append(
                    f"职业全技能：{skill['label']}"
                    + (f" +{value}" if value is not None else "")
                )
            if not bits[1:]:
                bits.append("词条：未识别")
        elif row.get("module") == "blue_jewel":
            bits.append("蓝色魔法珠宝")
            values = row.get("values") or {}
            if values:
                labels = {
                    item["key"]: item["label"]
                    for item in (
                        *blue_jewel_query.AFFIXES,
                        *blue_jewel_query.EXTRA_COMPONENTS.values(),
                    )
                }
                bits.append("词条：" + " / ".join(
                    f"{labels.get(key, key)}={value}"
                    for key, value in values.items()
                ))
            else:
                bits.append("词条：未识别")
        elif row.get("module") == "rare_jewel":
            bits.append("黄色亮金珠宝")
            values = row.get("values") or {}
            if values:
                labels = {
                    item["key"]: item["label"]
                    for item in (
                        *rare_jewel_query.AFFIXES,
                        *rare_jewel_query.EXTRA_COMPONENTS.values(),
                    )
                }
                bits.append("词条：" + " / ".join(
                    f"{labels.get(key, key)}={value}"
                    for key, value in values.items()
                ))
            else:
                bits.append("词条：未识别")
        elif row.get("module") == "small_charm":
            bits.append("蓝色小型护身符")
            values = row.get("values") or {}
            if values:
                labels = {
                    item["key"]: item["label"]
                    for item in small_charm_query.SUFFIXES
                }
                bits.append("词条：" + " / ".join(
                    f"{labels.get(key, key)}={value}"
                    for key, value in values.items()
                ))
            else:
                bits.append("词条：未识别")
        elif row.get("module") == "grand_charm":
            bits.append("蓝色超大护身符")
            if row.get("skill_tab"):
                bits.append(f"技能板：{row['skill_tab']}")
            else:
                bits.append("技能板：未识别")
            if row.get("suffixes"):
                labels = {
                    item["key"]: item["label"]
                    for item in grand_charm_query.SUFFIXES
                }
                bits.append("后缀：" + " / ".join(
                    f"{labels.get(key, key)}={value}"
                    for key, value in row["suffixes"].items()
                ))
            else:
                bits.append("后缀：未识别")
        elif row.get("module") == "currency":
            bits.append(f"通货：{row['label']}")
            bits.append(f"分类：{row['card']}")
            if row.get("quantity") is not None:
                bits.append(f"数量：{row['quantity']}")
            if row.get("unit_price"):
                bits.append(f"单价：{row['unit_price']}元")
            if row.get("ratio_text"):
                bits.append(f"比例：{row['ratio_text']}")
            if row.get("stock") is not None:
                bits.append(f"库存：{row['stock']}")
            if row.get("ship_eta"):
                bits.append(f"发货：{row['ship_eta']}")
            if row.get("variant"):
                bits.append(f"平台分类：{row['variant']}")
        elif row.get("module") == "character_body_armor":
            bits.append(f"底材：{row['base']}（{row['base_grade']}）")
            if row.get("defense") is not None:
                source = row.get("defense_source")
                source_note = {
                    "derived": "（由ED推导）",
                    "suspected_ed_typo": "（疑似最终防御写成ED）",
                    "contextual": "（按上下文识别）",
                }.get(source, "")
                bits.append(f"最终防御：{row['defense']}{source_note}")
            if row.get("enhanced_defense") is not None:
                note = (
                    "（由满防御推定）"
                    if row.get("enhanced_defense_source")
                    == "inferred_from_max_defense"
                    else ""
                )
                bits.append(
                    f"强化防御：{row['enhanced_defense']}%{note}"
                )
            if row.get("enhanced_durability") is not None:
                bits.append(
                    f"增强耐久：{row['enhanced_durability']}%"
                )
            socket_labels = {
                "natural4": "天然4孔",
                "natural3": "天然3孔",
                "empty": "当前无孔",
                "implicit_empty": "无孔（未特别标注）",
                "task4": "任务4孔",
                "task3": "任务3孔",
            }
            if row.get("socket_state") in socket_labels:
                bits.append(socket_labels[row["socket_state"]])
            if row.get("required_strength") is not None:
                bits.append(f"力量需求：{row['required_strength']}")
            bits.append(f"形态：{row.get('form') or '未写'}")
        elif row.get("module") == "paladin_shield":
            bits.append(f"底材：{row['base']}（精华）")
            if row.get("all_resistance") is not None:
                bits.append(f"全抗：{row['all_resistance']}")
            elif row.get("all_resistance_source") == "mention_without_value":
                bits.append("全抗：提到但无数值")
            if row.get("enhanced_defense") is not None:
                bits.append(f"强化防御：{row['enhanced_defense']}%")
            if row.get("socket_state") == "natural4":
                bits.append("天然4孔")
            elif row.get("socket_state") == "natural3":
                bits.append("天然3孔")
            elif row.get("socket_state") == "task4":
                bits.append("无孔/任务4孔")
            elif row.get("socket_state") == "implicit_empty":
                bits.append("无孔（未特别标注）")
            elif row.get("socket_state") in {"empty", "natural0"}:
                bits.append("当前无孔")
            if row.get("required_strength") is not None:
                bits.append(f"力量需求：{row['required_strength']}")
            bits.append(f"形态：{row.get('form') or '未写'}")
        elif row.get("module") == "monarch_shield":
            bits.append("底材：统治者大盾（精华）")
            if row.get("defense") is not None:
                source_note = (
                    "（由ED推导）"
                    if row.get("defense_source") == "derived"
                    else ""
                )
                bits.append(f"最终防御：{row['defense']}{source_note}")
            if row.get("enhanced_defense") is not None:
                bits.append(f"强化防御：{row['enhanced_defense']}%")
            if row.get("socket_state") == "natural4":
                bits.append("天然4孔")
            elif row.get("socket_state") == "natural3":
                bits.append("天然3孔")
            elif row.get("socket_state") == "task4":
                bits.append("无孔/任务4孔")
            elif row.get("socket_state") == "implicit_empty":
                bits.append("无孔（未特别标注）")
            elif row.get("socket_state") in {"empty", "natural0"}:
                bits.append("当前无孔")
            if row.get("required_strength") is not None:
                bits.append(f"力量需求：{row['required_strength']}")
            bits.append(f"形态：{row.get('form') or '未写'}")
        elif row.get("module") in {"warlock_book", "necro_head"}:
            bits.append(f"底材：{row['base']}")
            if row.get("base_grade"):
                bits.append(row["base_grade"])
            if row.get("primary_candidates"):
                bits.append(
                    "核心+3技能：" + " / ".join(row["primary_candidates"])
                )
            if row.get("other_plus3_skills"):
                bits.append(
                    "其他+3技能：" + " / ".join(row["other_plus3_skills"])
                )
            socket_labels = {
                "natural2": "天然2孔",
                "task2": "无孔/任务2孔",
                "empty": "当前无孔",
                "unknown": "孔数未写",
            }
            if row.get("socket_state") in socket_labels:
                bits.append(socket_labels[row["socket_state"]])
            if row.get("required_strength") is not None:
                bits.append(f"力量需求：{row['required_strength']}")
            bits.append(f"形态：{row.get('form') or '未写'}")
        elif row.get("module") == "white_bow":
            bits.append(f"底材：{row['base']}（{row['base_grade']}）")
            if row.get("amazon_skill_base"):
                skill = row.get("amazon_skill_level")
                bits.append(
                    f"亚马逊弓技能：+{skill}" if skill is not None
                    else "亚马逊弓技能底材"
                )
            else:
                bits.append("普通精华弓底材")
            if row.get("enhanced_damage") is not None:
                bits.append(f"强化伤害：{row['enhanced_damage']}%")
            if row.get("attack_rating") is not None:
                bits.append(f"准确：{row['attack_rating']}")
            socket_labels = {
                "empty": "当前无孔",
                "natural4": "天然4孔",
                "natural5": "天然5孔",
                "natural6": "天然6孔",
                "task4": "无孔/任务4孔",
                "task5": "无孔/任务5孔",
                "task6": "无孔/任务6孔",
                "unknown": "孔数未写",
            }
            if row.get("socket_state") in socket_labels:
                bits.append(socket_labels[row["socket_state"]])
            if row.get("required_strength") is not None:
                bits.append(f"力量需求：{row['required_strength']}")
            if row.get("required_dexterity") is not None:
                bits.append(f"敏捷需求：{row['required_dexterity']}")
            if row.get("form") and row["form"] != "未写":
                bits.append(f"形态：{row['form']}")
        elif row.get("module") == "white_polearm":
            bits.append(f"底材：{row['base']}（{row['base_grade']}）")
            if row.get("enhanced_damage") is not None:
                bits.append(f"强化伤害：{row['enhanced_damage']}%")
            if row.get("attack_rating") is not None:
                bits.append(f"准确：{row['attack_rating']}")
            socket_labels = {
                "empty": "当前无孔",
                "natural1": "天然1孔",
                "natural2": "天然2孔",
                "natural3": "天然3孔",
                "natural4": "天然4孔",
                "natural5": "天然5孔",
                "natural6": "天然6孔",
                "task1": "无孔/任务1孔",
                "task2": "无孔/任务2孔",
                "task3": "无孔/任务3孔",
                "task4": "无孔/任务4孔",
                "task5": "无孔/任务5孔",
                "task6": "无孔/任务6孔",
                "unknown": "孔数未写",
            }
            if row.get("socket_state") in socket_labels:
                bits.append(socket_labels[row["socket_state"]])
            if row.get("required_strength") is not None:
                bits.append(f"力量需求：{row['required_strength']}")
            if row.get("required_dexterity") is not None:
                bits.append(f"敏捷需求：{row['required_dexterity']}")
            bits.append(f"形态：{row.get('form') or '未写'}")
        elif row.get("module") == "selected_weapon":
            bits.append(
                f"底材：{row['base']}（{row['base_grade']}）"
            )
            if row.get("amazon_skill_base"):
                skill = row.get("amazon_skill_level")
                bits.append(
                    f"亚马逊长矛/标枪技能：+{skill}"
                    if skill is not None
                    else "亚马逊长矛/标枪技能底材"
                )
            if row.get("enhanced_damage") is not None:
                bits.append(f"强化伤害：{row['enhanced_damage']}%")
            if row.get("attack_rating") is not None:
                bits.append(f"准确：{row['attack_rating']}")
            socket_labels = {
                "empty": "当前无孔",
                "natural1": "天然1孔",
                "natural2": "天然2孔",
                "natural3": "天然3孔",
                "natural4": "天然4孔",
                "natural5": "天然5孔",
                "natural6": "天然6孔",
                "task1": "无孔/任务1孔",
                "task2": "无孔/任务2孔",
                "task3": "无孔/任务3孔",
                "task4": "无孔/任务4孔",
                "task5": "无孔/任务5孔",
                "task6": "无孔/任务6孔",
                "unknown": "孔数未写",
            }
            if row.get("socket_state") in socket_labels:
                bits.append(socket_labels[row["socket_state"]])
            if row.get("required_strength") is not None:
                bits.append(f"力量需求：{row['required_strength']}")
            if row.get("required_dexterity") is not None:
                bits.append(f"敏捷需求：{row['required_dexterity']}")
            bits.append(f"形态：{row.get('form') or '未写'}")
        elif row.get("module") == "white_wand":
            bits.append(f"底材：{row['base']}（{row['base_grade']}）")
            if row.get("skill_levels"):
                bits.append("技能：" + " / ".join(
                    f"+{level}{skill}"
                    for skill, level in row["skill_levels"].items()
                ))
            if row.get("value_hint"):
                bits.append(row["value_hint"])
            socket_labels = {
                "empty": "无孔/任务2孔",
                "task2": "无孔/任务2孔",
                "natural2": "天然2孔",
                "unknown": "孔数未写",
            }
            if row.get("socket_state") in socket_labels:
                bits.append(socket_labels[row["socket_state"]])
        elif row.get("module") == "white_scepter":
            bits.append(f"底材：{row['base']}（{row['base_grade']}）")
            levels = row.get("skill_levels") or {}
            if levels:
                bits.append("技能：" + " / ".join(
                    f"+{value}{name}"
                    for name, value in levels.items()
                ))
            socket_labels = {
                "empty": "当前无孔",
                "task4": "无孔/任务4孔",
                "task5": "无孔/任务5孔",
                "natural4": "天然4孔",
                "natural5": "天然5孔",
                "unknown": "孔数未写",
            }
            if row.get("socket_state") in socket_labels:
                bits.append(socket_labels[row["socket_state"]])
            bits.append(f"形态：{row.get('form') or '未写'}")
        elif row.get("module") == "small_scepter":
            bits.append(f"底材：{row['base']}（{row['base_grade']}）")
            if row.get("enhanced_damage") is not None:
                bits.append(f"强化伤害：{row['enhanced_damage']}%")
            if row.get("attack_rating") is not None:
                bits.append(f"准确：{row['attack_rating']}")
            if row.get("enhanced_durability") is not None:
                bits.append(f"增强耐久：{row['enhanced_durability']}%")
            socket_labels = {
                "empty": "当前无孔",
                "natural1": "天然1孔",
                "natural2": "天然2孔",
                "natural3": "天然3孔",
                "task1": "无孔/任务1孔",
                "task2": "无孔/任务2孔",
                "task3": "无孔/任务3孔",
                "unknown": "孔数未写",
            }
            if row.get("socket_state") in socket_labels:
                bits.append(socket_labels[row["socket_state"]])
            bits.append(f"形态：{row.get('form') or '未写'}")
        elif row.get("module") == "white_claw":
            bits.append(f"底材：{row['base']}（{row['base_grade'] or '未写'}）")
            levels = row.get("skill_levels") or {}
            if levels:
                bits.append("技能：" + " / ".join(
                    f"+{value}{name}"
                    for name, value in levels.items()
                ))
            conditions = row.get("skill_conditions") or []
            if conditions:
                bits.append("筛选要求：" + " / ".join(
                    f"+{condition['minimum']}{condition['name']}"
                    for condition in conditions
                ))
            socket_labels = {
                "empty": "无孔/任务3孔",
                "task3": "无孔/任务3孔",
                "natural3": "天然3孔",
                "unknown": "孔数未写",
            }
            if row.get("socket_state") in socket_labels:
                bits.append(socket_labels[row["socket_state"]])
            bits.append(f"形态：{row.get('form') or '未写'}")
        elif row.get("module") == "helmet_runeword":
            bits.append(f"符文之语：{row['runeword']}头")
            bits.append(f"底材：{row.get('base') or '未写'}")
            if row.get("base_grade"):
                bits.append(row["base_grade"])
            if row.get("defense") is not None:
                bits.append(f"防御：{row['defense']}")
            if row.get("enhanced_defense") is not None:
                bits.append(f"底材ED：{row['enhanced_defense']}%")
            if row.get("enhanced_durability") is not None:
                bits.append(f"增强耐久：{row['enhanced_durability']}%")
            if row.get("skills"):
                bits.append("底材技能：" + " / ".join(
                    f"+{value}{name}"
                    for name, value in row["skills"].items()
                ))
            values = row.get("values") or {}
            if values:
                runeword = helmet_runeword_query.item_for(
                    row["runeword_key"]
                )
                labels = {
                    variable["key"]: variable["label"]
                    for variable in runeword["variables"]
                }
                bits.append("变量：" + " / ".join(
                    f"{labels.get(key, key)}={value}"
                    for key, value in values.items()
                ))
            bits.append(f"形态：{row.get('form') or '未写'}")
        elif row.get("module") == "body_armor_runeword":
            bits.append(
                f"符文之语：{row['runeword']}胸甲"
                + (
                    "（DD373搜索匹配）"
                    if row.get("runeword_source") == "dd373_search"
                    else "（变量特征匹配）"
                    if row.get("runeword_source") == "variable_signature"
                    else ""
                )
            )
            bits.append(f"底材：{row.get('base') or '未写'}")
            if row.get("base_grade"):
                bits.append(row["base_grade"])
            if row.get("defense") is not None:
                bits.append(f"防御：{row['defense']}")
            if row.get("base_enhanced_defense") is not None:
                bits.append(
                    f"底材ED：{row['base_enhanced_defense']}%"
                )
            if row.get("base_enhanced_durability") is not None:
                bits.append(
                    f"增强耐久：{row['base_enhanced_durability']}%"
                )
            values = row.get("values") or {}
            if values:
                runeword = body_armor_runeword_query.item_for(
                    row["runeword_key"]
                )
                labels = {
                    variable["key"]: variable["label"]
                    for variable in runeword["variables"]
                }
                bits.append("变量：" + " / ".join(
                    f"{labels.get(key, key)}={value}"
                    for key, value in values.items()
                ))
            bits.append(f"形态：{row.get('form') or '未写'}")
        elif row.get("module") == "weapon_runeword":
            bits.append(
                f"符文之语：{row['runeword']}武器"
            )
            bits.append(f"底材：{row.get('base') or '未写'}")
            if row.get("weapon_kind"):
                bits.append(f"{row['weapon_kind']} · {row.get('base_grade')}")
            if row.get("base_enhanced_damage") is not None:
                bits.append(
                    f"底材ED：{row['base_enhanced_damage']}%"
                )
            if row.get("base_attack_rating") is not None:
                bits.append(f"底材AR：{row['base_attack_rating']}")
            if row.get("base_enhanced_durability") is not None:
                bits.append(
                    f"增强耐久：{row['base_enhanced_durability']}%"
                )
            if row.get("base_skill_level") is not None:
                bits.append(
                    f"底材弓技能：+{row['base_skill_level']}"
                )
            if row.get("claw_skills"):
                bits.append("爪类技能：" + " / ".join(
                    f"+{value}{name}"
                    for name, value in row["claw_skills"].items()
                ))
            values = row.get("values") or {}
            if values:
                runeword = weapon_runeword_query.item_for(
                    row["runeword_key"]
                )
                labels = {
                    variable["key"]: variable["label"]
                    for variable in runeword["variables"]
                }
                bits.append("变量：" + " / ".join(
                    f"{labels.get(key, key)}={value}"
                    for key, value in values.items()
                ))
            bits.append(f"形态：{row.get('form') or '未写'}")
        elif row.get("module") == "shield_runeword":
            bits.append(
                f"符文之语：{row['runeword']}盾"
                + (
                    "（DD373搜索匹配）"
                    if row.get("runeword_source") == "dd373_search"
                    else "（变量特征匹配）"
                    if row.get("runeword_source") == "variable_signature"
                    else ""
                )
            )
            bits.append(f"底材：{row.get('base') or '未写'}")
            if row.get("base_grade"):
                bits.append(row["base_grade"])
            if row.get("defense") is not None:
                bits.append(f"防御：{row['defense']}")
            if row.get("base_all_resistance") is not None:
                bits.append(f"底材全抗：{row['base_all_resistance']}")
            if row.get("skills"):
                bits.append("+3技能：" + " / ".join(row["skills"]))
            values = row.get("values") or {}
            if values:
                runeword = shield_runeword_query.item_for(
                    row["runeword_key"]
                )
                labels = {
                    variable["key"]: variable["label"]
                    for variable in runeword["variables"]
                }
                bits.append("变量：" + " / ".join(
                    f"{labels.get(key, key)}={value}"
                    for key, value in values.items()
                ))
            bits.append(f"形态：{row.get('form') or '未写'}")
        elif row.get("module") == "set_item":
            bits.append(f"套装：{row.get('set_name') or '未写'}")
            if row.get("item_name"):
                bits.append(f"目标：{row['item_name']}")
            if row.get("matched_items"):
                names = [
                    set_query.ITEM_BY_KEY[key]["name"]
                    for key in row["matched_items"]
                    if key in set_query.ITEM_BY_KEY
                ]
                if names:
                    bits.append("标题包含：" + " / ".join(names))
            values = row.get("values") or {}
            if values:
                item = set_query.ITEM_BY_KEY.get(row.get("item_key") or "")
                labels = {
                    variable["key"]: variable["label"]
                    for variable in (item or {}).get("variables", [])
                }
                bits.append("变量：" + " / ".join(
                    f"{labels.get(key, key)}={value}"
                    for key, value in values.items()
                ))
            if row.get("socket_state") not in {None, "none", "unknown"}:
                bits.append(
                    "当前无孔"
                    if row["socket_state"] == "0"
                    else "1孔/已打孔"
                )
            bits.append(f"形态：{row.get('form') or '未写'}")
        elif row.get("module") == "white_dagger":
            bits.append(f"底材：{row['base']}（{row['base_grade']}）")
            levels = row.get("skill_levels") or {}
            if levels:
                bits.append("技能：" + " / ".join(
                    f"+{value}{name}"
                    for name, value in levels.items()
                ))
            socket_labels = {
                "empty": "无孔/任务3孔",
                "task3": "无孔/任务3孔",
                "natural3": "天然3孔",
                "unknown": "孔数未写",
            }
            if row.get("socket_state") in socket_labels:
                bits.append(socket_labels[row["socket_state"]])
            bits.append(f"形态：{row.get('form') or '未写'}")
        elif row.get("module") == "mercenary_body_armor":
            bits.append(f"底材：{row['base']}")
            if row.get("defense") is not None:
                source = row.get("defense_source")
                source_note = {
                    "derived": "（由ED推导）",
                    "suspected_ed_typo": "（疑似最终防御写成ED）",
                    "contextual": "（按上下文识别）",
                }.get(source, "")
                bits.append(f"最终防御：{row['defense']}{source_note}")
            if row.get("enhanced_defense") is not None:
                bits.append(f"强化防御：{row['enhanced_defense']}%")
            if row.get("socket_state") == "natural4":
                bits.append("天然4孔")
            elif row.get("socket_state") in {"empty", "task4"}:
                bits.append(
                    "无孔/任务4孔"
                    if row.get("socket_state") == "task4"
                    else "当前无孔"
                )
            elif row.get("socket_state") == "implicit_empty":
                bits.append("无孔（未特别标注）")
            elif row.get("socket_state") == "natural3":
                bits.append("天然3孔")
            elif row.get("socket_state") == "task3":
                bits.append("任务3孔")
            if row.get("required_strength") is not None:
                bits.append(f"无形力量：{row['required_strength']}")
            if row.get("strength_over_200"):
                bits.append("力量超过200")
            bits.append("形态：无形")
        elif row.get("module") == "druid_helmet":
            bits.append(f"底材：{row['base']}")
            if row.get("base_grade"):
                bits.append(row["base_grade"])
            if row.get("enhanced_defense") is not None:
                bits.append(f"强化防御：{row['enhanced_defense']}%")
            if row.get("primary_candidates"):
                bits.append(
                    "+3技能：" + " / ".join(row["primary_candidates"])
                )
            else:
                bits.append("+3候选技能：无")
            if row.get("other_plus3_skills"):
                bits.append(
                    "未纳入候选的+3技能："
                    + " / ".join(row["other_plus3_skills"])
                )
            if row.get("socket_state") == "natural3":
                bits.append("天然3孔")
            elif row.get("socket_state") == "task3":
                bits.append("任务3孔")
            elif row.get("socket_state") == "empty":
                bits.append("无孔/可任务3孔")
            elif row.get("sockets") is not None:
                bits.append(f"当前{row['sockets']}孔")
            form = row.get("form") or "未写"
            bits.append(f"形态：{form}")
            if row.get("required_strength") is not None:
                bits.append(f"力量需求：{row['required_strength']}")
        elif row.get("module") == "barbarian_helmet":
            bits.append(f"底材：{row['base']}")
            if row.get("base_grade"):
                bits.append(row["base_grade"])
            if row.get("enhanced_defense") is not None:
                bits.append(f"强化防御：{row['enhanced_defense']}%")
            bo_label = f"{row.get('bo')}BO" if row.get("bo") else "BO未知"
            if row.get("bo_source") == "5BO简称":
                bo_label += "（由5BO底材推定3BO）"
            bits.append(bo_label)
            if row.get("socket_state") == "natural3":
                bits.append("天然3孔")
            elif row.get("socket_state") == "socketable3":
                bits.append("无孔/任务可3孔")
            elif row.get("sockets") is not None:
                bits.append(f"当前{row['sockets']}孔")
            bits.append(f"BC：{row['bc']}" if row.get("bc") else "BC：无")
            bits.append(f"FI：{row['fi']}" if row.get("fi") else "FI：无")
            if row.get("other_skills"):
                bits.append("其他技能：" + " / ".join(row["other_skills"]))
            if row.get("ethereal"):
                bits.append("形态：无形")
            if row.get("required_strength") is not None:
                bits.append(f"力量需求：{row['required_strength']}")
        elif row.get("base"):
            bits.append(f"底材：{row['base']}")
            form = row.get("effective_form") or row.get("form") or "未写"
            bits.append(f"形态：{form}")
            if row.get("defense") is not None:
                source = row.get("defense_source")
                source_note = "（由ED推导）" if source == "derived" else ""
                bits.append(f"最终防御：{row['defense']}{source_note}")
            if row.get("enhanced_defense") is not None:
                bits.append(f"强化防御：{row['enhanced_defense']}%")
            if row.get("sockets") is not None:
                bits.append(f"当前孔数：{row['sockets']}")
            elif row.get("task_sockets") is not None:
                bits.append(f"任务可打：{row['task_sockets']}孔")
            elif row.get("task_socket_mentioned"):
                bits.append("任务可打孔")
            if row.get("required_strength") is not None:
                bits.append(f"力量需求：{row['required_strength']}")
        if row.get("form") and row.get("module") in {
            "blue_weapon", "blue_helmet", "blue_armor",
        }:
            bits.append(f"形态：{row['form']}")
        if values and row.get("module") not in {
            "blue_weapon", "blue_helmet", "blue_armor", "blue_accessory", "blue_jewel",
            "yellow_accessory",
            "crafted",
            "rare_jewel", "small_charm",
        }:
            labels = row.get("value_labels") or {}
            bits.append(" · ".join(
                f"{labels.get(key, key)}={value}"
                for key, value in values.items()
            ))
        if mutex:
            bits.append(f"互斥：{mutex}")
        if derived:
            bits.append(derived)
        final_values = row.get("final_values") or {}
        if final_values:
            bits.append("挂单最终值：" + " · ".join(
                f"{key}={value}"
                for key, value in final_values.items()
            ))
        if row.get("overflow"):
            bits.append("未反推：" + ", ".join(row["overflow"]))
        if row.get("qualitative"):
            bits.append("标记：" + " / ".join(row["qualitative"]))
        if row.get("jewel"):
            jewel = row["jewel"]
            system = jewel.get("system") or ""
            age = "新" if jewel.get("is_new") else "老"
            count = jewel.get("count") or 1
            bits.append(
                f"珠宝：{system}{age}珠×{count}"
                f"（减抗 {jewel['reduced']} / 加伤 {jewel['added']}）"
            )
            if count > 1:
                bits.append("多孔镶嵌，不做单品反推")
            elif not jewel.get("plausible"):
                bits.append("珠宝数值异常，不做反推")
        if row.get("reason"):
            bits.append(row["reason"])
        if row.get("conflicts"):
            bits.append(
                "冲突：" + "；".join(
                    f"{key}={values}"
                    for key, values in row["conflicts"].items()
                )
            )
        if comparison.get("expected_fields"):
            bits.append(
                f"字段 {comparison.get('observed_fields', 0)}"
                f"/{comparison.get('expected_fields', 0)}"
            )

        table.insertRow(table.rowCount())
        status = {
            "matched": "匹配",
            "outside": "区间外",
            "unknown": "信息不足",
            "over": "超范围",
            "unrecognised": "未识别",
            "blind": "盲盒",
            "bundle": "套餐/搭售",
        }.get(row.get("group"), "")
        if (
            row.get("module") == "barbarian_helmet"
            and row.get("group") == "matched"
        ):
            status = (
                "匹配 · 天然3孔"
                if row.get("socket_state") == "natural3"
                else "匹配 · 无孔/任务3孔"
            )
        if row.get("module") == "druid_helmet" and row.get("group") == "matched":
            status = (
                "匹配 · 天然3孔"
                if row.get("socket_state") == "natural3"
                else "匹配 · 无孔/任务3孔"
            )
        if (
            row.get("module") == "mercenary_body_armor"
            and row.get("group") == "matched"
        ):
            status = {
                "natural4": "匹配 · 4孔",
                "empty": "匹配 · 无孔",
                "implicit_empty": "匹配 · 无孔",
                "task4": "匹配 · 任务4孔",
                "natural3": "匹配 · 3孔",
                "task3": "匹配 · 任务3孔",
            }.get(row.get("socket_state"), "匹配")
        if (
            row.get("module") == "character_body_armor"
            and row.get("group") == "matched"
        ):
            status = {
                "natural4": "匹配 · 4孔",
                "natural3": "匹配 · 3孔",
                "empty": "匹配 · 无孔",
                "implicit_empty": "匹配 · 无孔",
                "task4": "匹配 · 任务4孔",
                "task3": "匹配 · 任务3孔",
            }.get(row.get("socket_state"), "匹配")
        if row.get("module") in {"warlock_book", "necro_head"} and row.get("group") == "matched":
            status = {
                "natural2": "匹配 · 天然2孔",
                "task2": "匹配 · 任务2孔",
                "empty": "匹配 · 无孔",
                "unknown": "匹配 · 孔数未写",
            }.get(row.get("socket_state"), "匹配")
        if row.get("module") == "white_bow" and row.get("group") == "matched":
            status = {
                "empty": "匹配 · 无孔",
                "natural4": "匹配 · 4孔",
                "natural5": "匹配 · 5孔",
                "natural6": "匹配 · 6孔",
                "task4": "匹配 · 任务4孔",
                "task5": "匹配 · 任务5孔",
                "task6": "匹配 · 任务6孔",
                "unknown": "匹配 · 孔数未写",
            }.get(row.get("socket_state"), "匹配")
        if row.get("module") == "white_polearm" and row.get("group") == "matched":
            status = (
                "匹配 · 当前无孔"
                if row.get("socket_state") == "empty"
                or str(row.get("socket_state", "")).startswith("task")
                else f"匹配 · {row.get('sockets')}孔"
            )
        if row.get("module") == "selected_weapon" and row.get("group") == "matched":
            status = (
                "匹配 · 当前无孔"
                if row.get("socket_state") == "empty"
                or str(row.get("socket_state", "")).startswith("task")
                else f"匹配 · {row.get('sockets')}孔"
            )
        if row.get("module") == "white_wand" and row.get("group") == "matched":
            status = (
                "匹配 · 0孔/任务2孔"
                if row.get("socket_state") in {"empty", "task2"}
                else "匹配 · 2孔"
            )
        if row.get("module") == "white_scepter" and row.get("group") == "matched":
            status = {
                "empty": "匹配 · 0孔",
                "task4": "匹配 · 任务4孔",
                "task5": "匹配 · 任务5孔",
                "natural4": "匹配 · 4孔",
                "natural5": "匹配 · 5孔",
            }.get(row.get("socket_state"), "匹配")
        if row.get("module") == "small_scepter" and row.get("group") == "matched":
            status = (
                "匹配 · 当前无孔"
                if row.get("socket_state") == "empty"
                or str(row.get("socket_state", "")).startswith("task")
                else f"匹配 · {row.get('sockets')}孔"
            )
        if row.get("module") == "white_dagger" and row.get("group") == "matched":
            status = (
                "匹配 · 0孔/任务3孔"
                if row.get("socket_state") in {"empty", "task3"}
                else "匹配 · 3孔"
            )
        if row.get("module") == "white_claw" and row.get("group") == "matched":
            status = (
                "匹配 · 0孔/任务3孔"
                if row.get("socket_state") in {"empty", "task3"}
                else "匹配 · 3孔"
            )
        if row.get("module") == "set_item" and row.get("group") == "matched":
            status = "匹配 · 整套" if row.get("item_key", "").endswith(
                "_full"
            ) else "匹配 · 散件"
        if row.get("module") == "shield_runeword" and row.get("group") == "matched":
            status = (
                f"匹配 · {row['base']}"
                if row.get("base") and row["base"] != "未写底材"
                else "匹配"
            )
        if row.get("module") == "helmet_runeword" and row.get("group") == "matched":
            status = "匹配 · 头盔"
        if row.get("module") == "body_armor_runeword" and row.get("group") == "matched":
            status = (
                f"匹配 · {row['base']}"
                if row.get("base") and row["base"] != "未写底材"
                else "匹配 · 胸甲"
            )
        if row.get("module") == "weapon_runeword" and row.get("group") == "matched":
            status = (
                f"匹配 · {row['base']}"
                if row.get("base") and row["base"] != "未写底材"
                else "匹配 · 武器"
            )
        if row.get("module") == "currency" and row.get("group") == "matched":
            status = "匹配 · 通货"
        if row.get("module") == "grand_charm" and row.get("group") == "matched":
            status = (
                f"匹配 · {row['skill_tab']}"
                if row.get("skill_tab")
                else "匹配 · 蓝色超大护身符"
            )
        if row.get("module") == "small_charm" and row.get("group") == "matched":
            status = "匹配 · 蓝色小型护身符"
        if row.get("module") == "blue_jewel" and row.get("group") == "matched":
            status = "匹配 · 蓝色魔法珠宝"
        if row.get("module") == "blue_accessory" and row.get("group") == "matched":
            status = "匹配 · " + blue_accessory_query.slot_label(
                row.get("slot") or "ring"
            )
        if row.get("module") == "blue_armor" and row.get("group") == "matched":
            status = "匹配 · " + blue_armor_query.family_label(
                row.get("family") or "body"
            )
        if row.get("module") == "blue_helmet" and row.get("group") == "matched":
            status = "匹配 · " + blue_helmet_query.family_label(
                row.get("family") or "circlet"
            )
        if row.get("module") == "blue_weapon" and row.get("group") == "matched":
            status = "匹配 · " + (row.get("category") or "武器")
        if row.get("module") == "yellow_accessory" and row.get("group") == "matched":
            status = "匹配 · " + yellow_accessory_query.LABELS[row.get("slot") or "ring"]
        if row.get("module") == "crafted" and row.get("group") == "matched":
            status = "匹配 · " + crafted_query.LABELS[row.get("slot") or "ring"]
        if row.get("module") == "rare_jewel" and row.get("group") == "matched":
            status = "匹配 · 黄色亮金珠宝"
        if (
            row.get("module") in {"monarch_shield", "paladin_shield"}
            and row.get("group") == "matched"
        ):
            status = {
                "natural4": "匹配 · 4孔",
                "natural3": "匹配 · 3孔",
                "empty": "匹配 · 无孔",
                "natural0": "匹配 · 无孔",
                "implicit_empty": "匹配 · 无孔",
                "task4": "匹配 · 任务4孔",
            }.get(row.get("socket_state"), "匹配")
        if row.get("group") == "matched":
            comparison_status = {
                "same_values": "匹配 · 同值",
                "complete": "匹配 · 完整",
                "partial": "匹配 · 部分",
                "identity_only": "匹配 · 仅物品",
            }.get(comparison.get("quality"))
            if comparison_status and row.get("module") not in {
                "barbarian_helmet", "druid_helmet",
                "mercenary_body_armor", "character_body_armor",
                "monarch_shield", "paladin_shield",
                "warlock_book", "necro_head",
                "white_bow", "white_polearm", "selected_weapon",
                "white_wand", "white_scepter", "small_scepter",
                "white_dagger", "white_claw", "set_item",
                "shield_runeword", "helmet_runeword",
                "body_armor_runeword", "weapon_runeword",
                "currency",
                "grand_charm",
                "small_charm",
                "blue_jewel", "rare_jewel",
                "blue_accessory",
                "blue_armor",
                "blue_helmet",
                "blue_weapon",
                "yellow_accessory",
                "crafted",
            }:
                status = comparison_status
        elif row.get("group") == "over" and row.get("overflow"):
            status = "超范围 · 最终值"
        cells = [
            row.get("price") or "—",
            " · ".join(bits) or "—",
            status,
            row.get("title") or "",
            row.get("shop_number") or "",
        ]
        for column, value in enumerate(cells):
            item = QTableWidgetItem(str(value))
            if column == 3:
                item.setData(Qt.ItemDataRole.UserRole, row.get("url") or "")
            if column in (0, 1):
                item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            table.setItem(table.rowCount() - 1, column, item)

    def _render_result(self, result: dict) -> None:
        labels = {
            "matched": "匹配",
            "outside": "区间外",
            "unknown": "信息不足",
            "over": "超范围",
            "unrecognised": "未识别",
            "blind": "未鉴定/盲盒",
            "bundle": "套餐/搭售",
        }
        self.result_heading.setText(f"{result['name']} · 挂单结果")
        standardization = result.get("standardization") or {}
        counts = standardization.get("counts") or {}
        standard_text = ""
        if counts:
            standard_text = (
                f" · 已结构化 {standardization.get('structured', 0)}"
                f"/{result['pool_size']} 条 · 冲突 {counts.get('conflict', 0)}"
            )
        self.result_meta.setText(
            f"候选 {result['pool_size']} 条 · {result['route']}{standard_text}"
        )
        for key, table in self.result_tables.items():
            table.setRowCount(0)
            rows = result["groups"].get(key) or []
            for row in rows:
                self._render_row(table, row)
            index = self.result_tabs.indexOf(table)
            self.result_tabs.setTabText(index, f"{labels[key]}（{len(rows)}）")

        errors = result.get("fetch_errors") or []
        message = (
            f"{result['route']} · 抓取候选 {result['pool_size']} 条 · "
            f"匹配 {len(result['groups']['matched'])} 条 · "
            f"信息不足 {len(result['groups']['unknown'])} 条 · "
            f"未识别 {len(result['groups']['unrecognised'])} 条"
        )
        if errors:
            log_path = _append_runtime_log(
                "fetch-error.log",
                "\n".join(errors),
            )
            message += f" · 抓取错误 {len(errors)} 个（见 {log_path.name}）"
            for error in errors:
                print("FETCH:", error)
        self.footer_status.setText(message)

    def open_selected_listing(self, *_args) -> None:
        table = self.result_tabs.currentWidget()
        if not isinstance(table, QTableWidget) or table.currentRow() < 0:
            return
        cell = table.item(table.currentRow(), 3)
        if cell is None:
            return
        url = cell.data(Qt.ItemDataRole.UserRole)
        if url:
            QDesktopServices.openUrl(QUrl(url))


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

