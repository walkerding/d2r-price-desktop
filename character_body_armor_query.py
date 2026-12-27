"""Cross-base query engine for tangible character body armor."""
from __future__ import annotations
import socket_evidence as socket_info

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import body_armor_query
import base_search_terms
import core
import dd373_white_filters
import helmet_base_logic
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
PAYLOAD = json.loads(
    (ROOT / "data" / "character_body_armor_bases_v1.json").read_text(
        encoding="utf-8"
    )
)
BASES = tuple(PAYLOAD["items"])
BASE_BY_CODE = {item["code"]: item for item in BASES}
RUNEWORD_NAMES = tuple(
    sorted(PAYLOAD.get("runeword_names") or (), key=len, reverse=True)
)

ALIASES = {
    base["code"]: tuple(dict.fromkeys((
        *base["aliases"],
        *body_armor_query.SELLER_BASE_ALIASES.get(base["name"], ()),
    )))
    for base in BASES
}
ALIASES["xtp"] = tuple(dict.fromkeys((
    *ALIASES["xtp"],
    "法师之铠",
    "法师铠甲",
    "法师铠",
)))
ENHANCED_DURABILITY = re.compile(
    r"(?<!\d)(\d{1,2})\s*[%％]?\s*(?:增强耐久|增加耐久|耐久|DUR)|"
    r"(?:增强耐久|增加耐久|DUR)\s*[:：+]?\s*(\d{1,2})",
    re.I,
)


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


def standardize_listing(raw: dict) -> dict:
    title = raw.get("title") or ""
    matched = _match_bases(title)
    if (
        len(matched) > 1
        and not body_armor_query.BUNDLE.search(title)
        and title.count("无形") < 2
    ):
        matched = matched[:1]
    base = BASE_BY_CODE[matched[0]] if matched else {}
    ethereal = bool(body_armor_query.ETHEREAL.search(title))
    material = bool(body_armor_query.MATERIAL.search(title))
    socket_state, sockets = body_armor_query._socket_state(title)
    if (
        base
        and socket_state in {"natural4", "task4"}
        and base["max_sockets"] < 4
    ):
        socket_state = "invalid"
        sockets = None
    enhanced_values = body_armor_query._numbers(
        body_armor_query.ENHANCED,
        title,
    )
    if not enhanced_values:
        enhanced_values = [
            int(value)
            for value in re.findall(r"(?<!\d)(\d{1,2})\s*有型", title)
        ]
    enhanced = [
        value for value in enhanced_values
        if 1 <= value <= helmet_base_logic.MAX_ENHANCED_DEFENSE
    ]
    enhanced_source = "explicit" if len(enhanced) == 1 else ""
    invalid_enhanced = [
        value for value in enhanced_values
        if value > helmet_base_logic.MAX_ENHANCED_DEFENSE
    ]
    final_defense = body_armor_query._numbers(
        body_armor_query.FINAL_DEFENSE,
        title,
    )
    durability_values = body_armor_query._numbers(
        ENHANCED_DURABILITY,
        title,
    )
    durability = (
        durability_values[0]
        if len(durability_values) == 1
        and 1 <= durability_values[0] <= 15
        else None
    )
    if "双15" in title:
        if not enhanced:
            enhanced = [15]
            enhanced_source = "double_15_shorthand"
        if durability is None:
            durability = 15
    defense = None
    defense_source = "missing"
    if body_armor_query.MULTIPLE_DEFENSE.search(title):
        defense_source = "ambiguous"
    elif len(final_defense) == 1:
        defense = final_defense[0]
        defense_source = "explicit"
    elif len(final_defense) > 1:
        defense_source = "ambiguous"
    elif len(enhanced) == 1 and base and not ethereal:
        defense = helmet_base_logic.defense_from_ed(
            base,
            enhanced[0],
            ethereal=False,
        )
        defense_source = "derived"
    elif len(invalid_enhanced) == 1 and base and not ethereal:
        likely = invalid_enhanced[0]
        if (
            base["defense_min"]
            <= likely
            <= (base["defense_max"] + 1) * 115 // 100
        ):
            defense = likely
            defense_source = "suspected_ed_typo"
    if defense is None and base and not ethereal:
        defense = body_armor_query._possible_contextual_defense(
            title,
            {
                **base,
                "defense_min_ethereal": base["defense_min"],
                "defense_max_ethereal_15ed": (
                    (base["defense_max"] + 1) * 115 // 100
                ),
            },
        )
        if defense is not None:
            defense_source = "contextual"
    tangible_maximum = (
        (base["defense_max"] + 1) * 115 // 100
        if base else 0
    )
    if (
        not enhanced
        and base
        and not ethereal
        and defense is not None
        and defense == tangible_maximum
    ):
        enhanced = [helmet_base_logic.MAX_ENHANCED_DEFENSE]
        enhanced_source = "inferred_from_max_defense"

    category = "candidate"
    reason = ""
    if body_armor_query._completed_runeword(title, bool(base)):
        category = "unrecognised"
        reason = "标题描述的是已经完成的符文之语"
    elif body_armor_query.BUNDLE.search(title) or len(matched) > 1:
        category = "bundle"
        reason = "标题包含赠品、多件或搭售"
    elif not base:
        category = "unrecognised"
        reason = "没有命中角色胸甲白名单"
    elif ethereal:
        category = "not_tangible"
        reason = "不是有形的角色胸甲"
    elif defense is not None and defense > tangible_maximum:
        category = "form_conflict"
        reason = "防御值超过该底材的有形15ED上限，疑似卖家漏写无形"
    if socket_state == "unknown" and base and not ethereal:
        socket_state = "implicit_empty"
        sockets = 0
    return {
        "module": "character_body_armor",
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "base": base.get("name") or "",
        "base_code": base.get("code") or "",
        "base_grade": base.get("grade") or "",
        "form": "无形" if ethereal else "有形" if material else "未写",
        "socket_state": socket_state,
        "sockets": sockets,
        "enhanced_defense": enhanced[0] if len(enhanced) == 1 else None,
        "enhanced_defense_source": enhanced_source,
        "enhanced_durability": durability,
        "defense": defense,
        "defense_source": defense_source,
        "required_strength": base.get("required_strength"),
        "max_sockets": base.get("max_sockets"),
    }


@dataclass(frozen=True)
class CharacterBodyArmorQuerySettings:
    source: str = "live"
    sockets: tuple[int, ...] = (0, 3, 4)
    defense: tuple[int, int] | None = None
    enhanced_defense: tuple[int, int] | None = None
    enhanced_durability: tuple[int, int] | None = None
    base_code: str = ""
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None
    socket_unrestricted: bool | None = None


def defense_bounds(base_code: str = "") -> tuple[int, int]:
    bases = [BASE_BY_CODE[base_code]] if base_code else list(BASES)
    if base_code and base_code not in BASE_BY_CODE:
        raise ValueError("未知角色胸甲底材。")
    return (
        min(base["defense_min"] for base in bases),
        max((base["defense_max"] + 1) * 115 // 100 for base in bases),
    )


def evaluate_rows(
    raw_rows: list[dict],
    settings: CharacterBodyArmorQuerySettings,
) -> dict:
    import item_capabilities as capabilities
    capability_family_codes = list(BASE_BY_CODE)
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'white', 'body')
    if not settings.sockets:
        raise ValueError("至少选择一种孔数。")
    if any(value not in {0, 3, 4} for value in settings.sockets):
        raise ValueError("角色胸甲只筛选0、3或4孔。")
    if settings.defense and settings.defense[0] > settings.defense[1]:
        raise ValueError("防御范围的低值不能大于高值。")
    if settings.enhanced_defense and settings.enhanced_defense != (0, 15):
        low, high = settings.enhanced_defense
        if low > high:
            raise ValueError("底材 ED 范围的低值不能大于高值。")
        if low < 0 or high > 15:
            raise ValueError("底材 ED 范围必须在0–15之间。")
    if settings.enhanced_durability and settings.enhanced_durability != (0, 15):
        low, high = settings.enhanced_durability
        if low > high:
            raise ValueError("增强耐久范围的低值不能大于高值。")
        if low < 0 or high > 15:
            raise ValueError("增强耐久范围必须在0–15之间。")
    if settings.base_code and settings.base_code not in BASE_BY_CODE:
        raise ValueError("未知角色胸甲底材。")
    if settings.defense:
        minimum, maximum = defense_bounds(settings.base_code)
        if settings.defense[0] < minimum or settings.defense[1] > maximum:
            raise ValueError(
                f"防御范围超出可能值：允许 {minimum}–{maximum}。"
            )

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
            group = (
                "outside" if row["category"] == "not_tangible"
                else "unknown" if row["category"] == "form_conflict"
                else row["category"]
            )
            row["group"] = group
            groups[group].append(row)
            continue
        if settings.socket_unrestricted is False and row.get('socket_evidence') in {'unknown','drilled_unknown'}:
            row['group']='unknown';row['reason']='孔数未注明，实际孔数待核';groups['unknown'].append(row);continue
        if row["socket_state"] in {"invalid", "ambiguous"}:
            row["group"] = "outside"
            row["reason"] = "当前孔数为1孔、2孔或无法确认"
            groups["outside"].append(row)
            continue
        socket_group=socket_info.group_count(row,settings,(3 if row['socket_state'] in {'natural3', 'task3'} else 0 if row['socket_state'] in {'empty', 'implicit_empty', 'task4'} else row['sockets']))
        if socket_group not in settings.sockets and not socket_info.passes_unknown(row,settings):
            row["group"] = "outside"
            row["reason"] = f"当前孔状态不在筛选范围：{socket_group}孔"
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
        if settings.defense:
            low, high = settings.defense
            if not low <= row["defense"] <= high:
                row["group"] = "outside"
                row["reason"] = (
                    f"防御 {row['defense']} 不在 {low}–{high}"
                )
                groups["outside"].append(row)
                continue
        if (
            settings.enhanced_defense
            and settings.enhanced_defense != (0, 15)
        ):
            if row["enhanced_defense"] is None:
                row["group"] = "unknown"
                row["reason"] = "没有写出唯一的底材 ED"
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
        if (
            settings.enhanced_durability
            and settings.enhanced_durability != (0, 15)
        ):
            if row["enhanced_durability"] is None:
                row["group"] = "unknown"
                row["reason"] = "没有写出唯一的增强耐久"
                groups["unknown"].append(row)
                continue
            low, high = settings.enhanced_durability
            if not low <= row["enhanced_durability"] <= high:
                row["group"] = "outside"
                row["reason"] = (
                    f"增强耐久 {row['enhanced_durability']}% "
                    f"不在 {low}–{high}%"
                )
                groups["outside"].append(row)
                continue
        row["group"] = "matched"
        groups["matched"].append(row)
    for rows in groups.values():
        rows.sort(key=lambda row: float(row.get("price") or 0))
    return {
        "name": "角色胸甲 · 有形",
        "route": "DD373 白色底材 · 角色胸甲",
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


def _combined_sample_rows() -> list[dict]:
    rows: dict[str, dict] = {}
    for filename in ("body-armor-market.json", "character-mage-plate.json"):
        payload = json.loads(
            (ROOT / "runtime" / "base-research" / filename).read_text(
                encoding="utf-8"
            )
        )
        for row in payload.get("listings") or []:
            rows.setdefault(row.get("shop_number") or row["title"], row)
    return list(rows.values())


def fetch_body_armor_pool(
    settings: CharacterBodyArmorQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        return _combined_sample_rows(), [], False, ""
    realm = core.realm_for(settings.season, settings.version, settings.mode)
    channel = core.Dd373Channel(core.Fetcher(
        min_interval=0.8,
        timeout=30,
        ttl=300,
        cache_dir=core.LOCAL_CACHE,
        opener=body_armor_query._cookie_opener(settings.cookie_header),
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
        form="有形",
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
        page = 1
        while (settings.max_pages is None or page <= settings.max_pages):
            if cancelled and cancelled():
                break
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
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{term} 第 {page} 页：{exc}")
                break
            if result.warning == core.WARNING_RATE_LIMITED:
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
    settings: CharacterBodyArmorQuerySettings,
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
