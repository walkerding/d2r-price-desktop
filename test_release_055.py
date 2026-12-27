"""Results UX, using offline synthetic listings only."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox
from PySide6.QtGui import QDesktopServices
import query_report
import result_view
import ui
import yellow_accessory_query as rare


def listing(price, quality="partial", group="matched", reason=""):
    return dict(group=group, price=price, comparison=dict(quality=quality),
                values={"生命":30,"法力":70}, title=f"挂单 {price}", reason=reason,
                shop_number=f"店{price}",url=f"https://example.invalid/{price}")


def response(matched=(), **other):
    groups = {key:[] for key in result_view.LABELS}
    groups.update(matched=list(matched), **other)
    return dict(name="测试装备", route="测试", pool_size=sum(map(len,groups.values())), groups=groups)


class Presentation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.w=ui.MainWindow()
        self.addCleanup(self.w.close)
        self.v=self.w.results
        self.table=self.v.tables["matched"]

    def render(self, result):
        self.w.current_result=result
        self.w._render_result(result)
        self.app.processEvents()

    def test_sort_identity_and_filter(self):
        rows=[listing("9"),listing("102","same_values"),listing("35","complete")]
        self.render(response(rows))
        self.assertEqual([self.table.item(i,0).text() for i in range(3)],["9","102","35"])
        self.v.order.setCurrentIndex(2)
        self.v.search.setText("店35 法力")
        self.assertTrue(self.table.isRowHidden(0))
        self.table.selectRow(1)
        self.assertIs(self.v.selected()[1],rows[2])
        self.assertIn("店35", self.v.detail.toPlainText())
        with patch.object(QDesktopServices,"openUrl") as op:
            self.w.open_selected_listing()
            self.assertEqual(op.call_args.args[0].toString(),rows[2]["url"])
        with patch.object(query_report,"make_report",return_value="{}") as report, \
             patch.object(QInputDialog,"getText",return_value=("",True)), \
             patch.object(QMessageBox,"exec",return_value=QMessageBox.StandardButton.Cancel):
            self.w.export_query_report()
            self.assertIs(report.call_args.args[3], rows[2])
        self.v.search.setText("没有这条")
        self.assertIsNone(self.v.selected()[1])
        self.assertFalse(self.v.detail.toPlainText())
        self.v.search.clear()
        self.v.order.setCurrentIndex(1)
        self.assertEqual([self.table.item(i,0).text() for i in range(3)],["9","35","102"])
        self.assertEqual([x["price"] for x in self.w.current_result["groups"]["matched"]],["9","102","35"])

    def test_collapsed_groups_and_lazy_rows(self):
        rows = [listing(str(i),group="outside",reason="数值不符") for i in range(600)]
        self.render(response([listing("55")],outside=rows))
        other=self.v.tables["outside"]
        self.assertFalse(self.v.tabs.isTabVisible(self.v.tabs.indexOf(other)))
        self.assertEqual(other.rowCount(),0)
        self.v.more.setChecked(True)
        self.v.tabs.setCurrentWidget(other)
        self.assertEqual(other.rowCount(),600)
        self.assertIn("判定依据：数值不符",other.item(0,1).text())
        self.assertIn("法力=70",other.item(0,1).text())
        self.v.more.setChecked(False)
        self.assertIs(self.v.tabs.currentWidget(),self.table)

    def test_no_match_and_new_search(self):
        self.render(response(possible=[listing("1",group="possible")],unknown=[listing("2",group="unknown")]))
        self.assertIs(self.v.tabs.currentWidget(),self.v.tables["possible"])
        self.assertNotIn("最低挂价",self.w.result_meta.text())
        self.v.search.setText("1")
        self.render(response(outside=[listing("5",group="outside")]))
        self.assertEqual(self.v.search.text(),"")
        self.assertIs(self.v.tabs.currentWidget(),self.v.tables["outside"])
        self.render(response())
        self.assertIs(self.v.tabs.currentWidget(),self.table)
        self.assertEqual(self.table.rowCount(),0)
        self.assertIn("暂无",self.w.result_meta.text())

    def test_priority_and_criteria(self):
        cfg=rare.YellowAccessorySettings(slot="ring", conditions=(rare.YellowAccessoryCondition("mana",60,90),))
        self.w.worker=SimpleNamespace(settings=cfg)
        self.render(rare.evaluate_rows([dict(title="10施法 20生命 70法力",price="5")],cfg))
        self.assertIn("法力=70",self.table.item(0,1).text().splitlines()[0])
        self.assertIn("生命=20", self.table.item(0,1).text().splitlines()[-1])
        self.assertIn("法力 60–90",self.w.result_meta.text())

    def test_partial_refresh(self):
        partial=response([listing("100")])
        partial["fetch_batch"]=dict(complete=False, analyzed_pages=2,total_pages=5)
        self.w._yellow_accessory_query_partial(partial)
        self.assertIn("首批",self.w.result_meta.text())
        self.v.search.setText("店100")
        self.v.order.setCurrentIndex(1)
        self.render(response([listing("2"),listing("100")]))
        self.assertTrue(self.table.isRowHidden(0))
        self.assertEqual(self.v.search.text(),"店100")
        self.assertNotIn("首批",self.w.result_meta.text())

    def test_price_scope(self):
        result=response([listing("0"),listing("N/A"),listing("9"),listing("20")],
                        bundle=[listing("1",group="bundle")])
        self.assertNotIn("最低挂价",result_view.summary(result))
        result["price_summary"]={"镶嵌":dict(median=20,count=1),"未标镶嵌":dict(median=9,count=1)}
        result["fetch_errors"]=["offline"]
        text=result_view.summary(result)
        self.assertNotIn("最低挂价",text)
        self.assertIn("抓取不完整",text)
        self.assertNotIn("挂单中位",text)
        currency=[dict(module="currency",price=x) for x in ("30","5")]
        self.assertEqual(result_view.ordered_indices(currency,"best"),[0,1])
        self.assertEqual(result_view.ordered_indices(currency,"low"),[1,0])
