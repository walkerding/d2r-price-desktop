from __future__ import annotations

import unittest

import helmet_base_logic as logic


class HelmetDefenseBoundsTests(unittest.TestCase):
    def test_all_useful_bases_share_one_cross_base_range(self):
        self.assertEqual(logic.defense_bounds("有形"), logic.DefenseBounds(50, 190))
        self.assertEqual(logic.defense_bounds("无形"), logic.DefenseBounds(75, 286))
        self.assertEqual(logic.defense_bounds("不限"), logic.DefenseBounds(50, 286))

    def test_specific_ethereal_base_uses_ethereal_bounds(self):
        self.assertEqual(
            logic.defense_bounds("无形", ("usk",)),
            logic.DefenseBounds(151, 266),
        )
        self.assertEqual(
            logic.defense_bounds("有形", ("usk",)),
            logic.DefenseBounds(101, 178),
        )

    def test_enhanced_defense_is_applied_to_form_specific_maximum(self):
        demonhead = next(
            row for row in logic.load_bases() if row["name"] == "恶魔面甲"
        )
        self.assertEqual(
            logic.defense_from_ed(
                demonhead,
                9,
                ethereal=False,
            ),
            168,
        )
        self.assertEqual(
            logic.defense_from_ed(
                demonhead,
                15,
                ethereal=True,
            ),
            266,
        )

    def test_diadem_has_no_strength_requirement(self):
        diadem = next(
            row for row in logic.load_bases() if row["code"] == "ci3"
        )
        self.assertEqual(diadem["required_strength"], 0)
        self.assertEqual(diadem["required_strength_ethereal"], 0)

    def test_out_of_range_defense_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "超出可能值"):
            logic.validate_defense_input(300, 320, "无形", ("usk",))
        with self.assertRaisesRegex(ValueError, "低值不能大于高值"):
            logic.validate_defense_input(200, 150, "无形")


if __name__ == "__main__":
    unittest.main()
