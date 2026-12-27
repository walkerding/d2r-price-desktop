"""Editor layout and access at ordinary desktop sizes, offline."""
import unittest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit, QPushButton
from PySide6.QtTest import QTest
import ui


class LayoutAccess(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.w = ui.MainWindow()
        self.addCleanup(self.w.close)
        self.w.show()
        self.app.processEvents()

    def visible_inside(self, widget, container):
        start = widget.mapTo(container, QPoint(0,0))
        return container.rect().contains(start) and container.rect().contains(
            start + QPoint(widget.width()-1, widget.height()-1))

    def test_every_editor_retains_identity_and_accessible_query_action(self):
        self.assertEqual(33, len(self.w.editor_scrolls))
        for width, height in ((1024,600),(1100,700),(1260,768),(1600,900)):
            self.w.resize(width,height)
            self.app.processEvents()
            self.assertEqual((width,height), self.w.size().toTuple())
            for page, scroll in self.w.editor_scrolls.items():
                with self.subTest(size=(width,height), page=self.w.content_stack.indexOf(page)):
                    self.w.content_stack.setCurrentWidget(page)
                    self.app.processEvents()
                    self.assertIs(page,self.w.content_stack.currentWidget())
                    buttons=[b for b in self.w._query_buttons if page.isAncestorOf(b)]
                    self.assertEqual(1,len(buttons))
                    self.assertTrue(self.visible_inside(buttons[0], page))
                    self.assertTrue(self.visible_inside(buttons[0],self.w))
                    self.assertTrue(buttons[0].isVisible())
                    self.assertGreater(scroll.viewport().height(),80)
                    self.assertTrue(scroll.isVisible())
        self.w.content_stack.setCurrentWidget(self.w.result_page)
        self.assertNotIn(self.w.result_page,self.w.editor_scrolls)
        self.assertEqual(self.w.content_stack.currentWidget(), self.w.result_page)

    def test_long_variable_panel_scroll_and_keyboard_reach(self):
        self.w.resize(1024,600)
        self.w.show_weapon_runeword("grief")
        self.app.processEvents()
        scroll=self.w.editor_scrolls[self.w.weapon_runeword_page]
        self.assertGreater(scroll.verticalScrollBar().maximum(),0)
        # Keyboard focus route to late range input keeps the input accessible.
        edits=[e for e in scroll.widget().findChildren(QLineEdit) if e.isVisible() and e.isEnabled()]
        self.assertGreater(len(edits),3)
        scroll.verticalScrollBar().setValue(0)
        edits[-1].setFocus()
        self.app.processEvents()
        self.assertIs(self.app.focusWidget(), edits[-1])
        self.assertTrue(self.visible_inside(edits[-1],scroll.viewport()))
        self.assertTrue(self.visible_inside(self.w.weapon_runeword_query_button,self.w))
        # Returning from results still uses the original page/widget.
        self.w.content_stack.setCurrentWidget(self.w.result_page)
        self.w.show_detail_view()
        self.assertIs(self.w.weapon_runeword_page,self.w.content_stack.currentWidget())

    def test_compact_sidebar_drag_and_combo_original_value(self):
        self.w.resize(1024,600)
        self.w.main_splitter.setSizes([250,740])
        self.app.processEvents()
        self.assertFalse(self.w.header_subtitle.isVisible())
        self.assertFalse(self.w.sidebar_hint.isVisible())
        self.assertTrue(self.visible_inside(self.w.ocr_button,self.w))
        self.assertTrue(self.visible_inside(self.w.realm_combo,self.w))
        self.assertTrue(self.visible_inside(self.w.search_edit,self.w))
        self.w.resize(1600,900)
        self.w.main_splitter.setSizes([410,1100])
        self.app.processEvents()
        self.assertTrue(self.w.sidebar_hint.isVisible())
        self.assertTrue(self.w.header_subtitle.isVisible())
        self.w.show_weapon_runeword("grief")
        self.app.processEvents()
        self.assertTrue(all(c.sizeAdjustPolicy()==QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            for c in self.w.weapon_runeword_page.findChildren(QComboBox)))

    def test_real_entry_point(self):
        import app
        from PySide6.QtCore import QTimer
        errors=[]
        def inspect():
            try:
                window=next(w for w in self.app.topLevelWidgets() if isinstance(w,ui.MainWindow) and w is not self.w and w.isVisible())
                window.resize(1024,600)
                window.show_weapon_runeword("grief")
                self.app.processEvents()
                self.assertEqual(window.size().toTuple(),(1024,600))
                self.assertTrue(self.visible_inside(window.weapon_runeword_query_button,window))
            except BaseException as e:
                errors.append(e)
            finally:
                for other in self.app.topLevelWidgets():
                    if isinstance(other,ui.MainWindow) and other is not self.w: other.close()
                self.app.quit()
        QTimer.singleShot(0,inspect)
        self.assertEqual(app.main(),0)
        if errors: raise errors[0]
