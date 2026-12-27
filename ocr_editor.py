"""Per-image editing. Keep immutable drafts so changing a template is reversible."""
from dataclasses import replace
import re
import base_info
from PySide6.QtWidgets import QPushButton, QComboBox, QInputDialog, QHBoxLayout, QMessageBox
import item_affixes as aff
from skill_ui_groups import group_for
import item_identity as ids
from PySide6.QtCore import Signal


class FormChoice(QComboBox):
    textChanged = Signal(str)

    def __init__(self, current):
        super().__init__()
        self.addItems(["不限", "有形", "无形"])
        self.setCurrentText("有形" if current in ("有形","有型") else "无形" if current == "无形" else "不限")
        self.currentTextChanged.connect(self.textChanged.emit)

    def text(self):
        return "" if self.currentText() == "不限" else self.currentText()


def field_group(definition):
    from yellow_accessory_query import GROUPS
    if definition.key.startswith(("staff_skill:", "base_skill:")):
        return "底材技能"
    if definition.key.startswith(("class:", "skill_tab:")) or definition.kind != "stat":
        return "技能词条"
    return next((name for name, keys in GROUPS.items() if definition.key in keys),
                definition.category or "其他属性")



class DraftEditor:
    def init_editor(self, layout):
        self._past, self._future = [], []
        self._original = None
        self._drafts = {}
        bar = QHBoxLayout()
        self.quality = QComboBox()
        self.quality.addItems(["白装底材", "蓝装", "黄装", "手工装"])
        self.quality.activated.connect(lambda _: self.change_quality(self.quality.currentText()))
        bar.addWidget(self.quality)
        for title, action in [("更换装备", self.choose_item), ("添加词条", self.add_field),
                              ("撤销", self.undo), ("重做", self.redo), ("恢复识别", self.restore)]:
            btn = QPushButton(title)
            btn.clicked.connect(lambda _, fn=action: fn())
            bar.addWidget(btn)
            if title == "添加词条":
                self.add_btn = btn
        layout.addLayout(bar)
        self.editable_table.cellDoubleClicked.connect(
            lambda row, col: self.add_field(row) if col == 0 else None)

    def snapshot(self):
        return (replace(self._analysis, editable=tuple(
            replace(field, recognized=edit.text()) for field, edit in self._rows)),
            {k: combo.currentData() for k, combo in self._state_combos.items()},
            dict(self._drafts))

    def checkpoint(self):
        if self._analysis:
            self._past.append(self.snapshot())
            self._past = self._past[-40:]
            self._future.clear()

    def show_snapshot(self, snap):
        draft, states, self._drafts = snap
        self._render(draft)
        for key, value in states.items():
            combo = self._state_combos.get(key)
            if combo is not None:
                combo.setCurrentIndex(combo.findData(value))
        self._last = self.snapshot()

    def undo(self):
        if self._past and self._analysis:
            self._future.append(self.snapshot())
            self.show_snapshot(self._past.pop())

    def redo(self):
        if self._future and self._analysis:
            self._past.append(self.snapshot())
            self.show_snapshot(self._future.pop())

    def restore(self):
        if self._analysis and self._original:
            self.checkpoint()
            self.show_snapshot((self._original, {}, {}))

    def field_changed(self, *_):
        if self._analysis and hasattr(self, "_last"):
            old = self._last
            self._last = self.snapshot()
            if old != self._last:
                self._past = (self._past + [old])[-40:]
                self._future.clear()

    def remove_field(self, row):
        self.checkpoint()
        draft, states, history = self.snapshot()
        fields = list(draft.editable)
        removed = fields.pop(row)
        if draft.affixes:
            draft = replace(draft, affixes=replace(draft.affixes, matches=tuple(
                m for m in draft.affixes.matches if m.definition.key != removed.key)))
        self.show_snapshot((replace(draft, editable=tuple(fields)), states, history))

    def add_field(self, row=None, choice=None):
        if not self._analysis:
            return
        from ocr_workspace import EditableOCRField, _analysis_fields
        draft, states, history = self.snapshot()
        ident = draft.identity
        fields = list(draft.editable)
        used = {f.key for f in fields}
        matches = list(draft.affixes.matches) if draft.affixes else []
        if row is not None:
            if not any(m.definition.key == fields[row].key for m in matches):
                return
            matches = [m for m in matches if m.definition.key != fields[row].key]
        options = {}
        for f in _analysis_fields(ident, draft.variables, draft.affixes, draft.base)[1]:
            if (f.key not in used and row is None and f.key not in {"damage","throw_damage","durability"}
                    and not (draft.affixes and f.key.startswith("base_skill:"))):
                options[f.label] = (f, None)
        if draft.affixes:
            for d in aff.available(ident.base_name, ident.quality):
                if d.key not in used:
                    options[f"{d.label} · {d.category} [{d.key}]"] = (
                        EditableOCRField(key=d.key, label=d.label, minimum=d.minimum,
                                         maximum=d.maximum, recognized=""), d)
        if not options:
            self.status_label.setText("没有更多可添加的字段。")
            return
        if choice is None:
            groups = {}
            for label, (_, definition) in options.items():
                field=options[label][0]
                group = field_group(definition) if definition else ("底材技能" if field.key.startswith("base_skill:") else "基础信息与模板")
                groups.setdefault(group, []).append(label)
            group = next(iter(groups))
            if len(groups) > 1:
                group, ok = QInputDialog.getItem(self, "添加或替换词条", "选择大类", list(groups), 0, False)
                if not ok:
                    return
            choices = groups[group]
            if group == "底材技能":
                trees = {}
                for key in choices:
                    field, definition = options[key]
                    trees.setdefault(group_for(field.label, definition.key if definition else field.key), []).append(key)
                tree, ok = QInputDialog.getItem(self, "底材技能", "选择技能系", list(trees), 0, False)
                if not ok:
                    return
                choices = trees[tree]
            labels = {}
            for key in choices:
                label = options[key][0].label
                labels[label if label not in labels else key] = key
            label, ok = QInputDialog.getItem(self, "词条", group, sorted(labels), 0, True)
            choice = labels.get(label)
            if not ok or choice not in options:
                return
        field, definition = options[choice]
        if definition:
            matches.append(aff.AffixMatch(definition, None, "", None, "", "", 1, "manual"))
            draft = replace(draft, affixes=replace(draft.affixes, matches=tuple(matches)))
        if row is None:
            fields.append(field)
        else:
            fields[row] = replace(field, recognized="" if fields[row].key in {"amplify_damage", "knockback"} else fields[row].recognized)
        self.checkpoint()
        self.show_snapshot((replace(draft, editable=tuple(fields)), states, history))
        self.editable_table.scrollToBottom()

    def change_quality(self, quality, base=None):
        if not self._analysis:
            return
        from ocr_workspace import analyze_text
        draft = self.snapshot()[0]
        old = draft.identity
        base = base or old.base_name
        if not base:
            self.status_label.setText("请先用“更换装备”选择底材。")
            return
        self.checkpoint()
        self._drafts[old.base_name, "白装底材" if old.category == "白装底材" else old.quality] = draft
        white = quality == "白装底材"
        ident = replace(old, subject=base, base_name=base, candidates=(), quality=quality,
                        category=quality if white else "魔法装备", unresolved=False,
                        quality_color="", evidence=("用户选择",))
        target = self._drafts.get((base, quality)) or analyze_text(draft.ocr, ident)
        # Preserve edits by semantic key, including explicitly added affixes.
        if not old.candidates and old.base_name == base:
            values = {f.key: f.recognized for f in draft.editable}
            fresh = list(target.editable)
            if target.affixes and draft.affixes:
                choices = {d.key: d for d in aff.available(base, quality)}
                matches = list(target.affixes.matches)
                for m in draft.affixes.matches:
                    key = m.definition.key
                    if key in choices and not any(f.key == key for f in fresh):
                        d = choices[key]
                        matches.append(replace(m, definition=d))
                        fresh.append(replace(next(f for f in draft.editable if f.key == key),
                                             minimum=d.minimum, maximum=d.maximum))
                target = replace(target, affixes=replace(target.affixes, matches=tuple(matches)))
            target = replace(target, editable=tuple(replace(f, recognized=values.get(f.key, f.recognized))
                                                    for f in fresh))
        self._render(target)
        self.status_label.setText("已按新类别检查词条，未兼容的编辑保留在原类别。可撤销。")

    def choose_item(self):
        if not self._analysis:
            return
        from ocr_workspace import analyze_text
        groups = {"底材 / 蓝黄白装": ids.BASES, "暗金": ids.UNIQUES,
                  "套装": ids.SETS, "符文之语": ids.RUNEWORDS}
        group, ok = QInputDialog.getItem(self, "更换装备", "选择模板，原编辑可撤销", list(groups), 0, False)
        if not ok:
            return
        def pick(rows):
            names = {r.name + (" · " + getattr(r, "base_name", "") if getattr(r, "base_name", "") else "")
                     + (" [" + r.key + "]" if getattr(r, "key", "") else ""): r for r in rows}
            if not names:
                return
            name, ok = QInputDialog.getItem(self, "更换装备", "输入名称并选择列表中的项目", sorted(names), 0, True)
            return names.get(name) if ok else None
        entry = pick(groups[group])
        if not entry:
            return
        if group.startswith("底材"):
            quality, ok = QInputDialog.getItem(self, "装备品质", entry.name,
                                              ["白装底材", "蓝装", "黄装", "手工装"], 0, False)
            if ok:
                self.change_quality(quality, entry.name)
            return
        base = entry.base_name
        if group == "符文之语":
            selection = pick(b for b in ids.BASES if ids._runeword_base_compatible(entry, b))
            if not selection:
                return
            base = selection.name
        self.checkpoint()
        candidate = ids.IdentityCandidate(entry.name, group, 1, ("手动",), entry.key)
        identity = replace(self._analysis.identity, subject=entry.name, category=group,
                           quality=group, base_name=base, candidates=(candidate,),
                           unresolved=False, confidence=1, evidence=("手动",))
        self._render(analyze_text(self._analysis.ocr, identity))

    def field_limits(self, field):
        if getattr(self._analysis.states, "item_key", "") == "griffons-eye":
            import griffon
            state = self._state_combos.get("inlaid")
            if state is not None:
                return griffon.bounds(field.key,field.minimum,field.maximum,state.currentData())
        return field.minimum, field.maximum

    def confirmed_values(self):
        values, invalid = {}, []
        self.pending_fields = set()
        random_keys = {m.definition.key for m in getattr(self._analysis.affixes, "matches", ())}
        for field, edit in self._rows:
            text = edit.text().strip()
            if not text:
                continue
            if field.key in {"amplify_damage", "knockback"}:
                values[field.key] = "1"
                continue
            if field.key == "sockets" and (not re.fullmatch("[0-6]", text) or
                    int(text) > int((base_info._base_row(self._analysis.identity.base_name)
                                     or {}).get("max_sockets") or 6)):
                invalid.append(field.label)
                continue
            if field.minimum is not None:
                nums = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)(?:[–~](\d+(?:\.\d+)?))?", text)
                low, high = self.field_limits(field)
                if (not nums or not low <= float(nums[1]) <= float(nums[2] or nums[1]) <= high
                        or (nums[2] and not self._analysis.affixes)):
                    invalid.append(field.label)
                    if field.key in random_keys:
                        self.pending_fields.add(field.key)
                    continue
            elif field.key == "form" and text not in ("有形", "有型", "无形"):
                invalid.append(field.label)
                continue
            elif field.key != "form" and not re.fullmatch(r"[+-]?\d+(?:\.\d+)?(?:[-–~/]\d+)?", text):
                invalid.append(field.label)
                continue
            values[field.key] = text
        if invalid and QMessageBox.question(self, "请核对异常数值",
                "以下字段超范围或格式异常。继续将保留可选词条并留空数值，其他异常值将跳过。是否继续？\n" + "、".join(invalid),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return None
        return values
