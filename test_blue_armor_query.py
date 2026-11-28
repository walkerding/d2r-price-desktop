# -*- coding: utf-8 -*-
import json
import unittest
from pathlib import Path

import blue_armor_query as query


def listing(title: str, price: str = "10.00") -> dict:
    return {
        "title": title,
        "price": price,
        "url": "https://example.invalid/item",
        "shop_number": title,
    }


class BlueArmorQueryTests(unittest.TestCase):
    def test_body_armor_base_socket_life_and_defense(self):
        row = query.standardize_listing(
            listing("517防御100血 巨鲸之珠宝匠的AP甲"),
            "body",
        )
        self.assertEqual(row["base_code"], "utp")
        self.assertEqual(row["sockets"], 4)
        self.assertEqual(row["defense"], 517)
        self.assertEqual(row["values"]["life"], 100)

        gray = query.standardize_listing(
            listing("灰幕：97生命。4孔。396防御"),
            "body",
        )
        self.assertEqual(gray["base_code"], "uui")
        self.assertEqual(gray["sockets"], 4)
        self.assertEqual(gray["defense"], 396)
        self.assertEqual(gray["values"]["life"], 97)

    def test_body_affix_filters(self):
        settings = query.BlueArmorQuerySettings(
            family="body",
            base_code="utp",
            sockets=4,
            conditions=(
                query.BlueArmorCondition("life", 90, 100),
            ),
        )
        result = query.evaluate_rows(
            [
                listing("517防御100血 巨鲸之珠宝匠AP甲"),
                listing("400防御80血 巨鲸之珠宝匠AP甲"),
                listing("400防御100血 巨鲸之珠宝匠灰幕"),
            ],
            settings,
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(len(result["groups"]["outside"]), 2)

    def test_shield_deflecting_and_paladin_resistance(self):
        monarch = query.standardize_listing(
            listing("偏折之珠宝匠 148防 统治者大盾 4孔"),
            "shield",
        )
        self.assertEqual(monarch["base_code"], "uit")
        self.assertEqual(monarch["sockets"], 4)
        self.assertEqual(monarch["values"]["block_chance"], 20)
        self.assertEqual(monarch["values"]["faster_block"], 30)

        paladin = query.standardize_listing(
            listing("45全抗 4孔 神圣小盾"),
            "shield",
        )
        self.assertEqual(paladin["base_code"], "pab")
        self.assertEqual(paladin["values"]["all_resistance"], 45)

    def test_shield_base_socket_and_resistance_filter(self):
        settings = query.BlueArmorQuerySettings(
            family="shield",
            base_code="pab",
            sockets=4,
            conditions=(
                query.BlueArmorCondition("all_resistance", 40, 45),
                query.BlueArmorCondition("life", 50, 60),
            ),
        )
        result = query.evaluate_rows(
            [
                listing("45全抗 60生命 4孔 神圣小盾"),
                listing("35全抗 60生命 4孔 神圣小盾"),
                listing("45全抗 60生命 4孔 统治者大盾"),
            ],
            settings,
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(len(result["groups"]["outside"]), 2)

    def test_more_than_two_conditions_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "最多只能组合2条"):
            query.evaluate_rows(
                [],
                query.BlueArmorQuerySettings(
                    family="body",
                    conditions=(
                        query.BlueArmorCondition("life", 0, 100),
                        query.BlueArmorCondition("fhr", 0, 24),
                        query.BlueArmorCondition(
                            "requirements_reduction", 0, 30
                        ),
                    ),
                ),
            )

    def test_saved_samples_are_structured(self):
        root = (
            Path(__file__).resolve().parent
            / "runtime" / "charm-research"
        )
        body_rows = json.loads(
            (root / "blue-body-armor-market-nonseason.json").read_text(
                encoding="utf-8"
            )
        )["listings"]
        shield_rows = json.loads(
            (root / "blue-shield-market-nonseason.json").read_text(
                encoding="utf-8"
            )
        )["listings"]
        body = query.evaluate_rows(
            body_rows,
            query.BlueArmorQuerySettings(family="body", source="sample"),
        )
        shield = query.evaluate_rows(
            shield_rows,
            query.BlueArmorQuerySettings(family="shield", source="sample"),
        )
        self.assertGreaterEqual(body["standardization"]["structured"], 110)
        self.assertGreaterEqual(shield["standardization"]["structured"], 240)


if __name__ == "__main__":
    unittest.main()
