# -*- coding: utf-8 -*-
import json
import unittest
from pathlib import Path

import small_charm_query as query


def listing(title: str, price: str = "10.00") -> dict:
    return {
        "title": title,
        "price": price,
        "url": "https://example.invalid/item",
        "shop_number": title,
    }


class SmallCharmQueryTests(unittest.TestCase):
    def test_affix_groups_and_ranges(self):
        self.assertEqual(
            tuple(query.AFFIX_GROUPS),
            ("基础属性", "伤害类", "其他属性"),
        )
        self.assertEqual(
            query.affix_definition("life")["maximum"],
            20,
        )
        self.assertEqual(
            query.affix_definition("mana")["maximum"],
            17,
        )
        self.assertEqual(
            query.affix_definition("magic_find")["maximum"],
            7,
        )
        self.assertTrue(all(
            row["minimum"] == 0 for row in query.SUFFIXES
        ))

    def test_sharp_small_charm_compound_values(self):
        row = query.standardize_listing(
            listing("3最大 20准确 20生命")
        )
        self.assertEqual(row["values"]["max_damage"], 3)
        self.assertEqual(row["values"]["attack_rating"], 20)
        self.assertEqual(row["values"]["life"], 20)

        result = query.evaluate_rows(
            [listing("3最大 20准确 20生命")],
            query.SmallCharmQuerySettings(
                conditions=(
                    query.SmallCharmCondition(
                        key="max_damage_ar",
                        minimum=3,
                        maximum=3,
                        component_ranges=(
                            ("max_damage", 3, 3),
                            ("attack_rating", 20, 20),
                        ),
                    ),
                    query.SmallCharmCondition("life", 20, 20),
                )
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)

    def test_common_small_charm_affixes(self):
        row = query.standardize_listing(
            listing(
                "7MF 11电抗 5打击恢复 3高跑 "
                "2力量 2敏捷 17法力 3全抗"
            )
        )
        self.assertEqual(row["values"]["magic_find"], 7)
        self.assertEqual(row["values"]["lightning_resistance"], 11)
        self.assertEqual(row["values"]["fhr"], 5)
        self.assertEqual(row["values"]["frw"], 3)
        self.assertEqual(row["values"]["strength"], 2)
        self.assertEqual(row["values"]["dexterity"], 2)
        self.assertEqual(row["values"]["mana"], 17)
        self.assertEqual(row["values"]["all_resistance"], 3)

    def test_mf_all_resistance_prefers_all_res_search_and_parses_4r(self):
        row = query.standardize_listing(listing("7MF 4R 小符"))
        self.assertEqual(row["values"]["magic_find"], 7)
        self.assertEqual(row["values"]["all_resistance"], 4)

        settings = query.SmallCharmQuerySettings(
            conditions=(
                query.SmallCharmCondition("magic_find", 7, 7),
                query.SmallCharmCondition("all_resistance", 4, 5),
            )
        )
        self.assertEqual(
            query.search_terms(settings),
            ("全抗", "所有抗性", "RES", "4R"),
        )
        result = query.evaluate_rows(
            [
                listing("7MF 4R 小符"),
                listing("5全抗7魔法，5所有抗性7mf"),
                listing("7MF 4毒抗"),
            ],
            settings,
        )
        self.assertEqual(len(result["groups"]["matched"]), 2)
        self.assertEqual(len(result["groups"]["unknown"]), 1)

    def test_primary_search_terms(self):
        sharp = query.SmallCharmQuerySettings(
            conditions=(
                query.SmallCharmCondition(
                    "max_damage_ar", 0, 3,
                    component_ranges=(
                        ("max_damage", 0, 3),
                        ("attack_rating", 0, 20),
                    ),
                ),
            )
        )
        self.assertEqual(
            query.search_terms(sharp),
            ("最大伤害", "最大", "MAX", "尖锐"),
        )
        life = query.SmallCharmQuerySettings(
            conditions=(query.SmallCharmCondition("life", 0, 20),)
        )
        self.assertEqual(query.search_terms(life), ("生命",))

    def test_bundle_is_separated(self):
        row = query.standardize_listing(
            listing("7MF小板五个 送生命小符")
        )
        self.assertEqual(row["category"], "bundle")

    def test_saved_nonseason_sample_has_high_recognition(self):
        path = (
            Path(__file__).resolve().parent
            / "runtime" / "charm-research"
            / "small-charm-market-nonseason.json"
        )
        rows = json.loads(path.read_text(encoding="utf-8"))["listings"]
        self.assertEqual(len(rows), 1000)
        result = query.evaluate_rows(
            rows,
            query.SmallCharmQuerySettings(source="sample"),
        )
        self.assertGreaterEqual(len(result["groups"]["matched"]), 850)


if __name__ == "__main__":
    unittest.main()
