"""Offline Qt regression with actual Ormus core query and URL generation."""
from threading import Event
from time import monotonic, sleep
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
import core, ui
from d2rprice.channels.dd373.urls import build_list_url

class RealmLifecycle(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
    def setUp(self):
        self.w=ui.MainWindow(); self.w.show_item("ormus-robes")
        self.ready,self.release=Event(),Event();self.calls=[]
        self.addCleanup(self.cleanup)
    def cleanup(self):
        self.release.set()
        if self.w.queries.busy:
            self.w._discard_query();self.w.worker.wait(4000);self.app.processEvents()
        self.w.close()
    def realm(self,season):
        for i in range(self.w.realm_combo.count()):
            r=self.w.realm_combo.itemData(i)
            if (r["season"],r["version"],r["mode"])==(season,"术士君临","普通"):
                self.w.realm_combo.setCurrentIndex(i);return
        self.fail(season)
    def channel(self):
        case=self
        class FakeChannel:
            def __init__(self,fetcher):pass
            def query(self,q):
                case.calls.append((q.realm.season,q.keyword,q.page,build_list_url(q)))
                if len(case.calls)==2:case.ready.set();case.release.wait(4)
                marker='S' if q.realm.season=='新赛季' else 'N'
                listing=NS(shop_number=marker,title="奥玛斯之袍 15冰伤 15火伤 15电伤",price_cny=11 if marker=="S" else 22,url=f"https://example.invalid/{marker}")
                return NS(warning=None,listings=[listing],has_more=False,request_url=build_list_url(q))
        return FakeChannel
    def wait_idle(self):
        limit=monotonic()+5
        while self.w.queries.busy and monotonic()<limit:self.app.processEvents();sleep(.01)
        self.app.processEvents();self.assertFalse(self.w.queries.busy)
    def begin(self):
        self.w.query_button.click();self.assertTrue(self.ready.wait(2));self.app.processEvents()
        self.assertIn("2/7",self.w.result_meta.text());return self.w.worker
    def test_cancel_switch_back_retry_ormus_real_urls(self):
        w=self.w
        with patch.object(core,'Dd373Channel',self.channel()):
            old=self.begin();w.result_cancel_button.click();self.realm('非赛季')
            self.assertIs(w.content_stack.currentWidget(),w.detail_page);self.assertEqual(w.current_slug,'ormus-robes')
            self.assertIsNone(w.current_result);self.assertFalse(w.report_button.isEnabled());self.assertTrue(w.query_button.isEnabled())
            w.query_button.click();self.assertIs(w.worker,old);self.assertEqual(w._pending_query[0].settings.season,'非赛季')
            self.assertIsNot(w._pending_query[0].settings,old.settings);self.assertIn('排队',w.footer_status.text());self.assertEqual(len(self.calls),2)
            old.progress.emit("过期赛季进度");self.app.processEvents();self.assertNotIn("过期赛季",w.result_meta.text())
            self.release.set();self.wait_idle()
        self.assertIsNot(w.worker,old);self.assertIsNone(w._pending_query)
        self.assertEqual([x[0] for x in self.calls[:2]],['新赛季']*2)
        new=self.calls[2:];self.assertEqual(len(new),7);self.assertEqual(new[0][1],self.calls[0][1])
        self.assertTrue(all(s=='非赛季' and page==1 and 'hbq9n0-f3cjxb' in url for s,key,page,url in new))
        self.assertTrue(all('jrvkvk-nfkh7v' in x[3] for x in self.calls[:2]))
        self.assertEqual(w._report_settings.season,'非赛季');self.assertIn('非赛季',w.result_heading.text());self.assertIn('非赛季',w.result_meta.text())
        self.assertTrue(w.report_button.isEnabled())
        rows=[x for values in w.current_result['groups'].values() for x in values];self.assertEqual({x['shop_number'] for x in rows},{'N'})
    def test_realm_change_twice_discards_waiting_query(self):
        w=self.w
        with patch.object(core,'Dd373Channel',self.channel()):
            self.begin();self.realm('非赛季');w.query_button.click();self.assertIsNotNone(w._pending_query)
            self.realm('新赛季');self.assertIsNone(w._pending_query);self.release.set();self.wait_idle()
        self.assertEqual(len(self.calls),2);self.assertIsNone(w.current_result);self.assertFalse(w.report_button.isEnabled());self.assertTrue(w.query_button.isEnabled());self.assertNotIn('正在结束旧查询',w.footer_status.text())
    def test_navigation_discards_queued_retry(self):
        w=self.w
        with patch.object(core,'Dd373Channel',self.channel()):
            self.begin();self.realm('非赛季');w.query_button.click();w.show_item('griffons-eye')
            self.assertIsNone(w._pending_query);self.release.set();self.wait_idle()
        self.assertEqual(len(self.calls),2);self.assertEqual(w.current_slug,'griffons-eye');self.assertIsNone(w.current_result);self.assertFalse(w.report_button.isEnabled())
    def test_completed_realm_change_clears_report_and_progress(self):
        w=self.w
        with patch.object(core,'Dd373Channel',self.channel()):
            self.begin();self.release.set();self.wait_idle();self.assertTrue(w.report_button.isEnabled());self.assertIsNotNone(w.current_result);self.realm('非赛季')
        self.assertIsNone(w.current_result);self.assertIsNone(w._report_settings);self.assertFalse(w.report_button.isEnabled());self.assertTrue(w.query_button.isEnabled());self.assertEqual(w.progress_label.text(),'')
    def test_white_mode_removed(self):
        self.assertFalse(hasattr(self.w,"white_search_mode_combo"));self.w.show_dagger_search();self.w.dagger_skill_editor.add_skill("红液沸腾",3)
        with patch.object(self.w,'_launch_query') as launch:self.w.start_dagger_query()
        self.assertEqual(launch.call_args.args[0].settings.search_mode,'fast')
