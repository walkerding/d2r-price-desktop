from __future__ import annotations

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "data" / "body_armor_elite_bases_v1.json"


class BodyArmorBaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.items = {
            item["name"]: item
            for item in json.loads(
                DATA_PATH.read_text(encoding="utf-8")
            )["items"]
        }

    def test_contains_fifteen_elite_body_armors(self):
        self.assertEqual(len(self.items), 15)
        self.assertTrue(all(
            item["grade"] == "精华"
            and item["max_sockets"] == 4
            for item in self.items.values()
        ))

    def test_strength_warning_matches_elite_data(self):
        over_normal = {
            name for name, item in self.items.items()
            if item["required_strength"] > 200
        }
        over_ethereal = {
            name for name, item in self.items.items()
            if item["required_strength_ethereal"] > 200
        }
        self.assertEqual(
            over_normal,
            {"漆甲", "暗影板甲", "神圣铠甲"},
        )
        self.assertEqual(
            over_ethereal,
            {"暗影板甲", "神圣铠甲"},
        )

    def test_ethereal_defense_maximum(self):
        self.assertEqual(self.items["灰幕寿衣"]["defense_max_ethereal"], 700)
        self.assertEqual(self.items["神圣铠甲"]["defense_max_ethereal"], 900)
        self.assertEqual(
            self.items["神圣铠甲"]["defense_max_ethereal_15ed"],
            1036,
        )


if __name__ == "__main__":
    unittest.main()
