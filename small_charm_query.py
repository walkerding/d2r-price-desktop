"""Blue small-charm affix query."""
from __future__ import annotations

import json
import re
import charm_poison
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import core
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
TYPE_ID = "9gg8qa"
SUB_TYPE_ID = "cq3wrr"
PAYLOAD = json.loads(
    (ROOT / "data" / "small_charm_affixes_v1.json").read_text(
        encoding="utf-8"
    )
)
SUFFIXES = tuple(PAYLOAD["suffixes"])
SUFFIX_BY_KEY = {
    row["key"]: {**row, "kind": "stat"}
    for row in SUFFIXES
}
COMPOSITE_AFFIXES = {
    "max_damage_ar": {
        "key": "max_damage_ar",
        "label": "最大伤害与命中率",
        "kind": "composite",
        "category": "伤害类",
        "minimum": 0,
        "maximum": 3,
        "components": ("max_damage", "attack_rating"),
        "component_limits": {
            "max_damage": (0, 3),
            "attack_rating": (0, 20),
        },
        "aliases": ("最大伤害", "最大", "MAX", "尖锐", "命中", "AR"),
        "search_terms": ("最大伤害", "最大", "MAX", "尖锐"),
    }
}
AFFIX_BY_KEY = {
    **SUFFIX_BY_KEY,
    **COMPOSITE_AFFIXES,
}
AFFIX_GROUPS = {
    "基础属性": ("life", "mana", "strength", "dexterity"),
    "伤害类": (
        "max_damage_ar", "min_damage", "poison_damage",
    ),
    "其他属性": (
        "fhr", "frw", "gold_find", "magic_find",
        "all_resistance", "lightning_resistance",
        "fire_resistance", "cold_resistance",
        "poison_resistance", "defense",
    ),
}
PRIMARY_SEARCH_TERMS = {
    "max_damage_ar": ("最大伤害", "最大", "MAX", "尖锐"),
    "max_damage": ("最大伤害", "最大", "MAX", "尖锐"),
    "life": ("生命",),
    "mana": ("法力",),
    "strength": ("力量",),
    "dexterity": ("敏捷",),
    "fhr": ("打击恢复", "FHR"),
    "frw": ("高跑", "跑步", "FRW"),
    "gold_find": ("金币", "打钱", "EG"),
    "magic_find": ("MF", "打宝", "魔法装备", "寻魔"),
    "all_resistance": ("全抗", "所有抗性", "RES", "4R"),
}
SEARCH_CONDITION_PRIORITY = (
    "all_resistance",
    "max_damage_ar",
    "magic_find",
    "gold_find",
    "fhr",
    "frw",
    "life",
    "mana",
    "strength",
    "dexterity",
)

SPACE = re.compile(r"\s+")
BUNDLE = re.compile(
    r"送|赠|打包|任选|自选|一起出|一对|"
    r"拍\s*[1-9]\s*发\s*[2-9]"
)
SERVICE = re.compile(r"代练|代做|教学|教程|陪玩", re.I)


def _compact(text: str) -> str:
    return SPACE.sub("", text or "")


def _labelled_number(title: str, aliases: tuple[str, ...]) -> int | None:
    labels = "|".join(map(re.escape, aliases))
    for pattern in (
        rf"(?<!\d)(\d{{1,3}})\s*[%％]?\s*满?\s*(?:{labels})",
        rf"(?:{labels})\s*[:：+]?\s*(\d{{1,3}})(?!\d)",
    ):
        match = re.search(pattern, title, re.I)
        if match:
            return int(match.group(1))
    return None


def _values(title: str) -> dict[str, int]:
    values = {}
    for row in SUFFIXES:
        value = charm_poison.total(title, listing=True) if row["key"] == "poison_damage" else _labelled_number(
            title,
            tuple(row.get("aliases") or (row["label"],)),
        )
        if (
            value is not None
            and row["minimum"] <= value <= row["maximum"]
        ):
            values[row["key"]] = value
    return values


def affix_definition(key: str) -> dict:
    try:
        return AFFIX_BY_KEY[key]
    except KeyError as exc:
        raise ValueError(f"未知小型护身符词条：{key}") from exc


def affixes_for_category(category: str) -> tuple[dict, ...]:
    return tuple(
        AFFIX_BY_KEY[key]
        for key in AFFIX_GROUPS.get(category, ())
    )


def standardize_listing(raw: dict) -> dict:
    title = raw.get("title") or ""
    values = _values(title)
    category = "candidate"
    reason = ""
    if SERVICE.search(title):
        category = "unrecognised"
        reason = "标题属于代练或服务"
    elif BUNDLE.search(title):
        category = "bundle"
        reason = "标题包含赠送、多件或搭售"
    elif not values:
        category = "unrecognised"
        reason = "没有识别出小型护身符词条"
    return {
        "module": "small_charm",
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "values": values,
    }


@dataclass(frozen=True)
class SmallCharmCondition:
    key: str
    minimum: int
    maximum: int
    component_ranges: tuple[tuple[str, int, int], ...] = ()


@dataclass(frozen=True)
class SmallCharmQuerySettings:
    source: str = "live"
    conditions: tuple[SmallCharmCondition, ...] = ()
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None


def _component_ranges(condition: SmallCharmCondition) -> tuple[tuple[str, int, int], ...]:
    definition = affix_definition(condition.key)
    if definition["kind"] == "composite":
        return condition.component_ranges
    return ((condition.key, condition.minimum, condition.maximum),)


def evaluate_rows(
    raw_rows: list[dict],
    settings: SmallCharmQuerySettings,
) -> dict:
    seen = set()
    for condition in settings.conditions:
        if condition.key in seen:
            raise ValueError(
                f"词条重复：{affix_definition(condition.key)['label']}"
            )
        seen.add(condition.key)
        for key, low, high in _component_ranges(condition):
            definition = affix_definition(key)
            limits = definition
            if affix_definition(condition.key)["kind"] == "composite":
                low_bound, high_bound = (
                    affix_definition(condition.key)
                    .get("component_limits", {})
                    .get(
                        key,
                        (
                            definition["minimum"],
                            definition["maximum"],
                        ),
                    )
                )
                limits = {
                    **definition,
                    "minimum": low_bound,
                    "maximum": high_bound,
                }
            if low > high:
                raise ValueError(
                    f"{limits['label']}低值不能大于高值。"
                )
            if low < limits["minimum"] or high > limits["maximum"]:
                raise ValueError(
                    f"{limits['label']}范围必须在"
                    f"{limits['minimum']}–{limits['maximum']}之间。"
                )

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
        row = standardize_listing(raw)
        if row["category"] != "candidate":
            row["group"] = row["category"]
            groups[row["category"]].append(row)
            continue
        failed = False
        for condition in settings.conditions:
            for key, low, high in _component_ranges(condition):
                definition = affix_definition(key)
                value = row["values"].get(key)
                if value is None:
                    row["group"] = "unknown"
                    row["reason"] = f"没有写出{definition['label']}"
                    groups["unknown"].append(row)
                    failed = True
                    break
                if not low <= value <= high:
                    row["group"] = "outside"
                    row["reason"] = (
                        f"{definition['label']} {value} 不在 {low}–{high}"
                    )
                    groups["outside"].append(row)
                    failed = True
                    break
            if failed:
                break
        if failed:
            continue
        row["group"] = "matched"
        groups["matched"].append(row)

    for rows in groups.values():
        rows.sort(key=lambda row: float(row.get("price") or 0))
    return {
        "name": "蓝色小型护身符",
        "route": "DD373 魔法装备 · SC小符咒",
        "pool_size": len(raw_rows),
        "groups": groups,
        "fetch_errors": [],
        "verification_required": False,
        "standardization": {
            "structured": sum(
                bool(row.get("values"))
                for rows in groups.values()
                for row in rows
            ),
            "counts": {"conflict": 0},
        },
    }


def search_terms(settings: SmallCharmQuerySettings) -> tuple[str | None, ...]:
    if not settings.conditions:
        return (None,)
    priority = {
        key: index
        for index, key in enumerate(SEARCH_CONDITION_PRIORITY)
    }
    condition = min(
        settings.conditions,
        key=lambda item: priority.get(
            item.key,
            len(SEARCH_CONDITION_PRIORITY),
        ),
    )
    definition = affix_definition(condition.key)
    if condition.key == "poison_damage":
        if condition.minimum == condition.maximum and condition.minimum >= 100:
            return (str(condition.minimum),)
        return ("毒", "PSN", "PD") + (("451",) if condition.maximum == 451 else ())
    if definition.get("search_terms"):
        return tuple(definition["search_terms"])
    if PRIMARY_SEARCH_TERMS.get(definition["key"]):
        return PRIMARY_SEARCH_TERMS[definition["key"]]
    aliases = tuple(
        alias for alias in definition.get("aliases") or ()
        if len(alias) >= 2
    )
    return aliases[:2] or (definition["label"],)


def _cookie_opener(cookie_header: str):
    def opener(request, timeout):
        if cookie_header:
            request.add_unredirected_header("Cookie", cookie_header)
        return urllib.request.urlopen(request, timeout=timeout)
    return opener


def fetch_pool(
    settings: SmallCharmQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        path = (
            ROOT / "runtime" / "charm-research"
            / "small-charm-market-nonseason.json"
        )
        return (
            json.loads(path.read_text(encoding="utf-8")).get("listings", []),
            [],
            False,
            "",
        )
    realm = core.realm_for(settings.season, settings.version, settings.mode)
    channel = core.Dd373Channel(core.Fetcher(
        min_interval=0.8,
        timeout=30,
        ttl=300,
        cache_dir=core.LOCAL_CACHE,
        opener=_cookie_opener(settings.cookie_header),
    ))
    rows: dict[str, dict] = {}
    errors = []
    for term in search_terms(settings):
        page = 1
        while settings.max_pages is None or page <= settings.max_pages:
            if cancelled and cancelled():
                break
            if progress:
                progress(
                    f"抓取蓝色小型护身符 · "
                    f"{term or '完整分类'} 第 {page} 页…"
                )
            try:
                result = channel.query(Query(
                    kind="keyword" if term else "category",
                    type_id=TYPE_ID,
                    sub_type_id=SUB_TYPE_ID,
                    realm=realm,
                    keyword=term,
                    page=page,
                    order="price",
                ))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{term or '完整分类'} 第 {page} 页：{exc}")
                break
            if result.warning == core.WARNING_RATE_LIMITED:
                errors.append("DD373 返回了人机验证/WAF 页面")
                return list(rows.values()), errors, True, result.request_url
            if result.warning == core.WARNING_PARSE_BROKEN:
                errors.append(
                    f"{term or '完整分类'}：页面结构无法识别"
                )
                break
            for listing in result.listings:
                rows.setdefault(listing.shop_number or listing.title, {
                    "title": listing.title,
                    "price": str(listing.price_cny),
                    "url": listing.url,
                    "shop_number": listing.shop_number,
                })
            if not result.has_more:
                break
            page += 1
    return list(rows.values()), errors, False, ""


def run_query(
    settings: SmallCharmQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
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
