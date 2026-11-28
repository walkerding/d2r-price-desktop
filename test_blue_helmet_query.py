# -*- coding: utf-8 -*-
import json
import unittest
from pathlib import Path

import blue_helmet_query as query


def listing(title: str, price: str = "10.00") -> dict:
    return {
        "title": title,
        "price": price,
        "url": "https://example.invalid/item",
        "shop_number": title,
    }


class BlueHelmetQueryTests(unittest.TestCase):
    def test_circlet_skill_fcr_and_base(self):
        row = query.standardize_listing(
            listing("3闪电20施法 权冠2孔"),
            "circlet",
        )
        self.assertEqual(row["base_code"], "ci3")
        self.assertEqual(row["sockets"], 2)
        self.assertEqual(row["skills"]["sorceress_lightning"], 3)
        self.assertEqual(row["values"]["fcr"], 20)

        paladin = query.standardize_listing(
            listing("2圣骑士20施法 头冠"),
            "circlet",
        )
        self.assertEqual(paladin["classes"]["paladin"], 2)
        self.assertEqual(paladin["base_code"], "ci1")

        fire = query.standardize_listing(
            listing("3火系技能20FCR2孔 权冠"),
            "circlet",
        )
        self.assertEqual(fire["skills"]["sorceress_fire"], 3)
        self.assertEqual(fire["values"]["fcr"], 20)
        self.assertEqual(fire["sockets"], 2)

    def test_socket_wording_distinguishes_current_and_task_sockets(self):
        current = query.standardize_listing(
            listing("3闪电20施法 2孔 头环"),
            "circlet",
        )
        self.assertEqual(current["sockets"], 2)
        self.assertEqual(current["socket_source"], "written")
        self.assertIsNone(current["task_sockets"])

        task = query.standardize_listing(
            listing("3闪电20施法 可拍去赌2孔 头环"),
            "circlet",
        )
        self.assertEqual(task["sockets"], 0)
        self.assertEqual(task["task_sockets"], 2)
        self.assertEqual(task["socket_source"], "task")

    def test_circlet_condition_combination(self):
        settings = query.BlueHelmetQuerySettings(
            family="circlet",
            conditions=(
                query.BlueHelmetCondition("sorceress_lightning", 3, 3),
                query.BlueHelmetCondition("fcr", 20, 20),
            ),
        )
        result = query.evaluate_rows(
            [
                listing("3闪电20施法"),
                listing("3闪电10施法"),
                listing("2闪电20施法"),
            ],
            settings,
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(len(result["groups"]["outside"]), 2)

    def test_general_three_socket_helmet(self):
        row = query.standardize_listing(
            listing("10最小伤害 3孔头盔 珠宝匠"),
            "general",
        )
        self.assertEqual(row["sockets"], 3)
        self.assertEqual(row["category"], "candidate")

        tower = query.standardize_listing(
            listing("塔盔 3孔 9力量"),
            "general",
        )
        self.assertEqual(tower["base_code"], "uhm")
        self.assertEqual(tower["sockets"], 3)
        self.assertEqual(tower["values"]["strength"], 9)

    def test_class_specific_helmet_is_not_circlet(self):
        row = query.standardize_listing(
            listing("5BO头 2野蛮人技能 3战斗号令"),
            "circlet",
        )
        self.assertEqual(row["category"], "unrecognised")
        self.assertIn("专属头盔", row["reason"])

    def test_barbarian_blue_helmet_tree_and_staffmods(self):
        row = query.standardize_listing(
            listing("5BO头 2野蛮人 3战斗命令 1寻找物品 尖牙盔"),
            "barbarian",
        )
        self.assertEqual(row["base_code"], "ba2")
        self.assertEqual(row["classes"]["barbarian"], 2)
        self.assertEqual(row["skills"]["barbarian_warcries"], 2)
        self.assertNotIn("barbarian_combat", row["skills"])
        self.assertEqual(row["staff"]["bo"], 3)
        self.assertEqual(row["staff"]["fi"], 1)

        settings = query.BlueHelmetQuerySettings(
            family="barbarian",
            conditions=(
                query.BlueHelmetCondition("bo", 3, 3),
                query.BlueHelmetCondition("fi", 1, 3),
            ),
        )
        result = query.evaluate_rows(
            [listing("5BO头 3战斗命令 1寻找物品 尖牙盔")],
            settings,
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)

        six = query.standardize_listing(
            listing("6波头 3战吼 3战斗命令 飞机头"),
            "barbarian",
        )
        self.assertEqual(six["skills"]["barbarian_warcries"], 3)
        self.assertEqual(six["staff"]["bo"], 3)

    def test_druid_blue_helmet_tree_and_staffmod(self):
        row = query.standardize_listing(
            listing("2召唤系技能 3召唤灰熊 2龙卷风 未打孔 狼头"),
            "druid",
        )
        self.assertEqual(row["base_code"], "dr1")
        self.assertEqual(row["skills"]["druid_summon"], 2)
        self.assertEqual(row["staff"]["staff:召唤灰熊"], 3)
        self.assertEqual(row["sockets"], 0)

    def test_saved_sample_is_structured(self):
        path = (
            Path(__file__).resolve().parent
            / "runtime" / "charm-research"
            / "blue-helmet-market-nonseason.json"
        )
        rows = json.loads(path.read_text(encoding="utf-8"))["listings"]
        circlet = query.evaluate_rows(
            rows,
            query.BlueHelmetQuerySettings(
                family="circlet",
                source="sample",
            ),
        )
        general = query.evaluate_rows(
            rows,
            query.BlueHelmetQuerySettings(
                family="general",
                source="sample",
            ),
        )
        self.assertGreaterEqual(
            circlet["standardization"]["structured"], 330
        )
        self.assertGreaterEqual(
            general["standardization"]["structured"], 120
        )


if __name__ == "__main__":
    unittest.main()
