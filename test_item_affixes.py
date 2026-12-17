# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

import item_affixes


class ItemAffixTests(unittest.TestCase):
    def test_blue_and_yellow_jewels_use_their_own_affix_catalogs(self):
        blue = {
            row.key
            for row in item_affixes._stat_definitions(
                "蓝色珠宝",
                "jewel",
                None,
            )
        }
        yellow = {
            row.key
            for row in item_affixes._stat_definitions(
                "黄色珠宝",
                "jewel",
                None,
            )
        }
        self.assertIn("ias", blue)
        self.assertIn("enhanced_damage", blue)
        self.assertNotIn("stamina", blue)
        self.assertNotIn("thorns", blue)
        self.assertIn("stamina", yellow)
        self.assertIn("thorns", yellow)
        self.assertGreater(len(yellow), len(blue))

    def test_blue_ring_affixes_use_ring_ranges(self):
        lines = (
            "痛苦之环",
            "戒指",
            "+10% 快速施法",
            "+15 所有抗性",
            "需要等级：29",
            "耐久度：20/20",
        )
        extraction = item_affixes.extract_affixes(
            "戒指",
            lines,
            quality="蓝装",
            base_line=1,
        )
        values = {
            match.definition.key: match.value
            for match in extraction.matches
        }
        self.assertEqual(values["fcr"], 10)
        self.assertEqual(values["all_resistance"], 15)
        self.assertNotIn("需要等级：29", extraction.unmatched_lines)
        self.assertNotIn("耐久度：20/20", extraction.unmatched_lines)

    def test_longer_affix_aliases_do_not_become_life_or_generic_resistance(self):
        extraction = item_affixes.extract_affixes(
            "戒指",
            (
                "血戒",
                "戒指",
                "+6% 生命偷取",
                "+8% 法力偷取",
                "+20 火焰抗性",
            ),
            quality="黄装",
            base_line=1,
        )
        keys = {
            match.definition.key
            for match in extraction.matches
        }
        self.assertIn("life_steal", keys)
        self.assertIn("mana_steal", keys)
        self.assertIn("fire_resistance", keys)
        self.assertNotIn("life", keys)

    def test_one_affix_definition_is_counted_once_for_bilingual_aliases(self):
        extraction = item_affixes.extract_affixes(
            "三重冠",
            (
                "珠宝匠之均衡的三重冠",
                "三重冠[扩]",
                "+29 敏捷 (Dexterity)",
                "+120 法力 (Mana)",
            ),
            quality="黄装",
            base_line=1,
        )
        keys = [
            match.definition.key
            for match in extraction.matches
        ]
        self.assertEqual(keys.count("dexterity"), 1)
        self.assertEqual(keys.count("mana"), 1)

    def test_ui_instruction_lines_are_ignored_as_invalid_information(self):
        extraction = item_affixes.extract_affixes(
            "三重冠",
            (
                "珠宝匠之稳定的三重冠",
                "三重冠[扩]",
                "4% 生命于击中时偷取 (LL)",
                "凹槽 (3)",
                "Shift+左键点击即可装备",
                "按住 SHIFT 进行对比",
            ),
            quality="蓝装",
            base_line=1,
        )
        values = {
            match.definition.key: match.value
            for match in extraction.matches
        }
        self.assertEqual(values["life_steal"], 4)
        self.assertEqual(values["sockets"], 3)
        self.assertNotIn("life", values)
        self.assertNotIn(
            "Shift+左键点击即可装备",
            extraction.unmatched_lines,
        )
        self.assertNotIn(
            "按住 SHIFT 进行对比",
            extraction.unmatched_lines,
        )

    def test_mod_wording_and_damage_range_are_tolerated(self):
        extraction = item_affixes.extract_affixes(
            "戒指",
            (
                "风暴之环",
                "戒指",
                "+10% 提高施法速度",
                "+1-100 闪电伤害",
                "+30 火焰抗性",
            ),
            quality="黄装",
            base_line=1,
        )
        values = {
            match.definition.key: (
                match.value_text,
                match.status,
            )
            for match in extraction.matches
        }
        self.assertEqual(values["fcr"], ("+10", "matched"))
        self.assertEqual(values["lightning_damage"], ("1–100", "matched"))
        self.assertEqual(values["fire_resistance"], ("+30", "matched"))

    def test_blue_helmet_socket_affix_and_base_defense_are_distinguished(self):
        extraction = item_affixes.extract_affixes(
            "权冠",
            (
                "珠宝匠之稳定的权冠",
                "权冠",
                "防御：100",
                "+20% 快速施法",
                "3孔",
            ),
            quality="蓝装",
            base_line=1,
        )
        values = {
            match.definition.key: match.value
            for match in extraction.matches
        }
        self.assertEqual(values["fcr"], 20)
        self.assertEqual(values["sockets"], 3)
        self.assertNotIn("defense", values)
        self.assertNotIn("防御：100", extraction.unmatched_lines)

    def test_amazon_weapon_staffmod_has_priority_over_generic_skill_tab(self):
        extraction = item_affixes.extract_affixes(
            "女杰标枪",
            (
                "女杰标枪",
                "标枪",
                "+3 标枪和长矛技能",
                "+20% 攻击速度",
            ),
            quality="蓝装",
            base_line=0,
        )
        matched = {
            match.definition.label: match.value
            for match in extraction.matches
        }
        self.assertEqual(matched["亚马逊标枪技能"], 3)
        self.assertEqual(matched["攻击速度"], 20)
        self.assertFalse(any(
            match.definition.key.startswith("skill_tab:")
            for match in extraction.matches
        ))

    def test_blue_jewel_uses_jewel_ranges(self):
        extraction = item_affixes.extract_affixes(
            "珠宝",
            (
                "珠宝",
                "+40% 增强伤害",
                "+15% 攻击速度",
                "+2 击杀回蓝",
            ),
            quality="蓝装",
            base_line=0,
        )
        values = {
            match.definition.key: match.value
            for match in extraction.matches
        }
        self.assertEqual(values["enhanced_damage"], 40)
        self.assertEqual(values["ias"], 15)
        self.assertEqual(values["mana_after_kill"], 2)

    def test_blue_grand_charm_matches_skill_tab_and_suffix(self):
        extraction = item_affixes.extract_affixes(
            "超大护身符",
            (
                "术法之大型护符",
                "超大护身符",
                "+1 火焰系技能（法师）",
                "+45 生命",
                "需要等级：91",
            ),
            quality="蓝色护身符",
            base_line=1,
        )
        values = {
            match.definition.key: match.value
            for match in extraction.matches
        }
        self.assertEqual(values["skill_tab:sorceress_fire"], 1)
        self.assertEqual(values["life"], 45)

    def test_grand_charm_skill_scope_can_appear_before_the_skill_name(self):
        extraction = item_affixes.extract_affixes(
            "超大护身符",
            (
                "术法之大型护符",
                "超大护身符",
                "+1 法师火焰系技能",
            ),
            quality="蓝色护身符",
            base_line=1,
        )
        self.assertEqual(
            extraction.matches[0].definition.key,
            "skill_tab:sorceress_fire",
        )

    def test_grand_charm_limited_sorceress_fire_and_life(self):
        extraction = item_affixes.extract_affixes(
            "超大护身符",
            (
                "术法之超大护身符",
                "超大护身符",
                "+1 火系技能（限法师）",
                "+22 生命",
            ),
            quality="蓝色护身符",
            base_line=1,
        )
        values = {
            match.definition.key: match.value
            for match in extraction.matches
        }
        self.assertEqual(values["skill_tab:sorceress_fire"], 1)
        self.assertEqual(values["life"], 22)

    def test_grand_charm_wizard_fire_spell_wording(self):
        extraction = item_affixes.extract_affixes(
            "超大护身符",
            (
                "续命之燃烧",
                "特咒符 GC",
                "放在物品栏里以享受加成",
                "需要等级：42",
                "+1 火系法术（仅限巫师）",
                "◆+22 生命(Life)",
            ),
            quality="蓝色护身符",
            base_line=1,
        )
        values = {
            match.definition.key: match.value
            for match in extraction.matches
        }
        self.assertEqual(values["skill_tab:sorceress_fire"], 1)
        self.assertEqual(values["life"], 22)

    def test_staff_wand_and_offhand_staffmods(self):
        staff = item_affixes.extract_affixes(
            "战斗法杖",
            ("战斗法杖", "法杖", "+3 暴风雪", "+20% 快速施法"),
            quality="蓝装",
            base_line=0,
        )
        self.assertIn(
            3,
            [
                match.value for match in staff.matches
                if match.definition.label == "暴风雪"
            ],
        )

        wand = item_affixes.extract_affixes(
            "紫杉魔杖",
            ("紫杉魔杖", "手杖", "+3 骨矛", "+3 骨魂"),
            quality="黄装",
            base_line=0,
        )
        self.assertEqual(
            {
                match.definition.label
                for match in wand.matches
                if match.definition.kind == "staff_skill"
            },
            {"骨矛", "骨魂"},
        )

        book = item_affixes.extract_affixes(
            "黑暗法典",
            ("黑暗法典", "术士法书", "+3 深渊", "+3 瘴气锁链"),
            quality="蓝装",
            base_line=0,
        )
        self.assertEqual(
            {
                match.definition.label
                for match in book.matches
                if match.definition.kind == "staff_skill"
            },
            {"深渊", "瘴气锁链"},
        )

    def test_warlock_dagger_recognizes_red_liquid_boil(self):
        extraction = item_affixes.extract_base_skills(
            "秘银刺",
            (
                "血契碎片",
                "秘银刺",
                "+3 至红液沸腾",
                "(仅限术士)",
            ),
            base_line=1,
        )
        self.assertIn(
            3,
            [
                match.value
                for match in extraction.matches
                if match.definition.label == "红液沸腾"
            ],
        )

    def test_crafted_amulet_matches_all_skills_and_keeps_note(self):
        extraction = item_affixes.extract_affixes(
            "项链",
            (
                "血术护符",
                "项链",
                "+2 所有技能",
                "+10% FCR",
            ),
            quality="手工装",
            base_line=1,
        )
        values = {
            match.definition.key: match.value
            for match in extraction.matches
        }
        self.assertEqual(values["all_skills"], 2)
        self.assertEqual(values["fcr"], 10)
        self.assertIn("亮金词缀范围", extraction.note)

    def test_class_restriction_disambiguates_generic_skill_tab_names(self):
        extraction = item_affixes.extract_affixes(
            "项链",
            (
                "风暴之珠",
                "项链★",
                "+3 召唤技能（仅限德鲁伊）",
                "伤害降低 18%",
            ),
            quality="蓝装/黄装候选",
            base_line=1,
        )
        matches = {
            match.definition.key: match
            for match in extraction.matches
        }
        self.assertEqual(
            matches["skill_tab:druid_summon"].value,
            3,
        )
        self.assertNotIn("skill_tab:necro_summon", matches)
        self.assertEqual(matches["damage_reduction"].value, 18)

    def test_gloves_belt_boots_and_shield_use_their_own_ranges(self):
        cases = (
            ("皮手套", "蓝装", "+20% 攻击速度", "ias", 20),
            ("重腰带", "黄装", "+30 生命", "life", 30),
            ("轻板甲靴", "黄装", "+30% 高速跑步", "frw", 30),
            ("统治者大盾", "蓝装", "+45 所有抗性", "all_resistance", 45),
        )
        for base, quality, line, key, value in cases:
            extraction = item_affixes.extract_affixes(
                base,
                (base, line),
                quality=quality,
                base_line=0,
            )
            values = {
                match.definition.key: match.value
                for match in extraction.matches
            }
            self.assertEqual(values[key], value)


if __name__ == "__main__":
    unittest.main()
