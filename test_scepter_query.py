from __future__ import annotations

import unittest

import scepter_query


class ScepterQueryTests(unittest.TestCase):
    def test_only_three_five_socket_bases_remain(self):
        self.assertEqual(
            {base["name"] for base in scepter_query.BASES},
            {"战争权杖", "神圣权杖", "使者杖"},
        )
        self.assertTrue(all(
            base["base_max_sockets"] == 5
            for base in scepter_query.BASES
        ))
        eliminated = {
            scepter_query.ALL_SCEPTERS[code]["name"]
            for code in scepter_query.EXCLUDED_CODES
        }
        self.assertEqual(
            eliminated,
            {
                "权杖",
                "大权杖",
                "符文权杖",
                "圣水礼杖",
                "强威权杖",
                "炽天使杖",
            },
        )

    def test_skill_level_parser_handles_prefix_and_suffix(self):
        levels = scepter_query.skill_levels(
            "战争权杖 3祝福之锤 1专注，天堂之拳+2 圣光弹2"
        )
        self.assertEqual(
            levels,
            {
                "祝福之锤": 3,
                "专注": 1,
                "天堂之拳": 2,
                "圣光弹": 2,
            },
        )

    def test_hammer_route_values_sockets_and_focus(self):
        raw = [
            {
                "title": "战争权杖 4孔 3祝福之锤 3专注",
                "price": "100",
            },
            {
                "title": "战争权杖 4孔 3祝福之锤 2专注",
                "price": "50",
            },
            {
                "title": "战争权杖 4孔 2祝福之锤 3专注",
                "price": "40",
            },
            {
                "title": "战争权杖 5孔 3祝福之锤 3专注",
                "price": "10",
            },
        ]
        result = scepter_query.evaluate_rows(
            raw,
            scepter_query.ScepterQuerySettings(
                route="祝福之锤",
                blessing_hammer=2,
                focus=2,
                sockets=(0, 4),
            ),
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["matched"]],
            ["40", "50", "100"],
        )
        self.assertEqual(
            {row["price"] for row in result["groups"]["outside"]},
            {"10"},
        )

        selected_base = scepter_query.evaluate_rows(
            [
                {
                    "title": "神圣权杖 4孔 3祝福之锤 3专注",
                    "price": "1",
                },
                {
                    "title": "战争权杖 4孔 3祝福之锤 3专注",
                    "price": "2",
                },
            ],
            scepter_query.ScepterQuerySettings(
                route="祝福之锤",
                blessing_hammer=2,
                focus=2,
                sockets=(0, 4),
                base_code="9ws",
            ),
        )
        self.assertEqual(
            [row["base_code"] for row in selected_base["groups"]["matched"]],
            ["9ws"],
        )

    def test_fist_route_allows_zero_four_five_and_holy_bolt_bonus(self):
        raw = [
            {
                "title": "神圣权杖 5孔 3天堂之拳 3圣光弹",
                "price": "100",
            },
            {
                "title": "神圣权杖 任务5孔 3天堂之拳 2圣光弹",
                "price": "50",
            },
            {
                "title": "神圣权杖 4孔 3天堂之拳 3圣光弹",
                "price": "30",
            },
        ]
        result = scepter_query.evaluate_rows(
            raw,
            scepter_query.ScepterQuerySettings(
                route="天堂之拳",
                fist_of_heavens=3,
                holy_bolt=2,
                sockets=(0, 4, 5),
            ),
        )
        self.assertEqual(
            {row["price"] for row in result["groups"]["matched"]},
            {"30", "50", "100"},
        )

    def test_small_base_is_eliminated(self):
        row = scepter_query.standardize_listing({
            "title": "炽天使杖 4孔 3祝福之锤",
            "price": "1",
        })
        self.assertEqual(row["category"], "unrecognised")
        self.assertIn("最大孔数不超过3", row["reason"])

    def test_form_filter(self):
        result = scepter_query.evaluate_rows(
            [
                {
                    "title": "战争权杖 4孔 3祝福之锤 3专注 无形",
                    "price": "100",
                },
                {
                    "title": "战争权杖 4孔 3祝福之锤 3专注",
                    "price": "50",
                },
            ],
            scepter_query.ScepterQuerySettings(
                route="祝福之锤",
                sockets=(4,),
                form="无形",
            ),
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["matched"]],
            ["100"],
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["outside"]],
            ["50"],
        )

    def test_sample_routes_are_stable(self):
        raw, _, _, _ = scepter_query.fetch_pool(
            scepter_query.ScepterQuerySettings(source="sample")
        )
        hammer = scepter_query.evaluate_rows(
            raw,
            scepter_query.ScepterQuerySettings(
                source="sample",
                route="祝福之锤",
            ),
        )
        fist = scepter_query.evaluate_rows(
            raw,
            scepter_query.ScepterQuerySettings(
                source="sample",
                route="天堂之拳",
                sockets=(0, 4, 5),
            ),
        )
        self.assertEqual(len(hammer["groups"]["matched"]), 3)
        self.assertEqual(len(fist["groups"]["matched"]), 1)


if __name__ == "__main__":
    unittest.main()
