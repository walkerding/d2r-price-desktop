import unittest
from unittest.mock import patch

import core
from test_cloud_regression import run_rows
import ui

RES = "-敌人的闪电抗性"
DMG = "闪电技能伤害"


class RangeChecks(unittest.TestCase):
    def test_catalog_field_limits(self):
        self.assertEqual(len(core.DB), 402)
        for slug in core.DB:
            detail = core.item_detail(slug)
            entries = [(v["key"], v) for v in detail["variable"] if v["counted"]]
            entries.extend((core.equipment_query._clean(o["name"]), o)
                           for g in detail["groups"] for o in g["options"])
            for key, v in entries:
                low, high = v["minimum"], v["maximum"]
                with self.subTest(slug=slug, key=key):
                    core.validate_ranges(detail, {key: (low, high)}, {})
                    for bounds in [(low-1, high), (low, high+1)]:
                        with self.assertRaises(ValueError):
                            core.validate_ranges(detail, {key: bounds}, {})
            result = run_rows(detail["name"], slug=slug)
            self.assertEqual(sum(map(len, result.values())), 1, slug)

    def test_reject_before_fetch(self):
        with patch.object(core, "_fetch_live") as fetch:
            for bounds in [(20,19), (14,20), (16,21), (float("nan"),20),
                           (16.5,20), (18,), ("16",20)]:
                cfg = core.QuerySettings(source="live", ranges={RES:bounds},
                                         mode="m", season="s", version="v")
                with self.assertRaisesRegex(ValueError, "闪电抗性"):
                    core.run_query("griffons-eye",cfg)
            fetch.assert_not_called()

    def test_cross_product(self):
        for res in range(15,21):
            for dmg in range(10,16):
                titles = [f"狮鹫之眼 {r}电抗 {d}电伤" for r in range(15,21) for d in range(10,16)]
                groups = run_rows(*titles, ranges={RES:(res,20), DMG:(dmg,15)})
                expected = {f"狮鹫之眼 {r}电抗 {d}电伤" for r in range(res,21) for d in range(dmg,16)}
                self.assertEqual({x["title"] for x in groups["matched"]}, expected)
                self.assertEqual(len(groups["outside"]), 36-len(expected))

    def test_decisive_mismatch(self):
        groups = run_rows("狮鹫之眼 18电抗", "狮鹫之眼 19电抗", "狮鹫之眼 20电抗 15电伤 250防御",
                          ranges={RES:(19,20), DMG:(14,15)})
        self.assertIn("18", groups["outside"][0]["reason"])
        self.assertIn(DMG, groups["unknown"][0]["reason"])
        self.assertEqual(len(groups["over"]), 1)

    def test_unknown_state_does_not_hide_mismatch(self):
        groups = run_rows("狮鹫之眼 18电抗", "狮鹫之眼 20电抗",
                          ranges={RES:(19,20)}, states={"打孔":"已打孔"})
        self.assertEqual(len(groups["outside"]),1)
        self.assertIn("打孔", groups["unknown"][0]["reason"])

    def test_unrelated_mutex_group_is_not_conflict(self):
        groups = run_rows("焕新白骨 90强化伤害 20MF","焕新白骨 90强化伤害 30法力",
                          "焕新白骨 90强化伤害 30生命", slug="renewed-bone-break",
                          mutex=("强化伤害","生命"))
        self.assertEqual(len(groups["matched"]),1)
        self.assertIn("生命",groups["unknown"][0]["reason"])
        self.assertIn("法力",groups["outside"][0]["reason"])


class WindowRanges(unittest.TestCase):
    def test_block_and_reset(self):
        app = ui.QApplication.instance() or ui.QApplication([])
        w = ui.MainWindow()
        self.addCleanup(w.close)
        w.show_item("griffons-eye")
        lo, hi = w.variable_inputs[RES]
        with patch.object(ui.QMessageBox, "warning") as warn, patch.object(ui,"QueryTask") as worker:
            for a,b in [("20","19"),("14",""),("","21"),("-","20")]:
                lo.setText(a)
                hi.setText(b)
                w.query_button.click()
            self.assertEqual(warn.call_count,4)
            worker.assert_not_called()
        lo.clear()
        hi.setText("18")
        self.assertEqual(w._collect_settings().ranges[RES], (15,18))
        hi.clear()
        self.assertEqual(w._collect_settings().ranges,{})
        w.show_item("renewed-bone-break")
        combo = w.mutex_combos[0]
        combo.setCurrentIndex(1)
        _,lo,hi = w.mutex_value_inputs[id(combo)]
        lo.setText("98")
        hi.setText("91")
        with self.assertRaisesRegex(ValueError, "强化伤害"):
            w._collect_settings()
