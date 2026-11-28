# -*- coding: utf-8 -*-
import json
import unittest
from pathlib import Path
from unittest import mock

import shield_runeword_query as query


def listing(title: str, price: str = "10.00") -> dict:
    return {
        "title": title,
        "price": price,
        "url": "https://example.invalid/item",
        "shop_number": title,
        "dd373_labels": [],
    }


class ShieldRunewordTests(unittest.TestCase):
    def test_scope_is_the_five_confirmed_shield_runewords(self):
        self.assertEqual(
            [item["name"] for item in query.ITEMS],
            ["精神", "流放", "凤凰", "梦境", "灿烂"],
        )
        self.assertNotIn("先祖之誓", query.ITEM_BY_KEY)
        self.assertNotIn("韵律", query.ITEM_BY_KEY)

    def test_spirit_compact_values_and_monarch_base(self):
        row = query.standardize_listing(
            listing("35/108/8精神盾 统治者大盾"),
            query.item_for("spirit"),
        )
        self.assertEqual(row["base_code"], "uit")
        self.assertEqual(
            row["values"],
            {"fcr": 35, "mana": 108, "magic_absorb": 8},
        )

    def test_spirit_paladin_base_uses_base_resistance(self):
        rows = [
            listing("45全抗神圣小盾 35施法112法力8魔吸 精神盾"),
            listing("30全抗神圣小盾 35施法90法力4魔吸 精神盾"),
        ]
        result = query.evaluate_rows(
            rows,
            query.ShieldRunewordSettings(
                source="sample",
                runeword_key="spirit",
                base_type="paladin_elite",
                all_resistance=(40, 45),
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(
            result["groups"]["matched"][0]["base_all_resistance"],
            45,
        )

    def test_dd373_search_context_recovers_title_without_runeword_name(self):
        raw = listing("35FCR 41全抗 神圣轻圆盾", "3.00")
        raw["matched_terms"] = ["精神", "神圣轻圆盾"]
        result = query.evaluate_rows(
            [raw],
            query.ShieldRunewordSettings(
                source="sample",
                runeword_key="spirit",
                base_type="paladin_elite",
                base_code="pac",
                all_resistance=(40, 45),
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        row = result["groups"]["matched"][0]
        self.assertEqual(row["base_code"], "pac")
        self.assertEqual(row["base_all_resistance"], 41)
        self.assertEqual(row["values"]["fcr"], 35)
        self.assertEqual(row["runeword_source"], "variable_signature")

    def test_specific_base_filter_uses_bare_name_intersection_terms(self):
        terms = query.search_terms(
            query.ShieldRunewordSettings(
                runeword_key="spirit",
                base_type="paladin_elite",
                base_code="pab",
                all_resistance=(45, 45),
            )
        )
        self.assertIn("精神", terms)
        self.assertIn("神圣小盾", terms)
        self.assertIn("神圣小盾 45抗", terms)

    def test_bare_runeword_names_and_exile_alias_are_searchable(self):
        self.assertIn(
            "精神",
            query.search_terms(query.ShieldRunewordSettings(
                runeword_key="spirit"
            )),
        )
        self.assertIn(
            "凤凰",
            query.search_terms(query.ShieldRunewordSettings(
                runeword_key="phoenix"
            )),
        )
        self.assertIn(
            "梦境",
            query.search_terms(query.ShieldRunewordSettings(
                runeword_key="dream"
            )),
        )
        self.assertIn(
            "流亡",
            query.search_terms(query.ShieldRunewordSettings(
                runeword_key="exile"
            )),
        )

    def test_defense_placeholders_follow_base_and_form(self):
        self.assertEqual(
            query.defense_bounds(
                "spirit",
                "paladin_elite",
                "pab",
                "有形",
            ),
            (126, 182),
        )
        self.assertEqual(
            query.defense_bounds(
                "spirit",
                "paladin_elite",
                "pab",
                "无形",
            ),
            (189, 273),
        )

    def test_exile_parses_ethereal_paladin_shield(self):
        row = query.standardize_listing(
            listing("无形45全抗神圣小盾 16灵气255ED 流亡盾"),
            query.item_for("exile"),
        )
        self.assertEqual(row["form"], "无形")
        self.assertEqual(row["base_all_resistance"], 45)
        self.assertEqual(row["values"]["aura"], 16)
        self.assertEqual(row["values"]["enhanced_defense"], 255)

    def test_splendor_can_filter_necro_head_skill(self):
        rows = [
            listing("灿烂盾 死灵首级 +3剧毒新星 2孔"),
            listing("灿烂盾 死灵首级 +3骨矛 2孔"),
        ]
        result = query.evaluate_rows(
            rows,
            query.ShieldRunewordSettings(
                source="sample",
                runeword_key="splendor",
                base_type="necro_head",
                required_skill="剧毒新星",
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(
            result["groups"]["matched"][0]["skills"]["剧毒新星"],
            3,
        )

    def test_single_dream_shield_is_not_bundle_when_dream_jargon_is_usage(self):
        rows = [
            listing(
                "⭐g4⭐梦境盾⭐24打击⭐63全抗⭐25打宝25mf⭐"
                "45全抗神圣小盾底材⭐差点就30打击65全抗了⭐"
            ),
            listing("成品梦境 双梦骑士毕业之选 神圣小盾底材"),
            listing("拍2发 双梦三件套 梦境盾"),
        ]
        result = query.evaluate_rows(
            rows,
            query.ShieldRunewordSettings(
                source="sample",
                runeword_key="dream",
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 2)
        self.assertEqual(len(result["groups"]["bundle"]), 1)

    def test_rune_package_and_spirit_sword_are_not_shields(self):
        rows = [
            listing("一套做精神的符文，7+10+9+11，不包含底材"),
            listing("成品精神剑 35FCR"),
            listing("精神盾 35FCR 108法力 7吸收"),
        ]
        result = query.evaluate_rows(
            rows,
            query.ShieldRunewordSettings(
                source="sample",
                runeword_key="spirit",
            ),
        )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(len(result["groups"]["bundle"]), 1)
        self.assertEqual(len(result["groups"]["unrecognised"]), 1)

    def test_saved_market_sample_runs_for_all_five(self):
        path = (
            Path(__file__).resolve().parent
            / "runtime" / "runeword-research"
            / "shield-runeword-market-nonseason.json"
        )
        rows = json.loads(path.read_text(encoding="utf-8"))["listings"]
        self.assertGreater(len(rows), 700)
        for key in query.ITEM_BY_KEY:
            result = query.evaluate_rows(
                rows,
                query.ShieldRunewordSettings(
                    source="sample",
                    runeword_key=key,
                ),
            )
            self.assertGreater(result["pool_size"], 0, key)

    def test_live_fetch_progress_does_not_lose_runeword_context(self):
        class FakeFetcher:
            def __init__(self, *_args, **_kwargs):
                pass

            def fetch(self, _url):
                return type("Page", (), {"html": "<html></html>"})()

        class FakeChannel:
            def __init__(self, _fetcher):
                pass

            def query(self, query):
                return type("Result", (), {
                    "warning": None,
                    "listings": [],
                    "has_more": False,
                    "request_url": "https://example.invalid",
                })()

        messages = []
        with mock.patch.object(query.core, "Fetcher", FakeFetcher), \
                mock.patch.object(query.core, "Dd373Channel", FakeChannel):
            rows, errors, verification, _url = query.fetch_pool(
                query.ShieldRunewordSettings(
                    source="live",
                    runeword_key="spirit",
                    base_type="paladin_elite",
                    base_code="pac",
                    all_resistance=(42, 45),
                    season="非赛季",
                    mode="普通",
                    version="术士君临",
                    max_pages=1,
                ),
                progress=messages.append,
            )
        self.assertEqual(rows, [])
        self.assertEqual(errors, [])
        self.assertFalse(verification)
        self.assertTrue(messages)


if __name__ == "__main__":
    unittest.main()
