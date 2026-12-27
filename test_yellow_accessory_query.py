# -*- coding: utf-8 -*-
import os
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import yellow_accessory_query as query


def listing(title):
    return {"title": title, "price": "1", "url": "", "shop_number": title}


class YellowAccessoryTests(unittest.TestCase):
    def test_yellow_amulet_skills_are_grouped_by_profession(self):
        rows = query.affixes_for_category(
            "技能词条",
            "amulet",
        )
        sorceress = [
            row["label"] for row in rows
            if row.get("group") == "法师"
        ]
        self.assertEqual(
            sorceress,
            [
                "法师全职业技能",
                "火焰系技能（法师）",
                "闪电系技能（法师）",
                "冰冷系技能（法师）",
            ],
        )

    def test_dual_leech_uses_all_aliases_with_market_keyword_first(self):
        life_first = query.YellowAccessorySettings(
            slot="ring",
            conditions=(
                query.YellowAccessoryCondition("life_steal", 1, 8),
                query.YellowAccessoryCondition("mana_steal", 1, 8),
            ),
        )
        mana_first = query.YellowAccessorySettings(
            slot="ring",
            conditions=(
                query.YellowAccessoryCondition("mana_steal", 1, 8),
                query.YellowAccessoryCondition("life_steal", 1, 8),
            ),
        )

        self.assertEqual(
            query.search_terms(life_first),
            ("吸血", "生命偷取", "LL"),
        )
        self.assertEqual(
            query.search_terms(mana_first),
            ("吸蓝", "法力偷取", "LM"),
        )

    def test_non_leech_affix_uses_all_aliases(self):
        settings = query.YellowAccessorySettings(
            slot="ring",
            conditions=(query.YellowAccessoryCondition("fcr", 10, 10),),
        )

        terms = query.search_terms(settings)

        self.assertGreater(len(terms), 1)
        self.assertNotIn(None, terms)

    def test_fetch_pool_does_not_fall_back_to_full_category(self):
        settings = query.YellowAccessorySettings(
            slot="ring",
            conditions=(
                query.YellowAccessoryCondition("life_steal", 1, 8),
                query.YellowAccessoryCondition("mana_steal", 1, 8),
            ),
        )
        calls = []

        class RecordingChannel:
            def __init__(self, _fetcher):
                pass

            def query(self, request):
                calls.append(request)
                return SimpleNamespace(
                    warning="",
                    listings=[],
                    has_more=False,
                    request_url="",
                )

        with patch.object(query.core, "Dd373Channel", RecordingChannel):
            rows, errors, verification, _url = query.fetch_pool(settings)

        self.assertEqual(rows, [])
        self.assertEqual(errors, [])
        self.assertFalse(verification)
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(call.kind == "keyword" for call in calls))
        self.assertEqual(
            {call.keyword for call in calls},
            {"吸血", "生命偷取", "LL"},
        )
        self.assertNotIn(None, {call.keyword for call in calls})

    def test_batched_query_shows_initial_batch_then_completes_all_pages(self):
        settings = query.YellowAccessorySettings(
            slot="ring",
            conditions=(
                query.YellowAccessoryCondition("life_steal", 1, 8),
                query.YellowAccessoryCondition("mana_steal", 1, 8),
            ),
        )
        calls = []
        notices = []
        partial_results = []
        totals = {"吸血": 45, "生命偷取": 5, "LL": 22}

        class RecordingChannel:
            def __init__(self, _fetcher):
                pass

            def query(self, request):
                calls.append((request.keyword, request.page))
                total = totals[request.keyword]
                pages = (total + query.PAGE_SIZE - 1) // query.PAGE_SIZE
                item = SimpleNamespace(
                    shop_number=f"{request.keyword}-{request.page}",
                    title=f"{request.keyword} {request.page}",
                    price_cny="1",
                    url="",
                )
                return SimpleNamespace(
                    warning="",
                    listings=[item],
                    has_more=request.page < pages,
                    request_url="",
                    total_count=total,
                )

        with patch.object(query.core, "Dd373Channel", RecordingChannel):
            result = query.run_query_batched(
                settings,
                partial_callback=partial_results.append,
                notice_callback=notices.append,
                initial_pages=4,
            )

        self.assertEqual(
            notices,
            [{"initial_pages": 4, "total_pages": 6, "slot": "ring"}],
        )
        self.assertEqual(len(partial_results), 1)
        self.assertEqual(partial_results[0]["pool_size"], 4)
        self.assertEqual(
            partial_results[0]["fetch_batch"]["remaining_pages"],
            2,
        )
        self.assertFalse(partial_results[0]["fetch_batch"]["complete"])
        self.assertEqual(result["pool_size"], 6)
        self.assertTrue(result["fetch_batch"]["complete"])
        self.assertEqual(len(calls), 6)

    def test_ring_values_and_conditions(self):
        row = query.standardize_listing(
            listing("10施法71准确40生命10全抗7火抗"),
            "ring",
        )
        self.assertEqual(row["values"]["fcr"], 10)
        self.assertEqual(row["values"]["attack_rating"], 71)
        self.assertEqual(row["values"]["life"], 40)
        result = query.evaluate_rows(
            [listing("10施法71准确40生命10全抗")],
            query.YellowAccessorySettings(
                slot="ring",
                conditions=(
                    query.YellowAccessoryCondition("fcr", 10, 10),
                    query.YellowAccessoryCondition("life", 35, 40),
                    query.YellowAccessoryCondition("all_resistance", 10, 15),
                ),
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)

    def test_amulet_skill_and_fcr(self):
        row = query.standardize_listing(
            listing("2术士技能 10FCR 17全抗 72法力"),
            "amulet",
        )
        self.assertEqual(row["classes"]["warlock"], 2)
        self.assertEqual(
            query.affix_definition("warlock_chaos", "amulet")["maximum"],
            2,
        )
        self.assertEqual(row["values"]["fcr"], 10)
        self.assertEqual(row["values"]["all_resistance"], 17)

    def test_generated_structure(self):
        rows = [listing(f"10施法{n}法力戒指") for n in range(31,91)]
        result = query.evaluate_rows(rows, query.YellowAccessorySettings(slot="ring", source="sample"))
        self.assertEqual(result["standardization"]["structured"], len(rows))

    @unittest.skipUnless(os.environ.get("D2R_LEGACY_TESTS") == "1", "Archived market snapshots are optional")
    def test_sample_structure(self):
        rows = json.loads(
            (Path(__file__).resolve().parent / "runtime" / "charm-research" / "yellow-equipment-survey-nonseason.json").read_text(encoding="utf-8")
        )["parts"]["戒指"]
        result = query.evaluate_rows(rows, query.YellowAccessorySettings(slot="ring", source="sample"))
        self.assertGreaterEqual(result["standardization"]["structured"], 50)

    def test_body_base_socket_and_multiple_affixes(self):
        row=query.standardize_listing(
            {"title":"灰幕寿衣 2孔 24FHR 45ED 60生命 30冰抗","price":"1","url":"","shop_number":"x"},
            "body",
        )
        self.assertEqual(row["base_code"],"uui")
        self.assertEqual(row["sockets"],2)
        self.assertEqual(row["values"]["fhr"],24)
        self.assertEqual(row["values"]["life"],60)
        result=query.evaluate_rows(
            [{"title":"灰幕寿衣 2孔 24FHR 45ED 60生命 30冰抗","price":"1","url":"","shop_number":"x"}],
            query.YellowAccessorySettings(slot="body",base_code="uui",sockets=2,conditions=(query.YellowAccessoryCondition("fhr",24,24),query.YellowAccessoryCondition("life",50,60),query.YellowAccessoryCondition("cold_resistance",30,30))),
        )
        self.assertEqual(len(result["groups"]["matched"]),1)

    def test_weapon_subcategory_restricts_base(self):
        row=query.standardize_listing(
            {"title":"巨鹰爪 2陷阱40IAS 3雷光守卫","price":"1","url":"","shop_number":"x"},
            "weapon",
            "爪子",
        )
        self.assertEqual(row["base_code"],"9tw")
        self.assertEqual(row["values"]["ias"],40)
        other=query.standardize_listing(
            {"title":"次元碎片 3火系20FCR","price":"1","url":"","shop_number":"y"},
            "weapon",
            "爪子",
        )
        self.assertNotEqual(other["base_code"],"obf")

    def test_amazon_and_claw_staffmods(self):
        bow=query.standardize_listing(
            listing("女族长弓 3弓技能 20IAS 2孔"),
            "weapon",
            "弓",
        )
        javelin=query.standardize_listing(
            listing("女族长标枪 3标枪技能 30IAS"),
            "weapon",
            "标枪",
        )
        claw=query.standardize_listing(
            listing("巨鹰爪 2陷阱 40IAS 3雷光守卫"),
            "weapon",
            "爪子",
        )
        self.assertEqual(bow["staff"]["bow_staff"],3)
        self.assertEqual(javelin["staff"]["javelin_staff"],3)
        self.assertEqual(claw["staff"]["claw:雷光守卫"],3)
        first_six=query.base_options_for("weapon","弓")[:6]
        self.assertTrue(all(base["d2_type"]=="abow" for base in first_six))
        self.assertIn(
            "claw:雷光守卫",
            {
                row["key"]
                for row in query.affixes_for_category(
                    "底材技能",
                    "weapon",
                    "爪子",
                )
            },
        )

    def test_yellow_orb_staffmod_amp_damage_and_form(self):
        row=query.standardize_listing(
            {"title":"无形次元碎片 3闪电系 3连锁闪电 20FCR 5%伤害加深","price":"1","url":"","shop_number":"x"},
            "weapon",
            "法球",
        )
        self.assertNotIn("sorceress_lightning", row["skills"])  # Rare prefix caps at +2
        self.assertEqual(row["staff"]["orb:连锁闪电"],3)
        self.assertIs(row["values"]["amplify_damage"],True)
        self.assertEqual(row["form"],"无形")
        result=query.evaluate_rows(
            [{"title":"无形次元碎片 3闪电系 3连锁闪电 5%伤害加深","price":"1","url":"","shop_number":"x"}],
            query.YellowAccessorySettings(slot="weapon",weapon_category="法球",form="无形",conditions=(query.YellowAccessoryCondition("amplify_damage",1,10),)),
        )
        self.assertEqual(len(result["groups"]["matched"]),1)


if __name__ == "__main__":
    unittest.main()
