# -*- coding: utf-8 -*-
"""Smoke-test one live DD373 query without printing session secrets."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

import core  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("slug", nargs="?", default="griffons-eye")
    parser.add_argument("--pages", type=int, default=1)
    parser.add_argument("--keywords", type=int, default=1)
    args = parser.parse_args()

    runtime = DESKTOP_ROOT / "runtime"
    cookie_header = core.load_cookie_header(runtime)
    realms = core.realms()
    realm = next((row for row in realms if row.get("is_default")), realms[0])
    result = core.run_query(
        args.slug,
        core.QuerySettings(
            source="live",
            max_pages=max(1, args.pages),
            keyword_limit=max(1, args.keywords),
            season=realm["season"],
            mode=realm["mode"],
            version=realm["version"],
            cookie_header=cookie_header,
        ),
        progress=print,
    )

    print(f"realm={realm['label']}")
    print(f"cookie_loaded={bool(cookie_header)}")
    print(f"pool_size={result['pool_size']}")
    print(f"verification_required={result['verification_required']}")
    print(f"errors={len(result['fetch_errors'])}")
    for message in result["fetch_errors"]:
        print(f"ERROR | {message}")
    for key, rows in result["groups"].items():
        print(f"{key}={len(rows)}")
    return 2 if result["fetch_errors"] or result["verification_required"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
