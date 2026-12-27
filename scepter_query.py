"""Simplified Paladin-scepter query for Hammer and Fist bases."""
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
USEFUL_CODES = ("wsp", "9ws", "7ws")
ALL_SCEPTERS = {
    base["code"]: base
    for base in white_weapon_bases.ALL_BY_KIND["权杖"]
}
BASES = tuple(ALL_SCEPTERS[code] for code in USEFUL_CODES)
BASE_BY_CODE = {base["code"]: base for base in BASES}
EXCLUDED_CODES = tuple(
    code for code in ALL_SCEPTERS if code not in BASE_BY_CODE
)

SKILL_ALIASES = {
    "祝福之锤": ("祝福之锤", "祝福锤"),
    "专注": ("专注", "专注光环"),
    "天堂之拳": ("天堂之拳", "天堂之泉", "天拳"),
    "圣光弹": ("圣光弹", "圣光球"),
}
ALIAS_TO_SKILL = {
    alias.casefold(): name
    for name, aliases in SKILL_ALIASES.items()
    for alias in aliases
}
SKILL_PATTERN = "|".join(
    re.escape(alias)
    for alias in sorted(ALIAS_TO_SKILL, key=len, reverse=True)
)
SEARCH_TERMS = (
    "祝福之锤",
    "专注",
    "天堂之拳",
    "圣光弹",
    "战争权杖",
    "神圣权杖",
    "使者杖",
    "神使权杖",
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
    for code, base in ALL_SCEPTERS.items():
        for alias in base['aliases']:
            if code=='scp' and alias.casefold() in {'权杖','權杖','scepter','sceptre'}:
                continue  # class noun is not evidence of scp subtype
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
    return specific.levels('paladin',title)


def _socket_state(title: str) -> tuple[str, int | None]:
    task_values = _numbers(TASK_SOCKET, title)
    actual_values = _numbers(ACTUAL_SOCKET, TASK_SOCKET.sub(" ", title))
    if len(actual_values) > 1:
        return "ambiguous", None
    if len(actual_values) == 1:
        value = actual_values[0]
        if value == 0:
            return "empty", 0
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
    base = ALL_SCEPTERS[matches[0]] if len(matches) == 1 else None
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
        reason = "标题同时列出多个权杖底材"
    elif base and base["code"] in EXCLUDED_CODES:
        category = "unrecognised"
        reason = "该权杖最大孔数不超过3，已淘汰"
    elif labels and "权杖" not in labels and base is None:
        category = "unrecognised"
        reason = "DD373标签确认不是权杖"
    elif base is None and not labels:
        category = "unrecognised"
        reason = "标题没有写具体权杖底材，且缺少DD373标签确认"
    socket_state, sockets = _socket_state(title)
    form = (
        "无形" if ETHEREAL.search(title)
        else "有形" if MATERIAL.search(title)
        else "未写"
    )
    return {
        "module": "white_scepter",
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "base": base["name"] if base else "未写底材",
        "base_code": base["code"] if base else "",
        'base_evidence':'exact' if base else 'platform_category' if '权杖' in labels else 'unknown',
        'base_note': '' if base else '平台类别已确认，具体底材型号未写；底材白名单/最大孔能力待核' if '权杖' in labels else '具体底材型号未写',
        "base_grade": base["grade"] if base else "",
        "base_max_sockets": base["base_max_sockets"] if base else None,
        "form": form,
        "socket_state": socket_state,
        "sockets": sockets,
        "skill_levels": levels,
        "dd373_labels": list(labels),
    }


@dataclass(frozen=True)
class ScepterQuerySettings:
    source: str = "live"
    base_code: str = ""
    route: str = "祝福之锤"
    blessing_hammer: int = 3
    focus: int = 0
    fist_of_heavens: int = 3
    holy_bolt: int = 0
    sockets: tuple[int, ...] = (0, 4)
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


def evaluate_rows(
    raw_rows: list[dict],
    settings: ScepterQuerySettings,
) -> dict:
    import white_base_attributes as optional_attributes
    optional_attributes.validate(settings,('enhanced_damage', 'attack_rating', 'enhanced_durability'))
    import item_capabilities as capabilities
    capability_family_codes = list(BASE_BY_CODE)
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'white', 'weapon')
    if settings.skill_conditions is None and settings.route not in {"祝福之锤", "天堂之拳"}:
        raise ValueError("未知的权杖路线。")
    if settings.base_code and settings.base_code not in BASE_BY_CODE:
        raise ValueError("未知的最大5孔权杖底材。")
    if settings.skill_conditions is not None:
        specific.validate('paladin',settings.skill_conditions)
    else:
        for label, value in (
            ("祝福之锤", settings.blessing_hammer),
            ("专注", settings.focus),
            ("天堂之拳", settings.fist_of_heavens),
            ("圣光弹", settings.holy_bolt),
        ):
            if not 0 <= value <= 3:
                raise ValueError(f"{label}技能等级必须在0–3之间。")
        if settings.route == "祝福之锤" and settings.blessing_hammer == 0:
            raise ValueError("祝福之锤路线要求祝福之锤至少1级。")
        if settings.route == "天堂之拳" and settings.fist_of_heavens == 0:
            raise ValueError("天堂之拳路线要求天堂之拳至少1级。")
    allowed_sockets = (
        {0, 4} if settings.skill_conditions is None and settings.route == "祝福之锤" else {0, 4, 5}
    )
    if not settings.sockets:
        raise ValueError("至少选择一个孔数。")
    if any(value not in allowed_sockets for value in settings.sockets):
        raise ValueError("当前路线的孔数选择无效。")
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
        socket_info.check_weapon_category(row,raw,'权杖')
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
            row["reason"] = "不是当前指定的权杖底材"
            groups["outside"].append(row)
            continue
        if settings.skill_conditions is not None:
            group,reason=specific.match(row['skill_levels'],settings.skill_conditions)
            if group!='matched':row['group']=group;row['reason']=reason;groups[group].append(row);continue
        else:
            levels = row["skill_levels"]
            core_skill = (
                "祝福之锤" if settings.route == "祝福之锤" else "天堂之拳"
            )
            core_required = (
                settings.blessing_hammer
                if settings.route == "祝福之锤"
                else settings.fist_of_heavens
            )
            if levels.get(core_skill, 0) < core_required:
                row["group"] = "outside"
                row["reason"] = (
                    f"{core_skill}等级低于+{core_required}"
                )
                groups["outside"].append(row)
                continue
            bonus_skill = (
                "专注" if settings.route == "祝福之锤" else "圣光弹"
            )
            bonus_required = (
                settings.focus
                if settings.route == "祝福之锤"
                else settings.holy_bolt
            )
            if levels.get(bonus_skill, 0) < bonus_required:
                row["group"] = "outside"
                row["reason"] = (
                    f"{bonus_skill}等级低于+{bonus_required}"
                )
                groups["outside"].append(row)
                continue
        if settings.form == "有形" and row["form"] == "无形":
            row["group"] = "outside"
            row["reason"] = "标题为无形，不符合有形筛选"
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
            row["reason"] = "当前孔数无效或存在冲突"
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
        if not row['base_code'] and not settings.base_code and row.get('base_evidence')=='platform_category':
            if row.get('socket_current') not in {4,5} and row.get('socket_task') not in {4,5}:
                row['group']='unknown';row['reason']='仅确认权杖类别，最大5孔白名单资格待核';groups['unknown'].append(row);continue
            row['base_note']='平台类别及至少4孔能力已确认，具体型号未写'
        groups["matched"].append(row)
    for rows in groups.values():
        rows.sort(key=lambda row: (
            0 if row.get("socket_group") == 0 else 1,
            float(row.get("price") or 0),
        ))
    return {
        "name": "权杖 · 技能底材" if settings.skill_conditions is not None else f"权杖 · {settings.route}",
        "route": "DD373 白色底材 · 武器 · 权杖 · 自定义技能" if settings.skill_conditions is not None else f"DD373 白色底材 · 武器 · 权杖 · {settings.route}",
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
    settings: ScepterQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        payload = json.loads(
            (
                ROOT / "runtime" / "base-research"
                / "paladin-scepter-market.json"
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
        weapon_kind="权杖",
        form=settings.form,
        sockets=settings.sockets,
    )
    for term in search_plan.terms(settings,terms):
        page = 1
        while settings.max_pages is None or page <= settings.max_pages:
            if cancelled and cancelled():
                break
            if progress:
                progress(f"抓取权杖 · {term} 第 {page} 页…")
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
    settings: ScepterQuerySettings,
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
