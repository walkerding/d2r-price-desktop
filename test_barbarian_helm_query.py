from __future__ import annotations

import unittest

import barbarian_helm_query


class BarbarianHelmetQueryTests(unittest.TestCase):
    def test_explicit_three_bo_and_three_socket_is_matched(self):
        row = barbarian_helm_query.standardize_listing({
            "title": "尖牙盔 3战斗命令 3bo 任务3孔 5bo头底材",
            "price": "20",
        })
        self.assertEqual(row["base"], "牙骨盔")
        self.assertEqual(row["bo"], 3)
        self.assertEqual(row["socket_state"], "socketable3")

    def test_five_bo_shorthand_defaults_to_three_bo(self):
        row = barbarian_helm_query.standardize_listing({
            "title": "5BO底材 3孔",
            "price": "10",
        })
        self.assertEqual(row["bo"], 3)
        self.assertEqual(row["bo_source"], "5BO/5波简称")
        self.assertEqual(row["socket_state"], "natural3")

    def test_five_wave_shorthand_and_ethereal_listing_remain_queryable(self):
        cases = (
            "3战斗号令3孔娃娃头底材可以做5bo头5战/5呐喊无形飞机头",
            "任务3孔5波头五波头",
        )
        result = barbarian_helm_query.evaluate_rows(
            [{"title": title, "price": "1"} for title in cases],
            barbarian_helm_query.BarbarianHelmetQuerySettings(),
        )
        self.assertEqual(len(result["groups"]["matched"]), 2)
        self.assertEqual(
            {row["bo"] for row in result["groups"]["matched"]},
            {3},
        )

    def test_two_bo_and_two_socket_are_unusable(self):
        row = barbarian_helm_query.standardize_listing({
            "title": "2战斗命令 2孔 娃娃头底材",
            "price": "2",
        })
        self.assertEqual(row["bo"], 2)
        self.assertEqual(row["socket_state"], "invalid")
        result = barbarian_helm_query.evaluate_rows(
            [{"title": "2战斗命令 2孔 娃娃头底材", "price": "2"}],
            barbarian_helm_query.BarbarianHelmetQuerySettings(),
        )
        self.assertEqual(len(result["groups"]["outside"]), 1)

    def test_bc_and_fi_are_bonus_fields(self):
        row = barbarian_helm_query.standardize_listing({
            "title": "3战斗命令 3战斗指挥 3寻物 天然3孔",
            "price": "50",
        })
        self.assertEqual(row["bo"], 3)
        self.assertEqual(row["bc"], 3)
        self.assertEqual(row["fi"], 3)
        self.assertEqual(row["socket_state"], "natural3")

    def test_socket_mode_and_bonus_filters(self):
        raw = [
            {"title": "3战斗命令 天然3孔", "price": "10"},
            {"title": "3战斗命令 无孔", "price": "20"},
            {"title": "3战斗命令 3战斗指挥 天生3孔", "price": "30"},
        ]
        natural = barbarian_helm_query.evaluate_rows(
            raw,
            barbarian_helm_query.BarbarianHelmetQuerySettings(
                socket_mode="天然3孔",
            ),
        )
        self.assertEqual(
            [row["price"] for row in natural["groups"]["matched"]],
            ["10", "30"],
        )

        with_bc = barbarian_helm_query.evaluate_rows(
            raw,
            barbarian_helm_query.BarbarianHelmetQuerySettings(
                require_bc=True,
            ),
        )
        self.assertEqual(
            [row["price"] for row in with_bc["groups"]["matched"]],
            ["30"],
        )

    def test_form_filter_supports_tangible_ethereal_and_unlimited(self):
        raw = [
            {"title": "3战斗命令 天然3孔", "price": "10"},
            {"title": "3战斗命令 天然3孔 无形", "price": "20"},
        ]
        unlimited = barbarian_helm_query.evaluate_rows(
            raw,
            barbarian_helm_query.BarbarianHelmetQuerySettings(form="不限"),
        )
        self.assertEqual(len(unlimited["groups"]["matched"]), 2)

        tangible = barbarian_helm_query.evaluate_rows(
            raw,
            barbarian_helm_query.BarbarianHelmetQuerySettings(form="有形"),
        )
        self.assertEqual(
            [row["price"] for row in tangible["groups"]["matched"]],
            ["10"],
        )

        ethereal = barbarian_helm_query.evaluate_rows(
            raw,
            barbarian_helm_query.BarbarianHelmetQuerySettings(form="无形"),
        )
        self.assertEqual(
            [row["price"] for row in ethereal["groups"]["matched"]],
            ["20"],
        )

    def test_enhanced_defense_range_is_filtered(self):
        raw = [
            {"title": "3战斗命令 天然3孔 15ED", "price": "15"},
            {"title": "3战斗命令 天然3孔 5ED", "price": "5"},
        ]
        result = barbarian_helm_query.evaluate_rows(
            raw,
            barbarian_helm_query.BarbarianHelmetQuerySettings(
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


if __name__ == "__main__":
    unittest.main()
