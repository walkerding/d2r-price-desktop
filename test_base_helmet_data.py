from __future__ import annotations

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "data" / "helmet_elite_bases_v1.json"


class EliteHelmetBaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.payload = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        cls.items = {
            item["name"]: item
            for item in cls.payload["items"]
        }

    def test_only_five_useful_general_elite_helmet_bases_are_included(self):
        self.assertEqual(len(self.items), 5)
        self.assertEqual(
            set(self.items),
            {
                "权冠",
                "塔盔",
                "宝冠",
                "恶魔面甲",
                "白骨面甲",
            },
        )
        self.assertTrue(all(
            item["grade"] == "精华"
            and item["slot"] == "头盔"
            and not item["class_restriction"]
            and not item["can_roll_skill_mods"]
            and item["max_sockets"] >= 3
            for item in self.items.values()
        ))

    def test_d2core_defense_strength_and_sockets_are_preserved(self):
        expected = {
            "权冠": (50, 60, 0, 3),
            "塔盔": (114, 159, 192, 3),
            "宝冠": (111, 165, 174, 3),
            "恶魔面甲": (101, 154, 102, 3),
            "白骨面甲": (100, 157, 106, 3),
        }
        actual = {
            name: (
                item["defense_min"],
                item["defense_max"],
                item["required_strength"],
                item["max_sockets"],
            )
            for name, item in self.items.items()
        }
        self.assertEqual(actual, expected)

    def test_ethereal_requirements_are_derived_consistently(self):
        for item in self.items.values():
            strength = item["required_strength"]
            self.assertEqual(
                item["required_strength_ethereal"],
                strength - strength // 10,
            )
            self.assertEqual(
                item["defense_min_ethereal"],
                item["defense_min"] * 3 // 2,
            )
            self.assertEqual(
                item["defense_max_ethereal"],
                item["defense_max"] * 3 // 2,
            )
            self.assertEqual(
                item["defense_max_tangible_15ed"],
                (item["defense_max"] + 1) * 115 // 100,
            )
            self.assertEqual(
                item["defense_max_ethereal_15ed"],
                ((item["defense_max"] + 1) * 3 // 2) * 115 // 100,
            )

    def test_seller_aliases_needed_for_current_titles_are_present(self):
        self.assertIn("螺旋头盔", self.items["塔盔"]["aliases"])
        self.assertIn("日冕之冠", self.items["宝冠"]["aliases"])
        self.assertIn("恶魔头盖骨面具", self.items["恶魔面甲"]["aliases"])


if __name__ == "__main__":
    unittest.main()
