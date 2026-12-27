import json
import os
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["D2R_PRICE_DISABLE_STARTUP_VERIFY"] = "1"

import core
import query_report
import quality_check


def example(rows=True):
    cfg = core.QuerySettings(source="live", cookie_header="never-export",
                             ranges={"防御": (170, 200)}, season="ladder")
    data = [{"title": "狮鹫之眼 180防御", "price": "120", "shop_number": "never-export",
             "url": "https://never-export.example"}] if rows else []
    with patch.object(core, "_fetch_live", return_value=(data, ["never-export"], False, "")):
        from dataclasses import replace
        cfg = replace(cfg, mode="soft", version="test")
        return cfg, core.run_query("griffons-eye", cfg)


class ReportTests(TestCase):
    def test_offline_replay_and_privacy(self):
        cfg, result = example()
        row = result["groups"]["matched"][0]
        data = query_report.make_report(result, cfg, "matched", row, "13812345678 https://test.invalid")
        for needle in ("never-export", "13812345678", "test.invalid", "cookie_header"):
            self.assertNotIn(needle, data)
        self.assertEqual(json.loads(data)["range_evidence"]["防御"]["parsed"], 180)
        with tempfile.TemporaryDirectory() as folder, patch.object(core, "_fetch_live", side_effect=AssertionError):
            path = Path(folder) / "case.json"
            path.write_text(data, encoding="utf-8")
            self.assertEqual(quality_check.replay_report(path)["actual"]["group"], "matched")

    def test_empty(self):
        cfg, result = example(False)
        report = json.loads(query_report.make_report(result, cfg, "matched", None))
        self.assertIsNone(report["listing"])
        self.assertEqual(report["pool_size"], 0)
        self.assertEqual(report["fetch_error_count"], 1)
        self.assertEqual(report["query"]["season"], "ladder")


class ReportWindowTests(TestCase):
    def test_export_and_cancel(self):
        import ui
        app = ui.QApplication.instance() or ui.QApplication([])
        window = ui.MainWindow()
        self.addCleanup(window.close)
        cfg, result = example()
        window.worker = ui.QueryTask(core.run_query, cfg, slug="griffons-eye")
        window.current_result = result
        window._render_result(result)
        window.result_tables["matched"].selectRow(0)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "diagnostic.json"
            with patch.object(ui.QInputDialog, "getText", return_value=("check", True)), \
                 patch.object(ui.QMessageBox, "exec", return_value=ui.QMessageBox.StandardButton.Save) as dialog, \
                 patch.object(ui.QFileDialog, "getSaveFileName", return_value=(str(target), "")):
                window.export_query_report()
                data = json.loads(target.read_text(encoding="utf-8"))
                self.assertEqual(data["listing"]["title"], "狮鹫之眼 180防御")
                self.assertEqual(data["query"]["ranges"]["防御"], [170, 200])
                target.unlink()
                dialog.return_value = ui.QMessageBox.StandardButton.Cancel
                window.export_query_report()
                self.assertFalse(target.exists())
