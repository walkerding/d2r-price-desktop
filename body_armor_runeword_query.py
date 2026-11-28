"""Base-aware query for selected body-armor runewords."""
from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import body_armor_query
import class_offhand_query
import core
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
RUNEWORD_TYPE_ID = "2r7qfe"
ITEMS = tuple(json.loads(
    (ROOT / "data" / "body_armor_runewords_v1.json").read_text(
        encoding="utf-8"
    )
)["items"])
ITEM_BY_KEY = {item["key"]: item for item in ITEMS}

BASE_PAYLOAD = json.loads(
    (ROOT / "data" / "character_body_armor_bases_v1.json").read_text(
        encoding="utf-8"
    )
)
BASES = tuple(BASE_PAYLOAD["items"])
BASE_ROWS = {base["code"]: base for base in BASES}
BASE_ALIASES = {
    base["code"]: tuple(dict.fromkeys((
        *base["aliases"],
        *body_armor_query.SELLER_BASE_ALIASES.get(base["name"], ()),
    )))
    for base in BASES
}
BASE_ALIASES["xtp"] = tuple(dict.fromkeys((
    *BASE_ALIASES["xtp"],
    "法师之铠",
    "法师铠",
    "法铠",
)))

ASSOCIATION_SPLIT = re.compile(
    r"关联|可换|也可|或者|类似|类同|参考|平替|堪比|媲美|不如|"
    r"差于|强于|比"
)
RUNE_PACKAGE = re.compile(
    r"不包含底材|符文一套|一套.{0,12}符文|符文组|DIY", re.I
)
BUNDLE = re.compile(
    r"送|赠|任选|自选|打包|组合买|"
    r"拍\s*1\s*发\s*[2-9]|拍\s*[2-9]\s*发|"
    r"一套|套装|三件套|头.{0,5}盾|盾.{0,5}甲|甲.{0,5}盾|"
    r"\d+\s*元.{0,40}\d+\s*元"
)
BASE_MATERIAL = re.compile(
    r"底材|材料|胚子|白板|未做|没做|可做|适合做|任务打孔|"
    r"符文之语底"
)
FINISHED = re.compile(r"成品|做好|已做|做好的|现做|成装")
ETHEREAL = re.compile(r"无形|非有形|ETH(?!\w)", re.I)
MATERIAL = re.compile(r"有型|有形", re.I)
WEAPON_HINTS = re.compile(
    r"剑底|剑材料|斧底|斧材料|弓底|弓材料|长柄底|权杖底|"
    r"法杖底|爪底|矛底|匕首底|锤底|水晶剑|幻化之刃|"
    r"雷锤|征战长枪|战争长枪|征服剑|回响|双手剑|单手剑|"
    r"(?:剑|斧|弓|矛|权杖|法杖|爪|匕首|锤)(?!甲)"
)
COMPARISON_MARKERS = re.compile(
    r"之下|不如|差于|强于|堪比|媲美|类似|类同|平替|相当于|等同于|比"
)


def item_for(key: str) -> dict:
    try:
        return ITEM_BY_KEY[key]
    except KeyError as exc:
        raise ValueError(f"未知胸甲符文之语：{key}") from exc


def _identity(title: str) -> str:
    return ASSOCIATION_SPLIT.split(title, maxsplit=1)[0]


def _alias_present(title: str, aliases: tuple[str, ...]) -> bool:
    folded = title.casefold()
    return any(alias.casefold() in folded for alias in aliases)


def _matched_bases(title: str) -> list[str]:
    folded = title.casefold()
    candidates = []
    for code, aliases in BASE_ALIASES.items():
        for alias in aliases:
            start = folded.find(alias.casefold())
            if start >= 0:
                candidates.append((start, -len(alias), code))
    candidates.sort()
    selected = []
    occupied = []
    for start, negative_length, code in candidates:
        end = start - negative_length
        if code in selected:
            continue
        if any(
            start < used_end and end > used_start
            for used_start, used_end in occupied
        ):
            continue
        selected.append(code)
        occupied.append((start, end))
    return selected


def _labelled_number(title: str, labels: tuple[str, ...]) -> int | None:
    label_pattern = "|".join(map(re.escape, labels))
    for pattern in (
        rf"(?<!\d)(\d{{1,5}})\s*[%％]?\s*(?:高|满)?\s*"
        rf"(?:{label_pattern})(?![\u4e00-\u9fff])",
        rf"(?:{label_pattern})\s*[:：+]?\s*(\d{{1,5}})(?!\d)",
    ):
        match = re.search(pattern, title, re.I)
        if match:
            return int(match.group(1))
    return None


def _numbers(title: str) -> list[int]:
    return [
        int(value)
        for value in re.findall(r"(?<!\d)(\d{1,5})(?!\d)", title)
    ]


def _unique_in_range(title: str, low: int, high: int) -> int | None:
    values = sorted({
        value for value in _numbers(title)
        if low <= value <= high
    })
    return values[0] if len(values) == 1 else None


def _variable_values(title: str, item: dict) -> dict[str, int]:
    result = {}
    for variable in item.get("variables") or ():
        value = _labelled_number(
            title,
            tuple(variable.get("aliases") or (variable["label"],)),
        )
        if value is None:
            value = _unique_in_range(
                title,
                variable["minimum"],
                variable["maximum"],
            )
        if (
            value is not None
            and variable["minimum"] <= value <= variable["maximum"]
        ):
            result[variable["key"]] = value
    if item["key"] == "dragon":
        compact = re.search(r"(?<!\d)([3-5])\s*/\s*(\d{3})(?!\d)", title)
        if compact:
            result.setdefault("all_attributes", int(compact.group(1)))
            result.setdefault("runeword_defense", int(compact.group(2)))
    return result


def _runeword_signature_present(title: str, item: dict) -> bool:
    if not _matched_bases(title):
        return False
    values = _variable_values(title, item)
    if item["key"] == "enigma":
        return "runeword_defense" in values and "传送" in title
    if item["key"] == "dragon":
        return "all_attributes" in values and "神圣之火" in title
    return False


def _runeword_present(title: str, item: dict) -> bool:
    aliases = tuple(item["aliases"])
    if not _alias_present(title, aliases):
        return False
    occurrences = []
    folded = title.casefold()
    for alias in aliases:
        start = folded.find(alias.casefold())
        while start >= 0:
            occurrences.append((start, start + len(alias)))
            start = folded.find(alias.casefold(), start + len(alias))
    if occurrences and all(
        COMPARISON_MARKERS.search(title[max(0, start - 8):start])
        or COMPARISON_MARKERS.match(title[end:end + 8])
        for start, end in occurrences
    ):
        return False
    if (
        item["key"] == "dragon"
        and "盾" in title
        and not _matched_bases(title)
    ):
        return False
    if not _matched_bases(title) and WEAPON_HINTS.search(title):
        return False
    return True


def _listing_matches_runeword(raw: dict, item: dict) -> bool:
    title = _identity(raw.get("title") or "")
    if _runeword_present(title, item):
        return True
    names = tuple(dict.fromkeys((item["name"], *item["aliases"])))
    matched_by_search = any(
        any(name.casefold() in term.casefold() for name in names)
        for term in raw.get("matched_terms") or ()
    )
    return matched_by_search and _runeword_signature_present(title, item)


def _finished_evidence(title: str, item: dict, values: dict) -> bool:
    if FINISHED.search(title) or values:
        return True
    if re.search(r"\d{4,5}\s*(?:防|防御)", title):
        return True
    if re.search(r"\d{1,3}\s*(?:抗性|抗)", title):
        return True
    if re.search(r"(?:生命|血量)\s*[:：]?\s*\d", title):
        return True
    fixed_evidence = {
        "enigma": ("+2所有技能", "+2 所有技能", "传送"),
        "fortitude": ("冰棱甲", "+25%施法", "+25施法", "全抗", "抗性"),
        "chains_of_honor": ("+2所有技能", "65抗", "+20力量", "吸血"),
        "dragon": ("神圣之火", "多头蛇"),
    }
    folded = title.casefold()
    return any(
        marker.casefold() in folded
        for marker in fixed_evidence.get(item["key"], ())
    )


def _final_defense(title: str) -> int | None:
    if body_armor_query.MULTIPLE_DEFENSE.search(title):
        return None
    values = body_armor_query._numbers(
        body_armor_query.FINAL_DEFENSE,
        title,
    )
    return values[0] if len(values) == 1 else None


def _base_enhanced_defense(title: str) -> int | None:
    values = body_armor_query._numbers(
        body_armor_query.ENHANCED,
        title,
    )
    values = [value for value in values if 1 <= value <= 15]
    return values[0] if len(values) == 1 else None


def _base_enhanced_durability(title: str) -> int | None:
    value = _labelled_number(
        title,
        ("增强耐久", "增加耐久", "耐久", "DUR"),
    )
    return value if value is not None and 1 <= value <= 15 else None


def standardize_listing(raw: dict, item: dict) -> dict:
    full_title = raw.get("title") or ""
    title = _identity(full_title)
    codes = _matched_bases(title)
    base = BASE_ROWS[codes[0]] if len(codes) == 1 else None
    form = (
        "无形" if ETHEREAL.search(title)
        else "有形" if MATERIAL.search(title)
        else "未写"
    )
    values = _variable_values(title, item)
    category = "candidate"
    reason = ""
    if RUNE_PACKAGE.search(title):
        category = "bundle"
        reason = "标题销售的是符文组，不包含胸甲成品"
    elif BUNDLE.search(title):
        category = "bundle"
        reason = "标题包含多件、赠品、任选或搭售"
    elif (
        BASE_MATERIAL.search(title)
        and not _finished_evidence(title, item, values)
    ):
        category = "unrecognised"
        reason = "标题描述的是底材，不是已经完成的符文之语"
    elif item["key"] == "dragon" and "盾" in title and not codes:
        category = "unrecognised"
        reason = "这是巨龙盾，不是巨龙胸甲"
    elif not _listing_matches_runeword(raw, item):
        category = "unrecognised"
        reason = f"没有确认是{item['name']}胸甲"
    return {
        "module": "body_armor_runeword",
        "runeword_key": item["key"],
        "runeword": item["name"],
        "title": full_title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "base": base["name"] if base else "未写底材",
        "base_code": base["code"] if base else "",
        "base_grade": base["grade"] if base else "",
        "base_max_sockets": base["max_sockets"] if base else None,
        "form": form,
        "defense": _final_defense(title),
        "base_enhanced_defense": _base_enhanced_defense(title),
        "base_enhanced_durability": _base_enhanced_durability(title),
        "runeword_source": (
            "title"
            if _runeword_present(title, item)
            else "variable_signature"
            if _runeword_signature_present(title, item)
            else "dd373_search"
        ),
        "values": values,
        "dd373_labels": list(raw.get("dd373_labels") or ()),
    }


def allowed_base_rows(
    runeword_key: str,
    base_code: str = "",
) -> tuple[dict, ...]:
    item = item_for(runeword_key)
    return tuple(
        {**base, "base_code": code}
        for code, base in BASE_ROWS.items()
        if (not base_code or code == base_code)
        and int(base.get("max_sockets") or 0) >= int(item["sockets"])
    )


def _apply_runeword_defense(
    runeword_key: str,
    low: int,
    high: int,
) -> tuple[int, int]:
    if runeword_key == "enigma":
        return low + 750, high + 775
    if runeword_key == "fortitude":
        return low * 3 + 15, high * 3 + 15
    if runeword_key == "chains_of_honor":
        return low * 170 // 100, high * 170 // 100
    if runeword_key == "dragon":
        return low + 360, high + 400
    return low, high


def defense_bounds(
    runeword_key: str,
    base_code: str = "",
    form: str = "不限",
) -> tuple[int, int]:
    rows = allowed_base_rows(runeword_key, base_code)
    minimums = []
    maximums = []
    for base in rows:
        normal_min = int(base["defense_min"])
        normal_max = (int(base["defense_max"]) + 1) * 115 // 100
        ethereal_min = normal_min * 3 // 2
        ethereal_max = (
            (int(base["defense_max"]) + 1) * 3 // 2
        ) * 115 // 100
        if form in {"不限", "有形"}:
            minimums.append(normal_min)
            maximums.append(normal_max)
        if form in {"不限", "无形"}:
            minimums.append(ethereal_min)
            maximums.append(ethereal_max)
    if not minimums:
        return 0, 0
    return _apply_runeword_defense(
        runeword_key,
        min(minimums),
        max(maximums),
    )


@dataclass(frozen=True)
class BodyArmorRunewordSettings:
    source: str = "live"
    runeword_key: str = "enigma"
    base_code: str = ""
    form: str = "不限"
    defense: tuple[int, int] | None = None
    base_enhanced_defense: tuple[int, int] | None = None
    base_enhanced_durability: tuple[int, int] | None = None
    ranges: dict[str, tuple[int, int]] | None = None
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None


def _validate_ranges(item: dict, ranges: dict[str, tuple[int, int]]) -> None:
    variables = {row["key"]: row for row in item.get("variables") or ()}
    for key, values in ranges.items():
        if key not in variables:
            raise ValueError(f"{item['name']}没有变量：{key}")
        low, high = values
        variable = variables[key]
        if low > high:
            raise ValueError(f"{variable['label']}低值不能大于高值。")
        if low < variable["minimum"] or high > variable["maximum"]:
            raise ValueError(
                f"{variable['label']}范围必须在"
                f"{variable['minimum']}–{variable['maximum']}之间。"
            )


def evaluate_rows(
    raw_rows: list[dict],
    settings: BodyArmorRunewordSettings,
) -> dict:
    item = item_for(settings.runeword_key)
    ranges = settings.ranges or {}
    _validate_ranges(item, ranges)
    if settings.base_code and settings.base_code not in BASE_ROWS:
        raise ValueError("未知胸甲底材。")
    if settings.form not in {"不限", "有形", "无形"}:
        raise ValueError("未知形态。")
    for values, label in (
        (settings.defense, "防御"),
        (settings.base_enhanced_defense, "底材 ED"),
        (settings.base_enhanced_durability, "增强耐久"),
    ):
        if values and values[0] > values[1]:
            raise ValueError(f"{label}低值不能大于高值。")
    for values, label in (
        (settings.base_enhanced_defense, "底材 ED"),
        (settings.base_enhanced_durability, "增强耐久"),
    ):
        if values and (values[0] < 0 or values[1] > 15):
            raise ValueError(f"{label}范围必须在0–15之间。")
    if settings.base_code:
        base = BASE_ROWS[settings.base_code]
        if int(base["max_sockets"]) < int(item["sockets"]):
            raise ValueError(
                f"{base['name']}最多{base['max_sockets']}孔，"
                f"不能制作{item['sockets']}孔的{item['name']}。"
            )
    if settings.defense:
        minimum, maximum = defense_bounds(
            settings.runeword_key,
            settings.base_code,
            settings.form,
        )
        if (
            settings.defense[0] < minimum
            or settings.defense[1] > maximum
        ):
            raise ValueError(
                f"防御范围超出可能值：允许 {minimum}–{maximum}。"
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
    considered = 0
    for raw in raw_rows:
        title = _identity(raw.get("title") or "")
        if not _listing_matches_runeword(raw, item) and not (
            _alias_present(title, tuple(item["aliases"]))
            and (
                RUNE_PACKAGE.search(title)
                or BASE_MATERIAL.search(title)
                or BUNDLE.search(title)
            )
        ):
            continue
        row = standardize_listing(raw, item)
        considered += 1
        if row["category"] != "candidate":
            row["group"] = row["category"]
            groups[row["category"]].append(row)
            continue
        if (
            row["base_max_sockets"] is not None
            and int(row["base_max_sockets"]) < int(item["sockets"])
        ):
            row["group"] = "outside"
            row["reason"] = (
                f"该底材最多{row['base_max_sockets']}孔，"
                f"不能制作{item['sockets']}孔符文之语"
            )
            groups["outside"].append(row)
            continue
        if settings.base_code and row["base_code"] != settings.base_code:
            row["group"] = "unknown" if not row["base_code"] else "outside"
            row["reason"] = (
                "没有写出具体底材"
                if not row["base_code"]
                else "不是当前指定的底材"
            )
            groups[row["group"]].append(row)
            continue
        if settings.form == "有形" and row["form"] == "无形":
            row["group"] = "outside"
            row["reason"] = "不符合有形筛选"
            groups["outside"].append(row)
            continue
        if settings.form == "无形" and row["form"] != "无形":
            row["group"] = "outside"
            row["reason"] = "没有明确写无形"
            groups["outside"].append(row)
            continue
        for key, label in (
            ("defense", "防御"),
            ("base_enhanced_defense", "底材 ED"),
            ("base_enhanced_durability", "增强耐久"),
        ):
            requested = getattr(settings, key)
            if not requested:
                continue
            value = row.get(key)
            if value is None:
                row["group"] = "unknown"
                row["reason"] = f"没有写{label}"
                groups["unknown"].append(row)
                break
            if not requested[0] <= value <= requested[1]:
                row["group"] = "outside"
                row["reason"] = f"{label}不在指定范围"
                groups["outside"].append(row)
                break
        if row.get("group") in {"unknown", "outside"}:
            continue
        variables = {
            variable["key"]: variable
            for variable in item.get("variables") or ()
        }
        missing = [
            variables[key]
            for key, (low, high) in ranges.items()
            if key not in row["values"]
            and (low, high) != (
                variables[key]["minimum"],
                variables[key]["maximum"],
            )
        ]
        if missing:
            row["group"] = "unknown"
            row["reason"] = "未写：" + "、".join(
                variable["label"] for variable in missing
            )
            groups["unknown"].append(row)
            continue
        outside = [
            variable["label"]
            for key, variable in variables.items()
            if key in ranges
            and key in row["values"]
            and not ranges[key][0] <= row["values"][key] <= ranges[key][1]
        ]
        if outside:
            row["group"] = "outside"
            row["reason"] = "；".join(outside) + " 不在指定范围"
            groups["outside"].append(row)
            continue
        row["group"] = "matched"
        groups["matched"].append(row)

    for rows in groups.values():
        rows.sort(key=lambda row: float(row.get("price") or 0))
    return {
        "name": f"符文之语 · {item['name']}胸甲",
        "route": "DD373 符文之语 · 衣服",
        "pool_size": considered,
        "groups": groups,
        "fetch_errors": [],
        "verification_required": False,
        "standardization": {
            "structured": sum(
                bool(row.get("values")) or bool(row.get("base_code"))
                for rows in groups.values()
                for row in rows
            ),
            "counts": {"conflict": 0},
        },
    }


def search_terms(settings: BodyArmorRunewordSettings) -> tuple[str, ...]:
    item = item_for(settings.runeword_key)
    terms = list(item.get("search_terms") or (item["name"],))
    if settings.base_code:
        base = BASE_ROWS[settings.base_code]
        aliases = [
            alias for alias in BASE_ALIASES[settings.base_code]
            if re.search(r"[\u4e00-\u9fff]", alias)
        ]
        terms.extend(aliases[:2])
    return tuple(dict.fromkeys(terms))


def _cookie_opener(cookie_header: str):
    def opener(request, timeout):
        if cookie_header:
            request.add_unredirected_header("Cookie", cookie_header)
        return urllib.request.urlopen(request, timeout=timeout)
    return opener


def fetch_pool(
    settings: BodyArmorRunewordSettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        path = (
            ROOT / "runtime" / "runeword-research"
            / "body-armor-runeword-market-nonseason.json"
        )
        return (
            json.loads(path.read_text(encoding="utf-8")).get("listings", []),
            [],
            False,
            "",
        )
    item = item_for(settings.runeword_key)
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
    errors = []
    for term in search_terms(settings):
        page = 1
        while settings.max_pages is None or page <= settings.max_pages:
            if cancelled and cancelled():
                break
            if progress:
                progress(
                    f"抓取{item['name']}胸甲 · {term} 第 {page} 页…"
                )
            try:
                result = channel.query(Query(
                    kind="keyword",
                    type_id=RUNEWORD_TYPE_ID,
                    sub_type_id=None,
                    realm=realm,
                    keyword=term,
                    page=page,
                ))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{term} 第 {page} 页：{exc}")
                break
            if result.warning == core.WARNING_RATE_LIMITED:
                errors.append("DD373 返回了人机验证/WAF 页面")
                return list(rows.values()), errors, True, result.request_url
            if result.warning == core.WARNING_PARSE_BROKEN:
                errors.append(f"{term}：页面结构无法识别")
                break
            page_html = fetcher.fetch(result.request_url).html
            labels = class_offhand_query._dd373_card_labels(page_html)
            for listing in result.listings:
                key = listing.shop_number or listing.title
                rows.setdefault(key, {
                    "title": listing.title,
                    "price": str(listing.price_cny),
                    "url": listing.url,
                    "shop_number": listing.shop_number,
                    "dd373_labels": list(
                        labels.get(listing.shop_number, ())
                    ),
                    "matched_terms": [],
                })
                if term not in rows[key]["matched_terms"]:
                    rows[key]["matched_terms"].append(term)
            if not result.has_more:
                break
            page += 1
    return list(rows.values()), errors, False, ""


def run_query(
    settings: BodyArmorRunewordSettings,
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
