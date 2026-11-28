# -*- coding: utf-8 -*-
import json
import unittest
from pathlib import Path

import blue_jewel_query as query


def listing(title: str, price: str = "10.00") -> dict:
    return {
        "title": title,
        "price": price,
        "url": "https://example.invalid/item",
        "shop_number": title,
    }


class BlueJewelQueryTests(unittest.TestCase):
    def test_core_ranges(self):
        self.assertEqual(
            query.affix_definition("enhanced_damage")["maximum"],
            40,
        )
        self.assertEqual(
            query.affix_definition("ias")["maximum"],
            15,
        )
        self.assertEqual(
            query.affix_definition("max_damage")["maximum"],
            30,
        )
        self.assertTrue(all(
            row["minimum"] == 0 for row in query.AFFIXES
        ))

    def test_ed_ias_and_sharp_values(self):
        row = query.standardize_listing(
            listing("40ED 15攻速 15最大 43命中")
        )
        self.assertEqual(row["values"]["enhanced_damage"], 40)
        self.assertEqual(row["values"]["ias"], 15)
        self.assertEqual(row["values"]["max_damage"], 15)
        self.assertEqual(row["values"]["attack_rating"], 43)

    def test_resistance_attributes_and_demon_jewel(self):
        row = query.standardize_listing(
            listing("13生命 11全抗 9力量 8敏捷")
        )
        self.assertEqual(row["values"]["life"], 13)
        self.assertEqual(row["values"]["all_resistance"], 11)
        self.assertEqual(row["values"]["strength"], 9)
        self.assertEqual(row["values"]["dexterity"], 8)

        demon = query.standardize_listing(
            listing("恶魔柱子 26 39 高命中")
        )
        self.assertEqual(demon["values"]["demon_damage"], 26)
        self.assertEqual(demon["values"]["demon_attack_rating"], 39)

    def test_max_damage_and_attack_rating_are_independent(self):
        self.assertNotIn("max_damage_ar", query.AFFIX_BY_KEY)
        self.assertIn("max_damage", query.AFFIX_BY_KEY)
        self.assertIn("attack_rating", query.AFFIX_BY_KEY)
        self.assertEqual(
            query.affix_definition("attack_rating")["label"],
            "命中率",
        )
        result = query.evaluate_rows(
            [listing("40ED 15攻速 15最大 43命中")],
            query.BlueJewelQuerySettings(
                conditions=(
                    query.BlueJewelCondition("max_damage", 15, 15),
                    query.BlueJewelCondition("attack_rating", 40, 50),
                    query.BlueJewelCondition("enhanced_damage", 40, 40),
                    query.BlueJewelCondition("ias", 15, 15),
                )
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(
            query.search_terms(query.BlueJewelQuerySettings(
                conditions=(
                    query.BlueJewelCondition("max_damage", 0, 30),
                ),
            )),
            ("最大伤害", "最大", "MAX"),
        )

    def test_primary_search_terms(self):
        ed = query.BlueJewelQuerySettings(
            conditions=(
                query.BlueJewelCondition("enhanced_damage", 0, 40),
            )
        )
        self.assertEqual(
            query.search_terms(ed),
            ("ED", "增强伤害", "伤害强化", "增伤"),
        )
        ias = query.BlueJewelQuerySettings(
            conditions=(
                query.BlueJewelCondition("ias", 0, 15),
            )
        )
        self.assertEqual(
            query.search_terms(ias),
            ("攻速", "IAS", "提速", "狂热"),
        )

    def test_bundle_facet_and_service_are_separated(self):
        bundle = query.standardize_listing(
            listing("15攻速珠宝 拍1发3")
        )
        self.assertEqual(bundle["category"], "bundle")
        counted = query.standardize_listing(
            listing("3颗 蓝色 15提升攻击速度 属性干净 珠宝")
        )
        self.assertEqual(counted["category"], "bundle")
        facet = query.standardize_listing(
            listing("-5/+3升火珠，53火珠，彩虹刻面")
        )
        self.assertEqual(facet["category"], "unrecognised")
        not_facet = query.standardize_listing(
            listing("红色宝红怒火珠40ed9MAX")
        )
        self.assertEqual(not_facet["category"], "candidate")
        self.assertEqual(
            not_facet["values"]["enhanced_damage"],
            40,
        )
        self.assertEqual(not_facet["values"]["max_damage"], 9)
        service = query.standardize_listing(
            listing("1元10套手工项链材料")
        )
        self.assertEqual(service["category"], "unrecognised")

    def test_player_damage_and_undead_shorthand(self):
        ed = query.standardize_listing(listing("40满伤害珠"))
        self.assertEqual(ed["values"]["enhanced_damage"], 40)
        minimum = query.standardize_listing(
            listing("16min 16最小伤害 珠子")
        )
        self.assertEqual(minimum["values"]["min_damage"], 16)
        ias = query.standardize_listing(
            listing("15提升攻击速度 红色珠宝")
        )
        self.assertEqual(ias["values"]["ias"], 15)
        undead = query.standardize_listing(
            listing("30对亡灵的伤害，48对亡灵的命中。珠宝")
        )
        self.assertEqual(undead["values"]["undead_damage"], 30)
        self.assertEqual(undead["values"]["undead_attack_rating"], 48)

    def test_mana_after_kill(self):
        for title in (
            "+3击杀回蓝 15攻速",
            "15攻速 3击杀后回蓝",
            "3EK 13全抗",
        ):
            with self.subTest(title=title):
                row = query.standardize_listing(listing(title))
                self.assertEqual(row["values"]["mana_after_kill"], 3)
                self.assertNotIn("enhanced_damage", row["values"])

    def test_crafting_material_jargon_is_not_a_single_jewel(self):
        for title in (
            "洗衣粉140一车",
            "垃圾猪 140一车",
            "140个垃圾珠宝",
            "蓝色珠宝，手工材料",
            "未鉴定蓝色珠宝30个",
        ):
            with self.subTest(title=title):
                row = query.standardize_listing(listing(title))
                self.assertEqual(row["category"], "unrecognised")
                self.assertIn("耗材", row["reason"])

    def test_saved_nonseason_sample_has_high_recognition(self):
        path = (
            Path(__file__).resolve().parent
            / "runtime" / "charm-research"
            / "blue-jewel-market-nonseason.json"
        )
        rows = json.loads(path.read_text(encoding="utf-8"))["listings"]
        self.assertEqual(len(rows), 1000)
        result = query.evaluate_rows(
            rows,
            query.BlueJewelQuerySettings(source="sample"),
        )
        self.assertGreaterEqual(len(result["groups"]["matched"]), 850)


if __name__ == "__main__":
    unittest.main()
