"""Thread and GUI checks with synthetic responses. No archived prices or HTTP."""
from threading import Event
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QMessageBox
import ui
import bow_query
import yellow_accessory_query as yellow


class Lifecycle(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.w = ui.MainWindow()
        self.w.show_bow_search("6s7")
        self.ready = Event()
        self.resume = Event()
        self.addCleanup(self.cleanup_window)

    def cleanup_window(self):
        self.resume.set()
        if self.w.queries.busy:
            self.finish()
        self.w.close()
        self.w.deleteLater()

    def finish(self):
        self.resume.set()
        self.assertTrue(self.w.worker.wait(4000))
        self.app.processEvents()
        self.app.processEvents()
        self.assertFalse(self.w.queries.busy)

    def slow(self, settings, *, progress, cancelled):
        progress("处理中")
        self.ready.set()
        self.resume.wait(3)
        progress("过期进度")
        return bow_query.evaluate_rows([],settings)

    def begin(self):
        with patch.object(bow_query,"run_query",self.slow):
            self.w.start_bow_query()
        self.assertTrue(self.ready.wait(2))
        self.app.processEvents()

    def test_cancel_and_restart(self):
        w = self.w
        w.helmet_progress_label.setText("保留")
        self.begin()
        self.assertEqual(w.result_meta.text(),"处理中")
        self.assertFalse(w.result_cancel_button.isHidden())
        self.assertFalse(w.bow_query_button.isEnabled())
        first = w.worker
        w.start_bow_query()
        self.assertIs(first,w.worker)
        w.result_cancel_button.click()
        self.assertFalse(w.result_cancel_button.isEnabled())
        self.assertEqual(w.bow_progress_label.text(),"正在取消…")
        self.finish()
        self.assertTrue(w.current_result["cancelled"])
        self.assertTrue(w.result_cancel_button.isHidden())
        self.assertEqual(w.bow_progress_label.text(),"已取消")
        self.assertEqual(w.helmet_progress_label.text(),"保留")
        self.assertTrue(w.bow_query_button.isEnabled())
        with patch.object(bow_query,"run_query",self.slow):
            w.start_bow_query()
            self.finish()
        self.assertTrue(w.report_button.isEnabled())
        self.assertIsNot(first,w.worker)
        self.assertIn("耗时",w.footer_status.text())

    def test_navigation_ignores_queued_result(self):
        w = self.w
        self.begin()
        self.resume.set()
        self.assertTrue(w.worker.wait(3000))
        self.assertTrue(w.queries.busy)
        w.show_item("griffons-eye")
        self.finish()
        self.assertEqual(w.current_slug,"griffons-eye")
        self.assertIsNone(w.current_result)
        self.assertFalse(w.report_button.isEnabled())
        self.assertTrue(w.query_button.isEnabled())
        self.assertEqual(w.bow_progress_label.text(),"")

    def test_failure_local_to_origin(self):
        w = self.w
        w.progress_label.setText("无关页面")
        with patch.object(bow_query,"run_query",side_effect=ValueError("测试异常")), \
             patch.object(QMessageBox,"critical") as error,patch.object(ui,"_append_runtime_log"):
            w.start_bow_query()
            self.finish()
            error.assert_called_once()
        self.assertEqual(w.progress_label.text(),"无关页面")
        self.assertEqual(w.bow_progress_label.text(),"查价失败")
        self.assertFalse(w.report_button.isEnabled())
        self.assertTrue(w.bow_query_button.isEnabled())

    def test_cancel_after_partial(self):
        w = self.w
        w.show_yellow_accessory("ring")
        def run(settings, **kw):
            kw["notice_callback"]({"initial_pages":8,"total_pages":10})
            part = yellow.evaluate_rows([{"title":"10施法40生命","price":"1"}],settings)
            part["fetch_batch"]={"analyzed_pages":8,"remaining_pages":2,"total_pages":10}
            kw["partial_callback"](part)
            self.ready.set()
            self.resume.wait(3)
            return dict(part,pool_size=3,fetch_batch={"complete":True})
        with patch.object(yellow,"run_query_batched",run),patch.object(QMessageBox,"information"), \
             patch.object(QMessageBox,"question") as ask:
            w.start_yellow_accessory_query()
            self.assertTrue(self.ready.wait(2))
            self.app.processEvents()
            self.assertEqual(w.current_result["pool_size"],1)
            w.cancel_query()
            self.finish()
            ask.assert_not_called()
        self.assertEqual(w.current_result["pool_size"],1)
        self.assertTrue(w.current_result["cancelled"])
        self.assertTrue(w.report_button.isEnabled())

    def test_close_while_in_flight(self):
        self.w.show()
        self.begin()
        self.assertFalse(self.w.close())
        self.assertTrue(self.w.worker.cancellation_requested())
        self.finish()
        self.assertFalse(self.w.isVisible())
