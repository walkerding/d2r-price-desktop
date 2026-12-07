# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

import base_info


class BaseInfoTests(unittest.TestCase):
    def test_armor_fields_are_normalized_instead_of_treated_as_variables(self):
        extraction = base_info.extract_base_info(
            "灰幕寿衣",
            (
                "灰幕寿衣",
                "防御：500",
                "耐久度：20/20",
                "+15% 增强防御",
                "+15% 增强耐久",
                "镶孔 (4)",
                "需要等级：65",
            ),
            base_line=0,
        )
        values = extraction.normalized
        self.assertEqual(values["form"], "有形")
        self.assertEqual(values["defense"], "500")
        self.assertEqual(values["enhanced_defense"], "15")
        self.assertEqual(values["durability"], "20/20")
        self.assertEqual(values["enhanced_durability"], "15")
        self.assertEqual(values["sockets"], "4")
        self.assertNotIn("需要等级：65", extraction.unmatched_lines)

    def test_all_query_fields_remain_visible_when_some_are_missing(self):
        extraction = base_info.extract_base_info(
            "灰幕寿衣",
            (
                "灰幕寿衣",
                "防御：450",
            ),
            base_line=0,
        )
        by_key = {
            field.key: field
            for field in extraction.fields
        }
        self.assertEqual(by_key["form"].value, "有形")
        self.assertEqual(by_key["defense"].value, "450")
        self.assertEqual(by_key["enhanced_defense"].value, "")
        self.assertEqual(by_key["enhanced_durability"].value, "")
        self.assertEqual(by_key["sockets"].value, "")
        self.assertEqual(by_key["enhanced_defense"].status, "未找到")

    def test_ethereal_form_and_weapon_fields(self):
        extraction = base_info.extract_base_info(
            "狂战斧",
            (
                "狂战斧",
                "无形",
                "双手伤害：30-70",
                "耐久度：40/40",
                "+15% 增强伤害",
                "+10% 增强耐久",
                "6孔",
            ),
            base_line=0,
        )
        values = extraction.normalized
        self.assertEqual(values["form"], "无形")
        self.assertEqual(values["damage"], "30-70")
        self.assertEqual(values["enhanced_damage"], "15")
        self.assertEqual(values["enhanced_durability"], "10")
        self.assertEqual(values["sockets"], "6")


if __name__ == "__main__":
    unittest.main()
