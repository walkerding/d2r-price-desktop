"""V0.2.1 objective capability, editor and route regressions (offline)."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace as NS
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QTreeWidgetItemIterator, QMessageBox
import ui, core, item_capabilities as cap
import blue_weapon_query as blue, yellow_accessory_query as yellow
import claw_query as claw, selected_weapon_query as selected, wand_query as wand
import body_armor_query as body, character_body_armor_query as character
import crafted_query as crafted, ocr_query_apply as ocr

class Capabilities(unittest.TestCase):
    def test_caps_and_unions(self):
        self.assertEqual(cap.socket_cap('7ba','white'),5)
        self.assertEqual(cap.socket_cap('6sb','white'),3)
        for code in ('am5','amf','jav','tkf'):
            self.assertEqual(cap.socket_cap(code,'blue'),0,code)
        for slot in ('ring','amulet','gloves','boots','belt'):
            self.assertEqual(cap.socket_cap('','yellow',slot),0,slot)
        self.assertEqual(cap.socket_cap('7ba','blue'),4)
        self.assertEqual(cap.socket_cap('7ba','yellow'),2)
        self.assertEqual(cap.union_socket_cap(['7ba','6sb'],'white'),5)
        self.assertFalse(cap.allows_ethereal('6sb','blue'))
        self.assertTrue(cap.allows_ethereal('7cr','yellow'))
        self.assertFalse(cap.allows_ethereal('7cr','white'))
        self.assertIsNone(cap.socket_cap('unmapped','white'))
        self.assertEqual(cap.checked_settings(wand.WandQuerySettings(base_code='ywn'),['ywn'],'white').sockets,(0,))
        self.assertEqual(cap.checked_settings(character.CharacterBodyArmorQuerySettings(base_code='xtp'),['xtp'],'white').sockets,(0,3))
        self.assertEqual(cap.checked_settings(body.BodyArmorQuerySettings(),list(body.BASE_BY_CODE),'white').sockets,(0,4))

    def test_impossible_selection_vs_default(self):
        with self.assertRaises(ValueError):
            selected.evaluate_rows([],selected.SelectedWeaponQuerySettings(weapon_kind='斧',base_code='7ba',sockets=(6,)))
        selected.evaluate_rows([],selected.SelectedWeaponQuerySettings(weapon_kind='斧',base_code='7ba'))
        with self.assertRaises(ValueError):blue.evaluate_rows([],blue.BlueWeaponQuerySettings(category='标枪',sockets=1))
        with self.assertRaises(ValueError):yellow.evaluate_rows([],yellow.YellowAccessorySettings(slot='belt',sockets=1))
        with self.assertRaises(ValueError):blue.evaluate_rows([],blue.BlueWeaponQuerySettings(category='弓',form='无形'))
        with self.assertRaises(ValueError):yellow.evaluate_rows([],yellow.YellowAccessorySettings(slot='weapon',weapon_category='十字弓',form='无形'))

    def test_rows_conflict_and_unknown(self):
        s=blue.BlueWeaponQuerySettings(category='弓',base_code='6sb',sockets=3)
        result=blue.evaluate_rows([dict(title='蜘蛛弓 无形 3孔',price='1'),dict(title='蜘蛛弓 有形 3孔',price='2')],s)['groups']
        self.assertEqual(len(result['matched']),1)
        self.assertEqual(len(result['unknown']),1)
        self.assertIn('形态矛盾',result['unknown'][0]['reason'])
        row={'category':'candidate','base_code':'','sockets':None,'form':'未写'}
        cap.flag_impossible_row(row,'category',['7ba','6sb'],'white')
        self.assertEqual(row['category'],'candidate')
        row={'category':'candidate','base_code':'6sb','sockets':0,'socket_state':'task4'}
        cap.flag_impossible_row(row,'category',['6sb'],'white')
        self.assertEqual(row['category'],'unknown')

    def test_unique_and_natural_sockets(self):
        g=core.item_detail('griffons-eye')
        with self.assertRaises(ValueError):core.validate_ranges(g,{}, {'打孔':'未打孔','镶嵌':'已镶嵌'})
        for slug,count in [('blade-of-ali-baba',2),('tomb-reaver',3)]:
            d=core.item_detail(slug)
            self.assertTrue(d['socket_locked']);self.assertEqual(d['socket_capacity'],count)
            core.validate_ranges(d,{}, {'镶嵌':'已镶嵌'})
        for slug in ('titans-revenge','warshrike'):
            d=core.item_detail(slug);self.assertEqual(d['socket_capacity'],0)
            self.assertTrue({'打孔','镶嵌'}.isdisjoint({s['key'] for s in d['states']}))
            with self.assertRaises(ValueError):core.validate_ranges(d,{}, {'打孔':'已打孔'})
        with self.assertRaises(ValueError):core.validate_ranges(core.item_detail('windforce'),{}, {'形态':'无形'})

    def test_claw_and_spear_identity(self):
        for code in ('9ar','btl','clw','skr'):
            name=claw.BASE_BY_CODE[code]['name'];self.assertTrue(claw.is_low_claw(code))
            s=claw.ClawQuerySettings(base_code=code,skill_conditions=(),sockets=(0,))
            self.assertEqual(len(claw.evaluate_rows([dict(title=name+' 有形 0孔',price='1')],s)['groups']['matched']),1)
            with self.assertRaises(ValueError):
                claw.evaluate_rows([],claw.ClawQuerySettings(base_code=code,skill_conditions=((next(iter(claw.SKILL_NAMES)),3),),sockets=(0,)))
        j=blue.base_options('标枪');s=blue.base_options('长矛')
        self.assertEqual({r['d2_type'] for r in j},{'jave','ajav'})
        self.assertEqual({r['d2_type'] for r in s},{'spea','aspe'})
        self.assertTrue({r['code'] for r in j}.isdisjoint({r['code'] for r in s}))
        self.assertEqual(ocr.magic_route('女族长矛','蓝装').weapon_kind,'长矛')

    def test_crafted_backend_conflict(self):
        with self.assertRaises(ValueError):
            crafted.evaluate_rows([],crafted.CraftedSettings(slot='gloves',base_code='vgl',conditions=(crafted.CraftedCondition('mana_regen',5,8),)))

class Editor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.w=ui.MainWindow();self.w.show();self.app.processEvents();self.addCleanup(self.w.close)
    def data(self,combo):return [combo.itemData(i) for i in range(combo.count())]
    def select(self,combo,value):
        index=combo.findData(value);self.assertGreaterEqual(index,0,value);combo.setCurrentIndex(index);self.app.processEvents()
    def add_yellow(self,key):
        w=self.w
        for i in range(w.yellow_accessory_category_combo.count()):
            w.yellow_accessory_category_combo.setCurrentIndex(i)
            j=w.yellow_accessory_affix_combo.findData(key)
            if j>=0:
                w.yellow_accessory_affix_combo.setCurrentIndex(j);w.yellow_accessory_add_button.click();self.assertIn(key,w.yellow_accessory_condition_widgets);return
        self.fail(key)
    def test_editor_caps_and_form(self):
        w=self.w;w.show_selected_weapon_search('斧','7ba');self.app.processEvents()
        self.assertFalse(w.selected_base_combo.isEnabled());self.assertFalse(w.selected_socket_checks[6].isEnabled())
        w.show_selected_weapon_search('斧');self.assertTrue(w.selected_base_combo.isEnabled())
        for category in ('弓','十字弓'):
            w.show_blue_weapon(category);self.assertNotIn('无形',self.data(w.blue_weapon_form_combo));self.assertIn('有形',self.data(w.blue_weapon_form_combo))
            w.show_yellow_accessory('weapon',category);self.assertNotIn('无形',self.data(w.yellow_accessory_form_combo));self.assertIn('有形',self.data(w.yellow_accessory_form_combo))
        w.show_yellow_accessory('belt');self.assertTrue(w.yellow_accessory_socket_combo.isHidden())
        w.show_blue_weapon('标枪');self.assertFalse(any(isinstance(x,int) and x>0 for x in self.data(w.blue_weapon_socket_combo)))
        w.show_blue_weapon('长矛');self.assertIn(1,self.data(w.blue_weapon_socket_combo))
    def test_crafted_prune_preserves_normal(self):
        w=self.w;w.show_crafted('gloves');self.select(w.yellow_accessory_base_combo,'lgl')
        self.add_yellow('mana_regen');self.add_yellow('life')
        self.select(w.yellow_accessory_base_combo,'vgl')
        self.assertNotIn('mana_regen',w.yellow_accessory_condition_widgets)
        self.assertIn('life',w.yellow_accessory_condition_widgets)
        self.assertIn('法力回复',w.footer_status.text())
    def test_skill_groups_and_bow_text(self):
        w=self.w;w.show_blue_weapon('斧');self.assertNotIn('底材技能',self.data(w.blue_weapon_category_combo))
        w.show_blue_accessory('gloves');self.assertTrue(w.blue_accessory_affix_combo.currentData())
        self.assertIn('弓和十字弓技能',w.bow_amazon_skill_check.text())
    def test_unique_states_both_directions(self):
        w=self.w;w.show_item('griffons-eye');drilled=w.state_combos['打孔'];inlaid=w.state_combos['镶嵌']
        self.select(drilled,'未打孔');self.select(inlaid,'已镶嵌')
        self.assertFalse(cap.contradictory_states(drilled.currentData(),inlaid.currentData()))
        self.select(inlaid,'已镶嵌');self.select(drilled,'未打孔')
        self.assertFalse(cap.contradictory_states(drilled.currentData(),inlaid.currentData()))
        w.show_item('windforce');self.assertNotIn('形态',w.state_combos)
        w.show_item('titans-revenge');self.assertNotIn('打孔',w.state_combos);self.assertNotIn('镶嵌',w.state_combos)
        w.show_item('blade-of-ali-baba');self.assertFalse(w.state_combos['打孔'].isEnabled())
    def test_reference_real_tree(self):
        w=self.w;w.show_item('windforce')
        i=QTreeWidgetItemIterator(w.tree)
        while i.value():
            node=i.value();p=node.data(0,Qt.ItemDataRole.UserRole)
            if isinstance(p,dict) and p.get('kind')=='reference':break
            i+=1
        else:self.fail('No real reference leaf')
        w.tree.setCurrentItem(node);self.app.processEvents()
        self.assertEqual(w.current_mode,'reference');self.assertEqual(w.current_slug,'')
        self.assertIs(w.content_stack.currentWidget(),w.reference_page);self.assertFalse(w.query_button.isEnabled())
        self.assertTrue(w.open_listing_button.isHidden());self.assertIn('仅参考',w.detail_title.text())
    def test_claw_ui_and_ocr_conflict_preserve(self):
        w=self.w;w.show_claw_search('9ar');self.assertTrue(w.claw_skill_editor.isHidden());w.claw_socket_0_check.setChecked(True)
        self.assertTrue(w.claw_query_button.isEnabled())
        with patch.object(w,'_launch_query') as launch:
            w.start_claw_query();launch.assert_called_once()
        old=w.current_mode
        ident=NS(base_name='蜘蛛弓',quality='蓝装')
        with patch.object(QMessageBox,'information') as warning:
            self.assertFalse(w._apply_ocr_magic(ident,{'values':{'form':'无形','sockets':3},'confirmed':True}));warning.assert_called()
        self.assertEqual(w.current_mode,old)
    def test_exact_leaf_ocr_and_category(self):
        w=self.w
        def node(code):
            it=QTreeWidgetItemIterator(w.tree)
            while it.value():
                n=it.value();p=n.data(0,Qt.ItemDataRole.UserRole)
                if isinstance(p,dict) and p.get('kind')=='selected_weapon' and (p.get('base_code') or '')==code and p.get('weapon_kind')=='斧':return n
                it+=1
            self.fail(('tree',code))
        concrete=node('7ba');w.tree.setCurrentItem(concrete);self.app.processEvents()
        self.assertEqual(w.selected_base_combo.currentData(),'7ba');self.assertFalse(w.selected_base_combo.isEnabled())
        w.tree.setCurrentItem(node(''));self.app.processEvents()
        self.assertTrue(w.selected_base_combo.isEnabled())
        self.assertTrue(w._apply_ocr_white_base(NS(base_name='镀银斧'),{'values':{'sockets':5,'form':'有形'},'confirmed':True}))
        self.assertEqual(w.selected_base_combo.currentData(),'7ba');self.assertFalse(w.selected_base_combo.isEnabled())
