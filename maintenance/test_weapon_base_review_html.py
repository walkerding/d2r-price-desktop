# -*- coding: utf-8 -*-
"""Smoke-test the standalone white-weapon-base review page."""
from __future__ import annotations

import re
from pathlib import Path

from playwright.sync_api import sync_playwright


EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
HTML = (
    Path(__file__).resolve().parents[2]
    / "outputs"
    / "weapon-base-review"
    / "D2R白色武器底材勾选.html"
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
            "localStorage.removeItem('d2r-weapon-base-review-v1')"
        )
        page.reload(wait_until="load")
        page.wait_for_selector(".item")
        total = page.locator(".item").count()
        categories = page.locator("#tree .tree-btn:not(.tree-root)").count()
        skill_categories = page.locator(".skill-note").count()

        page.locator("#tree .tree-btn").filter(
            has_text=re.compile(r"^剑")
        ).click()
        sword_count = page.locator(".item").count()
        page.locator(".item input").nth(0).check()
        page.locator(".item input").nth(1).check()

        page.locator("#tree .tree-btn").filter(
            has_text=re.compile(r"^长矛")
        ).click()
        page.locator(".item input").nth(0).check()
        page.locator("#exportButton").click()
        page.wait_for_selector("#output.visible")
        exported = page.locator("#resultText").input_value()

        page.locator(".grade-btn").filter(has_text="精华").click()
        elite_spear = page.locator(".item").count()
        page.locator("#tree .tree-btn").filter(
            has_text=re.compile(r"^全部待选底材")
        ).click()
        page.screenshot(path=str(SCREENSHOT), full_page=False)

        if total != 183:
            raise RuntimeError(f"expected 183 items, found {total}")
        if categories != 9:
            raise RuntimeError(f"expected 9 categories, found {categories}")
        if skill_categories != 4:
            raise RuntimeError(
                f"expected 4 skill categories, found {skill_categories}"
            )
        if sword_count != 42:
            raise RuntimeError(f"expected 42 swords, found {sword_count}")
        if elite_spear != 7:
            raise RuntimeError(
                f"expected 7 elite spears, found {elite_spear}"
            )
        if exported.count("- ") != 3:
            raise RuntimeError(f"unexpected export: {exported!r}")
        if "【剑】" not in exported or "【长矛】" not in exported:
            raise RuntimeError(f"category export missing: {exported!r}")

        print(f"items={total}")
        print(f"categories={categories}")
        print(f"skill_categories={skill_categories}")
        print(f"swords={sword_count}")
        print(f"elite_spears={elite_spear}")
        print(f"screenshot={SCREENSHOT}")
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
