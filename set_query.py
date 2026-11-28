"""Structured lookup for the small selected D2R set-item market."""
from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import class_offhand_query
import core
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
SET_TYPE_ID = "acusrc"
DATA_PATH = ROOT / "data" / "set_items_v1.json"
_DATA = json.loads(DATA_PATH.read_text(encoding="utf-8"))

SETS = tuple(_DATA["sets"])
SET_BY_KEY = {entry["key"]: entry for entry in SETS}
SET_ITEMS = tuple(
    item
    for entry in SETS
    for item in entry["items"]
)
STANDALONE = tuple(_DATA["standalone"])
WHOLE_ONLY = tuple(_DATA["whole_set_only"])
ITEMS = (*SET_ITEMS, *STANDALONE, *WHOLE_ONLY)
ITEM_BY_KEY = {item["key"]: item for item in ITEMS}
ITEM_KEYS_BY_SET = {
    entry["key"]: tuple(
        item["key"]
        for item in entry["items"]
        if item["kind"] == "item"
    )
    for entry in SETS
}

ASSOCIATION_SPLIT = re.compile(
    r"关联|可换|也可|或者|类似|类同|参考|平替"
)
STRONG_FULL = re.compile(
    r"全套|整套|一套|完整|(?:5|五|6|六)\s*件(?:套)?|"
    r"全身甲胄|全身甲胃"
)
PARTIAL_SET = re.compile(r"(?:2|二|3|三|4|四)\s*件(?:套)?")
BUNDLE = re.compile(
    r"送|赠|打包|任选|自选|随便挑|买一送一|组合买|"
    r"拍\s*1\s*发\s*[2-9]|拍\s*[2-9]|"
    r"(?:2|二|3|三|4|四|5|五|6|六)\s*件套?|"
    r"[2-9]\s*个|随机发|有多件|有\d+个可选|头手腰"
)
GIVEAWAY = re.compile(
    r"送|赠|任选|自选|组合买|➕|＋|买.+送|"
    r"拍\s*1\s*发\s*[2-9]|拍\s*[2-9]"
)
ETHEREAL = re.compile(r"无形|以太|ETH(?!\w)", re.I)


def item_for(key: str) -> dict:
    try:
        return ITEM_BY_KEY[key]
    except KeyError as exc:
        raise ValueError(f"未知套装目标：{key}") from exc


def _contains_alias(title: str, alias: str) -> bool:
    return alias.casefold() in title.casefold()


def item_present(title: str, item: dict) -> bool:
    for alias in item.get("aliases") or ():
        if not _contains_alias(title, alias):
            continue
        if alias.startswith("术士") and not any(
            family in title for family in ("霍拉松", "赫拉森")
        ):
            continue
        return True
    return False


def matching_item_keys(title: str) -> tuple[str, ...]:
    identity = ASSOCIATION_SPLIT.split(title, maxsplit=1)[0]
    return tuple(
        item["key"]
        for item in ITEMS
        if item["kind"] == "item" and item_present(identity, item)
    )


def _set_entry_for_item(item: dict) -> dict | None:
    return next(
        (
            entry for entry in SETS
            if any(candidate["key"] == item["key"] for candidate in entry["items"])
        ),
        None,
    )


def _numbers_in(value: str) -> list[int]:
    return [int(row) for row in re.findall(r"(?<!\d)(\d{1,3})(?!\d)", value)]


def _labelled_number(
    title: str,
    labels: tuple[str, ...],
) -> int | None:
    label_pattern = "|".join(map(re.escape, labels))
    patterns = (
        rf"(?<!\d)(\d{{1,3}})\s*(?:{label_pattern})(?![\u4e00-\u9fff])",
        rf"(?:{label_pattern})\s*[:：+]?\s*(\d{{1,3}})(?!\d)",
    )
    for pattern in patterns:
        match = re.search(pattern, title, re.I)
        if match:
            return int(match.group(1))
    return None


def _unique_in_range(
    values: list[int],
    minimum: int,
    maximum: int,
) -> int | None:
    candidates = sorted({value for value in values if minimum <= value <= maximum})
    return candidates[0] if len(candidates) == 1 else None


def _ordered_values(
    title: str,
    count: int,
    minima: tuple[int, ...],
    maxima: tuple[int, ...],
) -> list[int] | None:
    """Find a compact sequence whose positional ranges are compatible."""
    values = _numbers_in(title)
    for start in range(0, max(0, len(values) - count + 1)):
        candidate = values[start:start + count]
        if all(
            minima[index] <= candidate[index] <= maxima[index]
            for index in range(count)
        ):
            return candidate
    return None


def _tal_rasha_orb(title: str) -> dict[str, int]:
    levels: dict[str, int] = {}
    named: dict[str, int] = {}
    for match in re.finditer(r"(?<!\d)([12])\s*([冰电火]+)", title):
        level = int(match.group(1))
        for element in match.group(2):
            key = {
                "冰": "cold_mastery",
                "电": "lightning_mastery",
                "火": "fire_mastery",
            }.get(element)
            if key:
                named[key] = level
    for key, labels in (
        ("cold_mastery", ("冰系精通", "冰精通")),
        ("lightning_mastery", ("雷系精通", "电系精通", "雷精通", "电精通")),
        ("fire_mastery", ("火系精通", "火精通")),
    ):
        value = _labelled_number(title, labels)
        if value is not None:
            named[key] = value

    if named:
        levels.update(named)
        return levels

    match = re.search(
        r"(?<!\d)([12])\s*(?:[-/ ]\s*([12])\s*(?:[-/ ]\s*([12])))"
        r"(?!\d)",
        title,
    )
    if match is None:
        match = re.search(
            r"(?<!\d)([12])([12])([12])(?!\d)",
            title,
        )
    if match:
        levels["cold_mastery"] = int(match.group(1))
        levels["lightning_mastery"] = int(match.group(2))
        levels["fire_mastery"] = int(match.group(3))
    return levels


def _horazon_armor(title: str) -> dict[str, int]:
    result: dict[str, int] = {}
    for key, labels in (
        ("enhanced_defense", ("强化防御", "增强防御", "ED")),
        ("mana", ("法力", "蓝")),
        ("cold_resist", ("冰抗",)),
        ("lightning_resist", ("电抗", "雷抗")),
        ("fire_resist", ("火抗",)),
    ):
        value = _labelled_number(title, labels)
        if value is not None:
            result[key] = value

    residue = title
    for labels in (
        ("强化防御", "增强防御", "ED"),
        ("法力", "蓝"),
        ("冰抗",),
        ("电抗", "雷抗"),
        ("火抗",),
    ):
        label_pattern = "|".join(map(re.escape, labels))
        residue = re.sub(
            rf"\d{{1,3}}\s*(?:{label_pattern})|"
            rf"(?:{label_pattern})\s*[:：+]?\s*\d{{1,3}}",
            " ",
            residue,
            flags=re.I,
        )
    values = _numbers_in(residue)
    mana_values = [value for value in values if 75 <= value <= 100]
    resist_values = [value for value in values if 15 <= value <= 25]
    if "mana" not in result and len(mana_values) == 1:
        result["mana"] = mana_values[0]
    if len(resist_values) >= 3:
        for key, value in zip(
            ("cold_resist", "lightning_resist", "fire_resist"),
            resist_values[-3:],
        ):
            result.setdefault(key, value)
    elif len(mana_values) == 2 and not resist_values:
        result.setdefault("enhanced_defense", mana_values[0])
        result.setdefault("mana", mana_values[1])
    return result


def _horazon_head(title: str) -> dict[str, int]:
    result: dict[str, int] = {}
    strength = _labelled_number(title, ("力量", "力"))
    mdr = _labelled_number(title, ("魔法伤害降低", "减伤", "MDR"))
    if strength is not None:
        result["strength"] = strength
    if mdr is not None:
        result["magic_damage_reduction"] = mdr
    compact = _ordered_values(title, 2, (10, 7), (20, 10))
    if compact:
        result.setdefault("strength", compact[0])
        result.setdefault("magic_damage_reduction", compact[1])
    return result


def _horazon_gloves(title: str) -> dict[str, int]:
    result: dict[str, int] = {}
    for key, labels in (
        ("attack_rating", ("准确", "命中", "AR")),
        ("dexterity", ("敏捷", "敏", "DEX")),
        ("life", ("生命", "血")),
    ):
        value = _labelled_number(title, labels)
        if value is not None:
            result[key] = value
    compact = _ordered_values(title, 3, (95, 10, 30), (150, 15, 40))
    if compact:
        result.setdefault("attack_rating", compact[0])
        result.setdefault("dexterity", compact[1])
        result.setdefault("life", compact[2])
    elif "dexterity" not in result or "life" not in result:
        compact_pair = _ordered_values(title, 2, (10, 30), (15, 40))
        if compact_pair:
            result.setdefault("dexterity", compact_pair[0])
            result.setdefault("life", compact_pair[1])
    return result


def _horazon_boots(title: str) -> dict[str, int]:
    result: dict[str, int] = {}
    for key, labels in (
        ("strength", ("力量", "力", "STR")),
        ("dexterity", ("敏捷", "敏", "DEX")),
        ("magic_resist", ("魔法抗性", "魔抗", "MR")),
    ):
        value = _labelled_number(title, labels)
        if value is not None:
            result[key] = value
    compact = _ordered_values(title, 3, (10, 10, 20), (15, 15, 30))
    if compact:
        for key, value in zip(
            ("strength", "dexterity", "magic_resist"),
            compact,
        ):
            result.setdefault(key, value)
    return result


def _horazon_book(title: str) -> dict[str, int]:
    result: dict[str, int] = {}
    vitality = _labelled_number(title, ("活力", "体力", "体能", "VIT"))
    life = _labelled_number(title, ("生命", "血"))
    if vitality is not None:
        result["vitality"] = vitality
    if life is not None:
        result["life"] = life
    compact = _ordered_values(title, 2, (20, 30), (30, 50))
    if compact:
        result.setdefault("vitality", compact[0])
        result.setdefault("life", compact[1])
    return result


def item_values(title: str, item: dict) -> dict[str, int]:
    key = item["key"]
    if key == "tal_rasha_orb":
        return _tal_rasha_orb(title)
    if key == "horazon_armor":
        return _horazon_armor(title)
    if key == "horazon_helm":
        return _horazon_head(title)
    if key == "horazon_gloves":
        return _horazon_gloves(title)
    if key == "horazon_boots":
        return _horazon_boots(title)
    if key == "horazon_book":
        return _horazon_book(title)

    result: dict[str, int] = {}
    for variable in item.get("variables") or ():
        key = variable["key"]
        minimum = variable["minimum"]
        maximum = variable["maximum"]
        labels = tuple(variable.get("aliases") or (variable["label"],))
        value = _labelled_number(title, labels)
        if value is None:
            value = _unique_in_range(_numbers_in(title), minimum, maximum)
        if value is not None:
            result[key] = value
    return result


def _socket_state(title: str, item: dict) -> str:
    if not item.get("max_sockets"):
        return "none"
    if re.search(r"无孔|未打孔|0\s*(?:孔|S)", title, re.I):
        return "0"
    if (
        re.search(r"(?<!\d)1\s*(?:孔|S)(?!\w)", title, re.I)
        or re.search(r"已打孔|打完孔|镶嵌|镶孔", title, re.I)
    ):
        return "1"
    return "unknown"


@dataclass(frozen=True)
class SetQuerySettings:
    source: str = "live"
    item_key: str = "tal_rasha_full"
    ranges: dict[str, tuple[int, int]] | None = None
    socket_mode: str = "不限"
    upgraded_only: bool = False
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None


def _validate_settings(settings: SetQuerySettings) -> dict:
    item = item_for(settings.item_key)
    allowed = {
        variable["key"]: variable
        for variable in item.get("variables") or ()
    }
    ranges = {}
    for key, values in (settings.ranges or {}).items():
        if key not in allowed:
            raise ValueError(f"{item['name']}没有变量：{key}")
        low, high = values
        variable = allowed[key]
        if low > high:
            raise ValueError(f"{variable['label']}低值不能大于高值。")
        if (
            low < variable["minimum"]
            or high > variable["maximum"]
        ):
            raise ValueError(
                f"{variable['label']}范围必须在"
                f"{variable['minimum']}–{variable['maximum']}之间。"
            )
        ranges[key] = (low, high)
    if settings.socket_mode not in {"不限", "0", "1"}:
        raise ValueError("未知打孔状态。")
    if settings.socket_mode != "不限" and not item.get("max_sockets"):
        raise ValueError("这件套装物品没有打孔状态。")
    return {"item": item, "ranges": ranges}


def _full_set_match(title: str, item: dict) -> tuple[bool | None, str]:
    set_entry = _set_entry_for_item(item)
    if set_entry:
        if not any(
            family.casefold() in title.casefold()
            for family in set_entry["family_aliases"]
        ):
            return None, ""
        family_key = set_entry["key"]
        family_items = ITEM_KEYS_BY_SET[family_key]
        named = sum(
            1 for key in family_items if item_present(title, ITEM_BY_KEY[key])
        )
        if STRONG_FULL.search(title) or named >= item["set_size"]:
            if PARTIAL_SET.search(title) and not re.search(
                rf"(?:{item['set_size']}|"
                + ("五" if item["set_size"] == 5 else "六")
                + r")\s*件",
                title,
            ):
                return False, "标题是部分套装组合，不是完整套装"
            return True, ""
        if named:
            return False, "只提到了部分套装部位"
        return False, "没有确认是完整套装"

    if not any(
        marker in title for marker in ("西刚", "西岗", "西钢")
    ):
        return None, ""
    aliases = item.get("aliases") or ()
    if any(_contains_alias(title, alias) for alias in aliases):
        if item["key"] == "sigon_full" and PARTIAL_SET.search(title):
            return False, "西刚必须完整6件"
        return True, ""
    if "西刚" in title or "西岗" in title or "西钢" in title:
        if re.search(r"(?:6|六)\s*件", title):
            return True, ""
        return False, "没有确认是完整6件套"
    return False, "没有确认是完整套装"


def standardize_listing(raw: dict, selected: dict | None = None) -> dict:
    title = raw.get("title") or ""
    identity = ASSOCIATION_SPLIT.split(title, maxsplit=1)[0]
    matched = matching_item_keys(identity)
    labels = tuple(raw.get("dd373_labels") or ())
    values = item_values(identity, selected) if selected else {}
    return {
        "module": "set_item",
        "item_key": selected["key"] if selected else "",
        "item_name": selected["name"] if selected else "",
        "set_name": (
            selected.get("set_name")
            or (
                _set_entry_for_item(selected) or {}
            ).get("name", "")
            if selected
            else ""
        ),
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "matched_items": list(matched),
        "dd373_labels": list(labels),
        "values": values,
        "socket_state": (
            _socket_state(identity, selected) if selected else "none"
        ),
        "form": "无形" if ETHEREAL.search(identity) else "未写",
    }


def evaluate_rows(raw_rows: list[dict], settings: SetQuerySettings) -> dict:
    validated = _validate_settings(settings)
    item = validated["item"]
    ranges = validated["ranges"]
    groups = {
        "matched": [],
        "outside": [],
        "unknown": [],
        "unrecognised": [],
        "blind": [],
        "bundle": [],
        "over": [],
    }
    considered = 0
    for raw in raw_rows:
        title = raw.get("title") or ""
        identity = ASSOCIATION_SPLIT.split(title, maxsplit=1)[0]
        row = standardize_listing(raw, item)

        if item["kind"] == "full_set":
            full_match, full_reason = _full_set_match(identity, item)
            if full_match is None:
                continue
            if not full_match:
                if full_reason == "只提到了部分套装部位":
                    row["group"] = "outside"
                else:
                    row["group"] = "unknown"
                row["reason"] = full_reason
                groups[row["group"]].append(row)
                considered += 1
                continue
            if GIVEAWAY.search(identity):
                row["group"] = "bundle"
                row["reason"] = "标题包含多件或搭售"
                groups["bundle"].append(row)
                considered += 1
                continue
            row["group"] = "matched"
            groups["matched"].append(row)
            considered += 1
            continue

        if not item_present(identity, item):
            other_matches = matching_item_keys(identity)
            set_entry = _set_entry_for_item(item)
            if set_entry:
                family_keys = set(ITEM_KEYS_BY_SET[set_entry["key"]])
                relevant = any(key in family_keys for key in other_matches)
            else:
                relevant = False
            if relevant:
                row["group"] = "outside"
                row["reason"] = f"不是所选物品：{item['name']}"
            else:
                continue
            groups[row["group"]].append(row)
            considered += 1
            continue

        other_items = [
            key for key in matching_item_keys(identity)
            if key != item["key"]
        ]
        if other_items or BUNDLE.search(identity):
            row["group"] = "bundle"
            row["reason"] = "标题包含多件、任选、赠品或搭售"
            groups["bundle"].append(row)
            considered += 1
            continue

        missing = [
            next(
                candidate
                for candidate in item["variables"]
                if candidate["key"] == key
            )
            for key, (low, high) in ranges.items()
            if key not in row["values"]
            and (low, high) != (
                next(
                    candidate["minimum"]
                    for candidate in item["variables"]
                    if candidate["key"] == key
                ),
                next(
                    candidate["maximum"]
                    for candidate in item["variables"]
                    if candidate["key"] == key
                ),
            )
        ]
        if missing:
            row["group"] = "unknown"
            row["reason"] = "未写：" + "、".join(
                candidate["label"] for candidate in missing
            )
            groups["unknown"].append(row)
            considered += 1
            continue

        outside = []
        for key, (low, high) in ranges.items():
            if key not in row["values"]:
                continue
            if not low <= row["values"][key] <= high:
                outside.append(
                    f"{next(candidate['label'] for candidate in item['variables'] if candidate['key'] == key)}"
                    f"={row['values'][key]}"
                )
        if outside:
            row["group"] = "outside"
            row["reason"] = "；".join(outside) + " 不在指定范围"
            groups["outside"].append(row)
            considered += 1
            continue

        if item.get("max_sockets") and settings.socket_mode != "不限":
            if row["socket_state"] == "unknown":
                row["group"] = "unknown"
                row["reason"] = "没有写打孔状态"
                groups["unknown"].append(row)
                considered += 1
                continue
            if row["socket_state"] != settings.socket_mode:
                row["group"] = "outside"
                row["reason"] = "不符合打孔状态"
                groups["outside"].append(row)
                considered += 1
                continue

        if settings.upgraded_only and item["key"] == "orphan_helm":
            if "升级" not in identity:
                row["group"] = "outside"
                row["reason"] = "不是升级后的吉永之脸"
                groups["outside"].append(row)
                considered += 1
                continue

        row["group"] = "matched"
        groups["matched"].append(row)
        considered += 1

    for rows in groups.values():
        rows.sort(key=lambda row: float(row.get("price") or 0))
    return {
        "name": item["name"],
        "route": f"DD373 套装 · {item.get('set_name') or item['name']}",
        "pool_size": considered,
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


def _cookie_opener(cookie_header: str):
    def opener(request, timeout):
        if cookie_header:
            request.add_unredirected_header("Cookie", cookie_header)
        return urllib.request.urlopen(request, timeout=timeout)
    return opener


def fetch_pool(
    settings: SetQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        payload = json.loads(
            (
                ROOT / "runtime" / "set-research"
                / "set-market-season.json"
            ).read_text(encoding="utf-8")
        )
        return payload.get("listings") or [], [], False, ""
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
    for term in item.get("search_terms") or (item["name"],):
        page = 1
        while settings.max_pages is None or page <= settings.max_pages:
            if cancelled and cancelled():
                break
            if progress:
                progress(f"抓取套装 · {term} 第 {page} 页…")
            try:
                result = channel.query(Query(
                    kind="keyword",
                    type_id=SET_TYPE_ID,
                    sub_type_id=None,
                    realm=realm,
                    keyword=term,
                    page=page,
                ))
            except Exception as exc:  # noqa: BLE001 - surfaced to the UI
                errors.append(f"{term} 第 {page} 页：{exc}")
                break
            if result.warning == core.WARNING_RATE_LIMITED:
                errors.append("DD373 返回了人机验证/WAF 页面")
                return list(rows.values()), errors, True, result.request_url
            if result.warning == core.WARNING_PARSE_BROKEN:
                errors.append(f"{term}：页面结构无法识别")
                break
            page_html = fetcher.fetch(result.request_url).html
            labels_by_shop = class_offhand_query._dd373_card_labels(page_html)
            for listing in result.listings:
                rows.setdefault(listing.shop_number or listing.title, {
                    "title": listing.title,
                    "price": str(listing.price_cny),
                    "url": listing.url,
                    "shop_number": listing.shop_number,
                    "dd373_labels": list(
                        labels_by_shop.get(listing.shop_number, ())
                    ),
                })
            if not result.has_more:
                break
            page += 1
    return list(rows.values()), errors, False, ""


def run_query(
    settings: SetQuerySettings,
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
