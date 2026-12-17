# -*- coding: utf-8 -*-
import json
import unittest
from pathlib import Path

import crafted_query as query


def listing(title):
    return {"title":title,"price":"1","url":"","shop_number":title}


class CraftedQueryTests(unittest.TestCase):
    def test_blood_belt_fixed_and_random_mods(self):
        row=query.standardize_listing(listing("手工腰带 24FHR 3吸血 10OW 40生命"),"belt")
        self.assertEqual(row["values"]["fhr"],24)
        self.assertEqual(row["values"]["life_steal"],3)
        self.assertEqual(row["values"]["open_wounds"],10)
        self.assertEqual(row["values"]["life"],40)
        result=query.evaluate_rows([listing("手工腰带 24FHR 3吸血 10OW 40生命")],query.CraftedSettings(slot="belt",conditions=(query.CraftedCondition("life_steal",3,3),query.CraftedCondition("open_wounds",10,10),query.CraftedCondition("fhr",20,24))))
        self.assertEqual(len(result["groups"]["matched"]),1)

    def test_caster_boots_and_crafted_helmet(self):
        boots=query.standardize_listing(listing("手工鞋 20高跑 40法力 5%最大法力 9回蓝 35电抗"),"boots")
        self.assertEqual(boots["values"]["frw"],20)
        self.assertEqual(boots["values"]["mana"],40)
        self.assertEqual(boots["values"]["max_mana_percent"],5)
        self.assertEqual(boots["values"]["mana_regen"],9)
        helmet=query.standardize_listing(listing("手工头盔 10FHR 3吸血 10DS 15生命 2孔"),"helmet")
        self.assertEqual(helmet["values"]["deadly_strike"],10)
        self.assertEqual(helmet["sockets"],2)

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

    def test_sample_structure_gloves(self):
        rows=json.loads((Path(__file__).resolve().parent/"runtime"/"charm-research"/"crafted-equipment-survey-nonseason.json").read_text(encoding="utf-8"))["parts"]["手套"]
        result=query.evaluate_rows(rows,query.CraftedSettings(slot="gloves",source="sample"))
        self.assertGreaterEqual(result["standardization"]["structured"],80)


if __name__=="__main__":
    unittest.main()
