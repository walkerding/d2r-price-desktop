# -*- coding: utf-8 -*-
import unittest

import set_query


def listing(title: str, price: str = "10.00") -> dict:
    return {
        "title": title,
        "price": price,
        "url": "https://example.invalid/item",
        "shop_number": title,
        "dd373_labels": [],
    }


class SetQueryTests(unittest.TestCase):
    def test_catalog_has_the_requested_tree(self):
        self.assertEqual(
            [entry["name"] for entry in set_query.SETS],
            ["塔拉夏的外袍", "霍拉松的辉煌"],
        )
        self.assertEqual(
            [entry["key"] for entry in set_query.STANDALONE],
            [
                "trang_gloves",
                "trang_belt",
                "disciple_gloves",
                "orphan_helm",
            ],
        )
        self.assertEqual(
            [entry["key"] for entry in set_query.WHOLE_ONLY],
            ["sigon_full"],
        )

    def test_tal_rasha_orb_compact_values_use_ice_lightning_fire_order(self):
        item = set_query.item_for("tal_rasha_orb")
        self.assertEqual(
            set_query.item_values("塔拉夏的无睑之脸121", item),
            {
                "cold_mastery": 1,
                "lightning_mastery": 2,
                "fire_mastery": 1,
            },
        )
        self.assertEqual(
            set_query.item_values("塔拉夏武器221冰电2技能", item),
            {
                "cold_mastery": 2,
                "lightning_mastery": 2,
                "fire_mastery": 1,
            },
        )
        self.assertEqual(
            set_query.item_values("塔拉夏武器 2电1冰火", item),
            {
                "cold_mastery": 1,
                "lightning_mastery": 2,
                "fire_mastery": 1,
            },
        )

    def test_tal_rasha_belt_parses_mf_and_defense(self):
        item = set_query.item_for("tal_rasha_belt")
        self.assertEqual(
            set_query.item_values("塔拉夏腰带 15MF 40防御", item),
            {"defense": 40, "magic_find": 15},
        )

    def test_set_items_show_complete_fixed_properties(self):
        self.assertEqual(
            set_query._DATA["source"]["provider"],
            "D2R.org / d2db game-table extract",
        )
        self.assertEqual(
            set_query.item_for("trang_gloves")["fixed"],
            [
                "+2 诅咒技能（仅限死灵法师）",
                "20% 快速施法",
                "+25% 毒素技能伤害",
                "+30 防御",
                "冰抗 +30%",
            ],
        )
        self.assertIn(
            "+400 防御",
            set_query.item_for("tal_rasha_armor")["fixed"],
        )
        for key in (
            "horazon_helm",
            "horazon_armor",
            "horazon_boots",
            "horazon_book",
        ):
            self.assertTrue(
                set_query.item_for(key)["fixed"],
                key,
            )
        self.assertFalse(any(
            "孔" in text
            for text in set_query.item_for("tal_rasha_helm")["fixed"]
        ))
        self.assertEqual(
            set_query.item_for("horazon_gloves")["fixed"],
            ["+140–270 火焰伤害"],
        )
        self.assertEqual(
            set_query.item_for("horazon_gloves")["set_bonuses"][0],
            {"pieces": 2, "text": "+30% 提升攻击速度"},
        )
        self.assertNotIn(
            "混沌",
            " ".join(set_query.item_for("horazon_book")["fixed"]),
        )
        self.assertIn(
            "10% 概率施展 3 级圣光弹",
            set_query.item_for("disciple_gloves")["fixed"],
        )
        self.assertEqual(
            [
                (row["key"], row["minimum"], row["maximum"])
                for row in set_query.item_for("orphan_helm")["variables"]
            ],
            [("defense", 187, 215)],
        )

    def test_horazon_compact_sequences_are_separated_by_item(self):
        self.assertEqual(
            set_query.item_values(
                "霍拉松的面容20/10",
                set_query.item_for("horazon_helm"),
            ),
            {"strength": 20, "magic_damage_reduction": 10},
        )
        self.assertEqual(
            set_query.item_values(
                "霍拉松的统治 83法力17-21-18",
                set_query.item_for("horazon_armor"),
            ),
            {
                "mana": 83,
                "cold_resist": 17,
                "lightning_resist": 21,
                "fire_resist": 18,
            },
        )
        self.assertEqual(
            set_query.item_values(
                "霍拉松的要塞 122/15/36",
                set_query.item_for("horazon_gloves"),
            ),
            {"attack_rating": 122, "dexterity": 15, "life": 36},
        )
        self.assertEqual(
            set_query.item_values(
                "霍拉松的传承 13/12/29",
                set_query.item_for("horazon_boots"),
            ),
            {"strength": 13, "dexterity": 12, "magic_resist": 29},
        )
        self.assertEqual(
            set_query.item_values(
                "霍拉松的秘密22 45",
                set_query.item_for("horazon_book"),
            ),
            {"vitality": 22, "life": 45},
        )

    def test_full_set_requires_all_pieces_or_strong_full_marker(self):
        item = set_query.item_for("tal_rasha_full")
        self.assertTrue(set_query._full_set_match(
            "塔拉夏五件套",
            item,
        )[0])
        self.assertFalse(set_query._full_set_match(
            "塔拉夏三件套 衣服 腰带 项链",
            item,
        )[0])
        self.assertIsNone(set_query._full_set_match(
            "霍拉松全套",
            item,
        )[0])

    def test_sigon_requires_six_pieces_and_has_no_single_items(self):
        item = set_query.item_for("sigon_full")
        self.assertTrue(set_query._full_set_match("西刚6件套", item)[0])
        self.assertFalse(set_query._full_set_match("西刚5件套", item)[0])
        self.assertNotIn("sigon_armor", set_query.ITEM_BY_KEY)

    def test_package_is_not_counted_as_one_item(self):
        result = set_query.evaluate_rows(
            [
                listing("手掌的安置 87防"),
                listing("手掌的安置+吉永之脸组合买"),
            ],
            set_query.SetQuerySettings(
                source="sample",
                item_key="disciple_gloves",
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(len(result["groups"]["bundle"]), 1)

    def test_saved_market_sample_runs_for_every_target(self):
        import json
        from pathlib import Path

        rows = json.loads(
            (
                Path(__file__).resolve().parent
                / "runtime" / "set-research" / "set-market-season.json"
            ).read_text(encoding="utf-8")
        )["listings"]
        for item_key in set_query.ITEM_BY_KEY:
            result = set_query.evaluate_rows(
                rows,
                set_query.SetQuerySettings(
                    source="sample",
                    item_key=item_key,
                ),
            )
            self.assertGreater(result["pool_size"], 0, item_key)


if __name__ == "__main__":
    unittest.main()
