# -*- coding: utf-8 -*-
"""Smoke-test the standalone value-review HTML in headless Edge."""
from __future__ import annotations

import re
from pathlib import Path

from playwright.sync_api import sync_playwright

EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
HTML = Path(
    r"D:\Codex Project\outputs\d2r-value-review\D2R暗金装备价值勾选.html"
)
SCREENSHOT = HTML.with_suffix(".png")


def main() -> int:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=str(EDGE),
            headless=True,
        )
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.goto(HTML.as_uri(), wait_until="load")
        page.evaluate(
            "localStorage.setItem('d2r-value-review', "
            "JSON.stringify({marks:{}}))"
        )
        page.reload(wait_until="load")
        page.wait_for_selector(".item")
        total = page.locator(".item").count()

        page.locator(".tree-group-title").filter(
            has_text=re.compile(r"^▸ 武器")
        ).click()
        page.locator(".tree-children .tree-leaf").filter(
            has_text=re.compile(r"^斧\d+$")
        ).click()
        high_items = page.locator(".item").count()

        boxes = page.locator(".item input[type=checkbox]")
        boxes.nth(0).check()
        boxes.nth(1).check()
        page.locator("#tierSelect").select_option("高价值")
        page.locator("#applyTier").click()
        if page.locator("#selectedCount").inner_text() != "0":
            raise RuntimeError("high-value selection was not cleared")
        high_group = page.locator(".item .tier").all_inner_texts()
        if high_group[:2] != ["高价值", "高价值"]:
            raise RuntimeError(f"high-value marks not applied: {high_group[:2]}")

        page.locator(".tree-group-title").filter(
            has_text=re.compile(r"^▸ 头盔")
        ).click()
        page.locator(".tree-children .tree-leaf").filter(
            has_text=re.compile(r"^通用头盔\d+$")
        ).click()
        common_items = page.locator(".item").count()
        helmet_count = page.locator(".item").count()
        if helmet_count != 26:
            raise RuntimeError(
                f"common helmet filter failed: {helmet_count}"
            )
        boxes = page.locator(".item input[type=checkbox]")
        boxes.nth(0).check()
        boxes.nth(1).check()
        page.locator("#tierSelect").select_option("低价值")
        page.locator("#applyTier").click()
        page.locator("#exportButton").click()
        page.wait_for_selector("#output.visible")
        exported = page.locator("#resultText").input_value()

        if total != 402:
            raise RuntimeError(f"expected 402 rows, found {total}")
        if high_items != 28:
            raise RuntimeError(f"expected 28 axe rows, found {high_items}")
        if common_items != 26:
            raise RuntimeError(f"expected 26 common helmet rows, found {common_items}")
        if (
            "【高价值】" not in exported
            or "【低价值】" not in exported
            or exported.count("- ") != 4
        ):
            raise RuntimeError(f"unexpected export: {exported!r}")

        page.evaluate("localStorage.clear()")
        page.reload(wait_until="load")
        page.wait_for_selector(".item")
        page.locator(".tree-group-title").filter(
            has_text=re.compile(r"^▸ 武器")
        ).click()
        page.locator(".tree-children .tree-leaf").filter(
            has_text=re.compile(r"^长柄武器\d+$")
        ).click()
        page.screenshot(path=str(SCREENSHOT), full_page=False)
        print(f"all_items={total}")
        print(f"axe_items={high_items}")
        print(f"common_helmet_items={common_items}")
        print("cross_category_marks_preserved=true")
        print(f"selected_export={exported!r}")
        print(f"screenshot={SCREENSHOT}")
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
