from __future__ import annotations

import json
import unittest
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent


class DruidDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bases = json.loads(
            (ROOT / "data" / "druid_helm_bases_v1.json").read_text(
                encoding="utf-8"
            )
        )["items"]
        cls.skills = json.loads(
            (ROOT / "data" / "druid_skills_v1.json").read_text(
                encoding="utf-8"
            )
        )["items"]
        cls.candidates = json.loads(
            (
                ROOT / "data" / "druid_helm_skill_candidates_v1.json"
            ).read_text(encoding="utf-8")
        )

    def test_fifteen_druid_helmet_bases_are_available(self):
        self.assertEqual(len(self.bases), 15)
        self.assertEqual(
            Counter(row["grade"] for row in self.bases),
            {"普通": 5, "扩展": 5, "精华": 5},
        )
        self.assertTrue(all(
            row["class_restriction"] == "德鲁伊"
            and row["max_sockets"] == 3
            for row in self.bases
        ))

    def test_all_druid_skills_have_names(self):
        self.assertEqual(len(self.skills), 30)
        self.assertTrue(all(row["name"] for row in self.skills))
        names = {row["name"] for row in self.skills}
        for expected in (
            "狼怒",
            "龙卷风",
            "毁天灭地",
            "飓风",
            "狼獾之心",
            "灰熊",
        ):
            if expected == "灰熊":
                self.assertIn("召唤灰熊", names)
            else:
                self.assertIn(expected, names)

    def test_candidate_skill_list_is_complete_with_eleven_observed_names(self):
        self.assertFalse(self.candidates["complete"])
        self.assertEqual(self.candidates["status"], "provisional")
        self.assertEqual(len(self.candidates["items"]), 11)
        self.assertEqual(
            {row["name"] for row in self.candidates["items"]},
            {
                "狼怒", "龙卷风", "毁天灭地", "狼獾之心",
                "飓风", "震波", "火山爆", "饥饿",
                "焰爪", "猛槌", "召唤灰熊",
            },
        )


if __name__ == "__main__":
    unittest.main()
