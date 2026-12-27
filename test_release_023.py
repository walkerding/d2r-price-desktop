"""V0.2.3 UI templates, explicit innate skills and optional white armour query fields."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
from PySide6.QtCore import Qt,QPoint
from PySide6.QtWidgets import QApplication,QTreeWidgetItemIterator,QComboBox
import ui,white_specific_skills as skills,dagger_query as d,scepter_query as s,small_scepter_query as sm,barbarian_helm_query as bh
import class_offhand_query as co,white_armor_attributes as aa,white_form_layout as wf,item_affixes as aff
from result_criteria import criteria

class Backend(unittest.TestCase):
    def test_aliases(self):
        self.assertEqual(skills.levels('warlock','+3鲜血沸腾 +2末日浩劫 +1咒术：净化'),{'红液沸腾':3,'末日':2,'咒术: 净化':1})
        self.assertEqual(skills.levels('paladin','3BH 2CONC 1圣光球'),{'祝福之锤':3,'专注':2,'圣光弹':1})
        self.assertEqual(skills.levels('barbarian','3BO 2BC 1FI'),{'战斗命令':3,'战斗指挥':2,'寻找物品':1})
        self.assertEqual(skills.levels('barbarian','3BO 2BO'),{})
        self.assertNotIn('力量',skills.levels('paladin','+3力量'))
    def test_dagger_generic_and_curated(self):
        title=d.BASE_BY_CODE['7kr']['name']
        rows=[dict(title=f'{title} 有形 3孔 {t}',price='1') for t in ('3鲜血沸腾 2末日浩劫','3鲜血沸腾 1末日浩劫','3鲜血沸腾')]
        r=d.evaluate_rows(rows,d.DaggerQuerySettings(sockets=(3,),skill_conditions=(('红液沸腾',3),('末日',2))))['groups']
        self.assertEqual([len(r[g]) for g in ('matched','outside','unknown')],[1,1,1])
        excluded=d.ALL_DAGGERS[d.EXCLUDED_CODES[0]]['name']
        r=d.evaluate_rows([dict(title=f'{excluded} 0孔 3鲜血沸腾',price='1')],d.DaggerQuerySettings(sockets=(0,),skill_conditions=(('红液沸腾',3),)))['groups'];self.assertFalse(r['matched'])
    def test_paladin_both(self):
        for module,settings_cls in ((s,s.ScepterQuerySettings),(sm,sm.SmallScepterQuerySettings)):
            base=next(iter(module.BASE_BY_CODE.values()))['name'];row=dict(title=base+' 有形 0孔 +3狂热 +2救赎',price='1')
            r=module.evaluate_rows([row],settings_cls(sockets=(0,),skill_conditions=(('狂热',3),('救赎',2))))['groups'];self.assertEqual(len(r['matched']),1)
    def test_barb_bo_optional(self):
        base=bh.BASES[0]['name'];rows=[dict(title=base+' 0孔 +3旋风 +2战斗指挥',price='1')]
        opt=bh.BarbarianHelmetQuerySettings(require_bo=False,skill_conditions=(('旋风斩',3),('战斗指挥',2)))
        self.assertEqual(len(bh.evaluate_rows(rows,opt)['groups']['matched']),1)
        required=bh.BarbarianHelmetQuerySettings(require_bo=True,skill_conditions=(('旋风斩',3),))
        self.assertFalse(bh.evaluate_rows(rows,required)['groups']['matched'])
        self.assertTrue(bh.evaluate_rows([dict(title=base+' 0孔 3BO 2BO +3旋风',price='1')],required)['groups']['unknown'])
        with self.assertRaises(ValueError):bh.evaluate_rows([],bh.BarbarianHelmetQuerySettings(require_bo=True,skill_conditions=(('旋风斩',3),('战斗指挥',2),('寻找物品',1))))
    def test_armor_attributes(self):
        row={'title':'颚骨帽 14防御 15ED 12DUR'}
        aa.populate(row);self.assertEqual((row['defense'],row['enhanced_defense'],row['enhanced_durability']),(14,15,12))
        row={'title':'颚骨帽 耐久度: 12/20'};aa.populate(row);self.assertIsNone(row['enhanced_durability'])
        title=bh.BASES[0]['name'];rows=[dict(title=f'{title} 有形 0孔 3BO 14防御 {suffix}',price='1') for suffix in ('12DUR','9DUR','耐久度:12/20')]
        r=bh.evaluate_rows(rows,bh.BarbarianHelmetQuerySettings(defense=(14,14),enhanced_durability=(12,12),skill_conditions=()))['groups']
        self.assertEqual([len(r[g]) for g in ('matched','outside','unknown')],[1,1,1])
    def test_criteria(self):
        summary=criteria(d.DaggerQuerySettings(skill_conditions=(('末日',2),)))[1]
        self.assertIn('末日',summary);self.assertNotIn('深渊',summary)
        self.assertIn('基础3BO',criteria(bh.BarbarianHelmetQuerySettings(skill_conditions=()))[1])
        self.assertNotIn('基础3BO',criteria(bh.BarbarianHelmetQuerySettings(require_bo=False,skill_conditions=()))[1])

class UI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):self.w=ui.MainWindow();self.w.resize(1360,900);self.w.show();self.app.processEvents();self.addCleanup(self.w.close)
    def test_skill_explicit_add_and_submit(self):
        self.w.show_dagger_search();ed=self.w.dagger_skill_editor
        ed.group_combo.setCurrentIndex(ed.group_combo.findData('恶魔契约'));ed.combo.setCurrentIndex(ed.combo.findData('红液沸腾'))
        self.assertFalse(ed.rows);ed.add_button.click();self.assertEqual(ed.conditions(),(('红液沸腾',3),))
        with patch.object(self.w,'_launch_query') as launch:self.w.start_dagger_query();self.assertEqual(launch.call_args.args[0].settings.skill_conditions,(('红液沸腾',3),))
    def test_unlimited_leaf(self):
        it=QTreeWidgetItemIterator(self.w.tree);found=[]
        while it.value():
            n=it.value();p=n.data(0,Qt.ItemDataRole.UserRole)
            if isinstance(p,dict) and p.get('kind') in {'dagger_skill','wand_skill','scepter_skill','small_scepter'} and n.text(0)=='不限':
                self.assertEqual(n.parent().child(0),n);self.assertEqual(p.get('base_code'),'');self.assertIsNone(n.parent().data(0,Qt.ItemDataRole.UserRole));found.append(p['kind'])
            it+=1
        self.assertEqual(set(found),{'dagger_skill','wand_skill','scepter_skill','small_scepter'})
    def test_claw_exact_leaf_lock(self):
        it=QTreeWidgetItemIterator(self.w.tree);exact=[];unlimited=None
        while it.value():
            n=it.value();p=n.data(0,Qt.ItemDataRole.UserRole)
            if isinstance(p,dict) and p.get('kind')=='claw_skill':
                if p.get('base_code'):exact.append((n,p['base_code']))
                else:unlimited=n
            it+=1
        self.assertEqual(len(exact),12);self.assertIsNotNone(unlimited)
        for n,code in exact:
            self.w.tree.setCurrentItem(n);self.app.processEvents()
            self.assertEqual(self.w.claw_base_combo.currentData(),code)
            self.assertFalse(self.w.claw_base_combo.isEnabled())
        self.w.tree.setCurrentItem(unlimited);self.app.processEvents()
        self.assertTrue(self.w.claw_base_combo.isEnabled())
    def test_ocr_alias(self):
        name=d.BASE_BY_CODE['7kr']['name']
        payload={'confirmed':True,'values':{'form':'有形','sockets':3,'base_skill:staff_skill:warlock_dagger:鲜血沸腾':3,'base_skill:staff_skill:warlock_dagger:符徽: 死亡':2}}
        self.assertTrue(self.w._apply_ocr_white_base(NS(base_name=name),payload))
        self.assertEqual(dict(self.w.dagger_skill_editor.conditions()),{'红液沸腾':3,'符徽: 死亡':2})
    def test_width_templates(self):
        for fun,p in [('show_dagger_search','dagger'),('show_scepter_search','scepter'),('show_barbarian_helmet_search','barbarian'),('show_necro_head_search','necro'),('show_body_armor_search','body')]:
            getattr(self.w,fun)();self.app.processEvents()
            for q in wf.page_for(self.w,p).findChildren(QComboBox):
                if q.isVisible():self.assertEqual(q.width(),220,(fun,q.currentText(),q.width()))
        # Verify actual left edge as well as width; fixed-size controls can
        # still be spaced across the whole form by Qt stretch factors.
        self.w.show_bow_search('8ws');self.app.processEvents()
        page=self.w.bow_page
        xs=[q.mapTo(page,QPoint(0,0)).x() for q in (self.w.bow_ed_min_edit,self.w.bow_socket_combo,self.w.bow_form_combo)]
        self.assertLessEqual(max(xs)-min(xs),4,xs)
        self.w.show_item('ormus-robes');self.app.processEvents()
        self.assertTrue(all(q.maximumWidth()<=220 for q in self.w.detail_fields.findChildren(QComboBox)))
    def test_armor_submit(self):
        self.w.show_barbarian_helmet_search()
        lo,hi=self.w.white_extra_inputs['barbarian']['defense'];lo.setText('14');hi.setText('20')
        lo,hi=self.w.white_extra_inputs['barbarian']['enhanced_durability'];lo.setText('10');hi.setText('15')
        with patch.object(self.w,'_launch_query') as launch:
            self.w.start_barbarian_helmet_query();cfg=launch.call_args.args[0].settings
            self.assertEqual(cfg.defense,(14,20));self.assertEqual(cfg.enhanced_durability,(10,15))
        self.w.show_barbarian_helmet_search();self.assertFalse(lo.text());self.assertTrue(self.w.barbarian_bo_check.isChecked())
