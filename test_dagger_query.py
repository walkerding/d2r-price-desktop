from __future__ import annotations

import unittest

import dagger_query


class DaggerQueryTests(unittest.TestCase):
    def test_only_six_maximum_three_socket_bases_remain(self):
        self.assertEqual(
            {base["name"] for base in dagger_query.BASES},
            {"传说匕刺", "牙刃刀", "五指短剑", "小剑", "波刃剑", "短刃"},
        )
        self.assertTrue(all(
            base["base_max_sockets"] == 3 for base in dagger_query.BASES
        ))
        self.assertTrue(all(
            dagger_query.ALL_DAGGERS[code]["base_max_sockets"] < 3
            for code in dagger_query.EXCLUDED_CODES
        ))

    def test_abyss_skill_and_socket_filters(self):
        raw = [
            {"title": "波刃剑 3深渊 天然3孔", "price": "10"},
            {"title": "波刃剑 2深渊 天然3孔", "price": "5"},
            {"title": "波刃剑 3深渊 任务3孔", "price": "8"},
            {"title": "波刃剑 3深渊 2孔", "price": "3"},
        ]
        result = dagger_query.evaluate_rows(
            raw,
            dagger_query.DaggerQuerySettings(
                abyss_level=3,
                sockets=(0, 3),
            ),
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["matched"]],
            ["8", "10"],
        )
        self.assertEqual(
            {row["price"] for row in result["groups"]["outside"]},
            {"3", "5"},
        )

        with_chain = dagger_query.evaluate_rows(
            [
                {
                    "title": "波刃剑 3深渊 2瘴气锁链 3孔",
                    "price": "30",
                },
                {
                    "title": "波刃剑 3深渊 1瘴气锁链 3孔",
                    "price": "20",
                },
            ],
            dagger_query.DaggerQuerySettings(
                abyss_level=3,
                miasma_chains_level=2,
                sockets=(3,),
            ),
        )
        self.assertEqual(
            [row["price"] for row in with_chain["groups"]["matched"]],
            ["30"],
        )

    def test_base_less_title_requires_dagger_label(self):
        dagger = dagger_query.standardize_listing({
            "title": "3深渊2末日 任务3孔",
            "dd373_labels": ["术士", "匕首", "0孔", "有形"],
        })
        self.assertEqual(dagger["category"], "candidate")
        self.assertEqual(dagger["base"], "未写底材")

        book = dagger_query.standardize_listing({
            "title": "3深渊2末日 任务3孔",
            "dd373_labels": ["术士", "0孔", "有形"],
        })
        self.assertEqual(book["category"], "unrecognised")

        generic = dagger_query.standardize_listing({
            "title": "3深渊匕首 任务3孔",
            "dd373_labels": ["术士", "匕首", "0孔", "有形"],
        })
        self.assertEqual(generic["category"], "candidate")
        self.assertEqual(generic["base"], "未写底材")

    def test_form_filter_and_base_selection(self):
        raw = [
            {"title": "波刃剑 3深渊 3孔 无形", "price": "20"},
            {"title": "波刃剑 3深渊 3孔", "price": "10"},
            {"title": "短刃 3深渊 3孔 无形", "price": "30"},
        ]
        result = dagger_query.evaluate_rows(
            raw,
            dagger_query.DaggerQuerySettings(
                base_code="kri",
                abyss_level=3,
                sockets=(3,),
                form="无形",
            ),
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["matched"]],
            ["20"],
        )
        self.assertEqual(
            {row["price"] for row in result["groups"]["outside"]},
            {"10", "30"},
        )

    def test_sample_market_groups_are_stable(self):
        raw, _, _, _ = dagger_query.fetch_pool(
            dagger_query.DaggerQuerySettings(source="sample")
        )
        result = dagger_query.evaluate_rows(
            raw,
            dagger_query.DaggerQuerySettings(source="sample"),
        )
        self.assertEqual(len(result["groups"]["matched"]), 8)
        self.assertEqual(len(result["groups"]["bundle"]), 0)


if __name__ == "__main__":
    unittest.main()
