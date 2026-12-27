"""Focused offline tests for small charm poison and crafted slot routing."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QMessageBox
import blue_accessory_query as blue
import blue_jewel_query as bj
import crafted_query as craft
import crafted_rules
import grand_charm_query as gc
import item_affixes as ocr
import ocr_query_apply as routes
import rare_jewel_query as rj
import small_charm_query as sc
import ui
import yellow_accessory_query as rare


class Scope(unittest.TestCase):
    def test_retired_keys(self):
        forbidden = {"fire_damage", "lightning_damage", "cold_damage", "poison_damage"}
        for rows in (blue.AFFIXES, rare.AFFIXES, gc.SUFFIXES, bj.AFFIXES, rj.AFFIXES):
            self.assertFalse(forbidden & {d["key"] for d in rows})
        self.assertEqual(forbidden & set(sc.AFFIX_BY_KEY), {"poison_damage"})
        for name in ("戒指", "项链", "珠宝", "超大护身符"):
            for quality in ("黄装", "蓝装"):
                self.assertFalse(forbidden & {r.key for r in ocr.available(name, quality)})
        for module in (bj, rj):
            self.assertEqual(module._values("6-9火焰伤害 10ED"), {"enhanced_damage":10})
            self.assertNotIn("enhanced_damage", module._values("6-9伤害火焰"))

    def test_poison(self):
        for text in ("451毒SC", "451小符", "SC451", "451毒伤", "451PD", "毒伤451", "451psn",
                     "小符 451毒 12秒", "12秒内造成451点毒素伤害"):
            self.assertEqual(sc._values(text).get("poison_damage"),451,text)
        for text in ("451生命", "11毒抗", "毒素抗性+11%", "4510毒", "452毒", "毒素伤害持续12秒",
                     "11抗毒", "451毒珠", "毒素持续时间缩短25%"):
            self.assertNotIn("poison_damage",sc._values(text),text)
        settings=sc.SmallCharmQuerySettings(conditions=(sc.SmallCharmCondition("poison_damage",270,370),))
        self.assertIn("毒",sc.search_terms(settings))
        groups=sc.evaluate_rows([{"title":x} for x in ("313毒 11秒","451毒SC","11毒抗")],settings)["groups"]
        self.assertEqual([r["title"] for r in groups["matched"]],["313毒 11秒"])
        self.assertEqual(sc.search_terms(sc.SmallCharmQuerySettings(
            conditions=(sc.SmallCharmCondition("poison_damage",451,451),))),("451",))
        with self.assertRaises(ValueError):
            sc.evaluate_rows([],sc.SmallCharmQuerySettings(conditions=(sc.SmallCharmCondition("poison_damage",0,452),)))

    def test_ocr_poison(self):
        for text,value in [("12秒内造成451点毒素伤害",451),("+313 毒素伤害，持续11秒",313),
                           ("毒素伤害持续12秒",None),("+452 Poison Damage over 12 seconds",452)]:
            hit=ocr.extract_affixes("小型护身符",[text],quality="蓝装").matches[0]
            self.assertEqual(hit.value,value)
            if value==452:
                self.assertEqual(hit.status,"outside")

    def test_glove_routes(self):
        for base in rare.BASE_OPTIONS["gloves"]:
            code=base["code"]
            route=routes.magic_route(base["name"],"手工装")
            if code not in crafted_rules.FAMILY:
                self.assertIsNone(route)
            else:
                self.assertEqual((route.mode,route.base_code),("crafted",code))
        for name in ("重靴","法师铠甲","轻腰带","水晶剑","重盔","统治者大盾"):
            self.assertIsNone(routes.magic_route(name,"手工装"))
        self.assertEqual(routes.magic_route("手套","手工装").base_code,"")

    def test_cb_and_kb(self):
        for code,key,value,title in (("vgl","crushing_blow",10,"重手套 10CB 20IAS"),
                                      ("mgl","knockback",1,"链甲手套 KB 20IAS")):
            c=craft.CraftedCondition(key,value,value)
            query=craft.CraftedSettings(slot="gloves",base_code=code,conditions=(c,))
            self.assertTrue(craft.evaluate_rows([{"title":title}],query)["groups"]["matched"])
            with self.assertRaises(ValueError):
                craft.evaluate_rows([],craft.CraftedSettings(slot="gloves",base_code="hgl",conditions=(c,)))
        with self.assertRaises(ValueError):
            craft.evaluate_rows([],craft.CraftedSettings(slot="gloves",conditions=(
                craft.CraftedCondition("knockback",1,1), craft.CraftedCondition("crushing_blow",5,10))))


class Desktop(unittest.TestCase):
    def test_ocr_handoff(self):
        app=QApplication.instance() or QApplication([])
        w=ui.MainWindow()
        self.addCleanup(w.close)
        w.show_crafted("ring")
        with patch.object(QMessageBox,"information") as info, patch.object(w,"_discard_query") as discard:
            w.apply_ocr_result({"identity": SimpleNamespace(quality="手工装",base_name="重靴")})
            info.assert_called_once()
            discard.assert_not_called()
        for name,quality,text in (("小型护身符","蓝装","451毒素伤害，持续12秒"),
                                  ("链甲手套","手工装","击退"), ("重手套","手工装","10% 压碎性打击")):
            a=ocr.extract_affixes(name,[text],quality=quality)
            w.apply_ocr_result({"identity": SimpleNamespace(quality=quality,base_name=name),"affixes":a})
            if name=="小型护身符":
                fields=w.small_charm_condition_widgets["poison_damage"]
                self.assertEqual(fields[1].text(),"451")
            else:
                self.assertIn(a.matches[0].definition.key,w.yellow_accessory_condition_widgets)
