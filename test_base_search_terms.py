# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

import base_search_terms
import body_armor_query
import dd373_white_filters
import polearm_query


class BaseSearchTermTests(unittest.TestCase):
    def test_giant_thresher_uses_all_observed_market_aliases(self):
        terms = base_search_terms.terms_for_base(
            polearm_query.BASE_BY_CODE["7wc"],
            *polearm_query.SELLER_ALIASES["7wc"],
        )
        self.assertEqual(
            set(terms),
            {
                "巨型砍斧",
                "鲛尾",
                "蛟尾",
                "鲛尾巨斧",
                "巨型斬鐮",
                "巨型斩镰",
            },
        )

    def test_body_armor_aliases_are_included_and_english_is_skipped(self):
        terms = base_search_terms.terms_for_base(
            body_armor_query.BASE_BY_CODE["uui"]
        )
        self.assertIn("灰幕寿衣", terms)
        self.assertIn("灰暮罩衣", terms)
        self.assertIn("灰暮寿衣", terms)
        self.assertNotIn("Dusk Shroud", terms)

    def test_body_armor_live_terms_include_seller_aliases(self):
        terms = base_search_terms.terms_for_bases(
            body_armor_query.BASES,
            body_armor_query.ALIASES,
        )
        self.assertIn("统御者铠甲", terms)
        self.assertIn("统治者铠甲", terms)
        self.assertIn("灰暮寿衣", terms)
        self.assertIn("巨型鳞铠胸甲", terms)

    def test_combined_server_filters_use_dd373_underscore_format(self):
        options = {
            "武器分类：": {"长柄武器": "wclass$pole"},
            "孔数：": {"4孔": "sockets$four"},
            "是否无形：": {"无形": "form$eth"},
        }

        class Channel:
            def attached_filter_options(self, _query, title):
                return options[title]

        result = dd373_white_filters.filter_property(
            Channel(),
            type_id="tk989m",
            sub_type_id="u0u8cn",
            realm=None,
            weapon_kind="长柄武器",
            form="无形",
            sockets=(4,),
        )
        self.assertEqual(
            result,
            "wclass$pole_sockets$four_form$eth",
        )

    def test_multiple_socket_choices_stay_local(self):
        options = {
            "武器分类：": {"长柄武器": "wclass$pole"},
            "孔数：": {"4孔": "sockets$four"},
            "是否无形：": {"无形": "form$eth"},
        }

        class Channel:
            def attached_filter_options(self, _query, title):
                return options[title]

        result = dd373_white_filters.filter_property(
            Channel(),
            type_id="tk989m",
            sub_type_id="u0u8cn",
            realm=None,
            weapon_kind="长柄武器",
            form="无形",
            sockets=(3, 4),
        )
        self.assertEqual(
            result,
            "wclass$pole_form$eth",
        )


if __name__ == "__main__":
    unittest.main()
