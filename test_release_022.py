"""V0.2.2 real Qt editor and explicit white skill/filter regression."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace as NS
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication,QTreeWidgetItemIterator,QMessageBox
import ui,white_form_layout as forms
import bow_query as bow,wand_query as wand,selected_weapon_query as sw
import dagger_query as dagger,claw_query as claw
import skill_ui_groups as groups
class Editor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.w=ui.MainWindow();self.w.show();self.app.processEvents();self.addCleanup(self.w.close)
    def select(self,combo,value):
        i=combo.findData(value);self.assertGreaterEqual(i,0);combo.setCurrentIndex(i);self.app.processEvents()
    def query_settings(self,method):
        with patch.object(self.w,'_launch_query') as launch:
            method();launch.assert_called_once()
            return launch.call_args.args[0].settings
    def test_single_hole_and_attributes(self):
        w=self.w;w.show_selected_weapon_search('斧','7ba');self.app.processEvents()
        combo,checks=w.white_socket_combos['selected']
        self.assertEqual([combo.itemData(i) for i in range(combo.count())],[None,0,1,2,3,4,5])
        self.assertTrue(all(box.isHidden() for _,box in checks))
        self.assertEqual(self.query_settings(w.start_selected_weapon_query).sockets,(0,1,2,3,4,5))
        self.select(combo,0);lo,hi=w.white_extra_inputs['selected']['enhanced_durability'];lo.setText('9');hi.setText('11')
        result=self.query_settings(w.start_selected_weapon_query)
        self.assertEqual(result.sockets,(0,));self.assertEqual(result.enhanced_durability,(9,11))
        w.show_selected_weapon_search('斧');self.assertIsNone(combo.currentData());self.assertEqual(lo.text(),'')
    def test_ocr_holes_and_new_attrs(self):
        w=self.w
        for n in (0,5):
            self.assertTrue(w._apply_ocr_white_base(NS(base_name='镀银斧'),{'confirmed':True,'values':{'form':'有形','sockets':n,'enhanced_durability':10}}))
            self.assertEqual(w.white_socket_combos['selected'][0].currentData(),n)
            self.assertEqual(self.query_settings(w.start_selected_weapon_query).enhanced_durability,(10,10))
    def test_forms_and_durability(self):
        w=self.w
        for code in ('amb','amc'):
            w.show_bow_search(code);self.app.processEvents()
            self.assertFalse(w.bow_form_combo.model().item(w.bow_form_combo.findData('无形')).isEnabled())
            self.assertFalse(w.white_extra_inputs['bow']['enhanced_durability'][0].isEnabled())
            self.assertIn('别名',w.detail_meta.text())
        w.show_bow_search('8ws',staff=True);self.app.processEvents()
        self.assertTrue(w.bow_form_combo.model().item(w.bow_form_combo.findData('无形')).isEnabled())
        self.assertTrue(w.white_extra_inputs['bow']['enhanced_durability'][0].isEnabled())
        self.select(w.bow_form_combo,'无形');self.assertEqual(self.query_settings(w.start_bow_query).form,'无形')
        w.show_selected_weapon_search('剑','7cr')
        self.assertFalse(w.selected_form_combo.model().item(w.selected_form_combo.findData('无形')).isEnabled())
        self.assertFalse(w.white_extra_inputs['selected']['enhanced_durability'][0].isEnabled())
    def test_dagger_exact_leaves(self):
        w=self.w;it=QTreeWidgetItemIterator(w.tree);got={}
        while it.value():
            item=it.value();data=item.data(0,Qt.ItemDataRole.UserRole)
            if isinstance(data,dict) and data.get('kind')=='dagger_skill' and data.get('base_code'):got[data['base_code']]=item
            it+=1
        self.assertEqual(set(got),set(dagger.USEFUL_CODES))
        for code,item in got.items():
            w.tree.setCurrentItem(item);self.app.processEvents()
            self.assertEqual(w.dagger_base_combo.currentData(),code);self.assertFalse(w.dagger_base_combo.isEnabled())
            self.select(w.white_socket_combos['dagger'][0],3)
            self.assertEqual(self.query_settings(w.start_dagger_query).sockets,(3,))
    def test_staff_and_claw_manual_add(self):
        w=self.w;w.show_bow_search('8ws',staff=True)
        for editor,skill in ((w.staff_panel,'附魔'),):
            self.select(editor.group_combo,groups.group_for(skill));self.select(editor.combo,skill)
            editor.combo.activated.emit(editor.combo.currentIndex())
            self.assertEqual(editor.conditions(),())
            editor.add_button.click();self.assertEqual(editor.conditions(),((skill,3),))
        w.show_claw_search('7tw');ed=w.claw_skill_editor
        self.select(ed.group_combo,groups.group_for('凤凰攻击'));self.select(ed.combo,'凤凰攻击')
        ed.combo.activated.emit(ed.combo.currentIndex());self.assertEqual(ed.conditions(),())
        ed.add_button.click();self.assertEqual(ed.conditions(),(('凤凰攻击',3),))
        w.show_claw_search('9ar');self.assertTrue(ed.isHidden())
    def test_other_skill_groups(self):
        w=self.w;w.show_item('ormus-robes');c=w.mutex_combos[0]
        self.assertEqual(len(c.all_data()),25)
        self.select(c.group_combo,'冰系')
        self.assertNotIn('火球',[x.get('name') for x in (c.itemData(i) for i in range(c.count())) if isinstance(x,dict)])
        self.assertTrue(c.select_name('暴风雪'));self.assertEqual(w._collect_settings().mutex,('暴风雪',))
        w.show_druid_helmet_search();self.assertEqual(len(w.druid_skill_combo.all_data()),30);self.assertTrue(w.druid_skill_combo.select_data('飓风'))
        w.show_necro_head_search();self.assertEqual(len(w.necro_skill_combo.all_data()),30)
        w.show_warlock_book_search();self.assertEqual(len(w.warlock_skill_combo.all_data()),30)
        self.assertTrue(w.warlock_skill_combo.select_data('深渊'))
        self.assertEqual(w.warlock_skill_group_combo.currentData(),'混沌秘法')
    def test_blue_yellow_staff_groups(self):
        w=self.w
        for quality in ('blue','yellow'):
            if quality=='blue':
                w.show_blue_weapon('法球');cat=w.blue_weapon_category_combo;tree=w.blue_weapon_claw_tree_combo;affix=w.blue_weapon_affix_combo;add=w.blue_weapon_add_button;widgets=w.blue_weapon_condition_widgets
            else:
                w.show_yellow_accessory('weapon','法球');cat=w.yellow_accessory_category_combo;tree=w.yellow_accessory_claw_tree_combo;affix=w.yellow_accessory_affix_combo;add=w.yellow_accessory_add_button;widgets=w.yellow_accessory_condition_widgets
            self.select(cat,'底材技能');self.select(tree,'闪电系');self.assertEqual(affix.findData('orb:火球'),-1)
            self.select(affix,'orb:连锁闪电');self.assertNotIn('orb:连锁闪电',widgets);add.click();self.assertIn('orb:连锁闪电',widgets)

class Engine(unittest.TestCase):
    def test_explicit_durability(self):
        titles=['镀银斧 有形 5孔 10%耐久','镀银斧 有形 5孔 5%耐久','镀银斧 有形 5孔 耐久30/30']
        result=sw.evaluate_rows([{'title':t,'price':'1'} for t in titles],sw.SelectedWeaponQuerySettings(weapon_kind='斧',base_code='7ba',sockets=(5,),enhanced_durability=(9,11)))
        self.assertEqual([len(result['groups'][k]) for k in ('matched','outside','unknown')],[1,1,1])
    def test_attribute_parser_boundaries(self):
        from white_base_attributes import populate
        for text,expected in (("增强耐久:115",None),("增强耐久:15",15),("耐久30/30",None),("10%耐久",10)):
            row={"title":text};populate(row,("enhanced_durability",));self.assertEqual(row["enhanced_durability"],expected,text)
        row={"title":"增强伤害:15% AR+3"};populate(row,("enhanced_damage","attack_rating"))
        self.assertEqual((row["enhanced_damage"],row["attack_rating"]),(15,3))
    def test_helmet_socket_explicit(self):
        import helmet_query
        for title,group in (("宝冠 有形 0孔","matched"),("宝冠 有形 无孔","matched"),("宝冠 有形 未打孔","matched"),("宝冠 有形 任务3孔","matched"),("宝冠 有形 任务6孔","unknown"),("宝冠 有形","unknown")):
            result=helmet_query.evaluate_rows([dict(title=title,price="1")],helmet_query.HelmetQuerySettings(base_code="urn",form="有形",sockets=0))
            self.assertEqual(len(result["groups"][group]),1,title)
    def test_explicit_staff_form(self):
        rows=[dict(title=f'战杖 6孔 {f} 3附魔',price='1') for f in ('无形','有形','')]
        r=bow.evaluate_rows(rows,bow.BowQuerySettings(staff=True,base_code='wst',sockets=(6,),skill_conditions=(('附魔',3),),form='无形'))
        self.assertEqual([len(r['groups'][k]) for k in ('matched','outside','unknown')],[1,1,1])
