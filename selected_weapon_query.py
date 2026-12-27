"""Query selected non-skill white weapon bases from the user's whitelist."""
from __future__ import annotations
import socket_evidence as socket_info
import white_search_plan as search_plan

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

WHITELIST_CODES = {
    "斧": ("7wa", "7ba"),
    "剑": ("crs", "7gd", "7fb", "7cr", "7wd", "7ls"),
    "钉头锤": ("7gm",),
    "长矛": ("ame", "amd", "7st", "7p7", "7br"),
}
ALL_BASES = {
    base["code"]: base
    for base in white_weapon_bases.ALL_BASES
}
BY_KIND = {
    kind: tuple(ALL_BASES[code] for code in codes)
    for kind, codes in WHITELIST_CODES.items()
}
BASE_BY_CODE = {
    base["code"]: base
    for bases in BY_KIND.values()
    for base in bases
}

SELLER_ALIASES = {
    "7wa": ("狂战士斧",),
    "7ba": ("银刃斧",),
    "7gd": ("巨神之剑刃",),
    "7fb": ("巨神之剑",),
    "7cr": ("幻化之刃",),
    "7wd": ("秘仪之剑",),
    "7ls": ("神秘之剑",),
    "7gm": ("雷槌", "雷神锤"),
    "ame": ("女杰尖枪", "女杰长枪", "女族长之长枪"),
    "amd": ("女杰矛", "女杰之矛", "女族长之矛"),
    "7st": ("鬼魂之矛",),
    "7p7": ("战枪",),
    "7br": ("刺人枪",),
}
ALIASES = {
    code: tuple(dict.fromkeys((
        *base["aliases"],
        *SELLER_ALIASES.get(code, ()),
    )))
    for code, base in BASE_BY_CODE.items()
}
SEARCH_TERMS = {
    "斧": ("狂战斧", "镀银斧"),
    "剑": (
        "水晶剑",
        "巨神刃",
        "巨神剑",
        "相位之刃",
        "幻化之刃",
        "神话剑",
        "秘文剑",
    ),
    "钉头锤": ("雷锤",),
    "长矛": (
        "女族长尖枪",
        "女族长矛",
        "幽灵矛",
        "战争长枪",
        "捕人叉",
    ),
}
AMAZON_SPEAR_CODES = frozenset({"ame", "amd"})
NO_ETHEREAL_CODES = frozenset({"7cr"})
SKILL_WEAPON_KINDS = frozenset({"匕首", "权杖", "法杖", "爪子", "手杖"})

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
AMAZON_SKILL = re.compile(
    r"(?<!\d)([123一二三])\s*(?:级)?\s*(?:亚马逊)?"
    r"(?:长矛和标枪|标枪和长矛|长矛与标枪|标枪与长矛|"
    r"长矛技能|标枪技能|矛技能|标枪)"
    r"(?:仅限亚马逊)?",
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
    for code, aliases in ALIASES.items():
        for alias in aliases:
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
        reason = "标题同时列出多个精选底材"
    elif base is None:
        category = "unrecognised"
        reason = "没有命中14种精选白色武器底材"
    socket_state, sockets = _socket_state(title, base) if base else ("unknown", None)
    enhanced = _numbers(ENHANCED_DAMAGE, title)
    attack_rating = _numbers(ATTACK_RATING, title)
    amazon_skill = _numbers(AMAZON_SKILL, title)
    form = (
        "无形" if ETHEREAL.search(title)
        else "有形" if MATERIAL.search(title)
        else "未写"
    )
    if base and base["code"] in NO_ETHEREAL_CODES and form == "无形":
        category = "outside"
        reason = "相位之刃不存在无形版本"
    return {
        "module": "selected_weapon",
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "base": base["name"] if base else "未写底材",
        "base_code": base["code"] if base else "",
        "base_grade": base["grade"] if base else "",
        "weapon_kind": base["weapon_kind"] if base else "",
        "required_strength": base["required_strength"] if base else None,
        "required_dexterity": base["required_dexterity"] if base else None,
        "max_sockets": base["max_sockets"] if base else None,
        "can_be_ethereal": bool(
            base and base["code"] not in NO_ETHEREAL_CODES
        ),
        "amazon_skill_base": bool(
            base and base["code"] in AMAZON_SPEAR_CODES
        ),
        "amazon_skill_level": (
            amazon_skill[0] if len(amazon_skill) == 1 else None
        ),
        "form": form,
        "socket_state": socket_state,
        "sockets": sockets,
        "enhanced_damage": enhanced[0] if len(enhanced) == 1 else None,
        "attack_rating": attack_rating[0] if len(attack_rating) == 1 else None,
        "dd373_labels": list(raw.get("dd373_labels") or ()),
    }


@dataclass(frozen=True)
class SelectedWeaponQuerySettings:
    source: str = "live"
    weapon_kind: str = "斧"
    base_code: str = ""
    form: str = "不限"
    sockets: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)
    enhanced_damage: tuple[int, int] | None = None
    attack_rating: tuple[int, int] | None = None
    require_amazon_skill_3: bool = False
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None
    enhanced_durability: tuple[int,int] | None = None
    search_mode: str = 'fast'
    socket_unrestricted: bool | None = None


def evaluate_rows(
    raw_rows: list[dict],
    settings: SelectedWeaponQuerySettings,
) -> dict:
    import white_base_attributes as optional_attributes
    optional_attributes.validate(settings,('enhanced_durability',))
    import item_capabilities as capabilities
    capability_family_codes = list([b["code"] for b in BY_KIND.get(settings.weapon_kind, ())])
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'white', 'weapon')
    if settings.weapon_kind not in BY_KIND:
        raise ValueError("未知的精选武器分类。")
    family_codes = {base["code"] for base in BY_KIND[settings.weapon_kind]}
    if settings.base_code and settings.base_code not in family_codes:
        raise ValueError("该底材不属于当前精选分类。")
    if settings.form not in {"不限", "有形", "无形"}:
        raise ValueError("未知形态。")
    if settings.base_code in NO_ETHEREAL_CODES and settings.form == "无形":
        raise ValueError("相位之刃不存在无形版本。")
    if not settings.sockets:
        raise ValueError("至少选择一个孔数。")
    if any(value not in {0, 1, 2, 3, 4, 5, 6} for value in settings.sockets):
        raise ValueError("武器孔数只能是0–6。")
    if settings.enhanced_damage:
        if settings.enhanced_damage[0] > settings.enhanced_damage[1]:
            raise ValueError("ED范围的低值不能大于高值。")
        if (
            settings.enhanced_damage[0] < 0
            or settings.enhanced_damage[1] > 15
        ):
            raise ValueError("增强伤害 ED 范围必须在0–15之间。")
    if settings.attack_rating:
        if settings.attack_rating[0] > settings.attack_rating[1]:
            raise ValueError("AR范围的低值不能大于高值。")
        if (
            settings.attack_rating[0] < 0
            or settings.attack_rating[1] > 3
        ):
            raise ValueError("增加命中率 AR 范围必须在0–3之间。")
    if (
        settings.require_amazon_skill_3
        and settings.base_code not in AMAZON_SPEAR_CODES
    ):
        raise ValueError("+3长矛和标枪技能只能用于女族长系列。")

    groups = {
        "matched": [],
        "outside": [],
        "unknown": [],
        "unrecognised": [],
        "blind": [],
        "bundle": [],
        "over": [],
    }
    family_aliases = tuple(
        alias
        for base in BY_KIND[settings.weapon_kind]
        for alias in ALIASES[base["code"]]
    )
    considered = 0
    for raw in raw_rows:
        row = standardize_listing(raw)
        socket_info.enrich(row,raw,'category')
        socket_info.check_weapon_category(row,raw,settings.weapon_kind)
        optional_attributes.populate(row,('enhanced_durability',))
        capabilities.flag_impossible_row(row, 'category', capability_family_codes, 'white', 'weapon')
        title_casefold = row["title"].casefold()
        if row["base_code"] and row["weapon_kind"] != settings.weapon_kind:
            continue
        if not row["base_code"] and not any(
            alias.casefold() in title_casefold
            for alias in family_aliases
        ):
            continue
        considered += 1
        if row["category"] != "candidate":
            row["group"] = row["category"]
            groups[row["category"]].append(row)
            continue
        if row["weapon_kind"] != settings.weapon_kind:
            row["group"] = "outside"
            row["reason"] = "不属于当前武器分类"
            groups["outside"].append(row)
            continue
        if settings.base_code and row["base_code"] != settings.base_code:
            row["group"] = "outside"
            row["reason"] = "不是当前指定的底材"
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
        if settings.require_amazon_skill_3:
            if not row["amazon_skill_base"]:
                row["group"] = "outside"
                row["reason"] = "不是女族长系列长矛"
                groups["outside"].append(row)
                continue
            if row["amazon_skill_level"] is None:
                row["group"] = "unknown"
                row["reason"] = "没有明确写+3长矛和标枪技能"
                groups["unknown"].append(row)
                continue
            if row["amazon_skill_level"] != 3:
                row["group"] = "outside"
                row["reason"] = "亚马逊技能不是+3"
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
        if settings.enhanced_damage and settings.enhanced_damage != (0, 15):
            if row["enhanced_damage"] is None:
                row["group"] = "unknown"
                row["reason"] = "没有写增强伤害 ED"
                groups["unknown"].append(row)
                continue
            low, high = settings.enhanced_damage
            if not low <= row["enhanced_damage"] <= high:
                row["group"] = "outside"
                row["reason"] = (
                    f"ED {row['enhanced_damage']} 不在 {low}–{high}"
                )
                groups["outside"].append(row)
                continue
        if settings.attack_rating and settings.attack_rating != (0, 3):
            if row["attack_rating"] is None:
                row["group"] = "unknown"
                row["reason"] = "没有写增加命中率 AR"
                groups["unknown"].append(row)
                continue
            low, high = settings.attack_rating
            if not low <= row["attack_rating"] <= high:
                row["group"] = "outside"
                row["reason"] = (
                    f"AR {row['attack_rating']} 不在 {low}–{high}"
                )
                groups["outside"].append(row)
                continue
        row["group"] = "matched"
        group, reason = optional_attributes.classify(row, settings, ('enhanced_durability',))
        if group != 'matched':
            row['group']=group;row['reason']=reason
            groups[group].append(row);continue
        groups["matched"].append(row)
    for rows in groups.values():
        rows.sort(key=lambda row: (
            0 if row.get("form") == "无形" else 1,
            0 if row.get("amazon_skill_base") else 1,
            float(row.get("price") or 0),
        ))
    return {
        "name": f"精选{settings.weapon_kind}底材",
        "route": f"DD373 白色底材 · 武器 · {settings.weapon_kind}",
        "pool_size": considered,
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
    settings: SelectedWeaponQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        payload = json.loads(
            (
                ROOT / "runtime" / "base-research"
                / "selected-weapon-market.json"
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
            BASE_BY_CODE[settings.base_code],
            *SELLER_ALIASES.get(settings.base_code, ()),
        )
        if settings.base_code
        else base_search_terms.terms_for_bases(
            BY_KIND[settings.weapon_kind],
            SELLER_ALIASES,
        )
    )
    attach_property = dd373_white_filters.filter_property(
        channel,
        type_id=WHITE_TYPE_ID,
        sub_type_id=WEAPON_SUB_TYPE_ID,
        realm=realm,
        weapon_kind=settings.weapon_kind,
        form=settings.form,
        sockets=settings.sockets,
    )
    for term in search_plan.terms(settings,terms):
        page = 1
        while settings.max_pages is None or page <= settings.max_pages:
            if cancelled and cancelled():
                break
            if progress:
                progress(f"抓取{settings.weapon_kind} · {term} 第 {page} 页…")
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
    settings: SelectedWeaponQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    import item_capabilities as capabilities
    capability_family_codes = list([b["code"] for b in BY_KIND.get(settings.weapon_kind, ())])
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
