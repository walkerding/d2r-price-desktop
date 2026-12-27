"""Offline checks for base identity and condition order on the same listing pool."""
from itertools import permutations
import unittest

import base_info
import crafted_query as craft
import item_affixes as affix
import item_identity as identity
import ocr_query_apply as apply
import yellow_accessory_query as yellow


class BaseResolution(unittest.TestCase):
    def test_primary_names_across_stages(self):
        codes = {"头冠":"ci1", "宝冠":"urn", "巨剑":"gis", "短剑":"ssd",
                 "刀锋弓":"8hb", "大斧":"lax", "战斗斧":"btx", "战斧":"wax",
                 "矛":"spr", "长枪":"9st"}
        for name, code in codes.items():
            with self.subTest(name=name):
                self.assertEqual(identity._find_base((name,))[0].name, name)
                self.assertEqual(base_info.base_row(name)["code"], code)
                self.assertEqual(affix._base_record(name, ())["code"], code)
                self.assertEqual(affix._base_record("", (name,))["code"], code)
                self.assertEqual(apply.magic_route(name, "黄装").base_code, code)

    def test_alias_and_skill_family(self):
        for name, code, family in (("Coronet","ci1","circlet"), ("Corona","urn","general")):
            row = affix._base_record(name, ())
            self.assertEqual(row["code"], code)
            self.assertEqual(apply.magic_route(row["name"], "蓝装").family, family)
            manual = {d["key"] for d in yellow.affixes_for_category("技能词条", "helmet", base_code=code)}
            ocr = {d.key.split(":")[-1] for d in affix.available(row["name"], "黄装")
                   if d.kind in ("skill_tab", "class_skill")}
            self.assertEqual(manual, ocr)
            self.assertEqual("sorceress" in ocr, code == "ci1")


class Conditions(unittest.TestCase):
    def test_all_orders(self):
        for engine, settings, condition in (
            (yellow, yellow.YellowAccessorySettings, yellow.YellowAccessoryCondition),
            (craft, craft.CraftedSettings, craft.CraftedCondition),
        ):
            checks = (condition("mana",10,10), condition("fcr",10,10), condition("life",20,20))
            for title, group in (("5施法 20生命 戒指","outside"), ("10施法 20生命 戒指","unknown"),
                                 ("5施法 15生命 戒指","outside"), ("10施法 20生命 10法力 戒指","matched")):
                with self.subTest(engine=engine.__name__, title=title):
                    reasons = set()
                    for order in permutations(checks):
                        result = engine.evaluate_rows([dict(title=title,price="10")],
                                                      settings(slot="ring",conditions=order))
                        self.assertEqual(len(result["groups"][group]),1)
                        reasons.add(result["groups"][group][0]["reason"])
                    self.assertEqual(len(reasons),1)

    def test_absent_socket_count_with_known_mismatch(self):
        cfg = yellow.YellowAccessorySettings(slot="helmet", sockets=1,
            conditions=(yellow.YellowAccessoryCondition("life",20,20),))
        result = yellow.evaluate_rows([dict(title="头冠 15生命",price="5")],cfg)
        self.assertEqual(len(result["groups"]["outside"]),1)
