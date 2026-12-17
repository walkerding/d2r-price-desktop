# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

import item_identity


class ItemIdentityTests(unittest.TestCase):
    def test_unique_item_uses_base_then_name_above_it(self):
        result = item_identity.identify_lines([
            "奥马斯之袍",
            "灰幕寿衣",
            "防御：550",
            "+3 暴风雪（仅限法师）",
        ])
        self.assertEqual(result.subject, "装备")
        self.assertEqual(result.category, "暗金")
        self.assertEqual(result.base_name, "灰幕寿衣")
        self.assertEqual(result.candidates[0].name, "奥玛斯之袍")
        self.assertFalse(result.unresolved)

    def test_unique_with_base_only_in_unique_catalog(self):
        result = item_identity.identify_lines([
            "地狱禁卫的意志",
            "死者面甲",
            "防御：500",
        ])
        self.assertEqual(result.category, "暗金")
        self.assertEqual(result.base_name, "死者面甲")
        self.assertEqual(result.candidates[0].name, "地狱禁卫的意志")

    def test_white_base_is_identified_from_first_line(self):
        result = item_identity.identify_lines([
            "灰幕寿衣",
            "防御：500",
            "需要力量：77",
        ])
        self.assertEqual(result.category, "白装底材")
        self.assertEqual(result.base_name, "灰幕寿衣")
        self.assertFalse(result.unresolved)

    def test_runeword_name_is_matched_above_base(self):
        result = item_identity.identify_lines([
            "精神",
            "统治者大盾",
            "4孔",
        ])
        self.assertEqual(result.category, "符文之语")
        self.assertEqual(result.base_name, "统治者大盾")
        self.assertEqual(result.candidates[0].name, "精神")

    def test_charm_jewel_and_currency_are_classified_as_items(self):
        charm = item_identity.identify_lines([
            "小型护身符",
            "7% 更佳机会取得魔法物品",
            "5 全抗",
        ])
        self.assertEqual(
            (charm.subject, charm.category),
            ("道具", "护身符"),
        )

        jewel = item_identity.identify_lines([
            "珠宝",
            "15% 提高攻击速度",
        ])
        self.assertEqual(
            (jewel.subject, jewel.category),
            ("道具", "珠宝"),
        )

        currency = item_identity.identify_lines(["33号符文"])
        self.assertEqual(
            (currency.subject, currency.category),
            ("道具", "通货"),
        )

    def test_jewel_title_color_distinguishes_blue_and_yellow(self):
        blue = item_identity.identify_lines(
            ["红宝石之珠宝", "珠宝", "+15% 提高攻击速度"],
            colors=["blue", "neutral", "blue"],
        )
        self.assertEqual(blue.quality, "蓝色珠宝")
        self.assertFalse(blue.unresolved)

        yellow = item_identity.identify_lines(
            ["血色珠宝", "珠宝", "+15% 提高攻击速度"],
            colors=["yellow", "neutral", "blue"],
        )
        self.assertEqual(yellow.quality, "黄色珠宝")
        self.assertFalse(yellow.unresolved)

    def test_named_blue_or_rare_item_does_not_become_white(self):
        result = item_identity.identify_lines([
            "珠宝匠之稳定的权冠",
            "权冠",
            "+20% 快速施法",
            "3孔",
        ])
        self.assertEqual(result.subject, "装备")
        self.assertEqual(result.category, "蓝装/黄装候选")
        self.assertTrue(result.unresolved)

    def test_title_color_resolves_blue_yellow_and_crafted_quality(self):
        blue = item_identity.identify_lines(
            ["珠宝匠之稳定的权冠", "权冠", "+20% 快速施法"],
            colors=["blue", "neutral", "neutral"],
        )
        self.assertEqual(blue.category, "蓝装")
        self.assertFalse(blue.unresolved)

        yellow = item_identity.identify_lines(
            ["痛苦之环", "戒指", "+10% 快速施法"],
            colors=["yellow", "neutral", "neutral"],
        )
        self.assertEqual(yellow.category, "黄装")
        self.assertFalse(yellow.unresolved)

        crafted = item_identity.identify_lines(
            ["血术之戒", "戒指", "+10% 快速施法"],
            colors=["orange", "neutral", "neutral"],
        )
        self.assertEqual(crafted.category, "手工装")
        self.assertFalse(crafted.unresolved)

    def test_explicit_title_color_wins_for_one_two_and_three_affixes(self):
        cases = (
            ("blue", "蓝装", ["+10% 快速施法"]),
            (
                "yellow",
                "黄装",
                ["+10% 快速施法", "+20 生命", "+30 火焰抗性"],
            ),
            (
                "orange",
                "手工装",
                ["+10% 快速施法", "+20 生命", "+30 火焰抗性"],
            ),
        )
        for color, expected, affixes in cases:
            lines = ["测试之环", "戒指", *affixes]
            result = item_identity.identify_lines(
                lines,
                colors=[color, *("neutral" for _line in lines[1:])],
            )
            self.assertEqual(result.category, expected)
            self.assertFalse(result.unresolved)

    def test_multilingual_and_decorated_aliases_remain_matchable(self):
        variants = (
            "安达莉尔的面貌",
            "安头",
            "安達利爾的面貌",
            "Andariel's Visage",
            "超低出安头",
            "安头 低价出",
            "【超低出】安头【秒发】",
        )
        for variant in variants:
            result = item_identity.identify_lines([
                variant,
                "恶魔面甲",
            ])
            self.assertEqual(result.category, "暗金", variant)
            self.assertEqual(result.base_name, "恶魔面甲")
            self.assertEqual(
                result.candidates[0].name,
                "安达莉尔的面貌",
            )

    def test_charm_family_aliases_use_shared_canonical_groups(self):
        variants = {
            "护身符": "护身符",
            "小型神符": "小型护身符",
            "小護身符": "小型护身符",
            "Small Charm (SC)": "小型护身符",
            "大型神符": "大型护身符",
            "中型神符": "大型护身符",
            "巨型神符": "超大护身符",
            "超大型护身符": "超大护身符",
            "超大護身符": "超大护身符",
            "特大护身符": "超大护身符",
            "Grand Charm": "超大护身符",
        }
        for shown, canonical in variants.items():
            result = item_identity.identify_lines([
                shown,
                "7% 更佳机会取得魔法物品",
            ])
            self.assertEqual(
                (result.subject, result.category),
                ("道具", "护身符"),
                shown,
            )
            self.assertEqual(result.base_name, canonical, shown)

    def test_blue_grand_charm_quality_comes_from_title_color(self):
        result = item_identity.identify_lines(
            [
                "术法之大型护符",
                "超大护身符",
                "+1 火焰系技能（法师）",
                "+45 生命",
            ],
            colors=["blue", "neutral", "blue", "blue"],
        )
        self.assertEqual(result.subject, "道具")
        self.assertEqual(result.category, "护身符")
        self.assertEqual(result.quality, "蓝色护身符")
        self.assertEqual(result.base_name, "超大护身符")
        self.assertFalse(result.unresolved)

    def test_explicit_charm_base_line_beats_embedded_title_anchor(self):
        result = item_identity.identify_lines(
            [
                "术法之超大护身符",
                "超大护身符",
                "+1 火系技能（限法师）",
                "+22 生命",
            ],
            colors=["blue", "neutral", "blue", "blue"],
        )
        self.assertEqual(result.category, "护身符")
        self.assertEqual(result.quality, "蓝色护身符")
        self.assertEqual(result.base_name, "超大护身符")
        self.assertEqual(result.base_line, 1)
        self.assertFalse(result.unresolved)

    def test_alternate_base_translations_and_colored_layout(self):
        javelin = item_identity.identify_lines([
            "女杰标枪",
            "标枪",
            "+3 标枪和长矛技能",
        ])
        self.assertEqual(javelin.base_name, "女族长标枪")
        self.assertEqual(
            javelin.category,
            "蓝装",
        )

        boots = item_identity.identify_lines([
            "腐行之轻铠靴",
            "轻铠靴",
            "防御：40",
        ])
        self.assertEqual(boots.base_name, "轻板甲靴")
        self.assertEqual(
            boots.category,
            "蓝装",
        )

        necro_head = item_identity.identify_lines([
            "施法者之僵尸头颅",
            "僵尸头颅",
            "+3 骨矛",
        ])
        self.assertEqual(necro_head.base_name, "邪身头骨")
        self.assertEqual(
            necro_head.category,
            "蓝装",
        )

    def test_starred_amulet_line_is_a_canonical_anchor(self):
        result = item_identity.identify_lines(
            [
                "风暴之珠",
                "项链★",
                "+3 召唤技能（仅限德鲁伊）",
                "伤害降低 18%",
            ],
            colors=["yellow", "neutral", "blue", "blue"],
        )
        self.assertEqual(result.subject, "装备")
        self.assertEqual(result.base_name, "项链")
        self.assertEqual(result.base_line, 1)
        self.assertEqual(result.category, "黄装")
        self.assertFalse(result.unresolved)

    def test_short_colored_ui_fragment_does_not_make_white_base_yellow(self):
        result = item_identity.identify_lines(
            [
                "物",
                "颚骨帽|普",
                "防御:14",
                "耐久度(DUR): 21 / 25",
                "(仅限野蛮人)",
                "需要力量: 25",
                "需要等级: 30",
                "+1 至战斗指挥(仅限野蛮人)",
                "+3 至战斗号令(仅限野蛮人)",
                "+2 至增强速度",
                "镶孔(3)",
            ],
            colors=[
                "yellow",
                "neutral",
                "blue",
                "orange",
                "red",
                "orange",
                "orange",
                "blue",
                "blue",
                "blue",
                "blue",
            ],
        )
        self.assertEqual(result.category, "白装底材")
        self.assertEqual(result.base_name, "颚骨帽")
        self.assertFalse(result.unresolved)

    def test_runeword_requires_a_compatible_base(self):
        result = item_identity.identify_lines(
            ["精神", "链甲手套"],
            colors=["blue", "yellow"],
        )
        self.assertEqual(result.category, "蓝装")
        self.assertEqual(result.base_name, "链甲手套")
        self.assertEqual(result.candidates, ())

    def test_equipment_base_prevents_annotation_currency_override(self):
        result = item_identity.identify_lines(
            [
                "骨髓行走",
                "[2支配估髅/200ED/20STR]",
                "骸骨靴[精]",
                "防御：198",
            ],
            colors=["yellow", "red", "yellow", "blue"],
        )
        self.assertEqual(result.subject, "装备")
        self.assertEqual(result.category, "暗金")
        self.assertEqual(result.base_name, "白骨链靴")
        self.assertEqual(result.candidates[0].name, "骨髓行走")

    def test_upgraded_unique_base_still_matches_unique_name(self):
        result = item_identity.identify_lines([
            "黄金裹腰",
            "巨战腰带",
            "防御：80",
        ])
        self.assertEqual(result.category, "暗金")
        self.assertEqual(result.base_name, "战争腰带")
        self.assertEqual(result.candidates[0].name, "黄金裹腰")
        self.assertIn(
            "巨战腰带",
            result.evidence[0],
        )
        self.assertFalse(result.unresolved)

    def test_chance_guards_common_alias_matches(self):
        result = item_identity.identify_lines([
            "运气手",
            "链甲手套",
            "防御：30",
        ])
        self.assertEqual(result.category, "暗金")
        self.assertEqual(result.base_name, "链甲手套")
        self.assertEqual(result.candidates[0].name, "运气守护")

    def test_d2core_base_index_contains_full_multilingual_catalog(self):
        self.assertGreaterEqual(len(item_identity.BASES), 690)
        expected_aliases = {
            "女族长标枪": ("女傑標槍", "Matriarchal Javelin"),
            "轻板甲靴": ("輕鎧靴", "Light Plated Boots"),
            "邪身头骨": ("殭屍頭顱", "Zombie Head"),
        }
        by_name = {
            base.name: base
            for base in item_identity.BASES
        }
        for name, aliases in expected_aliases.items():
            self.assertIn(name, by_name)
            for alias in aliases:
                self.assertIn(alias, by_name[name].aliases)


if __name__ == "__main__":
    unittest.main()
