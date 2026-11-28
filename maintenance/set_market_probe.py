# -*- coding: utf-8 -*-
"""Collect DD373 set-item listings for parser and alias research."""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

import class_offhand_query  # noqa: E402
import core  # noqa: E402
from d2rprice.models import Query  # noqa: E402


SET_TYPE_ID = "acusrc"
OUTPUT_DIR = DESKTOP_ROOT / "runtime" / "set-research"
CACHE_DIR = OUTPUT_DIR / "cache"


def cookie_opener(cookie_header: str):
    def opener(request, timeout):
        if cookie_header:
            request.add_unredirected_header("Cookie", cookie_header)
        return urllib.request.urlopen(request, timeout=timeout)
    return opener


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pages", type=int, default=20)
    parser.add_argument("--targets", required=True)
    parser.add_argument("--output", default="set-market.json")
    parser.add_argument(
        "--realm-label",
        default="",
        help="Realm label from core.realms()",
    )
    args = parser.parse_args()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    targets = [
        word.strip() for word in args.targets.split(",") if word.strip()
    ]
    realms = core.realms()
    if args.realm_label:
        realm_row = next(
            (row for row in realms if row["label"] == args.realm_label),
            None,
        )
        if realm_row is None:
            raise ValueError(
                "未知区服；可选："
                + "、".join(row["label"] for row in realms)
            )
    else:
        realm_row = next(
            (row for row in realms if row["is_default"]),
            realms[0],
        )

    cookie_header = core.load_cookie_header(DESKTOP_ROOT / "runtime")
    fetcher = core.Fetcher(
        min_interval=0.9,
        timeout=30,
        ttl=300,
        cache_dir=CACHE_DIR,
        opener=cookie_opener(cookie_header),
    )
    channel = core.Dd373Channel(fetcher)
    realm = core.realm_for(
        realm_row["season"],
        realm_row["version"],
        realm_row["mode"],
    )
    seen: dict[str, dict] = {}
    reports = []
    errors = []
    verification = None

    for term in targets:
        page = 1
        while page <= max(1, args.pages):
            print(f"{term} 第 {page} 页", flush=True)
            try:
                result = channel.query(Query(
                    kind="keyword",
                    type_id=SET_TYPE_ID,
                    sub_type_id=None,
                    realm=realm,
                    keyword=term,
                    page=page,
                ))
            except Exception as exc:  # noqa: BLE001 - research diagnostics
                errors.append(f"{term} 第 {page} 页：{exc}")
                break
            if result.warning in {
                core.WARNING_RATE_LIMITED,
                core.WARNING_PARSE_BROKEN,
            }:
                verification = {
                    "term": term,
                    "page": page,
                    "warning": result.warning,
                    "url": result.request_url,
                }
                break
            page_html = fetcher.fetch(result.request_url).html
            labels_by_shop = class_offhand_query._dd373_card_labels(
                page_html
            )
            for listing in result.listings:
                row = seen.setdefault(
                    listing.shop_number or listing.title,
                    {
                        "title": listing.title,
                        "price": str(listing.price_cny),
                        "url": listing.url,
                        "shop_number": listing.shop_number,
                        "dd373_labels": list(
                            labels_by_shop.get(listing.shop_number, ())
                        ),
                        "source": [],
                    },
                )
                source = f"{term}第{page}页"
                if source not in row["source"]:
                    row["source"].append(source)
            reports.append({
                "term": term,
                "page": page,
                "count": len(result.listings),
                "has_more": result.has_more,
                "warning": result.warning,
                "from_cache": result.from_cache,
                "url": result.request_url,
            })
            if not result.has_more:
                break
            page += 1
        if verification:
            break

    listings = list(seen.values())
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "realm": realm_row,
        "type_id": SET_TYPE_ID,
        "cookie_loaded": bool(cookie_header),
        "targets": targets,
        "reports": reports,
        "errors": errors,
        "verification": verification,
        "summary": {
            "listings": len(listings),
            "by_label": dict(Counter(
                label
                for row in listings
                for label in row["dd373_labels"]
            )),
        },
        "listings": listings,
    }
    output = OUTPUT_DIR / args.output
    temporary = output.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(output)
    print(f"listings={len(listings)}")
    print(f"errors={len(errors)}")
    print(f"verification={bool(verification)}")
    print(f"output={output}")
    return 2 if errors or verification else 0


if __name__ == "__main__":
    raise SystemExit(main())
