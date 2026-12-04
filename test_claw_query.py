# -*- coding: utf-8 -*-
import unittest

import claw_query


def listing(title: str, price: str = "10.00") -> dict:
    return {
        "title": title,
        "price": price,
        "url": "https://example.invalid/item",
        "shop_number": title,
        "dd373_labels": ["刺客", "爪子", "3孔", "有形"],
    }


class ClawQueryTests(unittest.TestCase):
    def test_skill_trees_partition_all_assassin_skills(self):
        groups = dict(claw_query.SKILL_TREES)
        self.assertEqual(tuple(groups), ("武学系", "陷阱系", "暗影系"))
        self.assertEqual(
            set().union(*map(set, groups.values())),
            set(claw_query.SKILL_NAMES),
        )
        self.assertEqual(len(groups["武学系"]), 10)
        self.assertEqual(len(groups["陷阱系"]), 10)
        self.assertEqual(len(groups["暗影系"]), 10)
        self.assertIn("凤凰攻击", groups["武学系"])
        self.assertIn("雷光守卫", groups["陷阱系"])
        self.assertIn("死亡守卫", groups["陷阱系"])
        self.assertIn("心灵爆震", groups["暗影系"])

    def test_twelve_three_socket_bases_remain_and_two_are_priority(self):
        self.assertEqual(len(claw_query.ALL_BASES), 21)
        self.assertEqual(len(claw_query.BASES), 12)
        self.assertEqual(len(claw_query.EXCLUDED_CODES), 9)
        self.assertEqual(
            [base["name"] for base in claw_query.PRIORITY_BASES],
            ["大型刃爪", "符文刃爪"],
        )
        self.assertEqual(len(claw_query.OTHER_BASES), 10)

    def test_maximum_two_socket_claws_are_rejected(self):
        row = claw_query.standardize_listing(
            listing("3凤凰击 3孔 拳剑")
        )
        self.assertEqual(row["category"], "unrecognised")
        self.assertIn("最大2孔", row["reason"])

    def test_skill_parser_handles_prefix_suffix_and_common_aliases(self):
        self.assertEqual(
            claw_query.skill_levels(
                "3凤凰击3雷电爪2影身战士 3镶孔"
            ),
            {
                "凤凰攻击": 3,
                "雷电爪": 3,
                "影身战士": 2,
            },
        )
        self.assertEqual(
            claw_query.skill_levels(
                "电能守卫3 心灵爆震3 雷光卫哨3 3孔巨鹰爪"
            ),
            {
                "电能守卫": 3,
                "心灵爆震": 3,
                "雷光守卫": 3,
            },
        )

    def test_socket_three_after_level_two_is_not_read_as_level_three(self):
        self.assertEqual(
            claw_query.skill_levels("巨鹰爪 2影身战士 3孔 马赛克底材"),
            {"影身战士": 2},
        )

    def test_three_conditions_must_all_match_the_same_listing(self):
        rows = [
            listing("3凤凰击3雷电爪3影身战士3孔符文爪"),
            listing("3凤凰击2雷电爪3影身战士3孔符文爪"),
            listing("3凤凰击3孔符文爪"),
        ]
        result = claw_query.evaluate_rows(
            rows,
            claw_query.ClawQuerySettings(
                source="sample",
                base_code="7tw",
                skill_conditions=(
                    ("凤凰攻击", 3),
                    ("雷电爪", 3),
                    ("影身战士", 3),
                ),
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(
            result["groups"]["matched"][0]["shop_number"],
            rows[0]["shop_number"],
        )
        self.assertEqual(len(result["groups"]["outside"]), 1)
        self.assertEqual(len(result["groups"]["unknown"]), 1)

    def test_fast_pair_combines_giant_eagle_and_rune_claws(self):
        rows = [
            listing("3凤凰击 3孔 巨鹰爪"),
            listing("3凤凰击 3孔 符文爪"),
            listing("3凤凰击 3孔 近身刃"),
        ]
        result = claw_query.evaluate_rows(
            rows,
            claw_query.ClawQuerySettings(
                source="sample",
                base_code=claw_query.FAST_BASE_CODE,
                skill_conditions=(("凤凰攻击", 3),),
                sockets=(3,),
            ),
        )
        self.assertEqual(
            {
                row["base_code"]
                for row in result["groups"]["matched"]
            },
            {"9tw", "7tw"},
        )
        self.assertEqual(len(result["groups"]["matched"]), 2)
        self.assertEqual(len(result["groups"]["outside"]), 1)
        self.assertEqual(
            result["groups"]["outside"][0]["reason"],
            "不是巨鹰爪或符文爪",
        )

    def test_duplicate_or_empty_conditions_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "1–3"):
            claw_query.evaluate_rows(
                [],
                claw_query.ClawQuerySettings(skill_conditions=()),
            )
        with self.assertRaisesRegex(ValueError, "不能重复"):
            claw_query.evaluate_rows(
                [],
                claw_query.ClawQuerySettings(
                    skill_conditions=(
                        ("凤凰攻击", 3),
                        ("凤凰攻击", 1),
                    )
                ),
            )

    def test_saved_nonseason_sample_runs_through_the_multiskill_flow(self):
        result = claw_query.run_query(claw_query.ClawQuerySettings(
            source="sample",
            skill_conditions=(("凤凰攻击", 3),),
        ))
        self.assertGreater(result["pool_size"], 100)
        self.assertGreater(len(result["groups"]["matched"]), 0)
        self.assertTrue(all(
            row["skill_levels"]["凤凰攻击"] >= 3
            for row in result["groups"]["matched"]
        ))

    def test_saved_nonseason_sample_contains_trap_claws(self):
        result = claw_query.run_query(claw_query.ClawQuerySettings(
            source="sample",
            skill_conditions=(("雷光守卫", 3),),
        ))
        self.assertGreater(len(result["groups"]["matched"]), 0)
        self.assertTrue(all(
            row["skill_levels"]["雷光守卫"] >= 3
            for row in result["groups"]["matched"]
        ))


if __name__ == "__main__":
    unittest.main()
