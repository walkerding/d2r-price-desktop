from __future__ import annotations

import unittest

import wand_query


class WandQueryTests(unittest.TestCase):
    def test_all_twelve_wands_share_two_socket_maximum(self):
        self.assertEqual(len(wand_query.BASES), 12)
        self.assertTrue(all(
            base["max_sockets"] == 2 for base in wand_query.BASES
        ))

    def test_plus_three_skill_parsing(self):
        self.assertEqual(
            wand_query.plus3_skills("+3剧毒新星 +1骨矛 +3骨魂"),
            ["剧毒新星", "骨魂"],
        )
        self.assertEqual(
            wand_query.plus3_skills("毒环3 骨矛3"),
            ["剧毒新星", "骨矛"],
        )
        self.assertEqual(
            wand_query.skill_levels("+3剧毒新星 +1骨矛 +3骨魂"),
            {
                "剧毒新星": 3,
                "骨矛": 1,
                "骨魂": 3,
            },
        )

    def test_one_and_three_socket_wands_are_invalid(self):
        for title in ("白骨魔杖 1孔", "白骨魔杖 3孔"):
            with self.subTest(title=title):
                row = wand_query.standardize_listing({
                    "title": title,
                    "price": "1",
                })
                self.assertEqual(row["socket_state"], "invalid")

    def test_bone_spirit_bonus_requires_bone_spear(self):
        row = wand_query.standardize_listing({
            "title": "白骨魔杖 3骨矛 3骨魂 2孔",
            "price": "30",
        })
        self.assertEqual(row["base"], "白骨魔杖")
        self.assertEqual(row["plus3_skills"], ["骨矛", "骨魂"])
        self.assertTrue(row["high_value_combo"])

        result = wand_query.evaluate_rows(
            [{
                "title": "白骨魔杖 3骨矛 3骨魂 2孔",
                "price": "30",
            }],
            wand_query.WandQuerySettings(
                primary_skill="骨矛",
                primary_level=3,
                secondary_level=3,
                sockets=(2,),
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)

        poison = wand_query.evaluate_rows(
            [{"title": "白骨魔杖 3剧毒新星 2孔", "price": "10"}],
            wand_query.WandQuerySettings(
                primary_skill="剧毒新星",
                primary_level=3,
                secondary_level=3,
                sockets=(2,),
            ),
        )
        self.assertEqual(len(poison["groups"]["matched"]), 1)

    def test_dd373_staff_label_is_rejected_without_wand_base(self):
        row = wand_query.standardize_listing({
            "title": "+3剧毒新星 +1重生 2孔",
            "dd373_labels": ["死灵法师", "法杖", "2孔"],
        })
        self.assertEqual(row["category"], "unrecognised")

        wand = wand_query.standardize_listing({
            "title": "+3剧毒新星 +1重生 2孔",
            "dd373_labels": ["死灵法师", "手杖", "2孔"],
        })
        self.assertEqual(wand["category"], "candidate")
        self.assertEqual(wand["base"], "未写底材")

    def test_socket_selection_and_skill_filter(self):
        raw = [
            {"title": "白骨魔杖 3剧毒新星 0孔", "price": "10"},
            {"title": "白骨魔杖 3骨矛 任务2孔", "price": "20"},
            {"title": "白骨魔杖 3骨矛 1孔", "price": "30"},
            {"title": "白骨魔杖 2骨矛 2孔", "price": "40"},
        ]
        result = wand_query.evaluate_rows(
            raw,
            wand_query.WandQuerySettings(
                primary_skill="剧毒新星",
                primary_level=3,
                sockets=(0,),
            ),
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["matched"]],
            ["10"],
        )
        self.assertEqual(len(result["groups"]["outside"]), 3)

    def test_sample_does_not_guess_without_base_or_label(self):
        raw, _, _, _ = wand_query.fetch_pool(
            wand_query.WandQuerySettings(source="sample")
        )
        result = wand_query.evaluate_rows(
            raw,
            wand_query.WandQuerySettings(source="sample"),
        )
        self.assertEqual(len(result["groups"]["matched"]), 0)
        self.assertEqual(len(result["groups"]["outside"]), 0)
        self.assertEqual(len(result["groups"]["unrecognised"]), 4)
        self.assertEqual(len(result["groups"]["bundle"]), 1)


if __name__ == "__main__":
    unittest.main()
