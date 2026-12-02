from __future__ import annotations

import unittest

import body_armor_query as query


class BodyArmorQueryTests(unittest.TestCase):
    def test_ethereal_defense_bounds_for_selected_and_unlimited_base(self):
        self.assertEqual(query.defense_bounds(), (541, 1036))
        self.assertEqual(query.defense_bounds("uui"), (541, 807))

    def test_ethereal_natural_four_socket_listing(self):
        row = query.standardize_listing({
            "title": "无形4孔 789防御 地狱铸甲 低需求 刚毅",
            "price": "20",
        })
        self.assertEqual(row["base"], "地狱铸甲")
        self.assertEqual(row["form"], "无形")
        self.assertEqual(row["socket_state"], "natural4")
        self.assertEqual(row["sockets"], 4)
        self.assertEqual(row["defense"], 789)
        self.assertEqual(row["required_strength"], 177)

    def test_task_socket_is_not_treated_as_current_socket(self):
        row = query.standardize_listing({
            "title": "无形圣甲虫壳皮甲，防御678，任务打孔4孔",
            "price": "10",
        })
        self.assertEqual(row["socket_state"], "task4")
        self.assertEqual(row["sockets"], 0)
        self.assertEqual(row["defense"], 678)

    def test_missing_socket_wording_defaults_to_current_zero(self):
        row = query.standardize_listing({
            "title": "无形漆甲742防御",
            "price": "5",
        })
        self.assertEqual(row["socket_state"], "implicit_empty")
        self.assertEqual(row["sockets"], 0)

    def test_ed_derives_ethereal_defense(self):
        row = query.standardize_listing({
            "title": "无形圣甲虫壳 15ED 15耐久 任务4S",
            "price": "30",
        })
        self.assertEqual(row["enhanced_defense"], 15)
        self.assertEqual(row["defense_source"], "derived")
        self.assertEqual(row["defense"], 818)

    def test_enhanced_defense_range_is_filtered(self):
        raw = [
            {"title": "无形灰幕寿衣 15ED 700防御 4孔", "price": "15"},
            {"title": "无形灰幕寿衣 5ED 650防御 4孔", "price": "5"},
        ]
        result = query.evaluate_rows(
            raw,
            query.BodyArmorQuerySettings(
                sockets=(4,),
                enhanced_defense=(15, 15),
            ),
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["matched"]],
            ["15"],
        )
        self.assertEqual(
            {row["price"] for row in result["groups"]["outside"]},
            {"5"},
        )

    def test_large_value_marked_as_ed_is_treated_as_suspected_defense(self):
        row = query.standardize_listing({
            "title": "无形暗影板甲 810ed 刚毅底材",
            "price": "10",
        })
        self.assertIsNone(row["enhanced_defense"])
        self.assertEqual(row["defense_source"], "suspected_ed_typo")
        self.assertEqual(row["defense"], 810)

    def test_defense_range_is_not_collapsed_to_one_value(self):
        row = query.standardize_listing({
            "title": "无形灰幕寿衣 671~700防御 4孔",
            "price": "1",
        })
        self.assertEqual(row["defense_source"], "ambiguous")
        self.assertIsNone(row["defense"])

    def test_strength_and_socket_filters(self):
        raw = [
            {"title": "无形灰幕寿衣 天然4孔 700防", "price": "10"},
            {"title": "无形暗影板甲 4孔 900防", "price": "20"},
            {"title": "无形炎魔皮 3孔 700防", "price": "30"},
        ]
        result = query.evaluate_rows(
            raw,
            query.BodyArmorQuerySettings(
                strength_mode="不超过200",
                sockets=(0, 4),
            ),
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["matched"]],
            ["10"],
        )
        self.assertEqual(
            {row["title"] for row in result["groups"]["outside"]},
            {
                "无形暗影板甲 4孔 900防",
                "无形炎魔皮 3孔 700防",
            },
        )

        include_three = query.evaluate_rows(
            raw,
            query.BodyArmorQuerySettings(
                strength_mode="不超过200",
                sockets=(0, 3, 4),
            ),
        )
        self.assertEqual(
            [row["price"] for row in include_three["groups"]["matched"]],
            ["10", "30"],
        )

    def test_tangible_listing_is_not_ethereal_candidate(self):
        row = query.standardize_listing({
            "title": "有型3孔灰幕寿衣 456防",
            "price": "2",
        })
        self.assertEqual(row["category"], "not_ethereal")

    def test_comparison_base_does_not_override_primary_listing(self):
        row = query.standardize_listing({
            "title": "龙皮甲 轻甲 536防御 极品！大半身甲 巨胸甲 和执政官铠甲一样",
            "price": "3",
        })
        self.assertEqual(row["base"], "龙皮甲")
        self.assertNotEqual(row["category"], "bundle")

    def test_multiple_ethereal_items_are_bundle(self):
        row = query.standardize_listing({
            "title": "无形炎魔皮，防御673，无形统治者板甲，防御658，或者盒子打孔",
            "price": "1",
        })
        self.assertEqual(row["category"], "bundle")


if __name__ == "__main__":
    unittest.main()
