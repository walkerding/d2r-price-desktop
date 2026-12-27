import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
import market_skill_aliases as m,white_specific_skills as sp,white_search_plan as plan
import bow_query as bow,claw_query as claw,druid_helm_query as dr,barbarian_helm_query as barb,dagger_query as dag,scepter_query as sce,wand_query as wand,class_offhand_query as off
import item_affixes,blue_weapon_query as blue,blue_helmet_query as bh,yellow_accessory_query as yellow,unique_skill_pools as unique,ui

class Aliases(unittest.TestCase):
 def test_every_e_word_and_scope(self):
    self.assertEqual(len(m.ROWS),26);self.assertEqual(sum(len(e) for _,_,_,e,_ in m.ROWS),29);self.assertEqual(len(m.PREFERRED),8)
    for row,f,n,e,p in m.ROWS:
        for a in e:
            with self.subTest(row=row,alias=a):
                levels=bow.staff_skills('+3'+a) if f=='sorceress' else claw.skill_levels('+3'+a) if f=='assassin' else sp.levels(f,'+3'+a)
                self.assertEqual(levels,{n:3})
                no_level=bow.staff_skills(a) if f=='sorceress' else claw.skill_levels(a) if f=='assassin' else sp.levels(f,a)
                self.assertFalse(no_level)
 def test_short_boundaries_and_translation_fix(self):
    cases={'3雷电网':{'雷电网':3},'3雷电爪':{'雷电爪':3},'3雷光卫哨':{'雷光守卫':3},'3影子战士':{'影身战士':3},'3影子大师':{'影身大师':3},'3翔龙脚':{'飞龙在天':3},'3龙摆尾':{'神龙摆尾':3},'3焰痕卫哨':{'伏地火':3},'3死亡卫哨':{'死亡守卫':3},'3雷电伤害':{},'3雷电技能':{},'3死亡印记':{},'3死亡之语':{},'3凤凰爪':{'凤凰攻击':3},'3雷光爪子':{'雷光守卫':3},'3死亡+2死亡':{}}
    for title,want in cases.items():
        with self.subTest(title=title):self.assertEqual(claw.skill_levels(title),want)
    self.assertEqual(bow.staff_skills('3连锁闪电'),{'连锁闪电':3});self.assertEqual(bow.staff_skills('3闪电技能'),{})
    self.assertEqual(sp.levels('warlock','3沸血匕首'),{'红液沸腾':3});self.assertFalse(sp.levels('warlock','3锁链项链'))
    self.assertFalse(sp.levels('warlock','3凤凰'));self.assertFalse(claw.skill_levels('3沸血'))
    for t in ('3凤凰盾','3凤凰符文之语','3凤凰伤害','3凤凰蛋','3凤凰技能','3凤尾'):
        self.assertFalse(claw.skill_levels(t),t)
    self.assertEqual(claw.skill_levels('3凤'),{'凤凰攻击':3})
    self.assertEqual(claw.skill_levels('3凤无毛符文爪，马赛克 250ED'),{'凤凰攻击':3})
    self.assertEqual(claw.skill_levels('3雷光符文爪'),{'雷光守卫':3})
    self.assertEqual(claw.skill_levels('3凤凰3雷光巨鹰爪'),{'凤凰攻击':3,'雷光守卫':3})
    self.assertEqual(sp.levels('druid','3火山狼头'),{'火山爆':3})
    self.assertEqual(sp.levels('warlock','3锁链齿缘小刀'),{'瘴气锁链':3})
    self.assertEqual(bow.staff_skills('3直闪执政官之杖'),{'闪电':3})
 def test_every_ormus_and_ocr(self):
    self.assertEqual(unique.ormus_random_skill('奥玛斯之袍 +3直闪'),'闪电')
    self.assertEqual(unique.ormus_random_skill('奥玛斯之袍 +3连闪'),'连锁闪电')
    self.assertIsNone(unique.ormus_random_skill('奥玛斯之袍 +3闪电技能'))
    self.assertNotIn('直闪',unique.mask_ormus_random_skill('奥玛斯之袍 +3直闪'))
    bases={'sorceress':next(iter(bow.STAFFS.values()))['name'],'assassin':claw.BASE_BY_CODE['7tw']['name'],'warlock':dag.BASE_BY_CODE['7kr']['name'],'paladin':next(iter(sce.BASE_BY_CODE.values()))['name'],'necromancer':next(iter(wand.BASE_BY_CODE.values()))['name'],'druid':dr.BASES[0]['name'],'barbarian':barb.BASES[0]['name']}
    for row,f,n,e,p in m.ROWS:
        for a in e:
            with self.subTest(row=row,alias=a):
                got=item_affixes.extract_base_skills(bases[f],[bases[f],'+3 '+a],base_line=0).matches
                labels=[x.definition.label for x in got if x.value==3]
                self.assertTrue(n in labels or (f=='barbarian' and any(x.startswith(n) for x in labels)),(bases[f],a,labels))
    for a,n in [('翔龙脚','飞龙在天'),('雷电网','雷电网'),('影子战士','影身战士')]:
        got=item_affixes.extract_base_skills(bases['assassin'],[bases['assassin'],'+3 '+a],base_line=0).matches
        self.assertEqual([x.definition.label for x in got if x.value==3],[n])
 def test_blue_yellow_specific_skill_and_priorities(self):
    for alias,expected in [('雷电','claw:雷电爪'),('雷电网','claw:雷电网'),('翔龙脚','claw:飞龙在天'),('影子战士','claw:影身战士'),('影子','claw:影身大师')]:
        self.assertEqual(blue._claw_staff_values('3'+alias),{expected:3})
        row=yellow.standardize_listing({'title':'符文爪 +3'+alias,'price':'1'},'weapon','爪子')
        self.assertEqual(row['staff'],{expected:3})
    self.assertEqual(blue._orb_staff_values('3连闪'),{'orb:连锁闪电':3})
    self.assertEqual(blue._orb_staff_values('3直闪'),{'orb:闪电':3})
    self.assertIn('staff:火山爆',bh._staff_values('3火山','druid'))
    for (f,n),preferred in m.PREFERRED.items():
        q=claw.ClawQuerySettings(skill_conditions=((n,3),)) if f=='assassin' else dr.DruidHelmetQuerySettings(primary_skill=n)
        terms=plan.skill_terms(q);self.assertEqual(terms[0],preferred)
        self.assertFalse(any(preferred in t and t!=preferred for t in terms));self.assertEqual(len(terms),len(set(terms)))
        if n in {'飞龙在天','伏地火'}:self.assertIn(n,terms)
    self.assertIn('电爪',plan.skill_terms(claw.ClawQuerySettings(skill_conditions=(('雷电爪',3),))))
 def test_actual_fetch_requests(self):
    q=claw.ClawQuerySettings(skill_conditions=(('雷电爪',3),),max_pages=1)
    calls=[]
    class Channel:
        def query(self,query):calls.append(query.keyword);return NS(warning=None,request_url='https://example.invalid',listings=[NS(shop_number='1',title='符文爪 3雷电 3孔',price_cny=1,url='https://example.invalid/1')],has_more=False)
    with patch.object(claw.core,'realm_for',return_value=None),patch.object(claw.core,'Fetcher',return_value=NS(fetch=lambda *_:NS(html=''))),patch.object(claw.core,'Dd373Channel',return_value=Channel()),patch.object(claw.class_offhand_query,'_dd373_card_labels',return_value={'1':['爪子','3孔']}):
        raw,errors,_,_=claw.fetch_pool(q)
    self.assertEqual(calls,list(plan.skill_terms(q)));self.assertEqual(len(raw),1);self.assertFalse(errors)
    self.assertEqual(len(claw.evaluate_rows(raw,q)['groups']['matched']),1)
class QtAlias(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
 def test_actual_start_and_ocr(self):
    w=ui.MainWindow();self.addCleanup(w.close);w.show_claw_search('7tw');w.claw_skill_editor.add_skill('雷电爪',3)
    with patch.object(w,'_launch_query') as launch:w.start_claw_query()
    settings=launch.call_args.args[0].settings;self.assertEqual(settings.skill_conditions,(('雷电爪',3),));self.assertEqual(plan.skill_terms(settings)[0],'雷电')

