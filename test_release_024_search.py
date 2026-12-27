"""V0.2.4 offline search planning, identity and scope acceptance."""
import unittest
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest.mock import patch

import core
import white_search_plan as plan
import claw_query as c
import dagger_query as d
import scepter_query as s
import barbarian_helm_query as b
import druid_helm_query as dr
import helmet_query as h
from d2rprice.channels.dd373.urls import build_list_url

class SearchPlanTests(unittest.TestCase):
    def test_selected_skill_instead_of_base(self):
        cfg=s.ScepterQuerySettings(base_code='wsp',skill_conditions=(('天堂之拳',3),))
        terms=plan.terms(cfg,('战争权杖','征戰權杖'))
        self.assertIn('天泉',terms)
        self.assertIn('天拳',terms)
        self.assertIn('天堂之拳',terms)
        self.assertNotIn('战争权杖',terms)
        self.assertTrue(all(not any(ch.isdigit() for ch in t) for t in terms))
        self.assertIn('战争权杖',plan.terms(replace(cfg,search_mode='full'),('战争权杖',)))
        self.assertIn('天拳',plan.terms(replace(cfg,search_mode='full'),('战争权杖',)))
    def test_and_selects_one_anchor(self):
        cfg=d.DaggerQuerySettings(skill_conditions=(('深渊',3),('瘴气锁链',2)))
        self.assertIn('深渊',plan.skill_terms(cfg))
        self.assertNotIn('瘴气锁链',plan.skill_terms(cfg))
        self.assertEqual(plan.terms(replace(cfg,skill_conditions=()),('短刀',)),('短刀',))
    def test_bo_and_other_conditions(self):
        cfg=b.BarbarianHelmetQuerySettings(require_bo=True,skill_conditions=(('寻找物品',1),))
        self.assertIn('BO',plan.skill_terms(cfg))
        self.assertNotIn('BO',plan.skill_terms(replace(cfg,require_bo=False)))
        self.assertEqual(plan.helm_terms(replace(cfg,search_mode='full')),())
    def test_mock_fast_pages_dedup_and_stop(self):
        calls=[]
        class Fetcher:
            def __init__(self,*a,**kw):pass
            def fetch(self,url):return NS(html='')
        class Channel:
            def __init__(self,*a,**kw):pass
            def attached_filter_options(self,q,title):
                return {'爪子':'weapon$claw','有形':'form$material','3孔':'socket$3'}
            def query(self,q):
                calls.append(q)
                row=NS(title='剪咬手推剑 3凤凰攻击 3孔 有形',price_cny='1',url='mock://one',shop_number='same-shop')
                return NS(listings=[row],warning='',has_more=q.page==1,request_url=build_list_url(q),total_count=21)
        cfg=c.ClawQuerySettings(skill_conditions=(('凤凰攻击',3),),sockets=(3,),form='有形',season='非赛季',mode='普通',version='术士君临')
        with patch.object(core,'Fetcher',Fetcher),patch.object(core,'Dd373Channel',Channel):
            rows,errors,verify,url=c.fetch_pool(cfg)
            self.assertEqual(len(rows),1)
            self.assertFalse(errors)
            self.assertTrue(any(q.page==2 for q in calls))
            self.assertEqual(set(q.keyword for q in calls),set(plan.skill_terms(cfg)))
            self.assertTrue(all('weapon$claw' in q.attach_property and 'form$material' in q.attach_property for q in calls))
            calls.clear()
            rows,errors,verify,url=c.fetch_pool(cfg,cancelled=lambda:bool(calls))
            self.assertEqual(len(calls),1)
            class Waf(Channel):
                def query(self,q):
                    calls.append(q)
                    return NS(listings=[],warning=core.WARNING_RATE_LIMITED,has_more=False,request_url='mock://waf')
            calls.clear()
            with patch.object(core,'Dd373Channel',Waf):
                rows,errors,verify,url=c.fetch_pool(cfg)
            self.assertTrue(verify)
            self.assertEqual(len(calls),1)
    def test_occupation_helmet_form_and_terms(self):
        for mod,cfg in [(b,b.BarbarianHelmetQuerySettings(form='有形')), (dr,dr.DruidHelmetQuerySettings(form='不限',primary_skill='狼怒'))]:
            with self.subTest(mod=mod.__name__),patch.object(h,'fetch_helmet_pool',return_value=([],[],False,'')) as get:
                mod.run_query(cfg)
                transferred=get.call_args.args[0]
                self.assertEqual(transferred.form,cfg.form)
                self.assertTrue(transferred.keyword_terms)
