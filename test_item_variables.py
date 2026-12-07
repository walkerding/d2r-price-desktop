# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

import item_identity
import item_variables


class ItemVariableTests(unittest.TestCase):
    def test_ormus_variables_and_random_skill_are_matched(self):
        lines = (
            "奥玛斯之袍",
            "灰幕寿衣",
            "防御:550",
            "+3 暴风雪(仅限法师)",
            "+15%冰霜技能伤害",
            "+15%闪电技能伤害",
            "+15%火焰技能伤害",
            "+10%法力回复",
        )
        extraction = item_variables.extract_variables(
            "ormus-robes",
            "奥玛斯之袍",
            "暗金",
            lines,
            start_line=2,
        )
        self.assertEqual(len(extraction.definitions), 6)
        self.assertEqual(extraction.matched_count, 5)
        values = {
            match.definition.label: (match.value, match.status)
            for match in extraction.matches
        }
        self.assertEqual(values["冰霜技能伤害"], (15, "matched"))
        self.assertEqual(values["闪电技能伤害"], (15, "matched"))
        self.assertEqual(values["火焰技能伤害"], (15, "matched"))
        self.assertEqual(values["法力回复"], (10, "matched"))
        self.assertEqual(
            values["随机法师技能（+3）"],
            (3, "matched"),
        )

    def test_negative_enemy_resistance_values_are_normalized(self):
        extraction = item_variables.extract_variables(
            "hellwardens-will",
            "地狱禁卫的意志",
            "暗金",
            (
                "地狱禁卫的意志",
                "死者面甲",
                "-8%敌人的魔法抗性",
                "-7%敌人的火焰抗性",
                "190%强化防御",
                "+5每次消灭恢复的法力",
            ),
            start_line=2,
        )
        self.assertEqual(extraction.matched_count, 4)
        values = {
            match.definition.label: match.value
            for match in extraction.matches
        }
        self.assertEqual(values["敌人的魔法抗性"], 8)
        self.assertEqual(values["敌人的火焰抗性"], 7)
        self.assertEqual(values["强化防御"], 190)
        self.assertEqual(values["每次消灭恢复的法力"], 5)

    def test_andariel_tooltip_aliases_and_noisy_ui_lines_are_handled(self):
        lines = (
            "安达莉尔的面容",
            "佣兵用,弓马过渡用",
            "[10LL/150ED/30STR]",
            "恶魔头盖骨面具[精]★",
            "防御:339",
            "耐久度:10/20",
            "菲泽尔",
            "需要力量:102",
            "需要等级:83",
            "等级90沙漠佣",
            "被击中时有15%机会施展等级15剧毒新星",
            "生命",
            "212042所有技能",
            "+20%提升攻击速度(IAS)",
            "力量",
            "52%",
            "10%生命于击中时偷取(LL)",
            "敏捷",
            "小霜抗性",
            "75%",
            "+119%增强防御(EDef)",
            "104年30为量(STR电抗性",
            "伤害",
            "80%",
            "防御",
            "85%",
            "抗火(FR)-30%",
            "抗毒(PR)+70%",
            "等级3涂毒(7/20聚气)",
        )
        extraction = item_variables.extract_variables(
            "andariels-visage",
            "安达莉尔的面貌",
            "暗金",
            lines,
            start_line=4,
        )
        values = {
            match.definition.label: match
            for match in extraction.matches
        }
        life_steal = values["击中时偷取生命"]
        strength = values["力量"]
        self.assertEqual((life_steal.value, life_steal.status), (10, "matched"))
        self.assertEqual(life_steal.line_index, 16)
        self.assertEqual((strength.value, strength.status), (30, "matched"))
        self.assertEqual(strength.line_index, 21)

    def test_bloodpact_skill_scope_can_be_on_a_separate_ocr_line(self):
        lines = (
            "血契碎片",
            "秘银刺",
            "+1 所有技能",
            "+30% 更快速施法",
            "+3 至束缚恶魔",
            "(仅限术士)",
            "+3 至红液沸腾",
            "(仅限术士)",
            "+3 至血誓(仅限术士)",
            "+14%生命最大值",
            "27%额外几率获得魔法物品",
        )
        extraction = item_variables.extract_variables(
            "bloodpact-shard",
            "血契碎片",
            "暗金",
            lines,
            start_line=2,
        )
        values = {
            match.definition.label: match.value
            for match in extraction.matches
        }
        self.assertEqual(values["至束缚恶魔（仅限术士）"], 3)
        self.assertEqual(values["至红液沸腾（仅限术士）"], 3)
        self.assertEqual(values["至血誓（仅限术士）"], 3)

    def test_thunderstroke_fixed_attack_speed_is_not_a_variable(self):
        definitions = item_variables.definitions_for(
            "thunderstroke",
            "暗金",
        )
        labels = {
            definition.label
            for definition in definitions
        }
        self.assertNotIn("攻击速度", labels)
        self.assertNotIn("提高攻击速度", labels)
        self.assertEqual(
            {"标枪和长矛技能 (仅限亚马逊)", "强化伤害"},
            labels,
        )

    def test_set_item_variables_are_matched(self):
        extraction = item_variables.extract_variables(
            "tal_rasha_belt",
            "塔拉夏腰带",
            "套装",
            (
                "塔拉夏腰带",
                "编织腰带",
                "防御:38",
                "13%额外几率获得魔法物品",
            ),
            start_line=2,
        )
        self.assertEqual(extraction.matched_count, 2)
        values = {
            match.definition.label: match.value
            for match in extraction.matches
        }
        self.assertEqual(values["防御"], 38)
        self.assertEqual(values["MF"], 13)

    def test_fixed_socket_affix_is_treated_as_an_item_term(self):
        extraction = item_variables.extract_variables(
            "black-hades",
            "黑色黑帝斯",
            "暗金",
            (
                "黑色黑帝斯",
                "混沌护甲",
                "防御:500",
                "镶孔 (3)",
            ),
            start_line=2,
        )
        socket_matches = [
            match
            for match in extraction.matches
            if match.definition.label == "孔数"
        ]
        self.assertEqual(len(socket_matches), 1)
        self.assertEqual(socket_matches[0].value, 3)
        self.assertEqual(socket_matches[0].status, "matched")

    def test_identity_uses_variable_hits_as_evidence(self):
        result = item_identity.identify_lines([
            "奥玛斯之袍",
            "灰幕寿衣",
            "+3 暴风雪(仅限法师)",
            "+15%冰霜技能伤害",
            "+15%闪电技能伤害",
            "+15%火焰技能伤害",
            "+10%法力回复",
        ])
        self.assertEqual(result.candidates[0].name, "奥玛斯之袍")
        self.assertEqual(result.candidates[0].key, "ormus-robes")
        self.assertTrue(any(
            evidence.startswith("变量命中：4/6")
            or evidence.startswith("变量命中：5/6")
            for evidence in result.candidates[0].evidence
        ))

    def test_runeword_variable_uses_max_defense_marker(self):
        extraction = item_variables.extract_variables(
            "runeword:body_armor:enigma",
            "谜团",
            "符文之语",
            (
                "谜团",
                "[MAX:775DEF]",
                "法师铠甲|扩轻[底3:261]",
                "防御:1042",
                "耐久度(DUR):60/60",
                "+11%强化防御(EDef)",
                "镶孔 (3)",
            ),
            start_line=1,
        )
        self.assertEqual(extraction.matched_count, 1)
        match = extraction.matches[0]
        self.assertEqual(match.definition.label, "符文防御")
        self.assertEqual(match.value, 775)
        self.assertEqual(match.line_index, 1)

    def test_runeword_boundary_keeps_canonical_metadata_but_ignores_seller_annotation(self):
        lines = (
            "[MAX:100ED/60PR]",
            "解药",
            "覆面甲[精]",
            "防御:500",
            "+92% 强化防御(EDef)",
            "抗毒 +42%",
        )
        extraction = item_variables.extract_variables(
            "runeword:helmet:cure",
            "解药",
            "符文之语",
            lines,
            start_line=3,
            allow_pre_start_metadata=True,
        )
        located = [
            match
            for match in extraction.matches
            if match.line_index is not None
        ]
        self.assertEqual(len(located), 1)
        self.assertEqual(located[0].definition.label, "强化防御")
        self.assertEqual(located[0].value, 92)
        self.assertEqual(located[0].line_index, 4)

        canonical = item_variables.extract_variables(
            "runeword:body_armor:enigma",
            "谜团",
            "符文之语",
            (
                "谜团",
                "[MAX:775DEF]",
                "法师铠甲",
                "防御:1042",
            ),
            start_line=3,
            allow_pre_start_metadata=True,
        )
        match = canonical.matches[0]
        self.assertEqual((match.definition.label, match.value), (
            "符文防御",
            775,
        ))
        self.assertEqual(match.line_index, 1)

    def test_white_base_variables_match_defense_durability_and_sockets(self):
        extraction = item_variables.extract_base_variables(
            "灰幕寿衣",
            (
                "灰幕寿衣",
                "防御:500",
                "耐久度(DUR):20/20",
                "需要力量:77",
                "镶孔 (4)",
            ),
            start_line=1,
        )
        values = {
            match.definition.label: (match.value, match.status)
            for match in extraction.matches
        }
        self.assertEqual(values["防御"], (500, "matched"))
        self.assertEqual(values["耐久度"], (20, "matched"))
        self.assertEqual(values["孔数"], (4, "matched"))


if __name__ == "__main__":
    unittest.main()
