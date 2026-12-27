"""Synthetic regression cases for the desktop, with no market archive or network."""
import os
import unittest
from unittest.mock import patch
from types import SimpleNamespace
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["D2R_PRICE_DISABLE_STARTUP_VERIFY"] = "1"
import core
import ui
from PySide6.QtCore import QEventLoop, QTimer


def run_rows(*titles, slug="griffons-eye", **kwargs):
    rows = [dict(title=t, price=str(i + 1)) for i, t in enumerate(titles)]
    with patch.object(core, "_load_sample", return_value=rows):
        return core.run_query(slug, core.QuerySettings(source="sample", **kwargs))["groups"]


class TitleTests(unittest.TestCase):
    def test_prefix(self):
        for form in ("防御193", "防御 193", "防御：193", "193防御"):
            with self.subTest(form=form):
                row, = run_rows("狮鹫之眼 -16+15 "+form)["matched"]
                self.assertEqual(row["derived"]["成品防御"], 193)
                self.assertEqual(row["values"]["防御"], 193)

    def test_implicit(self):
        groups = run_rows("谐角之冠 防御141", slug="harlequin-crest", ranges={"防御": (141,141)})
        self.assertEqual(len(groups["matched"]), 1)

    def test_suffix_next_stat(self):
        self.assertEqual(core._extract_final_defense("193防御20电抗"), 193)
        self.assertIsNone(core._extract_final_defense("强化防御180%"))
        self.assertIsNone(core._extract_final_defense("防御光环12"))


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = ui.QApplication.instance() or ui.QApplication([])

    def setUp(self):
        self.w = ui.MainWindow()
        self.addCleanup(self.w.close)
        self.w._select_slug("griffons-eye")

    def test_repeat_ocr(self):
        ident = SimpleNamespace(candidates=[SimpleNamespace(category="暗金", name="狮鹫之眼", key="griffons-eye")])
        def load(values):
            matches = [SimpleNamespace(definition=SimpleNamespace(label=k), status="matched", value=v)
                       for k,v in values.items()]
            self.w.apply_ocr_result(dict(identity=ident, variables=SimpleNamespace(matches=matches)))
        load({"防御":184, "闪电技能伤害":14})
        self.assertEqual(self.w._collect_settings().ranges["防御"], (184,184))
        load({"闪电技能伤害":13})
        self.assertEqual(self.w._collect_settings().ranges, {"闪电技能伤害":(13,13)})

    def test_repeat_query(self):
        w = self.w
        w.show_item("griffons-eye")
        w.result_tabs.setCurrentWidget(w.result_tables["over"])
        low, high = w.variable_inputs["闪电技能伤害"]
        low.setText("14")
        high.setText("15")
        rows = [dict(title="狮鹫之眼 15电伤", price="9"),dict(title="狮鹫之眼 12电伤", price="2")]
        with patch.object(core, "_fetch_live", return_value=(rows, [], False, "")):
            w.query_button.click()
            loop = QEventLoop()
            w.worker.finished.connect(loop.quit)
            QTimer.singleShot(4000, loop.quit)
            loop.exec()
            self.app.processEvents()
        self.assertEqual(w.result_tables["matched"].rowCount(), 1)
        self.assertEqual(len(w.current_result["groups"]["outside"]), 1)
        self.assertEqual(w.result_tabs.currentWidget(), w.result_tables["matched"])
        w.results.more.setChecked(True)
        w.result_tabs.setCurrentWidget(w.result_tables["outside"])
        self.assertEqual(w.result_tables["outside"].rowCount(), 1)
        self.assertIn("12", w.result_tables["outside"].item(0,2).toolTip())

    def test_cancel_before_response(self):
        from threading import Event
        ready = Event()
        release = Event()
        def fetch(*args):
            ready.set()
            release.wait(3)
            return ([{"title": "狮鹫之眼 15电伤", "price":"1"}], [], False, "")
        w = self.w
        w.show_item("griffons-eye")
        with patch.object(core, "_fetch_live", side_effect=fetch):
            w.query_button.click()
            try:
                self.assertTrue(ready.wait(2))
                w.cancel_query()
            finally:
                release.set()
                self.assertTrue(w.worker.wait(4000))
                self.app.processEvents()
        self.assertTrue(w.current_result["cancelled"])
        self.assertEqual(w.result_tables["matched"].rowCount(), 0)
        self.assertTrue(w.query_button.isEnabled())
