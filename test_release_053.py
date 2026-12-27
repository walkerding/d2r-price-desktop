"""Offline rule boundaries and Qt menu transitions, no market samples."""
import unittest
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QMessageBox
import blue_accessory_query as blue
import blue_armor_query as armor
import blue_helmet_query as helmets
import blue_weapon_query as weapons
import claw_query as claws
import crafted_query as craft
import item_affixes as ocr
import ui
import weapon_runeword_query as rw
import yellow_accessory_query as rare


def keys(rows):
    return {r["key"] for r in rows}


class Limits(unittest.TestCase):
    def test_mana(self):
        for quality, module, cap, settings, condition in (
            ("蓝装", blue, 120, blue.BlueAccessoryQuerySettings, blue.BlueAccessoryCondition),
            ("黄装", rare, 90, rare.YellowAccessorySettings, rare.YellowAccessoryCondition),
            ("手工装", craft, 110, craft.CraftedSettings, craft.CraftedCondition),
        ):
            for slot, name in (("ring", "戒指"), ("amulet", "项链")):
                with self.subTest(quality=quality, slot=slot):
                    self.assertEqual(module.affix_definition("mana", slot)["maximum"], cap)
                    for value in (cap, cap + 1):
                        match = ocr.extract_affixes(name, [f"+{value} 法力"], quality=quality).matches[0]
                        self.assertEqual(match.status, "matched" if value == cap else "outside")
                        query = settings(slot=slot, conditions=(condition("mana", value, value),))
                        data = [{"title": f"10施法{value}法力{name}"}]
                        if value == cap:
                            self.assertTrue(module.evaluate_rows(data, query)["groups"]["matched"])
                        else:
                            with self.assertRaises(ValueError):
                                module.evaluate_rows(data, query)
                            self.assertNotIn("mana", module.standardize_listing(data[0], slot)["values"])

    def test_illegal_skills(self):
        for slot in ("ring", "boots", "belt", "body"):
            for module in (rare, craft):
                self.assertEqual(module.affixes_for_category("技能词条", slot), ())
                if module is craft and slot != "ring":
                    continue
                self.assertFalse(module.standardize_listing({"title":"2法师技能"}, slot)["classes"])
            with self.assertRaises(ValueError):
                rare.evaluate_rows([], rare.YellowAccessorySettings(
                    slot=slot, conditions=(rare.YellowAccessoryCondition("sorceress",2,2),)))
        for module in (rare, craft):
            rows = module.affixes_for_category("技能词条","gloves")
            self.assertEqual(keys(rows), {"amazon_bow","amazon_passive","amazon_javelin","assassin_martial"})
            self.assertEqual({r["maximum"] for r in rows}, {2})
        self.assertEqual(blue.affix_definition("assassin_martial","gloves")["maximum"],3)

    def test_mutex(self):
        two = tuple(rare.YellowAccessoryCondition(k,2,2) for k in ("barbarian","sorceress"))
        with self.assertRaises(ValueError):
            rare.evaluate_rows([], rare.YellowAccessorySettings(slot="amulet", conditions=two))
        rows = rare.evaluate_rows([{"title":"2法师技能2野蛮人技能"}],
            rare.YellowAccessorySettings(slot="amulet", conditions=two[:1]))
        self.assertTrue(rows["groups"]["unknown"])

    def test_weapons_and_ocr(self):
        for category, code, staff in (("弓","6s7",False), ("弓","amb",True),
                                      ("爪子","btl",False), ("爪子","9tw",True)):
            self.assertEqual(bool(weapons.affixes_for_category("底材技能",category,code)),staff)
            self.assertEqual(bool(rare.affixes_for_category("底材技能","weapon",category,code)),staff)
            name = weapons.ALL_BY_CODE[code]["name"]
            self.assertEqual(any(r.kind=="staff_skill" for r in ocr.available(name,"黄装")),staff)
        for category, text, key in (("法杖","3附魔 战杖","staff:附魔"),
                                    ("匕首","3深渊 匕首","深渊"),
                                    ("权杖","3祝福之锤 权杖","blessed_hammer"),
                                    ("手杖","3骨矛 紫杉魔杖","wand:骨矛")):
            self.assertEqual(rare.standardize_listing({"title":text},"weapon",category)["staff"][key],3)
            self.assertEqual(weapons.standardize_listing({"title":text},category)["staff"][key],3)

    def test_helm_shield(self):
        self.assertEqual(keys(helmets.affixes_for_category("general","职业技能")),
                         {"barbarian_combat","assassin_shadow"})
        self.assertNotIn("sorceress", keys(rare.affixes_for_category("技能词条","helmet","","cap")))
        self.assertIn("sorceress", keys(rare.affixes_for_category("技能词条","helmet","","ci3")))
        self.assertEqual(armor.standardize_listing({"title":"统治者大盾 2圣骑士技能"},"shield")["values"]["paladin"],2)

    def test_claw(self):
        for code in ("btl","skr","clw","9ar"):
            with self.assertRaises(ValueError):
                claws.evaluate_rows([], claws.ClawQuerySettings(base_code=code))
            with self.assertRaises(ValueError):
                rw.evaluate_rows([], rw.WeaponRunewordSettings(runeword_key="mosaic",base_code=code,
                                                              required_claw_skill="凤凰攻击"))
        rw.evaluate_rows([], rw.WeaponRunewordSettings(runeword_key="mosaic",base_code="btl"))


class Desktop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.w = ui.MainWindow()

    @classmethod
    def tearDownClass(cls):
        cls.w.close()

    def test_menus(self):
        w = self.w
        for show in (w.show_yellow_accessory,w.show_crafted):
            for slot in ("ring","boots","belt","body"):
                if show == w.show_crafted and slot != "ring":
                    continue
                show(slot)
                self.assertEqual(w.yellow_accessory_category_combo.findData("技能词条"),-1)
            show("gloves")
            self.assertEqual(len(w._yellow_options("技能词条")),4)
        w.show_claw_search("btl")
        self.assertFalse(w.claw_skill_editor.isEnabled())
        w.show_claw_search("9tw")
        self.assertTrue(w.claw_skill_editor.isEnabled())

    def test_stale_condition_before_fetch(self):
        w = self.w
        w.show_yellow_accessory("weapon","弓")
        def select(box, key):
            idx=box.findData(key)
            self.assertGreaterEqual(idx,0)
            box.setCurrentIndex(idx)
        select(w.yellow_accessory_base_combo,"amb")
        select(w.yellow_accessory_category_combo,"底材技能")
        select(w.yellow_accessory_affix_combo,"bow_staff")
        w.yellow_accessory_add_button.click()
        self.assertIn("bow_staff",w.yellow_accessory_condition_widgets)
        select(w.yellow_accessory_base_combo,"6s7")
        self.assertEqual(w.yellow_accessory_category_combo.findData("底材技能"),-1)
        self.assertNotIn("bow_staff",w.yellow_accessory_condition_widgets)
        self.assertIn("已移除",w.footer_status.text())
        with patch.object(QMessageBox,"warning") as warn, patch.object(w,"_launch_query") as launch:
            w.start_yellow_accessory_query()
            warn.assert_not_called()
            launch.assert_called_once()
            self.assertFalse(any(c.key=="bow_staff" for c in launch.call_args.args[0].settings.conditions))
        import yellow_accessory_query as y
        with self.assertRaises(ValueError):
            y.evaluate_rows([],y.YellowAccessorySettings(slot="weapon",weapon_category="弓",base_code="6s7",conditions=(y.YellowAccessoryCondition("bow_staff",3,3),)))
