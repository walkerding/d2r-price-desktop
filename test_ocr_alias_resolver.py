# -*- coding: utf-8 -*-
from __future__ import annotations

import unittest

import ocr_alias_resolver


class OCRAliasResolverTests(unittest.TestCase):
    def test_family_catalog_contains_multiple_aliases_per_family(self):
        self.assertGreaterEqual(len(ocr_alias_resolver.FAMILIES), 4)
        for family in ocr_alias_resolver.FAMILIES:
            self.assertGreaterEqual(
                len(family["aliases"]),
                3,
                family["id"],
            )

    def test_canonical_family_prefers_longest_specific_match(self):
        cases = {
            "超大型护身符": "超大护身符",
            "小型神符(SC)": "小型护身符",
            "Large Charm [LC]": "大型护身符",
            "护身符": "护身符",
        }
        for text, expected in cases.items():
            self.assertEqual(
                ocr_alias_resolver.canonical_family(text),
                expected,
            )

    def test_item_alias_match_handles_market_decoration_and_ocr_typo(self):
        aliases = (
            "安达莉尔的面貌",
            "安头",
            "Andariel's Visage",
        )
        decorated = ocr_alias_resolver.best_alias_match(
            "【超低出】安头【秒发】",
            aliases,
        )
        self.assertGreaterEqual(decorated.score, 0.9)
        self.assertEqual(decorated.alias, "安头")

        typo = ocr_alias_resolver.best_alias_match(
            "安达莉尔的面貌廉",
            aliases,
        )
        self.assertGreaterEqual(typo.score, 0.8)


if __name__ == "__main__":
    unittest.main()
