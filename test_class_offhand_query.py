from __future__ import annotations

import unittest

import class_offhand_query as query


class ClassOffhandQueryTests(unittest.TestCase):
    def test_family_search_terms_include_base_names_and_aliases(self):
        warlock_terms = set(query.FAMILIES["warlock_book"]["search_terms"])
        self.assertIn("典籍", warlock_terms)
        self.assertIn("秘典", warlock_terms)
        self.assertIn("术士宝典", warlock_terms)

        necro_terms = set(query.FAMILIES["necro_head"]["search_terms"])
        self.assertIn("保存完好的头骨", necro_terms)
        self.assertIn("防腐之首", necro_terms)
        self.assertIn("剧毒新星", necro_terms)

    def test_plus_three_skills_handle_prefix_suffix_and_to_wording(self):
        self.assertEqual(
            set(query.plus3_skills(
                "3深渊、3束缚恶魔",
                "warlock_book",
            )),
            {"深渊", "束缚恶魔"},
        )
        self.assertEqual(
            query.plus3_skills(
                "+3至束缚恶魔（仅限术士） 任务必出2孔",
                "warlock_book",
            ),
            ["束缚恶魔"],
        )
        self.assertEqual(
            query.plus3_skills(
                "剧毒新星3，骨矛1，毒爆+3",
                "necro_head",
            ),
            ["剧毒新星", "毒爆"],
        )

    def test_task_two_socket_and_three_socket_boundary(self):
        task = query.standardize_listing(
            {"title": "3束缚恶魔 任务必出两孔"},
            "warlock_book",
        )
        self.assertEqual(task["socket_state"], "task2")
        self.assertEqual(task["sockets"], 0)

        invalid = query.standardize_listing(
            {"title": "3深渊 天然3孔"},
            "warlock_book",
        )
        self.assertEqual(invalid["socket_state"], "invalid")

        result = query.evaluate_rows(
            [{"title": "3深渊 天然3孔", "price": "1"}],
            query.ClassOffhandQuerySettings(family="warlock_book"),
        )
        self.assertEqual(len(result["groups"]["outside"]), 1)

    def test_warlock_weapon_label_is_not_treated_as_book(self):
        row = query.standardize_listing(
            {
                "title": "3深渊2末日",
                "dd373_labels": ["术士", "匕首", "0孔", "有形"],
            },
            "warlock_book",
        )
        self.assertEqual(row["category"], "unrecognised")
        self.assertIn("非书本", row["reason"])

    def test_necro_fireball_label_allows_title_without_base_name(self):
        row = query.standardize_listing(
            {
                "title": "+3剧毒新星 +1重生",
                "dd373_labels": ["死灵法师", "法球", "0孔", "有形"],
            },
            "necro_head",
        )
        self.assertEqual(row["category"], "candidate")
        self.assertEqual(row["base"], "未写底材")
        self.assertEqual(row["primary_candidates"], ["剧毒新星"])
        self.assertEqual(row["other_plus3_skills"], [])

    def test_dd373_subtitle_supplies_socket_and_form_without_title_wording(self):
        row = query.standardize_listing(
            {
                "title": "3召唤污染魔",
                "dd373_labels": ["术士", "2孔", "无形"],
            },
            "warlock_book",
        )
        self.assertEqual(row["socket_state"], "natural2")
        self.assertEqual(row["sockets"], 2)
        self.assertEqual(row["form"], "无形")

    def test_necro_wand_label_is_rejected_even_with_necro_skill(self):
        row = query.standardize_listing(
            {
                "title": "+3剧毒新星 +1重生",
                "dd373_labels": ["死灵法师", "法杖", "2孔", "有形"],
            },
            "necro_head",
        )
        self.assertEqual(row["category"], "unrecognised")
        self.assertIn("法球", row["reason"])

    def test_unlimited_socket_query_keeps_unwritten_socket_listing(self):
        rows = [
            {"title": "3召唤污染魔-术士宝典", "price": "2"},
            {"title": "3深渊 天然2孔", "price": "3"},
        ]
        unlimited = query.evaluate_rows(
            rows,
            query.ClassOffhandQuerySettings(family="warlock_book"),
        )
        self.assertEqual(len(unlimited["groups"]["matched"]), 2)

        natural = query.evaluate_rows(
            rows,
            query.ClassOffhandQuerySettings(
                family="warlock_book",
                socket_mode="天然2孔",
            ),
        )
        self.assertEqual(
            [row["price"] for row in natural["groups"]["matched"]],
            ["3"],
        )
        self.assertEqual(len(natural["groups"]["unknown"]), 1)

    def test_sample_queries_exercise_both_families(self):
        warlock_raw, _, _, _ = query.fetch_pool(
            query.ClassOffhandQuerySettings(
                family="warlock_book",
                source="sample",
            )
        )
        warlock = query.evaluate_rows(
            warlock_raw,
            query.ClassOffhandQuerySettings(
                family="warlock_book",
                source="sample",
            ),
        )
        self.assertEqual(len(warlock["groups"]["matched"]), 12)

        necro_raw, _, _, _ = query.fetch_pool(
            query.ClassOffhandQuerySettings(
                family="necro_head",
                source="sample",
            )
        )
        necro = query.evaluate_rows(
            necro_raw,
            query.ClassOffhandQuerySettings(
                family="necro_head",
                source="sample",
            ),
        )
        self.assertEqual(len(necro["groups"]["matched"]), 0)
        self.assertEqual(len(necro["groups"]["bundle"]), 1)


if __name__ == "__main__":
    unittest.main()
