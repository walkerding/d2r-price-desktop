from __future__ import annotations

import json
import os
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import core
from d2rprice.channels.dd373 import parser as dd373_parser
from d2rprice.channels.dd373.urls import build_list_url
from d2rprice.models import Query
from unique_skill_pools import ormus_random_skill


class DesktopCoreTests(unittest.TestCase):
    def test_database_is_available(self):
        self.assertEqual(len(core.ITEMS), 402)

    def test_slot_and_equipment_category_terms_search_all_matching_items(self):
        necklaces = core.search_items("项链")
        self.assertEqual(len(necklaces), 13)
        self.assertTrue(all(row["slot"] == "项链" for row in necklaces))

        boots = core.search_items("鞋子")
        self.assertEqual(len(boots), 14)
        self.assertTrue(all(row["slot"] == "鞋子" for row in boots))

        body_armor = core.search_items("胸甲")
        self.assertEqual(len(body_armor), 37)
        self.assertTrue(all(row["slot"] == "衣服" for row in body_armor))

        shields = core.search_items("盾牌")
        self.assertGreaterEqual(len(shields), 25)
        self.assertTrue(any("盾" in row["slot"] for row in shields))

    def test_ormus_random_skill_pool_and_filtering(self):
        detail = core.item_detail("ormus-robes")
        self.assertEqual(detail["canonical_name"], "奥玛斯之袍")
        self.assertIn("奥马斯", detail["search"])
        self.assertIn("奥马斯", detail["aliases"])
        self.assertIn(
            "ormus-robes",
            {
                row["slug"]
                for row in core.search_items("奥马斯")
            },
        )
        self.assertEqual(len(detail["groups"]), 1)
        self.assertEqual(detail["groups"][0]["title"], "随机法师技能（+3）")
        self.assertEqual(len(detail["groups"][0]["options"]), 25)
        self.assertNotIn(
            "+3 至<技能> (仅限 <职业>)",
            detail["fixed"],
        )
        option_names = {
            option["name"]
            for option in detail["groups"][0]["options"]
        }
        self.assertEqual(
            [option["group"] for option in detail["groups"][0]["options"]],
            ["冰系"] * 8 + ["火系"] * 8 + ["电系"] * 9,
        )
        self.assertIn("火焰弹", option_names)
        self.assertIn("电荷弹", option_names)
        self.assertIn("冰球爆", option_names)
        self.assertNotIn("火焰箭", option_names)
        self.assertNotIn("闪电球", option_names)
        self.assertNotIn("冰爆", option_names)
        self.assertIn("暴风雪", option_names)
        self.assertNotIn("冰封球", option_names)
        self.assertNotIn("火焰精通", option_names)
        for option in detail["groups"][0]["options"]:
            self.assertEqual(
                ormus_random_skill(f"奥玛斯之袍 3{option['name']}"),
                option["name"],
            )
        for excluded in (
            "火焰精通",
            "冰冷精通",
            "闪电精通",
            "多头蛇",
            "冰封球",
        ):
            self.assertIsNone(ormus_random_skill(f"奥玛斯之袍 3{excluded}"))
        self.assertIsNone(ormus_random_skill("15闪电技能伤害 15冰伤"))

        row = core._standardize_listing(
            "ormus-robes",
            {"title": "奥玛斯之袍 3暴风雪 15冰伤 10回蓝", "price": "1"},
        )
        self.assertEqual(row["mutex_values"]["暴风雪"], 3)
        lightning = core._standardize_listing(
            "ormus-robes",
            {
                "title": "奥玛斯之袍 15电伤 +3闪电技能伤害",
                "price": "1",
            },
        )
        self.assertEqual(lightning["mutex_values"]["闪电"], 3)
        self.assertEqual(lightning["values"]["闪电技能伤害"], 15)
        self.assertFalse(lightning["conflicts"])
        common_alias = core._standardize_listing(
            "ormus-robes",
            {
                "title": "奥马斯 13冰伤 3暴风雪 冰法毕业衣服",
                "price": "1",
            },
        )
        self.assertEqual(common_alias["values"]["冰霜技能伤害"], 13)
        self.assertEqual(common_alias["mutex_values"]["暴风雪"], 3)
        self.assertFalse(common_alias["conflicts"])
        rows = [{"title": title, "price": "1"} for title in ['奥玛斯之袍 13冰伤 3暴风雪', '奥玛斯之袍 15冰伤 3暴风雪', '奥玛斯之袍 15电伤 3闪电']]
        with patch.object(core, "_load_sample", return_value=rows):
            result = core.run_query(
                "ormus-robes",
                core.QuerySettings(source="sample", mutex=("暴风雪",)),
            )
        self.assertEqual(len(result["groups"]["matched"]), 2)
        self.assertTrue(all(
            "暴风雪" in row["mutex"]
            for row in result["groups"]["matched"]
        ))

    def test_every_item_has_live_search_terms(self):
        missing = [
            slug for slug, item in core.DB.items()
            if not (item.get("search") or "").strip()
        ]
        self.assertEqual(missing, [])

    def test_user_value_tiers_cover_every_item(self):
        expected = {
            "high": 49,
            "common": 57,
            "valuable": 5,
            "other": 291,
        }
        actual = Counter(item["value_tier"] for item in core.ITEMS)
        self.assertEqual(actual, expected)
        self.assertEqual(core.ITEMS_BY_SLUG["griffons-eye"]["value_tier"], "high")
        self.assertEqual(
            core.ITEMS_BY_SLUG["the-atlantean"]["value_tier"],
            "other",
        )
        self.assertEqual(
            core.ITEMS_BY_SLUG["hellwardens-will"]["value_tier"],
            "valuable",
        )

    def test_new_jewels_use_element_based_display_names(self):
        expected = {
            "protectors-stone": "新珠子-物理",
            "protectors-frost": "新珠子-冰霜",
            "guardians-light": "新珠子-魔法",
            "guardians-thunder": "新珠子-闪电",
            "defenders-bile": "新珠子-毒素",
            "defenders-fire": "新珠子-火焰",
        }
        for slug, name in expected.items():
            self.assertEqual(core.ITEMS_BY_SLUG[slug]["name"], name)
            self.assertEqual(core.item_detail(slug)["name"], name)
        self.assertEqual(
            core.ITEMS_BY_SLUG["rainbow-facet"]["name"],
            "彩虹刻面",
        )

    def test_new_jewel_common_aliases_are_searchable(self):
        cases = {
            "新物珠": "protectors-stone",
            "新冰珠": "protectors-frost",
            "新魔法珠": "guardians-light",
            "新电珠": "guardians-thunder",
            "新毒珠": "defenders-bile",
            "新火珠": "defenders-fire",
        }
        for term, slug in cases.items():
            self.assertIn(
                slug,
                {row["slug"] for row in core.search_items(term)},
                term,
            )

    def test_sundering_charms_use_player_facing_names(self):
        expected = {
            "latent-flame-rift": "未升级的破火",
            "renewed-flame-rift": "升级后的破火",
            "latent-cold-rupture": "未升级的破冰",
            "renewed-cold-rupture": "升级后的破冰",
            "latent-crack-of-the-heavens": "未升级的破电",
            "renewed-crack-of-the-heavens": "升级后的破电",
            "latent-rotting-fissure": "未升级的破毒",
            "renewed-rotting-fissure": "升级后的破毒",
            "latent-bone-break": "未升级的破物",
            "renewed-bone-break": "升级后的破物",
            "latent-black-cleft": "未升级的破魔",
            "renewed-black-cleft": "升级后的破魔",
        }
        actual = {
            slug: core.ITEMS_BY_SLUG[slug]["name"]
            for slug in expected
        }
        self.assertEqual(actual, expected)
        self.assertEqual(
            core.ITEMS_BY_SLUG["latent-flame-rift"]["canonical_name"],
            "潜在的火焰裂隙",
        )

    def test_sundering_charm_colloquial_search_terms(self):
        for term in ("破火", "破冰", "破电", "破毒", "破物", "破魔"):
            self.assertEqual(len(core.search_items(term)), 2, term)
        self.assertEqual(
            {row["slug"] for row in core.search_items("破雾")},
            {"latent-bone-break", "renewed-bone-break"},
        )
        self.assertEqual(len(core.search_items("破免板")), 12)
        self.assertEqual(
            [row["slug"] for row in core.search_items("潜在的火焰裂隙")],
            ["latent-flame-rift"],
        )
        row = core._standardize_listing(
            "latent-flame-rift",
            {
                "title": "未升级的破火 +8火伤 +10经验",
                "price": "1",
            },
        )
        self.assertEqual(row["sale_scope"], "single")
        upgraded = core._standardize_listing(
            "renewed-flame-rift",
            {
                "title": "焕新的火焰裂隙，破火板，5高跑7火伤75法力22MF",
                "price": "1",
            },
        )
        self.assertTrue(upgraded["identity_confident"])
        self.assertEqual(
            upgraded["mutex_values"]["火焰技能伤害"],
            7,
        )
        self.assertEqual(
            core.DB["latent-flame-rift"]["search"].split(",")[0],
            "未升级破火",
        )
        self.assertEqual(
            core.DB["renewed-flame-rift"]["search"].split(",")[0],
            "升级破火",
        )
        wrong_version = core._standardize_listing(
            "latent-flame-rift",
            {"title": "升级破火板 满变", "price": "1"},
        )
        self.assertFalse(wrong_version["identity_confident"])
        self.assertIn("升级后", wrong_version["notes"][0])

        negated = core._standardize_listing(
            "latent-black-cleft",
            {"title": "没升级破魔板子", "price": "1"},
        )
        self.assertTrue(negated["identity_confident"])

    def test_d2core_translation_variants_are_searchable(self):
        self.assertEqual(
            [row["slug"] for row in core.search_items("抽动的挣扎")],
            ["twitchthroe"],
        )
        self.assertEqual(
            [row["slug"] for row in core.search_items("荣光锁帽")],
            ["coif-of-glory"],
        )
        search = core.DB["twitchthroe"]["search"].split(",")
        self.assertIn("抽动挣扎", search)
        self.assertIn("抽动的挣扎", search)

    def test_verified_cookie_header_loads_from_playwright_session(self):
        with TemporaryDirectory() as directory:
            runtime = Path(directory)
            (runtime / "dd373-session.json").write_text(
                json.dumps([
                    {"name": "session", "value": "abc", "domain": ".dd373.com"},
                    {"name": "ignored", "value": "x", "domain": ".example.com"},
                    {"name": "csrf", "value": "123", "domain": "www.dd373.com"},
                ]),
                encoding="utf-8",
            )
            header = core.load_cookie_header(runtime)
            self.assertIn("session=abc", header)
            self.assertIn("csrf=123", header)
            self.assertNotIn("ignored", header)

            (runtime / "dd373-cookies.txt").write_text(
                "fresh=value",
                encoding="utf-8",
            )
            self.assertEqual(core.load_cookie_header(runtime), "fresh=value")

    def test_live_fetch_deduplicates_across_pages(self):
        class FakeChannel:
            pages: list[int] = []

            def __init__(self, _fetcher):
                pass

            def query(self, query):
                self.pages.append(query.page)
                if query.page == 1:
                    listings = [
                        SimpleNamespace(
                            shop_number="1",
                            title="狮鹫之眼 20电伤",
                            price_cny="10",
                            url="u1",
                        ),
                        SimpleNamespace(
                            shop_number="2",
                            title="狮鹫之眼 15电伤",
                            price_cny="8",
                            url="u2",
                        ),
                    ]
                    return SimpleNamespace(
                        listings=listings,
                        warning="",
                        has_more=True,
                        request_url="",
                    )
                listings = [
                    SimpleNamespace(
                        shop_number="2",
                        title="狮鹫之眼 15电伤",
                        price_cny="8",
                        url="u2",
                    ),
                    SimpleNamespace(
                        shop_number="3",
                        title="狮鹫之眼 10电伤",
                        price_cny="5",
                        url="u3",
                    ),
                ]
                return SimpleNamespace(
                    listings=listings,
                    warning="",
                    has_more=False,
                    request_url="",
                )

        realm = next(row for row in core.realms() if row["is_default"])
        with patch.object(core, "Dd373Channel", FakeChannel):
            rows, errors, verification, _url = core._fetch_live(
                core.DB["griffons-eye"],
                pages=3,
                realm=realm,
                progress=None,
                cancelled=None,
                keyword_limit=1,
            )
        self.assertEqual(FakeChannel.pages, [1, 2])
        self.assertEqual([row["shop_number"] for row in rows], ["1", "2", "3"])
        self.assertEqual(errors, [])
        self.assertFalse(verification)

    def test_live_fetch_stops_on_verification_and_cancellation(self):
        class VerificationChannel:
            calls = 0

            def __init__(self, _fetcher):
                pass

            def query(self, _query):
                type(self).calls += 1
                return SimpleNamespace(
                    listings=[],
                    warning=core.WARNING_RATE_LIMITED,
                    has_more=True,
                    request_url="https://example.invalid/verify",
                )

        realm = next(row for row in core.realms() if row["is_default"])
        with patch.object(core, "Dd373Channel", VerificationChannel):
            rows, errors, verification, url = core._fetch_live(
                core.DB["griffons-eye"],
                pages=None,
                realm=realm,
                progress=None,
                cancelled=None,
                keyword_limit=1,
            )
        self.assertEqual(VerificationChannel.calls, 1)
        self.assertEqual(rows, [])
        self.assertTrue(verification)
        self.assertEqual(url, "https://example.invalid/verify")
        self.assertTrue(errors)

        class MustNotRunChannel:
            def __init__(self, _fetcher):
                raise AssertionError("cancelled fetch must not construct a channel")

        with patch.object(core, "Dd373Channel", MustNotRunChannel):
            rows, _errors, verification, _url = core._fetch_live(
                core.DB["griffons-eye"],
                pages=None,
                realm=realm,
                progress=None,
                cancelled=lambda: True,
                keyword_limit=1,
            )
        self.assertEqual(rows, [])
        self.assertFalse(verification)

    def test_removed_old_unique_charms_are_absent(self):
        old_slugs = {
            "the-black-cleft",
            "the-bone-break",
            "the-cold-rupture",
            "the-crack-of-the-heavens",
            "the-flame-rift",
            "the-rotting-fissure",
        }
        self.assertTrue(old_slugs.isdisjoint(core.ITEMS_BY_SLUG))

    def test_unified_dark_items_include_equipment_charms_and_jewel(self):
        self.assertEqual(core.ITEMS_BY_SLUG["griffons-eye"]["slot"], "头盔")
        self.assertEqual(core.ITEMS_BY_SLUG["annihilus"]["slot"], "USC")
        self.assertEqual(core.ITEMS_BY_SLUG["rainbow-facet"]["slot"], "镶嵌物")

    def test_griffon_detail_has_three_counted_variables(self):
        detail = core.item_detail("griffons-eye")
        counted = [row["text"] for row in detail["variable"] if row["counted"]]
        self.assertEqual(len(counted), 3)

    def test_mutex_alias_is_restored_for_opalvein(self):
        item = core.DB["opalvein"]
        config = core._config_for(item)
        parsed = core.equipment_query.parse_listing(
            "毒蛋白 3-6-2-2", 1, "", "", config
        )
        self.assertIn("毒素技能伤害", parsed.mutex)

    def test_opalvein_ek_and_lk_writings_are_correct(self):
        affixes = {
            row.get("t"): row.get("写法") or []
            for row in core.DB["opalvein"]["affixes"]
        }
        self.assertIn("EK", affixes["{v1}每次消灭恢复的法力"])
        self.assertIn("LK", affixes["{v1}每次消灭恢复的生命"])

    def test_valkyrie_wing_has_three_counted_variables(self):
        config = core._config_for(core.DB["valkyrie-wing"])
        self.assertEqual(
            [affix.name for affix in config.affixes],
            ["亚马逊技能等级", "强化防御", "每次消灭恢复的法力"],
        )

    def test_total_defense_does_not_conflict_with_enhanced_defense(self):
        config = core._config_for(core.DB["valkyrie-wing"])
        parsed = core.equipment_query.parse_listing(
            "女武神之翼 2亚马逊技能 271防御 174ED 2EK",
            1,
            "",
            "",
            config,
        )
        self.assertEqual(parsed.values["强化防御"], 174)
        self.assertNotIn("强化防御", parsed.conflicts)

    def test_socket_locked_item_is_detected(self):
        self.assertFalse(core.item_detail("griffons-eye")["socket_locked"])
        self.assertTrue(core.item_detail("crown-of-ages")["socket_locked"])

    def test_result_value_order_follows_item_definition(self):
        config = core._config_for(core.DB["griffons-eye"])
        values = {
            "防御": 150,
            "闪电技能伤害": 12,
            "-敌人的闪电抗性": 18,
        }
        ordered = core._ordered_values(values, config)
        expected = [
            info.key for info in config.infos if info.key in values
        ]
        self.assertEqual(list(ordered), expected)

    def test_all_weapon_subtypes_are_populated(self):
        kinds = Counter(
            item["weapon_kind"]
            for item in core.ITEMS
            if item["slot"] == "武器"
        )
        expected = {
            "斧", "剑", "钉头锤", "弓", "十字弓", "匕首", "长柄武器",
            "标枪", "权杖", "法杖", "爪子", "手杖", "长矛", "投掷武器", "法球",
        }
        self.assertEqual(set(kinds), expected)
        self.assertEqual(sum(kinds.values()), 212)
        self.assertTrue(all(count > 0 for count in kinds.values()))

    def test_weapon_classification_follows_base_item_type(self):
        expected = {
            "bing-sz-wang": "剑",
            "blackbogs-sharp": "匕首",
            "bloodthief": "长矛",
            "bonehew": "长柄武器",
            "demons-arch": "标枪",
            "dimoaks-hew": "长柄武器",
            "fleshrender": "钉头锤",
            "fleshripper": "匕首",
            "gargoyles-bite": "标枪",
            "hellslayer": "斧",
            "jade-talon": "爪子",
            "kelpie-snare": "长矛",
            "lacerator": "投掷武器",
            "pompeiis-wrath": "斧",
            "razortine": "长矛",
            "ribcracker": "法杖",
            "skull-splitter": "斧",
            "spectral-shard": "匕首",
            "stormspike": "匕首",
            "stormspire": "长柄武器",
            "the-jade-tan-do": "匕首",
            "the-meat-scraper": "长柄武器",
            "the-reapers-toll": "长柄武器",
            "tomb-reaver": "长柄武器",
            "warshrike": "投掷武器",
            "wizardspike": "匕首",
            "wraith-flight": "标枪",
        }
        actual = {
            slug: core.ITEMS_BY_SLUG[slug]["weapon_kind"]
            for slug in expected
        }
        self.assertEqual(actual, expected)

    def test_warlock_grimoire_is_not_listed_as_a_weapon(self):
        grimoire = core.ITEMS_BY_SLUG["measured-wrath"]
        self.assertEqual(grimoire["slot"], "副手（术士专用）")
        self.assertEqual(grimoire["weapon_kind"], "")

    def test_head_slots_split_general_and_class_specific_items(self):
        expected = {
            "头盔": 26,
            "头盔（野蛮人专用）": 4,
            "头盔（德鲁伊专用）": 4,
        }
        actual = Counter(
            item["slot"]
            for item in core.ITEMS
            if item["slot"].startswith("头盔")
        )
        self.assertEqual(actual, expected)
        self.assertEqual(core.ITEMS_BY_SLUG["arreats-face"]["slot"], "头盔（野蛮人专用）")
        self.assertEqual(core.ITEMS_BY_SLUG["cerebus-bite"]["slot"], "头盔（德鲁伊专用）")
        self.assertEqual(core.ITEMS_BY_SLUG["howltusk"]["slot"], "头盔")

    def test_offhand_slots_split_shields_and_class_specific_items(self):
        expected = {
            "副手（盾牌）": 22,
            "副手（死灵专用）": 3,
            "副手（术士专用）": 4,
            "副手（圣骑士专用）": 3,
        }
        actual = Counter(
            item["slot"]
            for item in core.ITEMS
            if item["slot"].startswith("副手")
        )
        self.assertEqual(actual, expected)
        self.assertEqual(core.ITEMS_BY_SLUG["alma-negra"]["slot"], "副手（圣骑士专用）")
        self.assertEqual(core.ITEMS_BY_SLUG["herald-of-zakarum"]["slot"], "副手（圣骑士专用）")

    def test_quest_amulet_is_removed(self):
        self.assertNotIn("amulet-of-the-viper", core.ITEMS_BY_SLUG)
        self.assertNotIn("蝮蛇护符", {item["name"] for item in core.ITEMS})

    def test_wraithstep_skills_are_one_mutex_group(self):
        detail = core.item_detail("wraithstep")
        self.assertEqual(len(detail["groups"]), 1)
        self.assertEqual(detail["groups"][0]["title"], "技能分支（三选一）")
        self.assertEqual(
            [option["text"] for option in detail["groups"][0]["options"]],
            ["恶魔技能", "邪术技能", "混沌技能"],
        )
        self.assertFalse(any("恶魔技能" in text for text in detail["fixed"]))
        self.assertFalse(any("邪术技能" in text for text in detail["fixed"]))
        self.assertFalse(any("混沌技能" in text for text in detail["fixed"]))

    def test_renewed_sunder_mutexes_keep_their_own_values(self):
        config = core._config_for(core.DB["renewed-bone-break"])
        title = "焕新白骨 90强化伤害 20MF 30生命 10跑速 10魔法伤害降低"
        matched = core._matched_mutex_values(title, config)
        values = {entry["name"]: entry["value"] for entry in matched}
        self.assertEqual(values["强化伤害"], 90)
        self.assertEqual(values["额外几率获得魔法物品"], 20)
        self.assertEqual(values["生命"], 30)
        self.assertEqual(values["更快速跑步/步行"], 10)
        self.assertEqual(values["魔法伤害降低"], 10)
        self.assertNotIn("伤害降低", values)

    def test_renewed_sunder_mutex_ranges_filter_by_option_value(self):
        raw = [
            {
                "title": "焕新白骨 90强化伤害 20MF 30生命 10跑速 10魔法伤害降低",
                "price": "20",
                "url": "https://example.invalid/1",
            },
            {
                "title": "焕新白骨 80强化伤害 15MF 20生命 5跑速 5魔法伤害降低",
                "price": "10",
                "url": "https://example.invalid/2",
            },
        ]
        settings = core.QuerySettings(
            source="sample",
            ranges={
                "强化伤害": (85, 100),
                "魔法伤害降低": (8, 10),
            },
            mutex=("强化伤害", "魔法伤害降低"),
        )
        with patch.object(core, "_load_sample", return_value=raw):
            result = core.run_query("renewed-bone-break", settings)
        self.assertEqual(result["pool_size"], 2)
        self.assertEqual(
            [row["price"] for row in result["groups"]["matched"]],
            ["20"],
        )
        self.assertEqual(len(result["groups"]["outside"]), 1)

    def test_renewed_sunder_uses_common_player_abbreviations(self):
        row = core._standardize_listing(
            "renewed-bone-break",
            {
                "title": (
                    "93ED，24打击恢复破物理板，焕新的白骨裂纹，"
                    "关键两缀极高的物理职业必备"
                ),
                "price": "1",
            },
        )
        self.assertEqual(row["mutex_values"]["强化伤害"], 93)
        self.assertEqual(row["mutex_values"]["更快速打击回复"], 24)
        self.assertEqual(row["confidence"], "partial")

        compact_resistance = core._standardize_listing(
            "renewed-black-cleft",
            {"title": "焕新的漆黑裂痕，减8抗", "price": "1"},
        )
        self.assertEqual(
            compact_resistance["mutex_values"]["-敌人的魔法抗性"],
            8,
        )
        labeled_resistance = core._standardize_listing(
            "renewed-flame-rift",
            {"title": "焕新的火焰裂隙 -6火焰抗性", "price": "1"},
        )
        self.assertEqual(
            labeled_resistance["mutex_values"]["-敌人的火焰抗性"],
            6,
        )

    def test_renewed_sunder_signed_resistance_shorthands(self):
        cases = (
            (
                "renewed-crack-of-the-heavens",
                "焕新的天堂裂痕 破电 -10电抗 20打击恢复",
                "-敌人的闪电抗性",
            ),
            (
                "renewed-cold-rupture",
                "焕新的寒冰裂口 破冰 -10冰抗 20打击恢复",
                "-敌人的冰霜抗性",
            ),
            (
                "renewed-rotting-fissure",
                "焕新的腐烂裂迹 破毒 -10毒抗 20打击恢复",
                "-敌人的毒素抗性",
            ),
            (
                "renewed-bone-break",
                "焕新的白骨裂纹 破物 -10物抗 20打击恢复",
                "-敌人的物理伤害抗性",
            ),
            (
                "renewed-flame-rift",
                "焕新的火焰裂隙 破火 -10 8属性 20FHR",
                "-敌人的火焰抗性",
            ),
            (
                "renewed-black-cleft",
                "焕新的漆黑裂痕 破魔 -10 8属性 20FHR",
                "-敌人的魔法抗性",
            ),
        )
        for slug, title, field in cases:
            with self.subTest(slug=slug, title=title):
                row = core._standardize_listing(
                    slug,
                    {"title": title, "price": "1"},
                )
                self.assertEqual(row["mutex_values"].get(field), 10)

    def test_renewed_sunder_sign_disambiguation_does_not_create_false_hits(
        self,
    ):
        positive = core._standardize_listing(
            "renewed-crack-of-the-heavens",
            {
                "title": "焕新的天堂裂痕 +10电抗 8属性 20FHR",
                "price": "1",
            },
        )
        self.assertEqual(
            positive["mutex_values"].get("闪电技能伤害"),
            10,
        )
        self.assertNotIn(
            "-敌人的闪电抗性",
            positive["mutex_values"],
        )

        non_resistance = core._standardize_listing(
            "renewed-crack-of-the-heavens",
            {
                "title": "破电板 赛季刚出炉 +9%电伤 32HP - 10%魔伤",
                "price": "1",
            },
        )
        self.assertNotIn(
            "-敌人的闪电抗性",
            non_resistance["mutex_values"],
        )
        standalone_percent = core._standardize_listing(
            "renewed-crack-of-the-heavens",
            {
                "title": "焕新的天堂裂痕 破电 -10%魔伤 20打击恢复",
                "price": "1",
            },
        )
        self.assertNotIn(
            "-敌人的闪电抗性",
            standalone_percent["mutex_values"],
        )

    def test_renewed_sunder_minus_ten_filter_matches_real_title_shapes(self):
        raw = [
            {
                "title": "焕新的天堂裂痕 破电 -10电抗 20打击恢复",
                "price": "10",
            },
            {
                "title": "极品麻花破电 -10 8属性 20FHR",
                "price": "12",
            },
            {
                "title": "焕新的天堂裂痕 +10电抗 8属性 20FHR",
                "price": "3",
            },
            {
                "title": "破电板 赛季刚出炉 +9%电伤 32HP - 10%魔伤",
                "price": "4",
            },
        ]
        settings = core.QuerySettings(
            source="sample",
            ranges={"-敌人的闪电抗性": (10, 10)},
            mutex=("-敌人的闪电抗性",),
        )
        with patch.object(core, "_load_sample", return_value=raw):
            result = core.run_query(
                "renewed-crack-of-the-heavens",
                settings,
            )
        self.assertEqual(
            [row["price"] for row in result["groups"]["matched"]],
            ["10", "12"],
        )

    def test_latent_sunder_rejects_renewed_only_properties(self):
        row = core._standardize_listing(
            "latent-cold-rupture",
            {
                "title": (
                    "潜在的寒冰裂口，破冰板，+14冰伤 +6全属性 "
                    "+25生命 +8免伤"
                ),
                "price": "1",
            },
        )
        self.assertFalse(row["identity_confident"])
        self.assertIn("升级后的破免板", row["notes"][0])
        self.assertEqual(row["confidence"], "empty")

        wrong_version = core._standardize_listing(
            "renewed-bone-break",
            {"title": "旧破物20不可升级白骨", "price": "1"},
        )
        self.assertFalse(wrong_version["identity_confident"])
        self.assertIn("未升级的破免板", wrong_version["notes"][0])

    def test_latent_sunder_has_canonical_resistance_fields(self):
        detail = core.item_detail("latent-flame-rift")
        self.assertEqual(
            [row["key"] for row in detail["variable"]],
            ["-敌人的火焰抗性"],
        )
        row = core._standardize_listing(
            "latent-flame-rift",
            {"title": "未升级破火 -76火焰抗性", "price": "1"},
        )
        self.assertEqual(row["values"]["-敌人的火焰抗性"], 76)
        self.assertEqual(row["confidence"], "trusted")

    def test_real_sunder_titles_complete_the_range_filter_loop(self):
        raw = [
            {
                "title": (
                    "93ED，24打击恢复破物理板，焕新的白骨裂纹，"
                    "关键两缀极高的物理职业必备"
                ),
                "price": "30",
            },
            {
                "title": "焕新的白骨裂纹，80ED，14打击恢复，20生命",
                "price": "10",
            },
            {
                "title": "焕新的白骨裂纹",
                "price": "5",
            },
            {
                "title": "潜在的白骨裂纹，未升级破物板",
                "price": "3",
            },
        ]
        settings = core.QuerySettings(
            source="sample",
            ranges={"强化伤害": (90, 100)},
            mutex=("强化伤害",),
        )
        with patch.object(core, "_load_sample", return_value=raw):
            result = core.run_query("renewed-bone-break", settings)
        self.assertEqual(
            [row["price"] for row in result["groups"]["matched"]],
            ["30"],
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["outside"]],
            ["10"],
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["unknown"]],
            ["5"],
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["unrecognised"]],
            ["3"],
        )

    def test_all_renewed_sunder_groups_expose_numeric_ranges(self):
        slugs = [
            slug for slug in core.DB
            if slug.startswith("renewed-")
        ]
        self.assertEqual(len(slugs), 6)
        for slug in slugs:
            groups = core.item_detail(slug)["groups"]
            self.assertEqual(len(groups), 5, slug)
            for group in groups:
                self.assertTrue(group["options"], slug)
                for option in group["options"]:
                    self.assertIsInstance(option["minimum"], int, slug)
                    self.assertIsInstance(option["maximum"], int, slug)
                    self.assertLess(
                        option["minimum"],
                        option["maximum"],
                        f"{slug}: {option['name']}",
                    )

    def test_standardized_listing_has_canonical_schema(self):
        expected_keys = {
            "schema_version",
            "slug",
            "title",
            "price",
            "url",
            "shop_number",
            "values",
            "value_labels",
            "mutex",
            "mutex_values",
            "derived",
            "jewel",
            "final_values",
            "overflow",
            "conflicts",
            "qualitative",
            "sale_scope",
            "bundle_reason",
            "identity_confident",
            "confidence",
            "missing_fields",
            "notes",
        }
        sample = {"title": "狮鹫之眼 175防御", "price": "1"}
        row = core._standardize_listing("griffons-eye", sample)
        self.assertEqual(set(row), expected_keys)
        self.assertEqual(row["schema_version"], core.STANDARDIZATION_SCHEMA_VERSION)
        self.assertEqual(row["slug"], "griffons-eye")
        self.assertIn(
            row["confidence"],
            {
                "trusted", "partial", "conflict", "identity_only",
                "overflow", "empty", "blind", "bundle",
            },
        )

    @unittest.skipUnless(os.environ.get("D2R_LEGACY_TESTS") == "1", "archived market fixtures")
    def test_representative_real_samples_standardize_without_crashing(self):
        slugs = (
            "griffons-eye",
            "opalvein",
            "wraithstep",
            "ars-aldiabolos",
            "herald-of-zakarum",
        )
        rows = 0
        for slug in slugs:
            detail = core.item_detail(slug)
            config = core._config_for(core.DB[slug])
            for sample in core._load_sample(core.DB[slug]):
                row = core._standardize_listing(
                    slug,
                    sample,
                    detail=detail,
                    config=config,
                )
                self.assertEqual(row["slug"], slug)
                self.assertIsInstance(row["values"], dict)
                self.assertIsInstance(row["mutex_values"], dict)
                self.assertIsInstance(row["derived"], dict)
                rows += 1
        self.assertGreaterEqual(rows, 90)

    def test_rainbow_listing_uses_the_same_canonical_schema(self):
        row = core._standardize_listing(
            "rainbow-facet",
            {"title": "彩虹刻面 -3+4冰珠", "price": "10"},
        )
        self.assertEqual(row["schema_version"], core.STANDARDIZATION_SCHEMA_VERSION)
        self.assertTrue(row["identity_confident"])
        self.assertEqual(row["values"], {"技能伤害": 4, "-敌人抗性": 3})
        self.assertEqual(row["mutex"], ["冰霜"])

    def test_common_seller_aliases_fill_structured_values(self):
        cases = (
            ("steel-shade", "钢影11火吸", "火焰伤害吸收", 11),
            ("wisp-projector", "鬼火投射者+15电吸", "闪电伤害吸收", 15),
            ("nightwings-veil", "12%冰伤 夜翼面纱", "冰霜技能伤害", 12),
            ("nightwings-veil", "13冰伤夜翼面纱", "冰霜技能伤害", 13),
            ("soul-drainer", "吸魂者 6LM 7LL", "击中时偷取生命", 7),
            ("chance-guards", "运气守护32MF", "额外几率获得魔法物品", 32),
            ("ars-dulmephistos", "墨菲斯托斯之术-18魔法抗性",
             "-敌人的魔法抗性", 18),
            ("bloodletter", "3旋风3利刃放血者",
             "至旋风斩(仅限野蛮人)", 3),
            ("entropy-locket", "熵之护符，9魔法伤害",
             "魔法技能伤害", 9),
            ("the-atlantean", "亚特兰蒂斯 265EF",
             "强化伤害", 265),
        )
        for slug, title, field, expected in cases:
            row = core._standardize_listing(
                slug,
                {"title": title, "price": "1"},
            )
            self.assertEqual(row["values"].get(field), expected, title)

    def test_abbreviated_all_resistance_is_not_assigned_to_defense(self):
        abbreviated = core._standardize_listing(
            "kiras-guardian",
            {"title": "奇拉的守护 62抗", "price": "1"},
        )
        self.assertEqual(abbreviated["values"]["所有抗性"], 62)
        self.assertNotIn("防御", abbreviated["values"])

        row = core._standardize_listing(
            "kiras-guardian",
            {"title": "59全抗奇拉的守护", "price": "1"},
        )
        self.assertEqual(row["values"]["所有抗性"], 59)
        self.assertNotIn("防御", row["values"])

    def test_identity_only_listing_is_unknown_not_unrecognised(self):
        raw = [{
            "title": "狮鹫之眼",
            "price": "10",
            "url": "https://example.invalid/identity-only",
        }]
        with patch.object(core, "_load_sample", return_value=raw):
            result = core.run_query(
                "griffons-eye",
                core.QuerySettings(source="sample"),
            )
        self.assertEqual(len(result["groups"]["unknown"]), 1)
        self.assertEqual(len(result["groups"]["unrecognised"]), 0)
        self.assertEqual(
            result["groups"]["unknown"][0]["confidence"],
            "empty",
        )

    def test_longer_item_name_rejects_nested_false_identity(self):
        ghostflame = core._standardize_listing(
            "ghostflame",
            {"title": "鬼火投射者16电吸15mf", "price": "1"},
        )
        self.assertFalse(ghostflame["identity_confident"])
        self.assertIn("鬼火投射者", ghostflame["notes"][0])

        standalone = core._standardize_listing(
            "ghostflame",
            {"title": "鬼火 传说匕刺", "price": "1"},
        )
        self.assertTrue(standalone["identity_confident"])

    def test_reference_replacement_title_does_not_price_reference_item(self):
        mang = core._standardize_listing(
            "mang-songs-lesson",
            {
                "title": "曼宋的教诲的平替——温达的智慧",
                "price": "1",
            },
        )
        self.assertFalse(mang["identity_confident"])
        self.assertIn("温达的智慧", mang["notes"][0])

        ondal = core._standardize_listing(
            "ondals-wisdom",
            {
                "title": "曼宋的教诲的平替——温达的智慧",
                "price": "1",
            },
        )
        self.assertTrue(ondal["identity_confident"])

        mang_reverse = core._standardize_listing(
            "mang-songs-lesson",
            {
                "title": "温达的智慧是曼宋的教诲的平替",
                "price": "1",
            },
        )
        self.assertFalse(mang_reverse["identity_confident"])

    def test_gift_listing_does_not_price_the_gift_item(self):
        cases = (
            ("infernostride", "矮人之星送地狱阔步和木槌，蛮子3件套"),
            ("crescent-moon-amulet", "狼王之鬃177ed，送新月护符"),
            ("the-reapers-toll", "187ed 督瑞尔之壳 送死神丧钟长柄"),
        )
        for slug, title in cases:
            row = core._standardize_listing(
                slug,
                {"title": title, "price": "1"},
            )
            self.assertFalse(row["identity_confident"], title)
            self.assertIn("赠品", row["notes"][0])
            self.assertEqual(row["sale_scope"], "bundle")
            self.assertEqual(row["confidence"], "bundle")

    def test_multi_item_and_multi_quantity_titles_are_bundles(self):
        cases = (
            ("demon-machine", "恶魔机弩/诸葛/赠送随机乌鸦戒指"),
            ("bloodletter", "放血者 3旋风斩 3利刃精通 一对儿打包"),
            ("frostburn", "拍1任选2件 霜燃 / 法师之拳"),
            ("griffons-eye", "整套：狮鹫之眼+安达莉尔的面貌+岁月之冠"),
            ("griffons-eye", "狮鹫之眼+安达莉尔的面貌+岁月之冠"),
            ("protectors-frost", "新冰珠 773 575 654 664 先买先挑"),
        )
        for slug, title in cases:
            row = core._standardize_listing(
                slug,
                {"title": title, "price": "1"},
            )
            self.assertEqual(row["sale_scope"], "bundle", title)
            self.assertTrue(row["bundle_reason"])

    def test_related_item_marketing_is_not_a_bundle(self):
        cases = (
            (
                "guardians-thunder",
                "有形格里芬，狮鹫之眼，已镶嵌守护者之雷",
            ),
            ("sling", "投石索，传送戒指，-3-13-18"),
            (
                "spellsteel",
                "钢铁魔咒，传送、衰老斧，佣兵刷金币野蛮人标配",
            ),
        )
        for slug, title in cases:
            row = core._standardize_listing(
                slug,
                {"title": title, "price": "1"},
            )
            self.assertEqual(row["sale_scope"], "single", title)

    def test_bundle_rows_are_excluded_from_matching(self):
        raw = [
            {"title": "运气守护32MF", "price": "10"},
            {"title": "运气守护随机属性送金色包袱", "price": "1"},
        ]
        with patch.object(core, "_load_sample", return_value=raw):
            result = core.run_query(
                "chance-guards",
                core.QuerySettings(source="sample"),
            )
        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(len(result["groups"]["bundle"]), 1)
        self.assertNotIn("recommend", result)

    def test_out_of_range_numeric_values_do_not_enter_price_reference(self):
        row = core._standardize_listing(
            "deaths-web",
            {"title": "死亡之网 破隐法杖 -51%毒抗", "price": "5"},
        )
        self.assertEqual(row["confidence"], "overflow")
        self.assertEqual(row["overflow"]["-敌人的毒素抗性"], 51)
        self.assertEqual(row["final_values"]["-敌人的毒素抗性"], 51)
        self.assertTrue(any("未执行反推" in note for note in row["notes"]))

        with patch.object(core, "_load_sample", return_value=[{
            "title": "死亡之网 破隐法杖 -51%毒抗",
            "price": "5",
        }]):
            result = core.run_query(
                "deaths-web",
                core.QuerySettings(source="sample"),
            )
        self.assertEqual(len(result["groups"]["over"]), 1)
        self.assertEqual(len(result["groups"]["matched"]), 0)
        self.assertNotIn("recommend", result)

    def test_final_defense_is_preserved_as_a_derived_value(self):
        row = core._standardize_listing(
            "harlequin-crest",
            {"title": "谐角之冠 军帽 133防御", "price": "1"},
        )
        self.assertEqual(row["derived"]["成品防御"], 133)
        self.assertEqual(row["confidence"], "trusted")
        self.assertEqual(row["values"]["防御"], 133)

    def test_harlequin_crest_exposes_implicit_base_defense_range(self):
        self.assertEqual(
            [row["slug"] for row in core.search_items("斜角之冠")],
            ["harlequin-crest"],
        )
        detail = core.item_detail("harlequin-crest")
        self.assertTrue(detail["implicit_defense"])
        self.assertEqual(
            detail["defense_bounds"],
            {"不限": [98, 211], "有形": [98, 141], "无形": [147, 211]},
        )
        defense = next(
            row for row in detail["variable"] if row["key"] == "防御"
        )
        self.assertTrue(defense["implicit"])
        self.assertEqual((defense["minimum"], defense["maximum"]), (98, 211))

        tangible = core._standardize_listing(
            "harlequin-crest",
            {"title": "谐角之冠 军帽 141防御", "price": "1"},
        )
        self.assertEqual(tangible["values"]["防御"], 141)
        self.assertEqual(tangible["confidence"], "trusted")

        ethereal = core._standardize_listing(
            "harlequin-crest",
            {"title": "无形谐角之冠 军帽 211防御", "price": "1"},
        )
        self.assertEqual(ethereal["values"]["防御"], 211)
        self.assertEqual(ethereal["derived"]["形态"], "无形")

        # Items that already carry an explicit defense/ED affix must not get
        # a second implicit defense field.
        self.assertFalse(core.item_detail("griffons-eye")["implicit_defense"])
        self.assertFalse(core.item_detail("andariels-visage")["implicit_defense"])

    def test_harlequin_crest_defense_range_filters_without_hiding_identity_only(
        self,
    ):
        raw = [
            {"title": "谐角之冠 军帽 141防御", "price": "10"},
            {"title": "谐角之冠 军帽 140防御", "price": "8"},
            {"title": "谐角之冠 军帽", "price": "1"},
        ]
        with patch.object(core, "_load_sample", return_value=raw):
            unfiltered = core.run_query(
                "harlequin-crest",
                core.QuerySettings(source="sample"),
            )
            filtered = core.run_query(
                "harlequin-crest",
                core.QuerySettings(
                    source="sample",
                    ranges={"防御": (141, 141)},
                ),
            )
        self.assertEqual(len(unfiltered["groups"]["matched"]), 3)
        self.assertEqual(
            [row["price"] for row in filtered["groups"]["matched"]],
            ["10"],
        )
        self.assertEqual(
            [row["price"] for row in filtered["groups"]["outside"]],
            ["8"],
        )
        self.assertEqual(
            [row["price"] for row in filtered["groups"]["unknown"]],
            ["1"],
        )

    def test_eschutas_temper_aliases_and_compact_elemental_values(self):
        self.assertEqual(
            [row["slug"] for row in core.search_items("艾里希的脾气")],
            ["eschutas-temper"],
        )
        row = core._standardize_listing(
            "eschutas-temper",
            {
                "title": "艾斯屈塔的脾气 3技能 18电 18火 22能量",
                "price": "1",
            },
        )
        self.assertEqual(row["values"], {
            "巫师技能等级": 3,
            "闪电技能伤害": 18,
            "火焰技能伤害": 18,
            "能量": 22,
        })
        self.assertEqual(row["confidence"], "trusted")

        # The old aligned-number fallback sometimes invented a second
        # elemental value from an unrelated number. Compact parsing must only
        # consume numbers directly attached to an element.
        partial = core._standardize_listing(
            "eschutas-temper",
            {
                "title": "艾斯屈塔的脾气 3技能 20电 24精力",
                "price": "1",
            },
        )
        self.assertEqual(partial["values"], {
            "巫师技能等级": 3,
            "闪电技能伤害": 20,
            "能量": 24,
        })
        self.assertNotIn("火焰技能伤害", partial["values"])

    def test_compact_elemental_damage_is_reused_by_other_items(self):
        nightwing = core._standardize_listing(
            "nightwings-veil",
            {"title": "夜翼面纱 15冰 20敏捷", "price": "1"},
        )
        self.assertEqual(nightwing["values"]["冰霜技能伤害"], 15)

        ormus = core._standardize_listing(
            "ormus-robes",
            {
                "title": "奥马斯的长袍 3闪电系技能 15电 15火伤",
                "price": "1",
            },
        )
        self.assertEqual(ormus["values"]["闪电技能伤害"], 15)
        self.assertEqual(ormus["values"]["火焰技能伤害"], 15)

    def test_eschutas_temper_full_filter_and_skill_only_filter(self):
        raw = [
            {
                "title": "+3+20电+20火+30能量 艾斯屈塔的脾气",
                "price": "20",
            },
            {
                "title": "艾斯屈塔的脾气 3技能 18电 18火 22能量",
                "price": "15",
            },
            {
                "title": "艾斯屈塔的脾气 2技能 20电 20火 30能量",
                "price": "5",
            },
        ]
        full = core.QuerySettings(
            source="sample",
            ranges={
                "巫师技能等级": (3, 3),
                "闪电技能伤害": (20, 20),
                "火焰技能伤害": (20, 20),
                "能量": (30, 30),
            },
        )
        skill_only = core.QuerySettings(
            source="sample",
            ranges={"巫师技能等级": (3, 3)},
        )
        with patch.object(core, "_load_sample", return_value=raw):
            full_result = core.run_query("eschutas-temper", full)
            skill_result = core.run_query("eschutas-temper", skill_only)
        self.assertEqual(
            [row["price"] for row in full_result["groups"]["matched"]],
            ["20"],
        )
        self.assertEqual(
            [row["price"] for row in skill_result["groups"]["matched"]],
            ["15", "20"],
        )
        self.assertEqual(
            [row["price"] for row in skill_result["groups"]["outside"]],
            ["5"],
        )

    def test_generic_alias_terms_are_included_in_live_route(self):
        route_terms = core._route_for(core.DB["eschutas-temper"])[2]
        self.assertIn("艾里希的脾气", route_terms)
        self.assertIn("艾丝屈塔的脾气", route_terms)
        self.assertIn(
            "斜角之冠",
            core._route_for(core.DB["harlequin-crest"])[2],
        )

        sunder_terms = core._route_for(core.DB["renewed-bone-break"])[2]
        self.assertIn("破免板", sunder_terms)
        self.assertIn("焕新破物", sunder_terms)

    def test_unique_form_filter_infers_non_ethereal_when_omitted(self):
        rows = [{"title": title, "price": "1"} for title in ['谐角之冠 135防御', '无形谐角之冠 180防御']]
        with patch.object(core, "_load_sample", return_value=rows):
            result = core.run_query(
                "harlequin-crest",
                core.QuerySettings(
                    source="sample",
                    states={"形态": "有型"},
                ),
            )

        self.assertEqual(len(result["groups"]["matched"]), 1)
        self.assertEqual(result["groups"]["unknown"], [])
        self.assertTrue(all(
            row["derived"].get("形态") != "无形"
            for row in result["groups"]["matched"]
        ))
        self.assertTrue(any(
            "无形" in row["title"]
            for row in result["groups"]["outside"]
        ))

    def test_unique_form_state_and_natural_form_rules(self):
        def state_keys(slug):
            return {
                state["key"]
                for state in core.item_detail(slug)["states"]
            }

        self.assertNotIn("形态", state_keys("the-stone-of-jordan"))
        self.assertNotIn("形态", state_keys("maras-kaleidoscope"))
        self.assertNotIn("形态", state_keys("azurewrath"))
        self.assertNotIn("形态", state_keys("wraith-flight"))
        self.assertIn("形态", state_keys("harlequin-crest"))

        self.assertIsNone(
            core._standardize_listing(
                "harlequin-crest",
                {"title": "谐角之冠 军帽", "price": "1"},
            )["derived"]["形态"]
        )
        self.assertEqual(
            core._standardize_listing(
                "harlequin-crest",
                {"title": "非无形 谐角之冠 军帽", "price": "1"},
            )["derived"]["形态"],
            "有型",
        )
        self.assertEqual(
            core._standardize_listing(
                "azurewrath",
                {"title": "碧蓝怒火", "price": "1"},
            )["derived"]["形态"],
            "有型",
        )
        self.assertEqual(
            core._standardize_listing(
                "wraith-flight",
                {"title": "死灵夜翔", "price": "1"},
            )["derived"]["形态"],
            "无形",
        )
        self.assertIsNone(
            core._standardize_listing(
                "the-stone-of-jordan",
                {"title": "乔丹之石", "price": "1"},
            )["derived"]["形态"]
        )

    def test_form_text_parser_handles_negated_wording(self):
        detect = core.template_parse.detect_ethereal
        self.assertEqual(detect("非无形军帽"), "有型")
        self.assertEqual(detect("不是无形"), "有型")
        self.assertEqual(detect("非ETH军帽"), "有型")
        self.assertEqual(detect("非有形"), "无形")
        self.assertEqual(detect("不是有形"), "无形")
        self.assertIsNone(detect("有形/无形 可选"))

        wraithstep = core._standardize_listing(
            "wraithstep",
            {"title": "107怨灵步", "price": "1"},
        )
        self.assertEqual(wraithstep["derived"]["成品防御"], 107)

    def test_magic_damage_reduction_is_not_magic_skill_damage(self):
        row = core._standardize_listing(
            "entropy-locket",
            {"title": "熵之护符 10魔法伤害降低", "price": "1"},
        )
        self.assertEqual(row["values"]["魔法伤害降低"], 10)
        self.assertNotIn("魔法技能伤害", row["values"])

    def test_hellfire_torch_compact_values_and_classes(self):
        cases = (
            ("刺客 地狱火炬 18-14", "刺客技能等级", 18, 14),
            ("NEC 20 16 地狱火炬 ULC", "死灵法师技能等级", 20, 16),
            ("圣骑士火炬 1010", "圣骑士技能等级", 10, 10),
            ("亚马逊 10 18 ULC 暗金火炬", "亚马逊技能等级", 10, 18),
            ("德鲁伊火炬14/15", "德鲁伊技能等级", 14, 15),
        )
        for title, class_name, attributes, resistances in cases:
            row = core._standardize_listing(
                "hellfire-torch",
                {"title": title, "price": "1"},
            )
            self.assertEqual(row["values"]["所有属性"], attributes, title)
            self.assertEqual(row["values"]["所有抗性"], resistances, title)
            self.assertEqual(row["mutex"], [class_name], title)
            self.assertEqual(row["mutex_values"][class_name], 3, title)

    def test_hellfire_torch_multi_class_title_is_bundle(self):
        row = core._standardize_listing(
            "hellfire-torch",
            {
                "title": "亚马逊德鲁伊死灵火炬1元购先到先得",
                "price": "1",
            },
        )
        self.assertEqual(row["sale_scope"], "bundle")
        self.assertIn("多个职业火炬", row["bundle_reason"])

    def test_hellfire_torch_uses_class_specific_search_terms(self):
        self.assertEqual(
            core._preferred_search_terms(
                "hellfire-torch",
                ("刺客技能等级",),
            ),
            ("刺客火炬", "刺客地狱火炬", "ULC"),
        )
        self.assertEqual(
            core._preferred_search_terms("hellfire-torch", ()),
            ("火炬", "ULC"),
        )
        self.assertIsNone(core._preferred_search_terms("ondals-wisdom", ()))

    def test_hellfire_torch_profession_filter_parsing_and_url(self):
        html = """
        <div class="goods-select-item">
          <div class="goods-select-title"><span>职业：</span></div>
          <div class="goods-select-value attrinfo" id="pskndg">
            <a id="s3q9jf">通用</a>
            <a id="nv075f">刺客</a>
            <a id="e98253">法师</a>
            <a id="nv99pn">德鲁伊</a>
            <a id="jhfmwk">野蛮人</a>
            <a id="tew42m">亚马逊</a>
            <a id="155f29">圣骑士</a>
            <a id="5akd5j">死灵法师</a>
            <a id="m26ubh">术士</a>
          </div>
        </div>
        """
        options, group_id = dd373_parser.parse_attached_filter_options(
            html,
            "职业：",
        )
        self.assertEqual(group_id, "pskndg")
        self.assertEqual(options["刺客"], "pskndg$nv075f")
        for class_name in (
            "亚马逊", "刺客", "死灵法师", "野蛮人",
            "圣骑士", "德鲁伊", "法师", "术士",
        ):
            self.assertIn(class_name, options)
            self.assertEqual(
                core._torch_profession_label((f"{class_name}技能等级",)),
                class_name,
            )

        realm = core.realm_for("新赛季", "术士君临", "普通")
        url = build_list_url(Query(
            kind="category",
            type_id="9gg8qa",
            sub_type_id="1jhmkp",
            attach_property=options["刺客"],
            realm=realm,
            page=1,
            order="price",
        ))
        self.assertIn(
            "9gg8qa-1jhmkp-0-0-pskndg%24nv075f-0-1-20-3-0",
            url,
        )

    def test_charm_slots_use_specific_dd373_subtypes(self):
        expected = {
            "renewed-crack-of-the-heavens": "82q1nh",
            "hellfire-torch": "1jhmkp",
            "annihilus": "1vuk7x",
        }
        for slug, sub_type_id in expected.items():
            with self.subTest(slug=slug):
                type_id, actual_sub_type_id, _keywords = core._route_for(
                    core.DB[slug]
                )
                self.assertEqual(type_id, "9gg8qa")
                self.assertEqual(actual_sub_type_id, sub_type_id)

    def test_annihilus_compact_values_are_parsed(self):
        row = core._standardize_listing(
            "annihilus",
            {"title": "毁灭，灭绝，15/15/6，属性中等", "price": "1"},
        )
        self.assertEqual(row["values"]["所有属性"], 15)
        self.assertEqual(row["values"]["所有抗性"], 15)
        self.assertEqual(row["values"]["获得的经验"], 6)
        self.assertEqual(row["overflow"], {})
        self.assertEqual(row["confidence"], "trusted")

    def test_service_listings_are_not_single_items(self):
        row = core._standardize_listing(
            "defenders-fire",
            {"title": "帮打防御者之火防御者之怒", "price": "1"},
        )
        self.assertEqual(row["sale_scope"], "bundle")

    def test_single_socket_jewel_reconstructs_matching_properties(self):
        row = core._standardize_listing(
            "griffons-eye",
            {
                "title": "狮鹫之眼 -25电抗 +20电伤 镶嵌-5+5电珠",
                "price": "1",
            },
        )
        self.assertEqual(row["values"]["-敌人的闪电抗性"], 20)
        self.assertEqual(row["values"]["闪电技能伤害"], 15)
        self.assertEqual(row["overflow"], {})
        self.assertEqual(row["final_values"]["-敌人的闪电抗性"], 25)
        self.assertEqual(row["final_values"]["闪电技能伤害"], 20)
        self.assertEqual(row["jewel"]["system"], "电")
        self.assertEqual(row["jewel"]["count"], 1)
        self.assertTrue(row["jewel"]["plausible"])

    def test_multi_socket_jewels_are_not_reconstructed(self):
        row = core._standardize_listing(
            "head-hunters-glory",
            {
                "title": "3孔 猎头人的荣耀 已镶嵌3颗55电珠 50火抗",
                "price": "1",
            },
        )
        self.assertEqual(row["jewel"]["count"], 3)
        self.assertFalse(row["jewel"]["plausible"])
        self.assertEqual(row["overflow"]["火焰抗性"], 50)
        self.assertEqual(row["final_values"]["火焰抗性"], 50)
        self.assertNotIn("火焰抗性", row["values"])

    def test_unrelated_number_before_jewel_word_is_not_a_jewel(self):
        row = core._standardize_listing(
            "skin-of-the-vipermagi",
            {"title": "蛇皮 32抗镶嵌电珠", "price": "1"},
        )
        self.assertIsNone(row["jewel"])
        self.assertEqual(row["values"]["所有抗性"], 32)

    def test_new_jewel_compact_stat_sequence(self):
        row = core._standardize_listing(
            "protectors-frost",
            {"title": "新冰珠宝-5～+6～5～27～31", "price": "1"},
        )
        self.assertEqual(row["values"]["-敌人的冰霜抗性"], 5)
        self.assertEqual(row["values"]["冰霜技能伤害"], 6)
        self.assertEqual(row["values"]["获得的经验"], 5)
        self.assertEqual(row["values"]["怪物额外掉落金币"], 27)
        self.assertEqual(row["values"]["额外几率获得魔法物品"], 31)
        self.assertEqual(row["confidence"], "trusted")

    def test_signed_new_jewel_stats_use_sign_to_select_property(self):
        row = core._standardize_listing(
            "defenders-bile",
            {
                "title": "防御者之怒 -10毒伤 ＋6毒伤 30mf 3经验 39eg",
                "price": "1",
            },
        )
        self.assertEqual(row["values"]["-敌人的毒素抗性"], 10)
        self.assertEqual(row["values"]["毒素技能伤害"], 6)
        self.assertEqual(row["conflicts"], {})
        self.assertEqual(row["overflow"], {})
        self.assertEqual(row["confidence"], "trusted")

    def test_contextual_ed_resolves_silks_damage_and_defense(self):
        row = core._standardize_listing(
            "silks-of-the-victor",
            {
                "title": "无形新版胜利者之丝绸59增伤，110ed",
                "price": "1",
            },
        )
        self.assertEqual(row["values"]["强化伤害"], 59)
        self.assertEqual(row["values"]["强化防御"], 110)
        self.assertEqual(row["conflicts"], {})
        self.assertEqual(row["overflow"], {})
        self.assertEqual(row["confidence"], "trusted")

    def test_single_char_enemy_resistance_numbers_are_expanded(self):
        row = core._standardize_listing(
            "hellwardens-will",
            {"title": "8火6魔 地狱禁卫的意志", "price": "1"},
        )
        self.assertEqual(row["values"]["-敌人的火焰抗性"], 8)
        self.assertEqual(row["values"]["-敌人的魔法抗性"], 6)
        self.assertNotIn("每次消灭恢复的法力", row["values"])

    def test_qualitative_seller_marks_are_preserved(self):
        row = core._standardize_listing(
            "axe-of-fechmar",
            {"title": "费屈玛之斧 满变", "price": "1"},
        )
        self.assertEqual(row["qualitative"], ["满变"])
        self.assertEqual(row["confidence"], "partial")

    @unittest.skipUnless(os.environ.get("D2R_LEGACY_TESTS") == "1", "archived market fixtures")
    def test_all_saved_samples_standardize_without_exception(self):
        item_count = 0
        row_count = 0
        for slug in core.DB:
            if not (core.SAMPLE_DIR / f"{slug}.json").is_file():
                continue
            item_count += 1
            detail = core.item_detail(slug)
            config = core._config_for(core.DB[slug])
            for sample in core._load_sample(core.DB[slug]):
                row = core._standardize_listing(
                    slug,
                    sample,
                    detail=detail,
                    config=config,
                )
                self.assertEqual(
                    row["schema_version"],
                    core.STANDARDIZATION_SCHEMA_VERSION,
                )
                row_count += 1
        self.assertEqual(item_count, 225)
        self.assertEqual(row_count, 1821)

    def test_nested_min_max_ranges_are_exposed_and_parsed(self):
        detail = core.item_detail("cliffkiller")
        fields = {
            row["key"]: (row["minimum"], row["maximum"])
            for row in detail["variable"]
        }
        self.assertEqual(fields["最小伤害"], (5, 10))
        self.assertEqual(fields["最大伤害"], (20, 30))

        row = core._standardize_listing(
            "cliffkiller",
            {"title": "悬崖杀手 +5-20伤害", "price": "1"},
        )
        self.assertEqual(row["values"]["最小伤害"], 5)
        self.assertEqual(row["values"]["最大伤害"], 20)
        self.assertNotIn("最小伤害", row["missing_fields"])
        self.assertNotIn("最大伤害", row["missing_fields"])

    def test_two_variable_damage_ranges_do_not_pollute_other_fields(self):
        row = core._standardize_listing(
            "the-eye-of-etlich",
            {"title": "艾利曲之眼 1-3冰霜伤害", "price": "1"},
        )
        self.assertEqual(row["values"]["最小冰霜伤害"], 1)
        self.assertEqual(row["values"]["最大冰霜伤害"], 3)
        self.assertNotIn("击中时偷取生命", row["values"])
        self.assertNotIn("照亮范围", row["values"])

    def test_all_ui_variables_have_integer_ranges(self):
        for slug in core.DB:
            for variable in core.item_detail(slug)["variable"]:
                self.assertIsInstance(variable["minimum"], int, slug)
                self.assertIsInstance(variable["maximum"], int, slug)
                self.assertLessEqual(
                    variable["minimum"],
                    variable["maximum"],
                    f"{slug}: {variable['key']}",
                )

    def test_all_402_items_build_detail_config_and_live_route(self):
        self.assertEqual(len(core.DB), 402)
        for slug, item in core.DB.items():
            detail = core.item_detail(slug)
            config = core._config_for(item)
            self.assertTrue(detail["name"], slug)
            self.assertTrue(detail["base"], slug)
            self.assertTrue(detail["slot"], slug)
            self.assertEqual(
                len(config.infos),
                len(detail["variable"]),
                slug,
            )
            self.assertEqual(
                len(config.mutex_groups),
                len(detail["groups"]),
                slug,
            )
            type_id, _sub_type, keywords = core._route_for(item)
            self.assertTrue(type_id, slug)
            self.assertTrue(keywords, slug)
            for group in detail["groups"]:
                self.assertTrue(group["options"], slug)
                for option in group["options"]:
                    self.assertLessEqual(
                        option["minimum"],
                        option["maximum"],
                        f"{slug}: {option['name']}",
                    )

    def test_current_d2core_common_ranges_are_synchronized(self):
        expected = {
            "coldkill": ("强化伤害", 160, 200),
            "ethereal-edge": ("强化伤害", 220, 260),
            "executioners-justice": ("强化伤害", 260, 300),
            "griswolds-edge": ("强化伤害", 100, 160),
            "serpent-lord": ("强化伤害", 40, 80),
            "swordguard": ("所有抗性", 20, 30),
            "the-atlantean": ("强化伤害", 250, 300),
            "the-impaler": ("强化伤害", 170, 240),
            "the-tannr-gorerod": ("强化伤害", 200, 220),
        }
        for slug, (key, minimum, maximum) in expected.items():
            field = next(
                row
                for row in core.item_detail(slug)["variable"]
                if row["key"] == key
            )
            self.assertEqual(
                (field["minimum"], field["maximum"]),
                (minimum, maximum),
                slug,
            )

        row = core._standardize_listing(
            "the-atlantean",
            {"title": "亚特兰蒂斯 297ED", "price": "1"},
        )
        self.assertEqual(row["values"]["强化伤害"], 297)
        self.assertEqual(row["overflow"], {})

    def test_patch_34_unique_changes_are_present(self):
        affected = {
            "dimoaks-hew", "serpent-lord", "griswolds-edge",
            "the-salamander", "the-tannr-gorerod", "the-grim-reaper",
            "silks-of-the-victor", "the-impaler", "coldkill",
            "the-atlantean", "lava-gout", "earthshaker",
            "grims-burning-dead", "swordguard", "demonhorns-edge",
            "veil-of-steel", "ethereal-edge", "executioners-justice",
        }
        for slug in affected:
            self.assertEqual(core.DB[slug].get("patch_revision"), "3.4", slug)

        expected_variables = {
            "dimoaks-hew": ("强化伤害", 100, 150),
            "serpent-lord": ("强化伤害", 40, 80),
            "griswolds-edge": ("强化伤害", 100, 160),
            "the-tannr-gorerod": ("击中时偷取生命", 5, 9),
            "the-grim-reaper": ("击中时偷取法力", 5, 9),
            "silks-of-the-victor": ("强化伤害", 50, 100),
            "the-impaler": ("强化伤害", 170, 240),
            "the-atlantean": ("至热忱(仅限圣骑士)", 2, 5),
            "earthshaker": ("至焰爪(仅限德鲁伊)", 3, 5),
            "grims-burning-dead": ("至火焰石魔(仅限死灵法师)", 3, 5),
            "swordguard": ("生命回复", 10, 15),
            "veil-of-steel": ("魔法抗性", 20, 40),
            "ethereal-edge": ("强化伤害", 220, 260),
            "executioners-justice": ("强化伤害", 260, 300),
        }
        for slug, (key, minimum, maximum) in expected_variables.items():
            field = next(
                row
                for row in core.item_detail(slug)["variable"]
                if row["key"] == key
            )
            self.assertEqual(
                (field["minimum"], field["maximum"]),
                (minimum, maximum),
                f"{slug}: {key}",
            )

        expected_fixed = {
            "griswolds-edge": "减速目标25%",
            "the-salamander": "+3 火焰技能",
            "coldkill": "+80-100 冰霜伤害",
            "lava-gout": "无法被冰冻",
            "demonhorns-edge": "+1 野蛮人技能等级",
            "veil-of-steel": "+2 所有技能",
            "executioners-justice": "+15 每次消灭恢复的生命",
        }
        for slug, text in expected_fixed.items():
            self.assertIn(text, core.item_detail(slug)["fixed"], slug)

    def test_comparison_quality_distinguishes_complete_and_partial_rows(self):
        complete_cfg = core._config_for(core.DB["wraithstep"])
        complete = core._standardize_listing(
            "wraithstep",
            {
                "title": "怨灵步 1邪术 50防御 10敏捷 10精力",
                "price": "1",
            },
            config=complete_cfg,
        )
        self.assertEqual(
            core._comparison_quality(complete, complete_cfg, {})["quality"],
            "complete",
        )

        partial_cfg = core._config_for(core.DB["griffons-eye"])
        partial = core._standardize_listing(
            "griffons-eye",
            {"title": "-17 +11 狮鹫之眼", "price": "1"},
            config=partial_cfg,
        )
        self.assertEqual(
            core._comparison_quality(partial, partial_cfg, {})["quality"],
            "partial",
        )

    def test_comparison_quality_recognizes_user_matching_values(self):
        config = core._config_for(core.DB["wraithstep"])
        row = core._standardize_listing(
            "wraithstep",
            {
                "title": "怨灵步 1邪术 50防御 10敏捷 10精力",
                "price": "1",
            },
            config=config,
        )
        comparison = core._comparison_quality(
            row,
            config,
            {
                "防御": 50,
                "敏捷": 10,
                "能量": 10,
                "邪术技能": 1,
            },
        )
        self.assertEqual(comparison["quality"], "same_values")
        self.assertEqual(len(comparison["exact_fields"]), 4)

    def test_fixed_unique_can_be_identity_only_comparable(self):
        config = core._config_for(core.DB["demon-machine"])
        row = core._standardize_listing(
            "demon-machine",
            {"title": "恶魔机弩", "price": "1"},
            config=config,
        )
        comparison = core._comparison_quality(row, config, {})
        self.assertEqual(comparison["quality"], "identity_only")
        self.assertEqual(comparison["expected_fields"], 0)
        self.assertEqual(row["confidence"], "identity_only")

    def test_sample_query_returns_grouped_results(self):
        rows = [{"title": "狮鹫之眼 175防御", "price": "1"}]
        with patch.object(core, "_load_sample", return_value=rows):
            result = core.run_query(
                "griffons-eye",
                core.QuerySettings(source="sample", max_pages=1),
            )
        self.assertGreater(result["pool_size"], 0)
        self.assertIn("matched", result["groups"])
        self.assertIn("unrecognised", result["groups"])
        self.assertEqual(
            result["standardization"]["schema_version"],
            core.STANDARDIZATION_SCHEMA_VERSION,
        )
        self.assertGreater(result["standardization"]["structured"], 0)
        self.assertNotIn("recommend", result)

    def test_interval_filter_has_no_price_recommendation(self):
        raw = [
            {
                "title": "狮鹫之眼 -17电抗 +15电伤 150防御",
                "price": "10",
                "url": "u1",
            },
            {
                "title": "狮鹫之眼 -15电抗 +12电伤 100防御",
                "price": "8",
                "url": "u2",
            },
            {
                "title": "狮鹫之眼",
                "price": "6",
                "url": "u3",
            },
        ]
        with patch.object(core, "_load_sample", return_value=raw):
            result = core.run_query(
                "griffons-eye",
                core.QuerySettings(
                    source="sample",
                    ranges={
                        "-敌人的闪电抗性": (16, 20),
                        "闪电技能伤害": (10, 15),
                    },
                ),
            )
        self.assertEqual(
            [row["price"] for row in result["groups"]["matched"]],
            ["10"],
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["outside"]],
            ["8"],
        )
        self.assertEqual(
            [row["price"] for row in result["groups"]["unknown"]],
            ["6"],
        )
        self.assertNotIn("recommend", result)


if __name__ == "__main__":
    unittest.main()

