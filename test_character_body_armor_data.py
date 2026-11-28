from __future__ import annotations

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "data" / "character_body_armor_bases_v1.json"


class CharacterBodyArmorDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.items = {
            item["name"]: item
            for item in json.loads(
                DATA_PATH.read_text(encoding="utf-8")
            )["items"]
        }

    def test_contains_elite_bases_and_mage_plate_exception(self):
        self.assertEqual(len(self.items), 16)
        self.assertEqual(self.items["法师铠"]["grade"], "扩展")
        self.assertEqual(self.items["法师铠"]["max_sockets"], 3)
        self.assertEqual(self.items["法师铠"]["defense_min"], 225)
        self.assertEqual(self.items["法师铠"]["defense_max"], 261)
        self.assertEqual(
            sum(item["grade"] == "精华" for item in self.items.values()),
            15,
        )

    def test_popular_body_armor_maximum_values_are_current(self):
        expected = {
            "统治者板甲": (410, 524, 603),
            "灰幕寿衣": (361, 467, 538),
            "大半身甲": (395, 501, 577),
        }
        for name, (minimum, maximum, maximum_15ed) in expected.items():
            item = self.items[name]
            self.assertEqual(item["defense_min"], minimum)
            self.assertEqual(item["defense_max"], maximum)
            self.assertEqual(
                (item["defense_max"] + 1) * 115 // 100,
                maximum_15ed,
            )


if __name__ == "__main__":
    unittest.main()
