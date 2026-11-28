from __future__ import annotations

import unittest

import small_scepter_query as query


class SmallScepterQueryTests(unittest.TestCase):
    def test_three_maximum_three_socket_bases(self):
        self.assertEqual(
            {base["name"] for base in query.BASES},
            {"大权杖", "圣水礼杖", "炽天使杖"},
        )
        self.assertTrue(all(
            base["base_max_sockets"] == 3 for base in query.BASES
        ))

    def test_sockets_one_two_three_are_supported(self):
        raw = [
            {"title": "大权杖 1孔", "price": "1"},
            {"title": "大权杖 2孔", "price": "2"},
            {"title": "大权杖 3孔", "price": "3"},
        ]
        result = query.evaluate_rows(
            raw,
            query.SmallScepterQuerySettings(sockets=(1, 2, 3)),
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["matched"]],
            ["1", "2", "3"],
        )

    def test_ed_ar_and_durability_filters(self):
        raw = [
            {
                "title": "炽天使杖 3孔 15ED 3AR 15耐久 无形",
                "price": "10",
            },
            {
                "title": "炽天使杖 3孔 10ED 1AR 5耐久",
                "price": "20",
            },
            {
                "title": "炽天使杖 3孔",
                "price": "30",
            },
        ]
        result = query.evaluate_rows(
            raw,
            query.SmallScepterQuerySettings(
                sockets=(3,),
                enhanced_damage=(12, 15),
                attack_rating=(1, 3),
                enhanced_durability=(10, 15),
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
        self.assertEqual(
            {row["price"] for row in result["groups"]["unknown"]},
            {"30"},
        )

    def test_form_filter(self):
        result = query.evaluate_rows(
            [
                {"title": "圣水礼杖 3孔 无形", "price": "10"},
                {"title": "圣水礼杖 3孔 有形", "price": "20"},
            ],
            query.SmallScepterQuerySettings(
                sockets=(3,),
                form="无形",
            ),
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["matched"]],
            ["10"],
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["outside"]],
            ["20"],
        )


if __name__ == "__main__":
    unittest.main()
