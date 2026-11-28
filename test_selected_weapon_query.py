from __future__ import annotations

import unittest

import selected_weapon_query as query


class SelectedWeaponQueryTests(unittest.TestCase):
    def test_exact_fifteen_base_whitelist(self):
        self.assertEqual(len(query.BASE_BY_CODE), 14)
        self.assertEqual(
            {base["name"] for base in query.BY_KIND["斧"]},
            {"狂战斧", "镀银斧"},
        )
        self.assertEqual(len(query.BY_KIND["剑"]), 6)
        self.assertEqual(
            {base["name"] for base in query.BY_KIND["钉头锤"]},
            {"雷锤"},
        )
        self.assertEqual(
            {base["name"] for base in query.BY_KIND["长矛"]},
            {"女族长尖枪", "女族长矛", "幽灵矛", "战争长枪", "捕人叉"},
        )

    def test_phase_blade_cannot_be_ethereal(self):
        row = query.standardize_listing({
            "title": "无形6孔相位之刃",
            "price": "1",
        })
        self.assertEqual(row["category"], "outside")
        self.assertFalse(row["can_be_ethereal"])

        with self.assertRaises(ValueError):
            query.evaluate_rows(
                [],
                query.SelectedWeaponQuerySettings(
                    weapon_kind="剑",
                    base_code="7cr",
                    form="无形",
                ),
            )

    def test_amazon_spear_plus_three_skill(self):
        row = query.standardize_listing({
            "title": "女杰矛 3长矛和标枪技能 5孔 无形",
            "price": "10",
        })
        self.assertEqual(row["base"], "女族长矛")
        self.assertTrue(row["amazon_skill_base"])
        self.assertEqual(row["amazon_skill_level"], 3)
        self.assertEqual(row["form"], "无形")

        result = query.evaluate_rows(
            [
                {
                    "title": "女杰矛 3长矛和标枪技能 5孔 无形",
                    "price": "10",
                },
                {
                    "title": "幽灵矛 3长矛和标枪技能 5孔 无形",
                    "price": "20",
                },
            ],
            query.SelectedWeaponQuerySettings(
                weapon_kind="长矛",
                base_code="amd",
                require_amazon_skill_3=True,
            ),
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["matched"]],
            ["10"],
        )
        self.assertEqual(
            {row["price"] for row in result["groups"]["outside"]},
            {"20"},
        )

    def test_form_socket_ed_ar_filters(self):
        raw = [
            {
                "title": "15ED 3AR 无形5孔狂战斧",
                "price": "10",
            },
            {
                "title": "10ED 1AR 无形4孔镀银斧",
                "price": "20",
            },
            {
                "title": "无形5孔狂战斧",
                "price": "30",
            },
            {
                "title": "有形15ED 3AR 5孔狂战斧",
                "price": "40",
            },
        ]
        result = query.evaluate_rows(
            raw,
            query.SelectedWeaponQuerySettings(
                weapon_kind="斧",
                form="无形",
                sockets=(5,),
                enhanced_damage=(12, 15),
                attack_rating=(1, 3),
            ),
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["matched"]],
            ["10"],
        )
        self.assertEqual(
            {row["price"] for row in result["groups"]["outside"]},
            {"20", "40"},
        )
        self.assertEqual(
            {row["price"] for row in result["groups"]["unknown"]},
            {"30"},
        )

    def test_sample_market_family_counts(self):
        raw, _, _, _ = query.fetch_pool(
            query.SelectedWeaponQuerySettings(
                source="sample",
                weapon_kind="斧",
            )
        )
        expected = {
            "斧": 17,
            "剑": 161,
            "钉头锤": 31,
            "长矛": 34,
        }
        for kind, count in expected.items():
            result = query.evaluate_rows(
                raw,
                query.SelectedWeaponQuerySettings(
                    source="sample",
                    weapon_kind=kind,
                ),
            )
            self.assertEqual(
                len(result["groups"]["matched"]),
                count,
                kind,
            )


if __name__ == "__main__":
    unittest.main()
