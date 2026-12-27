"""Exercise the actual desktop import controls, before any OCR result exists."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["D2R_PRICE_DISABLE_STARTUP_VERIFY"] = "1"
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QImage
from PySide6.QtWidgets import QApplication, QFileDialog
import ui


class ImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.win = ui.MainWindow()
        self.addCleanup(self.win.deleteLater)
        self.addCleanup(self.win.close)
        self.win.show()
        self.win.open_ocr_tester()
        self.app.processEvents()
        self.w = self.win.ocr_workspace
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.file = Path(temp.name) / "重盔 测试.PNG"
        self.image = QImage(81, 115, QImage.Format_RGB32)
        self.image.fill(Qt.red)
        self.assertTrue(self.image.save(str(self.file)))

    def loaded(self):
        self.app.processEvents()
        self.assertFalse(self.w.preview.pixmap().isNull())
        self.assertEqual(self.w._image, self.image)
        self.assertTrue(self.w.run_button.isEnabled())
        self.assertFalse(self.w.apply_button.isEnabled())
        self.assertIn("开始识别", self.w.status_label.text())
        self.assertEqual(QImage.fromData(self.w._image_bytes()), self.image)

    def drop(self, mime):
        args = (Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
        enter = QDragEnterEvent(QPoint(10,10), *args)
        drop = QDropEvent(QPointF(10,10), *args)
        self.app.sendEvent(self.w.preview, enter)
        self.assertTrue(enter.isAccepted())
        self.app.sendEvent(self.w.preview, drop)
        return drop.isAccepted()

    def test_choose(self):
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(self.file), "")):
            self.w.choose_button.click()
        self.loaded()

    def test_file_drop(self):
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(self.file))])
        self.assertTrue(self.drop(mime))
        self.loaded()

    def test_pixel_drop(self):
        mime = QMimeData()
        mime.setImageData(self.image)
        self.assertTrue(self.drop(mime))
        self.loaded()

    def test_paste(self):
        with patch("ocr_workspace.clipboard_image", return_value=(self.image, "qt-image")):
            self.w.paste_button.click()
        self.loaded()

    def test_corrupt_and_cancel_preserve_previous(self):
        self.w.set_image(self.image)
        self.file.write_bytes(b"not a PNG")
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(self.file))])
        self.assertFalse(self.drop(mime))
        self.assertIn("导入失败", self.w.status_label.text())
        with patch.object(QFileDialog, "getOpenFileName", side_effect=[(str(self.file), ""), ("","")]):
            self.w.choose_button.click()
            self.w.choose_button.click()
        self.assertIn("保留上一张", self.w.status_label.text())
        self.assertEqual(self.w._image, self.image)

    def test_busy_paste_does_not_report_success(self):
        worker = Mock()
        worker.isRunning.return_value = True
        with patch.object(self.w, "_worker", worker), patch(
                "ocr_workspace.clipboard_image", return_value=(self.image, "qt-image")):
            self.w.paste_button.click()
        self.assertIn("稍后", self.w.status_label.text())
        self.assertTrue(self.w._image.isNull())

    def test_resize_keeps_result(self):
        self.w.set_image(self.image)
        self.w.identity_name.setText("保留")
        self.win.resize(self.win.width()+80, self.win.height()+80)
        self.loaded()
        self.assertEqual(self.w.identity_name.text(), "保留")
