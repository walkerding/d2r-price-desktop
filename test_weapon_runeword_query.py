# -*- coding: utf-8 -*-
import json
import unittest
from pathlib import Path

import weapon_runeword_query as query


def listing(title: str, price: str = "10.00") -> dict:
    return {
        "title": title,
        "price": price,
        "url": "https://example.invalid/item",
        "shop_number": title,
        "dd373_labels": [],
    }


class WeaponRunewordTests(unittest.TestCase):
    def test_selected_weapon_runewords(self):
        self.assertEqual(
            [item["name"] for item in query.ITEMS],
            [
                "悔恨", "最后希望", "死亡呼吸", "无限",
                "战争召唤", "橡树之心", "信心", "骄傲",
                "野兽", "死神", "末日", "寒冰",
                "瘟疫", "正义之手", "凤凰", "迷雾",
                "马赛克",
            ],
        )

    def test_grief_base_and_variables(self):
        row = query.standardize_listing(
            listing(
                "幻化之刃 悔恨 40攻速 400伤 "
                "15ED 3AR 15增强耐久"
            ),
            query.item_for("grief"),
        )
        self.assertEqual(row["base_code"], "7cr")
        self.assertEqual(row["base_enhanced_damage"], 15)
        self.assertEqual(row["base_attack_rating"], 3)
        self.assertEqual(row["base_enhanced_durability"], 15)
        self.assertEqual(row["values"]["ias"], 40)
        self.assertEqual(row["values"]["damage"], 400)

        compact = query.standardize_listing(
            listing("悔恨 32 366 10ED幻化底子"),
            query.item_for("grief"),
        )
        self.assertEqual(compact["base_code"], "7cr")
        self.assertEqual(compact["base_enhanced_damage"], 10)
        self.assertNotIn("life_after_kill", compact["values"])

    def test_last_wish_crushing_blow_and_cta_compacts(self):
        last_wish = query.standardize_listing(
            listing("最后希望 370ED 67CB 幻化之刃"),
            query.item_for("last_wish"),
        )
        self.assertEqual(last_wish["values"]["enhanced_damage"], 370)
        self.assertEqual(last_wish["values"]["crushing_blow"], 67)

        wave = query.standardize_listing(
            listing("2波战争召唤 水晶剑"),
            query.item_for("cta"),
        )
        self.assertEqual(wave["values"], {"battle_orders": 2})

        compact = query.standardize_listing(
            listing("战争召唤322 水晶剑"),
            query.item_for("cta"),
        )
        self.assertEqual(
            compact["values"],
            {
                "battle_command": 3,
                "battle_orders": 2,
                "battle_cry": 2,
            },
        )

    def test_faith_base_skill_requirement(self):
        rows = [
            listing("信心 15狂热 2全技能 3弓技能 大院长弓"),
            listing("信心 15狂热 2全技能 女族长弓"),
        ]
        result = query.evaluate_rows(
            rows,
            query.WeaponRunewordSettings(
                source="sample",
                runeword_key="faith",
                required_base_skill=True,
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(len(result["groups"]["unknown"]), 1)

    def test_mosaic_and_infinity_marketing_are_not_weapons(self):
        phoenix = query.standardize_listing(
            listing("2凤凰马赛克 3寒冰刃 巨鹰爪"),
            query.item_for("phoenix"),
        )
        self.assertEqual(phoenix["category"], "unrecognised")

        ice = query.standardize_listing(
            listing("马赛克 3寒冰刃 巨鹰爪"),
            query.item_for("ice"),
        )
        self.assertEqual(ice["category"], "unrecognised")

        infinity = query.standardize_listing(
            listing("满变眼光 无限回蓝术士佣兵毕业"),
            query.item_for("infinity"),
        )
        self.assertEqual(infinity["category"], "unrecognised")

    def test_saved_nonseason_sample_runs_for_all_items(self):
        path = (
            Path(__file__).resolve().parent
            / "runtime" / "runeword-research"
            / "weapon-runeword-market-nonseason.json"
        )
        rows = json.loads(path.read_text(encoding="utf-8"))["listings"]
        self.assertGreater(len(rows), 2500)
        for key in query.ITEM_BY_KEY:
            result = query.evaluate_rows(
                rows,
                query.WeaponRunewordSettings(
                    source="sample",
                    runeword_key=key,
                ),
            )
            self.assertGreater(result["pool_size"], 0, key)

    def test_mosaic_claw_skills_and_nonseason_only(self):
        row = query.standardize_listing(
            listing(
                "3凤无毛符文爪，马赛克 250ED "
                "15电14火13冰"
            ),
            query.item_for("mosaic"),
        )
        self.assertEqual(row["base_code"], "7tw")
        self.assertEqual(row["claw_skills"]["凤凰攻击"], 3)
        self.assertEqual(
            row["values"],
            {
                "enhanced_damage": 250,
                "fire_skill_damage": 14,
                "lightning_skill_damage": 15,
                "cold_skill_damage": 13,
            },
        )
        result = query.evaluate_rows(
            [listing(
                "3凤无毛符文爪，马赛克 250ED "
                "15电14火13冰"
            )],
            query.WeaponRunewordSettings(
                source="sample",
                runeword_key="mosaic",
                required_claw_skill="凤凰攻击",
                season="非赛季",
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)

        with self.assertRaisesRegex(ValueError, "仅支持非赛季"):
            query.evaluate_rows(
                [],
                query.WeaponRunewordSettings(
                    source="sample",
                    runeword_key="mosaic",
                    season="新赛季",
                ),
            )

        table = query.standardize_listing(
            listing("请看表格中价格:马赛克 模糊 嵌饰 3凤凰击"),
            query.item_for("mosaic"),
        )
        self.assertEqual(table["category"], "bundle")


if __name__ == "__main__":
    unittest.main()
