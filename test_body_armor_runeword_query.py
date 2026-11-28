# -*- coding: utf-8 -*-
import json
import unittest
from pathlib import Path

import body_armor_runeword_query as query


def listing(title: str, price: str = "10.00") -> dict:
    return {
        "title": title,
        "price": price,
        "url": "https://example.invalid/item",
        "shop_number": title,
        "dd373_labels": [],
    }


class BodyArmorRunewordTests(unittest.TestCase):
    def test_selected_body_armor_runewords(self):
        self.assertEqual(
            [item["name"] for item in query.ITEMS],
            [
                "谜团",
                "刚毅",
                "荣耀之链",
                "巨龙",
            ],
        )

    def test_enigma_and_fortitude_variables(self):
        enigma = query.standardize_listing(
            listing("谜团 775防 15ED执政官铠甲"),
            query.item_for("enigma"),
        )
        self.assertEqual(enigma["category"], "candidate")
        self.assertEqual(enigma["base_code"], "utp")
        self.assertEqual(enigma["base_enhanced_defense"], 15)
        self.assertEqual(enigma["values"]["runeword_defense"], 775)

        fortitude = query.standardize_listing(
            listing("非赛，无形刚毅，1.37生命，29抗，2238防御，轻甲底材"),
            query.item_for("fortitude"),
        )
        self.assertEqual(fortitude["category"], "candidate")
        self.assertEqual(fortitude["form"], "无形")
        self.assertEqual(fortitude["defense"], 2238)
        self.assertEqual(fortitude["values"]["all_resistance"], 29)

    def test_dragon_variables(self):
        dragon = query.standardize_listing(
            listing("巨龙甲 5属性 400防 15ED 神圣铠甲"),
            query.item_for("dragon"),
        )
        self.assertEqual(dragon["values"]["all_attributes"], 5)
        self.assertEqual(dragon["values"]["runeword_defense"], 400)
        self.assertEqual(dragon["base_enhanced_defense"], 15)

    def test_rune_package_base_material_and_comparison_are_not_results(self):
        package = query.standardize_listing(
            listing(
                "一套刚毅的符文，4个符文，不包含底材"
            ),
            query.item_for("fortitude"),
        )
        self.assertEqual(package["category"], "bundle")

        material = query.standardize_listing(
            listing("15ED无毛法铠 3孔 极品谜团底材"),
            query.item_for("enigma"),
        )
        self.assertEqual(material["category"], "unrecognised")
        self.assertIn("底材", material["reason"])

        comparison = query.standardize_listing(
            listing("背信 823防御 比刚毅还硬"),
            query.item_for("fortitude"),
        )
        self.assertEqual(comparison["category"], "unrecognised")
        comparison = query.standardize_listing(
            listing("强制成品 1949防 刚毅之下米山最强甲"),
            query.item_for("fortitude"),
        )
        self.assertEqual(comparison["category"], "unrecognised")

    def test_dragon_shield_and_mage_plate_socket_limit(self):
        shield = query.standardize_listing(
            listing("飞龙盾 45全抗 神圣小盾"),
            query.item_for("dragon"),
        )
        self.assertEqual(shield["category"], "unrecognised")
        with self.assertRaisesRegex(ValueError, "不能制作"):
            query.evaluate_rows(
                [],
                query.BodyArmorRunewordSettings(
                    source="sample",
                    runeword_key="chains_of_honor",
                    base_code="xtp",
                ),
            )

    def test_saved_nonseason_sample_runs_for_all_items(self):
        path = (
            Path(__file__).resolve().parent
            / "runtime" / "runeword-research"
            / "body-armor-runeword-market-nonseason.json"
        )
        rows = json.loads(path.read_text(encoding="utf-8"))["listings"]
        self.assertGreater(len(rows), 900)
        for key in query.ITEM_BY_KEY:
            result = query.evaluate_rows(
                rows,
                query.BodyArmorRunewordSettings(
                    source="sample",
                    runeword_key=key,
                ),
            )
            self.assertGreater(result["pool_size"], 0, key)


if __name__ == "__main__":
    unittest.main()
