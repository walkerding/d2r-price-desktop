"""Base-aware query for selected weapon runewords."""
from __future__ import annotations

import item_capabilities as caps

import affix_rules as rules

import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import bow_query
import class_offhand_query
import claw_query
import core
import polearm_query
import selected_weapon_query
import white_weapon_bases
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
RUNEWORD_TYPE_ID = "2r7qfe"
ITEMS = tuple(json.loads(
    (ROOT / "data" / "weapon_runewords_v1.json").read_text(
        encoding="utf-8"
    )
)["items"])
ITEM_BY_KEY = {item["key"]: item for item in ITEMS}

ALL_BASES = {
    base["code"]: base
    for base in white_weapon_bases.ALL_BASES
}
BASE_ROWS = {
    code: ALL_BASES[code]
    for item in ITEMS
    for code in item["base_codes"]
}
MISSING_BASE_CODES = tuple(
    code
    for item in ITEMS
    for code in item["base_codes"]
    if code not in ALL_BASES
)
if MISSING_BASE_CODES:
    raise ValueError(f"未知武器底材代码：{MISSING_BASE_CODES}")

SELLER_ALIASES = {
    **selected_weapon_query.SELLER_ALIASES,
    **bow_query.SELLER_ALIASES,
    **claw_query.SELLER_ALIASES,
    **polearm_query.SELLER_ALIASES,
}
SELLER_ALIASES["7cr"] = tuple(dict.fromkeys((
    *SELLER_ALIASES.get("7cr", ()),
    "幻化",
)))
BASE_ALIASES = {
    code: tuple(dict.fromkeys((
        *(base.get("aliases") or (base["name"],)),
        *SELLER_ALIASES.get(code, ()),
    )))
    for code, base in BASE_ROWS.items()
}
KIND_ORDER = tuple(
    kind for kind in white_weapon_bases.ALL_KIND_ORDER
    if any(base["weapon_kind"] == kind for base in BASE_ROWS.values())
)
NO_ETHEREAL_CODES = frozenset({"7cr"})
AMAZON_BOW_CODES = frozenset({"amc", "amb"})

ASSOCIATION_SPLIT = re.compile(
    r"关联|可换|也可|或者|类似|类同|参考|平替|堪比|媲美|不如|"
    r"差于|强于|比"
)
RUNE_PACKAGE = re.compile(
    r"不包含底材|符文一套|一套.{0,14}符文|符文组|DIY", re.I
)
BUNDLE = re.compile(
    r"送|赠|任选|自选|打包|组合买|一对|对爪|"
    r"请看表格|表格中价格|表格价格|"
    r"拍\s*1\s*发\s*[2-9]|拍\s*[2-9]\s*发|"
    r"一套|套装|三件套|武器.{0,5}盾|盾.{0,5}武器|"
    r"\d+\s*元.{0,50}\d+\s*元"
)
BASE_MATERIAL = re.compile(
    r"底材|材料|胚子|白板|未做|没做|可做|适合做|任务打孔|"
    r"符文之语底|底子"
)
FINISHED = re.compile(r"成品|做好|已做|做好的|现做|成装")
ETHEREAL = re.compile(r"无形|非有形|ETH(?!\w)", re.I)
MATERIAL = re.compile(r"有型|有形", re.I)
COMPARISON_MARKERS = re.compile(
    r"之下|不如|差于|强于|堪比|媲美|类似|类同|平替|"
    r"相当于|等同于|比|小"
)
ENHANCED_DURABILITY = re.compile(
    r"(?<!\d)(\d{1,2})\s*[%％]?\s*(?:增强耐久|增加耐久|耐久|DUR)|"
    r"(?:增强耐久|增加耐久|DUR)\s*[:：+]?\s*(\d{1,2})",
    re.I,
)
MOSAIC_CONTEXT = re.compile(r"马赛克|模糊|嵌饰|凤凰击|寒冰刃")


def item_for(key: str) -> dict:
    try:
        return ITEM_BY_KEY[key]
    except KeyError as exc:
        raise ValueError(f"未知武器符文之语：{key}") from exc


def _identity(title: str) -> str:
    return ASSOCIATION_SPLIT.split(title, maxsplit=1)[0]


def _alias_present(title: str, aliases: tuple[str, ...]) -> bool:
    folded = title.casefold()
    return any(alias.casefold() in folded for alias in aliases)


def _target_only_in_comparison(title: str, aliases: tuple[str, ...]) -> bool:
    occurrences = []
    folded = title.casefold()
    for alias in aliases:
        start = folded.find(alias.casefold())
        while start >= 0:
            occurrences.append((start, start + len(alias)))
            start = folded.find(alias.casefold(), start + len(alias))
    if not occurrences:
        return False
    return all(
        COMPARISON_MARKERS.search(title[max(0, start - 8):start])
        or COMPARISON_MARKERS.match(title[end:end + 8])
        for start, end in occurrences
    )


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
        rf"(?<!\d)(\d{{1,5}})\s*[%％]?\s*(?:{label_pattern})"
        rf"(?![\u4e00-\u9fff])",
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
    fallback_keys = {
        "ias",
        "damage",
        "enhanced_damage",
        "crushing_blow",
        "life_leech",
        "enemy_light_res",
        "enemy_cold_res",
        "fire_absorb",
    }
    for variable in item.get("variables") or ():
        value = _labelled_number(
            title,
            tuple(variable.get("aliases") or (variable["label"],)),
        )
        if value is None and variable["key"] in fallback_keys:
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
    if item["key"] == "cta":
        short_orders = re.search(
            r"(?<!\d)([1-6])\s*(?:波|BO)",
            title,
            re.I,
        )
        if short_orders:
            result.setdefault(
                "battle_orders",
                int(short_orders.group(1)),
            )
        compact = re.search(
            r"(?<!\d)([1-6])\s*/\s*([1-6])\s*/\s*([1-4])(?!\d)",
            title,
        )
        if not compact:
            compact = re.search(
                r"(?<!\d)([1-6])([1-6])([1-4])(?!\d)",
                title,
            )
        if not compact:
            compact = re.search(
                r"(?<!\d)([1-6])\s+([1-6])\s+([1-4])(?!\d)",
                title,
            )
        if compact:
            result.setdefault("battle_command", int(compact.group(1)))
            result.setdefault("battle_orders", int(compact.group(2)))
            result.setdefault("battle_cry", int(compact.group(3)))
    elif item["key"] == "grief":
        compact = re.search(
            r"(?<!\d)([34]\d{2})\s*/\s*([34]\d)(?!\d)",
            title,
        )
        if compact:
            result.setdefault("damage", int(compact.group(1)))
            result.setdefault("ias", int(compact.group(2)))
    return result


def _base_enhanced_damage(title: str) -> int | None:
    values = selected_weapon_query._numbers(
        selected_weapon_query.ENHANCED_DAMAGE,
        title,
    )
    values = [value for value in values if 1 <= value <= 15]
    return values[0] if len(values) == 1 else None


def _base_attack_rating(title: str) -> int | None:
    values = selected_weapon_query._numbers(
        selected_weapon_query.ATTACK_RATING,
        title,
    )
    values = [value for value in values if 1 <= value <= 3]
    return values[0] if len(values) == 1 else None


def _base_enhanced_durability(title: str) -> int | None:
    values = [
        int(value)
        for match in ENHANCED_DURABILITY.finditer(title)
        if (value := next((part for part in match.groups() if part), None))
    ]
    values = [value for value in values if 1 <= value <= 15]
    return values[0] if len(values) == 1 else None


def _amazon_bow_skill(title: str) -> int | None:
    values = bow_query._numbers(bow_query.AMAZON_SKILL, title)
    return values[0] if len(values) == 1 else None


def _has_finished_evidence(title: str, values: dict) -> bool:
    return bool(
        FINISHED.search(title)
        or values
        or re.search(
            r"忽略目标防御|防止怪物自愈|压碎性打击|"
            r"狂热光环|专注光环|冰系技能伤害",
            title,
            re.I,
        )
    )


def _runeword_present(title: str, item: dict) -> bool:
    aliases = tuple(item["aliases"])
    if not _alias_present(title, aliases):
        return False
    if _target_only_in_comparison(title, aliases):
        return False
    if item["key"] == "infinity" and re.search(
        r"无限(?:回蓝|回魔|续航)", title
    ):
        return False
    if item["key"] in {"phoenix", "ice"} and MOSAIC_CONTEXT.search(title):
        codes = _matched_bases(title)
        if not any(code in item["base_codes"] for code in codes):
            return False
    if item["key"] == "phoenix" and "盾" in title and not _matched_bases(title):
        return False
    return True


def standardize_listing(raw: dict, item: dict) -> dict:
    full_title = raw.get("title") or ""
    title = _identity(full_title)
    codes = _matched_bases(title)
    base = BASE_ROWS.get(codes[0]) if len(codes) == 1 else None
    all_matched_base = (
        ALL_BASES.get(codes[0]) if len(codes) == 1 else None
    )
    values = _variable_values(title, item)
    form = (
        "无形" if ETHEREAL.search(title)
        else "有形" if MATERIAL.search(title)
        else "未写"
    )
    socket_state, sockets = (
        selected_weapon_query._socket_state(title, base or {"max_sockets":int(item["sockets"])})
    )
    claw_skills = (
        claw_query.skill_levels(title)
        if base and item.get("base_skill") == "claw" and rules.item_type(base) == "h2h2"
        else {}
    )
    category = "candidate"
    reason = ""
    if RUNE_PACKAGE.search(title):
        category = "bundle"
        reason = "标题销售的是符文组，不包含武器成品"
    elif BUNDLE.search(title):
        category = "bundle"
        reason = "标题包含多件、赠品、任选或搭售"
    elif (
        BASE_MATERIAL.search(title)
        and not _has_finished_evidence(title, values)
    ):
        category = "unrecognised"
        reason = "标题描述的是底材，不是已经完成的符文之语"
    elif len(codes) > 1:
        category = "bundle"
        reason = "标题同时列出多个武器底材"
    elif not _runeword_present(title, item):
        category = "unrecognised"
        reason = f"没有确认是{item['name']}武器"
    elif all_matched_base and all_matched_base["code"] not in item["base_codes"]:
        category = "wrong_base"
        reason = "该底材不能制作当前符文之语"
    elif sockets is not None and sockets != int(item["sockets"]):
        category = "wrong_sockets"
        reason = f"标题孔数与{item['sockets']}孔要求不符"
    elif base and caps.impossible_socket(base["code"],"white","weapon",int(item["sockets"])):
        category = "wrong_sockets"
        reason = "该底材无法达到符文之语要求孔数"
    elif form == "无形" and not caps.union_allows_ethereal([base["code"]] if base else [r["base_code"] for r in allowed_base_rows(item["key"])], "white"):
        category = "wrong_base"
        reason = "该底材不存在无形版本"
    return {
        "module": "weapon_runeword",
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
        "weapon_kind": base["weapon_kind"] if base else "",
        "max_sockets": base["max_sockets"] if base else None,
        "form": form,
        "socket_state": socket_state,
        "sockets": sockets,
        "base_enhanced_damage": _base_enhanced_damage(title),
        "base_attack_rating": _base_attack_rating(title),
        "base_enhanced_durability": _base_enhanced_durability(title),
        "base_skill_level": (
            _amazon_bow_skill(title)
            if (
                base
                and item.get("base_skill") == "amazon_bow"
                and base["code"] in AMAZON_BOW_CODES
            )
            else None
        ),
        "claw_skills": claw_skills,
        "values": values,
        "dd373_labels": list(raw.get("dd373_labels") or ()),
    }


def allowed_base_rows(
    runeword_key: str,
    weapon_kind: str = "不限",
    base_code: str = "",
) -> tuple[dict, ...]:
    item = item_for(runeword_key)
    rows = []
    for code in item["base_codes"]:
        base = BASE_ROWS[code]
        if weapon_kind != "不限" and base["weapon_kind"] != weapon_kind:
            continue
        if base_code and code != base_code:
            continue
        cap = caps.socket_cap(code, "white")
        if cap is not None and cap < int(item["sockets"]):
            continue
        rows.append({**base, "base_code": code})
    return tuple(rows)


@dataclass(frozen=True)
class WeaponRunewordSettings:
    source: str = "live"
    runeword_key: str = "grief"
    weapon_kind: str = "不限"
    base_code: str = ""
    form: str = "不限"
    enhanced_damage: tuple[int, int] | None = None
    attack_rating: tuple[int, int] | None = None
    enhanced_durability: tuple[int, int] | None = None
    required_base_skill: bool = False
    required_claw_skill: str = "不限"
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
    settings: WeaponRunewordSettings,
) -> dict:
    item = item_for(settings.runeword_key)
    ranges = settings.ranges or {}
    _validate_ranges(item, ranges)
    if settings.weapon_kind not in {"不限", *KIND_ORDER}:
        raise ValueError("未知武器类型。")
    if (
        settings.base_code
        and settings.base_code not in item["base_codes"]
    ):
        raise ValueError("该底材不属于当前符文之语。")
    if settings.form not in {"不限", "有形", "无形"}:
        raise ValueError("未知形态。")
    allowed = allowed_base_rows(settings.runeword_key,settings.weapon_kind,settings.base_code)
    if not allowed:
        raise ValueError("当前底材/武器类别不能制作此符文之语")
    caps.validate_form_selection([row["base_code"] for row in allowed],"white",settings.form)
    if item.get("availability") == "non_season" and settings.season:
        if settings.season != "非赛季":
            raise ValueError(f"{item['name']}仅支持非赛季查询。")
    if settings.required_claw_skill != "不限":
        if item.get("base_skill") != "claw":
            raise ValueError("当前符文之语没有爪类技能筛选。")
        if rules.item_type(BASE_ROWS.get(settings.base_code, {})) == "h2h":
            raise ValueError("当前马赛克底材不能自带单项技能。")
        if settings.required_claw_skill not in claw_query.SKILL_NAMES:
            raise ValueError("未知爪类技能。")
    for values, label, high_limit in (
        (settings.enhanced_damage, "底材 ED", 15),
        (settings.attack_rating, "底材 AR", 3),
        (settings.enhanced_durability, "增强耐久", 15),
    ):
        if values:
            if values[0] > values[1]:
                raise ValueError(f"{label}低值不能大于高值。")
            if values[0] < 0 or values[1] > high_limit:
                raise ValueError(
                    f"{label}范围必须在0–{high_limit}之间。"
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
        if not _runeword_present(title, item) and not (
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
            group = (
                "outside"
                if row["category"] in {"wrong_base", "wrong_sockets"}
                else row["category"]
            )
            row["group"] = group
            groups[group].append(row)
            continue
        if settings.weapon_kind != "不限" and row["weapon_kind"] != settings.weapon_kind:
            row["group"] = "outside"
            row["reason"] = "不是当前选择的武器类型"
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
        for row_key, settings_key, label in (
            ("base_enhanced_damage", "enhanced_damage", "底材 ED"),
            ("base_attack_rating", "attack_rating", "底材 AR"),
            ("base_enhanced_durability", "enhanced_durability", "增强耐久"),
        ):
            requested = getattr(settings, settings_key)
            if not requested:
                continue
            value = row.get(row_key)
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
        if settings.required_base_skill:
            if not item.get("base_skill"):
                raise ValueError("当前符文之语没有底材技能筛选。")
            if row["base_skill_level"] != 3:
                row["group"] = "unknown"
                row["reason"] = "没有明确写出底材 +3 弓技能"
                groups["unknown"].append(row)
                continue
        if settings.required_claw_skill != "不限":
            if row["claw_skills"].get(settings.required_claw_skill, 0) < 3:
                row["group"] = "unknown"
                row["reason"] = (
                    f"没有明确写出底材 +3"
                    f"{settings.required_claw_skill}"
                )
                groups["unknown"].append(row)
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
        "name": f"符文之语 · {item['name']}武器",
        "route": "DD373 符文之语 · 武器",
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


def search_terms(settings: WeaponRunewordSettings) -> tuple[str, ...]:
    item = item_for(settings.runeword_key)
    terms = list(item.get("search_terms") or (item["name"],))
    if settings.base_code:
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
    settings: WeaponRunewordSettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        path = (
            ROOT / "runtime" / "runeword-research"
            / "weapon-runeword-market-nonseason.json"
        )
        return (
            json.loads(path.read_text(encoding="utf-8")).get("listings", []),
            [],
            False,
            "",
        )
    item = item_for(settings.runeword_key)
    if item.get("availability") == "non_season" and settings.season != "非赛季":
        raise ValueError(f"{item['name']}仅支持非赛季查询。")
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
                    f"抓取{item['name']}武器 · {term} 第 {page} 页…"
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
    settings: WeaponRunewordSettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    evaluate_rows([], settings)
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
