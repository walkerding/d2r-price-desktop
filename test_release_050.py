"""0.1.50 offline checks for the reported listings and desktop workflows."""
import unittest
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QMessageBox, QLineEdit, QTreeWidgetItemIterator
from PySide6.QtCore import Qt
import core, griffon, ui, ocr_workspace, bow_query
import yellow_accessory_query as yellow
from test_release_047 import analysis


class Listings(unittest.TestCase):
    def test_defense_suffix_not_a_third_roll(self):
        for suffix in ("60防","60 防御","防御:60","60点防","防60"," 防御60"):
            title = ("格里芬减17+14" if suffix.startswith(" ") else "减17+14格里芬底材")+suffix
            raw = [{"title":title,"price":"1"}]
            with patch.object(core,"_load_sample",return_value=raw):
                result = core.run_query("griffons-eye",core.QuerySettings(
                    states={"镶嵌":"未镶嵌"}, ranges={griffon.RES:(17,17),griffon.DMG:(14,14)}))
            self.assertEqual(len(result["groups"]["matched"]),1,title)
        row = core._standardize_listing("griffons-eye",{"title":"格里芬 17 14 60"})
        self.assertIn("电系数值",row["conflicts"])

    def test_amp(self):
        titles = ["5 伤害加深，二攻技能，其他看图吧","伤害加深","5%命中释放伤害加深","AMP",
                  "无伤害加深","仅5技能","sample"]
        result = yellow.evaluate_rows([dict(title=t) for t in titles],
                yellow.YellowAccessorySettings(slot="weapon",weapon_category="弓",
                    conditions=(yellow.YellowAccessoryCondition("amplify_damage",1,1),)))
        rows = result["groups"]["matched"]
        self.assertEqual({r["title"] for r in rows},set(titles[:4]))
        for row in rows:
            self.assertIs(row["values"]["amplify_damage"],True)
            self.assertNotIn("attack_rating",row["values"])


class Desktop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.win = ui.MainWindow()

    @classmethod
    def tearDownClass(cls):
        cls.win.close()

    def test_staff_tree_and_add(self):
        w = self.win
        it = QTreeWidgetItemIterator(w.tree)
        while it.value() and not it.value().text(0).startswith("双手法杖"):
            it += 1
        group = it.value()
        self.assertEqual([group.child(i).text(0) for i in range(group.childCount())],
                         ["不限","战杖","符文杖","统治者之杖"])
        w.tree.setCurrentItem(group.child(0))
        self.assertTrue(w.staff_mode)
        self.assertEqual(w.bow_base_code,"")
        self.assertFalse(hasattr(w,"bow_base_combo"))
        editor = w.staff_panel
        self.assertEqual(editor.group_combo.count(),4)
        self.assertEqual(editor.combo.count(),1)
        from skill_ui_groups import group_for
        for skill in ("附魔","传送","暴风雪"):
            editor.group_combo.setCurrentIndex(editor.group_combo.findData(group_for(skill)))
            editor.combo.setCurrentIndex(editor.combo.findData(skill))
            self.assertNotIn(skill, [row["skill"] for row in editor.rows])
            editor.add_button.click()
            self.assertEqual(editor.combo.findData(skill),-1)
        self.assertFalse(editor.add_button.isEnabled())
        editor.rows[1]["level_edit"].setText("2")
        editor.rows[0]["remove_button"].click()
        editor.group_combo.setCurrentIndex(editor.group_combo.findData("火焰系"))
        self.assertGreater(editor.combo.findData("附魔"),0)
        w.bow_socket_combo.setCurrentIndex(w.bow_socket_combo.findData(0))
        with patch.object(w,"_start_result_worker"):
            w.start_bow_query()
            settings = w.worker.settings
            self.assertTrue(settings.staff)
            self.assertEqual(settings.sockets,(0,))
            self.assertEqual(settings.skill_conditions,(("传送",2),("暴风雪",3)))
        w.tree.setCurrentItem(group.child(2))
        self.assertEqual(w.bow_base_code,"8ws")
        self.assertEqual(editor.conditions(),())

    def test_all_bows(self):
        w = self.win
        for code in bow_query.ELITE_BY_CODE:
            w.show_bow_search(code)
            self.assertEqual(w.bow_amazon_skill_check.isHidden(),code not in bow_query.AMAZON_SKILL_CODES)
            import item_capabilities as caps
            maximum=caps.socket_cap(code,"white")
            expected=tuple(range(maximum+1))
            self.assertEqual(tuple(w.bow_socket_combo.itemData(i) for i in range(1,w.bow_socket_combo.count())),expected)
            with patch.object(w,"_start_result_worker"):
                w.start_bow_query()
                self.assertEqual(w.worker.settings.base_code,code)
                self.assertEqual(w.worker.settings.sockets,expected)

    def test_display(self):
        e = ocr_workspace.OCRWorkspace()
        self.addCleanup(e.deleteLater)
        e._recognized(analysis(("飞翔之靴","yellow"),("重靴","yellow"),("闪电抗性+37%","blue"),
                               ("火焰抗性+31%","blue"),("毒素抗性+33%","blue"),("+3 敏捷","blue")))
        self.assertEqual([x.text() for d,x in e._rows if d.minimum is not None],["37","31","33","3"])

    def test_amp_editor(self):
        w = self.win
        e = ocr_workspace.OCRWorkspace()
        self.addCleanup(e.deleteLater)
        e.applyRequested.connect(w.apply_ocr_result)
        e._recognized(analysis(("锐利之翼","yellow"),("钻石弓","yellow"),
                               ("有 5% 的概率命中释放 1 级伤害加深","blue")))
        rows = {d.key:x for d,x in e._rows}
        self.assertEqual(rows["amplify_damage"].text(),"有")
        self.assertNotIn("attack_rating",rows)
        with patch.object(QMessageBox,"question",return_value=QMessageBox.No) as ask,patch.object(QMessageBox,"information"):
            e.apply_results()
            ask.assert_not_called()
        self.assertFalse(w.yellow_accessory_condition_widgets["amplify_damage"][0].findChildren(QLineEdit))
