"""White elite bow-base query for runeword and Amazon-skill bases."""
from __future__ import annotations
import market_skill_aliases as market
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
from item_affixes import ORB_STAFF_SKILLS
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
WHITE_TYPE_ID = "tk989m"
BOW_SUB_TYPE_ID = "u0u8cn"

BASE_DATA = {
    item["code"]: item
    for item in white_weapon_bases.ALL_BY_KIND["弓"]
}
BASES = tuple(BASE_DATA.values())
ALL_ELITE_BASES = tuple(
    base for base in BASES if base["grade"] == "精华"
)
ELITE_BASES = tuple({**b, "max_sockets": b["base_max_sockets"]} for b in ALL_ELITE_BASES)
STAFFS = {b["code"]: b for b in white_weapon_bases.ALL_BY_KIND["法杖"]
          if b["d2_type"] == "staf" and b["base_max_sockets"] == 6}
STAFF_NAMES = dict(ORB_STAFF_SKILLS)
STAFF_GROUPS = (
    ("火焰系", tuple("火焰弹 温暖 地狱火 烈焰之径 火球 火墙 附魔 陨石 火焰精通 多头蛇".split())),
    ("闪电系", tuple("电荷弹 静电力场 心灵传动 新星 闪电 连锁闪电 传送 雷云风暴 能量护盾 闪电精通".split())),
    ("冰冷系", tuple("冰弹 冰封装甲 冰霜新星 冰球爆 碎冰甲 冰尖柱 暴风雪 冰棱甲 冰封球 冰冷精通".split())),
)


def staff_skills(title):
    return market.levels({n:tuple(dict.fromkeys((n,*aliases))) for n,aliases in STAFF_NAMES.items()},title)

ELITE_BY_CODE = {base["code"]: base for base in ELITE_BASES}
AMAZON_SKILL_CODES = frozenset({"amb", "amc"})

SELLER_ALIASES = {
    "amc": (
        "大院长",
        "大院长弓",
        "大院长之弓",
        "主母弓",
        "主母之弓",
        "仕女长",
        "仕女长弓",
        "侍女长之弓",
    ),
    "amb": (
        "女杰",
        "女杰弓",
        "女杰之弓",
    ),
    "6lb": ("阴影弓",),
    "6lw": ("多头蛇弓",),
    "6cb": ("巨弓", "男性弓"),
    "6sw": ("庇护弓",),
    "6hb": ("刀锋弓",),
}
ALIASES = {
    code: tuple(dict.fromkeys((
        *base["aliases"],
        *SELLER_ALIASES.get(code, ()),
    )))
    for code, base in ELITE_BY_CODE.items()
}
SEARCH_TERMS = (
    "仕女长",
    "大院长",
    "主母之弓",
    "女族长弓",
    "女杰",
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
    r"(?<!传)送|赠|打包|任选|自选|随便挑|买一送一|"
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
    r"(?<!\d)([123一二三])\s*(?:级)?\s*"
    r"(?:亚马逊)?(?:弓和弩|弓与弩|弓和十字弓|弓技能|弓箭技能|"
    r"弓(?!和|与)|技(?:能)?)"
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
    values = []
    for match in pattern.finditer(title):
        value = next((part for part in match.groups() if part), None)
        if value is not None:
            values.append(_number(value))
    return sorted(set(values))


def _matched_bases(title: str) -> list[str]:
    identity = ASSOCIATION_SPLIT.split(title, maxsplit=1)[0].casefold()
    matches = []
    for code, aliases in ALIASES.items():
        positions = []
        for alias in aliases:
            start = identity.find(alias.casefold())
            if start < 0:
                continue
            suffix = identity[start + len(alias):]
            if (
                code == "amb"
                and alias.casefold() == "女杰"
                and re.match(r"\s*(?:长矛|矛|标枪)", suffix)
            ):
                continue
            positions.append(start)
        if positions:
            matches.append((min(positions), code))
    return [code for _position, code in sorted(matches)]


def _socket_state(title: str, base: dict | None) -> tuple[str, int | None]:
    task_values = _numbers(TASK_SOCKET, title)
    actual_values = _numbers(ACTUAL_SOCKET, TASK_SOCKET.sub(" ", title))
    if len(actual_values) > 1:
        return "ambiguous", None
    if len(actual_values) == 1:
        value = actual_values[0]
        if value == 0:
            return "empty", 0
        if base and value > base["max_sockets"]:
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


def standardize_listing(raw: dict, staff=False) -> dict:
    title = raw.get("title") or ""
    if staff:
        matches = [code for code, base in STAFFS.items()
                   if any(alias.casefold() in title.casefold() for alias in base["aliases"])]
    else:
        matches = _matched_bases(title)
    base = (STAFFS if staff else ELITE_BY_CODE)[matches[0]] if len(matches) == 1 else None
    dd373_labels = tuple(raw.get("dd373_labels") or ())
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
        reason = "标题同时列出多个底材"
    elif staff and not base:
        category, reason = "unrecognised", "未确认六孔上限双手杖"
    elif dd373_labels and "弓" not in dd373_labels and base is None:
        category = "unrecognised"
        reason = "DD373标签确认不是弓类武器"
    elif base is None:
        category = "unrecognised"
        reason = "没有命中10种精华弓底材"
    socket_state, sockets = _socket_state(title, base)
    enhanced = _numbers(ENHANCED_DAMAGE, title)
    attack_rating = _numbers(ATTACK_RATING, title)
    amazon_skill = _numbers(AMAZON_SKILL, title)
    return {
        "module": "white_bow",
        "staff_skills": staff_skills(title) if staff else None,
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "base": base["name"] if base else "未写底材",
        "base_code": base["code"] if base else "",
        "base_grade": base["grade"] if base else "",
        "base_en": base["name_en"] if base else "",
        "required_strength": base["required_strength"] if base else None,
        "required_dexterity": base["required_dexterity"] if base else None,
        "max_sockets": base["max_sockets"] if base else None,
        "amazon_skill_base": bool(base and base["code"] in AMAZON_SKILL_CODES),
        "amazon_skill_level": amazon_skill[0] if len(amazon_skill) == 1 else None,
        "socket_state": socket_state,
        "sockets": sockets,
        "enhanced_damage": enhanced[0] if len(enhanced) == 1 else None,
        "attack_rating": attack_rating[0] if len(attack_rating) == 1 else None,
        "form": "无形" if ETHEREAL.search(title) else "有形" if MATERIAL.search(title) else "未写",
        "dd373_labels": list(dd373_labels),
    }


@dataclass(frozen=True)
class BowQuerySettings:
    source: str = "live"
    base_code: str = ""
    require_amazon_skill_3: bool = False
    enhanced_damage: tuple[int, int] | None = None
    attack_rating: tuple[int, int] | None = None
    sockets: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None
    staff: bool = False
    skill_conditions: tuple[tuple[str, int], ...] = ()
    form: str = ""
    enhanced_durability: tuple[int,int] | None = None
    search_mode: str = 'fast'
    socket_unrestricted: bool | None = None


def evaluate_rows(raw_rows: list[dict], settings: BowQuerySettings) -> dict:
    import white_base_attributes as optional_attributes
    optional_attributes.validate(settings,('enhanced_durability',))
    if not settings.staff and settings.form=="无形":raise ValueError("弓类没有无形版本")
    if not settings.staff and settings.enhanced_durability is not None:raise ValueError("弓类不具增强耐久")
    import item_capabilities as capabilities
    capability_family_codes = list(STAFFS if settings.staff else ELITE_BY_CODE)
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'white', 'weapon')
    if settings.skill_conditions and (
        not settings.staff or len(settings.skill_conditions)>3
        or len(dict(settings.skill_conditions)) != len(settings.skill_conditions)
        or any(k not in STAFF_NAMES or v not in (1,2,3) for k,v in settings.skill_conditions)):
        raise ValueError("请选择至多三种不同的法师技能，等级为 1 至 3。")
    if settings.base_code and settings.base_code not in (STAFFS if settings.staff else ELITE_BY_CODE):
        raise ValueError("底材不属于当前武器类别。")
    if settings.require_amazon_skill_3 and settings.base_code not in AMAZON_SKILL_CODES:
        raise ValueError("+3亚马逊技能只能用于女杰或大院长底材。")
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
    if not settings.sockets:
        raise ValueError("至少选择一个孔数。")
    if any(value not in {0, 1, 2, 3, 4, 5, 6} for value in settings.sockets):
        raise ValueError("武器孔数只能是0–6。")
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
        row = standardize_listing(raw, settings.staff)
        socket_info.enrich(row,raw,'category')
        socket_info.check_weapon_category(row,raw,'法杖' if settings.staff else '弓')
        optional_attributes.populate(row,('enhanced_durability',))
        if not row.get('form_evidence'):row['form'] = optional_attributes.parse_form(row['title'])
        capabilities.flag_impossible_row(row, 'category', capability_family_codes, 'white', 'weapon')
        if row["category"] != "candidate":
            row["group"] = row["category"]
            groups[row["category"]].append(row)
            continue
        if settings.base_code and row["base_code"] != settings.base_code:
            row["group"] = "outside"
            row["reason"] = "不是当前指定的底材"
            groups["outside"].append(row)
            continue
        if (
            settings.require_amazon_skill_3
            and row["base_code"] not in AMAZON_SKILL_CODES
        ):
            row["group"] = "outside"
            row["reason"] = "不是女杰/大院长底材"
            groups["outside"].append(row)
            continue
        if settings.require_amazon_skill_3:
            if row["amazon_skill_level"] is None:
                row["group"] = "unknown"
                row["reason"] = "没有明确写+3亚马逊弓技能"
                groups["unknown"].append(row)
                continue
            if row["amazon_skill_level"] != 3:
                row["group"] = "outside"
                row["reason"] = "亚马逊弓技能不是+3"
                groups["outside"].append(row)
                continue
        if settings.staff:
            actual = row["staff_skills"]
            failed = [k for k,v in settings.skill_conditions if k in actual and actual[k] != v]
            missing = [k for k,v in settings.skill_conditions if k not in actual]
            if failed or missing:
                row["group"] = "outside" if failed else "unknown"
                row["reason"] = ("等级不符：" if failed else "未写明：") + "、".join(failed or missing)
                groups[row["group"]].append(row)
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
        if row["socket_state"] in {"empty", "task0"}:
            socket_group=socket_info.group_count(row,settings,(0))
        elif row["socket_state"].startswith("task"):
            socket_group=socket_info.group_count(row,settings,(0))
        else:
            socket_group=socket_info.group_count(row,settings,(row['sockets']))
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
        if group == "matched":group, reason = optional_attributes.form_group(row,settings, fixed_tangible=not settings.staff)
        if group != 'matched':
            row['group']=group;row['reason']=reason
            groups[group].append(row);continue
        groups["matched"].append(row)
    for rows in groups.values():
        rows.sort(key=lambda row: (
            0 if row.get("amazon_skill_base") else 1,
            float(row.get("price") or 0),
        ))
    return {
        "name": "双手法杖底材" if settings.staff else "精华弓底材",
        "route": "DD373 白色底材 · 武器 · " + ("法杖" if settings.staff else "弓"),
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
    settings: BowQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.staff and settings.source == "sample":
        return [], [], False, ""
    if settings.source == "sample":
        payload = json.loads(
            (
                ROOT / "runtime" / "base-research" / "elite-bow-market.json"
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
    choices = STAFFS if settings.staff else ELITE_BY_CODE
    terms = (
        base_search_terms.terms_for_base(
            choices[settings.base_code],
            *SELLER_ALIASES.get(settings.base_code, ()),
        )
        if settings.base_code
        else base_search_terms.terms_for_bases(
            tuple(choices.values()),
            SELLER_ALIASES,
        )
    )
    attach_property = dd373_white_filters.filter_property(
        channel,
        type_id=WHITE_TYPE_ID,
        sub_type_id=BOW_SUB_TYPE_ID,
        realm=realm,
        weapon_kind="法杖" if settings.staff else "弓",
        form=settings.form,
        sockets=settings.sockets,
    )
    for term in search_plan.terms(settings,terms):
        page = 1
        while settings.max_pages is None or page <= settings.max_pages:
            if cancelled and cancelled():
                break
            if progress:
                progress(f"抓取白色武器 · {term} 第 {page} 页…")
            try:
                result = channel.query(Query(
                    kind="keyword",
                    type_id=WHITE_TYPE_ID,
                    sub_type_id=BOW_SUB_TYPE_ID,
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
    settings: BowQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    import item_capabilities as capabilities
    capability_family_codes = list(STAFFS if settings.staff else ELITE_BY_CODE)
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
