# -*- coding: utf-8 -*-
"""Collect DD373 blue grand-charm listings for affix research."""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

import core  # noqa: E402
from d2rprice.models import Query  # noqa: E402


OUTPUT_DIR = DESKTOP_ROOT / "runtime" / "charm-research"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pages", type=int, default=20)
    parser.add_argument("--realm-label", default="非赛季·术士君临·普通")
    parser.add_argument("--type-id", default="9gg8qa")
    parser.add_argument("--sub-type-id", default="qc887u")
    parser.add_argument("--item-label", default="蓝色超大护身符")
    parser.add_argument(
        "--output",
        default="grand-charm-market-nonseason.json",
    )
    args = parser.parse_args()

    realm_row = next(
        (
            row for row in core.realms()
            if row["label"] == args.realm_label
        ),
        None,
    )
    if realm_row is None:
        raise ValueError(f"未知区服：{args.realm_label}")
    realm = core.realm_for(
        realm_row["season"],
        realm_row["version"],
        realm_row["mode"],
    )
    cookie = core.load_cookie_header(DESKTOP_ROOT / "runtime")

    def opener(request, timeout):
        if cookie:
            request.add_unredirected_header("Cookie", cookie)
        return urllib.request.urlopen(request, timeout=timeout)

    channel = core.Dd373Channel(core.Fetcher(
        min_interval=0.8,
        timeout=30,
        ttl=300,
        cache_dir=core.LOCAL_CACHE,
        opener=opener,
    ))
    rows: dict[str, dict] = {}
    reports = []
    errors = []
    verification = None
    for page in range(1, args.pages + 1):
        print(f"{args.item_label}第 {page} 页", flush=True)
        try:
            result = channel.query(Query(
                kind="category",
                type_id=args.type_id,
                sub_type_id=args.sub_type_id,
                realm=realm,
                page=page,
                order="price",
            ))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"第 {page} 页：{exc}")
            break
        reports.append({
            "page": page,
            "count": len(result.listings),
            "has_more": result.has_more,
            "warning": result.warning,
            "url": result.request_url,
        })
        if result.warning in {
            core.WARNING_RATE_LIMITED,
            core.WARNING_PARSE_BROKEN,
        }:
            verification = reports[-1]
            break
        for listing in result.listings:
            rows.setdefault(listing.shop_number or listing.title, {
                "title": listing.title,
                "price": str(listing.price_cny),
                "url": listing.url,
                "shop_number": listing.shop_number,
                "variant": listing.variant,
                "realm": listing.realm,
            })
        if not result.has_more:
            break

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output = OUTPUT_DIR / args.output
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "realm": realm_row,
        "type_id": args.type_id,
        "sub_type_id": args.sub_type_id,
        "reports": reports,
        "errors": errors,
        "verification": verification,
        "listings": list(rows.values()),
    }
    temporary = output.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(output)
    print(f"listings={len(rows)}")
    print(f"errors={len(errors)}")
    print(f"verification={bool(verification)}")
    print(f"output={output}")
    return 2 if errors or verification else 0


if __name__ == "__main__":
    raise SystemExit(main())
