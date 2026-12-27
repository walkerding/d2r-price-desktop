"""No live market or private screenshots required."""
import unittest
from unittest.mock import patch
from itertools import product
import core
import griffon as g
import item_affixes
import ocr_workspace as w
import ocr_text
import rainbow_facet
import ui
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox


def listing(text):
    return core._standardize_listing("griffons-eye", {"title":"格里芬 " + text,"price":1})


def query(r, d, *titles):
    with patch.object(core, "_load_sample", return_value=[
            dict(title="格里芬 " + title, price=str(i+1)) for i,title in enumerate(titles)]):
        return core.run_query("griffons-eye",core.QuerySettings(
            ranges={g.RES:(r,20), g.DMG:(d,15)}))


def analysis(*texts):
    lines = tuple(ocr_text.OCRTextLine(t, t, .99, (), color_name=c) for t,c in texts)
    return w.analyze_text(ocr_text.OCRResult(lines, 400, 500, 1, 0))


class Numbers(unittest.TestCase):
    def test_overlap(self):
        fields = [core.ParsedAffix("A",15,25), core.ParsedAffix("B",10,20)]
        for a,b in product(range(10,26), repeat=2):
            expected = {(x,y) for x,y in [(a,b),(b,a)] if 15<=x<=25 and 10<=y<=20}
            if not expected:
                continue
            parsed = core.parse_title(f"{a} {b}",fields)
            self.assertEqual(expected,{(v['A'],v['B']) for v in parsed.alternatives or [parsed.values]})

    def test_actual_ranges(self):
        for slug, text, a,b in [('undead-crown','不死皇冠 51 61',61,51),
                                ('pierre-tombale-couant','墓石长戟 161 201',201,161)]:
            self.assertEqual([a,b],list(core._standardize_listing(slug,{'title':text})['values'].values()))

    def test_directions(self):
        for r,d in product(range(3,6),repeat=2):
            for t in [f"减{r}加{d}电珠",f"加{d}减{r}电珠",f"-{r}+{d}电珠"]:
                parsed = rainbow_facet.parse_title(t)
                self.assertEqual((r,d),(parsed.enemy_resistance,parsed.skill_damage))

    def test_one_and_two_overflows(self):
        for title,r,d in [("+19-20 已镶35电珠",17,14),("-22+15 已镶55电珠",17,10),("-20+19 已镶减3加5电珠",17,14),
                          ("-24+20 成品 已镶55电珠",19,15),("-28+23 已镶-10+9新电珠",18,14)]:
            self.assertEqual(listing(title)['values'],{g.RES:r,g.DMG:d},title)

    def test_uncertain(self):
        for title in ['-24+20','减13加17','+19% 闪电技能伤害','20 19','-20+15 已镶55电珠']:
            self.assertNotIn(g.RES,listing(title)['values'])
        self.assertEqual(listing("原生-20+15 已镶55电珠")["values"][g.RES],20)

    def test_joint(self):
        for r,d,key in [(16,14,"matched"),(17,14,"possible"),(17,15,"outside")]:
            result=query(r,d,"20 19 已镶35电珠")
            self.assertEqual(len(result["groups"][key]),1)
            self.assertEqual(result["price_summary"],{})

    def test_prices(self):
        result=query(17,14,'17 14','20 19 已镶35电珠','-20+19 已镶35电珠','-24+20')
        self.assertEqual(result["price_summary"],{'未标镶嵌':dict(count=1,median=1),'镶嵌':dict(count=1,median=3)})


class Editor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        self.e=w.OCRWorkspace()
        self.sent=[]
        self.e.applyRequested.connect(self.sent.append)
        self.e._recognized(analysis(('电荷弹之技工的','blue'),('恰西','yellow'),('重盔|普','blue'),
                                    ('防御:35','neutral'),('镶孔(2)','blue')))
        self.addCleanup(self.e.deleteLater)

    def edit(self,key):
        return next(e for f,e in self.e._rows if f.key==key)

    def test_quality_history(self):
        self.assertEqual(self.e._analysis.identity.quality,'蓝装')
        self.edit('defense').setText('41')
        self.e.change_quality("黄装")
        self.assertEqual(self.edit('defense').text(),'41')
        self.e.change_quality("白装底材")
        self.e.undo()
        self.assertEqual(self.e._analysis.identity.quality,'黄装')
        self.e.redo()
        self.assertEqual(self.e._analysis.identity.category,'白装底材')
        self.e.restore()
        self.assertEqual(self.edit('defense').text(),'35')

    def test_template_undo(self):
        self.edit("defense").setText("41")
        def choose(parent,title,prompt,items,*args):
            return (next(n for n in items if "griffons-eye" in n) if "暗金" not in items else "暗金",True)
        with patch.object(QInputDialog,"getItem",side_effect=choose):
            self.e.choose_item()
        self.assertEqual(self.e._analysis.identity.candidates[0].key,'griffons-eye')
        self.e.undo()
        self.assertEqual(self.edit('defense').text(),'41')

    def test_manual_add_clear_delete(self):
        def choose(parent,title,prompt,items,*args):
            if "核心词条" in items: return "核心词条",True
            return next(n for n in items if n=="生命"),True
        with patch.object(QInputDialog,"getItem",side_effect=choose):
            self.e.add_field()
        self.edit("life").setText("15")
        self.edit("defense").clear()
        self.e.apply_results()
        self.assertNotIn("defense",self.sent[-1]["values"])
        self.assertEqual(self.sent[-1]["values"]["life"],"15")
        self.e.remove_field(len(self.e._rows)-1)
        self.e.apply_results()
        self.assertNotIn("life",self.sent[-1]["values"])
        self.e.undo()
        self.assertEqual(self.edit("life").text(),"15")

    def test_confirmed_keys_and_warning(self):
        self.e._recognized(analysis(("狮鹫之眼","gold"),("权冠","gold"),("-19%敌人的闪电抗性","blue"),
                                    ("+1534%闪电技能伤害","blue")))
        self.assertEqual(self.edit(g.RES).text(),"19")
        self.assertEqual(self.edit(g.DMG).text(),"1534")
        with patch.object(QMessageBox,"question",return_value=QMessageBox.No):
            self.e.apply_results()
        self.assertFalse(self.sent)
        self.edit(g.DMG).setText("15")
        self.e.apply_results()
        win=ui.MainWindow()
        self.addCleanup(win.deleteLater)
        win.apply_ocr_result(self.sent[-1])
        self.assertEqual(win.variable_inputs[g.RES][0].text(),"19")
        self.edit(g.DMG).clear()
        self.e.apply_results()
        win.apply_ocr_result(self.sent[-1])
        self.assertFalse(win.variable_inputs[g.DMG][0].text())
        win._render_result(query(17,14,'20 19 已镶35电珠'))
        self.assertEqual(win.result_tables['possible'].rowCount(),1)
        win.close()
