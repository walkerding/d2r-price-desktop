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


if __name__ == "__main__":
    unittest.main()
