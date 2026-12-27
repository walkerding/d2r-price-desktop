"""Independent offline examples for the 0.1.57 result presentation contract."""
from dataclasses import fields
from pathlib import Path
import importlib
import inspect
import unittest

import result_criteria as rc
import result_format as rf
import result_view as rv
import bow_query, scepter_query, weapon_runeword_query, body_armor_runeword_query
from PySide6.QtWidgets import QApplication


class Criteria(unittest.TestCase):
    def test_catalog_coverage(self):
        covered = set(rc.FIELD_LABELS) | rc.SPECIAL | rc.NOT_FILTERS
        count = 0
        for path in [*Path(__file__).parent.glob("*query.py"), Path("core.py")]:
            mod = importlib.import_module(path.stem)
            for name, cls in vars(mod).items():
                if not (inspect.isclass(cls) and cls.__module__ == mod.__name__ and name.endswith("Settings")):
                    continue
                with self.subTest(settings=name):
                    self.assertFalse({f.name for f in fields(cls)} - covered)
                    args = {"family": "necro_head"} if name == "ClassOffhandQuerySettings" else {}
                    obj = cls(**args, cookie_header="TOP_SECRET", source="private-source",
                              season="测试赛季")
                    labels, text = rc.criteria(obj)
                    self.assertIn("测试赛季", text)
                    self.assertNotIn("TOP_SECRET", text)
                    self.assertNotIn("private-source", text)
                count += 1
        self.assertEqual(34, count)  # 33 specialized settings (incl. name lookup) plus generic equipment

    def test_white_bow_and_staff(self):
        query = bow_query.BowQuerySettings(base_code="amc", require_amazon_skill_3=True,
                  enhanced_damage=(10,15), attack_rating=(0,3), sockets=(0,5))
        labels, text = rc.criteria(query)
        for word in ("仕女长之弓", "亚马逊", "强化伤害：10–15", "准确：0–3", "孔数：0、5"):
            self.assertIn(word, text)
        row = bow_query.standardize_listing({"title":"大院长弓 3技能 5孔 永恒底材","price":"10"})
        cell = rv.compact(dict(row, group="matched"), rf.describe_row(row)[0], labels)
        self.assertIn("亚马逊弓和十字弓技能：+3", cell.splitlines()[0])
        self.assertIn("天然5孔", cell.splitlines()[0])
        _, staff = rc.criteria(bow_query.BowQuerySettings(staff=True, skill_conditions=(("传送",3),)))
        self.assertIn("双手法杖",staff)
        self.assertIn("传送：+3",staff)

    def test_active_route_only(self):
        _, text = rc.criteria(scepter_query.ScepterQuerySettings(route="天堂之拳",holy_bolt=2))
        self.assertIn("圣光弹：2",text)
        self.assertNotIn("祝福之锤",text)

    def test_runeword_human_labels_no_double_emission(self):
        mod=body_armor_runeword_query
        item=mod.item_for("enigma")
        var=item["variables"][0]
        cfg=mod.BodyArmorRunewordSettings(runeword_key="enigma",ranges={var["key"]:(1,2)})
        labels, text=rc.criteria(cfg)
        self.assertIn(var["label"],text)
        row=dict(module="body_armor_runeword",runeword="谜团",runeword_key="enigma",
                 values={var["key"]:1},group="matched")
        cell=rv.compact(row,rf.describe_row(row)[0],labels)
        self.assertEqual(cell.count(var["label"]+"=1"),1)
        if var["key"]!=var["label"]:
            self.assertNotIn(var["key"]+"=",cell)


class WrappedTable(unittest.TestCase):
    def test_responsive_height_and_last_affix_search(self):
        app=QApplication.instance() or QApplication([])
        v=rv.ResultView(rf.describe_row, lambda *_:None)
        try:
            v.resize(620,420)
            v.show()
            values={f"测试词条{i}":i for i in range(35)}
            row=dict(values=values,group="outside",reason="生命低于条件",price="3",
                     title="原始标题",shop_number="店甲",url="https://example.invalid/1")
            v.display({"outside":[row]},("测试词条0",))
            app.processEvents()
            app.processEvents()
            table=v.tables["outside"]
            self.assertTrue(table.wordWrap())
            text=table.item(0,1).text()
            self.assertIn("判定依据：生命低于条件",text)
            self.assertIn("其他属性：",text)
            self.assertIn("测试词条34=34",text)
            h=table.rowHeight(0)
            self.assertGreater(h,36)
            v.resize(1180,500)
            app.processEvents()
            app.processEvents()
            self.assertLess(table.rowHeight(0),h)
            v.search.setText("店甲 测试词条34")
            self.assertFalse(table.isRowHidden(0))
            table.selectRow(0)
            self.assertIs(v.selected()[1],row)
            self.assertIn("测试词条34=34",v.detail.toPlainText())
        finally:
            v.close()

class Acceptance(unittest.TestCase):
    def test_distinguish_final_intrinsic_and_unknown_fields(self):
        row = dict(group="matched", values={"伤害":12,"新字段":4}, final_values={"伤害":12})
        facts, _ = rf.describe_row(row)
        self.assertEqual([(x.key,x.source) for x in facts if hasattr(x,"key")],
                         [("伤害","intrinsic"),("新字段","intrinsic"),("伤害","final")])
        cell=rv.compact(row,facts,("伤害",))
        self.assertIn("伤害=12 · 挂单最终值：伤害=12",cell)
        self.assertIn("新字段=4",cell)
        self.assertEqual(cell,rv.compact(row,facts+facts,("伤害",)))

    def test_tal_rasha_helm_and_zero_sockets(self):
        import set_query, yellow_accessory_query as y
        row=dict(group="matched",module="set_item",item_key="tal_rasha_helm",values={"defense":99})
        facts,_=rf.describe_row(row)
        cell=rv.compact(row,facts,("防御",))
        self.assertEqual(1,cell.count("防御=99"))
        self.assertNotIn("defense",cell)
        self.assertIn("孔数：0",rc.criteria(y.YellowAccessorySettings(slot="helmet",sockets=0))[1])
        self.assertNotIn("孔数",rc.criteria(y.YellowAccessorySettings(slot="helmet",sockets=None))[1])

    def test_player_entry_and_six_ring_affixes(self):
        # Exercise app.main -> ui.run -> real MainWindow, with an offline
        # evaluate_rows response; no network traffic or browser launch.
        import app, ui, yellow_accessory_query as y
        from PySide6.QtCore import QTimer
        from types import SimpleNamespace
        application=QApplication.instance() or QApplication([])
        errors=[]
        def examine():
            try:
                win=next(w for w in application.topLevelWidgets() if isinstance(w,ui.MainWindow) and w.isVisible())
                cfg=y.YellowAccessorySettings(slot="ring",conditions=(
                    y.YellowAccessoryCondition("fcr",10,10),y.YellowAccessoryCondition("mana",60,90)))
                row=dict(title="黄戒指 10施法 70法力 18力量 32生命 30火抗 28电抗",price="8.90")
                result=y.evaluate_rows([row],cfg)
                win.worker=SimpleNamespace(settings=cfg)
                win.content_stack.setCurrentWidget(win.result_page)
                win.current_result=result
                win._render_result(result)
                table=win.result_tables["matched"]
                for width in (1100,1260,1600):
                    win.resize(width,800)
                    application.processEvents()
                    application.processEvents()
                    text=table.item(0,1).text()
                    self.assertEqual(text.count("="),6)
                    first,second=text.splitlines()[:2]
                    self.assertIn("=10",first)
                    self.assertIn("法力=70",first)
                    for val in (18,32,30,28):
                        self.assertIn(f"={val}",second)
                    self.assertGreaterEqual(table.rowHeight(0),table.sizeHintForRow(0))
                    self.assertEqual(table.item(0,3).text(),row["title"])
            except BaseException as exc:
                errors.append(exc)
            finally:
                for w in application.topLevelWidgets():
                    if isinstance(w,ui.MainWindow):
                        w.close()
                application.quit()
        QTimer.singleShot(0,examine)
        self.assertEqual(app.main(),0)
        if errors:
            raise errors[0]

class ReviewCases(unittest.TestCase):
    def test_runeword_base_fields_are_selected(self):
        cfg=weapon_runeword_query.WeaponRunewordSettings(runeword_key="grief",
              enhanced_damage=(10,15),attack_rating=(1,3),enhanced_durability=(10,15))
        row=dict(module="weapon_runeword",group="matched",runeword="悔恨",base="幻化之刃",
                 base_enhanced_damage=15,base_attack_rating=3,base_enhanced_durability=15)
        text=rv.compact(row,rf.describe_row(row)[0],rc.criteria(cfg)[0])
        for fact in ("底材ED：15%","底材AR：3","增强耐久：15%"):
            self.assertIn(fact,text.splitlines()[0])
        self.assertIn("幻化之刃",text.splitlines()[-1])
