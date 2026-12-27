"""Skill query for the six maximum-three-socket Warlock daggers."""
from __future__ import annotations
import socket_evidence as socket_info
import white_search_plan as search_plan
import white_specific_skills as specific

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
USEFUL_CODES = ("7bl", "7kr", "9kr", "9bl", "kri", "bld")
ALL_DAGGERS = {
    base["code"]: base
    for base in white_weapon_bases.ALL_BY_KIND["匕首"]
}
BASES = tuple(ALL_DAGGERS[code] for code in USEFUL_CODES)
BASE_BY_CODE = {base["code"]: base for base in BASES}
EXCLUDED_CODES = tuple(
    code for code in ALL_DAGGERS if code not in BASE_BY_CODE
)

WARLOCK_ALIASES = class_offhand_query.FAMILIES["warlock_book"]["aliases"]
ALIAS_PATTERN = "|".join(
    re.escape(alias)
    for alias in sorted(WARLOCK_ALIASES, key=len, reverse=True)
)
SEARCH_TERMS = (
    "深渊",
    "匕首",
    "波刃剑",
    "波形刀",
    "短刃",
    "短刀",
    "五指短剑",
    "小剑",
    "虚空底材",
    "虚无底材",
)

SOCKET_NUMBER = r"[0-9一二三四五六七八九两]"
TASK_SOCKET = re.compile(
    rf"(?:任务|铁匠|拉苏克)?\s*(?:打孔|开孔)"
    rf"\s*(?:必出|必|直接|可|能|出)*\s*({SOCKET_NUMBER})\s*"
    rf"(?:孔|空|[sS])|"
    rf"任务(?:必出|必|直接)?\s*({SOCKET_NUMBER})\s*"
    rf"(?:孔|空|[sS])",
    re.I,
)
ACTUAL_SOCKET = re.compile(
    rf"(?:天然|天生|自带|已|当前)?\s*({SOCKET_NUMBER})\s*孔|"
    rf"({SOCKET_NUMBER})\s*S(?![A-Za-z0-9])",
    re.I,
)
EMPTY_SOCKET = re.compile(r"无孔|未打孔|没有孔|0\s*孔|光板|0\s*S")
ETHEREAL = re.compile(r"无形|非有形|ETH(?!\w)", re.I)
MATERIAL = re.compile(r"有型|有形", re.I)
BUNDLE = re.compile(
    r"送|赠|打包|任选|自选|随便挑|买一送一|"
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
    for code, base in ALL_DAGGERS.items():
        for alias in base["aliases"]:
            if code == "dgr" and alias.casefold() in {"匕首", "dagger"}:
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
        if any(start < used_end and end > used_start for used_start, used_end in occupied):
            continue
        selected.append(code)
        occupied.append((start, end))
    return selected


def skill_levels(title: str) -> dict[str,int]:
    return specific.levels('warlock',title)


def _socket_state(title: str, base: dict) -> tuple[str, int | None]:
    task_values = _numbers(TASK_SOCKET, title)
    actual_values = _numbers(ACTUAL_SOCKET, TASK_SOCKET.sub(" ", title))
    if len(actual_values) > 1:
        return "ambiguous", None
    if len(actual_values) == 1:
        value = actual_values[0]
        if value == 0:
            return "empty", 0
        if value > base["base_max_sockets"]:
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
    base = ALL_DAGGERS[matches[0]] if len(matches) == 1 else None
    labels = tuple(raw.get("dd373_labels") or ())
    levels = skill_levels(title)
    category = "candidate"
    reason = ""
    if COMPLETED_RUNEWORD.search(title):
        category = "unrecognised"
        reason = "标题描述的是已经完成的符文之语"
    elif BUNDLE.search(title):
        category = "bundle"
        reason = "标题包含赠品、多件或任选"
    elif len(matches) > 1:
        category = "bundle"
        reason = "标题同时列出多个匕首底材"
    elif base and base["code"] in EXCLUDED_CODES:
        category = "unrecognised"
        reason = "该匕首最大孔数低于3，已淘汰"
    elif labels and "匕首" not in labels and base is None:
        category = "unrecognised"
        reason = "DD373标签确认不是匕首"
    elif base is None and not labels:
        category = "unrecognised"
        reason = "标题没有写具体匕首底材，且缺少DD373标签确认"
    socket_state, sockets = (
        _socket_state(title, base) if base else ("unknown", None)
    )
    if base is None and '匕首' in labels:
        ev=socket_info.parse(title,labels)
        socket_state,sockets=ev['state'],ev['current']
    return {
        "module": "white_dagger",
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "base": base["name"] if base else "未写底材",
        "base_code": base["code"] if base else "",
        'base_evidence':'exact' if base else 'platform_category' if '匕首' in labels else 'unknown',
        'base_note': '' if base else '平台类别已确认，具体底材型号未写；底材白名单/最大孔能力待核' if '匕首' in labels else '具体底材型号未写',
        "base_grade": base["grade"] if base else "",
        "base_max_sockets": base["base_max_sockets"] if base else None,
        "socket_state": socket_state,
        "sockets": sockets,
        "form": "无形" if ETHEREAL.search(title) else "有形" if MATERIAL.search(title) else "未写",
        "skill_levels": levels,
        "dd373_labels": list(labels),
    }


@dataclass(frozen=True)
class DaggerQuerySettings:
    source: str = "live"
    base_code: str = ""
    abyss_level: int = 3
    miasma_chains_level: int = 0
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
    skill_conditions: tuple[tuple[str,int], ...] | None = None
    search_mode: str = 'fast'
    socket_unrestricted: bool | None = None


def evaluate_rows(raw_rows: list[dict], settings: DaggerQuerySettings) -> dict:
    import white_base_attributes as optional_attributes
    optional_attributes.validate(settings,('enhanced_damage', 'attack_rating', 'enhanced_durability'))
    import item_capabilities as capabilities
    capability_family_codes = list(BASE_BY_CODE)
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'white', 'weapon')
    if settings.base_code and settings.base_code not in BASE_BY_CODE:
        raise ValueError("未知的最大3孔匕首。")
    if settings.skill_conditions is not None:
        specific.validate('warlock',settings.skill_conditions)
    else:
        if not 1 <= settings.abyss_level <= 3:
            raise ValueError("深渊技能等级必须在1–3之间。")
        if not 0 <= settings.miasma_chains_level <= 3:
            raise ValueError("瘴气锁链等级必须在0–3之间。")
    if not settings.sockets:
        raise ValueError("至少选择一个孔数。")
    if any(value not in {0, 3} for value in settings.sockets):
        raise ValueError("匕首只支持0孔和3孔。")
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
    for raw in raw_rows:
        row = standardize_listing(raw)
        socket_info.enrich(row,raw,'category')
        socket_info.check_weapon_category(row,raw,'匕首')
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
        if settings.base_code and not row['base_code']:
            row['group']='unknown';row['reason']='没有写具体底材，无法确认指定型号';groups['unknown'].append(row);continue
        if settings.base_code and row["base_code"] != settings.base_code:
            row["group"] = "outside"
            row["reason"] = "不是当前指定的匕首底材"
            groups["outside"].append(row)
            continue
        if settings.skill_conditions is not None:
            group,reason=specific.match(row['skill_levels'],settings.skill_conditions)
            if group!='matched':row['group']=group;row['reason']=reason;groups[group].append(row);continue
        else:
            if row["skill_levels"].get("深渊", 0) < settings.abyss_level:
                row["group"] = "outside"
                row["reason"] = f"深渊等级低于+{settings.abyss_level}"
                groups["outside"].append(row)
                continue
            if (
                settings.miasma_chains_level
                and row["skill_levels"].get("瘴气锁链", 0)
                < settings.miasma_chains_level
            ):
                row["group"] = "outside"
                row["reason"] = (
                    f"瘴气锁链等级低于+{settings.miasma_chains_level}"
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
            row["reason"] = "不符合无形筛选"
            groups["outside"].append(row)
            continue
        if settings.socket_unrestricted is False and row.get('socket_evidence') in {'unknown','drilled_unknown'}:
            row['group']='unknown';row['reason']='孔数未注明，实际孔数待核';groups['unknown'].append(row);continue
        if row["socket_state"] in {"invalid", "ambiguous"}:
            row["group"] = "outside"
            row["reason"] = "匕首只支持0孔和3孔"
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
        row["group"] = "matched"
        group, reason = optional_attributes.classify(row, settings, ('enhanced_damage', 'attack_rating', 'enhanced_durability'))
        if group != 'matched':
            row['group']=group;row['reason']=reason
            groups[group].append(row);continue
        if not row['base_code'] and row.get('base_evidence')=='platform_category' and (row.get('socket_current')==3 or row.get('socket_task')==3):
            row['base_note']='平台类别及3孔能力已确认，具体型号未写'
        groups["matched"].append(row)
    for rows in groups.values():
        rows.sort(key=lambda row: float(row.get("price") or 0))
    return {
        "name": "匕首 · +3深渊技能底材",
        "route": "DD373 白色底材 · 武器 · 匕首",
        "pool_size": len(raw_rows),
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
    settings: DaggerQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        payload = json.loads(
            (
                ROOT / "runtime" / "base-research" / "dagger-market.json"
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
    terms = (
        base_search_terms.terms_for_base(
            BASE_BY_CODE[settings.base_code]
        )
        if settings.base_code
        else base_search_terms.terms_for_bases(BASES)
    )
    attach_property = dd373_white_filters.filter_property(
        channel,
        type_id=WHITE_TYPE_ID,
        sub_type_id=WEAPON_SUB_TYPE_ID,
        realm=realm,
        weapon_kind="匕首",
        form=settings.form,
        sockets=settings.sockets,
    )
    for term in search_plan.terms(settings,terms):
        page = 1
        while settings.max_pages is None or page <= settings.max_pages:
            if cancelled and cancelled():
                break
            if progress:
                progress(f"抓取匕首 · {term} 第 {page} 页…")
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
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{term} 第 {page} 页：{exc}")
                break
            if result.warning == core.WARNING_RATE_LIMITED:
                errors.append("DD373 返回了人机验证/WAF 页面")
                return list(rows.values()), errors, True, result.request_url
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
    settings: DaggerQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    import item_capabilities as capabilities
    capability_family_codes = list(BASE_BY_CODE)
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
