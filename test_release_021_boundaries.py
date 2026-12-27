"""V0.2.1 follow-up boundary regressions; no market network."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace as NS
from PySide6.QtWidgets import QApplication,QMessageBox
import core,ui,weapon_runeword_query as rw

class Boundaries(unittest.TestCase):
    def query(self,slug,title):
        with patch.object(core,'_load_sample',return_value=[{'title':title,'price':'1'}]):
            groups=core.run_query(slug,core.QuerySettings(source='sample'))['groups']
        return next(k for k,v in groups.items() if v)
    def test_fixed_natural_sockets(self):
        for title,group in [('狂巫之弦 2孔 已镶嵌','matched'),('狂巫之弦 3孔 已镶嵌','unknown'),('狂巫之弦 1孔 已镶嵌','unknown'),('狂巫之弦 已镶嵌','matched')]:
            self.assertEqual(self.query('witchwild-string',title),group,title)
    def test_fixed_natural_forms(self):
        for slug,title,group in [('lightsabre','无形 光之军刀 170ED','unknown'),('lightsabre','光之军刀 170ED','matched'),('azurewrath','无形 碧蓝怒火','unknown')]:
            self.assertEqual(self.query(slug,title),group,title)
    def test_runeword_missing_base(self):
        s=rw.WeaponRunewordSettings(runeword_key='faith',source='sample')
        for title,group in [('信心 无形 15狂热','outside'),('信心 5孔 15狂热','outside'),('信心 4孔 15狂热','matched'),('信心 15狂热','matched')]:
            g=rw.evaluate_rows([{'title':title,'price':'1'}],s)['groups']
            self.assertEqual(len(g[group]),1,title)
    def test_ocr_runeword_invalid_preserves_screen(self):
        app=QApplication.instance() or QApplication([])
        w=ui.MainWindow();self.addCleanup(w.close)
        w.open_ocr_tester()
        candidate=NS(category='符文之语',key='runeword:weapon:faith',name='信心')
        identity=NS(quality='符文之语',base_name='女族长弓',candidates=(candidate,))
        with patch.object(QMessageBox,'information') as info:
            w.apply_ocr_result({'identity':identity,'confirmed':True,'values':{'form':'无形','sockets':'4'}})
        info.assert_called_once()
        self.assertIs(w.content_stack.currentWidget(),w.ocr_workspace)
