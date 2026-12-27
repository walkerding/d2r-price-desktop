from __future__ import annotations

import unittest

import druid_helm_query as query


class DruidHelmetQueryTests(unittest.TestCase):
    def test_candidate_skill_table_is_explicitly_provisional(self):
        self.assertFalse(query.CANDIDATE_DATA["complete"])
        self.assertEqual(len(query.CANDIDATE_NAMES), 30)
        self.assertEqual(set(query.CANDIDATE_NAMES),{r["name"] for r in query.SKILLS})
        self.assertEqual(
            {r["name"] for r in query.CANDIDATE_DATA["items"]},
            {
                "狼怒",
                "龙卷风",
                "毁天灭地",
                "狼獾之心",
                "飓风",
                "震波",
                "火山爆",
                "饥饿",
                "焰爪",
                "猛槌",
                "召唤灰熊",
            },
        )

    def test_plus_three_extraction_handles_prefix_and_suffix_levels(self):
        self.assertEqual(
            query.plus3_skills("3龙卷风 3震波"),
            ["震波", "龙卷风"],
        )
        self.assertEqual(
            query.plus3_skills("狼獾之心+3，火山喷发+1"),
            ["狼獾之心"],
        )
        self.assertEqual(
            query.plus3_skills("狼头，狂暴连击3，震波3，3孔"),
            ["狼怒", "震波"],
        )
        self.assertEqual(
            query.plus3_skills("3撞锤/猛槌 2飓风装甲"),
            ["猛槌"],
        )

    def test_one_skill_level_is_not_treated_as_next_skill_plus_three(self):
        self.assertEqual(
            query.plus3_skills("1飓风 3龙卷风 3火山 3孔"),
            ["火山爆", "龙卷风"],
        )

    def test_primary_skill_filter_and_socket_filter(self):
        raw = [
            {"title": "3龙卷风 天然3孔", "price": "20"},
            {"title": "3龙卷风 任务3孔", "price": "10"},
            {"title": "3毁天灭地 3孔", "price": "15"},
        ]
        tornado = query.evaluate_rows(
            raw,
            query.DruidHelmetQuerySettings(
                primary_skill="龙卷风",
                socket_mode="天然3孔",
            ),
        )
        self.assertEqual(
            [row["price"] for row in tornado["groups"]["matched"]],
            ["20"],
        )
        self.assertEqual(len(tornado["groups"]["outside"]), 2)

    def test_non_druid_base_with_druid_word_is_rejected(self):
        row = query.standardize_listing({
            "title": "3变形5吸蓝 权冠底",
            "price": "1",
        })
        self.assertEqual(row["category"], "unrecognised")
        self.assertIn("其他通用或野蛮人底材", row["reason"])

    def test_enhanced_defense_range_is_filtered(self):
        raw = [
            {"title": "3龙卷风 天然3孔 15ED", "price": "15"},
            {"title": "3龙卷风 天然3孔 5ED", "price": "5"},
        ]
        result = query.evaluate_rows(
            raw,
            query.DruidHelmetQuerySettings(
                enhanced_defense=(15, 15),
            ),
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["matched"]],
            ["15"],
        )
        self.assertEqual(
            {row["price"] for row in result["groups"]["outside"]},
            {"5"},
        )


if __name__ == "__main__":
    unittest.main()
