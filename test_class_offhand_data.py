from __future__ import annotations

import json
import unittest
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent


class ClassOffhandDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.warlock = json.loads(
            (ROOT / "data" / "warlock_books_v1.json").read_text(
                encoding="utf-8"
            )
        )
        cls.necro = json.loads(
            (ROOT / "data" / "necro_heads_v1.json").read_text(
                encoding="utf-8"
            )
        )

    def test_both_families_have_fifteen_bases_and_two_sockets(self):
        for payload in (self.warlock, self.necro):
            self.assertEqual(len(payload["items"]), 15)
            self.assertEqual(
                Counter(row["grade"] for row in payload["items"]),
                {"普通": 5, "扩展": 5, "精华": 5},
            )
            self.assertTrue(all(
                row["max_sockets"] == 2 for row in payload["items"]
            ))

    def test_warlock_book_names_cover_all_three_grades(self):
        names = {row["name"] for row in self.warlock["items"]}
        for expected in (
            "古书",
            "魔典",
            "黑暗典籍",
            "魔附魔典",
            "遗世卷册",
            "亵渎魔典",
        ):
            self.assertIn(expected, names)

    def test_necro_head_names_cover_legacy_families(self):
        names = {row["name"] for row in self.necro["items"]}
        for expected in (
            "保存完好的头骨",
            "圣师法器",
            "爪牙颅骨",
            "精华领主颅骨",
            "地狱魔颅骨",
        ):
            self.assertIn(expected, names)

    def test_candidate_tables_are_explicitly_provisional(self):
        warlock = json.loads(
            (
                ROOT / "data"
                / "warlock_book_skill_candidates_v1.json"
            ).read_text(encoding="utf-8")
        )
        necro = json.loads(
            (
                ROOT / "data"
                / "necro_head_skill_candidates_v1.json"
            ).read_text(encoding="utf-8")
        )
        self.assertFalse(warlock["complete"])
        self.assertFalse(necro["complete"])
        self.assertEqual(len(warlock["items"]), 10)
        self.assertEqual(len(necro["items"]), 12)


if __name__ == "__main__":
    unittest.main()
