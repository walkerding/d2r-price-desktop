from __future__ import annotations

import unittest
from collections import Counter

import white_weapon_bases


class WhiteWeaponDataTests(unittest.TestCase):
    def test_excluded_categories_are_removed_from_active_taxonomy(self):
        self.assertEqual(len(white_weapon_bases.ALL_BASES), 291)
        self.assertEqual(len(white_weapon_bases.BASES), 219)
        self.assertEqual(
            white_weapon_bases.KIND_ORDER,
            (
                "斧", "剑", "钉头锤", "弓", "匕首",
                "长柄武器", "权杖", "爪子", "手杖", "长矛",
            ),
        )
        self.assertEqual(
            set(white_weapon_bases.EXCLUDED_KINDS),
            {"法球", "标枪", "投掷武器", "法杖", "十字弓"},
        )
        self.assertNotIn("法球", white_weapon_bases.KIND_ORDER)
        self.assertNotIn("标枪", white_weapon_bases.KIND_ORDER)
        self.assertNotIn("投掷武器", white_weapon_bases.KIND_ORDER)
        self.assertNotIn("法杖", white_weapon_bases.KIND_ORDER)
        self.assertNotIn("十字弓", white_weapon_bases.KIND_ORDER)
        self.assertNotIn("十字弓", white_weapon_bases.KIND_ORDER)
        self.assertEqual(set(white_weapon_bases.BY_KIND), set(
            white_weapon_bases.KIND_ORDER
        ))

    def test_base_counts_and_grades_are_complete(self):
        self.assertEqual(len(white_weapon_bases.BY_KIND["剑"]), 42)
        self.assertEqual(len(white_weapon_bases.BY_KIND["斧"]), 30)
        self.assertEqual(len(white_weapon_bases.BY_KIND["匕首"]), 12)
        self.assertEqual(len(white_weapon_bases.ALL_BY_KIND["法球"]), 15)
        self.assertEqual(
            Counter(
                base["grade"] for base in white_weapon_bases.BASES
            ),
            {"普通": 73, "扩展": 73, "精华": 73},
        )

    def test_known_polearm_is_not_misclassified_as_axe(self):
        scraper = next(
            base for base in white_weapon_bases.BASES
            if base["name"] == "食肉魔斧"
        )
        self.assertEqual(scraper["weapon_kind"], "长柄武器")

    def test_search_uses_base_aliases(self):
        self.assertIn(
            "剑",
            white_weapon_bases.matching_kinds("巨神刃"),
        )
        self.assertIn(
            "长柄武器",
            white_weapon_bases.matching_kinds("食肉魔斧"),
        )


if __name__ == "__main__":
    unittest.main()
