from __future__ import annotations

import unittest

import polearm_query


class PolearmQueryTests(unittest.TestCase):
    def test_only_six_elite_bases_and_normal_scythe_are_exposed(self):
        self.assertEqual(len(polearm_query.BASES), 7)
        self.assertEqual(
            {base["name"] for base in polearm_query.BASES},
            {
                "巨镰",
                "砍斧",
                "重长柄斧",
                "秘文斧",
                "巨型砍斧",
                "巨神戟",
                "食肉魔斧",
            },
        )
        self.assertEqual(
            polearm_query.BASE_BY_CODE["scy"]["grade"],
            "普通",
        )

    def test_normal_scythe_accepts_short_name_but_not_other_scythes(self):
        scythe = polearm_query.standardize_listing({
            "title": "4孔镰刀 眼光底材 手持无限",
            "price": "1",
        })
        self.assertEqual(scythe["base"], "巨镰")

        war = polearm_query.standardize_listing({
            "title": "战争镰刀 4孔",
            "price": "1",
        })
        self.assertEqual(war["category"], "unrecognised")

        grim = polearm_query.standardize_listing({
            "title": "恐怖镰刀 5孔",
            "price": "1",
        })
        self.assertEqual(grim["category"], "unrecognised")

        for title in (
            "4孔征战镰刀 眼光底材",
            "残酷镰刀，4孔，符文底材",
            "4孔 战斗镰刀",
        ):
            with self.subTest(title=title):
                row = polearm_query.standardize_listing({
                    "title": title,
                    "price": "1",
                })
                self.assertEqual(row["category"], "unrecognised")

    def test_longer_giant_thresher_alias_wins_over_thresher(self):
        giant = polearm_query.standardize_listing({
            "title": "无形6孔巨型砍斧 鲛尾巨斧",
            "price": "8",
        })
        self.assertEqual(giant["base"], "巨型砍斧")
        self.assertEqual(giant["form"], "无形")
        self.assertEqual(giant["socket_state"], "natural6")

        normal = polearm_query.standardize_listing({
            "title": "无形5孔砍斧 锐利之斧",
            "price": "4",
        })
        self.assertEqual(normal["base"], "砍斧")

    def test_form_socket_ed_and_ar_filters(self):
        raw = [
            {
                "title": "15ED 3AR 无形5孔砍斧",
                "price": "10",
            },
            {
                "title": "10ED 1AR 无形4孔重长柄斧",
                "price": "20",
            },
            {
                "title": "无形5孔秘文斧",
                "price": "30",
            },
            {
                "title": "有形15ED 3AR 5孔砍斧",
                "price": "40",
            },
        ]
        result = polearm_query.evaluate_rows(
            raw,
            polearm_query.PolearmQuerySettings(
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

    def test_task_socket_is_current_zero(self):
        row = polearm_query.standardize_listing({
            "title": "11ED无形秘文斧 永恒底材 任务5孔",
            "price": "1",
        })
        self.assertEqual(row["socket_state"], "task5")
        self.assertEqual(row["sockets"], 0)

    def test_sample_market_groups_are_stable(self):
        raw, _, _, _ = polearm_query.fetch_pool(
            polearm_query.PolearmQuerySettings(source="sample")
        )
        result = polearm_query.evaluate_rows(
            raw,
            polearm_query.PolearmQuerySettings(source="sample"),
        )
        self.assertEqual(len(result["groups"]["matched"]), 155)
        self.assertEqual(len(result["groups"]["unknown"]), 36)
        self.assertEqual(len(result["groups"]["bundle"]), 4)


if __name__ == "__main__":
    unittest.main()
