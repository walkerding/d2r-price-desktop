# -*- coding: utf-8 -*-
import json
import unittest
from pathlib import Path

import grand_charm_query as query


def listing(title: str, price: str = "10.00") -> dict:
    return {
        "title": title,
        "price": price,
        "url": "https://example.invalid/item",
        "shop_number": title,
    }


class GrandCharmQueryTests(unittest.TestCase):
    def test_standard_skill_tabs_and_suffixes(self):
        self.assertEqual(len(query.SKILL_TABS), 24)
        self.assertIn("life", query.SUFFIX_BY_KEY)
        self.assertIn("fhr", query.SUFFIX_BY_KEY)
        self.assertIn("gold_find", query.SUFFIX_BY_KEY)
        self.assertEqual(
            query.SUFFIX_BY_KEY["life"]["maximum"],
            45,
        )
        self.assertTrue(all(
            suffix["minimum"] == 0
            for suffix in query.SUFFIXES
        ))

    def test_specific_skill_aliases_beat_generic_tokens(self):
        druid = query.standardize_listing(
            listing("德鲁伊召唤 40生命 大板")
        )
        self.assertEqual(druid["skill_tab_key"], "druid_summon")
        self.assertEqual(druid["suffixes"]["life"], 40)

        paladin = query.standardize_listing(
            listing("骑士战斗技能 12FHR")
        )
        self.assertEqual(paladin["skill_tab_key"], "paladin_combat")
        self.assertEqual(paladin["suffixes"]["fhr"], 12)

    def test_common_marketplace_shorthand(self):
        row = query.standardize_listing(
            listing("1标枪4敏捷 弓箭板30EG 10最大69命中")
        )
        self.assertEqual(row["category"], "bundle")

        row = query.standardize_listing(
            listing("法师电系板 7高跑30EG")
        )
        self.assertEqual(row["skill_tab_key"], "sorceress_lightning")
        self.assertEqual(row["suffixes"]["frw"], 7)
        self.assertEqual(row["suffixes"]["gold_find"], 30)

        row = query.standardize_listing(
            listing("陷阱技能 10最大 69命中 21生命")
        )
        self.assertEqual(row["skill_tab_key"], "assassin_traps")
        self.assertEqual(row["suffixes"]["max_damage"], 10)
        self.assertEqual(row["suffixes"]["attack_rating"], 69)
        self.assertEqual(row["suffixes"]["life"], 21)

        row = query.standardize_listing(
            listing("1变形40满打钱")
        )
        self.assertEqual(row["skill_tab_key"], "druid_shape")
        self.assertEqual(row["suffixes"]["gold_find"], 40)

    def test_skill_and_suffix_filter(self):
        result = query.evaluate_rows(
            [
                listing("陷阱技能 40生命"),
                listing("陷阱技能 30生命"),
                listing("武学技能 40生命"),
                listing("陷阱技能 12FHR"),
            ],
            query.GrandCharmQuerySettings(
                source="sample",
                conditions=(
                    query.GrandCharmCondition(
                        "assassin_traps", 1, 1
                    ),
                    query.GrandCharmCondition("life", 40, 45),
                ),
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(len(result["groups"]["outside"]), 2)
        self.assertEqual(len(result["groups"]["unknown"]), 1)

    def test_skill_query_uses_narrow_keyword_terms(self):
        demon = query.GrandCharmQuerySettings(
            conditions=(
                query.GrandCharmCondition("warlock_demon", 1, 1),
            )
        )
        self.assertEqual(query.search_terms(demon), ("恶魔",))

        lightning = query.GrandCharmQuerySettings(
            conditions=(
                query.GrandCharmCondition(
                    "sorceress_lightning", 1, 1
                ),
            )
        )
        self.assertEqual(
            query.search_terms(lightning),
            ("闪电", "电系", "电技能"),
        )
        self.assertEqual(
            query.search_terms(query.GrandCharmQuerySettings()),
            (None,),
        )

    def test_sharp_charm_compound_affix_and_search_terms(self):
        damage = query.affixes_for_category("伤害类")
        self.assertEqual(damage[0]["key"], "attack_rating")
        sharp = next(
            row for row in damage if row["key"] == "max_damage_ar"
        )
        self.assertEqual(
            sharp["components"],
            ("max_damage", "attack_rating"),
        )
        settings = query.GrandCharmQuerySettings(
            conditions=(
                query.GrandCharmCondition(
                    key="max_damage_ar",
                    minimum=10,
                    maximum=14,
                    component_ranges=(
                        ("max_damage", 10, 14),
                        ("attack_rating", 60, 80),
                    ),
                ),
            )
        )
        self.assertEqual(
            query.search_terms(settings),
            ("最大伤害", "最大", "MAX", "尖锐"),
        )
        result = query.evaluate_rows(
            [listing("10最大 69命中 30生命")],
            settings,
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)

    def test_steel_flesh_uses_standalone_attack_rating(self):
        self.assertEqual(
            query.affix_definition("attack_rating")["label"],
            "命中率",
        )
        settings = query.GrandCharmQuerySettings(
            conditions=(
                query.GrandCharmCondition("attack_rating", 100, 132),
                query.GrandCharmCondition("life", 30, 45),
            )
        )
        self.assertEqual(
            query.search_terms(settings),
            ("钢肉", "命中率", "命中", "准确", "AR"),
        )
        result = query.evaluate_rows(
            [
                listing("钢肉板 112命中 38生命"),
                listing("钢肉板 112命中 20生命"),
                listing("钢肉板 80命中 38生命"),
            ],
            settings,
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(len(result["groups"]["outside"]), 2)

    def test_all_resistance_uses_primary_keywords(self):
        settings = query.GrandCharmQuerySettings(
            conditions=(
                query.GrandCharmCondition("all_resistance", 15, 15),
            )
        )
        self.assertEqual(
            query.search_terms(settings),
            ("全抗", "所有抗性", "15全抗"),
        )

    def test_only_one_skill_tab_can_be_selected(self):
        with self.assertRaisesRegex(ValueError, "最多只能有一个技能板"):
            query.evaluate_rows(
                [],
                query.GrandCharmQuerySettings(
                    conditions=(
                        query.GrandCharmCondition(
                            "assassin_traps", 1, 1
                        ),
                        query.GrandCharmCondition(
                            "druid_shape", 1, 1
                        ),
                    )
                ),
            )

    def test_saved_nonseason_sample_has_high_recognition(self):
        path = (
            Path(__file__).resolve().parent
            / "runtime" / "charm-research"
            / "grand-charm-market-nonseason.json"
        )
        rows = json.loads(path.read_text(encoding="utf-8"))["listings"]
        self.assertEqual(len(rows), 1000)
        result = query.evaluate_rows(
            rows,
            query.GrandCharmQuerySettings(source="sample"),
        )
        self.assertGreaterEqual(len(result["groups"]["matched"]), 850)


if __name__ == "__main__":
    unittest.main()
