# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import blue_accessory_query
import blue_armor_query
import blue_helmet_query
import blue_weapon_query
import core
import crafted_query
import yellow_accessory_query


class RealmRoutingTests(unittest.TestCase):
    def test_live_queries_honor_selected_season(self):
        captured = []

        class RecordingChannel:
            def __init__(self, _fetcher):
                pass

            def query(self, request):
                captured.append(request)
                return SimpleNamespace(
                    warning="",
                    listings=[
                        SimpleNamespace(
                            shop_number=f"realm-{len(captured)}",
                            title="测试挂单",
                            price_cny="1",
                            url="",
                        ),
                    ],
                    has_more=False,
                    request_url="",
                    total_count=1,
                )

        settings = {
            "season": "新赛季",
            "mode": "普通",
            "version": "术士君临",
        }
        calls = (
            (
                blue_accessory_query.fetch_pool,
                blue_accessory_query.BlueAccessoryQuerySettings(
                    slot="amulet",
                    source="live",
                    **settings,
                ),
            ),
            (
                blue_armor_query.fetch_pool,
                blue_armor_query.BlueArmorQuerySettings(
                    family="body",
                    source="live",
                    **settings,
                ),
            ),
            (
                blue_helmet_query.fetch_pool,
                blue_helmet_query.BlueHelmetQuerySettings(
                    family="circlet",
                    source="live",
                    **settings,
                ),
            ),
            (
                blue_weapon_query.fetch_pool,
                blue_weapon_query.BlueWeaponQuerySettings(
                    category="剑",
                    source="live",
                    **settings,
                ),
            ),
            (
                yellow_accessory_query.fetch_pool,
                yellow_accessory_query.YellowAccessorySettings(
                    slot="ring",
                    source="live",
                    **settings,
                ),
            ),
            (
                crafted_query.fetch_pool,
                crafted_query.CraftedSettings(
                    slot="ring",
                    source="live",
                    **settings,
                ),
            ),
        )

        with patch.object(
            core,
            "Dd373Channel",
            RecordingChannel,
        ):
            for fetch_pool, query_settings in calls:
                fetch_pool(query_settings)

        self.assertTrue(captured)
        for request in captured:
            self.assertEqual(request.realm.season, "新赛季")
            self.assertEqual(request.realm.mode, "普通")
            self.assertEqual(request.realm.version, "术士君临")


if __name__ == "__main__":
    unittest.main()
