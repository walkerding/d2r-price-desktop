from __future__ import annotations

import os
import unittest

import bow_query


class BowQueryTests(unittest.TestCase):
    def test_ten_elite_bows_include_two_amazon_bows(self):
        self.assertEqual(len(bow_query.ELITE_BASES), 10)
        self.assertTrue(all(
            base["grade"] == "精华" for base in bow_query.ELITE_BASES
        ))
        self.assertEqual(
            {
                base["name"]
                for base in bow_query.ELITE_BASES
                if base["code"] in bow_query.AMAZON_SKILL_CODES
            },
            {"女族长弓", "仕女长之弓"},
        )

    def test_grand_matron_aliases_skill_and_socket_are_normalized(self):
        row = bow_query.standardize_listing({
            "title": "大院长弓 3技能 5孔 永恒底材",
            "price": "10",
        })
        self.assertEqual(row["base"], "仕女长之弓")
        self.assertTrue(row["amazon_skill_base"])
        self.assertEqual(row["amazon_skill_level"], 3)
        self.assertEqual(row["socket_state"], "natural5")
        self.assertEqual(row["sockets"], 5)

    def test_amazon_bare_bow_shorthand_and_task_socket(self):
        row = bow_query.standardize_listing({
            "title": "女杰之弓 +3弓 任务5孔",
            "price": "8",
        })
        self.assertEqual(row["base"], "女族长弓")
        self.assertEqual(row["amazon_skill_level"], 3)
        self.assertEqual(row["socket_state"], "task5")
        self.assertEqual(row["sockets"], 0)

    def test_other_elite_bows_are_available(self):
        row = bow_query.standardize_listing({
            "title": "15ED 3AR 钻石弓 任务5孔",
            "price": "20",
        })
        self.assertEqual(row["category"], "candidate")
        self.assertFalse(row["amazon_skill_base"])

    def test_crossbow_and_spear_are_not_misclassified(self):
        crossbow = bow_query.standardize_listing({
            "title": "巨神弩 15ED 5孔",
            "dd373_labels": ["十字弓", "5孔"],
        })
        self.assertEqual(crossbow["category"], "unrecognised")

        spear = bow_query.standardize_listing({
            "title": "4孔女杰长矛 3标枪技能",
            "dd373_labels": ["长矛", "4孔"],
        })
        self.assertEqual(spear["category"], "unrecognised")

    def test_strong_bow_name_survives_wrong_dd373_subtype_label(self):
        row = bow_query.standardize_listing({
            "title": "大院长5孔",
            "dd373_labels": ["通用", "十字弓", "5孔", "有形"],
        })
        self.assertEqual(row["base"], "仕女长之弓")
        self.assertEqual(row["category"], "candidate")

    def test_amazon_skill_filter_requires_explicit_plus_three(self):
        raw = [
            {"title": "3技能5孔大院长", "price": "10"},
            {"title": "2技能4孔大院长", "price": "20"},
            {"title": "15ED钻石弓 5孔", "price": "30"},
        ]
        result = bow_query.evaluate_rows(
            raw,
            bow_query.BowQuerySettings(
                base_code="amc",
                require_amazon_skill_3=True,
            ),
        )
        self.assertEqual(
            {row["base"] for row in result["groups"]["matched"]},
            {"仕女长之弓"},
        )
        self.assertEqual(len(result["groups"]["outside"]), 2)
        self.assertEqual(len(result["groups"]["unrecognised"]), 0)

        with self.assertRaises(ValueError):
            bow_query.evaluate_rows(
                raw,
                bow_query.BowQuerySettings(
                    require_amazon_skill_3=True,
                ),
            )

    def test_ed_and_ar_ranges_filter_bow_attributes(self):
        raw = [
            {"title": "15ED 3AR 大院长 3技能 任务5孔", "price": "20"},
            {"title": "10ED 1AR 大院长 3技能 5孔", "price": "15"},
            {"title": "大院长 任务5孔", "price": "5"},
        ]
        result = bow_query.evaluate_rows(
            raw,
            bow_query.BowQuerySettings(
                enhanced_damage=(12, 15),
                attack_rating=(1, 3),
            ),
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["matched"]],
            ["20"],
        )
        self.assertEqual(
            {row["price"] for row in result["groups"]["outside"]},
            {"15"},
        )
        self.assertEqual(
            {row["price"] for row in result["groups"]["unknown"]},
            {"5"},
        )

    def test_socket_multi_select_uses_current_socket_count(self):
        raw = [
            {"title": "5孔大院长 3技能", "price": "10"},
            {"title": "大院长 3技能 任务5孔", "price": "20"},
            {"title": "大院长 3技能", "price": "30"},
        ]
        natural_five = bow_query.evaluate_rows(
            raw,
            bow_query.BowQuerySettings(sockets=(5,)),
        )
        self.assertEqual(
            [row["price"] for row in natural_five["groups"]["matched"]],
            ["10"],
        )
        self.assertEqual(
            {row["price"] for row in natural_five["groups"]["outside"]},
            {"20"},
        )
        self.assertEqual(
            {row["price"] for row in natural_five["groups"]["unknown"]},
            {"30"},
        )

        empty = bow_query.evaluate_rows(
            raw,
            bow_query.BowQuerySettings(sockets=(0,)),
        )
        self.assertEqual(
            [row["price"] for row in empty["groups"]["matched"]],
            ["20"],
        )
        with self.assertRaises(ValueError):
            bow_query.evaluate_rows(
                raw,
                bow_query.BowQuerySettings(sockets=()),
            )
        with self.assertRaises(ValueError):
            bow_query.evaluate_rows(
                raw,
                bow_query.BowQuerySettings(sockets=(7,)),
            )

    @unittest.skipUnless(os.environ.get("D2R_LEGACY_TESTS"), "archived market")
    def test_sample_market_groups_are_stable(self):
        raw, _, _, _ = bow_query.fetch_pool(
            bow_query.BowQuerySettings(source="sample")
        )
        result = bow_query.evaluate_rows(
            raw,
            bow_query.BowQuerySettings(source="sample"),
        )
        self.assertEqual(len(result["groups"]["matched"]), 73)
        self.assertEqual(len(result["groups"]["bundle"]), 3)


if __name__ == "__main__":
    unittest.main()
