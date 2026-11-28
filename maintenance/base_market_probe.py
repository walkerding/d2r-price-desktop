# -*- coding: utf-8 -*-
"""Collect and summarize white-base listings for parser research."""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

import core  # noqa: E402
from d2rprice.models import Query  # noqa: E402


WHITE_TYPE_ID = "tk989m"
WHITE_SLOTS = (
    ("武器", "u0u8cn"),
    ("头盔", "qt016s"),
    ("副手（盾牌）", "hq0mah"),
    ("衣服", "xc6g89"),
)
OUTPUT_DIR = DESKTOP_ROOT / "runtime" / "base-research"
CACHE_DIR = OUTPUT_DIR / "cache"

TITLE_MARKERS = {
    "socket": re.compile(r"(?:\d|[一二三四五六七八九])\s*孔|无孔|未打孔|已打孔"),
    "ethereal": re.compile(r"无形|非有形|ETH(?!\w)", re.I),
    "enhanced": re.compile(r"ED|增伤|强化(?:伤害|防御)", re.I),
    "defense": re.compile(r"\d{2,5}\s*(?:防|防御)"),
    "skill": re.compile(r"技能|(?:^|\s)\d*\s*(?:BO|ES)(?:\s|$)", re.I),
    "runeword_intent": re.compile(
        r"底材|无限|谜团|刚毅|精神|催促|战争召唤|橡树|眼光|叶子|边缘"
    ),
    "bundle": re.compile(r"送|赠|打包|一套|全套|多个|任选"),
    "service": re.compile(r"任务|帮打|代做|代工|打孔服务|不带底材|不含底材"),
}


def cookie_opener(cookie_header: str):
    def opener(request, timeout):
        if cookie_header:
            request.add_unredirected_header("Cookie", cookie_header)
        return urllib.request.urlopen(request, timeout=timeout)
    return opener


def summarize(rows: list[dict]) -> dict:
    marker_counts = {}
    examples = {}
    for marker, pattern in TITLE_MARKERS.items():
        hits = [row for row in rows if pattern.search(row["title"])]
        marker_counts[marker] = len(hits)
        examples[marker] = [row["title"] for row in hits[:8]]
    return {
        "listings": len(rows),
        "by_slot": dict(Counter(row["slot"] for row in rows)),
        "markers": marker_counts,
        "examples": examples,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pages", type=int, default=2)
    parser.add_argument("--slots", default="")
    parser.add_argument("--targets", default="")
    parser.add_argument("--output", default="base-market-broad.json")
    parser.add_argument(
        "--realm-label",
        default="",
        help="Realm label from core.realms(), e.g. 非赛季·术士君临·普通",
    )
    args = parser.parse_args()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cookie_header = core.load_cookie_header(DESKTOP_ROOT / "runtime")
    realms = core.realms()
    if args.realm_label:
        realm_row = next(
            (
                row for row in realms
                if row.get("label") == args.realm_label
            ),
            None,
        )
        if realm_row is None:
            available = "、".join(row["label"] for row in realms)
            raise ValueError(
                f"未知区服：{args.realm_label}；可选：{available}"
            )
    else:
        realm_row = next(
            (row for row in realms if row.get("is_default")),
            realms[0],
        )
    realm = core.realm_for(
        realm_row["season"],
        realm_row["version"],
        realm_row["mode"],
    )
    channel = core.Dd373Channel(core.Fetcher(
        min_interval=1.0,
        timeout=30,
        ttl=120,
        cache_dir=CACHE_DIR,
        opener=cookie_opener(cookie_header),
    ))

    targets = [word.strip() for word in args.targets.split(",") if word.strip()]
    selected_slots = {
        "胸甲": "衣服",
    }
    slot_filter = {
        selected_slots.get(name.strip(), name.strip())
        for name in args.slots.split(",")
        if name.strip()
    }
    queries = (
        [("关键词", target, target) for target in targets]
        if targets
        else [
            (name, sub_type_id, "")
            for name, sub_type_id in WHITE_SLOTS
            if not slot_filter or name in slot_filter
        ]
    )

    seen: dict[str, dict] = {}
    reports = []
    errors = []
    verification = None
    for label, sub_type_id, keyword in queries:
        for page in range(1, max(1, args.pages) + 1):
            print(f"{label} 第 {page} 页", flush=True)
            query = Query(
                kind="keyword" if keyword else "category",
                type_id=WHITE_TYPE_ID,
                sub_type_id=None if keyword else sub_type_id,
                realm=realm,
                keyword=keyword or None,
                page=page,
            )
            try:
                result = channel.query(query)
            except Exception as exc:  # noqa: BLE001 - diagnostics are the point
                errors.append(f"{label} 第 {page} 页：{exc}")
                break
            if result.warning in {
                core.WARNING_RATE_LIMITED,
                core.WARNING_PARSE_BROKEN,
            }:
                verification = {
                    "label": label,
                    "page": page,
                    "warning": result.warning,
                    "url": result.request_url,
                }
                break
            for listing in result.listings:
                key = listing.shop_number or listing.title
                row = seen.setdefault(key, {
                    "title": listing.title,
                    "price": str(listing.price_cny),
                    "url": listing.url,
                    "shop_number": listing.shop_number,
                    "slot": label if not keyword else "",
                    "source": [],
                })
                source = f"{keyword or label}第{page}页"
                if source not in row["source"]:
                    row["source"].append(source)
            reports.append({
                "label": label,
                "page": page,
                "count": len(result.listings),
                "has_more": result.has_more,
                "warning": result.warning,
                "from_cache": result.from_cache,
                "url": result.request_url,
            })
            if not result.has_more:
                break
        if verification:
            break

    rows = list(seen.values())
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "realm": realm_row,
        "cookie_loaded": bool(cookie_header),
        "targets": targets,
        "reports": reports,
        "errors": errors,
        "verification": verification,
        "summary": summarize(rows),
        "listings": rows,
    }
    output = OUTPUT_DIR / args.output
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
