# -*- coding: utf-8 -*-
import json
import unittest
from pathlib import Path

import blue_accessory_query as query


def listing(title: str, price: str = "10.00") -> dict:
    return {
        "title": title,
        "price": price,
        "url": "https://example.invalid/item",
        "shop_number": title,
    }


class BlueAccessoryQueryTests(unittest.TestCase):
    def test_amulet_skills_are_grouped_by_profession(self):
        rows = query.affixes_for_category("amulet", "技能词条")
        labels = [row["label"] for row in rows]
        self.assertIn("法师全职业技能", labels)
        self.assertIn("火焰系技能（法师）", labels)
        self.assertIn("刺客全职业技能", labels)
        self.assertIn("术士全职业技能", labels)
        self.assertNotIn("bo", {row["key"] for row in rows})
        sorceress = [row["label"] for row in rows if row["group"] == "法师"]
        self.assertEqual(
            sorceress,
            [
                "法师全职业技能",
                "火焰系技能（法师）",
                "闪电系技能（法师）",
                "冰冷系技能（法师）",
            ],
        )
        barbarian = [
            row["label"] for row in rows
            if row.get("group") == "野蛮人"
        ]
        self.assertEqual(
            barbarian,
            [
                "野蛮人全职业技能",
                "战斗技能（野蛮人）",
                "支配技能（野蛮人）",
                "战吼技能（野蛮人）",
            ],
        )

    def test_slot_specific_ranges(self):
        self.assertEqual(
            query.affix_definition("all_resistance", "ring")["maximum"],
            15,
        )
        self.assertEqual(
            query.affix_definition("all_resistance", "amulet")["maximum"],
            30,
        )
        self.assertEqual(
            query.affix_definition("life", "ring")["maximum"],
            40,
        )
        self.assertEqual(
            query.affix_definition("life", "amulet")["maximum"],
            100,
        )
        self.assertEqual(
            query.affix_definition("magic_find", "ring")["maximum"],
            40,
        )
        self.assertEqual(
            query.affix_definition("magic_find", "amulet")["maximum"],
            50,
        )
        self.assertEqual(
            query.affix_definition("ias", "gloves")["maximum"],
            20,
        )

    def test_ring_marketplace_shorthand(self):
        row = query.standardize_listing(
            listing("10施法120法力 15全抗 38mf"),
            "ring",
        )
        self.assertEqual(row["values"]["fcr"], 10)
        self.assertEqual(row["values"]["mana"], 120)
        self.assertEqual(row["values"]["all_resistance"], 15)
        self.assertEqual(row["values"]["magic_find"], 38)

        row = query.standardize_listing(
            listing("6吸蓝 15全抗 5吸血"),
            "ring",
        )
        self.assertEqual(row["values"]["mana_steal"], 6)
        self.assertEqual(row["values"]["life_steal"], 5)

    def test_amulet_skill_tree_and_class_skill(self):
        trees = query.standardize_listing(
            listing("+3冰系法术 10FCR 27全抗"),
            "amulet",
        )
        self.assertIn("sorceress_cold", trees["skills"])
        self.assertEqual(trees["skills"]["sorceress_cold"], 3)
        self.assertEqual(trees["values"]["fcr"], 10)
        self.assertEqual(trees["values"]["all_resistance"], 27)

        druid = query.standardize_listing(
            listing("+3召唤技能，91生命，德鲁伊项链"),
            "amulet",
        )
        self.assertIn("druid_summon", druid["skills"])
        self.assertNotIn("necro_summon", druid["skills"])
        self.assertEqual(druid["values"]["life"], 91)

        class_skill = query.standardize_listing(
            listing("+2亚马逊技能 9施法 20法力"),
            "amulet",
        )
        self.assertEqual(class_skill["classes"]["amazon"], 2)

    def test_life_recovery_does_not_become_life(self):
        row = query.standardize_listing(
            listing("+3变形技能 补充生命+12"),
            "amulet",
        )
        self.assertEqual(row["values"]["replenish_life"], 12)
        self.assertNotIn("life", row["values"])

    def test_conditions_only_match_the_same_item(self):
        settings = query.BlueAccessoryQuerySettings(
            slot="ring",
            conditions=(
                query.BlueAccessoryCondition("fcr", 10, 10),
                query.BlueAccessoryCondition("mana", 110, 120),
            ),
        )
        result = query.evaluate_rows(
            [
                listing("10施法120法力"),
                listing("10施法100法力"),
                listing("8施法120法力"),
            ],
            settings,
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(len(result["groups"]["outside"]), 2)

    def test_blue_glove_skill_and_ias(self):
        row = query.standardize_listing(
            listing("3标枪 20攻速 亚马逊蓝手套"),
            "gloves",
        )
        self.assertEqual(row["skills"]["amazon_javelin"], 3)
        self.assertEqual(row["values"]["ias"], 20)

        martial = query.standardize_listing(
            listing("3武学技能20攻速鲨鱼皮套"),
            "gloves",
        )
        self.assertEqual(martial["skills"]["assassin_martial"], 3)
        self.assertEqual(martial["values"]["ias"], 20)

        settings = query.BlueAccessoryQuerySettings(
            slot="gloves",
            conditions=(
                query.BlueAccessoryCondition(
                    "amazon_javelin", 3, 3
                ),
                query.BlueAccessoryCondition("ias", 20, 20),
            ),
        )
        result = query.evaluate_rows(
            [
                listing("3标枪20攻速"),
                listing("3标枪10攻速"),
                listing("2标枪20攻速"),
            ],
            settings,
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(len(result["groups"]["outside"]), 2)

    def test_glove_skill_scope_and_impossible_affix_count(self):
        categories = query.affixes_for_category("gloves", "技能树")
        self.assertEqual(
            {row["key"] for row in categories},
            {
                "amazon_bow",
                "amazon_passive",
                "amazon_javelin",
                "assassin_martial",
            },
        )
        rare_like = query.standardize_listing(
            listing("20攻速3吸血11力量16冰抗24电抗24火抗"),
            "gloves",
        )
        self.assertEqual(rare_like["category"], "unrecognised")
        self.assertIn("词缀上限", rare_like["reason"])

    def test_amulet_skill_and_suffix_combination(self):
        settings = query.BlueAccessoryQuerySettings(
            slot="amulet",
            conditions=(
                query.BlueAccessoryCondition("sorceress_lightning", 3, 3),
                query.BlueAccessoryCondition("fcr", 10, 10),
            ),
        )
        result = query.evaluate_rows(
            [
                listing("+3闪电系技能 10FCR"),
                listing("+3闪电系技能 8FCR"),
                listing("+2闪电系技能 10FCR"),
            ],
            settings,
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(len(result["groups"]["outside"]), 2)

    def test_unique_set_and_blind_items_are_separated(self):
        self.assertEqual(
            query.standardize_listing(
                listing("20敏捷223命中乌鸦之霜"),
                "ring",
            )["category"],
            "unrecognised",
        )
        self.assertEqual(
            query.standardize_listing(
                listing("塔拉夏项链 魔法"),
                "amulet",
            )["category"],
            "unrecognised",
        )
        self.assertEqual(
            query.standardize_listing(
                listing("未辨识蓝色项链20个"),
                "amulet",
            )["category"],
            "blind",
        )

    def test_saved_samples_are_highly_structured(self):
        root = (
            Path(__file__).resolve().parent
            / "runtime" / "charm-research"
        )
        ring_rows = json.loads(
            (root / "blue-ring-market-nonseason.json").read_text(
                encoding="utf-8"
            )
        )["listings"]
        amulet_rows = json.loads(
            (root / "blue-amulet-market-nonseason.json").read_text(
                encoding="utf-8"
            )
        )["listings"]
        glove_rows = json.loads(
            (root / "blue-gloves-market-nonseason.json").read_text(
                encoding="utf-8"
            )
        )["listings"]
        ring = query.evaluate_rows(
            ring_rows,
            query.BlueAccessoryQuerySettings(
                slot="ring",
                source="sample",
            ),
        )
        amulet = query.evaluate_rows(
            amulet_rows,
            query.BlueAccessoryQuerySettings(
                slot="amulet",
                source="sample",
            ),
        )
        gloves = query.evaluate_rows(
            glove_rows,
            query.BlueAccessoryQuerySettings(
                slot="gloves",
                source="sample",
            ),
        )
        self.assertGreaterEqual(ring["standardization"]["structured"], 75)
        self.assertGreaterEqual(amulet["standardization"]["structured"], 340)
        self.assertGreaterEqual(gloves["standardization"]["structured"], 35)


if __name__ == "__main__":
    unittest.main()
