"""Former white reference leaves: precise name search, offline Qt and routing."""
from collections import Counter
from types import SimpleNamespace as NS
from time import monotonic,sleep
from unittest import TestCase
from unittest.mock import patch
import core
import white_reference_query as q
from d2rprice.channels.dd373.urls import build_list_url
from PySide6.QtWidgets import QApplication,QTreeWidgetItemIterator
from PySide6.QtCore import Qt
import ui

class QueryTests(TestCase):
 def groups(self,code,title,labels=()):
  return q.evaluate_rows([{'title':title,'price':'1','dd373_labels':list(labels)}],q.WhiteReferenceSettings(code))['groups']
 def test_name_scope_and_all_translations(self):
  self.assertEqual(Counter(q.ALL[c]['weapon_kind'] for c in q.OPEN_CODES),{'斧':28,'剑':36,'钉头锤':23,'长矛':16,'长柄武器':11,'匕首':6})
  count=0
  for code in sorted(q.OPEN_CODES):
   b=q.ALL[code];terms=q.terms_for_code(code);self.assertIn(b['name'],terms);self.assertEqual(len(terms),len(set(map(q.normalize,terms))))
   for term in terms:
    with self.subTest(code=code,term=term):
     self.assertEqual(len(self.groups(code,f'白色底材 {term} 无孔',[b['weapon_kind']])['matched']),1);count+=1
  self.assertGreaterEqual(count,432)
  self.assertIn('斧',q.terms_for_code('axe'));self.assertIn('矛',q.terms_for_code('spr'));self.assertIn('Large Axe',q.terms_for_code('lax'))
  self.assertNotIn('巨斧',q.terms_for_code('lax'));self.assertRaises(ValueError,q.terms_for_code,'7wa')
 def test_no_false_same_category_names(self):
  for code in q.OPEN_CODES:
   b=q.ALL[code]
   for other in q.ALL.values():
    if other['code']==code or other['weapon_kind']!=b['weapon_kind']:continue
    with self.subTest(code=code,other=other['code']):
     self.assertFalse(self.groups(code,'白色底材 '+other['name']+' 无孔',[b['weapon_kind']])['matched'])
 def test_explicit_invalid_or_uncertain(self):
  for title in ('蓝色斧','暗金斧','黄装 斧','白色斧类','3斧技能','剑和斧任选','斧 6孔','斧 已完成成品','斧子3孔','斧头3孔','套装斧','绿装斧','斧 已做精神符文之语','斧 已经做成符文之语'):
   with self.subTest(title=title):self.assertFalse(self.groups('axe',title,['斧'])['matched'])
  for labels in (['蓝色魔法装备'],['亮金装备'],['剑']):
   with self.subTest(labels=labels):self.assertFalse(self.groups('axe','斧',labels)['matched'])
  self.assertTrue(self.groups('axe','普通斧 配送',['斧'])['matched'])
  self.assertTrue(self.groups('axe','白色斧底材',['斧'])['matched'])
  self.assertTrue(self.groups('axe','无形斧底材做死亡',['斧'])['matched'])
  row=self.groups('axe','斧',['斧'])['matched'][0];self.assertIsNone(row['actual_sockets']);self.assertEqual(row['socket_evidence'],'unknown')
 def test_pages_dedup_errors_and_cancel(self):
  calls=[]
  class Fetcher:
   def __init__(self,*a,**kw):pass
   def fetch(self,*a,**kw):return NS(html='')
  class Channel:
   def __init__(self,*a):pass
   def attached_filter_options(self,request,title):return {'斧':'group$option'}
   def query(self,request):
    calls.append(request)
    warning=core.WARNING_RATE_LIMITED if len(calls)==3 else ''
    return NS(warning=warning,request_url=build_list_url(request),has_more=request.page==1,listings=[NS(shop_number='one',title='大斧 3孔',price_cny=1,url='https://example.invalid/one')])
  settings=q.WhiteReferenceSettings(base_code='lax',season='非赛季',version='术士君临',mode='普通')
  with patch.object(core,'Fetcher',Fetcher),patch.object(core,'Dd373Channel',Channel):
   result=q.run_query(settings)
   self.assertEqual(len(result['groups']['matched']),1);self.assertTrue(result['verification_required']);self.assertEqual(len(calls),3)
   self.assertEqual([x.page for x in calls],[1,2,1]);self.assertEqual([x.keyword for x in calls],['大斧','大斧','Large Axe'])
   self.assertTrue(all(x.type_id=='tk989m' and x.sub_type_id=='u0u8cn' and x.realm.season=='非赛季' and 'hbq9n0-f3cjxb' in build_list_url(x) for x in calls))
   result=q.run_query(settings,cancelled=lambda:True);self.assertTrue(result['cancelled']);self.assertEqual(len(calls),3)

class QtNameLookup(TestCase):
 @classmethod
 def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
 def test_every_real_new_leaf_submits_and_returns(self):
  w=ui.MainWindow();calls=[];classes=[]
  class Fetcher:
   def __init__(self,*a,**kw):pass
   def fetch(self,*a,**kw):return NS(html='')
  class Channel:
   def __init__(self,*a):pass
   def attached_filter_options(self,request,title):classes.append((request.type_id,request.sub_type_id,request.realm.season));return {}
   def query(self,request):
    calls.append(request);b=q.ALL[w.white_reference_code]
    return NS(warning='',request_url=build_list_url(request),has_more=False,listings=[NS(shop_number='one',title=b['name']+' 无孔',price_cny=20,url='https://example.invalid/one')])
  try:
   leaves=[];refs=[];i=QTreeWidgetItemIterator(w.tree)
   while i.value():
    n=i.value();p=n.data(0,Qt.ItemDataRole.UserRole)
    if isinstance(p,dict):
     if p.get('kind')=='white_reference':leaves.append(n)
     elif p.get('kind')=='reference':refs.append(n)
    i+=1
   self.assertEqual(len(leaves),120);self.assertEqual(len(refs),4)
   with patch.object(core,'Fetcher',Fetcher),patch.object(core,'Dd373Channel',Channel):
    for n in leaves:
     code=n.data(0,Qt.ItemDataRole.UserRole)['base_code']
     with self.subTest(code=code):
      w.tree.setCurrentItem(n);self.app.processEvents();self.assertEqual(w.white_reference_code,code)
      self.assertIs(w.content_stack.currentWidget(),w.white_reference_page);self.assertTrue(w.white_reference_query_button.isEnabled())
      self.assertTrue(all(t in w.white_reference_terms.text() for t in q.terms_for_code(code)))
      start=len(calls);w.white_reference_query_button.click();until=monotonic()+5
      while w.queries.busy and monotonic()<until:self.app.processEvents();sleep(.005)
      self.app.processEvents();self.assertFalse(w.queries.busy);self.assertEqual(len(w.current_result['groups']['matched']),1)
      actual=calls[start:];self.assertEqual([x.keyword for x in actual],list(q.terms_for_code(code)));self.assertTrue(all(x.type_id=='tk989m' and x.sub_type_id=='u0u8cn' and x.realm.season==w.realm_combo.currentData()['season'] for x in actual))
      self.assertTrue(w.report_button.isEnabled());self.assertEqual(w._report_settings.base_code,code)
      w.show_detail_view();self.assertIs(w.content_stack.currentWidget(),w.white_reference_page)
   self.assertEqual(len(classes),120)
  finally:
   if w.queries.busy:w._discard_query();w.worker.wait(5000);self.app.processEvents()
   w.close()
