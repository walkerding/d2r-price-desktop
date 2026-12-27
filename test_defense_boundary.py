"""Hand-authored input equivalence and edge checks. No archived market data."""
import unittest
from unittest.mock import patch
import core
from d2rprice.affix_parse import _MARKED


class DefenseBoundary(unittest.TestCase):
    def check_title(self, n, sep=" ", suffix=""):
        title = f"狮鹫之眼 -16+15{sep}{n}防御{suffix}"
        cfg = core.QuerySettings(source="sample", ranges={
            "-敌人的闪电抗性": (16, 16), "闪电技能伤害": (15, 15)})
        with patch.object(core, "_load_sample", return_value=[dict(title=title, price="1")]):
            groups = core.run_query("griffons-eye", cfg)["groups"]
        valid = 100 <= n <= 200
        row, = groups["matched" if valid else "over"]
        self.assertEqual(row["values" if valid else "overflow"]["防御"], n)
        self.assertEqual(row["values"]["-敌人的闪电抗性"], 16)
        self.assertEqual(row["values"]["闪电技能伤害"], 15)

    def test_every_legal_value(self):
        for n in range(100, 201):
            with self.subTest(n=n):
                self.check_title(n)

    def test_keep_full_overflow(self):
        for n in (99, 201, 1193, 12345):
            with self.subTest(n=n):
                self.check_title(n)

    def test_separators_and_suffix(self):
        for sep in (" ", "  ", "，", ",", "\t", "\u3000"):
            with self.subTest(sep=sep):
                self.check_title(193, sep, "已打孔")

    def test_dont_consume_class_or_adjective_as_defense(self):
        for t in ("20 18圣骑士火炬", "1920极品野蛮人", "2 2 4 3 2"):
            self.assertFalse(any(m.group(2) == "防御" for m in _MARKED.finditer(t)))
