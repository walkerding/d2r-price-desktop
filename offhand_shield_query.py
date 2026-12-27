"""Cross-base query engines for useful white shield bases."""
from __future__ import annotations
import socket_evidence as socket_info

import json
import re
import unicodedata
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import core
import dd373_white_filters
import helmet_base_logic
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
WHITE_TYPE_ID = "tk989m"
SHIELD_SUB_TYPE_ID = "hq0mah"

GENERAL_PAYLOAD = json.loads(
    (ROOT / "data" / "general_shields_v1.json").read_text(encoding="utf-8")
)
PALADIN_PAYLOAD = json.loads(
    (ROOT / "data" / "paladin_shields_v1.json").read_text(encoding="utf-8")
)
GENERAL_BASES = tuple(GENERAL_PAYLOAD["items"])
PALADIN_BASES = tuple(PALADIN_PAYLOAD["items"])
GENERAL_BY_CODE = {base["code"]: base for base in GENERAL_BASES}
PALADIN_BY_CODE = {base["code"]: base for base in PALADIN_BASES}
MONARCH_BASE = GENERAL_BY_CODE["uit"]
ELITE_PALADIN_BASES = tuple(
    base for base in PALADIN_BASES if base["grade"] == "精华"
)
ELITE_PALADIN_BY_CODE = {
    base["code"]: base for base in ELITE_PALADIN_BASES
}

MONARCH_ALIASES = (
    "统治者大盾",
    "统治者之盾",
    "君主盾",
    "君主盾牌",
    "统盾",
    "白统盾",
    "Monarch",
)
PALADIN_EXTRA_ALIASES = {
    "pab": ("神圣骑盾",),
    "pac": ("神圣青圆盾", "神聖輕圓盾"),
    "pad": ("库盾", "庫盾", "库拉斯特之盾"),
    "pae": ("撒卡兰姆盾", "撒卡兰姆盾牌", "薩卡蘭姆盾"),
    "paf": ("旋风盾", "涡旋盾", "渦旋盾"),
}
PALADIN_ALIASES = {
    base["code"]: tuple(dict.fromkeys((
        *base["aliases"],
        *PALADIN_EXTRA_ALIASES.get(base["code"], ()),
    )))
    for base in ELITE_PALADIN_BASES
}
NON_ELITE_PALADIN_ALIASES = tuple(
    alias
    for base in PALADIN_BASES
    if base["grade"] != "精华"
    for alias in base["aliases"]
) + ("骑士盾", "圣骑士盾", "圣骑盾")

SOCKET_NUMBER = r"[0-9一二三四五六七八九]"
TASK_SOCKET = re.compile(
    rf"(?:任务|铁匠|拉苏克)?\s*"
    rf"(?:打孔|开孔|堵孔)\s*(?:必出|必|直接|可|能|出)*\s*"
    rf"({SOCKET_NUMBER})\s*(?:孔|空|[sS])|"
    rf"任务(?:必|直接)?\s*({SOCKET_NUMBER})\s*(?:孔|空|[sS])",
    re.I,
)
ACTUAL_SOCKET = re.compile(
    rf"(?:天然|天生|自带|已|当前)?\s*({SOCKET_NUMBER})\s*孔|"
    rf"({SOCKET_NUMBER})\s*S(?![A-Za-z0-9])",
    re.I,
)
EMPTY_SOCKET = re.compile(r"无孔|未打孔|没有孔|0\s*孔|光板")
ETHEREAL = re.compile(r"无形|非有形|ETH(?!\w)", re.I)
MATERIAL = re.compile(r"有型|有形", re.I)
ENHANCED_DEFENSE = re.compile(
    r"(?<!\d)(\d{1,3})\s*[%％]?\s*(?:ED|增强防御|强化防御|增防)|"
    r"(?:增强|强化)\s*(\d{1,3})\s*(?:防御|防)",
    re.I,
)
FINAL_DEFENSE = re.compile(
    r"(\d{2,5})\s*[】\]]?\s*(?:点)?\s*(?:防|防御)(?![A-Za-z0-9])|"
    r"(?:防|防御)(?:值)?\s*[：:]?\s*(\d{2,5})(?![0-9])",
    re.I,
)
ALL_RESISTANCE_PATTERNS = (
    re.compile(
        r"(?<!\d)(\d{1,2})\s*[%％]?\s*"
        r"(?:全抗|所有抗性|全抗性|四抗|抗性|抗|RES|R)(?![A-Za-z])",
        re.I,
    ),
    re.compile(
        r"(?<!\d)(?:全抗|所有抗性|全抗性|四抗|抗性|RES)\s*"
        r"[：:]?\s*(\d{1,2})(?![0-9])"
        r"(?!\s*(?:ED|AR|增强|命中|防御|防))",
        re.I,
    ),
)
BUNDLE = re.compile(
    r"送|赠|打包|任选|自选|买一送一|"
    r"拍\s*1\s*发\s*[2-9]|拍\s*[2-9]"
)
COMPLETED_RUNEWORD = re.compile(
    r"(?<!不要)(?<!不是)(?<!非)(?:成品|已完成|已经做好|做好的)"
)
ASSOCIATION_SPLIT = re.compile(
    r"关联|可换|也可|或者|或换|比|类似|类同|同款|参考"
)


def _number(value: str) -> int:
    return (
        int(value)
        if value.isdigit()
        else "一二三四五六七八九".index(value) + 1
    )


def _numbers(
    pattern: re.Pattern[str],
    title: str,
) -> list[int]:
    values = []
    for match in pattern.finditer(unicodedata.normalize("NFKC", title)):
        value = next((part for part in match.groups() if part), None)
        if value is not None:
            values.append(_number(value))
    return sorted(set(values))


def _all_resistance(
    title: str,
    *,
    infer_initial_bare_value: bool = False,
) -> tuple[int | None, str]:
    values: set[int] = set()
    normalized = unicodedata.normalize("NFKC", title)
    for pattern in ALL_RESISTANCE_PATTERNS:
        for match in pattern.finditer(normalized):
            value = next((part for part in match.groups() if part), None)
            if value is not None and 0 <= int(value) <= 45:
                values.add(int(value))
    if len(values) == 1:
        return next(iter(values)), "explicit"
    if len(values) > 1:
        return None, "ambiguous"
    if re.search(r"(?:全抗|所有抗性|四抗)", normalized):
        return None, "mention_without_value"
    if infer_initial_bare_value:
        initial = re.match(
            r"^\s*(?:[【\[][^】\]]*[】\]])?\s*"
            r"(\d{1,2})(?!\d)\s*(.*)$",
            normalized,
        )
        if initial:
            value = int(initial.group(1))
            suffix = initial.group(2)
            if (
                0 <= value <= 45
                and not re.match(
                    r"(?:孔|S|ED|AR|命中|准确|增伤|防御|防)",
                    suffix,
                    re.I,
                )
            ):
                return value, "inferred_bare"
    return None, "missing"


def _identity(title: str) -> str:
    return ASSOCIATION_SPLIT.split(title, maxsplit=1)[0]


def _match_aliases(
    title: str,
    aliases_by_code: dict[str, tuple[str, ...]],
) -> list[str]:
    identity = _identity(title).casefold()
    matches = []
    for code, aliases in aliases_by_code.items():
        positions = [
            identity.find(alias.casefold())
            for alias in aliases
            if alias.casefold() in identity
        ]
        if positions:
            matches.append((min(positions), code))
    return [
        code for _position, code in sorted(matches, key=lambda row: row[0])
    ]


def _form(title: str) -> str:
    if ETHEREAL.search(title):
        return "无形"
    if MATERIAL.search(title):
        return "有形"
    return "未写"


def _socket_state(title: str) -> tuple[str, int | None, int | None]:
    normalized = unicodedata.normalize("NFKC", title)
    task_values = _numbers(TASK_SOCKET, normalized)
    without_task = TASK_SOCKET.sub(" ", normalized)
    actual_values = _numbers(ACTUAL_SOCKET, without_task)
    if len(actual_values) > 1:
        return "ambiguous", None, task_values[0] if len(task_values) == 1 else None
    if len(actual_values) == 1:
        value = actual_values[0]
        if value not in {0, 3, 4}:
            return "invalid", value, task_values[0] if len(task_values) == 1 else None
        if value == 0:
            return "empty", 0, task_values[0] if len(task_values) == 1 else None
        return f"natural{value}", value, None
    if len(task_values) == 1:
        value = task_values[0]
        if value not in {3, 4}:
            return "invalid", None, value
        return f"task{value}", 0, value
    if EMPTY_SOCKET.search(normalized):
        return "empty", 0, None
    if re.search(r"已打孔|打了孔|带孔", normalized):
        return "ambiguous", None, None
    return "implicit_empty", 0, None


def _enhanced_defense(title: str) -> int | None:
    values = [
        value
        for value in _numbers(ENHANCED_DEFENSE, title)
        if 1 <= value <= helmet_base_logic.MAX_ENHANCED_DEFENSE
    ]
    return values[0] if len(values) == 1 else None


def _final_defense(title: str) -> tuple[int | None, str]:
    values = _numbers(FINAL_DEFENSE, title)
    if len(values) == 1:
        return values[0], "explicit"
    if len(values) > 1:
        return None, "ambiguous"
    return None, "missing"


def _base_row(code: str) -> dict:
    return GENERAL_BY_CODE.get(code) or ELITE_PALADIN_BY_CODE[code]


def _standardized_common(
    raw: dict,
    *,
    module: str,
    base: dict,
    category: str = "candidate",
    reason: str = "",
    infer_initial_bare_resistance: bool = False,
) -> dict:
    title = raw.get("title") or ""
    socket_state, sockets, task_sockets = _socket_state(title)
    form = _form(title)
    resistance, resistance_source = _all_resistance(
        title,
        infer_initial_bare_value=infer_initial_bare_resistance,
    )
    return {
        "module": module,
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "base": base.get("name") or "",
        "base_code": base.get("code") or "",
        "base_grade": base.get("grade") or "",
        "form": form,
        "effective_form": form if form != "未写" else "有形（未标注无形）",
        "socket_state": socket_state,
        "sockets": sockets,
        "task_sockets": task_sockets,
        "enhanced_defense": _enhanced_defense(title),
        "all_resistance": resistance,
        "all_resistance_source": resistance_source,
        "required_strength": base.get("required_strength"),
        "max_sockets": base.get("max_sockets"),
    }


def standardize_monarch_listing(raw: dict) -> dict:
    title = raw.get("title") or ""
    matches = _match_aliases(title, {"uit": MONARCH_ALIASES})
    category = "candidate"
    reason = ""
    if not matches:
        category = "unrecognised"
        reason = "没有命中统治者大盾或其市场简称"
    elif COMPLETED_RUNEWORD.search(title):
        category = "unrecognised"
        reason = "标题明确描述的是已经完成的符文之语"
    elif BUNDLE.search(title):
        category = "bundle"
        reason = "标题包含赠品、多件或搭售"
    row = _standardized_common(
        raw,
        module="monarch_shield",
        base=MONARCH_BASE if matches else {},
        category=category,
        reason=reason,
    )
    defense, defense_source = _final_defense(title)
    enhanced = _enhanced_defense(title)
    if defense is None and enhanced is not None and matches:
        defense = helmet_base_logic.defense_from_ed(
            MONARCH_BASE,
            enhanced,
            ethereal=row["form"] == "无形",
        )
        defense_source = "derived"
    row.update({
        "defense": defense,
        "defense_source": defense_source,
        "enhanced_defense": enhanced,
    })
    return row


def standardize_paladin_listing(raw: dict) -> dict:
    title = raw.get("title") or ""
    matches = _match_aliases(title, PALADIN_ALIASES)
    category = "candidate"
    reason = ""
    base = ELITE_PALADIN_BY_CODE[matches[0]] if len(matches) == 1 else {}
    if not matches:
        category = "unrecognised"
        identity = _identity(title)
        if any(
            alias.casefold() in identity.casefold()
            for alias in NON_ELITE_PALADIN_ALIASES
        ):
            reason = "普通级或扩展级圣骑士盾，不在精华底材白名单"
        else:
            reason = "没有命中5种精华圣骑士盾底材"
    elif COMPLETED_RUNEWORD.search(title):
        category = "unrecognised"
        reason = "标题明确描述的是已经完成的符文之语"
    elif BUNDLE.search(title):
        category = "bundle"
        reason = "标题包含赠品、多件或搭售"
    elif len(matches) > 1:
        category = "bundle"
        reason = "标题同时售卖多个精华圣骑士盾底材"
    return _standardized_common(
        raw,
        module="paladin_shield",
        base=base,
        category=category,
        reason=reason,
        infer_initial_bare_resistance=category == "candidate",
    )


@dataclass(frozen=True)
class MonarchShieldQuerySettings:
    source: str = "live"
    form: str = "不限"
    sockets: tuple[int, ...] = (0, 3, 4)
    defense: tuple[int, int] | None = None
    enhanced_defense: tuple[int, int] | None = None
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None
    enhanced_durability: tuple[int, int] | None = None
    socket_unrestricted: bool | None = None


@dataclass(frozen=True)
class PaladinShieldQuerySettings:
    source: str = "live"
    form: str = "不限"
    sockets: tuple[int, ...] = (0, 3, 4)
    resistance: tuple[int, int] | None = None
    enhanced_defense: tuple[int, int] | None = None
    base_code: str = ""
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None
    defense: tuple[int, int] | None = None
    enhanced_durability: tuple[int, int] | None = None
    socket_unrestricted: bool | None = None


def _empty_groups() -> dict[str, list[dict]]:
    return {
        "matched": [],
        "outside": [],
        "unknown": [],
        "unrecognised": [],
        "blind": [],
        "bundle": [],
        "over": [],
    }


def _finish_result(
    name: str,
    route: str,
    pool_size: int,
    groups: dict[str, list[dict]],
) -> dict:
    for rows in groups.values():
        rows.sort(key=lambda row: float(row.get("price") or 0))
    return {
        "name": name,
        "route": route,
        "pool_size": pool_size,
        "groups": groups,
        "fetch_errors": [],
        "verification_required": False,
        "standardization": {
            "structured": sum(
                bool(row.get("base"))
                for rows in groups.values()
                for row in rows
            ),
            "counts": {"conflict": 0},
        },
    }


def monarch_defense_bounds(form: str = "不限") -> tuple[int, int]:
    if form not in {"不限", "有形", "无形"}:
        raise ValueError("形态必须选择不限、有形或无形。")
    minimums = []
    maximums = []
    if form in {"不限", "有形"}:
        minimums.append(MONARCH_BASE["defense_min"])
        maximums.append((MONARCH_BASE["defense_max"] + 1) * 115 // 100)
    if form in {"不限", "无形"}:
        minimums.append(MONARCH_BASE["defense_min"] * 3 // 2)
        maximums.append(
            ((MONARCH_BASE["defense_max"] + 1) * 3 // 2) * 115 // 100
        )
    return min(minimums), max(maximums)


def _validate_common(
    form: str,
    sockets: tuple[int, ...],
) -> None:
    if form not in {"不限", "有形", "无形"}:
        raise ValueError("形态必须选择不限、有形或无形。")
    if not sockets:
        raise ValueError("至少选择一种孔数。")
    if any(value not in {0, 3, 4} for value in sockets):
        raise ValueError("盾牌只筛选0、3或4孔。")


def evaluate_monarch_rows(
    raw_rows: list[dict],
    settings: MonarchShieldQuerySettings,
) -> dict:
    import item_capabilities as capabilities
    capability_family_codes = list([MONARCH_BASE["code"]])
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'white', 'offhand')
    _validate_common(settings.form, settings.sockets)
    if settings.defense:
        if settings.defense[0] > settings.defense[1]:
            raise ValueError("防御范围的低值不能大于高值。")
        minimum, maximum = monarch_defense_bounds(settings.form)
        if settings.defense[0] < minimum or settings.defense[1] > maximum:
            raise ValueError(
                f"防御范围超出可能值：允许 {minimum}–{maximum}。"
            )
    if settings.enhanced_defense:
        low, high = settings.enhanced_defense
        if low > high or low < 0 or high > 15:
            raise ValueError("底材 ED 范围必须在0–15之间且低值不大于高值。")

    groups = _empty_groups()
    considered = []
    for raw in raw_rows:
        row = standardize_monarch_listing(raw)
        socket_info.enrich(row,raw,'category')
        capabilities.flag_impossible_row(row, 'category', capability_family_codes, 'white', 'offhand')
        if not _match_aliases(
            row["title"],
            {"uit": MONARCH_ALIASES},
        ):
            continue
        considered.append(row)
        if row["category"] != "candidate":
            row["group"] = row["category"]
            groups[row["category"]].append(row)
            continue
        if settings.form != "不限" and row["form"] == "无形" and settings.form == "有形":
            row["group"] = "outside"
            row["reason"] = "明确为无形，不符合有形查询"
            groups["outside"].append(row)
            continue
        if settings.form == "无形" and row["form"] == "未写":
            row["group"] = "unknown"
            row["reason"] = "没有明确写无形"
            groups["unknown"].append(row)
            continue
        if settings.socket_unrestricted is False and row.get('socket_evidence') in {'unknown','drilled_unknown'}:
            row['group']='unknown';row['reason']='孔数未注明，实际孔数待核';groups['unknown'].append(row);continue
        if row["socket_state"] in {"invalid", "ambiguous"}:
            row["group"] = "outside"
            row["reason"] = "当前孔数不是可筛选的0、3或4孔"
            groups["outside"].append(row)
            continue
        socket_group=socket_info.group_count(row,settings,(0 if row['socket_state'] in {'empty', 'implicit_empty', 'task4'} else row['sockets']))
        if socket_group not in settings.sockets and not socket_info.passes_unknown(row,settings):
            row["group"] = "outside"
            row["reason"] = f"当前孔状态不在筛选范围：{socket_group}孔"
            groups["outside"].append(row)
            continue
        if (
            settings.enhanced_defense
            and settings.enhanced_defense != (0, 15)
        ):
            if row["enhanced_defense"] is None:
                row["group"] = "unknown"
                row["reason"] = "没有写出底材 ED"
                groups["unknown"].append(row)
                continue
            low, high = settings.enhanced_defense
            if not low <= row["enhanced_defense"] <= high:
                row["group"] = "outside"
                row["reason"] = (
                    f"底材 ED {row['enhanced_defense']}% "
                    f"不在 {low}–{high}%"
                )
                groups["outside"].append(row)
                continue
        if settings.defense:
            if row["defense"] is None:
                row["group"] = "unknown"
                row["reason"] = (
                    "标题包含多个不一致的防御值"
                    if row["defense_source"] == "ambiguous"
                    else "没有解析出唯一的防御值"
                )
                groups["unknown"].append(row)
                continue
            low, high = settings.defense
            if not low <= row["defense"] <= high:
                row["group"] = "outside"
                row["reason"] = f"防御 {row['defense']} 不在 {low}–{high}"
                groups["outside"].append(row)
                continue
        row["group"] = "matched"
        groups["matched"].append(row)
    import white_armor_attributes as armor_attrs
    armor_attrs.apply(groups, settings, ('enhanced_durability',), [MONARCH_BASE], derive=False)
    return _finish_result(
        "统治者大盾 · 通用精华盾",
        "DD373 白色底材 · 副手",
        len(considered),
        groups,
    )


def evaluate_paladin_rows(
    raw_rows: list[dict],
    settings: PaladinShieldQuerySettings,
) -> dict:
    import item_capabilities as capabilities
    capability_family_codes = list(ELITE_PALADIN_BY_CODE)
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'white', 'offhand')
    _validate_common(settings.form, settings.sockets)
    if settings.base_code and settings.base_code not in ELITE_PALADIN_BY_CODE:
        raise ValueError("未知精华圣骑士盾底材。")
    if settings.resistance:
        if settings.resistance[0] > settings.resistance[1]:
            raise ValueError("全抗范围的低值不能大于高值。")
        if settings.resistance[0] < 0 or settings.resistance[1] > 45:
            raise ValueError("圣骑士盾全抗范围应在0–45之间。")
    if settings.enhanced_defense:
        low, high = settings.enhanced_defense
        if low > high or low < 0 or high > 15:
            raise ValueError("底材 ED 范围必须在0–15之间且低值不大于高值。")

    selected_rows = []
    for raw in raw_rows:
        row = standardize_paladin_listing(raw)
        socket_info.enrich(row,raw,'category')
        capabilities.flag_impossible_row(row, 'category', capability_family_codes, 'white', 'offhand')
        if not _match_aliases(row["title"], PALADIN_ALIASES):
            continue
        if settings.base_code and row["base_code"] != settings.base_code:
            if row["category"] == "candidate":
                row["category"] = "outside"
                row["reason"] = "不是当前指定的圣骑士盾底材"
            continue
        selected_rows.append(row)

    groups = _empty_groups()
    for row in selected_rows:
        if row["category"] != "candidate":
            row["group"] = row["category"]
            groups[row["category"]].append(row)
            continue
        if settings.form == "有形" and row["form"] == "无形":
            row["group"] = "outside"
            row["reason"] = "明确为无形，不符合有形查询"
            groups["outside"].append(row)
            continue
        if settings.form == "无形" and row["form"] == "未写":
            row["group"] = "unknown"
            row["reason"] = "没有明确写无形"
            groups["unknown"].append(row)
            continue
        if settings.socket_unrestricted is False and row.get('socket_evidence') in {'unknown','drilled_unknown'}:
            row['group']='unknown';row['reason']='孔数未注明，实际孔数待核';groups['unknown'].append(row);continue
        if row["socket_state"] in {"invalid", "ambiguous"}:
            row["group"] = "outside"
            row["reason"] = "当前孔数不是可筛选的0、3或4孔"
            groups["outside"].append(row)
            continue
        socket_group=socket_info.group_count(row,settings,(0 if row['socket_state'] in {'empty', 'implicit_empty', 'task4'} else row['sockets']))
        if socket_group not in settings.sockets and not socket_info.passes_unknown(row,settings):
            row["group"] = "outside"
            row["reason"] = f"当前孔状态不在筛选范围：{socket_group}孔"
            groups["outside"].append(row)
            continue
        if (
            settings.enhanced_defense
            and settings.enhanced_defense != (0, 15)
        ):
            if row["enhanced_defense"] is None:
                row["group"] = "unknown"
                row["reason"] = "没有写出底材 ED"
                groups["unknown"].append(row)
                continue
            low, high = settings.enhanced_defense
            if not low <= row["enhanced_defense"] <= high:
                row["group"] = "outside"
                row["reason"] = (
                    f"底材 ED {row['enhanced_defense']}% "
                    f"不在 {low}–{high}%"
                )
                groups["outside"].append(row)
                continue
        if settings.resistance:
            if row["all_resistance"] is None:
                row["group"] = "unknown"
                row["reason"] = {
                    "ambiguous": "标题包含多个不一致的全抗值",
                    "mention_without_value": "提到全抗但没有写出数值",
                }.get(
                    row["all_resistance_source"],
                    "没有解析出全抗数值",
                )
                groups["unknown"].append(row)
                continue
            low, high = settings.resistance
            if not low <= row["all_resistance"] <= high:
                row["group"] = "outside"
                row["reason"] = (
                    f"全抗 {row['all_resistance']} 不在 {low}–{high}"
                )
                groups["outside"].append(row)
                continue
        row["group"] = "matched"
        groups["matched"].append(row)
    import white_armor_attributes as armor_attrs
    armor_attrs.apply(groups, settings, ('defense', 'enhanced_durability'), list(ELITE_PALADIN_BY_CODE.values()), derive=True)
    return _finish_result(
        "圣骑士盾 · 精华",
        "DD373 白色底材 · 副手",
        len(selected_rows),
        groups,
    )


def _cookie_opener(cookie_header: str):
    def opener(request, timeout):
        if cookie_header:
            request.add_unredirected_header("Cookie", cookie_header)
        return urllib.request.urlopen(request, timeout=timeout)
    return opener


def _fetch_shield_category(
    settings,
    progress: Callable[[str], None] | None,
    cancelled: Callable[[], bool] | None,
) -> tuple[list[dict], list[str], bool, str]:
    realm = core.realm_for(settings.season, settings.version, settings.mode)
    channel = core.Dd373Channel(core.Fetcher(
        min_interval=0.8,
        timeout=30,
        ttl=300,
        cache_dir=core.LOCAL_CACHE,
        opener=_cookie_opener(settings.cookie_header),
    ))
    attach_property = dd373_white_filters.filter_property(
        channel,
        type_id=WHITE_TYPE_ID,
        sub_type_id=SHIELD_SUB_TYPE_ID,
        realm=realm,
        form=settings.form,
        sockets=settings.sockets,
    )
    rows: dict[str, dict] = {}
    errors: list[str] = []
    page = 1
    while settings.max_pages is None or page <= settings.max_pages:
        if cancelled and cancelled():
            return list(rows.values()), errors, False, ""
        if progress:
            progress(f"抓取白色副手盾牌第 {page} 页…")
        try:
            result = channel.query(Query(
                kind="category",
                type_id=WHITE_TYPE_ID,
                sub_type_id=SHIELD_SUB_TYPE_ID,
                realm=realm,
                keyword=None,
                attach_property=attach_property or None,
                page=page,
            ))
        except Exception as exc:  # noqa: BLE001 - surfaced to the UI
            errors.append(f"白色副手盾牌第 {page} 页：{exc}")
            break
        if result.warning == core.WARNING_RATE_LIMITED:
            errors.append("DD373 返回了人机验证/WAF 页面")
            return list(rows.values()), errors, True, result.request_url
        if result.warning == core.WARNING_PARSE_BROKEN:
            errors.append("DD373 白色副手盾牌页面结构无法识别")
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


def _sample_rows() -> list[dict]:
    payload = json.loads(
        (
            ROOT / "runtime" / "base-research"
            / "offhand-shield-market.json"
        ).read_text(encoding="utf-8")
    )
    return payload.get("listings") or []


def fetch_monarch_pool(
    settings: MonarchShieldQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        return _sample_rows(), [], False, ""
    return _fetch_shield_category(settings, progress, cancelled)


def fetch_paladin_pool(
    settings: PaladinShieldQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        return _sample_rows(), [], False, ""
    return _fetch_shield_category(settings, progress, cancelled)


def run_monarch_query(
    settings: MonarchShieldQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    evaluate_monarch_rows([], settings)
    raw, errors, verification, verification_url = fetch_monarch_pool(
        settings,
        progress,
        cancelled,
    )
    result = evaluate_monarch_rows(raw, settings)
    result["fetch_errors"] = errors
    result["verification_required"] = verification
    result["verification_url"] = verification_url
    return result


def run_paladin_query(
    settings: PaladinShieldQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    evaluate_paladin_rows([], settings)
    raw, errors, verification, verification_url = fetch_paladin_pool(
        settings,
        progress,
        cancelled,
    )
    result = evaluate_paladin_rows(raw, settings)
    result["fetch_errors"] = errors
    result["verification_required"] = verification
    result["verification_url"] = verification_url
    return result
