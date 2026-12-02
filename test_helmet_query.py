from __future__ import annotations

import unittest

import helmet_query


class HelmetQueryTests(unittest.TestCase):
    def test_defense_text_accepts_single_value_and_ranges(self):
        self.assertEqual(
            helmet_query.parse_defense_text("210"),
            (210, 210),
        )
        self.assertEqual(
            helmet_query.parse_defense_text("200-215"),
            (200, 215),
        )
        self.assertEqual(
            helmet_query.parse_defense_text("200～215"),
            (200, 215),
        )
        with self.assertRaises(ValueError):
            helmet_query.parse_defense_text("215-200")

    def test_listing_fields_are_standardized(self):
        row = helmet_query.standardize_listing({
            "title": "恶魔头骨9ED 168防",
            "price": "8.8",
        })
        self.assertEqual(row["base"], "恶魔面甲")
        self.assertEqual(row["enhanced_defense"], 9)
        self.assertEqual(row["defense"], 168)
        self.assertEqual(row["required_strength"], 102)

        ethereal = helmet_query.standardize_listing({
            "title": "无形螺旋头盔 220防御",
        })
        self.assertEqual(ethereal["base"], "塔盔")
        self.assertEqual(ethereal["form"], "无形")
        self.assertEqual(ethereal["required_strength"], 173)

    def test_final_defense_written_as_ed_is_not_treated_as_15_percent_ed(self):
        row = helmet_query.standardize_listing({
            "title": "白权冠 59ed",
        })
        self.assertEqual(row["base"], "权冠")
        self.assertIsNone(row["enhanced_defense"])
        self.assertEqual(row["defense_source"], "suspected_ed_typo")

    def test_completed_runeword_and_class_helmet_are_rejected(self):
        completed = helmet_query.standardize_listing({
            "title": "知识，+1技能+10精力+30%抗电",
        })
        self.assertEqual(completed["category"], "unrecognised")
        self.assertIn("已经完成", completed["reason"])

        class_helmet = helmet_query.standardize_listing({
            "title": "尖牙盔 3战斗命令 3bo 任务3孔",
        })
        self.assertEqual(class_helmet["category"], "unrecognised")
        self.assertIn("职业专属", class_helmet["reason"])

    def test_cross_base_ethereal_query_filters_by_defense_and_form(self):
        raw = [
            {"title": "202防御 无形恶魔头盖骨面具", "price": "30"},
            {"title": "无形螺旋头盔 220防御", "price": "20"},
            {"title": "有形恶魔面甲 205防", "price": "10"},
            {"title": "3孔无形权冠", "price": "5"},
            {"title": "尖牙盔 3战斗命令 3bo", "price": "1"},
        ]
        result = helmet_query.evaluate_rows(
            raw,
            helmet_query.HelmetQuerySettings(
                form="无形",
                defense=(200, 215),
            ),
        )
        self.assertEqual(result["pool_size"], 5)
        self.assertEqual(
            [row["price"] for row in result["groups"]["matched"]],
            ["30"],
        )
        inventory_missing_defense = {
            row["title"] for row in result["groups"]["unknown"]
        }
        self.assertIn("3孔无形权冠", inventory_missing_defense)
        self.assertEqual(len(result["groups"]["outside"]), 2)
        self.assertEqual(len(result["groups"]["unrecognised"]), 1)

    def test_ed_only_listing_can_derive_defense_for_selected_form(self):
        raw = [{"title": "恶魔头骨9ED", "price": "9"}]
        result = helmet_query.evaluate_rows(
            raw,
            helmet_query.HelmetQuerySettings(
                form="有形",
                base_code="usk",
                defense=(168, 168),
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        row = result["groups"]["matched"][0]
        self.assertEqual(row["defense"], 168)
        self.assertEqual(row["defense_source"], "derived")

    def test_enhanced_defense_range_is_filtered(self):
        raw = [
            {"title": "恶魔头骨 15ED 168防", "price": "15"},
            {"title": "恶魔头骨 5ED 160防", "price": "5"},
        ]
        result = helmet_query.evaluate_rows(
            raw,
            helmet_query.HelmetQuerySettings(
                form="有形",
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
