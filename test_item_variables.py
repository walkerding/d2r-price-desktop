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


if __name__ == "__main__":
    unittest.main()
