from __future__ import annotations

import json
import unittest
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent


class OffhandShieldDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.general = json.loads(
            (ROOT / "data" / "general_shields_v1.json").read_text(
                encoding="utf-8"
            )
        )["items"]
        cls.paladin = json.loads(
            (ROOT / "data" / "paladin_shields_v1.json").read_text(
                encoding="utf-8"
            )
        )["items"]

    def test_general_shields_only_mark_monarch_as_valuable(self):
        self.assertEqual(len(self.general), 24)
        valuable = [
            row["name"]
            for row in self.general
            if row["valuable_general_shield"]
        ]
        self.assertEqual(valuable, ["统治者大盾"])
        monarch = next(
            row for row in self.general if row["name"] == "统治者大盾"
        )
        self.assertEqual(monarch["grade"], "精华")
        self.assertEqual(monarch["max_sockets"], 4)
        self.assertEqual(monarch["required_strength"], 156)

    def test_paladin_shields_have_five_bases_per_tier(self):
        self.assertEqual(len(self.paladin), 15)
        self.assertEqual(
            Counter(row["grade"] for row in self.paladin),
            {"普通": 5, "扩展": 5, "精华": 5},
        )
        elite = {
            row["name"]
            for row in self.paladin
            if row["grade"] == "精华"
        }
        self.assertEqual(
            elite,
            {
                "神圣小盾",
                "神圣轻圆盾",
                "库拉斯特盾",
                "萨卡兰姆盾",
                "漩涡盾",
            },
        )
        self.assertTrue(all(
            row["max_sockets"] == 4
            for row in self.paladin
            if row["grade"] == "精华"
        ))


if __name__ == "__main__":
    unittest.main()
