# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

import barbarian_helm_query
import blue_armor_query
import blue_helmet_query
import blue_weapon_query
import body_armor_query
import character_body_armor_query
import class_offhand_query
import claw_query
import currency_query
import dagger_query
import druid_helm_query
import helmet_base_logic
import item_identity
import ocr_query_apply
import offhand_shield_query
import polearm_query
import selected_weapon_query
import small_scepter_query
import wand_query
import yellow_accessory_query


class OCRQueryApplyTests(unittest.TestCase):
    def test_jewel_quality_routing_is_explicit_and_large_charms_are_dark_only(self):
        self.assertEqual(
            ocr_query_apply.magic_route(
                "珠宝",
                "蓝色珠宝",
            ).mode,
            "blue_jewel",
        )
        self.assertEqual(
            ocr_query_apply.magic_route(
                "珠宝",
                "黄色珠宝",
            ).mode,
            "rare_jewel",
        )
        self.assertIsNone(
            ocr_query_apply.magic_route(
                "珠宝",
                "蓝色/黄色珠宝",
            )
        )
        self.assertIsNone(
            ocr_query_apply.magic_route(
                "大型护身符",
                "黄色护身符",
            )
        )

    def test_every_white_base_page_target_has_a_concrete_route(self):
        groups = (
            helmet_base_logic.load_bases(),
            barbarian_helm_query.BASES,
            druid_helm_query.BASES,
            body_armor_query.BASES,
            character_body_armor_query.BASES,
            (offhand_shield_query.MONARCH_BASE,),
            offhand_shield_query.ELITE_PALADIN_BASES,
            class_offhand_query.FAMILIES["warlock_book"]["bases"],
            class_offhand_query.FAMILIES["necro_head"]["bases"],
            __import__("bow_query").ELITE_BASES,
            polearm_query.BASES,
            tuple(selected_weapon_query.BASE_BY_CODE.values()),
            wand_query.BASES,
            __import__("scepter_query").BASES,
            small_scepter_query.BASES,
            dagger_query.BASES,
            claw_query.BASES,
        )
        for bases in groups:
            for base in bases:
                route = ocr_query_apply.white_base_route(
                    base["name"],
                    form="有形",
                )
                self.assertIsNotNone(route, base)
                self.assertEqual(route.base_code, base["code"], base)

    def test_every_runeword_identity_routes_to_its_slot_page(self):
        expected_groups = {
            "shield": "shield_runeword",
            "helmet": "helmet_runeword",
            "body_armor": "body_runeword",
            "weapon": "weapon_runeword",
        }
        for entity in item_identity.RUNEWORDS:
            route = ocr_query_apply.runeword_route(entity.key)
            self.assertIsNotNone(route, entity)
            parts = entity.key.split(":", 2)
            self.assertEqual(route.mode, expected_groups[parts[1]])
            self.assertEqual(route.runeword_key, parts[2])

    def test_blue_and_yellow_page_bases_route_to_the_same_base_code(self):
        for family in ("body", "shield"):
            for base in blue_armor_query.base_options(family):
                route = ocr_query_apply.magic_route(
                    base["name"],
                    "蓝装",
                )
                self.assertEqual(route.mode, "blue_armor", base)
                self.assertIn(
                    route.base_code,
                    {"", base["code"]},
                    base,
                )
        for family in ("circlet", "general", "barbarian", "druid"):
            for base in blue_helmet_query.base_options(family):
                route = ocr_query_apply.magic_route(
                    base["name"],
                    "蓝装",
                )
                self.assertEqual(route.mode, "blue_helmet", base)
                self.assertEqual(route.base_code, base["code"], base)
        for category in blue_weapon_query.CATEGORY_ORDER:
            for base in blue_weapon_query.base_options(category):
                route = ocr_query_apply.magic_route(
                    base["name"],
                    "蓝装",
                )
                self.assertEqual(route.mode, "blue_weapon", base)
                self.assertEqual(route.base_code, base["code"], base)
        for slot, values in yellow_accessory_query.BASE_OPTIONS.items():
            for base in values:
                route = ocr_query_apply.magic_route(
                    base["name"],
                    "黄装",
                )
                self.assertEqual(route.mode, "yellow_accessory", base)
                self.assertIn(
                    route.base_code,
                    {"", base["code"]},
                    base,
                )

    def test_currency_labels_route_to_existing_currency_items(self):
        for item in currency_query.ITEMS:
            route = ocr_query_apply.currency_route([
                f"{item['card']} {item['label']}",
            ])
            self.assertIsNotNone(route, item)
            self.assertEqual(route.currency_key, item["key"], item)


if __name__ == "__main__":
    unittest.main()
