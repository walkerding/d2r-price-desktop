# -*- coding: utf-8 -*-
"""Rebuild per-title diagnostics from cached DD373 pages without new requests."""
from __future__ import annotations

import json
import sys
import urllib.parse
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

import core  # noqa: E402
from d2rprice.channels.dd373 import parser  # noqa: E402

CACHE_DIR = DESKTOP_ROOT / "runtime" / "cache"
COVERAGE_PATH = DESKTOP_ROOT / "runtime" / "live-coverage.json"
OUTPUT_PATH = DESKTOP_ROOT / "runtime" / "live-coverage-details.json"


def cached_rows() -> dict[str, dict[str, dict]]:
    result: dict[str, dict[str, dict]] = defaultdict(dict)
    for meta_path in CACHE_DIR.glob("*.json"):
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        url = meta.get("url") or ""
        if "-jrvkvk-nfkh7v-" not in url or "-1-20-3-1.html" not in url:
            continue
        keyword = urllib.parse.parse_qs(
            urllib.parse.urlsplit(url).query
        ).get("KeyWord", [""])[0].strip()
        html_path = CACHE_DIR / f"{meta_path.stem}.html"
        if not keyword or not html_path.is_file():
            continue
        html = html_path.read_text(encoding="utf-8")
        for listing in parser.parse_listings(html):
            result[keyword][listing.shop_number] = {
                "title": listing.title,
                "price": str(listing.price_cny),
                "url": listing.url,
                "shop_number": listing.shop_number,
            }
    return result


def compact_row(row: dict) -> dict:
    return {
        "title": row.get("title") or "",
        "group": row.get("group") or "",
        "reason": row.get("reason") or "；".join(row.get("notes") or []),
        "confidence": row.get("confidence") or "",
        "values": row.get("values") or {},
        "mutex_values": row.get("mutex_values") or {},
        "overflow": row.get("overflow") or {},
        "missing_fields": row.get("missing_fields") or [],
    }


def main() -> int:
    coverage = json.loads(COVERAGE_PATH.read_text(encoding="utf-8"))
    all_cached = cached_rows()
    output: dict[str, dict] = {}
    totals: Counter[str] = Counter()
    title_count = 0

    for slug, state in coverage.items():
        item = core.DB[slug]
        _type_id, _sub_type_id, keywords = core._route_for(item)
        raw_by_keyword = all_cached
        seen: dict[str, dict] = {}
        for keyword in keywords[:3]:
            for shop_number, row in raw_by_keyword.get(keyword, {}).items():
                seen.setdefault(shop_number, row)
        if not seen:
            output[slug] = {
                "name": core.ITEMS_BY_SLUG[slug]["name"],
                "pool_size": 0,
                "problems": [],
            }
            continue

        raw = list(seen.values())
        with patch.object(core, "_load_sample", return_value=raw):
            result = core.run_query(
                slug,
                core.QuerySettings(source="sample", max_pages=1),
            )
        problems = []
        for group, rows in result["groups"].items():
            totals[group] += len(rows)
            title_count += len(rows)
            if group == "matched":
                continue
            problems.extend(compact_row(row) for row in rows)
        output[slug] = {
            "name": core.ITEMS_BY_SLUG[slug]["name"],
            "pool_size": len(raw),
            "groups": {
                key: len(rows)
                for key, rows in result["groups"].items()
            },
            "problems": problems,
        }

    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "items": output,
        "totals": dict(totals),
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUTPUT_PATH.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(OUTPUT_PATH)

    print(f"items={len(output)}")
    print(f"rows={title_count}")
    for key in (
        "matched", "outside", "unknown", "over",
        "unrecognised", "blind", "bundle",
    ):
        print(f"{key}={totals[key]}")
    print(f"output={OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
