# -*- coding: utf-8 -*-
import json
import unittest
from pathlib import Path

import helmet_runeword_query as query


def listing(title: str, price: str = "10.00") -> dict:
    return {
        "title": title,
        "price": price,
        "url": "https://example.invalid/item",
        "shop_number": title,
        "dd373_labels": [],
    }


class HelmetRunewordTests(unittest.TestCase):
    def test_selected_helmet_runewords(self):
        self.assertEqual(
            [item["name"] for item in query.ITEMS],
            ["解药", "闪烁火焰", "变形", "学识", "梦境", "迷狂", "女巫团"],
        )

    def test_cure_and_flickering_flame_variables(self):
        cure = query.standardize_listing(
            listing("解药头 90ed 25毒抗 300防御"),
            query.item_for("cure"),
        )
        self.assertEqual(cure["enhanced_defense"], 90)
        self.assertEqual(cure["values"]["poison_resist"], 25)
        flame = query.standardize_listing(
            listing("闪烁火焰 7-13+68 权冠"),
            query.item_for("flickering_flame"),
        )
        self.assertEqual(
            flame["values"],
            {"aura": 7, "fire_pierce": 13, "mana": 68},
        )

    def test_dream_shield_is_not_a_helmet(self):
        row = query.standardize_listing(
            listing("梦境盾 45全抗神圣小盾"),
            query.item_for("dream"),
        )
        self.assertEqual(row["category"], "unrecognised")
        self.assertIn("梦境盾", row["reason"])
        row = query.standardize_listing(
            listing("成品梦境 15ed 44抗底 神圣小盾制作"),
            query.item_for("dream"),
        )
        self.assertEqual(row["category"], "unrecognised")

    def test_barbarian_bo_and_druid_skill_bases(self):
        delirium = query.standardize_listing(
            listing("5BO头 迪勒瑞姆 战斗命令3"),
            query.item_for("delirium"),
        )
        self.assertEqual(delirium["base_type"], "barbarian")
        self.assertEqual(delirium["skills"]["战斗命令"], 3)
        meta = query.standardize_listing(
            listing("变形头 3狼怒 鹿头"),
            query.item_for("metamorphosis"),
        )
        self.assertEqual(meta["base_type"], "druid")
        self.assertEqual(meta["skills"]["狼怒"], 3)

    def test_saved_nonseason_sample_runs_for_all_items(self):
        path = (
            Path(__file__).resolve().parent
            / "runtime" / "runeword-research"
            / "helmet-runeword-market-nonseason.json"
        )
        rows = json.loads(path.read_text(encoding="utf-8"))["listings"]
        self.assertGreater(len(rows), 700)
        for key in query.ITEM_BY_KEY:
            result = query.evaluate_rows(
                rows,
                query.HelmetRunewordSettings(
                    source="sample",
                    runeword_key=key,
                ),
            )
            self.assertGreater(result["pool_size"], 0, key)


if __name__ == "__main__":
    unittest.main()
