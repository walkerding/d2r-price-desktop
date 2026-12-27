"""Base-aware query for selected helmet runewords."""
from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import barbarian_helm_query
import class_offhand_query
import core
import druid_helm_query
import helmet_query
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
RUNEWORD_TYPE_ID = "2r7qfe"
ITEMS = tuple(json.loads(
    (ROOT / "data" / "helmet_runewords_v1.json").read_text(
        encoding="utf-8"
    )
)["items"])
ITEM_BY_KEY = {item["key"]: item for item in ITEMS}

GENERAL_BASES = tuple(json.loads(
    (ROOT / "data" / "helmet_elite_bases_v1.json").read_text(
        encoding="utf-8"
    )
)["items"])
BARBARIAN_BASES = tuple(json.loads(
    (ROOT / "data" / "barbarian_helm_bases_v1.json").read_text(
        encoding="utf-8"
    )
)["items"])
DRUID_BASES = tuple(json.loads(
    (ROOT / "data" / "druid_helm_bases_v1.json").read_text(
        encoding="utf-8"
    )
)["items"])
BASE_ROWS = {
    **{
        base["code"]: {**base, "base_type": "general"}
        for base in GENERAL_BASES
    },
    **{
        base["code"]: {**base, "base_type": "barbarian"}
        for base in BARBARIAN_BASES
    },
    **{
        base["code"]: {**base, "base_type": "druid"}
        for base in DRUID_BASES
    },
}
BASE_ALIASES = {
    code: tuple(base.get("aliases") or (base["name"],))
    for code, base in BASE_ROWS.items()
}
BASE_TYPE_LABELS = {
    "general": "通用头盔",
    "barbarian": "野蛮人头盔",
    "druid": "德鲁伊头盔",
}
GENERIC_BASE_HINTS = {
    "general": ("通用头盔", "普通头盔"),
    "barbarian": ("野蛮人", "5BO", "5波", "波头", "娃娃头"),
    "druid": ("德鲁伊", "鹿头", "狼头", "熊头", "灵头"),
}
import white_specific_skills as specific
BARBARIAN_SKILLS = specific.names("barbarian")
DRUID_SKILLS = druid_helm_query.CANDIDATE_NAMES

ASSOCIATION_SPLIT = re.compile(
    r"关联|可换|也可|或者|类似|类同|参考|平替"
)
RUNE_PACKAGE = re.compile(
    r"不包含底材|符文一套|一套.{0,10}符文|符文组|DIY", re.I
)
BUNDLE = re.compile(
    r"送|赠|任选|自选|组合买|拍\s*1\s*发\s*[2-9]|"
    r"拍\s*[2-9]\s*发|一套|请看表格|表格中价格|"
    r"双梦.{0,12}(?:三件套|套装|头.{0,4}盾)|"
    r"\d+\s*元.{0,40}\d+\s*元"
)
ETHEREAL = re.compile(r"无形|非有形|ETH(?!\w)", re.I)
MATERIAL = re.compile(r"有型|有形", re.I)
COMPLETED = re.compile(r"成品|已完成|已经做好|做好的")


def item_for(key: str) -> dict:
    try:
        return ITEM_BY_KEY[key]
    except KeyError as exc:
        raise ValueError(f"未知头盔符文之语：{key}") from exc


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


def _base_type(title: str, codes: list[str]) -> str:
    if codes:
        return BASE_ROWS[codes[0]]["base_type"]
    for base_type, hints in GENERIC_BASE_HINTS.items():
        if any(hint in title for hint in hints):
            return base_type
    return ""


def _runeword_present(title: str, item: dict) -> bool:
    if item["key"] == "dream" and "盾" in title and not any(
        marker in title for marker in ("梦境头", "梦境头盔")
    ) and not _matched_bases(title):
        return False
    return _alias_present(title, tuple(item["aliases"]))


def _number(value: str | None) -> int | None:
    if value is None:
        return None
    if value.isdigit():
        return int(value)
    if value in "一二三四五六七八九":
        return "一二三四五六七八九".index(value) + 1
    return None


def _skill_levels(title: str, base_type: str) -> dict[str, int]:
    if base_type == "druid":
        return {
            skill: 3
            for skill in druid_helm_query.plus3_skills(title)
        }
    if base_type != "barbarian":
        return {}
    result = specific.levels("barbarian",title)
    for label, pattern in (
        ("战斗命令", barbarian_helm_query.BO_PATTERN),
        ("战斗指挥", barbarian_helm_query.BC_PATTERN),
        ("寻找物品", barbarian_helm_query.FI_PATTERN),
    ):
        values = [
            value
            for match in pattern.finditer(title)
            if (value := _number(match.group(1))) is not None
        ]
        if values:
            result[label] = max(values)
    if re.search(
        r"(?<!\d)(?:5|五)\s*(?:BO|波头|波底材)",
        title,
        re.I,
    ):
        result["战斗命令"] = 3
    return result


def _labelled_number(title: str, labels: tuple[str, ...]) -> int | None:
    pattern = "|".join(map(re.escape, labels))
    for candidate in (
        rf"(?<!\d)(\d{{1,3}})\s*[%％]?\s*(?:{pattern})",
        rf"(?:{pattern})\s*[:：+]?\s*(\d{{1,3}})(?!\d)",
    ):
        match = re.search(candidate, title, re.I)
        if match:
            return int(match.group(1))
    return None


def _values(title: str, item: dict) -> dict[str, int]:
    result = {}
    for variable in item.get("variables") or ():
        value = _labelled_number(
            title,
            tuple(variable.get("aliases") or (variable["label"],)),
        )
        if (
            value is not None
            and variable["minimum"] <= value <= variable["maximum"]
        ):
            result[variable["key"]] = value
    if item["key"] == "flickering_flame":
        compact = re.search(
            r"(?<!\d)([4-8])\s*[-/]\s*(\d{1,2})\s*[-+]\s*(\d{1,3})",
            title,
        )
        if compact:
            result.setdefault("aura", int(compact.group(1)))
            result.setdefault("fire_pierce", int(compact.group(2)))
            result.setdefault("mana", int(compact.group(3)))
    return result


def standardize_listing(raw: dict, item: dict) -> dict:
    title = _identity(raw.get("title") or "")
    codes = _matched_bases(title)
    base = BASE_ROWS[codes[0]] if len(codes) == 1 else None
    base_type = _base_type(title, codes)
    labels = tuple(raw.get("dd373_labels") or ())
    category = "candidate"
    reason = ""
    if RUNE_PACKAGE.search(title):
        category = "bundle"
        reason = "标题销售的是符文组，不包含头盔成品"
    elif BUNDLE.search(title):
        category = "bundle"
        reason = "标题包含多件、赠品或搭售"
    elif item["key"] == "dream" and "梦境盾" in title:
        category = "unrecognised"
        reason = "这是梦境盾，不是梦境头盔"
    elif not _runeword_present(title, item):
        category = "unrecognised"
        reason = f"没有确认是{item['name']}头盔"
    return {
        "module": "helmet_runeword",
        "runeword_key": item["key"],
        "runeword": item["name"],
        "title": raw.get("title") or "",
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "base": base["name"] if base else (
            BASE_TYPE_LABELS.get(base_type, "未写")
            if base_type else "未写底材"
        ),
        "base_code": base["code"] if base else "",
        "base_type": base_type,
        "base_grade": base["grade"] if base else "",
        "form": (
            "无形" if ETHEREAL.search(title)
            else "有形" if MATERIAL.search(title)
            else "未写"
        ),
        "defense": _final_defense(title),
        "enhanced_defense": helmet_query._numbers(
            helmet_query.ENHANCED,
            title,
        )[0]
        if len(helmet_query._numbers(helmet_query.ENHANCED, title)) == 1
        else None,
        "enhanced_durability": _labelled_number(
            title,
            ("增强耐久", "增加耐久", "耐久", "DUR"),
        ),
        "skills": _skill_levels(title, base_type),
        "values": _values(title, item),
        "dd373_labels": list(labels),
    }


def _final_defense(title: str) -> int | None:
    values = helmet_query._final_defense(title)
    return values[0] if len(values) == 1 else None


def allowed_base_rows(
    base_type: str = "不限",
    base_code: str = "",
) -> tuple[dict, ...]:
    rows = []
    for code, base in BASE_ROWS.items():
        if base_type != "不限" and base["base_type"] != base_type:
            continue
        if base_code and code != base_code:
            continue
        rows.append({**base, "base_code": code})
    return tuple(rows)


def defense_bounds(
    runeword_key: str,
    base_type: str = "不限",
    base_code: str = "",
    form: str = "不限",
) -> tuple[int, int]:
    rows = allowed_base_rows(base_type, base_code)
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
    low, high = min(minimums), max(maximums)
    if runeword_key == "cure":
        low, high = low * 175 // 100, high * 200 // 100
    elif runeword_key == "metamorphosis":
        low, high = low * 150 // 100, high * 180 // 100
    elif runeword_key == "coven":
        low, high = low * 130 // 100, high * 150 // 100
    elif runeword_key == "delirium":
        low += 261
        high += 261
    elif runeword_key == "dream":
        low += 150
        high += 220
    return low, high


@dataclass(frozen=True)
class HelmetRunewordSettings:
    source: str = "live"
    runeword_key: str = "cure"
    base_type: str = "不限"
    base_code: str = ""
    form: str = "不限"
    defense: tuple[int, int] | None = None
    enhanced_defense: tuple[int, int] | None = None
    enhanced_durability: tuple[int, int] | None = None
    required_skill: str = "不限"
    ranges: dict[str, tuple[int, int]] | None = None
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None


def evaluate_rows(
    raw_rows: list[dict],
    settings: HelmetRunewordSettings,
) -> dict:
    item = item_for(settings.runeword_key)
    ranges = settings.ranges or {}
    variables = {row["key"]: row for row in item.get("variables") or ()}
    for key, (low, high) in ranges.items():
        if key not in variables:
            raise ValueError(f"{item['name']}没有变量：{key}")
        if low > high or low < variables[key]["minimum"] or high > variables[key]["maximum"]:
            raise ValueError(f"{variables[key]['label']}范围无效。")
    if settings.base_type != "不限" and settings.base_type not in BASE_TYPE_LABELS:
        raise ValueError("未知头盔类型。")
    if settings.base_code and settings.base_code not in BASE_ROWS:
        raise ValueError("未知头盔底材。")
    if settings.form not in {"不限", "有形", "无形"}:
        raise ValueError("未知形态。")
    if settings.required_skill != "不限":
        allowed_skills = (
            BARBARIAN_SKILLS if settings.base_type == "barbarian"
            else DRUID_SKILLS if settings.base_type == "druid"
            else ()
        )
        if settings.required_skill not in allowed_skills:
            raise ValueError("当前头盔类型没有该技能筛选。")

    groups = {
        "matched": [], "outside": [], "unknown": [],
        "unrecognised": [], "blind": [], "bundle": [], "over": [],
    }
    considered = 0
    for raw in raw_rows:
        title = raw.get("title") or ""
        if not _runeword_present(_identity(title), item):
            continue
        row = standardize_listing(raw, item)
        considered += 1
        if row["category"] != "candidate":
            row["group"] = row["category"]
            groups[row["category"]].append(row)
            continue
        if settings.base_type != "不限" and row["base_type"] != settings.base_type:
            row["group"] = "outside"
            row["reason"] = "不是当前选择的头盔类型"
            groups["outside"].append(row)
            continue
        if settings.base_code and row["base_code"] != settings.base_code:
            row["group"] = "unknown" if not row["base_code"] else "outside"
            row["reason"] = "没有写具体底材" if not row["base_code"] else "不是指定底材"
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
            ("enhanced_defense", "底材ED"),
            ("enhanced_durability", "增强耐久"),
        ):
            requested = getattr(settings, key)
            if not requested or requested == (0, 15):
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
        if settings.required_skill != "不限" and row["skills"].get(
            settings.required_skill, 0
        ) < 3:
            row["group"] = "unknown"
            row["reason"] = f"没有明确 +3{settings.required_skill}"
            groups["unknown"].append(row)
            continue
        missing = [
            variable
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
            for variable in item["variables"]
            if variable["key"] in ranges
            and variable["key"] in row["values"]
            and not ranges[variable["key"]][0]
            <= row["values"][variable["key"]]
            <= ranges[variable["key"]][1]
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
        "name": f"符文之语 · {item['name']}头盔",
        "route": "DD373 符文之语 · 头盔",
        "pool_size": considered,
        "groups": groups,
        "fetch_errors": [],
        "verification_required": False,
        "standardization": {
            "structured": sum(bool(row.get("values")) or bool(row.get("base_code")) for rows in groups.values() for row in rows),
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
    settings: HelmetRunewordSettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        path = (
            ROOT / "runtime" / "runeword-research"
            / "helmet-runeword-market-nonseason.json"
        )
        return json.loads(path.read_text(encoding="utf-8")).get("listings", []), [], False, ""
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
    rows = {}
    errors = []
    terms = tuple(item.get("search_terms") or (item["name"],))
    for term in terms:
        page = 1
        while settings.max_pages is None or page <= settings.max_pages:
            if cancelled and cancelled():
                break
            if progress:
                progress(f"抓取{item['name']} · {term} 第 {page} 页…")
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
                rows.setdefault(listing.shop_number or listing.title, {
                    "title": listing.title,
                    "price": str(listing.price_cny),
                    "url": listing.url,
                    "shop_number": listing.shop_number,
                    "dd373_labels": list(labels.get(listing.shop_number, ())),
                })
            if not result.has_more:
                break
            page += 1
    return list(rows.values()), errors, False, ""


def run_query(
    settings: HelmetRunewordSettings,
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
