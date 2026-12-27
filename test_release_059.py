"""Focused end-to-end editor/lookup state tests: synthetic OCR text, real GUI."""
import unittest
from threading import Event
from unittest.mock import patch
from types import SimpleNamespace
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QTreeWidgetItemIterator, QMessageBox
import ui, core, ocr_text, ocr_workspace, yellow_accessory_query as rare, bow_query
import set_query


def analysis(lines, colors=()):
    box=((0,0),(100,0),(100,16),(0,16))
    result=ocr_text.OCRResult(tuple(ocr_text.OCRTextLine(text,line,0.99,box,color_name=color)
        for line,text,color in zip(lines,lines,colors or ("unknown",)*len(lines))),
        500,350,1,1)
    return ocr_workspace.analyze_text(result)


class Flow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.w=ui.MainWindow()
        self.release=Event()
        self.addCleanup(self.cleanup_window)
        self.w.show()
        self.app.processEvents()

    def cleanup_window(self):
        self.release.set()
        if self.w.queries.busy:
            self.w.worker.wait(4000)
            self.app.processEvents()
        self.w.close()
        self.w.deleteLater()

    def node(self,kind,**fields):
        it=QTreeWidgetItemIterator(self.w.tree)
        while it.value():
            node=it.value()
            data=node.data(0,Qt.ItemDataRole.UserRole)
            if isinstance(data,dict) and data.get("kind")==kind and all(data.get(k)==v for k,v in fields.items()):
                return node
            it+=1
        raise AssertionError((kind,fields))

    def choose(self,kind,**fields):
        self.w.tree.setCurrentItem(self.node(kind,**fields))
        self.app.processEvents()

    def add_rare(self,key,low,high):
        w=self.w
        for i in range(w.yellow_accessory_category_combo.count()):
            w.yellow_accessory_category_combo.setCurrentIndex(i)
            j=w.yellow_accessory_affix_combo.findData(key)
            if j>=0:
                w.yellow_accessory_affix_combo.setCurrentIndex(j)
                w.yellow_accessory_add_button.click()
                _,lo,hi,_=w.yellow_accessory_condition_widgets[key]
                lo.setText(str(low));hi.setText(str(high));return
        self.fail(key)

    def finish(self):
        self.assertTrue(self.w.worker.wait(4000))
        for _ in range(3): self.app.processEvents()
        self.assertFalse(self.w.queries.busy)

    def submit_rare(self,rows):
        w=self.w
        with patch.object(rare,"run_query_batched",lambda settings,**kw:rare.evaluate_rows(rows,settings)):
            w.yellow_accessory_query_button.click()
            self.finish()
        return w.worker.settings, w.current_result

    def test_ocr_edit_and_manual_same_settings_and_same_listings(self):
        w=self.w
        rows=[dict(title="10施法 70法力 20生命 戒指",price="7",url="https://example.invalid/a"),
              dict(title="10施法 50法力 戒指",price="5",url="https://example.invalid/b"),
              dict(title="10施法 戒指",price="4",url="https://example.invalid/c")]
        self.choose("yellow_accessory",slot="ring")
        self.add_rare("fcr",10,10);self.add_rare("mana",60,90)
        manual, r1=self.submit_rare(rows)
        w.back_button.click()
        self.assertEqual(w.yellow_accessory_condition_widgets["mana"][1].text(),"60")
        w.ocr_button.click()
        a=analysis(("风暴之环","戒指","+10% 快速施法","+70 法力","+20 生命"),
                   ("yellow","neutral","blue","blue","blue"))
        workspace=w.ocr_workspace
        workspace._recognized(a)
        for field, edit in workspace._rows:
            if field.key.endswith("mana"): edit.setText("60–90")
            if field.key.endswith("life"): edit.clear()
        workspace.apply_button.click()
        self.assertIs(w.content_stack.currentWidget(),w.yellow_accessory_page)
        self.assertEqual(set(w.yellow_accessory_condition_widgets),{"fcr","mana"})
        ocr,r2=self.submit_rare(rows)
        self.assertEqual(set(manual.conditions),set(ocr.conditions))
        self.assertEqual({k:[x["url"] for x in rs] for k,rs in r1["groups"].items()},
                         {k:[x["url"] for x in rs] for k,rs in r2["groups"].items()})
        table=w.results.tables["matched"];table.selectRow(0)
        self.assertEqual(w.results.selected()[1]["url"],"https://example.invalid/a")

    def test_search_and_ocr_return_do_not_replace_editor(self):
        w=self.w
        self.choose("yellow_accessory",slot="ring")
        self.add_rare("mana",60,90)
        title=w.detail_title.text()
        w.search_edit.setText("找不到的测试词")
        w.search_edit.clear()
        self.assertIn("mana",w.yellow_accessory_condition_widgets)
        self.assertEqual(w.tree.currentItem().data(0,Qt.ItemDataRole.UserRole)["slot"],"ring")
        w.ocr_button.click()
        w.return_to_manual_lookup()
        self.assertEqual(w.detail_title.text(),title)
        self.assertEqual(w.yellow_accessory_condition_widgets["mana"][1].text(),"60")
        self.assertIs(w.content_stack.currentWidget(),w.yellow_accessory_page)

    def test_ocr_zero_and_second_screenshot_does_not_inherit(self):
        w=self.w
        identity=SimpleNamespace(category="白装底材",base_name="钻石弓",candidates=(),quality="白装底材")
        w.apply_ocr_result(dict(identity=identity,confirmed=True,values={"sockets":0,"enhanced_damage":0,"attack_rating":0}))
        self.assertEqual(w.bow_socket_combo.currentData(),0)
        self.assertEqual(w.bow_ed_min_edit.text(),"0")
        self.assertEqual(w.bow_ar_min_edit.text(),"0")
        w.apply_ocr_result(dict(identity=identity,confirmed=True,values={}))
        self.assertIsNone(w.bow_socket_combo.currentData())
        self.assertEqual(w.bow_ed_min_edit.text(),"")
        # Other white-base page once retained old values when new OCR omitted fields.
        w.show_helmet_search()
        w.helmet_defense_min_edit.setText("100")
        w.apply_ocr_result(dict(identity=SimpleNamespace(category="白装底材",base_name="宝冠",quality="白装底材",candidates=()),confirmed=True,values={"form":"有形"}))
        self.assertEqual(w.helmet_defense_min_edit.text(),"")

    def test_confirmed_set_variable_corrected_and_removed(self):
        w=self.w
        w.ocr_button.click()
        a=analysis(("塔拉夏的赫拉迪姆之冠","死者面甲","防御:99"),("green","neutral","blue"))
        self.assertTrue(a.identity.candidates)
        w.ocr_workspace._recognized(a)
        edits={f.key:edit for f,edit in w.ocr_workspace._rows}
        self.assertIn("defense",edits)
        edits["defense"].setText("110")
        w.ocr_workspace.apply_button.click()
        self.assertEqual(w.set_variable_inputs["defense"][0].text(),"110")
        w.ocr_button.click()
        w.ocr_workspace._recognized(a)
        for f,e in w.ocr_workspace._rows:
            if f.key=="defense":e.clear()
        w.ocr_workspace.apply_button.click()
        self.assertEqual(w.set_variable_inputs["defense"][0].text(),"")

    def test_return_during_running_query_invalidates_queued_result(self):
        w=self.w
        w.show_bow_search("6s7")
        w.bow_ed_min_edit.setText("10");w.bow_ed_max_edit.setText("15")
        ready=Event()
        def run(settings, **kw):
            ready.set()
            self.release.wait(3)
            return bow_query.evaluate_rows([],settings)
        with patch.object(bow_query,"run_query",run):
            w.bow_query_button.click()
            self.assertTrue(ready.wait(2))
            w.back_button.click()
            self.assertIs(w.content_stack.currentWidget(),w.bow_page)
            self.assertEqual(w.bow_ed_min_edit.text(),"10")
            self.release.set();self.finish()
        self.assertIsNone(w.current_result)
        self.assertFalse(w.report_button.isEnabled())
        self.assertTrue(w.bow_query_button.isEnabled())
        self.assertEqual(w.results.selected(),("matched",None))

    def test_recognized_mutex_can_be_kept_or_cleared(self):
        w=self.w
        a=analysis(("地狱火炬","大型护身符","+3 法师技能等级","+20 所有属性","+15 所有抗性"))
        w.ocr_button.click();w.ocr_workspace._recognized(a)
        self.assertTrue(any(f.key.startswith("choice_") for f,e in w.ocr_workspace._rows))
        w.ocr_workspace.apply_button.click()
        self.assertEqual(w._collect_settings().mutex,("法师技能等级",))
        w.ocr_button.click();w.ocr_workspace._recognized(a)
        for f,e in w.ocr_workspace._rows:
            if f.key.startswith("choice_"):e.clear()
        w.ocr_workspace.apply_button.click()
        self.assertEqual(w._collect_settings().mutex,())

    def test_ocr_unique_then_non_unique_tree_switch(self):
        w=self.w
        self.choose("equipment",slug="griffons-eye")
        self.assertEqual(w.current_slug,"griffons-eye")
        w.ocr_button.click()
        w.ocr_workspace._recognized(analysis(("风暴之环","戒指","+10% 快速施法","+20 生命"),
                   ("yellow","neutral","blue","blue")))
        w.ocr_workspace.apply_button.click()
        self.assertEqual(w.current_slug,"")
        self.assertIsNone(w.tree.currentItem())
        self.choose("equipment",slug="griffons-eye")
        self.assertIs(w.content_stack.currentWidget(),w.detail_page)
        self.assertEqual(w.current_mode,"equipment")

    def test_entry_point_with_real_import_not_recognition(self):
        import app
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QFileDialog
        from pathlib import Path
        if not (Path(__file__).parent/"tests/fixtures/mystery-runeword.png").is_file():
            self.skipTest("Private real OCR fixture not distributed")
        errors=[]
        def examine():
            try:
                w=next(x for x in self.app.topLevelWidgets() if isinstance(x,ui.MainWindow) and x is not self.w and x.isVisible())
                w.ocr_button.click()
                fixture=Path(__file__).parent/"tests/fixtures/mystery-runeword.png"
                with patch.object(QFileDialog,"getOpenFileName",return_value=(str(fixture),"")):
                    w.ocr_workspace.choose_button.click()
                self.assertFalse(w.ocr_workspace._image.isNull())
                self.assertTrue(w.ocr_workspace.run_button.isEnabled())
                self.assertFalse(w.ocr_workspace.apply_button.isEnabled())
                w.return_to_manual_lookup()
                self.assertIs(w.content_stack.currentWidget(),w.detail_page)
            except BaseException as exc:errors.append(exc)
            finally:
                for w in self.app.topLevelWidgets():
                    if isinstance(w,ui.MainWindow) and w is not self.w:w.close()
                self.app.quit()
        QTimer.singleShot(0,examine)
        self.assertEqual(app.main(),0)
        if errors:raise errors[0]

    def test_unknown_form_and_low_level_skill_are_not_invented(self):
        from ocr_editor import FormChoice
        w=self.w
        self.assertEqual(FormChoice("").text(),"")
        choice=FormChoice("有形")
        choice.setCurrentText("不限")
        self.assertEqual(choice.text(),"")
        w.show_necro_head_search()
        combo=w.necro_skill_combo
        candidate=combo.all_data()[0]
        w._select_first_skill(combo,{candidate:1})
        self.assertEqual(combo.currentData(),"不限")
        w._select_first_skill(combo,{candidate:3})
        self.assertEqual(combo.currentData(),candidate)

    def test_white_zero_manual_and_ocr_submit_identical(self):
        w=self.w
        w.show_bow_search("6s7")
        w.bow_socket_combo.setCurrentIndex(w.bow_socket_combo.findData(0))
        for edit in (w.bow_ed_min_edit,w.bow_ed_max_edit,w.bow_ar_min_edit,w.bow_ar_max_edit):
            edit.setText("0")
        with patch.object(w,"_launch_query") as launch:
            w.bow_query_button.click()
            manual=launch.call_args.args[0].settings
        identity=SimpleNamespace(category="白装底材",base_name="钻石弓",candidates=(),quality="白装底材")
        w.apply_ocr_result(dict(identity=identity,confirmed=True,values={"sockets":0,"enhanced_damage":0,"attack_rating":0}))
        with patch.object(w,"_launch_query") as launch:
            w.bow_query_button.click()
            ocr=launch.call_args.args[0].settings
        self.assertEqual(manual,ocr)
        self.assertEqual(ocr.sockets,(0,))
        self.assertEqual(ocr.enhanced_damage,(0,0))

    def test_required_form_must_be_explicit_before_ocr_transfer(self):
        w=self.w
        self.choose("yellow_accessory",slot="ring")
        self.add_rare("mana",60,90)
        w.ocr_button.click()
        original=w.ocr_workspace
        for base in ("宝冠","神圣铠甲","幻化之刃"):
            with self.subTest(base=base):
                identity=SimpleNamespace(category="白装底材",base_name=base,quality="白装底材",candidates=())
                with patch.object(QMessageBox,"information") as info:
                    w.apply_ocr_result(dict(identity=identity,confirmed=True,values={"sockets":4}))
                    info.assert_called_once()
                    self.assertIn("形态",info.call_args.args[1])
                self.assertIs(w.content_stack.currentWidget(),original)
                self.assertEqual(w.yellow_accessory_condition_widgets["mana"][1].text(),"60")
        # A single-form chest page and a single-form sword must reject
        # explicit contradictory OCR form, not silently route into the opposite.
        for base in ("法师之铠","幻化之刃"):
            identity=SimpleNamespace(category="白装底材",base_name=base,quality="白装底材",candidates=())
            with patch.object(QMessageBox,"information") as info:
                w.apply_ocr_result(dict(identity=identity,confirmed=True,values={"form":"无形","sockets":3}))
                info.assert_called_once()
            self.assertIs(w.content_stack.currentWidget(),original)
        helmet=SimpleNamespace(category="白装底材",base_name="宝冠",quality="白装底材",candidates=())
        w.apply_ocr_result(dict(identity=helmet,confirmed=True,values={"form":"有形"}))
        self.assertIs(w.content_stack.currentWidget(),w.helmet_page)
        with patch.object(w,"_launch_query") as launch:
            w.helmet_query_button.click()
            self.assertEqual(launch.call_args.args[0].settings.form,"有形")
        armor=SimpleNamespace(category="白装底材",base_name="神圣铠甲",quality="白装底材",candidates=())
        for form,page in (("有形",w.character_body_page),("无形",w.body_armor_page)):
            with self.subTest(form=form):
                w.apply_ocr_result(dict(identity=armor,confirmed=True,values={"sockets":4,"form":form}))
                self.assertIs(w.content_stack.currentWidget(),page)


    def test_real_workspace_default_form_is_not_confirmation(self):
        w=self.w
        w.ocr_button.click()
        a=analysis(("宝冠","防御:100","3孔"),("neutral","blue","blue"))
        # The source parser may infer a default form; the editor must not.
        self.assertEqual(next(f for f in a.base.fields if f.key=="form").status,"默认判断")
        w.ocr_workspace._recognized(a)
        form=next(edit for field,edit in w.ocr_workspace._rows if field.key=="form")
        self.assertEqual(form.text(),"")
        with patch.object(QMessageBox,"information") as info:
            w.ocr_workspace.apply_button.click()
            info.assert_called_once()
        self.assertIs(w.content_stack.currentWidget(),w.ocr_workspace)
        form.setCurrentText("有形")
        w.ocr_workspace.apply_button.click()
        self.assertIs(w.content_stack.currentWidget(),w.helmet_page)
        self.assertEqual(w.helmet_form_combo.currentData(),"有形")


    def test_unconfirmed_socket_and_inlaid_state_not_transferred(self):
        w=self.w
        w.ocr_button.click()
        a=analysis(("塔拉夏的赫拉迪姆之冠","死者面甲","防御:99"),("green","neutral","blue"))
        w.ocr_workspace._recognized(a)
        self.assertEqual(w.ocr_workspace._state_combos["drilled"].currentData(),"")
        w.ocr_workspace.apply_button.click()
        self.assertEqual(w.set_socket_combo.currentData(),"不限")
        w.ocr_button.click()
        a=analysis(("格里芬之眼","权冠","防御:200","+15% 闪电技能伤害","-20% 敌人的闪电抗性"))
        w.ocr_workspace._recognized(a)
        self.assertEqual(w.ocr_workspace._state_combos["drilled"].currentData(),"")
        self.assertEqual(w.ocr_workspace._state_combos["inlaid"].currentData(),"不限")
        w.ocr_workspace.apply_button.click()
        settings=w._collect_settings()
        self.assertNotIn("打孔",settings.states)
        self.assertEqual(settings.states.get("镶嵌"),"不限")
