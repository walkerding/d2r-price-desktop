# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

import base_info


class BaseInfoTests(unittest.TestCase):
    def test_armor_fields_are_normalized_instead_of_treated_as_variables(self):
        extraction = base_info.extract_base_info(
            "灰幕寿衣",
            (
                "灰幕寿衣",
                "防御：500",
                "耐久度：20/20",
                "+15% 增强防御",
                "+15% 增强耐久",
                "镶孔 (4)",
                "需要等级：65",
            ),
            base_line=0,
        )
        values = extraction.normalized
        self.assertEqual(values["form"], "有形")
        self.assertEqual(values["defense"], "500")
        self.assertEqual(values["enhanced_defense"], "15")
        self.assertEqual(values["durability"], "20/20")
        self.assertEqual(values["enhanced_durability"], "15")
        self.assertEqual(values["sockets"], "4")
        self.assertNotIn("需要等级：65", extraction.unmatched_lines)

    def test_all_query_fields_remain_visible_when_some_are_missing(self):
        extraction = base_info.extract_base_info(
            "灰幕寿衣",
            (
                "灰幕寿衣",
                "防御：450",
            ),
            base_line=0,
        )
        by_key = {
            field.key: field
            for field in extraction.fields
        }
        self.assertEqual(by_key["form"].value, "有形")
        self.assertEqual(by_key["defense"].value, "450")
        self.assertEqual(by_key["enhanced_defense"].value, "")
        self.assertEqual(by_key["enhanced_durability"].value, "")
        self.assertEqual(by_key["sockets"].value, "")
        self.assertEqual(by_key["task_sockets"].value, "4")
        self.assertEqual(by_key["task_sockets"].status, "按底材计算")
        self.assertEqual(by_key["enhanced_defense"].status, "未找到")

    def test_ethereal_form_and_weapon_fields(self):
        extraction = base_info.extract_base_info(
            "狂战斧",
            (
                "狂战斧",
                "无形",
                "双手伤害：30-70",
                "耐久度：40/40",
                "+15% 增强伤害",
                "+10% 增强耐久",
                "6孔",
            ),
            base_line=0,
        )
        values = extraction.normalized
        self.assertEqual(values["form"], "无形")
        self.assertEqual(values["damage"], "30-70")
        self.assertEqual(values["enhanced_damage"], "15")
        self.assertEqual(values["enhanced_durability"], "10")
        self.assertEqual(values["sockets"], "6")

    def test_amazon_bow_uses_existing_base_skill_definition(self):
        extraction = base_info.extract_base_info(
            "女族长弓",
            (
                "女族长弓",
                "+3 弓和十字弓技能（仅限亚马逊）",
                "+15% 增强伤害",
                "+10% 增强耐久",
                "4孔",
            ),
            base_line=0,
        )
        values = extraction.normalized
        skill_key = "base_skill:staff_skill:amazon_bow:bow_staff"
        self.assertEqual(values[skill_key], "+3")
        self.assertEqual(values["enhanced_damage"], "15")
        self.assertEqual(values["enhanced_durability"], "10")

    def test_dagger_staff_and_class_helmet_base_skills_are_discovered(self):
        cases = (
            (
                "传说匕刺",
                "+3 深渊",
                "深渊",
            ),
            (
                "战斗法杖",
                "+3 暴风雪",
                "暴风雪",
            ),
            (
                "颚骨帽",
                "+3 战斗命令",
                "战斗命令 BO",
            ),
            (
                "狼头",
                "+3 龙卷风",
                "龙卷风",
            ),
        )
        for base, skill_line, expected_label in cases:
            extraction = base_info.extract_base_info(
                base,
                (base, skill_line),
                base_line=0,
            )
            skills = [
                field
                for field in extraction.fields
                if field.label.startswith("底材技能 · ")
            ]
            matching = [
                field
                for field in skills
                if expected_label in field.label
            ]
            self.assertTrue(matching, (base, skill_line, skills))
            self.assertEqual(matching[0].value, "+3")

    def test_barbarian_white_helm_shows_all_three_staffmods(self):
        extraction = base_info.extract_base_info(
            "颚骨帽",
            (
                "物",
                "颚骨帽|普",
                "防御:14",
                "耐久度(DUR): 21 / 25",
                "+1 至战斗指挥(仅限野蛮人)",
                "+3 至战斗号令(仅限野蛮人)",
                "+2 至增强速度",
                "镶孔(3)",
            ),
            base_line=1,
        )
        skills = {
            field.label.split(" · ", 1)[-1]: field.value
            for field in extraction.fields
            if field.label.startswith("底材技能 · ")
        }
        self.assertEqual(skills["战斗指挥 BC"], "+1")
        self.assertEqual(skills["战斗命令 BO"], "+3")
        self.assertEqual(skills["增强速度"], "+2")
        self.assertEqual(extraction.normalized["durability"], "21/25")

    def test_maximum_durability_is_enhanced_durability(self):
        extraction = base_info.extract_base_info(
            "深海巨妖之壳",
            (
                "精良深海巨妖之壳",
                "防御:903",
                "耐久度:28/28",
                "需要力量:164",
                "需要等级:61",
                "+15%强化防御",
                "+14%最大耐久度",
                "无形的(无法修复),镶孔(4)",
            ),
            base_line=0,
        )
        values = extraction.normalized
        self.assertEqual(values["form"], "无形")
        self.assertEqual(values["defense"], "903")
        self.assertEqual(values["enhanced_defense"], "15")
        self.assertEqual(values["durability"], "28/28")
        self.assertEqual(values["enhanced_durability"], "14")
        self.assertEqual(values["sockets"], "4")
        self.assertNotIn("+14%最大耐久度", extraction.unmatched_lines)

    def test_traditional_weapon_damage_and_socket_wording(self):
        extraction = base_info.extract_base_info(
            "雷锤",
            (
                "雷霆重鎚|精【★極品底材★】",
                "雙手傷害:49-270點",
                "耐久度:31/31",
                "需要力量:243",
                "需要等級:65",
                "+50%對不死怪物的傷害(DTU)",
                "【ETH】無形(無法修復),鑲孔(5)",
            ),
            base_line=0,
        )
        values = extraction.normalized
        self.assertEqual(values["damage"], "49-270")
        self.assertEqual(values["durability"], "31/31")
        self.assertEqual(values["form"], "无形")
        self.assertEqual(values["sockets"], "5")
        self.assertIn(
            "+50%對不死怪物的傷害(DTU)",
            extraction.fixed_lines,
        )

    def test_weapon_attack_rating_and_paladin_all_resistance(self):
        weapon = base_info.extract_base_info(
            "狂战斧",
            (
                "狂战斧",
                "双手伤害:30-70",
                "+15% 增强伤害",
                "+3 攻击准确率",
                "6孔",
            ),
            base_line=0,
        )
        self.assertEqual(weapon.normalized["attack_rating"], "3")

        shield = base_info.extract_base_info(
            "神圣小盾",
            (
                "神圣小盾",
                "防御:150",
                "+45 所有抗性",
                "4孔",
            ),
            base_line=0,
        )
        self.assertEqual(shield.normalized["all_resistance"], "45")


if __name__ == "__main__":
    unittest.main()
