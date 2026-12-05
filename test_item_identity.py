# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

import item_identity


class ItemIdentityTests(unittest.TestCase):
    def test_unique_item_uses_base_then_name_above_it(self):
        result = item_identity.identify_lines([
            "奥马斯之袍",
            "灰幕寿衣",
            "防御：550",
            "+3 暴风雪（仅限法师）",
        ])
        self.assertEqual(result.subject, "装备")
        self.assertEqual(result.category, "暗金")
        self.assertEqual(result.base_name, "灰幕寿衣")
        self.assertEqual(result.candidates[0].name, "奥玛斯之袍")
        self.assertFalse(result.unresolved)

    def test_unique_with_base_only_in_unique_catalog(self):
        result = item_identity.identify_lines([
            "地狱禁卫的意志",
            "死者面甲",
            "防御：500",
        ])
        self.assertEqual(result.category, "暗金")
        self.assertEqual(result.base_name, "死者面甲")
        self.assertEqual(result.candidates[0].name, "地狱禁卫的意志")

    def test_white_base_is_identified_from_first_line(self):
        result = item_identity.identify_lines([
            "灰幕寿衣",
            "防御：500",
            "需要力量：77",
        ])
        self.assertEqual(result.category, "白装底材")
        self.assertEqual(result.base_name, "灰幕寿衣")
        self.assertFalse(result.unresolved)

    def test_runeword_name_is_matched_above_base(self):
        result = item_identity.identify_lines([
            "精神",
            "统治者大盾",
            "4孔",
        ])
        self.assertEqual(result.category, "符文之语")
        self.assertEqual(result.base_name, "统治者大盾")
        self.assertEqual(result.candidates[0].name, "精神")

    def test_charm_jewel_and_currency_are_classified_as_items(self):
        charm = item_identity.identify_lines([
            "小型护身符",
            "7% 更佳机会取得魔法物品",
            "5 全抗",
        ])
        self.assertEqual(
            (charm.subject, charm.category),
            ("道具", "护身符"),
        )

        jewel = item_identity.identify_lines([
            "珠宝",
            "15% 提高攻击速度",
        ])
        self.assertEqual(
            (jewel.subject, jewel.category),
            ("道具", "珠宝"),
        )

        currency = item_identity.identify_lines(["33号符文"])
        self.assertEqual(
            (currency.subject, currency.category),
            ("道具", "通货"),
        )

    def test_named_blue_or_rare_item_does_not_become_white(self):
        result = item_identity.identify_lines([
            "珠宝匠之稳定的权冠",
            "权冠",
            "+20% 快速施法",
            "3孔",
        ])
        self.assertEqual(result.subject, "装备")
        self.assertEqual(result.category, "蓝装/黄装/手工候选")
        self.assertTrue(result.unresolved)

    def test_title_color_resolves_blue_yellow_and_crafted_quality(self):
        blue = item_identity.identify_lines(
            ["珠宝匠之稳定的权冠", "权冠", "+20% 快速施法"],
            colors=["blue", "neutral", "neutral"],
        )
        self.assertEqual(blue.category, "蓝装")
        self.assertFalse(blue.unresolved)

        yellow = item_identity.identify_lines(
            ["痛苦之环", "戒指", "+10% 快速施法"],
            colors=["yellow", "neutral", "neutral"],
        )
        self.assertEqual(yellow.category, "黄装")
        self.assertFalse(yellow.unresolved)

        crafted = item_identity.identify_lines(
            ["血术之戒", "戒指", "+10% 快速施法"],
            colors=["orange", "neutral", "neutral"],
        )
        self.assertEqual(crafted.category, "手工装")
        self.assertFalse(crafted.unresolved)

    def test_alternate_base_translations_and_colored_layout(self):
        javelin = item_identity.identify_lines([
            "女杰标枪",
            "标枪",
            "+3 标枪和长矛技能",
        ])
        self.assertEqual(javelin.base_name, "女族长标枪")
        self.assertEqual(
            javelin.category,
            "蓝装/黄装/手工候选",
        )

        boots = item_identity.identify_lines([
            "腐行之轻铠靴",
            "轻铠靴",
            "防御：40",
        ])
        self.assertEqual(boots.base_name, "轻板甲靴")
        self.assertEqual(
            boots.category,
            "蓝装/黄装/手工候选",
        )

        necro_head = item_identity.identify_lines([
            "施法者之僵尸头颅",
            "僵尸头颅",
            "+3 骨矛",
        ])
        self.assertEqual(necro_head.base_name, "邪身头骨")
        self.assertEqual(
            necro_head.category,
            "蓝装/黄装/手工候选",
        )

    def test_upgraded_unique_base_still_matches_unique_name(self):
        result = item_identity.identify_lines([
            "黄金裹腰",
            "巨战腰带",
            "防御：80",
        ])
        self.assertEqual(result.category, "暗金")
        self.assertEqual(result.base_name, "战争腰带")
        self.assertEqual(result.candidates[0].name, "黄金裹腰")
        self.assertIn(
            "巨战腰带",
            result.evidence[0],
        )
        self.assertFalse(result.unresolved)

    def test_chance_guards_common_alias_matches(self):
        result = item_identity.identify_lines([
            "运气手",
            "链甲手套",
            "防御：30",
        ])
        self.assertEqual(result.category, "暗金")
        self.assertEqual(result.base_name, "链甲手套")
        self.assertEqual(result.candidates[0].name, "运气守护")

    def test_d2core_base_index_contains_full_multilingual_catalog(self):
        self.assertGreaterEqual(len(item_identity.BASES), 690)
        expected_aliases = {
            "女族长标枪": ("女傑標槍", "Matriarchal Javelin"),
            "轻板甲靴": ("輕鎧靴", "Light Plated Boots"),
            "邪身头骨": ("殭屍頭顱", "Zombie Head"),
        }
        by_name = {
            base.name: base
            for base in item_identity.BASES
        }
        for name, aliases in expected_aliases.items():
            self.assertIn(name, by_name)
            for alias in aliases:
                self.assertIn(alias, by_name[name].aliases)


if __name__ == "__main__":
    unittest.main()
