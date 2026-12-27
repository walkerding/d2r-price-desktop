import unittest
from dataclasses import replace
import socket_evidence as ev
import dagger_query as d
import scepter_query as s
import character_body_armor_query as ch
import result_format
import blue_weapon_query as bw
import yellow_accessory_query as yw

class SocketEvidenceTests(unittest.TestCase):
    def test_parser(self):
        self.assertIsNone(ev.parse('未注明')['current'])
        self.assertEqual(ev.parse('已打孔')['source'],'drilled_unknown')
        self.assertEqual(ev.parse('任务2孔')['current'],0)
        self.assertEqual(ev.parse('任务2孔')['task'],2)
        self.assertEqual(ev.parse('18孔')['actual'],18)
        self.assertTrue(ev.parse('天然3孔 任务4孔')['conflict'])
        self.assertTrue(ev.parse('3孔 2孔')['conflict'])
        self.assertEqual(ev.parse('未注明',['3孔'])['source'],'label')
        self.assertTrue(ev.parse('3孔',['2孔'])['conflict'])
    def test_dagger_modes(self):
        rows=[dict(title='牙刃刀 有形 3深渊 '+suffix,price='1') for suffix in ('','0孔','任务3孔','3孔','已打孔','3孔 2孔')]
        cfg=d.DaggerQuerySettings(sockets=(0,3),socket_unrestricted=True,skill_conditions=(('深渊',3),))
        r=d.evaluate_rows(rows,cfg)['groups']
        self.assertEqual(len(r['matched']),5)
        self.assertEqual(len(r['unknown']),1)
        unset=next(x for x in r['matched'] if x['socket_evidence']=='unknown')
        self.assertIsNone(unset['actual_sockets'])
        self.assertIn('0孔（未注明',result_format.describe_row(unset)[1])
        r=d.evaluate_rows(rows,replace(cfg,sockets=(0,),socket_unrestricted=False))['groups']
        self.assertEqual(len(r['matched']),2)
        r=d.evaluate_rows(rows,replace(cfg,sockets=(3,),socket_unrestricted=False))['groups']
        self.assertEqual(len(r['matched']),1)
        self.assertEqual(r['matched'][0]['socket_current'],3)
    def test_scepter_unlimited_exact_case_and_unwritten_identity(self):
        cfg=s.ScepterQuerySettings(base_code='wsp',sockets=(0,4,5),socket_unrestricted=True,skill_conditions=(('天堂之拳',3),))
        raw=dict(title='3天堂之拳，战争权杖',price='1')
        r=s.evaluate_rows([raw],cfg)['groups'];self.assertEqual(len(r['matched']),1)
        self.assertIsNone(r['matched'][0]['socket_current'])
        self.assertEqual(len(s.evaluate_rows([raw],replace(cfg,sockets=(5,),socket_unrestricted=False))['groups']['unknown']),1)
        raw=dict(title='3天泉 5孔 权杖',price='1',dd373_labels=['权杖'])
        self.assertEqual(s.standardize_listing(raw)['base_code'],'')
        r=s.evaluate_rows([raw],replace(cfg,base_code=''))['groups']
        self.assertEqual(len(r['matched']),1)
        self.assertEqual(r['matched'][0]['base_code'],'')
        r=s.evaluate_rows([raw],cfg)['groups'];self.assertEqual(len(r['unknown']),1)
    def test_explicit_5_platform_tag(self):
        cfg=s.ScepterQuerySettings(base_code='wsp',sockets=(5,),socket_unrestricted=False,skill_conditions=(('天堂之拳',3),))
        raw=dict(title='3天堂之拳，战争权杖',price='1',dd373_labels=['权杖','5孔'])
        r=s.evaluate_rows([raw],cfg)['groups'];self.assertEqual(len(r['matched']),1)
        self.assertEqual(r['matched'][0]['socket_evidence'],'label')
        raw['title']+=' 3孔'
        r=s.evaluate_rows([raw],cfg)['groups'];self.assertEqual(len(r['unknown']),1)
    def test_armor_task_vs_actual(self):
        cfg=ch.CharacterBodyArmorQuerySettings(sockets=(0,),socket_unrestricted=False)
        raw=dict(title='灰幕寿衣 有形 500防 任务3孔',price='1')
        r=ch.evaluate_rows([raw],cfg)['groups'];self.assertEqual(len(r['matched']),1)
        r=ch.evaluate_rows([raw],replace(cfg,sockets=(3,)))['groups'];self.assertEqual(len(r['outside']),1)
    def test_magic_task_and_conflicting(self):
        cfg=bw.BlueWeaponQuerySettings(category='剑',sockets=0)
        raw=dict(title='水晶剑 任务2孔 +3战斗命令',price='1')
        rows=bw.evaluate_rows([raw],cfg)['groups']
        self.assertEqual(len(rows['matched']),1)
        rows=bw.evaluate_rows([raw],replace(cfg,sockets=2))['groups']
        self.assertEqual(len(rows['outside']),1)
        raw['title']='水晶剑 1孔 2孔 +3战斗命令'
        rows=bw.evaluate_rows([raw],replace(cfg,sockets=None))['groups']
        self.assertFalse(rows['matched'])
