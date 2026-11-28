# -*- coding: utf-8 -*-
"""Maintain a user-verified DD373 browser session through Microsoft Edge."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")


def log(path: Path, message: str) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(message.rstrip() + "\n")


def save_cookies(context, output: Path) -> int:
    cookies = [
        cookie
        for cookie in context.cookies()
        if "dd373.com" in cookie.get("domain", "").lower()
        and cookie.get("value")
    ]
    if not cookies:
        return 0
    header = "; ".join(
        f"{cookie['name']}={cookie['value']}" for cookie in cookies
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(header, encoding="utf-8")
    (output.parent / "dd373-session.json").write_text(
        json.dumps(cookies, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return len(cookies)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile-dir", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--url", required=True)
    args = parser.parse_args()

    profile_dir = Path(args.profile_dir).resolve()
    output = Path(args.output).resolve()
    profile_dir.mkdir(parents=True, exist_ok=True)
    log_file = output.parent / "verification-helper.log"
    log(log_file, "starting Edge verification session")

    try:
        with sync_playwright() as playwright:
            context = playwright.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir),
                executable_path=str(EDGE),
                headless=False,
                no_viewport=True,
                args=["--start-maximized"],
            )
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(args.url, wait_until="domcontentloaded", timeout=60_000)
            print("READY", flush=True)

            cookie_count = 0
            while context.pages and not all(
                page.is_closed() for page in context.pages
            ):
                cookie_count = save_cookies(context, output) or cookie_count
                time.sleep(1)
            log(log_file, f"exported cookies={cookie_count}")
            context.close()
            return 0 if cookie_count else 2
    except Exception as exc:  # noqa: BLE001 - written for diagnostics
        log(log_file, f"failed: {type(exc).__name__}: {exc}")
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
