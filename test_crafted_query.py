# -*- coding: utf-8 -*-
import os
import json
import unittest
from pathlib import Path

import crafted_query as query


def listing(title):
    return {"title":title,"price":"1","url":"","shop_number":title}


class CraftedQueryTests(unittest.TestCase):
    def test_retired_slots(self):
        for slot in ("weapon", "helmet", "body", "offhand", "boots", "belt"):
            with self.assertRaises(ValueError):
                query.evaluate_rows([], query.CraftedSettings(slot=slot))

    def test_gloves(self):
        for text, key, value in (("击退手套", "knockback", 1), ("10CB手套", "crushing_blow", 10)):
            result = query.evaluate_rows([listing(text)], query.CraftedSettings(
                slot="gloves", conditions=(query.CraftedCondition(key, value, value),)))
            self.assertTrue(result["groups"]["matched"])

    def test_ring_min_max_and_amulet_skill_tiers(self):
        ring=query.standardize_listing(listing("手工戒指 10施法 4最大伤害 3最小伤害 20生命"),"ring")
        self.assertEqual(ring["values"]["max_damage"],4)
        self.assertEqual(ring["values"]["min_damage"],3)
        amulet=query.standardize_listing(listing("手工项链 2术士技能 2混沌技能 10FCR 17全抗"),"amulet")
        self.assertEqual(amulet["classes"]["warlock"],2)
        self.assertEqual(amulet["skills"]["warlock_chaos"],2)
        self.assertEqual(query.affix_definition("warlock_chaos","amulet")["maximum"],2)

    def test_amulet_fcr_can_reach_twenty_and_matches_assassin(self):
        title="2刺客技能20快速施法"
        row=query.standardize_listing(listing(title),"amulet")
        self.assertEqual(row["classes"]["assassin"],2)
        self.assertEqual(row["values"]["fcr"],20)
        self.assertEqual(
            query.affix_definition("fcr","amulet")["maximum"],
            20,
        )
        self.assertEqual(
            query.affix_definition("fcr","ring")["maximum"],
            10,
        )
        result=query.evaluate_rows(
            [listing(title)],
            query.CraftedSettings(
                slot="amulet",
                conditions=(
                    query.CraftedCondition("assassin",2,2),
                    query.CraftedCondition("fcr",20,20),
                ),
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]),1)

    def test_generated_structure(self):
        rows = [listing(f"手工手套 20IAS {n}火抗 {d}敏捷") for n in range(10,30) for d in range(5,10)]
        result=query.evaluate_rows(rows,query.CraftedSettings(slot="gloves",source="sample"))
        self.assertEqual(result["standardization"]["structured"],len(rows))

    @unittest.skipUnless(os.environ.get("D2R_LEGACY_TESTS") == "1", "Archived market snapshots are optional")
    def test_sample_structure_gloves(self):
        rows=json.loads((Path(__file__).resolve().parent/"runtime"/"charm-research"/"crafted-equipment-survey-nonseason.json").read_text(encoding="utf-8"))["parts"]["手套"]
        result=query.evaluate_rows(rows,query.CraftedSettings(slot="gloves",source="sample"))
        self.assertGreaterEqual(result["standardization"]["structured"],80)


if __name__=="__main__":
    unittest.main()
