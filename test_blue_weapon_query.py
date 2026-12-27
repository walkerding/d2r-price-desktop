# -*- coding: utf-8 -*-
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import blue_weapon_query as query


def listing(title: str, price: str = "10") -> dict:
    return {"title": title, "price": price, "url": "", "shop_number": title}


class BlueWeaponQueryTests(unittest.TestCase):
    def test_empty_keyword_falls_back_once_and_honors_realm(self):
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
                    total_count=0,
                )

        settings = query.BlueWeaponQuerySettings(
            category="剑",
            source="live",
            season="新赛季",
            mode="普通",
            version="术士君临",
        )
        with patch.object(query.core, "Dd373Channel", RecordingChannel):
            query.fetch_pool(settings)

        self.assertEqual(len(calls), 2)
        self.assertIsNotNone(calls[0].keyword)
        self.assertIsNone(calls[1].keyword)
        self.assertTrue(all(
            request.realm.season == "新赛季"
            for request in calls
        ))

    def test_sorceress_skill_labels_do_not_use_amazon_names(self):
        labels = {label for label, _aliases in query.ORB_SKILLS}
        self.assertIn("火焰弹", labels)
        self.assertIn("电荷弹", labels)
        self.assertIn("冰球爆", labels)
        self.assertNotIn("火焰箭", labels)
        self.assertNotIn("闪电球", labels)
        self.assertNotIn("冰爆", labels)

    def test_orb_tree_fcr_sockets_and_base(self):
        row = query.standardize_listing(
            listing("次元碎片 3冰系法术20施法3暴风雪2孔"),
            "法球",
        )
        self.assertEqual(row["base_code"], "obf")
        self.assertEqual(row["sockets"], 2)
        self.assertEqual(row["skills"]["sorceress_cold"], 3)
        self.assertEqual(row["staff"]["orb:暴风雪"], 3)
        self.assertEqual(row["values"]["fcr"], 20)

        lightning = query.standardize_listing(
            listing("次元碎片 3闪电系技能 3连锁闪电 20FCR 2孔"),
            "法球",
        )
        self.assertEqual(lightning["skills"]["sorceress_lightning"], 3)
        self.assertEqual(lightning["staff"]["orb:连锁闪电"], 3)
        result = query.evaluate_rows(
            [listing("次元碎片 3闪电系技能 3连锁闪电 20FCR 2孔")],
            query.BlueWeaponQuerySettings(
                category="法球",
                conditions=(
                    query.BlueWeaponCondition("sorceress_lightning", 3, 3),
                    query.BlueWeaponCondition("fcr", 20, 20),
                    query.BlueWeaponCondition("orb:连锁闪电", 3, 3),
                ),
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)

    def test_claw_trap_and_ias(self):
        row = query.standardize_listing(
            listing("冷静爪 巨鹰爪 3陷阱3雷光守卫40攻速2孔"),
            "爪子",
        )
        self.assertEqual(row["base_code"], "9tw")
        self.assertEqual(row["skills"]["assassin_traps"], 3)
        self.assertEqual(row["staff"]["claw:雷光守卫"], 3)
        self.assertEqual(row["values"]["ias"], 40)

        only_staff = query.standardize_listing(
            listing("巨鹰爪 3雷光守卫 40攻速"),
            "爪子",
        )
        self.assertNotIn("assassin_traps", only_staff["skills"])
        self.assertEqual(only_staff["staff"]["claw:雷光守卫"], 3)

        result = query.evaluate_rows(
            [listing("巨鹰爪 3陷阱 3雷光守卫 40IAS 2孔")],
            query.BlueWeaponQuerySettings(
                category="爪子",
                conditions=(
                    query.BlueWeaponCondition("assassin_traps", 3, 3),
                    query.BlueWeaponCondition("ias", 40, 40),
                    query.BlueWeaponCondition("claw:雷光守卫", 3, 3),
                ),
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)

    def test_javelin_total_skill_shorthand(self):
        row = query.standardize_listing(
            listing("女族长标枪 6标枪技能 30IAS"),
            "标枪",
        )
        self.assertEqual(row["base_code"], "amf")
        self.assertEqual(row["skills"]["amazon_javelin"], 3)
        self.assertEqual(row["values"]["ias"], 30)

    def test_shout_weapon_does_not_invent_staffmod(self):
        row = query.standardize_listing(
            listing("回音水晶剑 6波头 3战吼 3战斗命令"),
            "战吼武器",
        )
        self.assertEqual(row["base_code"], "crs")
        self.assertEqual(row["skills"]["barbarian_warcries"], 3)
        self.assertNotIn("bo", row["staff"])
        self.assertNotIn("barbarian", row["classes"])

    def test_amazon_bow_and_javelin_staffmods_are_first(self):
        bow=query.standardize_listing(listing("女族长弓 3弓技能 20IAS"),"弓")
        self.assertEqual(bow["staff"]["bow_staff"],3)
        javelin=query.standardize_listing(listing("女族长标枪 3标枪技能 30IAS"),"标枪")
        self.assertEqual(javelin["staff"]["javelin_staff"],3)
        self.assertTrue(all(base["d2_type"]=="abow" for base in query.base_options("弓")[:6]))
        javs=query.base_options("标枪")
        self.assertEqual(sum(base["d2_type"]=="ajav" for base in javs),3)
        self.assertTrue(all(base["d2_type"]=="ajav" for base in javs[:3]))
        self.assertFalse(any(base["d2_type"]=="aspe" for base in javs))
        spears=query.base_options("长矛")
        self.assertEqual(sum(base["d2_type"]=="aspe" for base in spears),6)
        mislabeled=query.standardize_listing(listing("女族长长矛 3标枪技能 30IAS"),"标枪")
        self.assertEqual(mislabeled["category_group"],"unrecognised")
        spear=query.standardize_listing(listing("女族长长矛 3标枪技能 30IAS"),"长矛")
        self.assertEqual(spear["base_type"],"长矛")
        self.assertEqual(spear["staff"]["javelin_staff"],3)

    def test_saved_sample_is_structured(self):
        path = Path(__file__).resolve().parent / "runtime" / "charm-research" / "blue-weapon-market-nonseason.json"
        rows = json.loads(path.read_text(encoding="utf-8"))["listings"]
        result = query.evaluate_rows(rows, query.BlueWeaponQuerySettings(category="法球", source="sample"))
        self.assertGreaterEqual(result["standardization"]["structured"], 250)


if __name__ == "__main__":
    unittest.main()
