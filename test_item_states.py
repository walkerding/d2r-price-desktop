# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

import item_states
import item_variables


class ItemStateTests(unittest.TestCase):
    def test_unique_item_without_socket_affix_can_be_drilled_once(self):
        lines = (
            "安达莉尔的面貌",
            "恶魔面甲",
            "防御:339",
            "镶孔 (1)",
            "完美黄宝石",
        )
        state = item_states.extract_item_state(
            "andariels-visage",
            "安达莉尔的面貌",
            "暗金",
            "恶魔面甲",
            lines,
            base_line=1,
        )
        values = {
            field.key: field
            for field in state.fields
        }
        self.assertEqual(values["drilled"].value, "已打孔")
        self.assertEqual(values["inlaid"].value, "已镶嵌")
        self.assertIn("完美黄宝石", values["inlay_contents"].value)

    def test_extra_socket_limit_and_non_socketable_slots(self):
        helmet = item_states.extract_item_state(
            "andariels-visage",
            "安达莉尔的面貌",
            "暗金",
            "恶魔面甲",
            ("安达莉尔的面貌", "恶魔面甲", "镶孔 (2)"),
            base_line=1,
        )
        helmet_values = {
            field.key: field.value for field in helmet.fields
        }
        self.assertIn("最多 1 孔", helmet_values["drilled"])

        ring = item_states.extract_item_state(
            "bul-kathos-wedding-band",
            "布尔凯索的婚戒",
            "暗金",
            "戒指",
            ("布尔凯索的婚戒", "戒指"),
            base_line=1,
        )
        ring_values = {
            field.key: field.value for field in ring.fields
        }
        self.assertEqual(ring_values["drilled"], "不可打孔")

    def test_existing_socket_affix_is_not_counted_as_player_drilled_socket(self):
        lines = (
            "黑色黑帝斯",
            "混沌护甲",
            "防御:500",
            "镶孔 (3)",
        )
        variables = item_variables.extract_variables(
            "black-hades",
            "黑色黑帝斯",
            "暗金",
            lines,
            start_line=2,
        )
        state = item_states.extract_item_state(
            "black-hades",
            "黑色黑帝斯",
            "暗金",
            "混沌护甲",
            lines,
            base_line=1,
            variables=variables,
        )
        self.assertFalse(any(
            field.key == "drilled"
            for field in state.fields
        ))

    def test_set_item_socket_status_uses_slot_rules(self):
        helmet = item_states.extract_item_state(
            "tal_rasha_helm",
            "塔拉夏头盔",
            "套装",
            "死者面甲",
            ("塔拉夏头盔", "死者面甲"),
            base_line=1,
        )
        self.assertEqual(helmet.fields[0].key, "drilled")
        self.assertEqual(helmet.fields[0].value, "未打孔")

        gloves = item_states.extract_item_state(
            "trang_gloves",
            "塔格奥手套",
            "套装",
            "铁皮手套",
            ("塔格奥手套", "铁皮手套"),
            base_line=1,
        )
        self.assertEqual(gloves.fields[0].value, "不可打孔")


if __name__ == "__main__":
    unittest.main()
