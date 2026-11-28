# -*- coding: utf-8 -*-
import unittest

import currency_query as query


class CurrencyQueryTests(unittest.TestCase):
    def test_catalog_has_all_currency_chips(self):
        self.assertEqual(len(query.ITEMS), 58)
        self.assertEqual(
            [card["name"] for card in query.CARDS],
            [
                "符文",
                "完美宝石",
                "先祖雕像",
                "世界之石碎片",
                "钥匙",
                "精华 / 赦免之证",
            ],
        )

    def test_quantity_and_unit_price_are_preserved(self):
        item = query.ITEM_BY_KEY["符文::33号符文"]
        row = query.standardize_listing({
            "title": "33号符文 10个",
            "price": "5.00",
            "quantity": 10,
            "unit_price": "0.50",
            "url": "https://example.invalid/rune",
            "shop_number": "1",
        }, item)
        self.assertEqual(row["category"], "candidate")
        self.assertEqual(row["quantity"], 10)
        self.assertEqual(row["unit_price"], "0.50")

    def test_bundle_service_and_package_chip(self):
        rune = query.ITEM_BY_KEY["符文::33号符文"]
        bundle = query.standardize_listing({
            "title": "33号符文一套送28号",
            "price": "20",
        }, rune)
        self.assertEqual(bundle["category"], "bundle")

        service = query.standardize_listing({
            "title": "代做谜团服务",
            "price": "20",
        }, rune)
        self.assertEqual(service["category"], "unrecognised")

        package = query.ITEM_BY_KEY["世界之石碎片::一套(A1~A5)"]
        row = query.standardize_listing({
            "title": "世界之石碎片一套 A1-A5",
            "price": "20",
        }, package)
        self.assertEqual(row["category"], "candidate")

    def test_results_sort_by_unit_then_total_price(self):
        item = query.ITEM_BY_KEY["完美宝石::完美红"]
        result = query.evaluate_rows(
            [
                {
                    "title": "完美红 2个",
                    "price": "3",
                    "quantity": 2,
                },
                {
                    "title": "完美红 10个",
                    "price": "5",
                    "quantity": 10,
                },
            ],
            query.CurrencyQuerySettings(
                source="sample",
                item_key=item["key"],
            ),
        )
        self.assertEqual(
            [row["unit_price"] for row in result["groups"]["matched"]],
            ["0.5", "1.5"],
        )


if __name__ == "__main__":
    unittest.main()
