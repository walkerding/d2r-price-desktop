# -*- coding: utf-8 -*-
import json
import unittest
from pathlib import Path

import rare_jewel_query as query


def listing(title: str, price: str = "10.00") -> dict:
    return {
        "title": title,
        "price": price,
        "url": "https://example.invalid/item",
        "shop_number": title,
    }


class RareJewelQueryTests(unittest.TestCase):
    def test_ranges_follow_combined_rare_jewel_affixes(self):
        self.assertEqual(
            query.affix_definition("enhanced_damage")["maximum"],
            40,
        )
        self.assertEqual(
            query.affix_definition("max_damage")["maximum"],
            30,
        )
        self.assertEqual(
            query.affix_definition("min_damage")["maximum"],
            18,
        )
        self.assertEqual(
            query.affix_definition("lightning_resistance")["maximum"],
            45,
        )
        self.assertTrue(all(
            row["minimum"] == 0 for row in query.AFFIXES
        ))

    def test_common_marketplace_values(self):
        row = query.standardize_listing(
            listing("29ED15最大伤害9毒抗粉色亮金珠宝")
        )
        self.assertEqual(row["values"]["enhanced_damage"], 29)
        self.assertEqual(row["values"]["max_damage"], 15)
        self.assertEqual(row["values"]["poison_resistance"], 9)

        row = query.standardize_listing(
            listing("7FHR 27ED 8精力 26火炕")
        )
        self.assertEqual(row["values"]["fhr"], 7)
        self.assertEqual(row["values"]["enhanced_damage"], 27)
        self.assertEqual(row["values"]["energy"], 8)
        self.assertEqual(row["values"]["fire_resistance"], 26)

        row = query.standardize_listing(
            listing("-15需求 7打击恢复 9最大伤害 1-86电伤")
        )
        self.assertEqual(row["values"]["requirements_reduction"], 15)
        self.assertEqual(row["values"]["max_damage"], 9)
        self.assertEqual(row["values"]["lightning_damage"], 86)

    def test_paired_and_special_damage_forms(self):
        paired = query.standardize_listing(
            listing("附加7-9伤害 9mf 珠宝")
        )
        self.assertEqual(paired["values"]["min_damage"], 7)
        self.assertEqual(paired["values"]["max_damage"], 9)
        self.assertNotIn("enhanced_damage", paired["values"])

        undead = query.standardize_listing(
            listing("43/50对不死/亡灵的伤害/命中")
        )
        self.assertEqual(undead["values"]["undead_damage"], 43)
        self.assertEqual(
            undead["values"]["undead_attack_rating"],
            50,
        )

        named = query.standardize_listing(
            listing("电系伤害1-94，15命中")
        )
        self.assertEqual(named["values"]["lightning_damage"], 94)
        self.assertEqual(named["values"]["attack_rating"], 15)

        demon = query.standardize_listing(
            listing("38恶魔ED 39命中 22电抗 2EK")
        )
        self.assertNotIn("enhanced_damage", demon["values"])
        self.assertEqual(demon["values"]["demon_damage"], 38)

    def test_life_recovery_and_damage_to_mana_are_not_life(self):
        row = query.standardize_listing(
            listing("4生命恢复 11%受伤回蓝 5力量")
        )
        self.assertEqual(row["values"]["replenish_life"], 4)
        self.assertEqual(row["values"]["damage_to_mana"], 11)
        self.assertEqual(row["values"]["strength"], 5)
        self.assertNotIn("life", row["values"])

    def test_conditions_are_composable(self):
        settings = query.RareJewelQuerySettings(
            conditions=(
                query.RareJewelCondition("enhanced_damage", 27, 40),
                query.RareJewelCondition("max_damage", 7, 9),
                query.RareJewelCondition("strength", 6, 9),
                query.RareJewelCondition("fire_resistance", 20, 30),
            )
        )
        result = query.evaluate_rows(
            [
                listing("30ED 8最大 7力量 27火抗"),
                listing("30ED 8最大 7力量 15火抗"),
                listing("30ED 8最大 5力量 27火抗"),
            ],
            settings,
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(len(result["groups"]["outside"]), 2)

    def test_more_than_four_conditions_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "最多只能组合4条"):
            query.evaluate_rows(
                [],
                query.RareJewelQuerySettings(
                    conditions=tuple(
                        query.RareJewelCondition(key, 0, 1)
                        for key in (
                            "enhanced_damage", "max_damage", "life",
                            "mana", "strength",
                        )
                    )
                ),
            )

    def test_bundle_material_and_blind_are_separated(self):
        self.assertEqual(
            query.standardize_listing(
                listing("30ED 8最大 拍1发3")
            )["category"],
            "bundle",
        )
        self.assertEqual(
            query.standardize_listing(
                listing("未鉴定稀有珠宝")
            )["category"],
            "blind",
        )
        self.assertEqual(
            query.standardize_listing(
                listing("洗衣粉140一车")
            )["category"],
            "unrecognised",
        )

    def test_saved_market_sample_has_high_recognition(self):
        path = (
            Path(__file__).resolve().parent
            / "runtime" / "charm-research"
            / "rare-jewel-market-nonseason.json"
        )
        rows = json.loads(path.read_text(encoding="utf-8"))["listings"]
        self.assertEqual(len(rows), 400)
        result = query.evaluate_rows(
            rows,
            query.RareJewelQuerySettings(source="sample"),
        )
        self.assertGreaterEqual(
            result["standardization"]["structured"],
            380,
        )


if __name__ == "__main__":
    unittest.main()
