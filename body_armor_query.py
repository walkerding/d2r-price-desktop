"""Cross-base query engine for ethereal mercenary body armor."""
from __future__ import annotations
import socket_evidence as socket_info

import json
import re
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import base_search_terms
import core
import dd373_white_filters
import helmet_base_logic
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
PAYLOAD = json.loads(
    (ROOT / "data" / "body_armor_elite_bases_v1.json").read_text(
        encoding="utf-8"
    )
)
BASES = tuple(PAYLOAD["items"])
BASE_BY_CODE = {item["code"]: item for item in BASES}
RUNEWORD_NAMES = tuple(
    sorted(PAYLOAD.get("runeword_names") or (), key=len, reverse=True)
)

SELLER_BASE_ALIASES = {
    "圣甲虫壳": ("圣甲虫壳皮甲", "圣甲虫甲", "圣甲虫皮甲"),
    "地狱铸甲": ("地狱锻甲",),
    "大半身甲": ("巨型鳞铠胸甲", "鳞铠胸甲", "巨胸甲", "巨胸"),
    "深海巨妖之壳": (
        "海妖壳甲",
        "海怪之壳",
        "海妖之壳",
        "海妖战甲",
        "深海巨妖",
    ),
    "灰幕寿衣": ("灰暮寿衣", "灰幕"),
    "炎魔皮": ("炎魔皮板甲", "炎魔皮甲"),
    "统治者板甲": ("执政官铠甲", "统御者铠甲", "统御者板甲", "统治者铠甲"),
    "羊绒皮甲": ("绵羊毛皮甲", "钢线毛皮甲", "鋼線毛皮甲"),
    "覆铁甲": ("甲壳铠鳞甲",),
    "钻石甲": ("钻石锁子甲", "钻石锁甲"),
    "骨织甲": ("骸骨网甲", "骸骨鏈甲", "骸骨链甲"),
    "龙皮甲": ("古龙皮",),
    "暗影板甲": ("阴影铠甲",),
    "神圣铠甲": ("神圣盔甲",),
}
ALIASES = {
    base["code"]: tuple(dict.fromkeys((
        *base["aliases"],
        *SELLER_BASE_ALIASES.get(base["name"], ()),
    )))
    for base in BASES
}

SOCKET_NUMBER = r"[0-9一二三四五六七八九]"
ACTUAL_SOCKET = re.compile(
    rf"(?:天然|天生|已)?\s*({SOCKET_NUMBER})\s*孔|"
    rf"({SOCKET_NUMBER})\s*S(?![A-Za-z0-9])",
    re.I,
)
TASK_SOCKET = re.compile(
    rf"任务(?:必|直接)?(?:打孔)?\s*({SOCKET_NUMBER})\s*(?:孔|空|[sS])|"
    rf"可(?:打|堵|任务打)\s*({SOCKET_NUMBER})\s*(?:孔|空|[sS])|"
    rf"(?:打孔)(?:必|直接)?\s*({SOCKET_NUMBER})\s*(?:孔|空|[sS])",
    re.I,
)
EMPTY_SOCKET = re.compile(r"无孔|未打孔|没有孔|0\s*孔|光板")
ETHEREAL = re.compile(r"无形|非有形|ETH(?!\w)", re.I)
MATERIAL = re.compile(r"有型|有形", re.I)
ENHANCED = re.compile(
    r"(?<!\d)(\d{1,3})\s*[%％]?\s*(?:ED|增强防御|强化防御|增防)|"
    r"(?:增强|强化)\s*(\d{1,3})\s*(?:防御|防)",
    re.I,
)
FINAL_DEFENSE = re.compile(
    r"(\d{2,5})\s*[】\]]?\s*[a-zA-Z]?\s*(?:防|防御|def)(?![A-Za-z0-9])|"
    r"(?:防|防御)\s*[：:]?\s*(\d{2,5})",
    re.I,
)
MULTIPLE_DEFENSE = re.compile(
    r"\d{2,5}\s*[~～\-–—至到]\s*\d{2,5}\s*(?:防|防御)|"
    r"\d{2,5}(?:\s*[、,，/]\s*\d{2,5}){1,}\s*(?:防|防御)",
    re.I,
)
BUNDLE = re.compile(
    r"送|赠|打包|任选|自选|随便挑|或者|买一送一|"
    r"[①②③④⑤⑥⑦⑧⑨]|"
    r"拍\s*1\s*发\s*[2-9]|拍\s*[2-9]"
)
COMPLETED_RUNEWORD = re.compile(r"成品|已完成|已经做好|做好的")


def _number(value: str | None) -> int | None:
    if value is None:
        return None
    if value.isdigit():
        return int(value)
    return "一二三四五六七八九".index(value) + 1


def _numbers(pattern: re.Pattern[str], title: str) -> list[int]:
    result = []
    for match in pattern.finditer(title):
        value = next((part for part in match.groups() if part), None)
        parsed = _number(value)
        if parsed is not None:
            result.append(parsed)
    return sorted(set(result))


def _match_bases(title: str) -> list[str]:
    identity = re.split(r"关联|可换|也可|或者|比|类似|类同|和", title)[0]
    matches = []
    for code, aliases in ALIASES.items():
        positions = [
            identity.casefold().find(alias.casefold())
            for alias in aliases
            if alias.casefold() in identity.casefold()
        ]
        if positions:
            matches.append((min(positions), code))
    return [code for _position, code in sorted(matches)]


def _socket_state(title: str) -> tuple[str, int | None]:
    task_title = TASK_SOCKET.sub(" ", title)
    actual = _numbers(ACTUAL_SOCKET, task_title)
    if len(actual) == 1:
        value = actual[0]
        if value == 4:
            return "natural4", 4
        if value == 3:
            return "natural3", 3
        if value == 0:
            return "empty", 0
        return "invalid", value
    if len(actual) > 1:
        return "ambiguous", None
    task = _numbers(TASK_SOCKET, title)
    if task == [3]:
        return "task3", 0
    if task == [4]:
        return "task4", 0
    if EMPTY_SOCKET.search(title):
        return "empty", 0
    if re.search(r"已打孔|打了孔|带孔", title):
        return "ambiguous", None
    return "unknown", None


def _completed_runeword(title: str, has_base: bool) -> bool:
    if COMPLETED_RUNEWORD.search(title):
        return True
    if has_base or re.search(r"底材|材料|任务|可(?:打|堵)孔", title):
        return False
    prefix = title.lstrip("+ ").casefold()
    return any(prefix.startswith(name.casefold()) for name in RUNEWORD_NAMES)


def _possible_contextual_defense(
    title: str,
    base: dict,
) -> int | None:
    stripped = TASK_SOCKET.sub(" ", title)
    stripped = ACTUAL_SOCKET.sub(" ", stripped)
    stripped = ENHANCED.sub(" ", stripped)
    candidates = {
        int(value)
        for value in re.findall(r"(?<!\d)(\d{2,4})(?!\d)", stripped)
        if base["defense_min_ethereal"]
        <= int(value)
        <= base["defense_max_ethereal_15ed"]
    }
    return next(iter(candidates)) if len(candidates) == 1 else None


def standardize_listing(raw: dict) -> dict:
    title = raw.get("title") or ""
    matched = _match_bases(title)
    if (
        len(matched) > 1
        and not BUNDLE.search(title)
        and title.count("无形") < 2
    ):
        # Comparison wording such as “和执政官一样” can mention another base.
        # Keep the first concrete item unless the title really sells multiple.
        matched = matched[:1]
    base = BASE_BY_CODE[matched[0]] if matched else {}
    ethereal = bool(ETHEREAL.search(title))
    material = bool(MATERIAL.search(title))
    socket_state, sockets = _socket_state(title)
    enhanced_values = _numbers(ENHANCED, title)
    if not enhanced_values:
        enhanced_values = [
            int(value)
            for value in re.findall(r"(?<!\d)(\d{1,2})\s*无形", title)
        ]
    enhanced = [
        value for value in enhanced_values
        if 1 <= value <= helmet_base_logic.MAX_ENHANCED_DEFENSE
    ]
    invalid_enhanced = [
        value for value in enhanced_values
        if value > helmet_base_logic.MAX_ENHANCED_DEFENSE
    ]
    final_defense = _numbers(FINAL_DEFENSE, title)
    defense = None
    defense_source = "missing"
    if MULTIPLE_DEFENSE.search(title):
        defense_source = "ambiguous"
    elif len(final_defense) == 1:
        defense = final_defense[0]
        defense_source = "explicit"
    elif len(final_defense) > 1:
        defense_source = "ambiguous"
    elif len(enhanced) == 1 and base and ethereal:
        defense = helmet_base_logic.defense_from_ed(
            base,
            enhanced[0],
            ethereal=True,
        )
        defense_source = "derived"
    elif len(invalid_enhanced) == 1 and base and ethereal:
        likely = invalid_enhanced[0]
        if (
            base["defense_min_ethereal"]
            <= likely
            <= base["defense_max_ethereal_15ed"]
        ):
            defense = likely
            defense_source = "suspected_ed_typo"
    if defense is None and base and ethereal:
        defense = _possible_contextual_defense(title, base)
        if defense is not None:
            defense_source = "contextual"

    category = "candidate"
    reason = ""
    if _completed_runeword(title, bool(base)):
        category = "unrecognised"
        reason = "标题描述的是已经完成的符文之语"
    elif BUNDLE.search(title) or len(matched) > 1:
        category = "bundle"
        reason = "标题包含赠品、多件或搭售"
    elif not base:
        category = "unrecognised"
        reason = "没有命中精华胸甲白名单"
    elif not ethereal:
        category = "not_ethereal"
        reason = "不是明确的无形胸甲"
    if socket_state == "unknown" and ethereal and base:
        socket_state = "implicit_empty"
        sockets = 0
    return {
        "module": "mercenary_body_armor",
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "base": base.get("name") or "",
        "base_code": base.get("code") or "",
        "form": "无形" if ethereal else "有形" if material else "未写",
        "socket_state": socket_state,
        "sockets": sockets,
        "enhanced_defense": enhanced[0] if len(enhanced) == 1 else None,
        "invalid_enhanced_defense": (
            invalid_enhanced[0] if len(invalid_enhanced) == 1 else None
        ),
        "defense": defense,
        "defense_source": defense_source,
        "required_strength": base.get("required_strength_ethereal"),
        "required_strength_normal": base.get("required_strength"),
        "strength_over_200": bool(
            base and base["required_strength_ethereal"] > 200
        ),
    }


@dataclass(frozen=True)
class BodyArmorQuerySettings:
    source: str = "live"
    strength_mode: str = "不超过200"
    sockets: tuple[int, ...] = (0, 4)
    defense: tuple[int, int] | None = None
    enhanced_defense: tuple[int, int] | None = None
    base_code: str = ""
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None
    enhanced_durability: tuple[int, int] | None = None
    socket_unrestricted: bool | None = None


def defense_bounds(base_code: str = "") -> tuple[int, int]:
    bases = [BASE_BY_CODE[base_code]] if base_code else list(BASES)
    if base_code and base_code not in BASE_BY_CODE:
        raise ValueError("未知胸甲底材。")
    return (
        min(base["defense_min_ethereal"] for base in bases),
        max(base["defense_max_ethereal_15ed"] for base in bases),
    )


def evaluate_rows(
    raw_rows: list[dict],
    settings: BodyArmorQuerySettings,
) -> dict:
    import item_capabilities as capabilities
    capability_family_codes = list(BASE_BY_CODE)
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'white', 'body')
    if settings.strength_mode not in {"不超过200", "包含高力量", "仅高力量"}:
        raise ValueError("未知力量筛选。")
    if not settings.sockets:
        raise ValueError("至少选择一种孔数。")
    if any(value not in {0, 3, 4} for value in settings.sockets):
        raise ValueError("孔数只能是0、3或4。")
    if settings.defense and settings.defense[0] > settings.defense[1]:
        raise ValueError("防御范围的低值不能大于高值。")
    if settings.base_code and settings.base_code not in BASE_BY_CODE:
        raise ValueError("未知胸甲底材。")
    if settings.defense:
        minimum, maximum = defense_bounds(settings.base_code)
        if settings.defense[0] < minimum or settings.defense[1] > maximum:
            raise ValueError(
                f"防御范围超出可能值：允许 {minimum}–{maximum}。"
            )
    if settings.enhanced_defense:
        low, high = settings.enhanced_defense
        if low > high or low < 0 or high > 15:
            raise ValueError("底材 ED 范围必须在0–15之间且低值不大于高值。")

    groups = {
        "matched": [],
        "outside": [],
        "unknown": [],
        "unrecognised": [],
        "blind": [],
        "bundle": [],
        "over": [],
    }
    pool = 0
    for raw in raw_rows:
        row = standardize_listing(raw)
        socket_info.enrich(row,raw,'category')
        capabilities.flag_impossible_row(row, 'category', capability_family_codes, 'white', 'body')
        if settings.base_code and row["base_code"] != settings.base_code:
            continue
        pool += 1
        if row["category"] != "candidate":
            group = "outside" if row["category"] == "not_ethereal" else row["category"]
            row["group"] = group
            groups[group].append(row)
            continue
        if settings.strength_mode == "不超过200" and row["strength_over_200"]:
            row["group"] = "outside"
            row["reason"] = "无形力量需求超过200"
            groups["outside"].append(row)
            continue
        if settings.strength_mode == "仅高力量" and not row["strength_over_200"]:
            row["group"] = "outside"
            row["reason"] = "无形力量需求不超过200"
            groups["outside"].append(row)
            continue
        if settings.socket_unrestricted is False and row.get('socket_evidence') in {'unknown','drilled_unknown'}:
            row['group']='unknown';row['reason']='孔数未注明，实际孔数待核';groups['unknown'].append(row);continue
        if row["socket_state"] == "unknown" and not socket_info.passes_unknown(row,settings):
            row["group"] = "unknown"
            row["reason"] = "没有写当前孔数"
            groups["unknown"].append(row)
            continue
        if row["socket_state"] in {"invalid", "ambiguous"}:
            row["group"] = "outside"
            row["reason"] = "当前孔数不是有效的0、3或4孔"
            groups["outside"].append(row)
            continue
        socket_group=socket_info.group_count(row,settings,(3 if row['socket_state'] == 'task3' else 0 if row['socket_state'] in {'empty', 'implicit_empty', 'task4'} else row['sockets']))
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
        if row["defense"] is None:
            row["group"] = "unknown"
            row["reason"] = (
                "标题包含多个不一致的防御值"
                if row["defense_source"] == "ambiguous"
                else "没有解析出唯一的最终防御值"
            )
            groups["unknown"].append(row)
            continue
        if socket_group not in settings.sockets and not socket_info.passes_unknown(row,settings):
            row["group"] = "outside"
            row["reason"] = f"当前孔状态不在筛选范围：{socket_group}孔"
            groups["outside"].append(row)
            continue
        if settings.defense:
            low, high = settings.defense
            if not low <= row["defense"] <= high:
                row["group"] = "outside"
                row["reason"] = (
                    f"防御 {row['defense']} 不在 {low}–{high}"
                )
                groups["outside"].append(row)
                continue
        row["group"] = "matched"
        groups["matched"].append(row)

    import white_armor_attributes as armor_attrs
    armor_attrs.apply(groups, settings, ('enhanced_durability',), BASES, derive=False, select_base=False)
    for rows in groups.values():
        rows.sort(key=lambda row: float(row.get("price") or 0))
    return {
        "name": "佣兵胸甲 · 无形精华",
        "route": "DD373 白色底材 · 胸甲",
        "pool_size": pool,
        "groups": groups,
        "fetch_errors": [],
        "verification_required": False,
        "standardization": {
            "structured": sum(
                bool(row["base"]) for rows in groups.values() for row in rows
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


def fetch_body_armor_pool(
    settings: BodyArmorQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        payload = json.loads(
            (
                ROOT / "runtime" / "base-research" / "body-armor-market.json"
            ).read_text(encoding="utf-8")
        )
        return payload.get("listings") or [], [], False, ""

    realm = core.realm_for(settings.season, settings.version, settings.mode)
    channel = core.Dd373Channel(core.Fetcher(
        min_interval=0.8,
        timeout=30,
        ttl=300,
        cache_dir=core.LOCAL_CACHE,
        opener=_cookie_opener(settings.cookie_header),
    ))
    selected = (
        [BASE_BY_CODE[settings.base_code]]
        if settings.base_code
        else list(BASES)
    )
    rows: dict[str, dict] = {}
    errors: list[str] = []
    attach_property = dd373_white_filters.filter_property(
        channel,
        type_id="tk989m",
        sub_type_id="xc6g89",
        realm=realm,
        form="无形",
        sockets=settings.sockets,
    )
    terms = base_search_terms.terms_for_bases(selected, ALIASES)
    terms_to_base = {
        term: base
        for base in selected
        for term in base_search_terms.terms_for_base(
            base,
            *ALIASES.get(base["code"], ()),
        )
    }
    for term in terms:
        base = terms_to_base[term]
        if cancelled and cancelled():
            break
        page = 1
        while settings.max_pages is None or page <= settings.max_pages:
            if progress:
                progress(
                    f"抓取 {base['name']} · {term} 第 {page} 页…"
                )
            try:
                result = channel.query(Query(
                    kind="keyword",
                    type_id="tk989m",
                    sub_type_id="xc6g89",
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


def run_query(
    settings: BodyArmorQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    import item_capabilities as capabilities
    capability_family_codes = list(BASE_BY_CODE)
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'white', 'body')
    evaluate_rows([], settings)
    raw, errors, verification, verification_url = fetch_body_armor_pool(
        settings,
        progress,
        cancelled,
    )
    result = evaluate_rows(raw, settings)
    result["fetch_errors"] = errors
    result["verification_required"] = verification
    result["verification_url"] = verification_url
    return result
