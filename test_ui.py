from __future__ import annotations

import os
import re
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["D2R_PRICE_DISABLE_STARTUP_VERIFY"] = "1"

from PySide6.QtCore import QEvent, QEventLoop, QPoint, Qt, QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QLabel,
    QLineEdit,
    QTreeWidgetItemIterator,
)

import core  # noqa: E402
import base_info  # noqa: E402
import blue_accessory_query  # noqa: E402
import blue_armor_query  # noqa: E402
import blue_helmet_query  # noqa: E402
import blue_weapon_query  # noqa: E402
import claw_query  # noqa: E402
import yellow_accessory_query  # noqa: E402
import blue_jewel_query  # noqa: E402
import currency_query  # noqa: E402
import crafted_query  # noqa: E402
import grand_charm_query  # noqa: E402
import item_identity  # noqa: E402
import item_affixes  # noqa: E402
import item_states  # noqa: E402
import item_variables  # noqa: E402
import rare_jewel_query  # noqa: E402
import small_charm_query  # noqa: E402
import ui  # noqa: E402


class DesktopUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.window = ui.MainWindow()
        self.window.show()
        self.app.processEvents()

    def tearDown(self) -> None:
        worker = getattr(self.window, "worker", None)
        if worker is not None and worker.isRunning():
            worker.requestInterruption()
            worker.wait(5000)
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def visible_equipment(self) -> list[str]:
        slugs = []
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            payload = node.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, dict) and payload.get("kind") == "equipment":
                slugs.append(payload["slug"])
            iterator += 1
        return slugs

    def test_search_prunes_unrelated_fixed_query_entries(self):
        self.window.search_edit.setText("项链")
        self.window._populate_tree()
        self.app.processEvents()
        labels = {}
        for index in range(self.window.tree.topLevelItemCount()):
            root = self.window.tree.topLevelItem(index)
            if not root.text(0).startswith("装备道具"):
                continue
            for child_index in range(root.childCount()):
                child = root.child(child_index)
                labels[
                    re.sub(r"（\d+）$", "", child.text(0))
                ] = child.text(0)
        self.assertEqual(labels["暗金"], "暗金（13）")
        self.assertEqual(labels["套装"], "套装（1）")
        self.assertEqual(labels["蓝色魔法装备"], "蓝色魔法装备（1）")
        self.assertEqual(labels["黄色亮金装备"], "黄色亮金装备（1）")
        self.assertEqual(labels["橙色手工"], "橙色手工（1）")
        self.assertNotIn("护身符", labels)
        self.assertNotIn("珠宝", labels)
        equipment_count = 0
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload = iterator.value().data(
                0,
                Qt.ItemDataRole.UserRole,
            )
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "equipment"
            ):
                equipment_count += 1
            iterator += 1
        self.assertEqual(equipment_count, 13)

        for needle, absent in (
            ("戒指", ("护身符", "珠宝")),
            ("护身符", ("蓝色魔法装备", "黄色亮金装备", "橙色手工", "珠宝")),
            ("珠宝", ("护身符", "黄色亮金装备", "橙色手工")),
        ):
            self.window.search_edit.setText(needle)
            self.window._populate_tree()
            self.app.processEvents()
            visible = {
                re.sub(r"（\d+）$", "", self.window.tree.topLevelItem(i).child(j).text(0))
                for i in range(self.window.tree.topLevelItemCount())
                if self.window.tree.topLevelItem(i).text(0).startswith("装备道具")
                for j in range(self.window.tree.topLevelItem(i).childCount())
            }
            for label in absent:
                self.assertNotIn(label, visible, needle)

    def test_live_equipment_queries_pass_selected_realm_to_workers(self):
        cases = (
            (
                "blue_accessory",
                "BlueAccessoryQueryWorker",
                lambda: self.window.show_blue_accessory("amulet"),
                self.window.start_blue_accessory_query,
            ),
            (
                "blue_armor",
                "BlueArmorQueryWorker",
                lambda: self.window.show_blue_armor("body"),
                self.window.start_blue_armor_query,
            ),
            (
                "blue_helmet",
                "BlueHelmetQueryWorker",
                lambda: self.window.show_blue_helmet("circlet"),
                self.window.start_blue_helmet_query,
            ),
            (
                "blue_weapon",
                "BlueWeaponQueryWorker",
                lambda: self.window.show_blue_weapon("剑"),
                self.window.start_blue_weapon_query,
            ),
            (
                "yellow_accessory",
                "YellowAccessoryQueryWorker",
                lambda: self.window.show_yellow_accessory("ring"),
                self.window.start_yellow_accessory_query,
            ),
            (
                "crafted",
                "CraftedQueryWorker",
                lambda: self.window.show_crafted("ring"),
                self.window.start_yellow_accessory_query,
            ),
        )
        selected = self.window.realm_combo.currentData() or {}
        for label, worker_name, prepare, start in cases:
            with self.subTest(label=label):
                self.window.worker = None
                prepare()
                worker = MagicMock()
                worker.isRunning.return_value = False
                with patch.object(
                    ui,
                    worker_name,
                    return_value=worker,
                ) as worker_class:
                    start()
                settings = worker_class.call_args.args[0]
                self.assertEqual(
                    settings.season,
                    selected.get("season", ""),
                )
                self.assertEqual(
                    settings.mode,
                    selected.get("mode", ""),
                )
                self.assertEqual(
                    settings.version,
                    selected.get("version", ""),
                )

    def test_tree_row_click_toggles_expansion(self):
        branch = self.window.tree.topLevelItem(0)
        self.assertGreater(branch.childCount(), 0)
        branch.setExpanded(False)
        self.window.tree.scrollToItem(branch)
        self.app.processEvents()
        position = self.window.tree.visualItemRect(branch).center()
        self.assertNotEqual(position, QPoint())

        QTest.mouseClick(
            self.window.tree.viewport(),
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            position,
        )
        self.app.processEvents()
        self.assertTrue(branch.isExpanded())

        QTest.mouseClick(
            self.window.tree.viewport(),
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            position,
        )
        self.app.processEvents()
        self.assertFalse(branch.isExpanded())

    def test_ocr_button_is_integrated_and_opens_workspace(self):
        self.assertEqual(self.window.ocr_button.text(), "截图识别")
        self.window.open_ocr_tester()
        self.assertIsNotNone(self.window.ocr_workspace)
        self.assertIs(
            self.window.content_stack.currentWidget(),
            self.window.ocr_workspace,
        )
        self.assertEqual(
            self.window.ocr_workspace.apply_button.text(),
            "带入查价设置",
        )
        self.assertEqual(
            self.window.ocr_workspace.manual_button.text(),
            "装备识别错误，手动查找",
        )

    def test_ocr_unique_variables_can_be_applied_to_main_window(self):
        lines = (
            "雷击",
            "女族长标枪",
            "+4 标枪和长矛技能",
            "+200% 强化伤害",
            "+15% 提高攻击速度",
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
        self.window.apply_ocr_result({
            "identity": identity,
            "variables": variables,
            "states": states,
            "values": {
                "标枪和长矛技能(仅限亚马逊)": "3",
                "强化伤害": "190",
            },
        })
        self.assertEqual(self.window.current_slug, "thunderstroke")
        skill_inputs = self.window.variable_inputs[
            "标枪和长矛技能(仅限亚马逊)"
        ]
        damage_inputs = self.window.variable_inputs["强化伤害"]
        self.assertEqual(skill_inputs[0].text(), "3")
        self.assertEqual(skill_inputs[1].text(), "3")
        self.assertEqual(damage_inputs[0].text(), "190")
        self.assertEqual(damage_inputs[1].text(), "190")

    def test_ocr_white_barbarian_helm_opens_existing_query_page(self):
        lines = (
            "物",
            "颚骨帽|普",
            "防御:14",
            "耐久度(DUR): 21 / 25",
            "+1 至战斗指挥(仅限野蛮人)",
            "+3 至战斗号令(仅限野蛮人)",
            "+2 至增强速度",
            "镶孔(3)",
        )
        identity = item_identity.identify_lines(
            lines,
            colors=[
                "yellow", "neutral", "blue", "orange",
                "blue", "blue", "blue", "blue",
            ],
        )
        base = base_info.extract_base_info(
            identity.base_name,
            lines,
            base_line=identity.base_line,
        )
        values = {
            field.key: field.value
            for field in base.fields
            if field.value
        }
        self.window.apply_ocr_result({
            "identity": identity,
            "values": values,
        })
        self.assertEqual(self.window.current_mode, "barbarian_helmet")
        self.assertIs(
            self.window.content_stack.currentWidget(),
            self.window.barbarian_helmet_page,
        )
        self.assertEqual(
            self.window.barbarian_socket_combo.currentData(),
            "天然3孔",
        )
        self.assertTrue(self.window.barbarian_bc_check.isChecked())
        self.assertFalse(self.window.barbarian_fi_check.isChecked())

    def test_ocr_white_thunder_maul_selects_exact_weapon_base(self):
        lines = (
            "雷霆重鎚|精【★極品底材★】",
            "雙手傷害:49-270點",
            "耐久度:31/31",
            "【ETH】無形(無法修復),鑲孔(5)",
        )
        identity = item_identity.identify_lines(lines)
        base = base_info.extract_base_info(
            identity.base_name,
            lines,
            base_line=identity.base_line,
        )
        values = {
            field.key: field.value
            for field in base.fields
            if field.value
        }
        self.window.apply_ocr_result({
            "identity": identity,
            "values": values,
        })
        self.assertEqual(self.window.current_mode, "selected_weapon")
        self.assertEqual(
            self.window.selected_weapon_kind,
            "钉头锤",
        )
        self.assertEqual(
            self.window.selected_base_combo.currentData(),
            "7gm",
        )
        self.assertEqual(
            self.window.selected_form_combo.currentData(),
            "无形",
        )
        self.assertTrue(self.window.selected_socket_checks[5].isChecked())

    def test_ocr_dark_charm_and_currency_are_applied(self):
        torch_lines = (
            "地狱火炬",
            "大型护身符",
            "+3 刺客技能",
            "+20 全属性",
        )
        torch = item_identity.identify_lines(
            torch_lines,
            colors=["yellow", "neutral", "blue", "blue"],
        )
        self.window.apply_ocr_result({
            "identity": torch,
            "values": {},
        })
        self.assertEqual(self.window.current_slug, "hellfire-torch")
        self.assertEqual(self.window.current_mode, "equipment")

        currency = item_identity.identify_lines(["33号符文"])
        self.window.apply_ocr_result({
            "identity": currency,
            "lines": ("33号符文",),
            "values": {},
        })
        self.assertEqual(self.window.current_mode, "currency")
        self.assertEqual(
            self.window.current_currency_key,
            "符文::33号符文",
        )

    def test_ocr_runeword_applies_base_and_variables(self):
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
            colors=["blue", "neutral", "blue", "blue", "blue", "blue", "blue"],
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
        self.window.apply_ocr_result({
            "identity": identity,
            "variables": variables,
            "base": base,
            "values": base.normalized,
        })
        self.assertEqual(self.window.current_mode, "shield_runeword")
        self.assertEqual(self.window.current_runeword_key, "spirit")
        self.assertEqual(
            self.window.runeword_base_combo.currentData(),
            "pab",
        )
        self.assertEqual(
            self.window.runeword_res_min_edit.text(),
            "45",
        )
        self.assertEqual(
            self.window.runeword_variable_inputs["mana"][0].text(),
            "89",
        )

    def test_ocr_small_charm_opens_page_and_adds_both_affixes(self):
        lines = (
            "海蛇之小型护身符",
            "小型护身符",
            "7% 更佳机会取得魔法物品",
            "4 所有抗性",
        )
        identity = item_identity.identify_lines(
            lines,
            colors=["blue", "neutral", "blue", "blue"],
        )
        affixes = item_affixes.extract_affixes(
            identity.base_name,
            lines,
            quality=identity.quality,
            base_line=identity.base_line,
        )
        self.window.apply_ocr_result({
            "identity": identity,
            "affixes": affixes,
            "values": {},
        })
        self.assertEqual(self.window.current_mode, "small_charm_blue")
        self.assertIn(
            "magic_find",
            self.window.small_charm_condition_widgets,
        )
        self.assertIn(
            "all_resistance",
            self.window.small_charm_condition_widgets,
        )

    def test_ocr_magic_pages_route_and_add_conditions(self):
        cases = (
            (
                ("风暴之环", "戒指", "+10% 快速施法", "+20 生命"),
                ("blue", "neutral", "blue", "blue"),
                "blue_accessory",
            ),
            (
                ("珠宝匠之灰幕寿衣", "灰幕寿衣", "防御:500", "+80 生命", "4孔"),
                ("blue", "neutral", "blue", "blue", "blue"),
                "blue_armor",
            ),
            (
                ("工匠之权冠", "权冠", "+20% 快速施法", "3孔"),
                ("blue", "neutral", "blue", "blue"),
                "blue_helmet",
            ),
            (
                (
                    "工匠之水晶剑",
                    "水晶剑",
                    "+40% 增强伤害",
                    "+15% 提高攻击速度",
                    "3孔",
                ),
                ("blue", "neutral", "blue", "blue", "blue"),
                "blue_weapon",
            ),
            (
                (
                    "风暴之环",
                    "戒指",
                    "+10% 快速施法",
                    "+20 生命",
                    "+30 火焰抗性",
                ),
                ("yellow", "neutral", "blue", "blue", "blue"),
                "yellow_accessory",
            ),
            (
                (
                    "血术之戒",
                    "戒指",
                    "+10% 快速施法",
                    "+20 生命",
                ),
                ("orange", "neutral", "blue", "blue"),
                "crafted",
            ),
            (
                (
                    "红宝石之珠宝",
                    "珠宝",
                    "+15% 提高攻击速度",
                    "+40% 强化伤害",
                ),
                ("blue", "neutral", "blue", "blue"),
                "blue_jewel",
            ),
            (
                (
                    "血色珠宝",
                    "珠宝",
                    "+15% 提高攻击速度",
                    "+40% 强化伤害",
                ),
                ("yellow", "neutral", "blue", "blue"),
                "rare_jewel",
            ),
        )
        for lines, colors, expected_mode in cases:
            identity = item_identity.identify_lines(lines, colors=colors)
            affixes = item_affixes.extract_affixes(
                identity.base_name,
                lines,
                quality=identity.quality,
                base_line=identity.base_line,
            )
            self.window.apply_ocr_result({
                "identity": identity,
                "affixes": affixes,
                "values": {},
            })
            self.assertEqual(
                self.window.current_mode,
                expected_mode,
                lines[0],
            )
            widgets = (
                self.window.blue_accessory_condition_widgets
                if expected_mode == "blue_accessory"
                else self.window.blue_armor_condition_widgets
                if expected_mode == "blue_armor"
                else self.window.blue_helmet_condition_widgets
                if expected_mode == "blue_helmet"
                else self.window.blue_weapon_condition_widgets
                if expected_mode == "blue_weapon"
                else self.window.blue_jewel_condition_widgets
                if expected_mode == "blue_jewel"
                else self.window.rare_jewel_condition_widgets
                if expected_mode == "rare_jewel"
                else self.window.yellow_accessory_condition_widgets
            )
            self.assertTrue(widgets, lines[0])

        gc_lines = (
            "术法之超大护身符",
            "超大护身符",
            "+1 火焰系技能（法师）",
            "+45 生命",
        )
        gc_identity = item_identity.identify_lines(
            gc_lines,
            colors=["blue", "neutral", "blue", "blue"],
        )
        gc_affixes = item_affixes.extract_affixes(
            gc_identity.base_name,
            gc_lines,
            quality=gc_identity.quality,
            base_line=gc_identity.base_line,
        )
        self.window.apply_ocr_result({
            "identity": gc_identity,
            "affixes": gc_affixes,
            "values": {},
        })
        self.assertEqual(self.window.current_mode, "grand_charm_blue")
        self.assertIn(
            "sorceress_fire",
            self.window.grand_charm_condition_widgets,
        )

    def test_ocr_user_fire_skill_grand_charm_recognizes_both_affixes(self):
        lines = (
            "续命之燃烧",
            "特咒符 GC",
            "放在物品栏里以享受加成",
            "需要等级：42",
            "+1 火系法术（仅限巫师）",
            "◆+22 生命(Life)",
        )
        identity = item_identity.identify_lines(
            lines,
            colors=[
                "blue", "blue", "neutral",
                "neutral", "blue", "blue",
            ],
        )
        affixes = item_affixes.extract_affixes(
            identity.base_name,
            lines,
            quality=identity.quality,
            base_line=identity.base_line,
        )
        self.window.apply_ocr_result({
            "identity": identity,
            "affixes": affixes,
            "values": {},
        })
        self.assertEqual(self.window.current_mode, "grand_charm_blue")
        self.assertIn(
            "sorceress_fire",
            self.window.grand_charm_condition_widgets,
        )
        self.assertIn(
            "life",
            self.window.grand_charm_condition_widgets,
        )
        fire = self.window.grand_charm_condition_widgets[
            "sorceress_fire"
        ]
        life = self.window.grand_charm_condition_widgets["life"]
        self.assertEqual(fire[1].text(), "1")
        self.assertEqual(life[1].text(), "22")

    def test_ocr_other_white_page_groups_route_to_exact_base(self):
        cases = (
            (
                "白骨面甲",
                ("白骨面甲", "防御:180", "+10% 强化防御"),
                "helmet",
                self.window.helmet_base_combo,
                "uh9",
            ),
            (
                "灰幕寿衣",
                ("灰幕寿衣", "防御:500", "4孔"),
                "character_body_armor",
                self.window.character_body_base_combo,
                "uui",
            ),
            (
                "神圣小盾",
                ("神圣小盾", "防御:150", "+45 所有抗性", "4孔"),
                "paladin_shield",
                self.window.paladin_shield_base_combo,
                "pab",
            ),
            (
                "大院长之弓",
                ("大院长之弓", "+3 弓和十字弓技能", "+3 攻击准确率", "4孔"),
                "bow_elite",
                self.window.bow_base_combo,
                "amc",
            ),
            (
                "巨神戟",
                ("巨神戟", "无形", "+10% 强化伤害", "4孔"),
                "polearm_elite",
                self.window.polearm_base_combo,
                "7vo",
            ),
        )
        for base_name, lines, expected_mode, combo, code in cases:
            identity = item_identity.identify_lines(lines)
            base = base_info.extract_base_info(
                base_name,
                lines,
                base_line=0,
            )
            self.window.apply_ocr_result({
                "identity": identity,
                "base": base,
                "values": base.normalized,
            })
            self.assertEqual(self.window.current_mode, expected_mode)
            self.assertEqual(combo.currentData(), code, base_name)

    def test_condition_remove_button_uses_unified_cross_style(self):
        editor = ui.SkillConditionEditor(("测试技能",))
        self.assertTrue(editor.add_skill("测试技能"))
        button = editor.rows[0]["remove_button"]
        self.assertEqual(button.objectName(), "conditionRemoveButton")
        self.assertEqual(button.text(), "×")
        self.assertEqual(button.size().width(), 28)
        self.assertEqual(button.size().height(), 28)
        self.assertEqual(button.toolTip(), "删除此词条")

        button.click()
        self.app.processEvents()
        self.assertEqual(editor.rows, [])
        editor.deleteLater()

    def test_all_white_base_socket_filters_start_unchecked(self):
        single_checks = (
            self.window.body_socket_0_check,
            self.window.body_socket_3_check,
            self.window.body_socket_4_check,
            self.window.character_body_socket_0_check,
            self.window.character_body_socket_3_check,
            self.window.character_body_socket_4_check,
            self.window.monarch_socket_0_check,
            self.window.monarch_socket_3_check,
            self.window.monarch_socket_4_check,
            self.window.paladin_socket_0_check,
            self.window.paladin_socket_3_check,
            self.window.paladin_socket_4_check,
            self.window.wand_socket_0_check,
            self.window.wand_socket_2_check,
            self.window.scepter_socket_0_check,
            self.window.scepter_socket_4_check,
            self.window.scepter_socket_5_check,
            self.window.dagger_socket_0_check,
            self.window.dagger_socket_3_check,
            self.window.claw_socket_0_check,
            self.window.claw_socket_3_check,
        )
        checkbox_groups = (
            self.window.bow_socket_checks,
            self.window.polearm_socket_checks,
            self.window.selected_socket_checks,
            self.window.small_scepter_socket_checks,
        )
        for checkbox in (*single_checks, *(
            checkbox
            for group in checkbox_groups
            for checkbox in group
        )):
            with self.subTest(checkbox=checkbox.text()):
                self.assertFalse(checkbox.isChecked())

    def test_all_numeric_range_inputs_share_compact_gray_layout(self):
        self.window.resize(1500, 900)
        self.window.show_character_body_search()
        self.app.processEvents()
        range_edits = [
            edit
            for edit in self.window.findChildren(QLineEdit)
            if edit.property("range_value")
        ]
        self.assertGreater(len(range_edits), 20)
        for edit in range_edits:
            with self.subTest(edit=edit.objectName() or edit.placeholderText()):
                self.assertEqual(edit.width(), 88)
                self.assertEqual(
                    edit.palette().color(
                        edit.palette().ColorRole.PlaceholderText
                    ).name(),
                    "#948c81",
                )

        separators = [
            label
            for label in self.window.findChildren(QLabel)
            if label.text() == "–"
        ]
        self.assertGreater(len(separators), 20)
        self.assertTrue(all(
            label.objectName() == "rangeSeparator"
            and label.width() == 16
            for label in separators
        ))
        minimum = self.window.character_body_ed_min_edit
        maximum = self.window.character_body_ed_max_edit
        self.assertLess(
            maximum.mapTo(
                self.window,
                maximum.rect().topLeft(),
            ).x()
            - minimum.mapTo(
                self.window,
                minimum.rect().topLeft(),
            ).x(),
            130,
        )

    def test_runeword_pages_refresh_footer_status(self):
        cases = (
            ("spirit", self.window.show_shield_runeword, "符文之语 · 副手 · 精神"),
            ("delirium", self.window.show_helmet_runeword, "符文之语 · 头盔 · 迷狂"),
            ("enigma", self.window.show_body_runeword, "符文之语 · 衣服 · 谜团"),
            ("grief", self.window.show_weapon_runeword, "符文之语 · 武器 · 悔恨"),
        )
        for key, show, expected in cases:
            with self.subTest(key=key):
                show(key)
                self.app.processEvents()
                self.assertEqual(self.window.footer_status.text(), expected)

    def test_colloquial_search_finds_both_sunder_versions(self):
        self.window.search_edit.setText("破火")
        self.app.processEvents()
        self.assertEqual(
            set(self.visible_equipment()),
            {"latent-flame-rift", "renewed-flame-rift"},
        )

        self.window.search_edit.clear()
        self.window.search_edit.setText("新冰珠")
        self.app.processEvents()
        self.assertEqual(
            self.visible_equipment(),
            ["protectors-frost"],
        )

    def test_shield_category_aliases_keep_both_white_entries_visible(self):
        for needle, expected_kind in (
            ("骑士盾", "paladin_shield"),
            ("统治者大盾", "monarch_shield"),
            ("白统盾", "monarch_shield"),
            ("术士宝典", "warlock_book"),
            ("尿壶", "necro_head"),
        ):
            with self.subTest(needle=needle):
                self.window.search_edit.setText(needle)
                self.app.processEvents()
                kinds = set()
                iterator = QTreeWidgetItemIterator(self.window.tree)
                while iterator.value():
                    payload = iterator.value().data(
                        0,
                        Qt.ItemDataRole.UserRole,
                    )
                    if isinstance(payload, dict):
                        kinds.add(payload.get("kind"))
                    iterator += 1
                self.assertIn(expected_kind, kinds)
        self.window.search_edit.clear()

    def test_quality_buttons_filter_every_visible_item(self):
        for grade in ("普通", "扩展", "精华"):
            self.window.set_quality_filter(grade)
            self.app.processEvents()
            visible = self.visible_equipment()
            self.assertTrue(visible, grade)
            self.assertTrue(all(
                core.ITEMS_BY_SLUG[slug]["grade"] == grade
                for slug in visible
                if core.ITEMS_BY_SLUG[slug]["slot"]
                not in {"UGC", "ULC", "USC", "镶嵌物"}
            ), grade)
        self.window.set_quality_filter("")

    def test_quality_buttons_filter_white_base_tree(self):
        self.window.set_quality_filter("普通")
        self.app.processEvents()
        white_node = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            if iterator.value().text(0) == "白色底材":
                white_node = iterator.value()
                break
            iterator += 1
        self.assertIsNotNone(white_node)

        weapon_group = white_node.child(0)
        axe_group = next(
            weapon_group.child(i)
            for i in range(weapon_group.childCount())
            if weapon_group.child(i).text(0) == "斧（精选）"
        )
        self.assertEqual(
            [axe_group.child(i).text(0) for i in range(axe_group.childCount())],
            ["其他（10）"],
        )
        sword_group = next(
            weapon_group.child(i)
            for i in range(weapon_group.childCount())
            if weapon_group.child(i).text(0) == "剑（精选）"
        )
        self.assertEqual(
            [sword_group.child(i).text(0) for i in range(sword_group.childCount())],
            ["水晶剑", "其他（13）"],
        )
        bow_group = next(
            weapon_group.child(i)
            for i in range(weapon_group.childCount())
            if weapon_group.child(i).text(0) == "职业弓（亚马逊）"
        )
        self.assertEqual(
            [bow_group.child(i).text(0) for i in range(bow_group.childCount())],
            ["其他（10）"],
        )

        helmet_group = next(
            white_node.child(i)
            for i in range(white_node.childCount())
            if white_node.child(i).text(0) == "头盔"
        )
        helmet_labels = {
            helmet_group.child(i).text(0)
            for i in range(helmet_group.childCount())
        }
        self.assertNotIn("通用头盔（精华）", helmet_labels)
        self.assertIn("野蛮人头盔（5BO）", helmet_labels)
        self.assertIn("德鲁伊头盔（试验）", helmet_labels)
        self.window.set_quality_filter("")

    def test_quality_filter_preserves_expanded_base_paths(self):
        def find_node(label: str, parent=None):
            iterator = QTreeWidgetItemIterator(
                parent or self.window.tree
            )
            while iterator.value():
                node = iterator.value()
                if node.text(0) == label:
                    return node
                iterator += 1
            return None

        white = find_node("白色底材")
        weapon = next(
            white.child(i)
            for i in range(white.childCount())
            if white.child(i).text(0) == "武器"
        )
        axe = next(
            weapon.child(i)
            for i in range(weapon.childCount())
            if weapon.child(i).text(0) == "斧（精选）"
        )
        axe_other = next(
            axe.child(i)
            for i in range(axe.childCount())
            if axe.child(i).text(0).startswith("其他")
        )
        white.setExpanded(True)
        weapon.setExpanded(True)
        axe.setExpanded(True)
        axe_other.setExpanded(True)

        self.window.set_quality_filter("扩展")
        self.app.processEvents()
        white = find_node("白色底材")
        weapon = next(
            white.child(i)
            for i in range(white.childCount())
            if white.child(i).text(0) == "武器"
        )
        axe = next(
            weapon.child(i)
            for i in range(weapon.childCount())
            if weapon.child(i).text(0) == "斧（精选）"
        )
        axe_other = next(
            axe.child(i)
            for i in range(axe.childCount())
            if axe.child(i).text(0).startswith("其他")
        )
        self.assertTrue(white.isExpanded())
        self.assertTrue(weapon.isExpanded())
        self.assertTrue(axe.isExpanded())
        self.assertTrue(axe_other.isExpanded())
        self.window.set_quality_filter("")

    def test_quality_filter_does_not_jump_to_unrelated_selected_item(self):
        self.window.show_item("griffons-eye")
        self.assertEqual(self.window.current_slug, "griffons-eye")
        self.window.set_quality_filter("扩展")
        self.app.processEvents()
        self.assertEqual(self.window.current_slug, "griffons-eye")
        self.assertEqual(self.window.current_mode, "equipment")
        self.assertIsNone(self.window.tree.currentItem())

    def test_interface_uses_shared_shell_and_action_styles(self):
        self.assertEqual(
            self.window.centralWidget().objectName(),
            "appRoot",
        )
        self.assertIsNotNone(
            self.window.findChild(ui.QWidget, "sidePanel")
        )
        self.assertIsNotNone(
            self.window.findChild(ui.QFrame, "topBar")
        )
        self.assertIsNotNone(
            self.window.findChild(ui.QFrame, "detailHeader")
        )
        self.assertGreaterEqual(
            self.window.findChild(ui.QWidget, "sidePanel").minimumWidth(),
            360,
        )
        self.assertEqual(self.window.tree.columnWidth(1), 86)
        self.assertEqual(
            self.window.tree.header().sectionResizeMode(1),
            ui.QHeaderView.ResizeMode.Fixed,
        )
        self.assertEqual(
            len(self.window.findChildren(ui.QFrame, "runewordGroup")),
            4,
        )
        self.assertEqual(
            len(self.window.findChildren(ui.QFrame, "runewordBaseBlock")),
            4,
        )
        self.assertEqual(
            len(self.window.findChildren(ui.QFrame, "runewordVariableBlock")),
            4,
        )
        self.assertEqual(
            len(self.window.findChildren(ui.QFrame, "runewordFixedBlock")),
            4,
        )
        for group in self.window.findChildren(ui.QFrame, "runewordGroup"):
            self.assertIsNotNone(
                group.findChild(ui.QFrame, "runewordVariableBlock")
            )
            self.assertIsNotNone(
                group.findChild(ui.QFrame, "runewordFixedBlock")
            )
        self.assertFalse(any(
            label.text().strip() == "数据源"
            for label in self.window.findChildren(ui.QLabel)
        ))
        self.assertFalse(any(
            "本地历史样本" in combo.itemText(index)
            for combo in self.window.findChildren(ui.QComboBox)
            for index in range(combo.count())
        ))
        self.assertFalse(any(
            button.text().strip() == "测试 DD373"
            for button in self.window.findChildren(ui.QPushButton)
        ))
        self.assertTrue(self.window.verify_button.isHidden())

    def test_startup_without_session_starts_verification(self):
        self.window._cookie_header = ""
        with patch.object(
            self.window,
            "open_verification_dialog",
        ) as verify:
            self.window._check_startup_session()
            self.app.processEvents()
        verify.assert_called_once()
        query_buttons = [
            button
            for button in self.window.findChildren(ui.QPushButton)
            if button.text().strip() == "开始查价"
        ]
        cancel_buttons = [
            button
            for button in self.window.findChildren(ui.QPushButton)
            if button.text().strip() == "取消"
        ]
        self.assertTrue(query_buttons)
        self.assertTrue(cancel_buttons)
        self.assertTrue(all(
            button.objectName() == "primaryButton"
            for button in query_buttons
        ))
        self.assertTrue(all(
            button.objectName() == "cancelButton"
            for button in cancel_buttons
        ))
        self.assertTrue(all(
            button.cursor().shape() == Qt.CursorShape.PointingHandCursor
            for button in query_buttons + cancel_buttons
        ))

        self.window.show_blue_weapon("弓")
        self.app.processEvents()
        self.assertEqual(self.window.detail_title.text(), "蓝色魔法武器 · 弓")
        self.assertTrue(self.window.blue_weapon_title.isHidden())
        self.assertTrue(self.window.blue_weapon_meta.isHidden())

        self.window.show_item("griffons-eye")
        self.app.processEvents()
        numeric_edits = self.window.variable_inputs[
            "-敌人的闪电抗性"
        ]
        self.assertTrue(all(
            edit.maximumWidth() == 88
            for edit in numeric_edits
        ))
        self.assertLessEqual(
            numeric_edits[1].geometry().left()
            - (numeric_edits[0].geometry().right() + 1),
            30,
        )

    def test_variable_and_mutex_inputs_produce_query_ranges(self):
        self.window.show_item("renewed-bone-break")
        self.app.processEvents()
        self.assertEqual(len(self.window.mutex_combos), 5)
        labels = {
            label.text()
            for label in self.window.findChildren(ui.QLabel)
        }
        self.assertTrue(any(
            "区间变量请在下方互斥词条组中填写" in text
            for text in labels
        ))

        damage_combo = self.window.mutex_combos[0]
        self.assertIn("强化伤害", damage_combo.itemText(0))
        self.assertIn("敌人的物理伤害抗性", damage_combo.itemText(0))
        damage_combo.setCurrentIndex(1)
        self.app.processEvents()
        container, low, high = self.window.mutex_value_inputs[
            id(damage_combo)
        ]
        self.assertTrue(container.isVisibleTo(self.window))
        low.setText("90")
        high.setText("100")

        settings = self.window._collect_settings()
        self.assertIn("强化伤害", settings.mutex)
        self.assertEqual(settings.ranges["强化伤害"], (90.0, 100.0))

        self.window.show_item("griffons-eye")
        self.app.processEvents()
        labels = {
            label.text()
            for label in self.window.findChildren(ui.QLabel)
        }
        self.assertNotIn("我的值", labels)
        self.assertEqual(
            len(self.window.variable_inputs["-敌人的闪电抗性"]),
            2,
        )
        low, high = self.window.variable_inputs["-敌人的闪电抗性"]
        low.setText("18")
        high.setText("")
        settings = self.window._collect_settings()
        self.assertEqual(settings.ranges["-敌人的闪电抗性"], (18.0, 20.0))

    def test_harlequin_crest_defense_input_follows_selected_form(self):
        self.window.show_item("harlequin-crest")
        self.app.processEvents()
        self.assertIn("防御", self.window.variable_inputs)
        low, high = self.window.variable_inputs["防御"]
        self.assertEqual(low.placeholderText(), "98")
        self.assertEqual(high.placeholderText(), "211")

        form_combo = self.window.state_combos["形态"]
        tangible_index = form_combo.findData("有型")
        self.assertGreaterEqual(tangible_index, 0)
        form_combo.setCurrentIndex(tangible_index)
        self.app.processEvents()
        self.assertEqual(low.placeholderText(), "98")
        self.assertEqual(high.placeholderText(), "141")

        low.setText("141")
        settings = self.window._collect_settings()
        self.assertEqual(settings.ranges["防御"], (141.0, 141.0))
        self.assertEqual(settings.states["形态"], "有型")

        high.setText("142")
        with self.assertRaisesRegex(ValueError, "98–141"):
            self.window._collect_settings()

    def test_item_ui_does_not_mention_local_samples(self):
        self.window.show_item("griffons-eye")
        self.app.processEvents()
        self.assertNotIn("本地样本", self.window.detail_meta.text())
        labels = []
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            labels.append(iterator.value().text(0))
            iterator += 1
        self.assertFalse(any("样本" in label for label in labels))

    def test_ormus_random_sorceress_skill_selector(self):
        self.window.show_item("ormus-robes")
        self.app.processEvents()
        self.assertEqual(len(self.window.mutex_combos), 1)
        combo = self.window.mutex_combos[0]
        self.assertEqual(combo.count(), 29)
        self.assertIn("25 个可选技能", combo.itemText(0))
        texts = [
            combo.itemText(index)
            for index in range(combo.count())
        ]
        self.assertIn("── 冰系 ──", texts)
        self.assertIn("── 火系 ──", texts)
        self.assertIn("── 电系 ──", texts)
        self.assertLess(texts.index("── 冰系 ──"), texts.index("── 火系 ──"))
        self.assertLess(texts.index("── 火系 ──"), texts.index("── 电系 ──"))
        self.assertFalse(
            combo.model().item(texts.index("── 冰系 ──")).isEnabled()
        )
        option_names = {
            (combo.itemData(index) or {}).get("name")
            for index in range(1, combo.count())
        }
        self.assertIn("暴风雪", option_names)
        self.assertNotIn("冰封球", option_names)

        combo.setCurrentIndex(next(
            index
            for index in range(1, combo.count())
            if (combo.itemData(index) or {}).get("name") == "暴风雪"
        ))
        self.app.processEvents()
        settings = self.window._collect_settings()
        self.assertEqual(settings.mutex, ("暴风雪",))
        container, _low, _high = self.window.mutex_value_inputs[
            id(combo)
        ]
        self.assertFalse(container.isVisibleTo(self.window))

    def test_elite_helmet_entry_exposes_cross_base_query_form(self):
        target = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            payload = node.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, dict) and payload.get("kind") == "helmet_base":
                target = node
                break
            iterator += 1
        self.assertIsNotNone(target)
        self.window.tree.setCurrentItem(target)
        self.app.processEvents()

        self.assertEqual(self.window.current_mode, "helmet")
        self.assertEqual(self.window.helmet_base_combo.count(), 6)
        self.assertEqual(self.window.helmet_form_combo.currentData(), "无形")
        self.assertEqual(self.window.helmet_defense_min_edit.text(), "")
        self.assertEqual(self.window.helmet_defense_max_edit.text(), "")
        self.assertEqual(
            self.window.helmet_defense_min_edit.placeholderText(),
            "75",
        )
        self.assertEqual(
            self.window.helmet_defense_max_edit.placeholderText(),
            "286",
        )
        self.assertIn("75", self.window.helmet_bounds_label.text())
        self.assertIn("286", self.window.helmet_bounds_label.text())
        self.assertEqual(
            self.window.helmet_ed_min_edit.placeholderText(),
            "0",
        )
        self.assertEqual(
            self.window.helmet_ed_max_edit.placeholderText(),
            "15",
        )

        self.window.helmet_base_combo.setCurrentIndex(
            self.window.helmet_base_combo.findData("usk")
        )
        self.app.processEvents()
        self.assertIn("151", self.window.helmet_bounds_label.text())
        self.assertIn("266", self.window.helmet_bounds_label.text())

    def test_defense_placeholders_follow_selected_base(self):
        self.window.helmet_base_combo.setCurrentIndex(
            self.window.helmet_base_combo.findData("ci3")
        )
        self.app.processEvents()
        self.assertEqual(
            self.window.helmet_defense_min_edit.placeholderText(),
            "75",
        )
        self.assertEqual(
            self.window.helmet_defense_max_edit.placeholderText(),
            "104",
        )

        self.window.body_base_combo.setCurrentIndex(
            self.window.body_base_combo.findData("uui")
        )
        self.app.processEvents()
        self.assertEqual(
            self.window.body_defense_min_edit.placeholderText(),
            "541",
        )
        self.assertEqual(
            self.window.body_defense_max_edit.placeholderText(),
            "807",
        )

        self.window.character_body_base_combo.setCurrentIndex(
            self.window.character_body_base_combo.findData("xtp")
        )
        self.app.processEvents()
        self.assertEqual(
            self.window.character_body_defense_min_edit.placeholderText(),
            "225",
        )
        self.assertEqual(
            self.window.character_body_defense_max_edit.placeholderText(),
            "301",
        )

        self.assertEqual(self.window.body_ed_min_edit.placeholderText(), "0")
        self.assertEqual(self.window.body_ed_max_edit.placeholderText(), "15")
        self.assertEqual(
            self.window.monarch_ed_min_edit.placeholderText(),
            "0",
        )
        self.assertEqual(
            self.window.monarch_ed_max_edit.placeholderText(),
            "15",
        )
        self.assertEqual(
            self.window.paladin_ed_min_edit.placeholderText(),
            "0",
        )
        self.assertEqual(
            self.window.paladin_ed_max_edit.placeholderText(),
            "15",
        )

    def test_single_defense_bound_uses_gray_default(self):
        self.window.helmet_base_combo.setCurrentIndex(
            self.window.helmet_base_combo.findData("ci3")
        )
        self.window.helmet_defense_min_edit.setText("80")
        self.window.helmet_defense_max_edit.clear()
        self.assertEqual(
            self.window._parse_optional_defense(
                self.window.helmet_defense_min_edit,
                self.window.helmet_defense_max_edit,
            ),
            (80, 104),
        )

        self.window.body_base_combo.setCurrentIndex(
            self.window.body_base_combo.findData("uui")
        )
        self.window.body_defense_min_edit.setText("650")
        self.window.body_defense_max_edit.clear()
        self.assertEqual(
            self.window._parse_optional_defense(
                self.window.body_defense_min_edit,
                self.window.body_defense_max_edit,
            ),
            (650, 807),
        )

        self.window.character_body_base_combo.setCurrentIndex(
            self.window.character_body_base_combo.findData("xtp")
        )
        self.window.character_body_defense_min_edit.setText("260")
        self.window.character_body_defense_max_edit.clear()
        self.app.processEvents()
        self.assertEqual(
            self.window._parse_optional_defense(
                self.window.character_body_defense_min_edit,
                self.window.character_body_defense_max_edit,
            ),
            (260, 301),
        )

    def test_helmet_sample_query_renders_cross_base_rows(self):
        self.window.current_mode = "helmet"
        self.window.show_helmet_search()
        self.window.source_mode = "sample"
        self.window.helmet_defense_min_edit.setText("200")
        self.window.helmet_defense_max_edit.setText("215")
        self.window.start_helmet_query()

        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()

        self.assertIsNotNone(self.window.current_result)
        self.assertGreater(self.window.current_result["pool_size"], 0)
        self.assertEqual(
            self.window.result_tables["matched"].rowCount(),
            1,
        )
        self.assertIn(
            "底材：恶魔面甲",
            self.window.result_tables["matched"].item(0, 1).text(),
        )

    def test_barbarian_helmet_entry_and_sample_query(self):
        target = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            payload = node.data(0, Qt.ItemDataRole.UserRole)
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "barbarian_helmet"
            ):
                target = node
                break
            iterator += 1
        self.assertIsNotNone(target)
        self.window.tree.setCurrentItem(target)
        self.app.processEvents()

        self.assertEqual(self.window.current_mode, "barbarian_helmet")
        self.assertEqual(self.window.barbarian_socket_combo.count(), 3)
        self.assertEqual(
            self.window.barbarian_socket_combo.currentData(),
            "不限",
        )
        self.assertFalse(self.window.barbarian_bc_check.isChecked())
        self.assertFalse(self.window.barbarian_fi_check.isChecked())
        self.assertEqual(self.window.barbarian_form_combo.count(), 3)
        self.assertEqual(
            self.window.barbarian_form_combo.currentData(),
            "不限",
        )
        self.assertEqual(self.window.barbarian_ed_min_edit.placeholderText(), "0")
        self.assertEqual(self.window.barbarian_ed_max_edit.placeholderText(), "15")

        self.window.source_mode = "sample"
        self.window.start_barbarian_helmet_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()

        table = self.window.result_tables["matched"]
        self.assertEqual(table.rowCount(), 4)
        self.assertTrue(all(
            "天然3孔" in table.item(row, 2).text()
            or "无孔/任务3孔" in table.item(row, 2).text()
            for row in range(table.rowCount())
        ))

    def test_druid_helmet_entry_and_provisional_sample_query(self):
        target = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            payload = node.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, dict) and payload.get("kind") == "druid_helmet":
                target = node
                break
            iterator += 1
        self.assertIsNotNone(target)
        self.window.tree.setCurrentItem(target)
        self.app.processEvents()

        self.assertEqual(self.window.current_mode, "druid_helmet")
        self.assertEqual(self.window.druid_skill_combo.count(), 12)
        self.assertEqual(
            self.window.druid_skill_combo.currentData(),
            "不限",
        )
        self.assertEqual(self.window.druid_ed_min_edit.placeholderText(), "0")
        self.assertEqual(self.window.druid_ed_max_edit.placeholderText(), "15")
        self.window.source_mode = "sample"
        self.window.start_druid_helmet_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()

        self.assertIsNotNone(self.window.current_result)
        self.assertEqual(
            self.window.result_tables["matched"].rowCount(),
            18,
        )
        self.assertIn(
            "候选技能",
            self.window.current_result["name"],
        )

    def test_mercenary_body_armor_entry_and_defaults(self):
        target = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            payload = node.data(0, Qt.ItemDataRole.UserRole)
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "mercenary_body_armor"
            ):
                target = node
                break
            iterator += 1
        self.assertIsNotNone(target)
        self.window.tree.setCurrentItem(target)
        self.app.processEvents()

        self.assertEqual(self.window.current_mode, "mercenary_body_armor")
        self.assertEqual(
            self.window.body_strength_combo.currentData(),
            "不超过200",
        )
        self.assertFalse(self.window.body_socket_0_check.isChecked())
        self.assertFalse(self.window.body_socket_4_check.isChecked())
        self.assertFalse(self.window.body_socket_3_check.isChecked())
        self.assertEqual(self.window.body_base_combo.count(), 16)

        self.window.body_socket_0_check.setChecked(True)
        self.window.body_socket_4_check.setChecked(True)
        self.window.source_mode = "sample"
        self.window.start_body_armor_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()

        self.assertIsNotNone(self.window.current_result)
        self.assertEqual(
            self.window.result_tables["matched"].rowCount(),
            86,
        )
        self.assertIn(
            "最终防御",
            self.window.result_tables["matched"].item(0, 1).text(),
        )

    def test_white_base_tree_groups_modules_by_slot(self):
        white_node = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            if node.text(0) == "白色底材":
                white_node = node
                break
            iterator += 1
        self.assertIsNotNone(white_node)
        self.assertEqual(
            [white_node.child(i).text(0) for i in range(white_node.childCount())],
            ["武器", "头盔", "胸甲", "副手"],
        )
        weapon_group = white_node.child(0)
        helmet_group = white_node.child(1)
        body_group = white_node.child(2)
        offhand_group = white_node.child(3)
        self.assertEqual(
            [
                weapon_group.child(i).text(0)
                for i in range(weapon_group.childCount())
            ],
            [
                "斧（精选）",
                "剑（精选）",
                "钉头锤（精选）",
                "职业弓（亚马逊）",
                "匕首（技能底材）",
                "长柄武器（有效底材）",
                "权杖",
                "爪子（技能底材）",
                "手杖（技能底材）",
                "长矛（精选）",
            ],
        )
        bow_group = next(
            weapon_group.child(i)
            for i in range(weapon_group.childCount())
            if weapon_group.child(i).text(0) == "职业弓（亚马逊）"
        )
        self.assertEqual(
            [
                bow_group.child(i).text(0)
                for i in range(bow_group.childCount())
            ],
            ["仕女长之弓", "女族长弓", "其他（28）"],
        )
        axe_group = next(
            weapon_group.child(i)
            for i in range(weapon_group.childCount())
            if weapon_group.child(i).text(0) == "斧（精选）"
        )
        self.assertEqual(
            [
                axe_group.child(i).text(0)
                for i in range(axe_group.childCount())
            ],
            ["狂战斧", "镀银斧", "其他（28）"],
        )
        self.assertEqual(axe_group.child(2).childCount(), 28)
        sword_group = next(
            weapon_group.child(i)
            for i in range(weapon_group.childCount())
            if weapon_group.child(i).text(0) == "剑（精选）"
        )
        self.assertEqual(
            sword_group.child(sword_group.childCount() - 1).text(0),
            "其他（36）",
        )
        self.assertEqual(
            sword_group.child(sword_group.childCount() - 1).childCount(),
            36,
        )
        mace_group = next(
            weapon_group.child(i)
            for i in range(weapon_group.childCount())
            if weapon_group.child(i).text(0) == "钉头锤（精选）"
        )
        self.assertEqual(
            [
                mace_group.child(i).text(0)
                for i in range(mace_group.childCount())
            ],
            ["雷锤", "其他（23）"],
        )
        spear_group = next(
            weapon_group.child(i)
            for i in range(weapon_group.childCount())
            if weapon_group.child(i).text(0) == "长矛（精选）"
        )
        self.assertEqual(spear_group.childCount(), 6)
        self.assertEqual(
            spear_group.child(5).text(0),
            "其他（16）",
        )
        self.assertEqual(spear_group.child(5).childCount(), 16)
        scepter_group = next(
            weapon_group.child(i)
            for i in range(weapon_group.childCount())
            if weapon_group.child(i).text(0) == "权杖"
        )
        self.assertEqual(
            [
                scepter_group.child(i).text(0)
                for i in range(scepter_group.childCount())
            ],
            ["权杖（5孔）", "权杖（3孔）"],
        )
        dagger_group = next(
            weapon_group.child(i)
            for i in range(weapon_group.childCount())
            if weapon_group.child(i).text(0) == "匕首（技能底材）"
        )
        self.assertEqual(
            [dagger_group.child(i).text(0) for i in range(dagger_group.childCount())],
            ["其他（6）"],
        )
        self.assertEqual(dagger_group.child(0).childCount(), 6)
        claw_group = next(
            weapon_group.child(i)
            for i in range(weapon_group.childCount())
            if weapon_group.child(i).text(0) == "爪子（技能底材）"
        )
        self.assertEqual(claw_group.childCount(), 0)
        self.assertEqual(
            [helmet_group.child(i).text(0) for i in range(helmet_group.childCount())],
            ["通用头盔（精华）", "野蛮人头盔（5BO）", "德鲁伊头盔（试验）"],
        )
        self.assertEqual(
            [body_group.child(i).text(0) for i in range(body_group.childCount())],
            ["佣兵胸甲（无形）", "角色胸甲（有形）"],
        )
        self.assertEqual(
            [
                offhand_group.child(i).text(0)
                for i in range(offhand_group.childCount())
            ],
            [
                "统治者大盾（通用精华盾）",
                "圣骑士盾（精华）",
                "术士书（核心技能试验）",
                "死灵首级（核心技能试验）",
            ],
        )

    def test_white_weapon_search_uses_copy_of_unique_weapon_taxonomy(self):
        self.window.search_edit.setText("巨神刃")
        self.app.processEvents()
        white_node = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            if node.text(0) == "白色底材":
                white_node = node
                break
            iterator += 1
        self.assertIsNotNone(white_node)
        weapon_group = white_node.child(0)
        self.assertEqual(
            [
                weapon_group.child(i).text(0)
                for i in range(weapon_group.childCount())
            ],
            ["剑（精选）"],
        )
        self.window.search_edit.clear()

    def test_elite_bow_entry_queries_sample_market(self):
        bow_node = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload = iterator.value().data(
                0,
                Qt.ItemDataRole.UserRole,
            )
            if isinstance(payload, dict) and payload.get("kind") == "bow_elite":
                bow_node = iterator.value()
                break
            iterator += 1
        self.assertIsNotNone(bow_node)
        self.window.tree.setCurrentItem(bow_node)
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "bow_elite")
        self.assertEqual(self.window.bow_base_combo.count(), 3)
        self.assertEqual(self.window.bow_base_combo.itemData(1), "amc")
        self.assertEqual(self.window.bow_base_combo.itemData(2), "amb")
        self.window.bow_base_combo.setCurrentIndex(0)
        self.app.processEvents()
        self.assertFalse(self.window.bow_amazon_skill_check.isEnabled())
        self.assertEqual(self.window.bow_ed_min_edit.placeholderText(), "0")
        self.assertEqual(self.window.bow_ed_max_edit.placeholderText(), "15")
        self.assertEqual(self.window.bow_ar_min_edit.placeholderText(), "0")
        self.assertEqual(self.window.bow_ar_max_edit.placeholderText(), "3")
        self.assertEqual(len(self.window.bow_socket_checks), 7)
        self.assertFalse(any(
            checkbox.isChecked()
            for checkbox in self.window.bow_socket_checks
        ))

        self.window.bow_base_combo.setCurrentIndex(1)
        self.app.processEvents()
        self.assertTrue(self.window.bow_amazon_skill_check.isEnabled())
        self.window.bow_amazon_skill_check.setChecked(True)
        self.window.bow_base_combo.setCurrentIndex(2)
        self.app.processEvents()
        self.assertTrue(self.window.bow_amazon_skill_check.isEnabled())
        self.window.bow_base_combo.setCurrentIndex(0)
        self.app.processEvents()
        self.assertFalse(self.window.bow_amazon_skill_check.isEnabled())
        self.assertFalse(self.window.bow_amazon_skill_check.isChecked())
        for checkbox in self.window.bow_socket_checks:
            checkbox.setChecked(True)
        self.window.source_mode = "sample"
        self.window.start_bow_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()
        self.assertEqual(
            self.window.result_tables["matched"].rowCount(),
            73,
        )
        self.assertTrue(any(
            "亚马逊弓技能" in self.window.result_tables["matched"].item(
                row,
                1,
            ).text()
            for row in range(self.window.result_tables["matched"].rowCount())
        ))

    def test_polearm_entry_queries_sample_market(self):
        target = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload = iterator.value().data(
                0,
                Qt.ItemDataRole.UserRole,
            )
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "polearm_elite"
            ):
                target = iterator.value()
                break
            iterator += 1
        self.assertIsNotNone(target)
        self.assertGreaterEqual(target.childCount(), 8)
        self.assertEqual(
            target.child(0).text(0),
            "不限（全部有效底材）",
        )
        self.window.tree.setCurrentItem(target.child(0))
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "polearm_elite")
        self.assertEqual(
            self.window.polearm_base_combo.currentData(),
            "",
        )
        self.window.tree.setCurrentItem(target)
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "polearm_elite")
        self.assertEqual(self.window.polearm_base_combo.count(), 8)
        self.assertEqual(self.window.polearm_form_combo.count(), 3)
        self.assertEqual(len(self.window.polearm_socket_checks), 7)
        self.assertFalse(any(
            checkbox.isChecked()
            for checkbox in self.window.polearm_socket_checks
        ))
        self.assertEqual(
            self.window.polearm_ed_max_edit.placeholderText(),
            "15",
        )
        self.assertEqual(
            self.window.polearm_ar_max_edit.placeholderText(),
            "3",
        )
        self.window.source_mode = "sample"
        self.window.polearm_socket_checks[4].setChecked(True)
        self.window.start_polearm_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()
        self.assertEqual(
            self.window.result_tables["matched"].rowCount(),
            92,
        )
        self.assertEqual(
            self.window.result_tables["unknown"].rowCount(),
            36,
        )

    def test_wand_entry_exposes_core_skills_and_two_sockets(self):
        target = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload = iterator.value().data(
                0,
                Qt.ItemDataRole.UserRole,
            )
            if isinstance(payload, dict) and payload.get("kind") == "wand_skill":
                target = iterator.value()
                break
            iterator += 1
        self.assertIsNotNone(target)
        self.window.tree.setCurrentItem(target)
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "wand_skill")
        self.assertEqual(self.window.wand_base_combo.count(), 13)
        self.assertEqual(self.window.wand_skill_combo.count(), 2)
        self.assertEqual(self.window.wand_skill_1_label.text(), "骨矛")
        self.assertEqual(self.window.wand_skill_2_label.text(), "骨魂")
        self.assertEqual(self.window.wand_skill_1_edit.text(), "3")
        self.assertEqual(self.window.wand_skill_2_edit.text(), "3")
        self.assertTrue(self.window.wand_skill_2_edit.isVisible())
        self.assertFalse(self.window.wand_socket_0_check.isChecked())
        self.assertFalse(self.window.wand_socket_2_check.isChecked())

        self.window.wand_skill_combo.setCurrentIndex(1)
        self.app.processEvents()
        self.assertEqual(
            self.window.wand_skill_1_label.text(),
            "剧毒新星",
        )
        self.assertFalse(self.window.wand_skill_2_edit.isVisible())
        self.assertFalse(self.window.wand_socket_0_check.isChecked())
        self.assertFalse(self.window.wand_socket_2_check.isChecked())
        self.window.wand_socket_0_check.setChecked(True)
        self.window.wand_socket_2_check.setChecked(True)

        self.window.source_mode = "sample"
        self.window.start_wand_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()
        self.assertIsNotNone(self.window.current_result)
        self.assertEqual(
            self.window.result_tables["matched"].rowCount(),
            0,
        )

    def test_scepter_routes_switch_defaults_and_sockets(self):
        target = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload = iterator.value().data(
                0,
                Qt.ItemDataRole.UserRole,
            )
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "scepter_skill"
            ):
                target = iterator.value()
                break
            iterator += 1
        self.assertIsNotNone(target)
        self.window.tree.setCurrentItem(target)
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "scepter_skill")
        self.assertEqual(self.window.scepter_route_combo.count(), 2)
        self.assertEqual(self.window.scepter_base_combo.count(), 4)
        self.assertEqual(self.window.scepter_skill_1_label.text(), "祝福之锤")
        self.assertEqual(self.window.scepter_skill_2_label.text(), "专注")
        self.assertEqual(self.window.scepter_skill_1_edit.text(), "3")
        self.assertEqual(self.window.scepter_skill_2_edit.text(), "0")
        self.assertFalse(self.window.scepter_socket_0_check.isChecked())
        self.assertFalse(self.window.scepter_socket_4_check.isChecked())
        self.assertFalse(self.window.scepter_socket_5_check.isVisible())
        self.assertEqual(self.window.scepter_form_combo.count(), 3)

        self.window.scepter_route_combo.setCurrentIndex(1)
        self.app.processEvents()
        self.assertEqual(self.window.scepter_skill_1_label.text(), "天堂之拳")
        self.assertEqual(self.window.scepter_skill_2_label.text(), "圣光弹")
        self.assertEqual(self.window.scepter_skill_1_edit.text(), "3")
        self.assertTrue(self.window.scepter_socket_5_check.isVisible())
        self.assertFalse(self.window.scepter_socket_0_check.isChecked())
        self.assertFalse(self.window.scepter_socket_4_check.isChecked())
        self.assertFalse(self.window.scepter_socket_5_check.isChecked())

        self.window.scepter_route_combo.setCurrentIndex(0)
        self.assertFalse(self.window.scepter_socket_0_check.isChecked())
        self.assertFalse(self.window.scepter_socket_4_check.isChecked())
        self.window.scepter_socket_0_check.setChecked(True)
        self.window.scepter_socket_4_check.setChecked(True)
        self.window.source_mode = "sample"
        self.window.start_scepter_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()
        self.assertEqual(
            self.window.result_tables["matched"].rowCount(),
            3,
        )

    def test_small_scepter_entry_exposes_generic_attributes(self):
        target = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload = iterator.value().data(
                0,
                Qt.ItemDataRole.UserRole,
            )
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "small_scepter"
            ):
                target = iterator.value()
                break
            iterator += 1
        self.assertIsNotNone(target)
        self.window.tree.setCurrentItem(target)
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "small_scepter")
        self.assertEqual(self.window.small_scepter_base_combo.count(), 4)
        self.assertEqual(len(self.window.small_scepter_socket_checks), 4)
        self.assertEqual(
            self.window.small_scepter_ed_max_edit.placeholderText(),
            "15",
        )
        self.assertEqual(
            self.window.small_scepter_ar_max_edit.placeholderText(),
            "3",
        )
        self.assertEqual(
            self.window.small_scepter_durability_max_edit.placeholderText(),
            "15",
        )
        self.assertFalse(any(
            checkbox.isChecked()
            for checkbox in self.window.small_scepter_socket_checks
        ))
        for checkbox in self.window.small_scepter_socket_checks:
            checkbox.setChecked(True)
        self.window.source_mode = "sample"
        self.window.start_small_scepter_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()
        self.assertIsNotNone(self.window.current_result)
        self.assertEqual(
            self.window.result_tables["matched"].rowCount(),
            0,
        )

    def test_dagger_entry_queries_abyss_sample(self):
        target = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload = iterator.value().data(
                0,
                Qt.ItemDataRole.UserRole,
            )
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "dagger_skill"
            ):
                target = iterator.value()
                break
            iterator += 1
        self.assertIsNotNone(target)
        self.window.tree.setCurrentItem(target)
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "dagger_skill")
        self.assertEqual(self.window.dagger_base_combo.count(), 7)
        self.assertEqual(self.window.dagger_abyss_edit.text(), "3")
        self.assertEqual(self.window.dagger_chain_edit.text(), "0")
        self.assertFalse(self.window.dagger_socket_0_check.isChecked())
        self.assertFalse(self.window.dagger_socket_3_check.isChecked())
        self.window.dagger_socket_0_check.setChecked(True)
        self.window.dagger_socket_3_check.setChecked(True)
        self.window.source_mode = "sample"
        self.window.start_dagger_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()
        self.assertEqual(
            self.window.result_tables["matched"].rowCount(),
            8,
        )

    def test_claw_entry_builds_one_to_three_skill_conditions(self):
        target = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload = iterator.value().data(
                0,
                Qt.ItemDataRole.UserRole,
            )
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "claw_skill"
            ):
                target = iterator.value()
                break
            iterator += 1
        self.assertIsNotNone(target)
        self.window.tree.setCurrentItem(target)
        self.app.processEvents()

        self.assertEqual(self.window.current_mode, "claw_skill")
        self.assertEqual(self.window.claw_base_combo.count(), 14)
        self.assertEqual(
            [
                self.window.claw_base_combo.itemText(index)
                for index in range(4)
            ],
            [
                "不限",
                "巨鹰爪/符文爪",
                "巨鹰爪（大型刃爪）",
                "符文爪（符文刃爪）",
            ],
        )
        self.assertEqual(
            self.window.claw_base_combo.itemData(1),
            claw_query.FAST_BASE_CODE,
        )
        self.assertFalse(self.window.claw_socket_0_check.isChecked())
        self.assertFalse(self.window.claw_socket_3_check.isChecked())
        self.assertEqual(
            (self.window.realm_combo.currentData() or {}).get("label"),
            "非赛季·术士君临·普通",
        )
        editor = self.window.claw_skill_editor
        self.assertEqual(editor.group_combo.count(), 4)
        self.assertEqual(editor.combo.count(), 1)
        self.assertFalse(editor.combo.isEnabled())
        editor.group_combo.setCurrentIndex(
            editor.group_combo.findData("陷阱系")
        )
        self.app.processEvents()
        self.assertTrue(editor.combo.isEnabled())
        self.assertEqual(editor.combo.count(), 11)
        self.assertGreaterEqual(editor.combo.findData("雷光守卫"), 0)
        self.assertGreaterEqual(editor.combo.findData("死亡守卫"), 0)
        self.assertEqual(editor.combo.findData("凤凰攻击"), -1)
        self.assertFalse(self.window.claw_query_button.isEnabled())

        self.assertTrue(editor.add_skill("凤凰攻击"))
        self.assertTrue(editor.add_skill("雷光守卫"))
        self.assertTrue(editor.add_skill("心灵爆震"))
        self.assertFalse(editor.add_skill("寒冰刃"))
        self.assertEqual(len(editor.rows), 3)
        self.assertFalse(editor.combo.isEnabled())
        self.assertTrue(self.window.claw_query_button.isEnabled())

        editor.rows[2]["remove_button"].click()
        self.app.processEvents()
        self.assertEqual(len(editor.rows), 2)
        self.assertTrue(editor.combo.isEnabled())
        self.assertEqual(
            editor.conditions(),
            (("凤凰攻击", 3), ("雷光守卫", 3)),
        )
        self.assertEqual(len(editor.rows), 2)

        self.window.claw_socket_0_check.setChecked(True)
        self.window.claw_socket_3_check.setChecked(True)
        self.window.source_mode = "sample"
        self.window.start_claw_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()

        self.assertIsNotNone(self.window.current_result)
        self.assertEqual(
            self.window.result_tables["matched"].rowCount(),
            1,
        )
        self.assertIn(
            "筛选要求",
            self.window.result_tables["matched"].item(0, 1).text(),
        )

    def test_set_tree_matches_requested_two_groups_and_loose_pieces(self):
        set_root = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            if node.text(0).startswith("套装（"):
                set_root = node
                break
            iterator += 1
        self.assertIsNotNone(set_root)
        self.assertEqual(
            [set_root.child(i).text(0) for i in range(set_root.childCount())],
            [
                "塔拉夏的外袍",
                "霍拉松的辉煌",
                "塔格奥手套",
                "塔格奥腰带",
                "手掌的安置",
                "吉永之脸",
                "西刚的全身甲胄",
            ],
        )
        self.assertEqual(
            [
                set_root.child(0).child(i).text(0)
                for i in range(set_root.child(0).childCount())
            ],
            [
                "塔拉夏五件套",
                "塔拉夏头盔",
                "塔拉夏衣服（漆甲）",
                "塔拉夏腰带",
                "塔拉夏项链",
                "塔拉夏武器",
            ],
        )
        self.assertEqual(
            [
                set_root.child(1).child(i).text(0)
                for i in range(set_root.child(1).childCount())
            ],
            [
                "霍拉松五件套",
                "霍拉松面容",
                "霍拉松衣服",
                "霍拉松手套",
                "霍拉松鞋子",
                "霍拉松副手书",
            ],
        )
        self.assertEqual(set_root.child(6).childCount(), 0)

        self.window.tree.setCurrentItem(set_root.child(1))
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "set_item")
        self.assertEqual(self.window.current_set_key, "horazon_full")
        self.assertEqual(self.window.set_item_title.text(), "霍拉松五件套")
        self.assertEqual(self.window.detail_title.text(), "霍拉松五件套")
        self.assertEqual(
            self.window.detail_meta.text(),
            self.window.set_item_meta.text(),
        )
        self.window.show_set_item("horazon_gloves")
        self.app.processEvents()
        self.assertFalse(self.window.set_bonus_block.isHidden())
        self.assertIn(
            "2 件：+30% 提升攻击速度",
            self.window.set_bonus_label.text(),
        )
        self.window.show_set_item("tal_rasha_helm")
        self.app.processEvents()
        self.assertTrue(self.window.set_bonus_block.isHidden())
        self.assertNotIn("孔", self.window.set_fixed_label.text())

    def test_set_query_uses_ice_lightning_fire_order(self):
        self.window.show_set_item("tal_rasha_orb")
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "set_item")
        self.assertEqual(
            [
                variable[2]["label"]
                for variable in self.window.set_variable_inputs.values()
            ],
            ["冰系精通", "雷系精通", "火系精通"],
        )
        self.window.set_variable_inputs["cold_mastery"][0].setText("1")
        self.window.set_variable_inputs["cold_mastery"][1].setText("1")
        self.window.set_variable_inputs["lightning_mastery"][0].setText("2")
        self.window.set_variable_inputs["lightning_mastery"][1].setText("2")
        self.window.set_variable_inputs["fire_mastery"][0].setText("1")
        self.window.set_variable_inputs["fire_mastery"][1].setText("1")
        self.window.source_mode = "sample"
        self.window.start_set_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()
        self.assertIsNotNone(self.window.current_result)
        self.assertEqual(
            self.window.result_tables["matched"].rowCount(),
            2,
        )
        self.assertIn(
            "冰系精通=1",
            self.window.result_tables["matched"].item(0, 1).text(),
        )

    def test_shield_runeword_tree_and_base_aware_controls(self):
        runeword_root = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            if node.text(0).startswith("符文之语（"):
                runeword_root = node
                break
            iterator += 1
        self.assertIsNotNone(runeword_root)
        self.assertEqual(
            [
                runeword_root.child(i).text(0)
                for i in range(runeword_root.childCount())
            ],
            ["头盔（7）", "衣服（4）", "武器（17）", "副手（5）"],
        )
        shield_group = runeword_root.child(3)
        self.assertEqual(
            [shield_group.child(i).text(0) for i in range(5)],
            ["精神", "流放", "凤凰", "梦境", "灿烂"],
        )

        self.window.tree.setCurrentItem(shield_group.child(0))
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "shield_runeword")
        self.assertEqual(self.window.current_runeword_key, "spirit")
        self.assertEqual(
            self.window.runeword_base_type_combo.count(),
            3,
        )
        self.window.runeword_base_type_combo.setCurrentIndex(
            self.window.runeword_base_type_combo.findData(
                "paladin_elite"
            )
        )
        self.app.processEvents()
        self.assertEqual(self.window.runeword_base_combo.count(), 6)
        self.assertTrue(
            self.window.runeword_res_container.isVisibleTo(self.window)
        )
        self.assertEqual(
            self.window.runeword_res_min_edit.placeholderText(),
            "0",
        )
        self.assertEqual(
            self.window.runeword_res_max_edit.placeholderText(),
            "45",
        )
        self.assertEqual(
            self.window.runeword_base_ed_min_edit.placeholderText(),
            "0",
        )
        self.assertEqual(
            self.window.runeword_base_ed_max_edit.placeholderText(),
            "15",
        )
        self.assertEqual(
            self.window.runeword_durability_max_edit.placeholderText(),
            "15",
        )
        self.assertFalse(
            self.window.runeword_skill_container.isVisibleTo(self.window)
        )
        sacred_index = self.window.runeword_base_combo.findData("pab")
        self.window.runeword_base_combo.setCurrentIndex(sacred_index)
        self.window.runeword_form_combo.setCurrentIndex(
            self.window.runeword_form_combo.findData("无形")
        )
        self.app.processEvents()
        self.assertEqual(
            self.window.runeword_def_min_edit.placeholderText(),
            "189",
        )
        self.assertEqual(
            self.window.runeword_def_max_edit.placeholderText(),
            "273",
        )

        self.window.show_shield_runeword("splendor")
        self.window.runeword_base_type_combo.setCurrentIndex(
            self.window.runeword_base_type_combo.findData("necro_head")
        )
        self.app.processEvents()
        self.assertEqual(self.window.runeword_base_combo.count(), 16)
        self.assertEqual(self.window.runeword_skill_combo.count(), 13)
        self.assertTrue(
            self.window.runeword_skill_container.isVisibleTo(self.window)
        )

    def test_helmet_runeword_tree_and_class_skill_controls(self):
        runeword_root = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            if node.text(0).startswith("符文之语（"):
                runeword_root = node
                break
            iterator += 1
        self.assertIsNotNone(runeword_root)
        helmet_group = runeword_root.child(0)
        self.assertEqual(helmet_group.text(0), "头盔（7）")
        self.assertEqual(
            [helmet_group.child(i).text(0) for i in range(7)],
            ["解药", "闪烁火焰", "变形", "学识", "梦境", "迷狂", "女巫团"],
        )

        self.window.tree.setCurrentItem(helmet_group.child(5))
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "helmet_runeword")
        self.assertEqual(self.window.current_helmet_runeword_key, "delirium")
        self.assertEqual(
            self.window.helmet_runeword_base_type_combo.count(),
            4,
        )
        self.window.helmet_runeword_base_type_combo.setCurrentIndex(
            self.window.helmet_runeword_base_type_combo.findData(
                "barbarian"
            )
        )
        self.app.processEvents()
        self.assertEqual(self.window.helmet_runeword_base_combo.count(), 16)
        self.assertEqual(self.window.helmet_runeword_skill_combo.count(), 4)
        self.assertTrue(
            self.window.helmet_runeword_skill_container.isVisibleTo(
                self.window
            )
        )

    def test_body_armor_runeword_tree_and_controls(self):
        runeword_root = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            if node.text(0).startswith("符文之语（"):
                runeword_root = node
                break
            iterator += 1
        self.assertIsNotNone(runeword_root)
        body_group = runeword_root.child(1)
        self.assertEqual(body_group.text(0), "衣服（4）")
        self.assertEqual(
            [body_group.child(i).text(0) for i in range(4)],
            ["谜团", "刚毅", "荣耀之链", "巨龙"],
        )

        self.window.tree.setCurrentItem(body_group.child(0))
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "body_runeword")
        self.assertEqual(
            self.window.current_body_runeword_key,
            "enigma",
        )
        self.assertEqual(
            self.window.body_runeword_base_combo.count(),
            17,
        )
        self.assertEqual(
            self.window.body_runeword_variable_inputs[
                "runeword_defense"
            ][0].placeholderText(),
            "750",
        )
        self.assertEqual(
            self.window.body_runeword_variable_inputs[
                "runeword_defense"
            ][1].placeholderText(),
            "775",
        )
        self.assertGreater(
            int(self.window.body_runeword_def_max_edit.placeholderText()),
            1000,
        )

        self.window.show_body_runeword("fortitude")
        self.window.body_runeword_base_combo.setCurrentIndex(
            self.window.body_runeword_base_combo.findData("uar")
        )
        self.window.body_runeword_form_combo.setCurrentIndex(
            self.window.body_runeword_form_combo.findData("无形")
        )
        self.app.processEvents()
        self.assertIn(
            "all_resistance",
            self.window.body_runeword_variable_inputs,
        )
        self.assertGreater(
            int(self.window.body_runeword_def_max_edit.placeholderText()),
            3000,
        )

    def test_runeword_header_follows_selected_part(self):
        self.window.show_body_runeword("chains_of_honor")
        self.app.processEvents()
        self.assertEqual(
            self.window.detail_title.text(),
            "荣耀之链 · 4孔胸甲",
        )

        self.window.show_helmet_runeword("delirium")
        self.app.processEvents()
        self.assertEqual(
            self.window.detail_title.text(),
            "迷狂 · 3孔头盔",
        )

        self.window.show_shield_runeword("spirit")
        self.app.processEvents()
        self.assertEqual(
            self.window.detail_title.text(),
            "精神 · 4孔盾",
        )

    def test_body_armor_runeword_sample_query_renders(self):
        self.window.show_body_runeword("enigma")
        self.window.source_mode = "sample"
        self.window.body_runeword_variable_inputs[
            "runeword_defense"
        ][0].setText("775")
        self.window.body_runeword_variable_inputs[
            "runeword_defense"
        ][1].setText("775")
        self.window.start_body_armor_runeword_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()
        self.assertIsNotNone(self.window.current_result)
        self.assertGreater(
            self.window.result_tables["matched"].rowCount(),
            0,
        )
        self.assertIn(
            "符文之语：谜团胸甲",
            self.window.result_tables["matched"].item(0, 1).text(),
        )

    def test_weapon_runeword_tree_and_sample_query(self):
        runeword_root = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            if node.text(0).startswith("符文之语（"):
                runeword_root = node
                break
            iterator += 1
        self.assertIsNotNone(runeword_root)
        weapon_group = runeword_root.child(2)
        self.assertEqual(weapon_group.text(0), "武器（17）")
        self.assertEqual(
            [weapon_group.child(i).text(0) for i in range(17)],
            [
                "悔恨", "最后希望", "死亡呼吸", "无限",
                "战争召唤", "橡树之心", "信心", "骄傲",
                "野兽", "死神", "末日", "寒冰",
                "瘟疫", "正义之手", "凤凰", "迷雾",
                "马赛克（仅非赛）",
            ],
        )

        self.window.tree.setCurrentItem(weapon_group.child(0))
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "weapon_runeword")
        self.assertEqual(
            self.window.current_weapon_runeword_key,
            "grief",
        )
        self.assertEqual(self.window.weapon_runeword_kind_combo.count(), 3)
        self.assertEqual(self.window.weapon_runeword_base_combo.count(), 6)
        self.assertIn(
            "damage",
            self.window.weapon_runeword_variable_inputs,
        )

        self.window.show_weapon_runeword("faith")
        self.app.processEvents()
        self.assertTrue(
            self.window.weapon_runeword_base_skill_container.isVisibleTo(
                self.window
            )
        )

        self.window.show_weapon_runeword("mosaic")
        self.app.processEvents()
        self.assertTrue(
            self.window.weapon_runeword_claw_skill_container.isVisibleTo(
                self.window
            )
        )
        self.assertEqual(
            self.window.weapon_runeword_claw_tree_combo.count(),
            4,
        )
        self.assertEqual(
            self.window.weapon_runeword_claw_skill_combo.count(),
            1,
        )
        self.window.weapon_runeword_claw_tree_combo.setCurrentIndex(
            self.window.weapon_runeword_claw_tree_combo.findData("陷阱系")
        )
        self.app.processEvents()
        self.assertEqual(
            self.window.weapon_runeword_claw_skill_combo.count(),
            11,
        )
        self.assertGreaterEqual(
            self.window.weapon_runeword_claw_skill_combo.findData(
                "雷光守卫"
            ),
            0,
        )

        self.window.show_weapon_runeword("grief")
        self.window.source_mode = "sample"
        self.window.start_weapon_runeword_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()
        self.assertIsNotNone(self.window.current_result)
        self.assertGreater(
            self.window.result_tables["matched"].rowCount(),
            0,
        )
        self.assertIn(
            "符文之语：悔恨武器",
            self.window.result_tables["matched"].item(0, 1).text(),
        )

    def test_shield_runeword_allows_only_all_resistance_minimum(self):
        self.window.show_shield_runeword("spirit")
        self.window.runeword_base_type_combo.setCurrentIndex(
            self.window.runeword_base_type_combo.findData(
                "paladin_elite"
            )
        )
        self.window.runeword_base_combo.setCurrentIndex(
            self.window.runeword_base_combo.findData("pab")
        )
        self.window.runeword_res_min_edit.setText("45")
        self.window.runeword_res_max_edit.clear()
        self.app.processEvents()
        self.window.source_mode = "sample"
        self.window.start_shield_runeword_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()
        self.assertIsNotNone(self.window.current_result)

    def test_selected_weapon_whitelist_and_phase_blade_form_lock(self):
        nodes = {}
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload = iterator.value().data(
                0,
                Qt.ItemDataRole.UserRole,
            )
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "selected_weapon"
                and not payload.get("base_code")
            ):
                nodes[payload["weapon_kind"]] = iterator.value()
            iterator += 1
        self.assertEqual(set(nodes), {"斧", "剑", "钉头锤", "长矛"})

        self.window.tree.setCurrentItem(nodes["剑"])
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "selected_weapon")
        self.assertEqual(self.window.selected_weapon_kind, "剑")
        self.assertEqual(self.window.selected_base_combo.count(), 7)
        self.assertEqual(nodes["剑"].childCount(), 7)
        self.window.tree.setCurrentItem(nodes["剑"].child(0))
        self.app.processEvents()
        self.assertEqual(
            self.window.selected_base_combo.currentData(),
            "crs",
        )
        phase_index = self.window.selected_base_combo.findData("7cr")
        self.window.selected_base_combo.setCurrentIndex(phase_index)
        self.app.processEvents()
        self.assertFalse(self.window.selected_form_combo.isEnabled())
        self.assertEqual(
            self.window.selected_form_combo.currentData(),
            "有形",
        )
        self.window.selected_base_combo.setCurrentIndex(
            self.window.selected_base_combo.findData("crs")
        )
        self.app.processEvents()
        self.assertTrue(self.window.selected_form_combo.isEnabled())

        self.window.tree.setCurrentItem(nodes["长矛"])
        self.app.processEvents()
        self.assertEqual(self.window.selected_base_combo.count(), 6)
        self.assertFalse(
            self.window.selected_amazon_skill_check.isEnabled()
        )
        self.window.selected_base_combo.setCurrentIndex(
            self.window.selected_base_combo.findData("amd")
        )
        self.app.processEvents()
        self.assertTrue(
            self.window.selected_amazon_skill_check.isEnabled()
        )
        self.window.selected_base_combo.setCurrentIndex(
            self.window.selected_base_combo.findData("7st")
        )
        self.app.processEvents()
        self.assertFalse(
            self.window.selected_amazon_skill_check.isEnabled()
        )

        self.window.tree.setCurrentItem(nodes["斧"])
        self.app.processEvents()
        self.assertFalse(any(
            checkbox.isChecked()
            for checkbox in self.window.selected_socket_checks
        ))
        for checkbox in self.window.selected_socket_checks:
            checkbox.setChecked(True)
        self.window.source_mode = "sample"
        self.window.start_selected_weapon_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()
        self.assertEqual(
            self.window.result_tables["matched"].rowCount(),
            17,
        )

    def test_class_offhand_entries_query_sample_data(self):
        targets = {}
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            payload = node.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, dict) and payload.get("kind") in {
                "warlock_book", "necro_head",
            }:
                targets[payload["kind"]] = node
            iterator += 1
        self.assertIn("warlock_book", targets)
        self.assertIn("necro_head", targets)

        self.window.tree.setCurrentItem(targets["warlock_book"])
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "warlock_book")
        self.assertEqual(self.window.warlock_skill_combo.count(), 11)
        self.assertEqual(
            [
                self.window.warlock_socket_combo.itemText(index)
                for index in range(3)
            ],
            [
                "不限（天然2孔或无孔/任务2孔）",
                "天然2孔",
                "无孔/任务2孔",
            ],
        )
        self.window.source_mode = "sample"
        self.window.start_warlock_book_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()
        self.assertEqual(
            self.window.result_tables["matched"].rowCount(),
            12,
        )
        self.assertIn(
            "核心+3技能",
            self.window.result_tables["matched"].item(0, 1).text(),
        )

        self.window.tree.setCurrentItem(targets["necro_head"])
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "necro_head")
        self.assertEqual(self.window.necro_skill_combo.count(), 13)
        self.window.start_necro_head_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()
        self.assertEqual(
            self.window.result_tables["matched"].rowCount(),
            0,
        )
        self.assertEqual(
            self.window.result_tables["bundle"].rowCount(),
            1,
        )

    def test_monarch_and_paladin_shield_entries_query_sample_data(self):
        monarch = None
        paladin = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            payload = node.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, dict):
                if payload.get("kind") == "monarch_shield":
                    monarch = node
                elif payload.get("kind") == "paladin_shield":
                    paladin = node
            iterator += 1
        self.assertIsNotNone(monarch)
        self.assertIsNotNone(paladin)

        self.window.tree.setCurrentItem(monarch)
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "monarch_shield")
        self.assertEqual(
            self.window.monarch_bounds_label.text(),
            "可能范围：133–256",
        )
        self.assertEqual(
            self.window.paladin_shield_base_combo.count(),
            6,
        )
        self.assertFalse(any(
            checkbox.isChecked()
            for checkbox in (
                self.window.monarch_socket_0_check,
                self.window.monarch_socket_3_check,
                self.window.monarch_socket_4_check,
            )
        ))
        for checkbox in (
            self.window.monarch_socket_0_check,
            self.window.monarch_socket_3_check,
            self.window.monarch_socket_4_check,
        ):
            checkbox.setChecked(True)

        self.window.source_mode = "sample"
        self.window.start_monarch_shield_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()
        self.assertIsNotNone(self.window.current_result)
        self.assertEqual(
            self.window.result_tables["matched"].rowCount(),
            106,
        )
        self.assertTrue(any(
            "任务4孔" in self.window.result_tables["matched"].item(row, 1).text()
            for row in range(self.window.result_tables["matched"].rowCount())
        ))

        self.window.tree.setCurrentItem(paladin)
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "paladin_shield")
        self.assertFalse(any(
            checkbox.isChecked()
            for checkbox in (
                self.window.paladin_socket_0_check,
                self.window.paladin_socket_3_check,
                self.window.paladin_socket_4_check,
            )
        ))
        for checkbox in (
            self.window.paladin_socket_0_check,
            self.window.paladin_socket_3_check,
            self.window.paladin_socket_4_check,
        ):
            checkbox.setChecked(True)
        self.window.start_paladin_shield_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()
        self.assertEqual(
            self.window.result_tables["matched"].rowCount(),
            109,
        )
        self.assertIn(
            "全抗：",
            self.window.result_tables["matched"].item(0, 1).text(),
        )

    def test_character_body_armor_entry_and_sample_query(self):
        target = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            payload = node.data(0, Qt.ItemDataRole.UserRole)
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "character_body_armor"
            ):
                target = node
                break
            iterator += 1
        self.assertIsNotNone(target)
        self.window.tree.setCurrentItem(target)
        self.app.processEvents()

        self.assertEqual(self.window.current_mode, "character_body_armor")
        self.assertEqual(self.window.character_body_base_combo.count(), 17)
        self.assertEqual(
            self.window.character_body_ed_min_edit.placeholderText(),
            "0",
        )
        self.assertEqual(
            self.window.character_body_ed_min_edit.text(),
            "",
        )
        self.assertEqual(
            self.window.character_body_ed_max_edit.placeholderText(),
            "15",
        )
        self.assertEqual(
            self.window.character_body_ed_max_edit.text(),
            "",
        )
        self.assertEqual(
            self.window.character_body_durability_min_edit.placeholderText(),
            "0",
        )
        self.assertEqual(
            self.window.character_body_durability_min_edit.text(),
            "",
        )
        self.assertEqual(
            self.window.character_body_durability_max_edit.placeholderText(),
            "15",
        )
        self.assertEqual(
            self.window.character_body_durability_max_edit.text(),
            "",
        )
        self.assertFalse(self.window.character_body_socket_0_check.isChecked())
        self.assertFalse(self.window.character_body_socket_3_check.isChecked())
        self.assertFalse(self.window.character_body_socket_4_check.isChecked())

        self.window.character_body_socket_0_check.setChecked(True)
        self.window.character_body_socket_3_check.setChecked(True)
        self.window.character_body_socket_4_check.setChecked(True)
        self.window.source_mode = "sample"
        self.window.start_character_body_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()

        self.assertIsNotNone(self.window.current_result)
        self.assertEqual(
            self.window.result_tables["matched"].rowCount(),
            191,
        )

    def test_socket_state_is_locked_only_when_item_rolls_its_sockets(self):
        self.window.show_item("crown-of-ages")
        self.app.processEvents()
        socket_combo = self.window.state_combos["打孔"]
        self.assertFalse(socket_combo.isEnabled())
        self.assertEqual(socket_combo.count(), 1)
        self.assertEqual(socket_combo.itemText(0), "由装备自带孔位")

        self.window.show_item("griffons-eye")
        self.app.processEvents()
        socket_combo = self.window.state_combos["打孔"]
        self.assertTrue(socket_combo.isEnabled())
        self.assertEqual(
            [socket_combo.itemText(index) for index in range(socket_combo.count())],
            ["不限", "未打孔", "已打孔"],
        )

    def test_result_renderer_exposes_all_business_groups(self):
        groups = {
            key: []
            for key in (
                "matched",
                "outside",
                "unknown",
                "unrecognised",
                "blind",
                "bundle",
                "over",
            )
        }
        row = {
            "group": "matched",
            "price": "10",
            "values": {"强化伤害": 93},
            "value_labels": {},
            "mutex": ["强化伤害", "更快速打击回复"],
            "derived": {},
            "final_values": {},
            "overflow": {},
            "qualitative": [],
            "jewel": None,
            "reason": "",
            "conflicts": {},
            "comparison": {
                "quality": "same_values",
                "expected_fields": 5,
                "observed_fields": 2,
            },
            "title": "93ED 24打击恢复破物理板",
            "shop_number": "1",
            "url": "https://example.invalid/1",
        }
        groups["matched"].append(row)
        result = {
            "name": "升级后的破物",
            "pool_size": 1,
            "route": "test",
            "groups": groups,
            "standardization": {
                "structured": 1,
                "counts": {"conflict": 0},
            },
            "fetch_errors": [],
        }
        self.window._render_result(result)
        self.app.processEvents()
        self.assertEqual(
            self.window.result_tabs.tabText(0),
            "匹配（1）",
        )
        table = self.window.result_tables["matched"]
        self.assertEqual(table.item(0, 0).text(), "10")
        self.assertIn("强化伤害=93", table.item(0, 1).text())
        self.assertEqual(table.item(0, 2).text(), "匹配 · 同值")

    def test_currency_entry_and_quantity_renderer(self):
        target = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            payload = node.data(0, Qt.ItemDataRole.UserRole)
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "currency"
                and payload.get("label") == "33号符文"
            ):
                target = node
                break
            iterator += 1
        self.assertIsNotNone(target)

        self.window.tree.setCurrentItem(target)
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "currency")
        self.assertEqual(
            self.window.current_currency_key,
            "符文::33号符文",
        )
        self.assertTrue(self.window.currency_query_button.isEnabled())

        result = currency_query.evaluate_rows(
            [{
                "title": "33号符文 10个",
                "price": "5.00",
                "quantity": 10,
                "unit_price": "0.50",
                "url": "https://example.invalid/rune",
                "shop_number": "1",
            }],
            currency_query.CurrencyQuerySettings(
                source="sample",
                item_key=self.window.current_currency_key,
            ),
        )
        self.window._render_result(result)
        self.app.processEvents()
        self.assertEqual(
            self.window.result_tables["matched"].rowCount(),
            1,
        )
        text = self.window.result_tables["matched"].item(0, 1).text()
        self.assertIn("数量：10", text)
        self.assertIn("单价：0.50元", text)

    def test_charm_jewel_tree_and_blue_grand_entry(self):
        equipment_root = self.window.tree.topLevelItem(1)
        labels = [
            equipment_root.child(i).text(0)
            for i in range(equipment_root.childCount())
        ]
        self.assertIn("护身符（17）", labels)
        self.assertIn("珠宝（9）", labels)

        blue_node = None
        small_blue_node = None
        blue_jewel_node = None
        gheeds_node = None
        facet_node = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            payload = node.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, dict):
                if payload.get("kind") == "grand_charm_blue":
                    blue_node = node
                if payload.get("kind") == "small_charm_blue":
                    small_blue_node = node
                if payload.get("kind") == "blue_jewel":
                    blue_jewel_node = node
                if payload.get("slug") == "gheeds-fortune":
                    gheeds_node = node
                if payload.get("slug") == "rainbow-facet":
                    facet_node = node
            iterator += 1
        self.assertIsNotNone(blue_node)
        self.assertIsNotNone(small_blue_node)
        self.assertIsNotNone(blue_jewel_node)
        self.assertIsNotNone(gheeds_node)
        self.assertIsNotNone(facet_node)

        def ancestors(node):
            labels = []
            current = node
            while current is not None:
                labels.append(current.text(0))
                current = current.parent()
            return labels

        self.assertIn("暗金超大护身符（13）", ancestors(gheeds_node))
        self.assertIn("暗金珠宝（7）", ancestors(facet_node))
        self.assertIn("珠宝（9）", ancestors(blue_jewel_node))
        self.assertIn("小型护身符（2）", ancestors(small_blue_node))

        self.window.tree.setCurrentItem(blue_node)
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "grand_charm_blue")

        self.assertEqual(self.window.grand_charm_category_combo.count(), 4)
        self.assertEqual(
            self.window.grand_charm_profession_combo.count(),
            8,
        )
        self.window.grand_charm_profession_combo.setCurrentIndex(
            self.window.grand_charm_profession_combo.findData("刺客")
        )
        self.window.grand_charm_affix_combo.setCurrentIndex(
            self.window.grand_charm_affix_combo.findData(
                "assassin_traps"
            )
        )
        self.window.grand_charm_add_button.click()
        self.window.grand_charm_category_combo.setCurrentIndex(
            self.window.grand_charm_category_combo.findData(
                "基础属性"
            )
        )
        self.window.grand_charm_affix_combo.setCurrentIndex(
            self.window.grand_charm_affix_combo.findData("life")
        )
        self.window.grand_charm_add_button.click()
        self.app.processEvents()
        self.assertEqual(
            set(self.window.grand_charm_condition_widgets),
            {"assassin_traps", "life"},
        )
        life_widgets = self.window.grand_charm_condition_widgets["life"]
        self.assertEqual(life_widgets[1].text(), "")
        self.assertEqual(life_widgets[2].text(), "")
        self.assertEqual(life_widgets[1].placeholderText(), "0")
        self.assertEqual(life_widgets[2].placeholderText(), "45")
        life_widgets[1].setText("40")
        life_widgets[2].setText("45")
        self.assertEqual(
            life_widgets[1].text(),
            "40",
        )

        result = grand_charm_query.evaluate_rows(
            [
                {
                    "title": "陷阱技能 40生命",
                    "price": "10",
                    "url": "",
                    "shop_number": "1",
                },
            ],
            grand_charm_query.GrandCharmQuerySettings(
                source="sample",
                conditions=(
                    grand_charm_query.GrandCharmCondition(
                        "assassin_traps", 1, 1
                    ),
                    grand_charm_query.GrandCharmCondition(
                        "life", 40, 45
                    ),
                ),
            ),
        )
        self.window._render_result(result)
        self.app.processEvents()
        text = self.window.result_tables["matched"].item(0, 1).text()
        self.assertIn("陷阱系技能（刺客）", text)
        self.assertIn("生命=40", text)

    def test_unique_items_are_directly_split_by_slot(self):
        unique_node = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            if node.text(0).startswith("暗金（"):
                unique_node = node
                break
            iterator += 1
        self.assertIsNotNone(unique_node)
        labels = [
            unique_node.child(i).text(0)
            for i in range(unique_node.childCount())
        ]
        self.assertFalse(any(
            label.startswith("穿戴装备") for label in labels
        ))
        for slot in ("武器", "头盔", "副手", "衣服", "腰带", "手套", "鞋子"):
            self.assertTrue(any(
                label.startswith(slot) for label in labels
            ), slot)
        self.assertFalse(unique_node.isExpanded())

        hellwarden = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            node = iterator.value()
            payload = node.data(0, Qt.ItemDataRole.UserRole)
            if (
                isinstance(payload, dict)
                and payload.get("slug") == "hellwardens-will"
            ):
                hellwarden = node
                break
            iterator += 1
        self.assertIsNotNone(hellwarden)
        self.assertEqual(
            hellwarden.parent().child(
                hellwarden.parent().indexOfChild(hellwarden) - 1
            ).text(0),
            "── 有价值 ──",
        )
        ancestors = []
        current = hellwarden.parent()
        while current is not None:
            ancestors.append(current.text(0))
            current = current.parent()
        self.assertFalse(any(
            label.startswith("其他")
            for label in ancestors
        ))

    def test_blue_small_charm_entry_and_compound_affix(self):
        target = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload = iterator.value().data(
                0,
                Qt.ItemDataRole.UserRole,
            )
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "small_charm_blue"
            ):
                target = iterator.value()
                break
            iterator += 1
        self.assertIsNotNone(target)
        self.window.tree.setCurrentItem(target)
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "small_charm_blue")
        self.assertEqual(
            self.window.small_charm_category_combo.count(),
            3,
        )

        self.window.small_charm_category_combo.setCurrentIndex(
            self.window.small_charm_category_combo.findData(
                "伤害类"
            )
        )
        self.window.small_charm_affix_combo.setCurrentIndex(
            self.window.small_charm_affix_combo.findData(
                "max_damage_ar"
            )
        )
        self.window.small_charm_add_button.click()
        self.app.processEvents()
        widgets = self.window.small_charm_condition_widgets[
            "max_damage_ar"
        ]
        self.assertEqual(
            widgets[1]["max_damage"][1].placeholderText(),
            "3",
        )
        self.assertEqual(
            widgets[1]["attack_rating"][1].placeholderText(),
            "20",
        )

        result = small_charm_query.evaluate_rows(
            [{
                "title": "3最大 20准确 20生命",
                "price": "10",
                "url": "",
                "shop_number": "1",
            }],
            small_charm_query.SmallCharmQuerySettings(
                source="sample",
                conditions=(
                    small_charm_query.SmallCharmCondition(
                        key="max_damage_ar",
                        minimum=3,
                        maximum=3,
                        component_ranges=(
                            ("max_damage", 3, 3),
                            ("attack_rating", 20, 20),
                        ),
                    ),
                    small_charm_query.SmallCharmCondition(
                        "life", 20, 20
                    ),
                ),
            ),
        )
        self.window._render_result(result)
        text = self.window.result_tables["matched"].item(0, 1).text()
        self.assertIn("最大伤害=3", text)
        self.assertIn("生命=20", text)

    def test_blue_small_charm_mf_and_all_resistance_query(self):
        target = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload = iterator.value().data(
                0,
                Qt.ItemDataRole.UserRole,
            )
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "small_charm_blue"
            ):
                target = iterator.value()
                break
            iterator += 1
        self.assertIsNotNone(target)
        self.window.tree.setCurrentItem(target)
        self.app.processEvents()

        self.window.small_charm_category_combo.setCurrentIndex(
            self.window.small_charm_category_combo.findData("其他属性")
        )
        self.window.small_charm_affix_combo.setCurrentIndex(
            self.window.small_charm_affix_combo.findData("magic_find")
        )
        self.window.small_charm_add_button.click()
        magic_find = self.window.small_charm_condition_widgets[
            "magic_find"
        ]
        magic_find[1].setText("7")
        magic_find[2].setText("7")

        self.window.small_charm_affix_combo.setCurrentIndex(
            self.window.small_charm_affix_combo.findData(
                "all_resistance"
            )
        )
        self.window.small_charm_add_button.click()
        all_resistance = self.window.small_charm_condition_widgets[
            "all_resistance"
        ]
        all_resistance[1].setText("4")
        all_resistance[2].setText("5")

        self.window.source_mode = "sample"
        self.window.start_small_charm_query()
        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()
        self.assertIsNotNone(self.window.current_result)
        self.assertGreaterEqual(
            self.window.result_tables["matched"].rowCount(),
            1,
        )

    def test_blue_jewel_entry_and_conditions(self):
        target = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload = iterator.value().data(
                0,
                Qt.ItemDataRole.UserRole,
            )
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "blue_jewel"
            ):
                target = iterator.value()
                break
            iterator += 1
        self.assertIsNotNone(target)
        self.window.tree.setCurrentItem(target)
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "blue_jewel")
        self.assertEqual(
            self.window.blue_jewel_category_combo.count(),
            4,
        )
        self.assertEqual(
            self.window.blue_jewel_affix_combo.findData(
                "max_damage_ar"
            ),
            -1,
        )
        self.assertGreaterEqual(
            self.window.blue_jewel_affix_combo.findData("max_damage"),
            0,
        )
        self.assertGreaterEqual(
            self.window.blue_jewel_affix_combo.findData("attack_rating"),
            0,
        )

        self.window.blue_jewel_affix_combo.setCurrentIndex(
            self.window.blue_jewel_affix_combo.findData(
                "enhanced_damage"
            )
        )
        self.window.blue_jewel_add_button.click()
        self.window.blue_jewel_affix_combo.setCurrentIndex(
            self.window.blue_jewel_affix_combo.findData("ias")
        )
        self.window.blue_jewel_add_button.click()
        self.app.processEvents()
        ed_widgets = self.window.blue_jewel_condition_widgets[
            "enhanced_damage"
        ]
        ias_widgets = self.window.blue_jewel_condition_widgets["ias"]
        self.assertEqual(ed_widgets[2].placeholderText(), "40")
        self.assertEqual(ias_widgets[2].placeholderText(), "15")

        result = blue_jewel_query.evaluate_rows(
            [{
                "title": "40ED 15攻速",
                "price": "10",
                "url": "",
                "shop_number": "1",
            }],
            blue_jewel_query.BlueJewelQuerySettings(
                source="sample",
                conditions=(
                    blue_jewel_query.BlueJewelCondition(
                        "enhanced_damage", 40, 40
                    ),
                    blue_jewel_query.BlueJewelCondition(
                        "ias", 15, 15
                    ),
                ),
            ),
        )
        self.window._render_result(result)
        text = self.window.result_tables["matched"].item(0, 1).text()
        self.assertIn("强化伤害=40", text)
        self.assertIn("攻击速度=15", text)
        self.assertNotIn("enhanced_damage=", text)

    def test_rare_jewel_entry_and_composable_conditions(self):
        target = None
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload = iterator.value().data(
                0,
                Qt.ItemDataRole.UserRole,
            )
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "rare_jewel"
            ):
                target = iterator.value()
                break
            iterator += 1
        self.assertIsNotNone(target)
        self.window.tree.setCurrentItem(target)
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "rare_jewel")
        self.assertEqual(
            self.window.rare_jewel_category_combo.count(),
            4,
        )

        for category, key in (
            ("核心词条", "enhanced_damage"),
            ("核心词条", "max_damage"),
            ("属性与恢复", "strength"),
            ("抗性与防御", "fire_resistance"),
        ):
            self.window.rare_jewel_category_combo.setCurrentIndex(
                self.window.rare_jewel_category_combo.findData(category)
            )
            self.window.rare_jewel_affix_combo.setCurrentIndex(
                self.window.rare_jewel_affix_combo.findData(key)
            )
            self.window.rare_jewel_add_button.click()
        self.app.processEvents()
        self.assertEqual(
            set(self.window.rare_jewel_condition_widgets),
            {
                "enhanced_damage", "max_damage",
                "strength", "fire_resistance",
            },
        )
        self.assertEqual(
            self.window.rare_jewel_condition_widgets[
                "enhanced_damage"
            ][2].placeholderText(),
            "40",
        )
        self.assertEqual(
            self.window.rare_jewel_condition_widgets[
                "max_damage"
            ][2].placeholderText(),
            "30",
        )
        self.assertEqual(
            self.window.rare_jewel_condition_widgets[
                "fire_resistance"
            ][2].placeholderText(),
            "45",
        )
        self.assertFalse(self.window.rare_jewel_add_button.isEnabled())

        result = rare_jewel_query.evaluate_rows(
            [{
                "title": "30ED 8最大 7力量 27火抗",
                "price": "10",
                "url": "",
                "shop_number": "1",
            }],
            rare_jewel_query.RareJewelQuerySettings(
                source="sample",
                conditions=(
                    rare_jewel_query.RareJewelCondition(
                        "enhanced_damage", 27, 40
                    ),
                    rare_jewel_query.RareJewelCondition(
                        "max_damage", 7, 9
                    ),
                    rare_jewel_query.RareJewelCondition(
                        "strength", 6, 9
                    ),
                    rare_jewel_query.RareJewelCondition(
                        "fire_resistance", 20, 30
                    ),
                ),
            ),
        )
        self.window._render_result(result)
        text = self.window.result_tables["matched"].item(0, 1).text()
        self.assertIn("强化伤害=30", text)
        self.assertIn("最大伤害=8", text)
        self.assertIn("火焰抗性=27", text)

    def test_blue_ring_and_amulet_entries(self):
        nodes = {}
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload = iterator.value().data(
                0,
                Qt.ItemDataRole.UserRole,
            )
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "blue_accessory"
            ):
                nodes[payload.get("slot")] = iterator.value()
            iterator += 1
        self.assertEqual(set(nodes), {"ring", "amulet", "gloves"})
        blue_parent = nodes["ring"].parent()
        pending_notes = {
            blue_parent.child(i).text(0): blue_parent.child(i).text(1)
            for i in range(blue_parent.childCount())
        }
        self.assertEqual(pending_notes["腰带"], "其他/无价值")
        self.assertEqual(pending_notes["鞋子"], "其他/无价值")

        self.window.tree.setCurrentItem(nodes["ring"])
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "blue_accessory")
        self.assertEqual(
            self.window.blue_accessory_category_combo.count(),
            4,
        )
        self.assertEqual(
            self.window.blue_accessory_category_combo.findData("技能树"),
            -1,
        )
        for key in ("fcr", "mana"):
            self.window.blue_accessory_affix_combo.setCurrentIndex(
                self.window.blue_accessory_affix_combo.findData(key)
            )
            self.window.blue_accessory_add_button.click()
        self.app.processEvents()
        self.assertEqual(
            self.window.blue_accessory_condition_widgets["fcr"][2]
            .placeholderText(),
            "10",
        )
        self.assertEqual(
            self.window.blue_accessory_condition_widgets["mana"][2]
            .placeholderText(),
            "120",
        )

        self.window.tree.setCurrentItem(nodes["gloves"])
        self.app.processEvents()
        self.assertEqual(
            self.window.blue_accessory_category_combo.count(),
            5,
        )
        self.window.blue_accessory_category_combo.setCurrentIndex(
            self.window.blue_accessory_category_combo.findData("技能树")
        )
        self.assertEqual(
            self.window.blue_accessory_affix_combo.count(),
            6,
        )
        self.window.blue_accessory_affix_combo.setCurrentIndex(
            self.window.blue_accessory_affix_combo.findData(
                "amazon_javelin"
            )
        )
        self.window.blue_accessory_add_button.click()
        self.window.blue_accessory_category_combo.setCurrentIndex(
            self.window.blue_accessory_category_combo.findData("核心词条")
        )
        self.window.blue_accessory_affix_combo.setCurrentIndex(
            self.window.blue_accessory_affix_combo.findData("ias")
        )
        self.window.blue_accessory_add_button.click()
        self.app.processEvents()
        self.assertEqual(
            self.window.blue_accessory_condition_widgets["ias"][2]
            .placeholderText(),
            "20",
        )

        self.window.tree.setCurrentItem(nodes["amulet"])
        self.app.processEvents()
        self.assertEqual(
            self.window.blue_accessory_category_combo.count(),
            5,
        )
        self.window.blue_accessory_category_combo.setCurrentIndex(
            self.window.blue_accessory_category_combo.findData("技能词条")
        )
        group_titles = [
            self.window.blue_accessory_affix_combo.itemText(index)
            for index in range(
                self.window.blue_accessory_affix_combo.count()
            )
            if self.window.blue_accessory_affix_combo.itemData(index)
            is None
        ]
        self.assertIn("──────── 法师 ────────", group_titles)
        self.assertIn("──────── 刺客 ────────", group_titles)
        self.assertIn("──────── 术士 ────────", group_titles)
        self.window.blue_accessory_affix_combo.setCurrentIndex(
            self.window.blue_accessory_affix_combo.findData(
                "sorceress_lightning"
            )
        )
        self.window.blue_accessory_add_button.click()
        self.window.blue_accessory_category_combo.setCurrentIndex(
            self.window.blue_accessory_category_combo.findData("核心词条")
        )
        self.window.blue_accessory_affix_combo.setCurrentIndex(
            self.window.blue_accessory_affix_combo.findData("fcr")
        )
        self.window.blue_accessory_add_button.click()
        self.app.processEvents()
        self.assertEqual(
            self.window.blue_accessory_condition_widgets[
                "sorceress_lightning"
            ][2].placeholderText(),
            "3",
        )
        self.assertFalse(self.window.blue_accessory_add_button.isEnabled())

        result = blue_accessory_query.evaluate_rows(
            [{
                "title": "+3闪电系技能 10FCR 27全抗",
                "price": "10",
                "url": "",
                "shop_number": "1",
            }],
            blue_accessory_query.BlueAccessoryQuerySettings(
                slot="amulet",
                source="sample",
                conditions=(
                    blue_accessory_query.BlueAccessoryCondition(
                        "sorceress_lightning", 3, 3
                    ),
                    blue_accessory_query.BlueAccessoryCondition(
                        "fcr", 10, 10
                    ),
                ),
            ),
        )
        self.window._render_result(result)
        text = self.window.result_tables["matched"].item(0, 1).text()
        self.assertIn("闪电系技能（法师）", text)
        self.assertIn("施法速度=10", text)

    def test_blue_body_armor_and_shield_entries(self):
        nodes = {}
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload = iterator.value().data(
                0,
                Qt.ItemDataRole.UserRole,
            )
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "blue_armor"
            ):
                nodes[payload.get("family")] = iterator.value()
            iterator += 1
        self.assertEqual(set(nodes), {"body", "shield"})

        self.window.tree.setCurrentItem(nodes["body"])
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "blue_armor")
        self.assertEqual(
            self.window.blue_armor_base_combo.count(),
            16,
        )
        self.window.blue_armor_socket_combo.setCurrentIndex(
            self.window.blue_armor_socket_combo.findData(4)
        )
        self.window.blue_armor_affix_combo.setCurrentIndex(
            self.window.blue_armor_affix_combo.findData("life")
        )
        self.window.blue_armor_add_button.click()
        self.app.processEvents()
        self.assertEqual(
            self.window.blue_armor_condition_widgets["life"][2]
            .placeholderText(),
            "100",
        )

        self.window.tree.setCurrentItem(nodes["shield"])
        self.app.processEvents()
        self.assertEqual(
            self.window.blue_armor_base_combo.count(),
            7,
        )
        self.window.blue_armor_base_combo.setCurrentIndex(
            self.window.blue_armor_base_combo.findData("pab")
        )
        self.window.blue_armor_socket_combo.setCurrentIndex(
            self.window.blue_armor_socket_combo.findData(4)
        )
        self.window.blue_armor_affix_combo.setCurrentIndex(
            self.window.blue_armor_affix_combo.findData(
                "all_resistance"
            )
        )
        self.window.blue_armor_add_button.click()
        self.window.blue_armor_affix_combo.setCurrentIndex(
            self.window.blue_armor_affix_combo.findData("life")
        )
        self.window.blue_armor_add_button.click()
        self.app.processEvents()
        self.assertEqual(
            self.window.blue_armor_condition_widgets[
                "all_resistance"
            ][2].placeholderText(),
            "45",
        )
        self.assertFalse(self.window.blue_armor_add_button.isEnabled())

        result = blue_armor_query.evaluate_rows(
            [{
                "title": "45全抗 60生命 4孔 神圣小盾",
                "price": "10",
                "url": "",
                "shop_number": "1",
            }],
            blue_armor_query.BlueArmorQuerySettings(
                family="shield",
                base_code="pab",
                sockets=4,
                source="sample",
                conditions=(
                    blue_armor_query.BlueArmorCondition(
                        "all_resistance", 40, 45
                    ),
                    blue_armor_query.BlueArmorCondition(
                        "life", 50, 60
                    ),
                ),
            ),
        )
        self.window._render_result(result)
        text = self.window.result_tables["matched"].item(0, 1).text()
        self.assertIn("底材：神圣小盾", text)
        self.assertIn("全抗=45", text)

    def test_blue_circlet_and_general_helmet_entries(self):
        nodes = {}
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload = iterator.value().data(
                0,
                Qt.ItemDataRole.UserRole,
            )
            if (
                isinstance(payload, dict)
                and payload.get("kind") == "blue_helmet"
            ):
                nodes[payload.get("family")] = iterator.value()
            iterator += 1
        self.assertEqual(
            set(nodes),
            {"circlet", "general", "barbarian", "druid"},
        )

        self.window.tree.setCurrentItem(nodes["circlet"])
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "blue_helmet")
        self.assertEqual(
            self.window.blue_helmet_base_combo.count(),
            5,
        )
        self.assertEqual(
            self.window.blue_helmet_category_combo.count(),
            5,
        )
        self.window.blue_helmet_category_combo.setCurrentIndex(
            self.window.blue_helmet_category_combo.findData("技能树")
        )
        self.window.blue_helmet_affix_combo.setCurrentIndex(
            self.window.blue_helmet_affix_combo.findData(
                "sorceress_lightning"
            )
        )
        self.window.blue_helmet_add_button.click()
        self.window.blue_helmet_condition_widgets[
            "sorceress_lightning"
        ][1].setText("3")
        self.window.blue_helmet_condition_widgets[
            "sorceress_lightning"
        ][2].setText("3")
        self.window.blue_helmet_category_combo.setCurrentIndex(
            self.window.blue_helmet_category_combo.findData("核心词条")
        )
        self.window.blue_helmet_affix_combo.setCurrentIndex(
            self.window.blue_helmet_affix_combo.findData("fcr")
        )
        self.window.blue_helmet_add_button.click()
        self.app.processEvents()
        self.assertEqual(
            self.window.blue_helmet_condition_widgets["fcr"][2]
            .placeholderText(),
            "20",
        )

        self.window.tree.setCurrentItem(nodes["general"])
        self.app.processEvents()
        self.assertEqual(
            self.window.blue_helmet_base_combo.count(),
            5,
        )
        self.assertEqual(
            self.window.blue_helmet_category_combo.count(),
            3,
        )
        self.window.blue_helmet_socket_combo.setCurrentIndex(
            self.window.blue_helmet_socket_combo.findData(3)
        )

        self.window.tree.setCurrentItem(nodes["barbarian"])
        self.app.processEvents()
        self.assertEqual(
            self.window.blue_helmet_base_combo.count(),
            16,
        )
        self.assertEqual(
            self.window.blue_helmet_category_combo.count(),
            5,
        )
        self.window.blue_helmet_category_combo.setCurrentIndex(
            self.window.blue_helmet_category_combo.findData("底材技能")
        )
        self.window.blue_helmet_affix_combo.setCurrentIndex(
            self.window.blue_helmet_affix_combo.findData("bo")
        )
        self.window.blue_helmet_add_button.click()
        self.app.processEvents()
        self.assertEqual(
            self.window.blue_helmet_condition_widgets["bo"][2]
            .placeholderText(),
            "3",
        )

        self.window.tree.setCurrentItem(nodes["druid"])
        self.app.processEvents()
        self.assertEqual(
            self.window.blue_helmet_base_combo.count(),
            16,
        )
        self.window.blue_helmet_category_combo.setCurrentIndex(
            self.window.blue_helmet_category_combo.findData("底材技能")
        )
        self.assertGreater(
            self.window.blue_helmet_affix_combo.count(),
            0,
        )

        result = blue_helmet_query.evaluate_rows(
            [{
                "title": "3闪电20施法 权冠2孔",
                "price": "10",
                "url": "",
                "shop_number": "1",
            }],
            blue_helmet_query.BlueHelmetQuerySettings(
                family="circlet",
                source="sample",
                conditions=(
                    blue_helmet_query.BlueHelmetCondition(
                        "sorceress_lightning", 3, 3
                    ),
                    blue_helmet_query.BlueHelmetCondition(
                        "fcr", 20, 20
                    ),
                ),
            ),
        )
        self.window._render_result(result)
        text = self.window.result_tables["matched"].item(0, 1).text()
        self.assertIn("闪电系技能（法师）", text)
        self.assertIn("施法速度=20", text)

    def test_blue_weapon_categories_and_orb_query(self):
        nodes = {}
        iterator = QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload = iterator.value().data(0, Qt.ItemDataRole.UserRole)
            if isinstance(payload, dict) and payload.get("kind") == "blue_weapon":
                nodes[payload.get("category")] = iterator.value()
            iterator += 1
        self.assertEqual(len(nodes), 16)
        self.assertIn("法球", nodes)
        self.assertIn("爪子", nodes)
        self.assertIn("标枪", nodes)
        self.assertIn("战吼武器", nodes)

        self.window.tree.setCurrentItem(nodes["法球"])
        self.app.processEvents()
        self.assertEqual(self.window.current_mode, "blue_weapon")
        self.assertEqual(self.window.blue_weapon_base_combo.count(), 16)
        self.window.blue_weapon_category_combo.setCurrentIndex(
            self.window.blue_weapon_category_combo.findData("技能词条")
        )
        self.window.blue_weapon_affix_combo.setCurrentIndex(
            self.window.blue_weapon_affix_combo.findData("sorceress_lightning")
        )
        self.window.blue_weapon_add_button.click()
        self.window.blue_weapon_category_combo.setCurrentIndex(
            self.window.blue_weapon_category_combo.findData("核心词条")
        )
        self.window.blue_weapon_affix_combo.setCurrentIndex(
            self.window.blue_weapon_affix_combo.findData("fcr")
        )
        self.window.blue_weapon_add_button.click()
        self.window.blue_weapon_category_combo.setCurrentIndex(
            self.window.blue_weapon_category_combo.findData("底材技能")
        )
        self.window.blue_weapon_affix_combo.setCurrentIndex(
            self.window.blue_weapon_affix_combo.findData("orb:连锁闪电")
        )
        self.window.blue_weapon_add_button.click()
        self.app.processEvents()
        self.assertEqual(
            self.window.blue_weapon_condition_widgets["fcr"][2].placeholderText(),
            "20",
        )
        self.assertIn(
            "orb:连锁闪电",
            self.window.blue_weapon_condition_widgets,
        )

        result = blue_weapon_query.evaluate_rows(
            [{
                "title": "次元碎片 3电系技能20FCR3连锁闪电2孔",
                "price": "10",
                "url": "",
                "shop_number": "1",
            }],
            blue_weapon_query.BlueWeaponQuerySettings(
                category="法球",
                source="sample",
                conditions=(
                    blue_weapon_query.BlueWeaponCondition("sorceress_lightning", 3, 3),
                    blue_weapon_query.BlueWeaponCondition("fcr", 20, 20),
                    blue_weapon_query.BlueWeaponCondition("orb:连锁闪电", 3, 3),
                ),
            ),
        )
        self.window._render_result(result)
        text = self.window.result_tables["matched"].item(0, 1).text()
        self.assertIn("蓝色魔法武器 · 法球", text)
        self.assertIn("施法速度=20", text)

        self.window.tree.setCurrentItem(nodes["爪子"])
        self.app.processEvents()
        self.window.blue_weapon_category_combo.setCurrentIndex(
            self.window.blue_weapon_category_combo.findData("底材技能")
        )
        self.assertTrue(
            self.window.blue_weapon_claw_tree_container.isVisibleTo(
                self.window
            )
        )
        self.assertEqual(
            self.window.blue_weapon_affix_combo.count(),
            1,
        )
        self.window.blue_weapon_claw_tree_combo.setCurrentIndex(
            self.window.blue_weapon_claw_tree_combo.findData("陷阱系")
        )
        self.app.processEvents()
        self.assertGreaterEqual(
            self.window.blue_weapon_affix_combo.findData("claw:雷光守卫"),
            0,
        )
        self.assertEqual(
            self.window.blue_weapon_affix_combo.findData("orb:连锁闪电"),
            -1,
        )
        self.window.tree.setCurrentItem(nodes["弓"])
        self.app.processEvents()
        self.assertGreaterEqual(
            self.window.blue_weapon_category_combo.findData("底材技能"),
            0,
        )
        self.assertTrue(all(
            self.window.blue_weapon_base_combo.itemText(index).startswith(
                "亚马逊"
            )
            for index in range(1, 7)
        ))
        self.window.blue_weapon_category_combo.setCurrentIndex(
            self.window.blue_weapon_category_combo.findData("底材技能")
        )
        self.assertGreaterEqual(
            self.window.blue_weapon_affix_combo.findData("bow_staff"),
            0,
        )
        self.window.tree.setCurrentItem(nodes["斧"])
        self.app.processEvents()
        self.assertEqual(
            self.window.blue_weapon_category_combo.findData("底材技能"),
            -1,
        )

    def test_yellow_ring_and_amulet_entries(self):
        nodes={}
        weapon_nodes=0
        iterator=QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload=iterator.value().data(0,Qt.ItemDataRole.UserRole)
            if isinstance(payload,dict) and payload.get("kind")=="yellow_accessory":
                nodes[payload.get("slot")]=iterator.value()
                if payload.get("slot") == "weapon": weapon_nodes += 1
            iterator+=1
        self.assertEqual(set(nodes),{"weapon","helmet","offhand","body","belt","gloves","boots","ring","amulet"})
        self.assertEqual(weapon_nodes,15)
        self.window.tree.setCurrentItem(nodes["ring"]); self.app.processEvents()
        self.assertEqual(self.window.current_mode,"yellow_accessory")
        self.assertEqual(self.window.yellow_accessory_category_combo.count(),4)
        self.assertFalse(self.window.yellow_accessory_base_area.isVisible())
        self.assertTrue(self.window.yellow_accessory_recipe_area.isHidden())
        for cat,key in (("核心词条","fcr"),("核心词条","life"),("抗性与其他","all_resistance")):
            self.window.yellow_accessory_category_combo.setCurrentIndex(self.window.yellow_accessory_category_combo.findData(cat))
            self.window.yellow_accessory_affix_combo.setCurrentIndex(self.window.yellow_accessory_affix_combo.findData(key))
            self.window.yellow_accessory_add_button.click()
        self.app.processEvents()
        self.assertEqual(set(self.window.yellow_accessory_condition_widgets),{"fcr","life","all_resistance"})
        _container, low, high, _affix = (
            self.window.yellow_accessory_condition_widgets["fcr"]
        )
        self.assertTrue(all(
            edit.maximumWidth() <= 180
            for edit in (low, high)
        ))
        result=yellow_accessory_query.evaluate_rows([{"title":"10施法40生命10全抗","price":"1","url":"","shop_number":"1"}],yellow_accessory_query.YellowAccessorySettings(slot="ring",source="sample",conditions=(yellow_accessory_query.YellowAccessoryCondition("fcr",10,10),yellow_accessory_query.YellowAccessoryCondition("life",35,40),yellow_accessory_query.YellowAccessoryCondition("all_resistance",10,15))))
        self.window._render_result(result)
        text=self.window.result_tables["matched"].item(0,1).text()
        self.assertIn("施法速度=10",text)
        self.window.tree.setCurrentItem(nodes["weapon"]); self.app.processEvents()
        self.assertTrue(self.window.yellow_accessory_base_area.isVisible())
        self.window.tree.setCurrentItem(nodes["body"]); self.app.processEvents()
        self.assertGreater(self.window.yellow_accessory_base_combo.count(),1)
        self.window.tree.setCurrentItem(nodes["belt"]); self.app.processEvents()
        self.assertEqual(self.window.yellow_accessory_base_combo.count(),1)
        self.window.show_crafted("weapon")
        self.app.processEvents()
        self.assertTrue(self.window.yellow_accessory_recipe_area.isVisible())
        self.window.show_yellow_accessory("weapon", "爪子")
        self.window.yellow_accessory_category_combo.setCurrentIndex(
            self.window.yellow_accessory_category_combo.findData("底材技能")
        )
        self.app.processEvents()
        self.assertTrue(
            self.window.yellow_accessory_claw_tree_container.isVisibleTo(
                self.window
            )
        )
        self.assertEqual(
            self.window.yellow_accessory_affix_combo.count(),
            1,
        )
        self.window.yellow_accessory_claw_tree_combo.setCurrentIndex(
            self.window.yellow_accessory_claw_tree_combo.findData("陷阱系")
        )
        self.app.processEvents()
        self.assertGreaterEqual(
            self.window.yellow_accessory_affix_combo.findData(
                "claw:雷光守卫"
            ),
            0,
        )
        self.window.show_yellow_accessory("weapon", "斧")
        self.app.processEvents()
        self.assertTrue(self.window.yellow_accessory_recipe_area.isHidden())

    def test_yellow_background_batch_confirmation_keeps_or_applies_result(self):
        settings = yellow_accessory_query.YellowAccessorySettings(
            slot="ring",
            source="sample",
        )
        partial = yellow_accessory_query.evaluate_rows(
            [
                {
                    "title": "10施法40生命10全抗",
                    "price": "1",
                    "url": "",
                    "shop_number": "partial",
                }
            ],
            settings,
        )
        partial["fetch_batch"] = {
            "initial_pages": 8,
            "total_pages": 10,
            "analyzed_pages": 8,
            "remaining_pages": 2,
            "complete": False,
            "background_pending": True,
        }
        complete = yellow_accessory_query.evaluate_rows(
            [
                {
                    "title": "10施法40生命10全抗",
                    "price": "1",
                    "url": "",
                    "shop_number": "partial",
                },
                {
                    "title": "10施法35生命9全抗",
                    "price": "2",
                    "url": "",
                    "shop_number": "background",
                },
            ],
            settings,
        )
        complete["fetch_batch"] = {
            "initial_pages": 8,
            "total_pages": 10,
            "analyzed_pages": 10,
            "remaining_pages": 0,
            "complete": True,
            "background_pending": True,
        }

        self.window._yellow_background_pending = True
        self.window._yellow_partial_result = partial
        self.window.current_result = partial
        self.window._render_result(partial)
        with patch.object(
            ui.QMessageBox,
            "question",
            return_value=ui.QMessageBox.StandardButton.No,
        ):
            self.window._yellow_accessory_query_finished(complete)
        self.assertIs(self.window.current_result, partial)
        self.assertEqual(self.window.current_result["pool_size"], 1)

        self.window._yellow_background_pending = True
        self.window._yellow_partial_result = partial
        with patch.object(
            ui.QMessageBox,
            "question",
            return_value=ui.QMessageBox.StandardButton.Yes,
        ):
            self.window._yellow_accessory_query_finished(complete)
        self.assertIs(self.window.current_result, complete)
        self.assertEqual(self.window.current_result["pool_size"], 2)

    def test_crafted_all_parts_and_recipe_conditions(self):
        nodes={}; weapon_nodes=0
        iterator=QTreeWidgetItemIterator(self.window.tree)
        while iterator.value():
            payload=iterator.value().data(0,Qt.ItemDataRole.UserRole)
            if isinstance(payload,dict) and payload.get("kind")=="crafted":
                nodes[payload.get("slot")]=iterator.value()
                if payload.get("slot")=="weapon":weapon_nodes+=1
            iterator+=1
        self.assertEqual(set(nodes),{"weapon","helmet","offhand","body","belt","gloves","boots","ring","amulet"})
        self.assertEqual(weapon_nodes,1)
        self.window.tree.setCurrentItem(nodes["helmet"]);self.app.processEvents()
        self.assertEqual(self.window.current_mode,"crafted")
        self.window.yellow_accessory_category_combo.setCurrentIndex(self.window.yellow_accessory_category_combo.findData("配方词条"))
        self.window.yellow_accessory_affix_combo.setCurrentIndex(self.window.yellow_accessory_affix_combo.findData("deadly_strike"))
        self.window.yellow_accessory_add_button.click();self.app.processEvents()
        self.assertIn("deadly_strike",self.window.yellow_accessory_condition_widgets)
        result=crafted_query.evaluate_rows([{"title":"手工头盔 10FHR 3吸血 10DS 15生命 2孔","price":"1","url":"","shop_number":"x"}],crafted_query.CraftedSettings(slot="helmet",source="sample",conditions=(crafted_query.CraftedCondition("deadly_strike",10,10),)))
        self.window._render_result(result)
        text=self.window.result_tables["matched"].item(0,1).text()
        self.assertIn("致命打击",text)
        self.window.tree.setCurrentItem(nodes["weapon"]);self.app.processEvents()
        self.assertTrue(self.window.yellow_accessory_recipe_area.isVisible())
        self.assertEqual(self.window.yellow_accessory_recipe_combo.count(),4)
        crafted_layout=self.window.yellow_accessory_recipe_area.parentWidget().layout()
        self.assertLess(
            crafted_layout.indexOf(self.window.yellow_accessory_recipe_area),
            crafted_layout.indexOf(self.window.yellow_accessory_base_area),
        )
        self.window.tree.setCurrentItem(nodes["amulet"]);self.app.processEvents()
        self.window.yellow_accessory_category_combo.setCurrentIndex(self.window.yellow_accessory_category_combo.findData("技能词条"))
        group_titles = [
            self.window.yellow_accessory_affix_combo.itemText(index)
            for index in range(
                self.window.yellow_accessory_affix_combo.count()
            )
            if self.window.yellow_accessory_affix_combo.itemData(index)
            is None
        ]
        self.assertIn("──────── 法师 ────────", group_titles)
        self.assertIn("──────── 刺客 ────────", group_titles)
        self.assertGreaterEqual(
            self.window.yellow_accessory_affix_combo.findData(
                "assassin"
            ),
            0,
        )
        self.window.yellow_accessory_category_combo.setCurrentIndex(
            self.window.yellow_accessory_category_combo.findData(
                "核心词条"
            )
        )
        self.window.yellow_accessory_affix_combo.setCurrentIndex(
            self.window.yellow_accessory_affix_combo.findData("fcr")
        )
        self.window.yellow_accessory_add_button.click()
        self.app.processEvents()
        self.assertEqual(
            self.window.yellow_accessory_condition_widgets["fcr"][2]
            .placeholderText(),
            "20",
        )

    def test_sharp_charm_compound_condition_ui(self):
        self.window.show_grand_charm()
        self.window.grand_charm_category_combo.setCurrentIndex(
            self.window.grand_charm_category_combo.findData(
                "伤害类"
            )
        )
        self.window.grand_charm_affix_combo.setCurrentIndex(
            self.window.grand_charm_affix_combo.findData(
                "max_damage_ar"
            )
        )
        self.window.grand_charm_add_button.click()
        self.app.processEvents()
        widgets = self.window.grand_charm_condition_widgets[
            "max_damage_ar"
        ]
        self.assertEqual(len(widgets), 3)
        self.assertEqual(
            set(widgets[1]),
            {"max_damage", "attack_rating"},
        )
        self.assertEqual(
            widgets[1]["max_damage"][0].placeholderText(),
            "0",
        )
        self.assertEqual(
            widgets[1]["max_damage"][1].placeholderText(),
            "14",
        )
        self.assertEqual(
            widgets[1]["attack_rating"][1].placeholderText(),
            "132",
        )
        self.window.grand_charm_affix_combo.setCurrentIndex(
            self.window.grand_charm_affix_combo.findData(
                "attack_rating"
            )
        )
        self.window.grand_charm_add_button.click()
        self.app.processEvents()
        attack_rating = self.window.grand_charm_condition_widgets[
            "attack_rating"
        ]
        self.assertEqual(attack_rating[3]["label"], "命中率")
        self.assertEqual(attack_rating[2].placeholderText(), "132")

    def test_sample_query_runs_through_background_worker_and_renders(self):
        self.window.show_item("chance-guards")
        self.window.source_mode = "sample"
        self.window.start_query()
        self.assertIsNotNone(self.window.worker)

        loop = QEventLoop()
        self.window.worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        self.app.processEvents()

        self.assertFalse(self.window.worker.isRunning())
        self.assertIsNotNone(self.window.current_result)
        self.assertGreater(self.window.current_result["pool_size"], 0)
        self.assertGreater(
            self.window.result_tables["matched"].rowCount(),
            0,
        )


if __name__ == "__main__":
    unittest.main()
