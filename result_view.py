"""Read-only presentation for DD373 results. Never reorder engine-owned rows."""
from decimal import Decimal, InvalidOperation
import re

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QPlainTextEdit, QTabWidget, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget)

LABELS = {"matched":"匹配", "possible":"可能匹配", "unknown":"信息不足",
          "outside":"区间外", "over":"超范围", "unrecognised":"未识别",
          "blind":"未鉴定/盲盒", "bundle":"套餐/搭售"}
PRIMARY = ("matched", "possible", "unknown")
ROLE = Qt.ItemDataRole.UserRole


def price(row):
    try:
        value = Decimal(str(row.get("price", "")).strip().lstrip("¥￥"))
        if value.is_finite() and value > 0:
            return value
    except InvalidOperation:
        pass
    return None


def ordered_indices(rows, mode):
    if mode == "best":
        return list(range(len(rows)))  # preserve upstream order (unit price for currency)
    def key(i):
        row = rows[i]
        cost = price(row)
        return (0, cost is None, -cost if mode == "high" and cost else cost)
    return sorted(range(len(rows)), key=key)


def summary(result):
    rows = result["groups"].get("matched") or []
    notes = []
    plan = result.get("search_plan") or {}
    if plan.get("mode") == "fast":
        notes.append("技能优先 · 仅已收录别称候选，可完整补查")
    elif plan.get("mode") == "name":
        notes.append("名称及翻译别名查询 · 非全市场")
    elif plan.get("mode") == "full":
        notes.append("底材/类别完整补查")
    batch = result.get("fetch_batch") or {}
    if batch and not batch.get("complete"):
        notes.append(f"首批 {batch.get('analyzed_pages', 0)}/{batch.get('total_pages', '?')} 页")
    if result.get("verification_required"):
        notes.append("需完成验证")
    if result.get("fetch_errors"):
        notes.append("抓取不完整")
    notes.append(f"匹配 {len(rows)} / 候选 {result['pool_size']}")
    if not rows:
        notes.append("本次关键词候选暂无匹配，不代表无货" if plan.get("mode") in {"fast", "name"} else "本次候选暂无符合条件的挂单")
    elif rows[0].get("module") == "currency":
        notes.append("默认按单价排序")
    return "   ·   ".join(notes)


def compact(row, bits, preferred):
    """Use the same complete text for the cell, its search index and detail."""
    reason = row.get("reason") or ""
    focus, other, seen = [], [], set()
    for bit in bits:
        if not bit or bit == reason or bit.startswith("字段 "):
            continue
        if hasattr(bit, "source"):
            identity = (bit.source, bit.key)
            if identity not in seen:
                seen.add(identity)
                target = focus if bit.key in preferred or bit.label in preferred else other
                target.append(str(bit))
            continue
        if bit.startswith(("词条：", "后缀：", "变量：")):
            bit = bit.split("：", 1)[1]
        # Keep context for compound facts (final vs intrinsic values, jewel pairs).
        parts = [bit] if "：" in bit else re.split(r" / | · ", bit)
        for part in parts:
            if part and part not in focus and part not in other:
                (focus if any(label in part for label in preferred) else other).append(part)
    lines = []
    if row.get("group") != "matched":
        group = LABELS.get(row.get("group"), "未分类")
        lines.append("判定依据：" + (reason or f"{group}（来源未提供逐条原因）"))
    if focus:
        lines.append("所选条件：" + " · ".join(focus))
    if other:
        lines.append(("其他属性：" if focus else "") + " · ".join(other))
    if reason and row.get("group") == "matched":
        lines.append("说明：" + reason)
    return "\n".join(lines) or "未识别到属性"


class ResultView(QWidget):
    def __init__(self, describe, open_listing):
        super().__init__()
        self.describe = describe
        self.groups = {}
        self.loaded = set()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)
        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("在当前分组查找标题、词条或店铺号")
        self.search.setClearButtonEnabled(True)
        tools.addWidget(self.search, 1)
        self.counter = QLabel()
        self.counter.setObjectName("meta")
        tools.addWidget(self.counter)
        self.order = QComboBox()
        self.order.setToolTip("默认沿用查询返回顺序，通货保留单价顺序；排序不改变入选条件。")
        for label, mode in (("查询返回顺序", "best"), ("挂价从低到高", "low"), ("挂价从高到低", "high")):
            self.order.addItem(label, mode)
        tools.addWidget(self.order)
        self.more = QCheckBox("其他分组")
        tools.addWidget(self.more)
        layout.addLayout(tools)
        self.tabs = QTabWidget()
        self.tabs.setUsesScrollButtons(True)
        layout.addWidget(self.tabs, 1)
        self.tables = {}
        for group, label in LABELS.items():
            table = QTableWidget(0, 5)
            self.tables[group] = table
            table.setProperty("group", group)
            table.setStyleSheet("""
                QTableWidget {selection-background-color:#f1e1c9;selection-color:#4a2a1a;}
                QTableWidget::item {padding: 0 7px;}
            """)
            table.setHorizontalHeaderLabels(["挂价（元）", "关键属性", "判定", "挂单标题", "店铺号"])
            table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
            table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
            table.setAlternatingRowColors(True)
            table.setShowGrid(False)
            table.setWordWrap(True)
            table.setTextElideMode(Qt.TextElideMode.ElideNone)
            table.verticalHeader().hide()
            table.verticalHeader().setMinimumSectionSize(36)
            timer = QTimer(table)
            timer.setSingleShot(True)
            timer.timeout.connect(lambda t=table: t.resizeRowsToContents() if t is self.tabs.currentWidget() else None)
            table.horizontalHeader().sectionResized.connect(lambda *_, t=timer: t.start(0))
            header = table.horizontalHeader()
            header.setHighlightSections(False)
            header.moveSection(3, 2)
            for column in (1, 3):
                header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
            table.setColumnWidth(0, 94)
            table.setColumnWidth(2, 116)
            table.hideColumn(4)
            self.tabs.addTab(table, label)
            table.doubleClicked.connect(open_listing)
            table.itemSelectionChanged.connect(self.show_detail)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setFixedHeight(84)
        self.detail.setPlaceholderText("单击查看完整词条和判定依据，双击打开原挂单")
        self.detail.setStyleSheet("QPlainTextEdit{background:#fffdf8;border:1px solid #d8d0c2;border-radius:6px;padding:5px;}")
        layout.addWidget(self.detail)
        self.tabs.currentChanged.connect(self.refresh)
        self.search.textChanged.connect(self.filter_rows)
        self.more.toggled.connect(self.visibility)
        self.order.currentIndexChanged.connect(self.resort)
        self.reset()

    def reset(self):
        self.groups = {}
        self.loaded.clear()
        self.preferred = ()
        self.setEnabled(False)
        self.search.clear()
        self.order.setCurrentIndex(0)
        self.more.setChecked(False)
        self.more.hide()
        self.tabs.blockSignals(True)
        for group, table in self.tables.items():
            table.setRowCount(0)
            i = self.tabs.indexOf(table)
            table.setColumnHidden(2, True)
            self.tabs.setTabText(i, LABELS[group])
            self.tabs.setTabVisible(i, group == "matched")
        self.tabs.setCurrentIndex(0)
        self.tabs.blockSignals(False)
        self.detail.clear()
        self.counter.clear()

    def display(self, groups, preferred, keep=False):
        previous = self.tabs.currentWidget().property("group") if keep else "matched"
        if not keep:
            self.reset()
        self.setEnabled(True)
        self.groups = groups
        self.order.setItemText(0, "单价优先" if any(
            rows and rows[0].get("module") == "currency" for rows in groups.values()
        ) else "查询返回顺序")
        self.preferred = preferred
        self.loaded.clear()
        self.detail.clear()
        extras = []
        for group, table in self.tables.items():
            table.setRowCount(0)
            n = len(groups.get(group) or ())
            self.tabs.setTabText(self.tabs.indexOf(table), f"{LABELS[group]}（{n}）")
            if group not in PRIMARY and n:
                extras.append((LABELS[group], n))
        self.more.setVisible(bool(extras))
        self.more.setText(f"其他分组（{sum(n for _, n in extras)}）")
        self.more.setToolTip("  ·  ".join(f"{name} {n}" for name, n in extras))
        if not any(groups.get(k) for k in PRIMARY) and extras:
            self.more.setChecked(True)
        if not groups.get(previous):
            previous = next((k for k in LABELS if groups.get(k)), "matched")
        self.visibility(previous)

    def visibility(self, target=None):
        self.tabs.blockSignals(True)
        if not self.more.isChecked() and self.tabs.currentWidget().property("group") not in PRIMARY:
            self.tabs.setCurrentIndex(0)
        for group, table in self.tables.items():
            visible = group == "matched" or (bool(self.groups.get(group)) and
                                             (group in PRIMARY or self.more.isChecked()))
            self.tabs.setTabVisible(self.tabs.indexOf(table), visible)
        if isinstance(target, str):
            self.tabs.setCurrentWidget(self.tables[target])
        self.tabs.blockSignals(False)
        self.refresh()

    def resort(self):
        self.loaded.clear()
        self.refresh()

    def refresh(self):
        table = self.tabs.currentWidget()
        if table is None:
            return
        if table.property("group") not in self.loaded:
            self.populate(table)
        else:
            table.resizeRowsToContents()
        self.filter_rows()
        self.show_detail()

    def populate(self, table):
        group = table.property("group")
        rows = self.groups.get(group) or []
        table.setUpdatesEnabled(False)
        table.blockSignals(True)
        try:
            table.clearSelection()
            table.setCurrentCell(-1, -1)
            table.setRowCount(len(rows))
            table.horizontalHeaderItem(1).setText("已识别属性" if group == "matched" else "判定依据及已识别属性")
            statuses = set()
            for i, source in enumerate(ordered_indices(rows, self.order.currentData())):
                row = rows[source]
                bits, status = self.describe(row)
                short = compact(row, bits, self.preferred)
                full = short
                reason = row.get("reason") or ""
                title = row.get("title") or ""
                raw_price = str(row.get("price") or "—")
                if bits and group == "matched" and status == "匹配 · " + bits[0]:
                    status = "匹配"
                statuses.add(status)
                cells = [raw_price, short, status, title, row.get("shop_number") or ""]
                for col, text in enumerate(cells):
                    cell = QTableWidgetItem(str(text))
                    cell.setToolTip(str((full if col == 1 else reason if col == 2 else "") or text))
                    if col == 0:
                        cell.setData(ROLE, source)
                        cell.setForeground(QColor("#803a24"))
                        cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                        font = cell.font()
                        font.setBold(True)
                        cell.setFont(font)
                    elif col == 1:
                        cell.setData(ROLE, full)
                    elif col == 2:
                        cell.setForeground(QColor("#26684c" if group == "matched" else "#945420"))
                    elif col == 3:
                        cell.setData(ROLE, row.get("url") or "")
                    table.setItem(i, col, cell)
            # Suppress a repeated category; keep comparisons and socket states visible.
            table.setColumnHidden(2, not rows or len(statuses) == 1 and (
                group != "matched" or statuses == {"匹配"} or
                rows[0].get("module") in {"currency", "blue_armor", "blue_helmet",
                    "blue_weapon", "blue_accessory", "small_charm", "blue_jewel", "rare_jewel"}))
            table.resizeRowsToContents()
            table.scrollToTop()
            self.loaded.add(group)
        finally:
            table.blockSignals(False)
            table.setUpdatesEnabled(True)

    def selected(self):
        table = self.tabs.currentWidget()
        group = table.property("group")
        indexes = table.selectionModel().selectedRows()
        if not indexes or table.isRowHidden(indexes[0].row()):
            return group, None
        source = table.item(indexes[0].row(), 0).data(ROLE)
        return group, self.groups[group][source]

    def show_detail(self):
        self.detail.clear()
        table = self.tabs.currentWidget()
        if not table or table.property("group") not in self.loaded:
            return
        group, row = self.selected()
        if row is None:
            return
        i = table.selectionModel().selectedRows()[0].row()
        full = table.item(i, 1).data(ROLE)
        reason = row.get("reason") or ""
        lines = [f"¥{table.item(i, 0).text()}   ·   店铺号 {row.get('shop_number') or '—'}   ·   {row.get('title') or ''}"]
        if full:
            lines.append(full)
        if table.isColumnHidden(2) and group == "matched" and table.item(i, 2).text() != "匹配":
            lines.append(table.item(i, 2).text())
        if reason and reason not in full:
            lines.append(reason)
        self.detail.setPlainText("\n".join(lines))

    def filter_rows(self):
        table = self.tabs.currentWidget()
        if not table or table.property("group") not in self.loaded:
            return
        needle = self.search.text().casefold().split()
        visible = 0
        for i in range(table.rowCount()):
            keep = True
            if needle:
                text = " ".join(table.item(i, c).toolTip() for c in range(5)).casefold()
                keep = all(word in text for word in needle)
            table.setRowHidden(i, not keep)
            visible += int(keep)
        if table.currentRow() >= 0 and table.isRowHidden(table.currentRow()):
            table.clearSelection()
            table.setCurrentCell(-1, -1)
        self.counter.setText(f"显示 {visible}/{table.rowCount()}" if needle else "")
        if not visible:
            hint = "当前分组没有符合关键词的挂单，请清空搜索框。" if needle else "当前分组没有挂单，请调整查价条件或查看其他分组。"
        else:
            hint = "单击查看完整词条和判定依据，双击打开原挂单"
        self.detail.setPlaceholderText(hint)
