from __future__ import annotations

import json
import unittest
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "data" / "barbarian_helm_bases_v1.json"


class BarbarianHelmetBaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.payload = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        cls.items = {
            item["name"]: item
            for item in cls.payload["items"]
        }

    def test_contains_all_fifteen_barbarian_helmet_bases(self):
        self.assertEqual(len(self.items), 15)
        self.assertEqual(
            Counter(item["grade"] for item in self.items.values()),
            {"普通": 5, "扩展": 5, "精华": 5},
        )
        self.assertTrue(all(
            item["class_restriction"] == "野蛮人"
            and item["can_roll_skill_mods"]
            and item["max_sockets"] == 3
            for item in self.items.values()
        ))

    def test_base_requirements_are_preserved(self):
        self.assertEqual(self.items["颚骨帽"]["required_strength"], 25)
        self.assertEqual(self.items["克害盔"]["required_strength"], 106)
        self.assertEqual(self.items["守护者王冠"]["required_strength"], 196)


if __name__ == "__main__":
    unittest.main()
