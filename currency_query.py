"""Query DD373 currency categories and keyword chips."""
from __future__ import annotations

import re
import urllib.request
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Callable

import core
from d2rprice.models import Query


CARDS = tuple(core.currency_cards())
ITEMS = tuple(
    {
        "key": f"{card['name']}::{chip['label']}",
        "card": card["name"],
        "label": chip["label"],
        "kind": chip["kind"],
        "type_id": chip["type_id"],
        "sub_type_id": chip["sub_type_id"],
        "keyword": chip["keyword"],
    }
    for card in CARDS
    for chip in card["chips"]
)
ITEM_BY_KEY = {item["key"]: item for item in ITEMS}

SERVICE = re.compile(
    r"代练|代做|代打|代办|教学|教程|陪玩|服务", re.I
)
BUNDLE = re.compile(
    r"送|赠|任选|自选|打包|组合买|"
    r"拍\s*1\s*发\s*[2-9]|拍\s*[2-9]\s*发|"
    r"一套|整套|全套|打包出|一起出"
)
PACKAGE_LABELS = ("一套", "整套", "A1~A5")


def item_for(key: str) -> dict:
    try:
        return ITEM_BY_KEY[key]
    except KeyError as exc:
        raise ValueError(f"未知通货分类：{key}") from exc


def _decimal(value) -> Decimal:
    try:
        return Decimal(str(value or "0"))
    except (InvalidOperation, ValueError):
        return Decimal("0")


def _is_package_item(item: dict) -> bool:
    return any(marker in item["label"] for marker in PACKAGE_LABELS)


def standardize_listing(raw: dict, item: dict) -> dict:
    title = raw.get("title") or ""
    category = "candidate"
    reason = ""
    if SERVICE.search(title):
        category = "unrecognised"
        reason = "标题属于代做或服务，不是通货出售"
    elif BUNDLE.search(title) and not _is_package_item(item):
        category = "bundle"
        reason = "单品种通货查询命中了整套、赠送或搭售标题"
    quantity = raw.get("quantity")
    try:
        quantity = int(quantity) if quantity is not None else None
    except (TypeError, ValueError):
        quantity = None
    price = _decimal(raw.get("price"))
    unit_price = _decimal(raw.get("unit_price")) if raw.get("unit_price") else (
        price / quantity if quantity and quantity > 0 else None
    )
    return {
        "module": "currency",
        "item_key": item["key"],
        "card": item["card"],
        "label": item["label"],
        "title": title,
        "price": str(price),
        "quantity": quantity,
        "unit_price": str(unit_price) if unit_price is not None else "",
        "ratio_text": raw.get("ratio_text") or "",
        "stock": raw.get("stock"),
        "ship_eta": raw.get("ship_eta") or "",
        "variant": raw.get("variant") or "",
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
    }


@dataclass(frozen=True)
class CurrencyQuerySettings:
    source: str = "live"
    item_key: str = ""
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None


def evaluate_rows(
    raw_rows: list[dict],
    settings: CurrencyQuerySettings,
) -> dict:
    item = item_for(settings.item_key)
    groups = {
        "matched": [],
        "outside": [],
        "unknown": [],
        "unrecognised": [],
        "blind": [],
        "bundle": [],
        "over": [],
    }
    for raw in raw_rows:
        row = standardize_listing(raw, item)
        group = (
            "matched"
            if row["category"] == "candidate"
            else row["category"]
        )
        row["group"] = group
        groups[group].append(row)

    def sort_key(row: dict):
        unit = _decimal(row["unit_price"]) if row["unit_price"] else Decimal("999999")
        return unit, _decimal(row["price"])

    for rows in groups.values():
        rows.sort(key=sort_key)
    return {
        "name": f"通货 · {item['label']}",
        "route": f"DD373 通货 · {item['card']}",
        "pool_size": len(raw_rows),
        "groups": groups,
        "fetch_errors": [],
        "verification_required": False,
        "standardization": {
            "structured": sum(
                bool(row.get("unit_price"))
                for rows in groups.values()
                for row in rows
            ),
            "counts": {"conflict": 0},
        },
    }


def _cookie_opener(cookie_header: str):
    def opener(request, timeout):
        if cookie_header:
            request.add_unredirected_header("Cookie", cookie_header)
        return urllib.request.urlopen(request, timeout=timeout)
    return opener


def fetch_pool(
    settings: CurrencyQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    item = item_for(settings.item_key)
    realm = core.realm_for(settings.season, settings.version, settings.mode)
    fetcher = core.Fetcher(
        min_interval=0.8,
        timeout=30,
        ttl=300,
        cache_dir=core.LOCAL_CACHE,
        opener=_cookie_opener(settings.cookie_header),
    )
    channel = core.Dd373Channel(fetcher)
    rows: dict[str, dict] = {}
    errors: list[str] = []
    page = 1
    while settings.max_pages is None or page <= settings.max_pages:
        if cancelled and cancelled():
            break
        if progress:
            progress(f"抓取{item['label']} · 第 {page} 页…")
        try:
            result = channel.query(Query(
                kind=item["kind"],
                type_id=item["type_id"],
                sub_type_id=item["sub_type_id"],
                realm=realm,
                keyword=item["keyword"],
                page=page,
                order="price",
            ))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{item['label']} 第 {page} 页：{exc}")
            break
        if result.warning == core.WARNING_RATE_LIMITED:
            errors.append("DD373 返回了人机验证/WAF 页面")
            return list(rows.values()), errors, True, result.request_url
        if result.warning == core.WARNING_PARSE_BROKEN:
            errors.append(f"{item['label']}：页面结构无法识别")
            break
        for listing in result.listings:
            rows.setdefault(listing.shop_number or listing.title, {
                "title": listing.title,
                "price": str(listing.price_cny),
                "quantity": listing.quantity,
                "unit_price": (
                    str(listing.unit_price_cny)
                    if listing.unit_price_cny is not None
                    else None
                ),
                "variant": listing.variant,
                "stock": listing.stock,
                "ratio_text": listing.ratio_text,
                "ship_eta": listing.ship_eta,
                "url": listing.url,
                "shop_number": listing.shop_number,
            })
        if not result.has_more:
            break
        page += 1
    return list(rows.values()), errors, False, ""


def run_query(
    settings: CurrencyQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    if settings.source == "sample":
        raise ValueError("通货模块暂未保存本地样本，请选择实时抓取。")
    raw, errors, verification, verification_url = fetch_pool(
        settings,
        progress,
        cancelled,
    )
    result = evaluate_rows(raw, settings)
    result["fetch_errors"] = errors
    result["verification_required"] = verification
    result["verification_url"] = verification_url
    return result
