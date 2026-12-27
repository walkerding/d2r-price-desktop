"""Provisional skill-base queries for Warlock books and Necro heads."""
from __future__ import annotations
import socket_evidence as socket_info
import white_search_plan as search_plan

import html as html_module
import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import base_search_terms
import core
import dd373_white_filters
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
WHITE_TYPE_ID = "tk989m"

WARLOCK_BASE_DATA = json.loads(
    (ROOT / "data" / "warlock_books_v1.json").read_text(encoding="utf-8")
)
NECRO_BASE_DATA = json.loads(
    (ROOT / "data" / "necro_heads_v1.json").read_text(encoding="utf-8")
)
WARLOCK_CANDIDATE_DATA = json.loads(
    (
        ROOT / "data" / "warlock_book_skill_candidates_v1.json"
    ).read_text(encoding="utf-8")
)
NECRO_CANDIDATE_DATA = json.loads(
    (
        ROOT / "data" / "necro_head_skill_candidates_v1.json"
    ).read_text(encoding="utf-8")
)


def _skill_alias_map(candidate_data: dict) -> dict[str, str]:
    result = {}
    for item in candidate_data["items"]:
        for alias in (item["name"], *item.get("aliases", ())):
            result.setdefault(alias.casefold(), item["name"])
    return result


FAMILIES = {
    "warlock_book": {
        "name": "术士书",
        "module": "warlock_book",
        "sub_type_id": "hq0mah",
        "base_data": WARLOCK_BASE_DATA,
        "candidate_data": WARLOCK_CANDIDATE_DATA,
        "aliases": _skill_alias_map(WARLOCK_CANDIDATE_DATA),
        "search_terms": (
            "召唤污染魔",
            "邪术冲击",
            "深渊",
            "束缚恶魔",
            "瘴气锁链",
            "烈焰波",
            "强化之熵",
            "末日",
            "术士宝典",
        ),
    },
    "necro_head": {
        "name": "死灵首级",
        "module": "necro_head",
        "sub_type_id": "u0u8cn",
        "base_data": NECRO_BASE_DATA,
        "candidate_data": NECRO_CANDIDATE_DATA,
        "aliases": _skill_alias_map(NECRO_CANDIDATE_DATA),
        "search_terms": (
            "剧毒新星",
            "降低抗性",
            "衰老",
            "骨矛",
            "骨魂",
            "尸体爆炸",
            "复生骷髅法师",
            "黑暗傀儡",
            "召唤物抗性",
            "重生",
            "毒爆",
            "致命吸引",
            "苍白",
            "死灵法师",
        ),
    },
}

import white_specific_skills as specific
for _family_key, _family in FAMILIES.items():
    _family["skill_family"] = "warlock" if _family_key == "warlock_book" else "necromancer"
    _family["aliases"] = specific.alias_map(_family["skill_family"])
    _family["bases"] = tuple(_family["base_data"]["items"])
    _family["base_by_code"] = {
        item["code"]: item for item in _family["bases"]
    }
    _family["search_terms"] = tuple(dict.fromkeys((
        *_family["search_terms"],
        *base_search_terms.terms_for_bases(_family["bases"]),
    )))
    _family["candidate_names"] = specific.names(_family["skill_family"])
    _family["skill_choices"] = tuple({"name":n} for n in _family["candidate_names"])
    _family["candidate_set"] = set(_family["candidate_names"])
    _family["alias_pattern"] = "|".join(
        re.escape(alias)
        for alias in sorted(_family["aliases"], key=len, reverse=True)
    )

SOCKET_NUMBER = r"[0-9一二三四五六七八九两]"
TASK_TWO_SOCKET = re.compile(
    rf"(?:任务|铁匠|拉苏克)?\s*(?:打孔|开孔|堵孔)"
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
EMPTY_SOCKET = re.compile(r"无孔|未打孔|没有孔|0\s*孔|光板")
ETHEREAL = re.compile(r"无形|非有形|ETH(?!\w)", re.I)
MATERIAL = re.compile(r"有型|有形", re.I)
BUNDLE = re.compile(
    r"送|赠|打包|买一送一|任选|自选|随便挑|"
    r"[①②③④⑤⑥⑦⑧⑨]|"
    r"拍\s*1\s*发\s*[2-9]|拍\s*[2-9]"
)
COMPLETED_RUNEWORD = re.compile(
    r"(?<!不要)(?<!不是)(?<!非)(?:成品|已完成|已经做好|做好的)"
)
WARLOCK_NON_BOOK_ITEM = re.compile(
    r"波刃|波形|刀|剑|匕|斧|锤|长柄|弓|法杖|权杖|矛|爪|"
    r"虚空\s*底材|虚无\s*底材|武器",
    re.I,
)
DD373_WEAPON_LABELS = frozenset({
    "武器", "斧", "剑", "钉头锤", "弓", "十字弓", "匕首",
    "长柄武器", "标枪", "权杖", "法杖", "爪子", "手杖",
    "长矛", "投掷武器", "法球",
})
NECRO_HEAD_HINTS = re.compile(
    r"死灵|法球|苍白|首级|头骨|颅骨|法器|印记|之骨|尿壶"
)
CARD_BLOCK = '<div class="goods-list-item">'
CARD_SHOP = re.compile(r'href="/detail-([^"]{3,64})\.html"')
CARD_LABELS = re.compile(
    r'class="goods-item-attr[^"]*"[^>]*>(.*?)</p>',
    re.S,
)
LABEL_VALUE = re.compile(r'class="label-bg"[^>]*>(.*?)</span>', re.S)
TAG = re.compile(r"<[^>]+>")


def _number(value: str | None) -> int | None:
    if value is None:
        return None
    if value.isdigit():
        return int(value)
    if value == "两":
        return 2
    return "一二三四五六七八九".index(value) + 1


def _base(title: str, family: dict) -> dict | None:
    matches = [
        base for base in family["bases"]
        if any(alias.casefold() in title.casefold() for alias in base["aliases"])
    ]
    return matches[0] if len(matches) == 1 else None


def _dd373_card_labels(html: str) -> dict[str, tuple[str, ...]]:
    labels_by_shop = {}
    for block in html.split(CARD_BLOCK)[1:]:
        shop = CARD_SHOP.search(block)
        labels = CARD_LABELS.search(block)
        if not shop or not labels:
            continue
        values = tuple(
            html_module.unescape(TAG.sub(" ", value)).strip()
            for value in LABEL_VALUE.findall(labels.group(1))
        )
        labels_by_shop[shop.group(1)] = tuple(
            dict.fromkeys(value for value in values if value)
        )
    return labels_by_shop


def skill_levels(title: str, family_key: str) -> dict[str,int]:
    return specific.levels(FAMILIES[family_key]["skill_family"],title)


def plus3_skills(title: str, family_key: str) -> list[str]:
    return sorted(n for n,v in skill_levels(title,family_key).items() if v==3)


def _socket_state(title: str) -> tuple[str, int | None]:
    task_values = [
        value
        for match in TASK_TWO_SOCKET.finditer(title)
        if (value := _number(next(
            (part for part in match.groups() if part),
            None,
        ))) is not None
    ]
    title_without_task = TASK_TWO_SOCKET.sub(" ", title)
    actual_values = [
        value
        for match in ACTUAL_SOCKET.finditer(title_without_task)
        if (value := _number(next(
            (part for part in match.groups() if part),
            None,
        ))) is not None
    ]
    actual_unique = sorted(set(actual_values))
    if len(actual_unique) > 1:
        return "ambiguous", None
    if len(actual_unique) == 1:
        value = actual_unique[0]
        if value == 2:
            return "natural2", 2
        if value == 0:
            return "empty", 0
        return "invalid", value
    if task_values:
        values = sorted(set(task_values))
        if values == [2]:
            return "task2", 0
        return "invalid", values[0]
    if EMPTY_SOCKET.search(title):
        return "empty", 0
    return "unknown", None


def standardize_listing(raw: dict, family_key: str) -> dict:
    if family_key not in FAMILIES:
        raise ValueError("未知职业副手类型。")
    family = FAMILIES[family_key]
    title = raw.get("title") or ""
    base = _base(title, family)
    skills = plus3_skills(title, family_key)
    primary = [name for name in skills if name in family["candidate_set"]]
    other = [name for name in skills if name not in family["candidate_set"]]
    socket_state, sockets = _socket_state(title)
    ethereal = bool(ETHEREAL.search(title))
    dd373_labels = tuple(raw.get("dd373_labels") or ())
    label_socket = next(
        (label for label in dd373_labels if re.fullmatch(r"[0-9]孔", label)),
        "",
    )
    if socket_state == "unknown" and label_socket:
        value = int(label_socket[0])
        if value == 2:
            socket_state, sockets = "natural2", 2
        elif value == 0:
            socket_state, sockets = "empty", 0
        else:
            socket_state, sockets = "invalid", value
    label_form = (
        "无形" if "无形" in dd373_labels
        else "有形" if "有形" in dd373_labels
        else "未写"
    )
    form = (
        "无形" if ethereal
        else "有形" if MATERIAL.search(title)
        else label_form
    )
    labeled_weapon = bool(
        set(dd373_labels) & DD373_WEAPON_LABELS
    )
    category = "candidate"
    reason = ""
    if COMPLETED_RUNEWORD.search(title):
        category = "unrecognised"
        reason = "标题描述的是已经完成的符文之语"
    elif BUNDLE.search(title):
        category = "bundle"
        reason = "标题包含赠品、多件、任选或搭售"
    elif family_key == "warlock_book" and (
        WARLOCK_NON_BOOK_ITEM.search(title) or labeled_weapon
    ):
        category = "unrecognised"
        reason = "标题描述的是术士武器或其他非书本底材"
    elif family_key == "necro_head" and (
        (dd373_labels and "法球" not in dd373_labels)
        or (
            not dd373_labels
            and base is None
            and not NECRO_HEAD_HINTS.search(title)
        )
    ):
        category = "unrecognised"
        reason = "DD373标签或标题没有确认这是死灵法球副手"
    elif base is None and not primary:
        category = "unrecognised"
        reason = "没有确认到当前核心技能表中的+3技能"
    return {
        "module": family["module"],
        "family": family["name"],
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "base": base["name"] if base else "未写底材",
        "base_code": base["code"] if base else "",
        "base_grade": base["grade"] if base else "",
        "required_strength": base["required_strength"] if base else None,
        "plus3_skills": skills,
        "primary_candidates": primary,
        "other_plus3_skills": other,
        "socket_state": socket_state,
        "sockets": sockets,
        "form": form,
        "dd373_labels": list(dd373_labels),
    }


@dataclass(frozen=True)
class ClassOffhandQuerySettings:
    family: str
    source: str = "live"
    primary_skill: str = "不限"
    socket_mode: str = "不限"
    form: str = "不限"
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None
    defense: tuple[int, int] | None = None
    enhanced_defense: tuple[int, int] | None = None
    enhanced_durability: tuple[int, int] | None = None
    base_code: str = ""
    search_mode: str = 'fast'


def evaluate_rows(
    raw_rows: list[dict],
    settings: ClassOffhandQuerySettings,
) -> dict:
    if settings.family not in FAMILIES:
        raise ValueError("未知职业副手类型。")
    family = FAMILIES[settings.family]
    if (
        settings.primary_skill != "不限"
        and settings.primary_skill not in family["candidate_set"]
    ):
        raise ValueError("未知的核心主技能。")
    if settings.socket_mode not in {"不限", "天然2孔", "无孔/任务2孔"}:
        raise ValueError("未知孔状态；职业专属副手最多2孔。")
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
        row = standardize_listing(raw, settings.family)
        socket_info.enrich(row,raw,'category',maximum=2)
        if ('dd373_labels' in raw and settings.primary_skill!='不限' and not row.get('base_code')
                and settings.primary_skill in row.get('primary_candidates',()) and settings.family=='warlock_book'
                and not (set(raw.get('dd373_labels') or ()) & {'术士书','术士法书','术士宝典'})
                and row.get('category')=='candidate'):
            row['category']='unknown';row['reason']='目标技能已识别，术士书类别证据不足，商品身份待核'

        if row["category"] != "candidate":
            row["group"] = row["category"]
            groups[row["category"]].append(row)
            continue
        if not row["primary_candidates"]:
            row["group"] = "outside"
            row["reason"] = "没有当前核心候选表中的+3主技能"
            groups["outside"].append(row)
            continue
        if (
            settings.primary_skill != "不限"
            and settings.primary_skill not in row["primary_candidates"]
        ):
            row["group"] = "outside"
            row["reason"] = f"没有+3{settings.primary_skill}"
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
        if row["socket_state"] in {"invalid", "ambiguous"}:
            row["group"] = "outside"
            row["reason"] = "职业专属副手最多2孔，当前孔数无效或冲突"
            groups["outside"].append(row)
            continue
        if row["socket_state"] == "unknown":
            if settings.socket_mode != "不限":
                row["group"] = "unknown"
                row["reason"] = "没有写当前孔数"
                groups["unknown"].append(row)
                continue
            row["effective_socket"] = "未写孔数"
        if row.get('socket_current') is not None and row['socket_current'] not in {0,2}:
            row['group']='outside';row['reason']='当前孔数不在本路线可筛范围';groups['outside'].append(row);continue
        if settings.socket_mode == "天然2孔" and row["socket_state"] != "natural2":
            row["group"] = "outside"
            row["reason"] = "不是天然2孔"
            groups["outside"].append(row)
            continue
        if (
            settings.socket_mode == "无孔/任务2孔"
            and row["socket_state"] not in {"empty", "task2"}
        ):
            row["group"] = "outside"
            row["reason"] = "不是无孔/任务2孔"
            groups["outside"].append(row)
            continue
        row["group"] = "matched"
        groups["matched"].append(row)

    import white_armor_attributes as armor_attrs
    armor_attrs.apply(groups, settings, ('defense', 'enhanced_defense', 'enhanced_durability'), family["bases"], derive=True, select_base=True)
    for rows in groups.values():
        rows.sort(key=lambda row: (
            0 if row.get("socket_state") == "natural2" else 1,
            float(row.get("price") or 0),
        ))
    return {
        "name": f"{family['name']}（核心技能试验版）",
        "route": f"DD373 白色底材 · {family['name']}",
        "pool_size": len(raw_rows),
        "groups": groups,
        "fetch_errors": [],
        "verification_required": False,
        "standardization": {
            "structured": sum(
                bool(row.get("primary_candidates"))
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
    settings: ClassOffhandQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    family = FAMILIES[settings.family]
    if settings.source == "sample":
        filenames = (
            ("offhand-class-market.json",)
            if settings.family == "warlock_book"
            else ("necro-class-offhand-market.json",)
        )
        rows: dict[str, dict] = {}
        for filename in filenames:
            path = ROOT / "runtime" / "base-research" / filename
            if not path.is_file():
                continue
            payload = json.loads(path.read_text(encoding="utf-8"))
            for row in payload.get("listings") or []:
                rows.setdefault(row.get("shop_number") or row["title"], row)
        return list(rows.values()), [], False, ""

    realm = core.realm_for(settings.season, settings.version, settings.mode)
    fetcher = core.Fetcher(
        min_interval=0.8,
        timeout=30,
        ttl=300,
        cache_dir=core.LOCAL_CACHE,
        opener=_cookie_opener(settings.cookie_header),
    )
    channel = core.Dd373Channel(fetcher)
    remote_sockets = (
        (2,) if settings.socket_mode == "天然2孔"
        else (0,) if settings.socket_mode == "无孔/任务2孔"
        else ()
    )
    attach_property = dd373_white_filters.filter_property(
        channel,
        type_id=WHITE_TYPE_ID,
        sub_type_id=family["sub_type_id"],
        realm=realm,
        sockets=remote_sockets,
        form=settings.form,
    )
    rows: dict[str, dict] = {}
    errors: list[str] = []
    for term in search_plan.terms(settings,family["search_terms"]):
        if cancelled and cancelled():
            break
        page = 1
        while settings.max_pages is None or page <= settings.max_pages:
            if cancelled and cancelled():
                break
            if progress:
                progress(f"抓取 {family['name']} · {term} 第 {page} 页…")
            try:
                result = channel.query(Query(
                    kind="keyword",
                    type_id=WHITE_TYPE_ID,
                    sub_type_id=family["sub_type_id"],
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
                return (
                    list(rows.values()),
                    errors,
                    True,
                    result.request_url,
                )
            if result.warning == core.WARNING_PARSE_BROKEN:
                errors.append(f"{term}：页面结构无法识别")
                break
            page_html = fetcher.fetch(result.request_url).html
            labels_by_shop = _dd373_card_labels(page_html)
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
    settings: ClassOffhandQuerySettings,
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
    if settings.source != 'sample':result['search_plan']=search_plan.describe(settings)
    result['cancelled']=bool(cancelled and cancelled())
    return result
