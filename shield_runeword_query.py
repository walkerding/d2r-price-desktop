"""Base-aware query for selected shield runewords."""
from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import class_offhand_query
import core
import offhand_shield_query
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
RUNEWORD_TYPE_ID = "2r7qfe"
DATA_PATH = ROOT / "data" / "shield_runewords_v1.json"
ITEMS = tuple(json.loads(DATA_PATH.read_text(encoding="utf-8"))["items"])
ITEM_BY_KEY = {item["key"]: item for item in ITEMS}

GENERAL_BASES = offhand_shield_query.GENERAL_BASES
ELITE_PALADIN_BASES = offhand_shield_query.ELITE_PALADIN_BASES
NECRO_BASES = tuple(json.loads(
    (ROOT / "data" / "necro_heads_v1.json").read_text(encoding="utf-8")
)["items"])
WARLOCK_BASES = tuple(json.loads(
    (ROOT / "data" / "warlock_books_v1.json").read_text(encoding="utf-8")
)["items"])

EXTRA_ALIASES = {
    "uit": ("统盾", "白统盾", "君主盾", "君主盾牌"),
    "pab": ("神圣骑盾", "骑士盾"),
    "pac": ("神圣青圆盾",),
    "pad": ("库盾", "库拉斯特之盾"),
    "pae": ("撒卡兰姆盾", "萨卡兰姆盾"),
    "paf": ("旋风盾", "涡旋盾"),
}

BASE_ROWS = {
    base["code"]: {
        **base,
        "base_group": "general",
    }
    for base in GENERAL_BASES
}
BASE_ROWS.update({
    base["code"]: {
        **base,
        "base_group": "paladin_elite",
    }
    for base in ELITE_PALADIN_BASES
})
BASE_ROWS.update({
    base["code"]: {
        **base,
        "base_group": "necro_head",
    }
    for base in NECRO_BASES
})
BASE_ROWS.update({
    base["code"]: {
        **base,
        "base_group": "warlock_book",
    }
    for base in WARLOCK_BASES
})
BASE_ALIASES = {
    code: tuple(dict.fromkeys((
        *(base.get("aliases") or ()),
        *EXTRA_ALIASES.get(code, ()),
    )))
    for code, base in BASE_ROWS.items()
}

BASE_TYPE_LABELS = {
    "monarch": "统治者大盾",
    "paladin_elite": "圣骑士盾",
    "general3": "普通3孔盾",
    "general2": "普通2孔盾",
    "necro_head": "死灵首级",
    "warlock_book": "术士法书",
}
GENERIC_BASE_HINTS = (
    (
        "paladin_elite",
        ("骑士精神盾", "骑士盾", "圣骑士盾", "圣骑盾"),
    ),
    ("necro_head", ("死灵首级", "死灵副手", "尿壶", "死人头", "骨盾")),
    ("warlock_book", ("术士书", "术士副手", "法典", "魔典", "宝典")),
    ("monarch", ("统盾", "君主盾", "统治者大盾")),
)
ASSOCIATION_SPLIT = re.compile(
    r"关联|可换|也可|或者|类似|类同|参考|平替"
)
RUNE_PACKAGE = re.compile(
    r"不包含底材|符文一套|一套.{0,10}符文|符文组|DIY", re.I
)
BUNDLE = re.compile(
    r"送|赠|任选|自选|组合买|拍\s*1\s*发\s*[2-9]|"
    r"拍\s*[2-9]\s*发|"
    r"精神剑.{0,5}精神盾|"
    r"双梦.{0,12}(?:三件套|一套|套装|头.{0,4}盾)|"
    r"(?:三件套|一套|套装).{0,12}双梦|"
    r"一套|"
    r"\d+\s*元.{0,40}\d+\s*元"
)
ETHEREAL = re.compile(r"无形|非有形|ETH(?!\w)", re.I)
MATERIAL = re.compile(r"有型|有形", re.I)


def item_for(key: str) -> dict:
    try:
        return ITEM_BY_KEY[key]
    except KeyError as exc:
        raise ValueError(f"未知盾牌符文之语：{key}") from exc


def _identity(title: str) -> str:
    return ASSOCIATION_SPLIT.split(title, maxsplit=1)[0]


def _alias_present(title: str, aliases: tuple[str, ...]) -> bool:
    folded = title.casefold()
    return any(alias.casefold() in folded for alias in aliases)


def _runeword_present(title: str, item: dict) -> bool:
    if _alias_present(title, tuple(item["aliases"])):
        return True
    if item["name"] not in title:
        return False
    if item["key"] == "spirit" and "精神剑" in title and "盾" not in title:
        return False
    return (
        _matched_bases(title) != []
        or any(hint in title for _group, hints in GENERIC_BASE_HINTS for hint in hints)
        or "盾" in title
    )


def _listing_matches_runeword(raw: dict, item: dict) -> bool:
    title = raw.get("title") or ""
    if _runeword_present(title, item):
        return True
    if _matched_bases(title) and _runeword_signature_present(title, item):
        return True
    names = tuple(dict.fromkeys((item["name"], *item["aliases"])))
    query_terms = tuple(raw.get("matched_terms") or ())
    for term in raw.get("matched_terms") or ():
        if any(name.casefold() in term.casefold() for name in names):
            if not (
                item["key"] == "spirit"
                and "精神剑" in title
                and "盾" not in title
            ):
                if item["key"] == "spirit":
                    base_codes = _matched_bases(title)
                    base_evidence = any(
                        any(
                            alias.casefold() in other_term.casefold()
                            for other_term in query_terms
                        )
                        for code in base_codes
                        for alias in BASE_ALIASES[code]
                    )
                    return bool(
                        base_evidence
                        and _spirit_values(title).get("fcr") is not None
                    )
                return False
    return False


def _runeword_signature_present(title: str, item: dict) -> bool:
    other_aliases = (
        alias
        for other in ITEMS
        if other["key"] != item["key"]
        for alias in (other["name"], *other["aliases"])
    )
    if any(alias in title for alias in other_aliases):
        return False
    values = _generic_values(title, item)
    if item["key"] == "spirit":
        return "fcr" in values
    if item["key"] == "exile":
        return "aura" in values or "enhanced_defense" in values
    if item["key"] == "phoenix":
        return "enhanced_damage" in values or "fire_absorb" in values
    if item["key"] == "dream":
        return "fhr" in values or "magic_find" in values
    if item["key"] == "splendor":
        return "enhanced_defense" in values
    return False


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
        if any(start < used_end and end > used_start for used_start, used_end in occupied):
            continue
        selected.append(code)
        occupied.append((start, end))
    return selected


def _base_type_for_code(code: str) -> str:
    row = BASE_ROWS.get(code)
    if row is None:
        return ""
    if code == "uit":
        return "monarch"
    return row["base_group"]


def _base_type(title: str, base_codes: list[str]) -> str:
    if base_codes:
        return _base_type_for_code(base_codes[0])
    for group, hints in GENERIC_BASE_HINTS:
        if any(hint in title for hint in hints):
            return group
    return ""


def _allowed_base(row: dict, item: dict) -> bool:
    allowed = item["base_types"]
    base_type = row["base_type"]
    sockets = int(row.get("base_max_sockets") or 0)
    if base_type == "general":
        return (
            ("general3" in allowed and sockets >= 3)
            or ("general2" in allowed and sockets >= 2)
            or ("monarch" in allowed and row["base_code"] == "uit")
        )
    if base_type == "monarch":
        return "monarch" in allowed
    if base_type == "paladin_elite":
        return "paladin_elite" in allowed
    if base_type == "necro_head":
        return "necro_head" in allowed
    if base_type == "warlock_book":
        return "warlock_book" in allowed
    return True


def allowed_base_rows(
    runeword_key: str,
    base_type: str = "不限",
    base_code: str = "",
) -> tuple[dict, ...]:
    item = item_for(runeword_key)
    rows = []
    for code, base in BASE_ROWS.items():
        row = {
            **base,
            "base_code": code,
            "base_type": _base_type_for_code(code),
        }
        sockets = int(base.get("max_sockets") or 0)
        if base_type == "monarch" and code != "uit":
            continue
        if base_type == "paladin_elite" and row["base_type"] != "paladin_elite":
            continue
        if base_type == "necro_head" and row["base_type"] != "necro_head":
            continue
        if base_type == "warlock_book" and row["base_type"] != "warlock_book":
            continue
        if base_type == "general3" and not (
            row["base_type"] == "general" and sockets >= 3
        ):
            continue
        if base_type == "general2" and not (
            row["base_type"] == "general" and sockets >= 2
        ):
            continue
        if base_code and code != base_code:
            continue
        if _allowed_base(row, item):
            rows.append(row)
    return tuple(rows)


def defense_bounds(
    runeword_key: str,
    base_type: str = "不限",
    base_code: str = "",
    form: str = "不限",
) -> tuple[int, int]:
    rows = allowed_base_rows(runeword_key, base_type, base_code)
    if not rows:
        return 0, 0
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
    low = min(minimums)
    high = max(maximums)
    if runeword_key == "exile":
        low = low * 320 // 100
        high = high * 360 // 100
    elif runeword_key == "splendor":
        low = low * 160 // 100
        high = high * 200 // 100
    elif runeword_key == "dream":
        low += 150
        high += 220
    return low, high


def search_terms(settings: ShieldRunewordSettings) -> tuple[str, ...]:
    item = item_for(settings.runeword_key)
    item_terms = list(item.get("search_terms") or (item["name"],))
    if settings.base_code:
        base = BASE_ROWS.get(settings.base_code) or {}
        aliases = tuple(dict.fromkeys((
            base.get("name") or "",
            *EXTRA_ALIASES.get(settings.base_code, ()),
        )))
        aliases = tuple(
            alias for alias in aliases
            if alias and re.search(r"[\u4e00-\u9fff]", alias)
        )[:2]
        terms = list(item_terms)
        terms.extend(aliases)
        if settings.all_resistance:
            low, high = settings.all_resistance
            values = [low] if low == high else [low, high]
            for alias in aliases:
                for value in values:
                    terms.append(f"{alias} {value}抗")
        return tuple(dict.fromkeys(terms))

    terms = list(item_terms)
    if settings.base_type != "不限":
        hints = {
            "monarch": ("统盾", "君主盾"),
            "paladin_elite": ("骑士盾", "圣骑士盾"),
            "general3": ("三孔盾",),
            "general2": ("二孔盾",),
            "necro_head": ("死灵首级", "死灵副手"),
            "warlock_book": ("术士书", "术士副手"),
        }.get(settings.base_type, ())
        for hint in hints:
            terms.append(f"{item['name']}盾 {hint}")
    if settings.all_resistance:
        low, high = settings.all_resistance
        values = [low] if low == high else [low, high]
        for value in values:
            terms.append(f"{item['name']}盾 {value}全抗")
            terms.append(f"{item['name']}盾 {value}抗")
    return tuple(dict.fromkeys(terms))


def _labelled_number(title: str, labels: tuple[str, ...]) -> int | None:
    label_pattern = "|".join(map(re.escape, labels))
    for pattern in (
        rf"(?<!\d)(\d{{1,3}})\s*[%％]?\s*(?:{label_pattern})(?![\u4e00-\u9fff])",
        rf"(?:{label_pattern})\s*[:：+]?\s*(\d{{1,3}})(?!\d)",
    ):
        match = re.search(pattern, title, re.I)
        if match:
            return int(match.group(1))
    return None


def _numbers(title: str) -> list[int]:
    return [
        int(value)
        for value in re.findall(r"(?<!\d)(\d{1,3})(?!\d)", title)
    ]


def _unique_in_range(title: str, low: int, high: int) -> int | None:
    values = sorted({value for value in _numbers(title) if low <= value <= high})
    return values[0] if len(values) == 1 else None


def _spirit_values(title: str) -> dict[str, int]:
    result = {}
    labelled = {
        "fcr": ("FCR", "施法", "高施"),
        "mana": ("法力", "蓝", "MANA"),
        "magic_absorb": ("魔法吸收", "魔吸", "吸收", "MA"),
    }
    for key, labels in labelled.items():
        value = _labelled_number(title, labels)
        if value is not None:
            result[key] = value
    compact = re.search(
        r"(?<!\d)(\d{2,3})\s*/\s*(\d{2,3})\s*/\s*(\d)\s*(?:吸收|MA)?",
        title,
        re.I,
    )
    if compact:
        result.setdefault("fcr", int(compact.group(1)))
        result.setdefault("mana", int(compact.group(2)))
        result.setdefault("magic_absorb", int(compact.group(3)))
    if "fcr" not in result:
        loose_fcr = re.search(
            r"(?<!\d)(2[5-9]|3[0-5])\s*满?\s*(?:FCR|施法|高施)",
            title,
            re.I,
        )
        if loose_fcr:
            result["fcr"] = int(loose_fcr.group(1))
    if "fcr" not in result:
        short = re.search(
            r"(?<!\d)(2[5-9]|3[0-5])\s*(?:满)?\s*(?:FCR|施法)?\s*精神盾",
            title,
            re.I,
        )
        if short:
            result["fcr"] = int(short.group(1))
    limits = {
        "fcr": (25, 35),
        "mana": (89, 112),
        "magic_absorb": (3, 8),
    }
    return {
        key: value
        for key, value in result.items()
        if limits[key][0] <= value <= limits[key][1]
    }


def _generic_values(title: str, item: dict) -> dict[str, int]:
    if item["key"] == "spirit":
        return _spirit_values(title)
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
    return result


def _defense(title: str) -> int | None:
    value, source = offhand_shield_query._final_defense(title)
    return value if source == "explicit" else None


def _base_all_resistance(title: str) -> int | None:
    value, _source = offhand_shield_query._all_resistance(
        title,
        infer_initial_bare_value=False,
    )
    return value


def _base_enhanced_defense(title: str, item: dict) -> int | None:
    value = offhand_shield_query._enhanced_defense(title)
    if value is None or not 1 <= value <= 15:
        return None
    if item["key"] in {"spirit", "dream"}:
        return value
    if re.search(r"(?:底材|超强|特等|无毛)", title):
        return value
    return None


def _base_enhanced_durability(title: str) -> int | None:
    return _labelled_number(
        title,
        ("增强耐久", "增加耐久", "耐久", "DUR"),
    )


def _skills(title: str, base_type: str) -> dict[str, int]:
    if base_type == "necro_head":
        names = class_offhand_query.plus3_skills(title, "necro_head")
    elif base_type == "warlock_book":
        names = class_offhand_query.plus3_skills(title, "warlock_book")
    else:
        names = []
    return {name: 3 for name in names}


def standardize_listing(raw: dict, item: dict) -> dict:
    title = _identity(raw.get("title") or "")
    bases = _matched_bases(title)
    base = BASE_ROWS[bases[0]] if len(bases) == 1 else None
    base_type = _base_type(title, bases)
    form = (
        "无形" if ETHEREAL.search(title)
        else "有形" if MATERIAL.search(title)
        else "未写"
    )
    category = "candidate"
    reason = ""
    name_present = _listing_matches_runeword(raw, item)
    if RUNE_PACKAGE.search(title):
        category = "bundle"
        reason = "标题销售的是符文组，不包含盾牌成品"
    elif item["key"] == "spirit" and "精神剑" in title and "精神盾" not in title:
        category = "unrecognised"
        reason = "这是精神剑，不是精神盾"
    elif BUNDLE.search(title):
        category = "bundle"
        reason = "标题包含多件、赠品或搭售"
    elif not name_present:
        category = "unrecognised"
        reason = f"没有确认是{item['name']}盾牌"
    return {
        "module": "shield_runeword",
        "runeword_key": item["key"],
        "runeword": item["name"],
        "title": raw.get("title") or "",
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "base": base["name"] if base else (
            BASE_TYPE_LABELS.get(base_type, "未写底材")
            if base_type else "未写底材"
        ),
        "base_code": base["code"] if base else "",
        "base_type": base_type,
        "base_grade": base["grade"] if base else "",
        "base_max_sockets": base["max_sockets"] if base else None,
        "form": form,
        "defense": _defense(title),
        "base_enhanced_defense": _base_enhanced_defense(title, item),
        "base_enhanced_durability": _base_enhanced_durability(title),
        "base_all_resistance": _base_all_resistance(title)
        if base_type == "paladin_elite" else None,
        "skills": _skills(title, base_type),
        "runeword_source": (
            "title"
            if _runeword_present(title, item)
            else "variable_signature"
            if _runeword_signature_present(title, item)
            else "dd373_search"
        ),
        "values": _generic_values(title, item),
    }


@dataclass(frozen=True)
class ShieldRunewordSettings:
    source: str = "live"
    runeword_key: str = "spirit"
    base_type: str = "不限"
    base_code: str = ""
    form: str = "不限"
    base_enhanced_defense: tuple[int, int] | None = None
    base_enhanced_durability: tuple[int, int] | None = None
    defense: tuple[int, int] | None = None
    all_resistance: tuple[int, int] | None = None
    required_skill: str = "不限"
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
    settings: ShieldRunewordSettings,
) -> dict:
    item = item_for(settings.runeword_key)
    ranges = settings.ranges or {}
    _validate_ranges(item, ranges)
    if settings.base_type != "不限" and settings.base_type not in BASE_TYPE_LABELS:
        raise ValueError("未知底材类型。")
    if settings.base_code and settings.base_code not in BASE_ROWS:
        raise ValueError("未知盾牌底材。")
    if settings.form not in {"不限", "有形", "无形"}:
        raise ValueError("未知形态。")
    if settings.all_resistance:
        if settings.all_resistance[0] > settings.all_resistance[1]:
            raise ValueError("全抗范围低值不能大于高值。")
    if settings.defense:
        if settings.defense[0] > settings.defense[1]:
            raise ValueError("防御范围低值不能大于高值。")
    for values, label in (
        (settings.base_enhanced_defense, "ED"),
        (settings.base_enhanced_durability, "增强耐久"),
    ):
        if values:
            if values[0] > values[1]:
                raise ValueError(f"{label}范围低值不能大于高值。")
            if values[0] < 0 or values[1] > 15:
                raise ValueError(f"{label}范围必须在0–15之间。")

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
        identity = _identity(title)
        if not _listing_matches_runeword(raw, item) and not (
            RUNE_PACKAGE.search(identity) and item["name"] in identity
        ) and not (
            item["key"] == "spirit" and "精神剑" in identity
        ):
            continue
        row = standardize_listing(raw, item)
        considered += 1
        if row["category"] != "candidate":
            row["group"] = row["category"]
            groups[row["category"]].append(row)
            continue
        if not _allowed_base(row, item):
            row["group"] = "outside"
            row["reason"] = "该底材不能制作当前盾牌符文之语"
            groups["outside"].append(row)
            continue
        if settings.base_type != "不限":
            actual_type = (
                "general3" if settings.base_type == "general3"
                and row["base_type"] == "general"
                else "general2" if settings.base_type == "general2"
                and row["base_type"] == "general"
                else row["base_type"]
            )
            if actual_type != settings.base_type:
                row["group"] = "outside"
                row["reason"] = "不是当前选择的底材类型"
                groups["outside"].append(row)
                continue
        if settings.base_code and row["base_code"] != settings.base_code:
            if not row["base_code"]:
                row["group"] = "unknown"
                row["reason"] = "没有写出具体底材"
                groups["unknown"].append(row)
            else:
                row["group"] = "outside"
                row["reason"] = "不是当前指定的底材"
                groups["outside"].append(row)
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
        if settings.base_enhanced_defense and settings.base_enhanced_defense != (0, 15):
            if row["base_enhanced_defense"] is None:
                row["group"] = "unknown"
                row["reason"] = "没有写底材 ED"
                groups["unknown"].append(row)
                continue
            if not settings.base_enhanced_defense[0] <= row["base_enhanced_defense"] <= settings.base_enhanced_defense[1]:
                row["group"] = "outside"
                row["reason"] = "底材 ED 不在指定范围"
                groups["outside"].append(row)
                continue
        if settings.base_enhanced_durability and settings.base_enhanced_durability != (0, 15):
            if row["base_enhanced_durability"] is None:
                row["group"] = "unknown"
                row["reason"] = "没有写增强耐久"
                groups["unknown"].append(row)
                continue
            if not settings.base_enhanced_durability[0] <= row["base_enhanced_durability"] <= settings.base_enhanced_durability[1]:
                row["group"] = "outside"
                row["reason"] = "增强耐久不在指定范围"
                groups["outside"].append(row)
                continue
        if settings.all_resistance and row["base_type"] == "paladin_elite":
            if row["base_all_resistance"] is None:
                row["group"] = "unknown"
                row["reason"] = "没有写底材全抗"
                groups["unknown"].append(row)
                continue
            if not settings.all_resistance[0] <= row["base_all_resistance"] <= settings.all_resistance[1]:
                row["group"] = "outside"
                row["reason"] = "底材全抗不在指定范围"
                groups["outside"].append(row)
                continue
        if settings.defense:
            if row["defense"] is None:
                row["group"] = "unknown"
                row["reason"] = "没有写防御"
                groups["unknown"].append(row)
                continue
            if not settings.defense[0] <= row["defense"] <= settings.defense[1]:
                row["group"] = "outside"
                row["reason"] = "防御不在指定范围"
                groups["outside"].append(row)
                continue
        if settings.required_skill != "不限":
            if row["base_type"] not in {"necro_head", "warlock_book"}:
                row["group"] = "outside"
                row["reason"] = "该底材不提供职业+3技能"
                groups["outside"].append(row)
                continue
            if row["skills"].get(settings.required_skill, 0) < 3:
                row["group"] = "unknown"
                row["reason"] = f"没有明确写出 +3{settings.required_skill}"
                groups["unknown"].append(row)
                continue
        missing = [
            next(
                variable
                for variable in item["variables"]
                if variable["key"] == key
            )
            for key, (low, high) in ranges.items()
            if key not in row["values"]
            and (low, high) != (
                next(
                    row["minimum"] for row in item["variables"]
                    if row["key"] == key
                ),
                next(
                    row["maximum"] for row in item["variables"]
                    if row["key"] == key
                ),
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
            f"{variable['label']}={row['values'][variable['key']]}"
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
        "name": f"符文之语 · {item['name']}盾",
        "route": "DD373 符文之语 · 副手",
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


def _cookie_opener(cookie_header: str):
    def opener(request, timeout):
        if cookie_header:
            request.add_unredirected_header("Cookie", cookie_header)
        return urllib.request.urlopen(request, timeout=timeout)
    return opener


def fetch_pool(
    settings: ShieldRunewordSettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        rows_by_shop = {}
        for filename in (
            "shield-runeword-market-nonseason.json",
            "shield-runeword-market-specific-season.json",
            "shield-base-market-season.json",
        ):
            path = (
                ROOT / "runtime" / "runeword-research" / filename
            )
            if not path.is_file():
                continue
            payload = json.loads(path.read_text(encoding="utf-8"))
            for row in payload.get("listings") or []:
                rows_by_shop.setdefault(
                    row.get("shop_number") or row.get("title"),
                    row,
                )
        return list(rows_by_shop.values()), [], False, ""
    runeword = item_for(settings.runeword_key)
    terms = search_terms(settings)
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
    for term in terms:
        page = 1
        while settings.max_pages is None or page <= settings.max_pages:
            if cancelled and cancelled():
                break
            if progress:
                progress(
                    f"抓取{runeword['name']}盾 · {term} 第 {page} 页…"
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
                    "matched_terms": [],
                })
                row = rows[listing.shop_number or listing.title]
                if term not in row["matched_terms"]:
                    row["matched_terms"].append(term)
            if not result.has_more:
                break
            page += 1
    return list(rows.values()), errors, False, ""


def run_query(
    settings: ShieldRunewordSettings,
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
