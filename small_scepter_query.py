"""Generic query for the three maximum-three-socket scepters."""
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
USEFUL_CODES = ("gsc", "9qs", "7qs")
ALL_SCEPTERS = {
    base["code"]: base
    for base in white_weapon_bases.ALL_BY_KIND["权杖"]
}
BASES = tuple(ALL_SCEPTERS[code] for code in USEFUL_CODES)
BASE_BY_CODE = {base["code"]: base for base in BASES}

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
ENHANCED_DAMAGE = re.compile(
    r"(?<!\d)(\d{1,3})\s*[%％]?\s*(?:ED|增强伤害|强化伤害|增伤)|"
    r"(?:增强|强化)\s*(\d{1,3})\s*(?:伤害|伤)",
    re.I,
)
ATTACK_RATING = re.compile(
    r"(?<!\d)(\d{1,4})\s*(?:AR|准确|命中|攻击准确率)(?!\w)|"
    r"(?:准确|命中|攻击准确率)\s*[：:]?\s*(\d{1,4})(?!\d)",
    re.I,
)
ENHANCED_DURABILITY = re.compile(
    r"(?<!\d)(\d{1,3})\s*[%％]?\s*(?:耐久|NJ)|"
    r"(?:增强|提高|增加)\s*(\d{1,3})\s*(?:耐久|耐用)",
    re.I,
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
    for code, base in BASE_BY_CODE.items():
        for alias in base["aliases"]:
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
    base = BASE_BY_CODE[matches[0]] if len(matches) == 1 else None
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
        reason = "标题同时列出多个最大3孔权杖"
    elif base is None:
        import scepter_query
        labels=tuple(raw.get("dd373_labels") or ())
        if "权杖" in labels and not scepter_query._matched_bases(title):
            category="candidate"
            reason=""
        else:
            category = "unrecognised"
            reason = "没有命中3种最大3孔权杖"
    socket_state, sockets = (
        _socket_state(title, base) if base else ("unknown", None)
    )
    if base is None and "权杖" in (raw.get("dd373_labels") or ()):
        ev=socket_info.parse(title,raw.get("dd373_labels"))
        socket_state,sockets=ev['state'],ev['current']
    ed = _numbers(ENHANCED_DAMAGE, title)
    ar = _numbers(ATTACK_RATING, title)
    durability = _numbers(ENHANCED_DURABILITY, title)
    return {
        "module": "small_scepter",
        "skill_levels": specific.levels("paladin",title),
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "base": base["name"] if base else "未写底材",
        "base_code": base["code"] if base else "",
        "base_grade": base["grade"] if base else "",
        "socket_state": socket_state,
        "sockets": sockets,
        "enhanced_damage": ed[0] if len(ed) == 1 else None,
        "attack_rating": ar[0] if len(ar) == 1 else None,
        "enhanced_durability": durability[0] if len(durability) == 1 else None,
        "form": "无形" if ETHEREAL.search(title) else "有形" if MATERIAL.search(title) else "未写",
    }


@dataclass(frozen=True)
class SmallScepterQuerySettings:
    source: str = "live"
    base_code: str = ""
    sockets: tuple[int, ...] = (0, 1, 2, 3)
    enhanced_damage: tuple[int, int] | None = None
    attack_rating: tuple[int, int] | None = None
    enhanced_durability: tuple[int, int] | None = None
    form: str = "不限"
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None
    skill_conditions: tuple[tuple[str,int],...] = ()
    search_mode: str = 'fast'
    socket_unrestricted: bool | None = None


def evaluate_rows(
    raw_rows: list[dict],
    settings: SmallScepterQuerySettings,
) -> dict:
    import item_capabilities as capabilities
    capability_family_codes = list(BASE_BY_CODE)
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'white', 'weapon')
    specific.validate("paladin",settings.skill_conditions)
    if settings.base_code and settings.base_code not in BASE_BY_CODE:
        raise ValueError("未知的最大3孔权杖底材。")
    if settings.form not in {"不限", "有形", "无形"}:
        raise ValueError("未知形态。")
    if not settings.sockets:
        raise ValueError("至少选择一个孔数。")
    if any(value not in {0, 1, 2, 3} for value in settings.sockets):
        raise ValueError("该模块只支持0–3孔。")
    for label, value in (
        ("ED", settings.enhanced_damage),
        ("增强耐久", settings.enhanced_durability),
    ):
        if value:
            if value[0] > value[1] or value[0] < 0 or value[1] > 15:
                raise ValueError(f"{label}范围必须在0–15之间且低值不大于高值。")
    if settings.attack_rating:
        value = settings.attack_rating
        if value[0] > value[1] or value[0] < 0 or value[1] > 3:
            raise ValueError("AR范围必须在0–3之间且低值不大于高值。")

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

        capabilities.flag_impossible_row(row, 'category', capability_family_codes, 'white', 'weapon')
        if row["category"] != "candidate":
            row["group"] = row["category"]
            groups[row["category"]].append(row)
            continue
        if settings.base_code and not row["base_code"]:
            row["group"]="unknown";row["reason"]="没有写具体底材，无法确认指定型号";groups["unknown"].append(row);continue
        if settings.base_code and row["base_code"] != settings.base_code:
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
            row["reason"] = "不符合无形筛选"
            groups["outside"].append(row)
            continue
        if settings.socket_unrestricted is False and row.get('socket_evidence') in {'unknown','drilled_unknown'}:
            row['group']='unknown';row['reason']='孔数未注明，实际孔数待核';groups['unknown'].append(row);continue
        if row["socket_state"] in {"invalid", "ambiguous"}:
            row["group"] = "outside"
            row["reason"] = "孔数无效或冲突"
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
        group,reason=specific.match(row['skill_levels'],settings.skill_conditions)
        if group!='matched':row['group']=group;row['reason']=reason;groups[group].append(row);continue
        for key, wanted_range in (
            ("enhanced_damage", settings.enhanced_damage),
            ("attack_rating", settings.attack_rating),
            ("enhanced_durability", settings.enhanced_durability),
        ):
            if not wanted_range or wanted_range in {(0, 15), (0, 3)}:
                continue
            value = row[key]
            if value is None:
                row["group"] = "unknown"
                row["reason"] = f"没有写{wanted_range and key}"
                groups["unknown"].append(row)
                break
            if not wanted_range[0] <= value <= wanted_range[1]:
                row["group"] = "outside"
                row["reason"] = (
                    f"{value} 不在 {wanted_range[0]}–{wanted_range[1]}"
                )
                groups["outside"].append(row)
                break
        else:
            row["group"] = "matched"
            if not row["base_code"]:
                row["group"]="unknown";row["reason"]="仅确认权杖类别，最大3孔白名单资格待核";groups["unknown"].append(row);continue
            groups["matched"].append(row)
    for rows in groups.values():
        rows.sort(key=lambda row: float(row.get("price") or 0))
    return {
        "name": "权杖 · 最大3孔",
        "route": "DD373 白色底材 · 武器 · 权杖（3孔）",
        "pool_size": len(raw_rows),
        "groups": groups,
        "fetch_errors": [],
        "verification_required": False,
        "standardization": {
            "structured": sum(
                bool(row.get("base_code"))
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
    settings: SmallScepterQuerySettings,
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
        if cancelled and cancelled():
            break
        page = 1
        while settings.max_pages is None or page <= settings.max_pages:
            if cancelled and cancelled():break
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
                return (
                    list(rows.values()),
                    errors,
                    True,
                    result.request_url,
                )
            page_html = fetcher.fetch(result.request_url).html
            labels_by_shop = class_offhand_query._dd373_card_labels(
                page_html
            )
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
    settings: SmallScepterQuerySettings,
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
