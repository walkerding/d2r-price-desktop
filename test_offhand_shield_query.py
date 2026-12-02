from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest import mock

import offhand_shield_query as query


class OffhandShieldQueryTests(unittest.TestCase):
    def test_monarch_aliases_and_task_socket_are_recognized(self):
        row = query.standardize_monarch_listing({
            "title": "白统盾 147防 任务打孔必出4孔 精神底材",
            "price": "3",
        })
        self.assertEqual(row["base"], "统治者大盾")
        self.assertEqual(row["socket_state"], "task4")
        self.assertEqual(row["sockets"], 0)
        self.assertEqual(row["defense"], 147)
        self.assertEqual(row["form"], "未写")

    def test_monarch_rejects_explicit_completed_runeword(self):
        row = query.standardize_monarch_listing({
            "title": "统治者大盾 成品精神盾",
            "price": "8",
        })
        self.assertEqual(row["category"], "unrecognised")
        self.assertIn("已经完成", row["reason"])

    def test_paladin_aliases_and_duplicate_resistance_are_deduplicated(self):
        row = query.standardize_paladin_listing({
            "title": "45全抗 45抗 库盾 四孔库拉斯特盾 4S",
            "price": "5",
        })
        self.assertEqual(row["base"], "库拉斯特盾")
        self.assertEqual(row["socket_state"], "natural4")
        self.assertEqual(row["all_resistance"], 45)

        vortex = query.standardize_paladin_listing({
            "title": "无形旋风盾 41抗 任务打孔必出4孔",
            "price": "28",
        })
        self.assertEqual(vortex["base"], "漩涡盾")
        self.assertEqual(vortex["form"], "无形")
        self.assertEqual(vortex["socket_state"], "task4")
        self.assertEqual(vortex["all_resistance"], 41)

    def test_resistance_suffix_does_not_capture_ed_or_socket_numbers(self):
        for title, expected in (
            ("神圣小盾3孔38全抗6ED 168防御", 38),
            ("神圣小盾 43全抗11ED 四孔", 43),
            ("45全抗 4孔 45R 萨卡兰姆盾", 45),
            ("神圣小盾 所有抗性45", 45),
        ):
            with self.subTest(title=title):
                row = query.standardize_paladin_listing({
                    "title": title,
                    "price": "1",
                })
                self.assertEqual(row["all_resistance"], expected)

    def test_unlabelled_initial_resistance_shorthand_is_inferred(self):
        for title, expected in (
            ("39神圣轻圆盾[精][轻]箱", 39),
            ("４２有形四孔神圣小盾", 42),
        ):
            with self.subTest(title=title):
                row = query.standardize_paladin_listing({
                    "title": title,
                    "price": "1",
                })
                self.assertEqual(row["all_resistance"], expected)
                self.assertEqual(
                    row["all_resistance_source"],
                    "inferred_bare",
                )

        socket_only = query.standardize_paladin_listing({
            "title": "4孔神圣小盾",
            "price": "1",
        })
        self.assertIsNone(socket_only["all_resistance"])

    def test_non_elite_paladin_shields_are_not_guessed(self):
        heraldic = query.standardize_paladin_listing({
            "title": "44抗4孔纹章盾精神底材，关联神圣小盾圣骑士",
            "price": "1",
        })
        self.assertEqual(heraldic["category"], "unrecognised")
        self.assertEqual(heraldic["base"], "")
        self.assertIn("普通级或扩展级", heraldic["reason"])

        gilded = query.standardize_paladin_listing({
            "title": "无形骑士盾231防御45全抗45所有抗性饰金盾关联旋风盾漩涡盾",
            "price": "45",
        })
        self.assertEqual(gilded["category"], "unrecognised")
        self.assertEqual(gilded["base"], "")

    def test_paladin_query_filters_base_form_socket_and_resistance(self):
        raw = [
            {
                "title": "4孔 42全抗 神圣轻圆盾",
                "price": "16.8",
            },
            {
                "title": "无形3孔 41全抗 神圣小盾 飞龙底材",
                "price": "9",
            },
            {
                "title": "神圣轻圆盾 41全抗",
                "price": "2",
            },
            {
                "title": "1孔 45全抗 神圣轻圆盾",
                "price": "1",
            },
        ]
        result = query.evaluate_paladin_rows(
            raw,
            query.PaladinShieldQuerySettings(
                form="不限",
                sockets=(3, 4),
                resistance=(40, 43),
            ),
        )
        self.assertEqual(
            {row["title"] for row in result["groups"]["matched"]},
            {
                "4孔 42全抗 神圣轻圆盾",
                "无形3孔 41全抗 神圣小盾 飞龙底材",
            },
        )
        self.assertEqual(
            {row["title"] for row in result["groups"]["outside"]},
            {
                "1孔 45全抗 神圣轻圆盾",
                "神圣轻圆盾 41全抗",
            },
        )

    def test_paladin_tangible_query_treats_unmarked_form_as_tangible(self):
        result = query.evaluate_paladin_rows(
            [{"title": "45抗 库拉斯特盾 4孔", "price": "10"}],
            query.PaladinShieldQuerySettings(
                form="有形",
                sockets=(4,),
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(
            result["groups"]["matched"][0]["effective_form"],
            "有形（未标注无形）",
        )

    def test_monarch_defense_bounds_follow_form(self):
        self.assertEqual(query.monarch_defense_bounds("有形"), (133, 171))
        self.assertEqual(query.monarch_defense_bounds("无形"), (199, 256))
        self.assertEqual(query.monarch_defense_bounds("不限"), (133, 256))

    def test_shield_enhanced_defense_ranges_are_filtered(self):
        monarch_rows = [
            {"title": "白统盾 15ED 147防 任务4孔", "price": "15"},
            {"title": "白统盾 5ED 140防 任务4孔", "price": "5"},
        ]
        monarch = query.evaluate_monarch_rows(
            monarch_rows,
            query.MonarchShieldQuerySettings(
                sockets=(0,),
                enhanced_defense=(15, 15),
            ),
        )
        self.assertEqual(
            [row["price"] for row in monarch["groups"]["matched"]],
            ["15"],
        )
        self.assertEqual(
            {row["price"] for row in monarch["groups"]["outside"]},
            {"5"},
        )

        paladin_rows = [
            {"title": "4孔 42全抗 15ED 神圣轻圆盾", "price": "15"},
            {"title": "4孔 42全抗 5ED 神圣轻圆盾", "price": "5"},
        ]
        paladin = query.evaluate_paladin_rows(
            paladin_rows,
            query.PaladinShieldQuerySettings(
                sockets=(4,),
                enhanced_defense=(15, 15),
            ),
        )
        self.assertEqual(
            [row["price"] for row in paladin["groups"]["matched"]],
            ["15"],
        )
        self.assertEqual(
            {row["price"] for row in paladin["groups"]["outside"]},
            {"5"},
        )

    def test_combined_sample_pool_is_scoped_to_the_active_shield_module(self):
        rows = query._sample_rows()
        monarch = query.evaluate_monarch_rows(
            rows,
            query.MonarchShieldQuerySettings(),
        )
        paladin = query.evaluate_paladin_rows(
            rows,
            query.PaladinShieldQuerySettings(),
        )
        self.assertEqual(monarch["pool_size"], 108)
        self.assertEqual(paladin["pool_size"], 111)
        self.assertEqual(len(monarch["groups"]["matched"]), 106)
        self.assertEqual(len(monarch["groups"]["bundle"]), 2)
        self.assertEqual(len(paladin["groups"]["matched"]), 109)

    def test_live_fetch_uses_the_dd373_shield_category_not_a_keyword(self):
        captured = []

        class FakeChannel:
            def __init__(self, _fetcher) -> None:
                pass

            def query(self, request):
                captured.append(request)
                return SimpleNamespace(
                    listings=[],
                    warning=None,
                    has_more=False,
                    request_url="https://example.invalid/shields",
                )

        settings = query.MonarchShieldQuerySettings(
            season="新赛季",
            version="术士君临",
            mode="普通",
            max_pages=1,
        )
        with mock.patch.object(query.core, "Dd373Channel", FakeChannel):
            query.fetch_monarch_pool(settings)

        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0].kind, "category")
        self.assertEqual(captured[0].type_id, "tk989m")
        self.assertEqual(captured[0].sub_type_id, "hq0mah")
        self.assertIsNone(captured[0].keyword)


if __name__ == "__main__":
    unittest.main()
