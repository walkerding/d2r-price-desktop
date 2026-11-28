from __future__ import annotations

import unittest

import character_body_armor_query as query


class CharacterBodyArmorQueryTests(unittest.TestCase):
    def test_tangible_defense_bounds_for_selected_and_unlimited_base(self):
        self.assertEqual(query.defense_bounds(), (225, 691))
        self.assertEqual(query.defense_bounds("xtp"), (225, 301))

    def test_mage_plate_alias_is_recognized(self):
        row = query.standardize_listing({
            "title": "法师之铠 3孔 有形 254防",
            "price": "3",
        })
        self.assertEqual(row["base"], "法师铠")
        self.assertEqual(row["base_grade"], "扩展")
        self.assertEqual(row["socket_state"], "natural3")
        self.assertEqual(row["defense"], 254)

    def test_four_socket_mage_plate_is_invalid(self):
        row = query.standardize_listing({
            "title": "法师铠 4孔 300防",
            "price": "1",
        })
        self.assertEqual(row["socket_state"], "invalid")
        self.assertIsNone(row["sockets"])

    def test_one_and_two_socket_are_never_matched(self):
        result = query.evaluate_rows(
            [
                {"title": "灰幕寿衣 1孔 500防", "price": "1"},
                {"title": "漆甲 2孔 600防", "price": "2"},
            ],
            query.CharacterBodyArmorQuerySettings(),
        )
        self.assertEqual(result["groups"]["matched"], [])
        self.assertEqual(len(result["groups"]["outside"]), 2)

    def test_tangible_defense_and_ed(self):
        row = query.standardize_listing({
            "title": "无形灰幕寿衣 天然4孔 700防",
            "price": "10",
        })
        self.assertEqual(row["category"], "not_tangible")

        derived = query.standardize_listing({
            "title": "神圣铠甲 12ED 3孔",
            "price": "10",
        })
        self.assertEqual(derived["defense_source"], "derived")
        self.assertEqual(derived["defense"], 673)

    def test_enhanced_defense_and_durability_filters(self):
        rows = [
            {
                "title": "灰幕寿衣 3孔 450防 15ED 15增强耐久",
                "price": "10",
            },
            {
                "title": "灰幕寿衣 3孔 450防 10ED",
                "price": "11",
            },
        ]
        standardized = query.standardize_listing(rows[0])
        self.assertEqual(standardized["enhanced_defense"], 15)
        self.assertEqual(standardized["enhanced_durability"], 15)

        result = query.evaluate_rows(
            rows,
            query.CharacterBodyArmorQuerySettings(
                enhanced_defense=(12, 15),
                enhanced_durability=(12, 15),
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(len(result["groups"]["outside"]), 1)

        full_range = query.evaluate_rows(
            [
                {
                    "title": "灰幕寿衣 3孔 450防",
                    "price": "12",
                },
            ],
            query.CharacterBodyArmorQuerySettings(
                enhanced_defense=(0, 15),
                enhanced_durability=(0, 15),
            ),
        )
        self.assertEqual(len(full_range["groups"]["matched"]), 1)

    def test_maximum_mage_plate_defense_infers_fifteen_ed(self):
        row = query.standardize_listing({
            "title": "301防御法师铠甲",
            "price": "10",
        })
        self.assertEqual(row["enhanced_defense"], 15)
        self.assertEqual(
            row["enhanced_defense_source"],
            "inferred_from_max_defense",
        )
        result = query.evaluate_rows(
            [{
                "title": "301防御法师铠甲",
                "price": "10",
            }],
            query.CharacterBodyArmorQuerySettings(
                enhanced_defense=(15, 15),
                enhanced_durability=(0, 15),
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)

        double_fifteen = query.standardize_listing({
            "title": "双15极品法师铠甲",
            "price": "10",
        })
        self.assertEqual(double_fifteen["enhanced_defense"], 15)
        self.assertEqual(double_fifteen["enhanced_durability"], 15)

    def test_popular_body_armor_max_defense_aliases_infer_fifteen_ed(self):
        cases = (
            ("603防御统治者板甲", "utp"),
            ("603执政官铠甲", "utp"),
            ("538防灰暮寿衣", "uui"),
            ("538灰幕寿衣", "uui"),
            ("577防御大半身甲", "urs"),
            ("577巨型鳞铠胸甲", "urs"),
        )
        for title, expected_code in cases:
            row = query.standardize_listing({
                "title": title,
                "price": "10",
            })
            self.assertEqual(row["base_code"], expected_code, title)
            self.assertEqual(row["enhanced_defense"], 15, title)
            self.assertEqual(
                row["enhanced_defense_source"],
                "inferred_from_max_defense",
                title,
            )
            result = query.evaluate_rows(
                [{"title": title, "price": "10"}],
                query.CharacterBodyArmorQuerySettings(
                    enhanced_defense=(15, 15),
                    enhanced_durability=(0, 15),
                ),
            )
            self.assertEqual(
                len(result["groups"]["matched"]),
                1,
                title,
            )

    def test_missing_or_multiple_defense_is_unknown(self):
        result = query.evaluate_rows(
            [
                {"title": "灰幕寿衣 4孔 有形", "price": "1"},
                {"title": "灰幕寿衣 4孔 460防 470防", "price": "2"},
            ],
            query.CharacterBodyArmorQuerySettings(),
        )
        self.assertEqual(len(result["groups"]["unknown"]), 2)

    def test_defense_list_is_not_collapsed_to_last_number(self):
        row = query.standardize_listing({
            "title": "法师铠甲 226、230、241、247、251防御 任务3孔",
            "price": "1",
        })
        self.assertEqual(row["defense_source"], "ambiguous")
        self.assertIsNone(row["defense"])

    def test_high_defense_without_ethereal_marker_is_form_conflict(self):
        row = query.standardize_listing({
            "title": "炎魔皮板甲 769防御 自带4孔",
            "price": "1",
        })
        self.assertEqual(row["category"], "form_conflict")


if __name__ == "__main__":
    unittest.main()
