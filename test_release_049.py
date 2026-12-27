"""Offline user scenarios for the 0.1.49 desktop release."""
from dataclasses import replace
import unittest
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QMessageBox, QComboBox
from test_release_047 import analysis
import ui, core, bow_query, griffon, ocr_workspace
import yellow_accessory_query as yellow


class Changes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.win = ui.MainWindow()

    @classmethod
    def tearDownClass(cls):
        cls.win.close()

    def test_boot_edit(self):
        a = analysis(("飞翔之靴","yellow"),("重靴","yellow"),("防御:11","neutral"),
                     ("耐久度:10/14","neutral"),("需要力量:18","neutral"),("需要等级:29","neutral"),
                     ("+30% 更快跑速","blue"),("+20 力量","blue"))
        self.assertEqual(a.fixed, ("防御:11","耐久度:10/14","需要力量:18","需要等级:29"))
        editor = ocr_workspace.OCRWorkspace()
        self.addCleanup(editor.deleteLater)
        editor._recognized(a)
        editor.applyRequested.connect(self.win.apply_ocr_result)
        fields = {f.key:x for f,x in editor._rows}
        self.assertEqual(list(fields)[-2:],["frw","strength"])
        self.assertIsInstance(fields["form"],QComboBox)
        fields["form"].setCurrentText("无形")
        fields["frw"].setText("50")
        with patch.object(QMessageBox,"question",return_value=QMessageBox.No):
            self.assertIsNone(editor.confirmed_values())
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes) as msg:
            editor.apply_results()
            self.assertNotIn("镶嵌",msg.call_args.args[2])
        self.assertIn("重靴",self.win.yellow_accessory_base_combo.currentText())
        self.assertEqual(self.win.yellow_accessory_form_combo.currentData(),"无形")
        widgets = self.win.yellow_accessory_condition_widgets
        self.assertEqual([x.text() for x in widgets["frw"][1:3]],["",""])
        self.assertEqual(widgets["strength"][1].text(),"20")

    def test_orb(self):
        lines = (("神奇法球","yellow"),("次元碎片","yellow"),("伤害 21-46","neutral"),
                 ("法杖类-攻击速度-快速","neutral"),("+2 法师技能","blue"),("+3 附魔","blue"))
        a = analysis(*lines)
        self.assertIn("伤害 21-46",a.fixed)
        self.assertEqual([f.key for f in a.editable], ["form","class:sorceress","staff_skill:orb:orb:附魔"])
        a = analysis(*lines,("+20% 提升攻击速度","blue"))
        self.assertEqual(a.editable[-1].key,"ias")

    def test_base_choices(self):
        for slot in ("boots","gloves","belt","helmet","offhand"):
            self.win.show_yellow_accessory(slot)
            picker = self.win.yellow_accessory_base_combo
            self.assertEqual(picker.itemText(0),"不限")
            for b in yellow.BASE_OPTIONS[slot]:
                self.assertGreater(picker.findData(b["code"]),0)
                self.assertEqual(yellow.standardize_listing({"title":b["name"]},slot)["base_code"],b["code"])
        self.assertEqual([r["name"] for r in yellow.BASE_OPTIONS["boots"][3:6]],["重靴","鲨鱼皮靴","圣甲虫壳靴"])
        for section in ("通用盾牌","死灵法师","术士"):
            grades = {r["grade"] for r in yellow.BASE_OPTIONS["offhand"] if r["section"]==section}
            self.assertEqual(grades,{"精华"} if section=="通用盾牌" else {"普通","扩展","精华"})

    def test_bows_and_staffs(self):
        self.assertEqual(set(bow_query.STAFFS),{"wst","8ws","6ws"})
        for code,b in (bow_query.ELITE_BY_CODE|bow_query.STAFFS).items():
            self.win.show_bow_search(code)
            self.assertEqual(self.win.bow_base_code,code)
            self.assertEqual(self.win.staff_mode, code in bow_query.STAFFS)
            title = b["name"] + " 4孔"
            self.assertEqual(bow_query.standardize_listing({"title":title},self.win.staff_mode)["base_code"],code)
        settings = bow_query.BowQuerySettings(staff=True, sockets=(6,),skill_conditions=(("传送",3),("附魔",2)))
        result = bow_query.evaluate_rows([{"title":"6孔战杖 3传送 "+v} for v in ("2附魔","3附魔","")],settings)
        self.assertEqual([len(result["groups"][k]) for k in ("matched","outside","unknown")],[1,1,1])
        for name in bow_query.STAFF_NAMES:
            self.assertEqual(bow_query.staff_skills("6孔战杖 +3"+name),{name:3})

    def test_facet_keyword_from_ui(self):
        self.win.show_item("rainbow-facet")
        combo = self.win.mutex_combos[0]
        combo.setCurrentIndex(next(i for i in range(combo.count()) if (combo.itemData(i) or {}).get("name")=="闪电"))
        settings = self.win._collect_settings()
        self.assertEqual(core._preferred_search_terms("rainbow-facet",settings.mutex),("电",))
        self.assertIsNone(core._preferred_search_terms("rainbow-facet",()))
        with patch.object(core,"_fetch_live",return_value=([],[],False,"")) as fetch:
            core.run_query("rainbow-facet",core.QuerySettings(source="live",mutex=settings.mutex,season="a",version="b",mode="c"))
            self.assertEqual(fetch.call_args.args[7],("电",))

    def test_griffon(self):
        self.win.show_item("griffons-eye")
        c = self.win.state_combos["镶嵌"]
        self.assertEqual([c.itemText(i) for i in range(c.count())],["未镶嵌","已镶嵌","不限"])
        for i in range(3):
            c.setCurrentIndex(i)
            for key,lo,hi in [(griffon.RES,15,20),(griffon.DMG,10,15),("防御",100,200)]:
                edits = self.win.variable_inputs[key]
                expected = [lo+3,hi+10] if i and key!="防御" else [lo,hi]
                self.assertEqual([int(e.placeholderText()) for e in edits],expected)
                core.validate_ranges(self.win.current_detail,{key:tuple(expected)},{"镶嵌":c.currentData()})
                with self.assertRaises(ValueError):
                    core.validate_ranges(self.win.current_detail,{key:(expected[0]-1,expected[1])},{"镶嵌":c.currentData()})
            r,d = (20,19) if i else (17,14)
            for k,v in zip(griffon.FIELDS,(r,d)):
                for edit in self.win.variable_inputs[k]:
                    edit.setText(str(v))
            settings = self.win._collect_settings()
            settings = replace(settings, source="sample")
            titles = ["-17+14","-20+19 已镶35电珠","原生-17+14 已镶35电珠","20 19 已镶35电珠"]
            with patch.object(core,"_load_sample",return_value=[dict(title="格里芬 "+t,price="1") for t in titles]):
                groups = core.run_query("griffons-eye",settings)["groups"]
            self.assertEqual(len(groups["matched"]),2 if i else 1)
            if i:
                self.assertEqual(len(groups["possible"]),1)

    def test_griffon_ocr(self):
        a = analysis(("格里芬之眼","gold"),("权冠","gold"),("-24% 敌人的闪电抗性","blue"),
                     ("+20% 闪电技能伤害","blue"))
        editor = ocr_workspace.OCRWorkspace()
        self.addCleanup(editor.deleteLater)
        editor._recognized(a)
        editor.applyRequested.connect(self.win.apply_ocr_result)
        with patch.object(QMessageBox,"question",return_value=QMessageBox.No) as question:
            editor._state_combos["inlaid"].setCurrentText("已镶嵌")
            editor.apply_results()
            question.assert_not_called()
        self.assertEqual(self.win._collect_settings().ranges,{griffon.RES:(24,24),griffon.DMG:(20,20)})

    def test_staff_ocr(self):
        editor = ocr_workspace.OCRWorkspace()
        self.addCleanup(editor.deleteLater)
        editor._recognized(analysis(("战杖","white"),("双手伤害:11-24","white"),
                                    ("+3 附魔","blue"),("镶孔(6)","blue")))
        editor.applyRequested.connect(self.win.apply_ocr_result)
        with patch.object(QMessageBox,"information"),patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
            editor.apply_results()
        self.assertEqual(self.win.bow_base_code,"wst")
        self.assertEqual(self.win.bow_socket_combo.currentData(),6)
        self.assertEqual(self.win.staff_panel.conditions(),(("附魔",3),))

    def test_click_other_bow(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QTreeWidgetItemIterator
        self.win.search_edit.setText("钻石弓")
        self.win._populate_tree()
        nodes = QTreeWidgetItemIterator(self.win.tree)
        while nodes.value():
            item = nodes.value()
            data = item.data(0,Qt.ItemDataRole.UserRole) or {}
            if isinstance(data,dict) and data.get("kind")=="bow_elite" and data.get("base_code")=="6s7":
                self.win.tree.setCurrentItem(item)
                self.assertEqual(self.win.bow_base_code,"6s7")
                break
            nodes += 1
        else:
            self.fail("钻石弓未出现在树中")
        self.win.search_edit.clear()
        self.win._populate_tree()
