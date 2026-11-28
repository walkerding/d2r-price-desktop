from __future__ import annotations

import unittest
from unittest import mock

import core
from rainbow_facet import parse_title


class RainbowFacetTests(unittest.TestCase):
    def test_negative_positive_pair(self):
        result = parse_title("彩虹刻面 -3+4冰珠")
        self.assertTrue(result.is_facet)
        self.assertEqual(result.system, "冰霜")
        self.assertEqual(result.enemy_resistance, 3)
        self.assertEqual(result.skill_damage, 4)

    def test_compact_pair(self):
        result = parse_title("35电珠 +3电伤 -5电抗")
        self.assertEqual(result.system, "闪电")
        self.assertEqual(result.skill_damage, 3)
        self.assertEqual(result.enemy_resistance, 5)

    def test_compact_pair_with_plain_element(self):
        result = parse_title("55火 彩虹刻面")
        self.assertEqual(result.system, "火焰")
        self.assertEqual(result.skill_damage, 5)
        self.assertEqual(result.enemy_resistance, 5)

    def test_trigger_then_compact_value_and_colour(self):
        result = parse_title("电珠活55祖母绿")
        self.assertEqual(result.system, "闪电")
        self.assertEqual(result.trigger, "升级时触发")
        self.assertEqual(result.skill_damage, 5)
        self.assertEqual(result.enemy_resistance, 5)

    def test_new_unique_jewel_with_bad_range_is_rejected(self):
        result = parse_title("新电珠 -7+5 蓝色")
        self.assertFalse(result.is_facet)

    def test_trigger(self):
        death = parse_title("-5+4死冰珠")
        level = parse_title("5/5升冰珠")
        self.assertEqual(death.trigger, "死亡时触发")
        self.assertEqual(level.trigger, "升级时触发")

    def test_compact_after_jewel(self):
        result = parse_title("冰珠子-44")
        self.assertEqual(result.system, "冰霜")
        self.assertEqual(result.skill_damage, 4)
        self.assertEqual(result.enemy_resistance, 4)

    def test_unrelated_jewel_is_rejected(self):
        result = parse_title("安头珠 26火抗8力量5敏捷")
        self.assertFalse(result.is_facet)

    def test_mixed_elements_are_flagged(self):
        result = parse_title("彩虹刻面 4电伤 -5冰抗 +4-电 4电")
        self.assertIn("伤害体系", result.conflicts)

    def test_compact_marketplace_shorthand_is_normalized(self):
        cases = {
            "55毒 白色 死": ("毒素", 5, 5, "死亡时触发"),
            "54毒 +5-4": ("毒素", 5, 4, None),
            "毒株 5 4": ("毒素", 5, 4, None),
            "45毒": ("毒素", 4, 5, None),
            "54死冰": ("冰霜", 5, 4, "死亡时触发"),
            "34冰 死珠": ("冰霜", 3, 4, "死亡时触发"),
            "43冰 升珠": ("冰霜", 4, 3, "升级时触发"),
            "+3-4 火 人在秒发": ("火焰", 3, 4, None),
            "34火 死珠": ("火焰", 3, 4, "死亡时触发"),
            "43火 升珠": ("火焰", 4, 3, "升级时触发"),
        }
        for title, expected in cases.items():
            row = core._standardize_listing(
                "rainbow-facet",
                {"title": title, "price": "1"},
            )
            self.assertTrue(row["identity_confident"], title)
            self.assertEqual(row["values"]["技能伤害"], expected[1], title)
            self.assertEqual(row["values"]["-敌人抗性"], expected[2], title)
            self.assertEqual(row["mutex"][0], expected[0], title)
            if expected[3]:
                self.assertIn(expected[3], row["mutex"], title)

    def test_normalized_listing_groups(self):
        rows = [
            {"title": "彩虹刻面 -3+4冰珠", "price": 10,
             "url": "u1", "shop_number": "s1"},
            {"title": "+3-4绿色升火珠", "price": 11,
             "url": "u2", "shop_number": "s2"},
            {"title": "彩虹刻面 4电伤 -5冰抗 +4-电 4电", "price": 12,
             "url": "u3", "shop_number": "s3"},
            {"title": "新毒珠-6+6，4经验34mf", "price": 13,
             "url": "u4", "shop_number": "s4"},
            {"title": "39ED 4精力", "price": 14,
             "url": "u5", "shop_number": "s5"},
            {"title": "狮鹫之眼 已打孔镶嵌+3-3电珠", "price": 15,
             "url": "u6", "shop_number": "s6"},
        ]
        with mock.patch.object(core, "_load_sample", return_value=rows):
            result = core.run_query(
                "rainbow-facet",
                core.QuerySettings(source="sample"),
            )
        self.assertEqual(len(result["groups"]["matched"]), 2)
        first = result["groups"]["matched"][0]
        self.assertEqual(first["values"], {
            "技能伤害": 4,
            "-敌人抗性": 3,
        })
        self.assertEqual(first["mutex"], ["冰霜"])
        self.assertEqual(len(result["groups"]["unknown"]), 1)
        self.assertEqual(len(result["groups"]["over"]), 0)
        self.assertEqual(len(result["groups"]["unrecognised"]), 3)


if __name__ == "__main__":
    unittest.main()
