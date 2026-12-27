"""Custom 1-3 skill-condition query for Assassin white claws."""
from __future__ import annotations
import market_skill_aliases as market
import socket_evidence as socket_info
import white_search_plan as search_plan

import affix_rules as rules

import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import class_offhand_query
import base_search_terms
import core
import dd373_white_filters
import white_weapon_bases
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
WHITE_TYPE_ID = "tk989m"
WEAPON_SUB_TYPE_ID = "u0u8cn"

ALL_BASES = {
    base["code"]: base
    for base in white_weapon_bases.ALL_BY_KIND["爪子"]
}
BASE_BY_CODE = {
    code: base
    for code, base in ALL_BASES.items()
    if base["base_max_sockets"] >= 3
}
EXCLUDED_CODES = tuple(
    code for code in ALL_BASES if code not in BASE_BY_CODE
)
BASES = tuple(BASE_BY_CODE.values())
PRIORITY_CODES = ("9tw", "7tw")
PRIORITY_BASES = tuple(BASE_BY_CODE[code] for code in PRIORITY_CODES)
FAST_BASE_CODE = "fast_pair"
OTHER_BASES = tuple(
    base for code, base in BASE_BY_CODE.items()
    if code not in PRIORITY_CODES
)

SELLER_ALIASES = {
    "9tw": ("巨鹰爪", "巨鹰", "巨型刃爪", "大型爪刃"),
    "7tw": ("符文爪", "符纹爪", "符文抓"),
    "9lw": ("大型手抓刀", "巨爪"),
    "7lw": ("猛禽爪", "蛮兽爪"),
    "7ar": ("近身刃",),
    "7qr": ("近身剪",),
    "9qr": ("格斗剪", "格斗剪刃"),
}
GENERIC_BASE_ALIASES = frozenset({
    "爪", "爪子", "拳套", "claws",
})
BASE_ALIASES = {
    code: tuple(dict.fromkeys((
        *base["aliases"],
        *SELLER_ALIASES.get(code, ()),
    )))
    for code, base in ALL_BASES.items()
}

# The canonical names and their order come from D2Core data 3.4.0.
# Seller aliases are deliberately kept next to the canonical skill so the
# same table drives both the dropdown and DD373 title normalization.
ASSASSIN_SKILLS = (
    ("投火弹", ("投火弹", "火焰爆震")),
    ("利爪精通", ("利爪精通", "爪精通")),
    ("心灵重锤", ("心灵重锤", "心灵战锤")),
    ("猛虎攻击", ("猛虎攻击", "虎击")),
    ("龙爪", ("龙爪",)),
    ("雷电网", ("雷电网",)),
    ("刀刃守卫", ("刀刃守卫",)),
    ("速度爆发", ("速度爆发", "爆发", "BOS")),
    ("烈焰拳", ("烈焰拳", "焰拳")),
    ("双龙爪", ("双龙爪",)),
    ("电能守卫", ("电能守卫", "电能")),
    ("伏地火", ("伏地火",)),
    ("武器格挡", ("武器格挡", "格挡", "WB")),
    ("暗影斗篷", ("暗影斗篷", "魔影斗篷", "斗篷")),
    ("眼镜蛇攻击", ("眼镜蛇攻击", "眼镜蛇", "灵蛇击")),
    ("利刃之怒", ("利刃之怒",)),
    ("消隐", ("消隐", "影散", "能量消解", "FADE")),
    ("影身战士", ("影身战士", "暗影战士", "影子战士")),
    ("雷电爪", ("雷电爪", "电爪")),
    ("神龙摆尾", ("神龙摆尾", "龙摆尾", "翔龙脚", "DT")),
    ("雷光守卫", ("雷光守卫", "雷光卫哨", "雷光", "LS")),
    ("狱火尾焰", ("狱火尾焰", "狱火守卫", "地狱卫哨", "狱火")),
    ("心灵爆震", ("心灵爆震", "心灵震爆", "心灵")),
    ("寒冰刃", ("寒冰刃", "寒冰", "冰爪")),
    ("飞龙在天", ("飞龙在天", "飞龙", "DF")),
    ("死亡守卫", ("死亡守卫", "死亡卫哨", "死亡首位")),
    ("刀刃之盾", ("刀刃之盾", "利刃之盾", "利刃护盾", "刃盾", "BS")),
    ("涂毒", ("涂毒", "淬毒")),
    ("影身大师", ("影身大师", "暗影宗师", "影子大师")),
    ("凤凰攻击", ("凤凰攻击", "凤凰击", "凤凰", "凤")),
)
ASSASSIN_SKILLS=market.merge_rows("assassin",ASSASSIN_SKILLS)
SKILL_TREES = (
    ("武学系", (
        "猛虎攻击",
        "龙爪",
        "烈焰拳",
        "双龙爪",
        "眼镜蛇攻击",
        "雷电爪",
        "神龙摆尾",
        "寒冰刃",
        "飞龙在天",
        "凤凰攻击",
    )),
    ("陷阱系", (
        "投火弹",
        "雷电网",
        "刀刃守卫",
        "电能守卫",
        "伏地火",
        "利刃之怒",
        "雷光守卫",
        "狱火尾焰",
        "死亡守卫",
        "刀刃之盾",
    )),
    ("暗影系", (
        "利爪精通",
        "心灵重锤",
        "速度爆发",
        "武器格挡",
        "暗影斗篷",
        "消隐",
        "影身战士",
        "心灵爆震",
        "涂毒",
        "影身大师",
    )),
)
SKILL_ALIASES_BY_NAME = dict(ASSASSIN_SKILLS)
SKILL_NAMES_BY_TREE = dict(SKILL_TREES)
SKILL_NAMES = tuple(
    skill for _tree, skills in SKILL_TREES for skill in skills
)
SKILL_NAME_SET = frozenset(SKILL_NAMES)
if frozenset(
    skill for _tree, skills in SKILL_TREES for skill in skills
) != SKILL_NAME_SET:
    raise RuntimeError("刺客技能树配置与完整技能列表不一致")
SKILL_ALIASES = {
    alias.casefold(): name
    for name, aliases in ASSASSIN_SKILLS
    for alias in aliases
}
SKILL_ALIAS_PATTERN = "|".join(
    re.escape(alias)
    for alias in sorted(SKILL_ALIASES, key=len, reverse=True)
)

SEARCH_TERMS = ("爪子", "拳套", "巨鹰爪", "符文爪")
LIVE_BASE_TERMS = {
    "9tw": ("巨鹰爪", "大型刃爪"),
    "7tw": ("符文爪", "符文刃爪"),
    "7ar": ("手推剑", "近身刃"),
    "7qr": ("剪咬手推剑", "近身剪"),
    "7lw": ("狂野钩爪", "猛禽爪"),
    "9lw": ("大型手爪刀", "大型手抓刀", "巨爪"),
    "9qr": ("剪咬拳刃", "格斗剪"),
}
SOCKET_NUMBER = r"[0-9一二三四五六七八九两]"
LEVEL_NUMBER = r"[0-3一二三]"
TASK_SOCKET = re.compile(
    rf"(?:任务|铁匠|拉苏克)?\s*(?:打孔|开孔)"
    rf"\s*(?:必出|必|直接|可|能|出)*\s*({SOCKET_NUMBER})\s*"
    rf"(?:孔|空|[sS])|"
    rf"任务(?:必出|必|直接)?\s*({SOCKET_NUMBER})\s*"
    rf"(?:孔|空|[sS])",
    re.I,
)
ACTUAL_SOCKET = re.compile(
    rf"(?:天然|天生|自带|已|当前)?\s*({SOCKET_NUMBER})\s*"
    rf"(?:镶)?孔|"
    rf"({SOCKET_NUMBER})\s*S(?![A-Za-z0-9])",
    re.I,
)
EMPTY_SOCKET = re.compile(r"无孔|未打孔|没有孔|0\s*孔|光板|0\s*S")
ETHEREAL = re.compile(r"无形|非有形|ETH(?!\w)", re.I)
MATERIAL = re.compile(r"有型|有形", re.I)
BUNDLE = re.compile(
    r"送|赠|打包|任选|自选|随便挑|买一送一|一对|对爪|"
    r"拍\s*1\s*发\s*[2-9]|拍\s*[2-9]"
)
COMPLETED_RUNEWORD = re.compile(
    r"(?<!不要)(?<!不是)(?<!非)(?:成品|已完成|已经做好|做好的)"
)
ASSOCIATION_SPLIT = re.compile(
    r"关联|可换|也可|或者|比|类似|类同|参考"
)


def _number(value: str) -> int:
    if value.isdigit():
        return int(value)
    if value == "两":
        return 2
    return "一二三四五六七八九".index(value) + 1


def _numbers(pattern: re.Pattern[str], title: str) -> list[int]:
    result = []
    for match in pattern.finditer(title):
        value = next((part for part in match.groups() if part), None)
        if value is not None:
            result.append(_number(value))
    return sorted(set(result))


def _matched_bases(title: str) -> list[str]:
    identity = ASSOCIATION_SPLIT.split(title, maxsplit=1)[0].casefold()
    candidates = []
    for code, aliases in BASE_ALIASES.items():
        for alias in aliases:
            if alias.casefold() in GENERIC_BASE_ALIASES:
                continue
            start = identity.find(alias.casefold())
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


def skill_levels(title: str) -> dict[str,int]:
    return market.levels(SKILL_ALIASES_BY_NAME,ASSOCIATION_SPLIT.split(title,maxsplit=1)[0])


def _socket_state(title: str, base: dict) -> tuple[str, int | None]:
    task_values = _numbers(TASK_SOCKET, title)
    actual_values = _numbers(ACTUAL_SOCKET, TASK_SOCKET.sub(" ", title))
    if len(actual_values) > 1:
        return "ambiguous", None
    if len(actual_values) == 1:
        value = actual_values[0]
        if value == 0:
            return "empty", 0
        if value > base["max_sockets"]:
            return "invalid", value
        return f"natural{value}", value
    if task_values:
        values = sorted(set(task_values))
        if len(values) != 1:
            return "ambiguous", None
        return f"task{values[0]}", 0
    if EMPTY_SOCKET.search(title):
        return "empty", 0
    return "unknown", None


def standardize_listing(raw: dict) -> dict:
    title = raw.get("title") or ""
    matches = _matched_bases(title)
    base = ALL_BASES[matches[0]] if len(matches) == 1 else None
    labels = tuple(raw.get("dd373_labels") or ())
    levels = skill_levels(title)
    category = "candidate"
    reason = ""
    if COMPLETED_RUNEWORD.search(title):
        category = "unrecognised"
        reason = "标题描述的是已经完成的符文之语"
    elif BUNDLE.search(title):
        category = "bundle"
        reason = "标题包含赠品、多件、一对或任选"
    elif len(matches) > 1:
        category = "bundle"
        reason = "标题同时列出多个爪子底材"
    elif base and base["code"] in EXCLUDED_CODES:
        category = "unrecognised"
        reason = "该爪子底材最大2孔，已淘汰"
    elif base and rules.item_type(base) == "h2h" and levels:
        category = "unrecognised"
        reason = "该底材不能自带单项技能"
    elif labels and "爪子" not in labels and base is None:
        category = "unrecognised"
        reason = "DD373标签确认不是爪子"
    elif base is None and not labels:
        category = "unrecognised"
        reason = "标题没有写具体爪子底材，且缺少DD373标签确认"
    socket_state, sockets = (
        _socket_state(title, base) if base else ("unknown", None)
    )
    if base is None and '爪子' in labels:
        ev=socket_info.parse(title,labels)
        socket_state,sockets=ev['state'],ev['current']
    return {
        "module": "white_claw",
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "base": base["name"] if base else "未写底材",
        "base_code": base["code"] if base else "",
        'base_evidence':'exact' if base else 'platform_category' if '爪子' in labels else 'unknown',
        'base_note': '' if base else '平台类别已确认，具体底材型号未写；底材白名单/最大孔能力待核' if '爪子' in labels else '具体底材型号未写',
        "base_grade": base["grade"] if base else "",
        "base_priority": (
            base["code"] in PRIORITY_CODES if base else False
        ),
        "socket_state": socket_state,
        "sockets": sockets,
        "form": (
            "无形"
            if ETHEREAL.search(title)
            else "有形"
            if MATERIAL.search(title)
            else "未写"
        ),
        "skill_levels": levels,
        "dd373_labels": list(labels),
    }


@dataclass(frozen=True)
class ClawQuerySettings:
    source: str = "live"
    base_code: str = ""
    skill_conditions: tuple[tuple[str, int], ...] = (
        ("凤凰攻击", 3),
    )
    sockets: tuple[int, ...] = (0, 3)
    form: str = "不限"
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None
    enhanced_damage: tuple[int,int] | None = None
    attack_rating: tuple[int,int] | None = None
    enhanced_durability: tuple[int,int] | None = None
    search_mode: str = 'fast'
    socket_unrestricted: bool | None = None


def _validate_conditions(
    conditions: tuple[tuple[str, int], ...],
) -> tuple[tuple[str, int], ...]:
    if not 1 <= len(conditions) <= 3:
        raise ValueError("爪类技能条件必须选择1–3条。")
    names = [name for name, _level in conditions]
    if len(set(names)) != len(names):
        raise ValueError("同一技能不能重复添加。")
    for name, level in conditions:
        if name not in SKILL_NAME_SET:
            raise ValueError(f"未知刺客技能：{name}")
        if not 1 <= level <= 3:
            raise ValueError("技能等级必须在1–3之间。")
    return conditions


def is_low_claw(base_code: str) -> bool:
    return base_code in BASE_BY_CODE and rules.item_type(ALL_BASES.get(base_code, {})) == 'h2h'


def evaluate_rows(raw_rows: list[dict], settings: ClawQuerySettings) -> dict:
    import white_base_attributes as optional_attributes
    optional_attributes.validate(settings,('enhanced_damage', 'attack_rating', 'enhanced_durability'))
    import item_capabilities as capabilities
    capability_family_codes = list(PRIORITY_CODES if settings.base_code == FAST_BASE_CODE else BASE_BY_CODE)
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'white', 'weapon')
    if is_low_claw(settings.base_code):
        if settings.skill_conditions:
            raise ValueError('该爪子底材不能自带单项技能。')
        conditions = ()
    else:
        conditions = _validate_conditions(settings.skill_conditions)
    selected_base_codes = (
        PRIORITY_CODES
        if settings.base_code == FAST_BASE_CODE
        else (settings.base_code,)
        if settings.base_code
        else ()
    )
    if (
        settings.base_code
        and settings.base_code != FAST_BASE_CODE
        and settings.base_code not in BASE_BY_CODE
    ):
        raise ValueError("未知的爪子底材。")
    if not settings.sockets:
        raise ValueError("至少选择一个孔数。")
    if any(value not in {0, 3} for value in settings.sockets):
        raise ValueError("爪子只支持0孔和3孔。")
    if settings.form not in {"不限", "有形", "无形"}:
        raise ValueError("未知形态。")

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
    all_search_aliases = tuple(
        alias
        for aliases in BASE_ALIASES.values()
        for alias in aliases
        if alias.casefold() not in GENERIC_BASE_ALIASES
    )
    for raw in raw_rows:
        title_casefold = (raw.get("title") or "").casefold()
        labels = tuple(raw.get("dd373_labels") or ())
        if (
            "爪子" not in labels
            and not any(
                alias.casefold() in title_casefold
                for alias in all_search_aliases
            )
            and "爪子" not in title_casefold
            and "拳套" not in title_casefold
        ):
            if not (search_plan.skill_terms(settings) and set(skill_levels(raw.get('title',''))) & set(search_plan._selected(settings))):
                continue
        considered += 1
        row = standardize_listing(raw)
        socket_info.enrich(row,raw,'category')
        socket_info.check_weapon_category(row,raw,'爪子')
        if (row.get('category')=='unrecognised' and not row.get('base_code') and not raw.get('dd373_labels')
                and ("缺少DD373标签确认" in row.get('reason','') or "没有命中3种最大3孔权杖" in row.get('reason',''))
                and search_plan.skill_terms(settings) and set(row.get('skill_levels',{})) & set(search_plan._selected(settings))):
            row['category']='unknown';row['reason']='目标技能已识别，但没有平台类别标签或具体底材，商品身份待核'

        optional_attributes.populate(row,('enhanced_damage', 'attack_rating', 'enhanced_durability'))
        capabilities.flag_impossible_row(row, 'category', capability_family_codes, 'white', 'weapon')
        if row["category"] != "candidate":
            row["group"] = row["category"]
            groups[row["category"]].append(row)
            continue
        if selected_base_codes and not row["base_code"]:
            row["group"] = "unknown"
            row["reason"] = "没有写具体底材，无法确认指定底材"
            groups["unknown"].append(row)
            continue
        if selected_base_codes and row["base_code"] not in selected_base_codes:
            row["group"] = "outside"
            row["reason"] = (
                "不是巨鹰爪或符文爪"
                if settings.base_code == FAST_BASE_CODE
                else "不是当前指定的爪子底材"
            )
            groups["outside"].append(row)
            continue
        if settings.form == "有形" and row["form"] == "无形":
            row["group"] = "outside"
            row["reason"] = "不符合有形筛选"
            groups["outside"].append(row)
            continue
        if settings.form == "无形" and row["form"] != "无形":
            row["group"] = "outside"
            row["reason"] = "没有明确写无形，不符合无形筛选"
            groups["outside"].append(row)
            continue
        if settings.socket_unrestricted is False and row.get('socket_evidence') in {'unknown','drilled_unknown'}:
            row['group']='unknown';row['reason']='孔数未注明，实际孔数待核';groups['unknown'].append(row);continue
        if row["socket_state"] in {"invalid", "ambiguous"}:
            row["group"] = "outside"
            row["reason"] = "爪子只支持0孔和3孔"
            groups["outside"].append(row)
            continue
        if row["socket_state"] == "unknown" and not socket_info.passes_unknown(row,settings):
            row["group"] = "unknown"
            row["reason"] = "没有写当前孔数"
            groups["unknown"].append(row)
            continue
        socket_group=socket_info.group_count(row,settings,(0 if row['socket_state'] == 'empty' or row['socket_state'].startswith('task') else row['sockets']))
        row["socket_group"] = socket_group
        if socket_group not in settings.sockets and not socket_info.passes_unknown(row,settings):
            row["group"] = "outside"
            row["reason"] = f"当前孔数 {socket_group} 不在选择范围"
            groups["outside"].append(row)
            continue

        missing = [
            name
            for name, _level in conditions
            if name not in row["skill_levels"]
        ]
        if missing:
            row["group"] = "unknown"
            row["reason"] = "未写技能：" + "、".join(missing)
            groups["unknown"].append(row)
            continue
        too_low = [
            (name, level, row["skill_levels"][name])
            for name, level in conditions
            if row["skill_levels"][name] < level
        ]
        if too_low:
            row["group"] = "outside"
            row["reason"] = "；".join(
                f"{name}等级低于+{required}"
                for name, required, _actual in too_low
            )
            groups["outside"].append(row)
            continue
        row["skill_conditions"] = [
            {"name": name, "minimum": level}
            for name, level in conditions
        ]
        row["group"] = "matched"
        group, reason = optional_attributes.classify(row, settings, ('enhanced_damage', 'attack_rating', 'enhanced_durability'))
        if group != 'matched':
            row['group']=group;row['reason']=reason
            groups[group].append(row);continue
        if not row['base_code'] and row.get('base_evidence')=='platform_category' and (row.get('socket_current')==3 or row.get('socket_task')==3):
            row['base_note']='平台类别及3孔能力已确认，具体型号未写'
        groups["matched"].append(row)

    for rows in groups.values():
        rows.sort(key=lambda row: (
            0 if row.get("base_priority") else 1,
            float(row.get("price") or 0),
        ))
    return {
        "name": "爪子 · 自定义技能词条底材",
        "route": "DD373 白色底材 · 武器 · 爪子",
        "pool_size": considered,
        "groups": groups,
        "fetch_errors": [],
        "verification_required": False,
        "standardization": {
            "structured": sum(
                bool(row.get("skill_levels"))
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
    settings: ClawQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        payload = json.loads(
            (
                ROOT / "runtime" / "base-research"
                / "claw-market-nonseason.json"
            ).read_text(encoding="utf-8")
        )
        return payload.get("listings") or [], [], False, ""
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
    if settings.base_code == FAST_BASE_CODE:
        terms = base_search_terms.terms_for_bases(
            (BASE_BY_CODE[code] for code in PRIORITY_CODES),
            LIVE_BASE_TERMS,
        )
    elif settings.base_code:
        terms = base_search_terms.terms_for_base(
            BASE_BY_CODE[settings.base_code],
            *LIVE_BASE_TERMS.get(settings.base_code, ()),
        )
    else:
        terms = base_search_terms.terms_for_bases(
            BASES,
            LIVE_BASE_TERMS,
        )
    attach_property = dd373_white_filters.filter_property(
        channel,
        type_id=WHITE_TYPE_ID,
        sub_type_id=WEAPON_SUB_TYPE_ID,
        realm=realm,
        weapon_kind="爪子",
        form=settings.form,
        sockets=settings.sockets,
    )
    for term in search_plan.terms(settings,terms):
        page = 1
        while settings.max_pages is None or page <= settings.max_pages:
            if cancelled and cancelled():
                break
            if progress:
                progress(f"抓取爪子 · {term} 第 {page} 页…")
            try:
                result = channel.query(Query(
                    kind="keyword",
                    type_id=WHITE_TYPE_ID,
                    sub_type_id=WEAPON_SUB_TYPE_ID,
                    realm=realm,
                    keyword=term,
                    attach_property=attach_property or None,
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
    settings: ClawQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    import item_capabilities as capabilities
    capability_family_codes = list(PRIORITY_CODES if settings.base_code == FAST_BASE_CODE else BASE_BY_CODE)
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'white', 'weapon')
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
    if settings.source != 'sample':result['search_plan']=search_plan.describe(settings)
    result['cancelled']=bool(cancelled and cancelled())
    return result
