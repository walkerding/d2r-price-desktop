"""Blue magic body armor and shield query."""
from __future__ import annotations
import socket_evidence as socket_info

import affix_rules as rules
import blue_accessory_query

import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import body_armor_query
import core
import offhand_shield_query
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
TYPE_ID = "w7rwe3"
SUB_TYPE_IDS = {
    "body": "upgr43",
    "shield": "03rsu7",
}
FAMILY_LABELS = {
    "body": "蓝色魔法胸甲",
    "shield": "蓝色魔法盾牌",
}
PAYLOAD = json.loads(
    (ROOT / "data" / "blue_armor_affixes_v1.json").read_text(
        encoding="utf-8"
    )
)
AFFIXES = tuple(PAYLOAD["affixes"])

BODY_BASES = tuple(body_armor_query.BASES)
SHIELD_BASES = (
    offhand_shield_query.MONARCH_BASE,
    *offhand_shield_query.ELITE_PALADIN_BASES,
)
BASES = {
    "body": BODY_BASES,
    "shield": SHIELD_BASES,
}
BASE_ALIASES = {
    "body": body_armor_query.ALIASES,
    "shield": {
        "uit": offhand_shield_query.MONARCH_ALIASES,
        **offhand_shield_query.PALADIN_ALIASES,
    },
}
BODY_EXTRA_ALIASES = {
    "utp": ("AP甲", "AP甲底材", "AP"),
    "ula": ("甲虫壳", "虫壳"),
    "uui": ("灰幕",),
}
BASE_ALIASES["body"] = {
    code: tuple(dict.fromkeys((
        *aliases,
        *BODY_EXTRA_ALIASES.get(code, ()),
    )))
    for code, aliases in BASE_ALIASES["body"].items()
}
BASE_BY_FAMILY_CODE = {
    family: {base["code"]: base for base in bases}
    for family, bases in BASES.items()
}
STAT_GROUPS = {
    "body": {
        "核心词条": ("life", "fhr", "requirements_reduction"),
        "减伤与防御": (
            "damage_reduction", "magic_damage_reduction",
            "poison_length_reduction",
        ),
        "其他词条": (
            "mana", "strength", "dexterity", "poison_resistance",
        ),
    },
    "shield": {
        "技能词条": (),
        "核心词条": (
            "life", "block_chance", "faster_block",
            "all_resistance",
        ),
        "减伤与防御": (
            "damage_reduction", "magic_damage_reduction",
            "poison_length_reduction",
        ),
        "其他词条": ("requirements_reduction", "mana", "strength"),
    },
}
PRIMARY_SEARCH_TERMS = {
    "life": ("生命", "血甲"),
    "fhr": ("打击恢复", "FHR"),
    "defense": ("防御", "防"),
    "block_chance": ("格挡几率", "偏向"),
    "faster_block": ("快速格挡", "快格"),
    "all_resistance": ("全抗", "所有抗性"),
    "poison_resistance": ("毒抗", "毒素抗性"),
    "damage_reduction": ("物免", "DR"),
    "magic_damage_reduction": ("魔伤降低", "MDR"),
    "poison_length_reduction": ("毒缩", "PLR"),
    "requirements_reduction": ("减需", "需求降低"),
    "mana": ("法力", "Mana"),
    "strength": ("力量", "STR"),
    "dexterity": ("敏捷", "DEX"),
}
SPACE = re.compile(r"\s+")
BUNDLE = re.compile(
    r"送|赠|打包|任选|自选|一起出|整套|买一送一|"
    r"(?:[1-9]\d+|[2-9]|[两二三四五六七八九十百千]+)\s*"
    r"(?:件|套|个|页)|"
    r"拍\s*(?:[1-9一二三四五六七八九十])\s*发\s*"
    r"(?:[2-9二三四五六七八九十]|多)"
)
SERVICE = re.compile(r"代练|代做|教学|教程|陪玩", re.I)
BLIND = re.compile(r"未鉴定|未辨识|未辩识|盲盒|随机发", re.I)
SET_OR_UNIQUE_HINTS = re.compile(
    r"塔拉夏|娜塔亚|马维娜|霍拉松|不朽之王|格瑞斯华尔德|"
    r"维达拉|撒壁|塔格奥|手掌的安置|运气守护|"
    r"风暴之盾|精神盾|流亡盾|凤凰盾|梦境盾",
    re.I,
)
SOCKET_NUMBER = r"[0-9一二三四五六七八九]"
ACTUAL_SOCKET = re.compile(
    rf"(?<!\d)({SOCKET_NUMBER})\s*(?:孔|镶孔|个孔)|"
    rf"({SOCKET_NUMBER})\s*S(?![A-Za-z0-9])|"
    rf"({SOCKET_NUMBER})\s*[sS]\b",
    re.I,
)
FINAL_DEFENSE = re.compile(
    r"(?<!\d)(\d{2,5})\s*[】\]]?\s*(?:点)?\s*(?:防|防御|def)"
    r"(?![A-Za-z0-9])|"
    r"(?:防|防御)(?:值)?\s*[：:]?\s*(\d{2,5})(?!\d)",
    re.I,
)
ASSOCIATION = re.compile(r"关联|可换|也可|或者|或换|比|类似|类同|参考")


def family_label(family: str) -> str:
    try:
        return FAMILY_LABELS[family]
    except KeyError as exc:
        raise ValueError(f"未知蓝色装备类别：{family}") from exc


def _number(value: str | None) -> int | None:
    if value is None:
        return None
    if value.isdigit():
        return int(value)
    if value == "两":
        return 2
    return "一二三四五六七八九".index(value) + 1


def _identity(title: str) -> str:
    return ASSOCIATION.split(title, maxsplit=1)[0]


def _match_bases(title: str, family: str) -> list[str]:
    identity = _identity(title).casefold()
    matches = []
    for code, aliases in BASE_ALIASES[family].items():
        positions = [
            identity.find(alias.casefold())
            for alias in aliases
            if alias.casefold() in identity
        ]
        if positions:
            matches.append((min(positions), code))
    return [code for _position, code in sorted(matches)]


def _socket_value(title: str) -> int | None:
    values = [
        value
        for match in ACTUAL_SOCKET.finditer(title)
        for value in [_number(next(
            (part for part in match.groups() if part is not None),
            None,
        ))]
        if value is not None
    ]
    if values:
        return max(values)
    if re.search(r"珠宝匠|Jeweler", title, re.I):
        return 4
    if re.search(r"工匠|Artificer", title, re.I):
        return 3
    if re.search(r"无孔|未打孔|0孔|光板", title, re.I):
        return 0
    return None


def _defense_value(title: str) -> int | None:
    match = FINAL_DEFENSE.search(title)
    if not match:
        return None
    value = match.group(1) or match.group(2)
    return int(value) if value else None


def _labelled_number(
    title: str,
    aliases: tuple[str, ...],
    *,
    allow_label_first: bool = True,
) -> int | None:
    labels = "|".join(map(re.escape, aliases))
    patterns = [
        rf"(?<!\d)(\d{{1,3}})\s*[%％]?\s*满?\s*(?:{labels})",
    ]
    if allow_label_first:
        patterns.append(
            rf"(?:{labels})\s*[:：+]?\s*(\d{{1,3}})(?!\d)"
        )
    for pattern in patterns:
        match = re.search(pattern, title, re.I)
        if match:
            return int(match.group(1))
    return None


def _stat_definition(row: dict, family: str) -> dict:
    minimum, maximum = row["ranges"][family]
    return {
        **row,
        "kind": "stat",
        "minimum": minimum,
        "maximum": maximum,
    }


def _stat_values(title: str, family: str) -> dict[str, int]:
    values = {}
    for row in AFFIXES:
        if family not in row["ranges"] or row["key"] in {
            "sockets", "defense",
        }:
            continue
        value = _labelled_number(
            title,
            tuple(row.get("aliases") or (row["label"],)),
            allow_label_first=row["key"] != "life",
        )
        if value is None:
            if row["key"] == "block_chance" and re.search(
                r"偏向|偏折|偏斜", title
            ):
                value = 20
            elif row["key"] == "faster_block" and re.search(
                r"偏向|偏折|偏斜", title
            ):
                value = 30
        definition = _stat_definition(row, family)
        if (
            value is not None
            and definition["minimum"] <= value <= definition["maximum"]
        ):
            values[row["key"]] = value
    if "all_resistance" not in values and family == "shield":
        match = re.search(r"(?<!\d)(\d{1,2})\s*(?:全抗|所有抗性|四抗)", title)
        if match and 0 <= int(match.group(1)) <= 45:
            values["all_resistance"] = int(match.group(1))
    return values


def affix_definition(key: str, family: str) -> dict:
    if family == "shield" and key in rules.SHIELD:
        return blue_accessory_query.affix_definition(key, "amulet")
    for row in AFFIXES:
        if row["key"] == key and family in row["ranges"]:
            return _stat_definition(row, family)
    raise ValueError(f"未知蓝色装备词条：{family}/{key}")


def affixes_for_category(family: str, category: str) -> tuple[dict, ...]:
    if family == "shield" and category == "技能词条":
        return tuple(affix_definition(k, family) for k in sorted(rules.SHIELD))
    return tuple(
        _stat_definition(row, family)
        for key in STAT_GROUPS[family].get(category, ())
        for row in AFFIXES
        if row["key"] == key and family in row["ranges"]
    )


def base_options(family: str) -> tuple[dict, ...]:
    return BASES[family]


def standardize_listing(raw: dict, family: str) -> dict:
    title = raw.get("title") or ""
    bases = _match_bases(title, family)
    base_code = bases[0] if len(bases) == 1 else ""
    base = BASE_BY_FAMILY_CODE[family].get(base_code, {})
    sockets = _socket_value(title)
    defense = _defense_value(title)
    values = _stat_values(title, family)
    if family == "shield":
        trees, classes = rules.filter_hits(blue_accessory_query._skill_hits(title),
                                           blue_accessory_query._class_hits(title), rules.SHIELD, 3)
        values.update({k:v for k,v in {**trees, **classes}.items() if v is not None})
    category = "candidate"
    reason = ""
    if SERVICE.search(title):
        category = "unrecognised"
        reason = "标题属于代练或服务"
    elif SET_OR_UNIQUE_HINTS.search(title):
        category = "unrecognised"
        reason = "这是暗金、套装或成品符文之语"
    elif BUNDLE.search(title):
        category = "bundle"
        reason = "标题包含多件、赠送、自选或整套"
    elif BLIND.search(title):
        category = "blind"
        reason = "未鉴定或随机发货"
    elif not base and not values and sockets is None:
        category = "unrecognised"
        reason = "没有识别出蓝色装备底材或词条"
    return {
        "module": "blue_armor",
        "family": family,
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "base": base.get("name", ""),
        "base_code": base_code,
        "base_grade": base.get("grade", ""),
        "form": "无形" if re.search(r"无形|ETH", title, re.I) else "有形",
        "sockets": sockets,
        "defense": defense,
        "values": values,
    }


@dataclass(frozen=True)
class BlueArmorCondition:
    key: str
    minimum: int
    maximum: int


@dataclass(frozen=True)
class BlueArmorQuerySettings:
    family: str = "body"
    base_code: str = ""
    form: str = ""
    sockets: int | None = None
    defense_min: int | None = None
    defense_max: int | None = None
    source: str = "live"
    conditions: tuple[BlueArmorCondition, ...] = ()
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None


def evaluate_rows(
    raw_rows: list[dict],
    settings: BlueArmorQuerySettings,
) -> dict:
    import item_capabilities as capabilities
    capability_family_codes = list([b["code"] for b in BASES.get(settings.family,())])
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'blue', '')
    if settings.family not in FAMILY_LABELS:
        raise ValueError(f"未知蓝色装备类别：{settings.family}")
    if settings.base_code and settings.base_code not in BASE_BY_FAMILY_CODE[settings.family]:
        raise ValueError("所选底材不属于当前蓝色装备类别。")
    if len(settings.conditions) > 2:
        raise ValueError("蓝色魔法装备最多只能组合2条词缀。")
    rules.check_prefixes([c.key for c in settings.conditions if c.key in rules.SHIELD], rules.SHIELD)
    seen = set()
    for condition in settings.conditions:
        definition = affix_definition(condition.key, settings.family)
        if condition.key in seen:
            raise ValueError(f"词条重复：{definition['label']}")
        seen.add(condition.key)
        if condition.minimum > condition.maximum:
            raise ValueError(f"{definition['label']}低值不能大于高值。")
        if (
            condition.minimum < definition["minimum"]
            or condition.maximum > definition["maximum"]
        ):
            raise ValueError(
                f"{definition['label']}范围必须在"
                f"{definition['minimum']}–{definition['maximum']}之间。"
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
    for raw in raw_rows:
        row = standardize_listing(raw, settings.family)
        socket_info.enrich(row,raw,'category')
        capabilities.flag_impossible_row(row, 'category', capability_family_codes, 'blue', '')
        if row["category"] != "candidate":
            row["group"] = row["category"]
            groups[row["category"]].append(row)
            continue
        failed = False
        if settings.form and row["form"] != settings.form:
            row["group"] = "outside"
            row["reason"] = "形态不符合"
            failed = True
        if not failed and settings.base_code:
            if not row["base_code"]:
                row["group"] = "unknown"
                row["reason"] = "没有识别出底材"
                groups["unknown"].append(row)
                failed = True
            elif row["base_code"] != settings.base_code:
                row["group"] = "outside"
                row["reason"] = "不是指定底材"
                groups["outside"].append(row)
                failed = True
        if not failed and settings.sockets is not None:
            if row["sockets"] is None:
                row["group"] = "unknown"
                row["reason"] = "没有写出孔数"
                groups["unknown"].append(row)
                failed = True
            elif row["sockets"] != settings.sockets:
                row["group"] = "outside"
                row["reason"] = "孔数不符合"
                groups["outside"].append(row)
                failed = True
        if not failed and (
            settings.defense_min is not None
            or settings.defense_max is not None
        ):
            low = settings.defense_min or 0
            high = settings.defense_max or 9999
            if row["defense"] is None:
                row["group"] = "unknown"
                row["reason"] = "没有写出防御"
                groups["unknown"].append(row)
                failed = True
            elif not low <= row["defense"] <= high:
                row["group"] = "outside"
                row["reason"] = "防御不在指定范围"
                groups["outside"].append(row)
                failed = True
        if failed:
            continue
        for condition in settings.conditions:
            definition = affix_definition(condition.key, settings.family)
            value = row["values"].get(condition.key)
            if value is None:
                row["group"] = "unknown"
                row["reason"] = f"没有写出{definition['label']}"
                groups["unknown"].append(row)
                failed = True
                break
            if not condition.minimum <= value <= condition.maximum:
                row["group"] = "outside"
                row["reason"] = (
                    f"{definition['label']} {value} 不在 "
                    f"{condition.minimum}–{condition.maximum}"
                )
                groups["outside"].append(row)
                failed = True
                break
        if failed:
            continue
        row["group"] = "matched"
        groups["matched"].append(row)
    for rows in groups.values():
        rows.sort(key=lambda row: float(row.get("price") or 0))
    return {
        "name": family_label(settings.family),
        "route": (
            "DD373 魔法装备&饰品 · "
            + ("衣服" if settings.family == "body" else "盾牌")
        ),
        "pool_size": len(raw_rows),
        "groups": groups,
        "fetch_errors": [],
        "verification_required": False,
        "standardization": {
            "structured": sum(
                bool(row.get("base"))
                or bool(row.get("values"))
                or row.get("sockets") is not None
                for rows in groups.values()
                for row in rows
            ),
            "counts": {"conflict": 0},
        },
    }


def search_terms(settings: BlueArmorQuerySettings) -> tuple[str | None, ...]:
    if settings.conditions:
        definition = affix_definition(
            settings.conditions[0].key,
            settings.family,
        )
        return PRIMARY_SEARCH_TERMS.get(
            definition["key"],
            tuple(definition.get("aliases") or (definition["label"],))[:2],
        )
    if settings.base_code:
        return tuple(
            BASE_ALIASES[settings.family][settings.base_code][:2]
        )
    return (None,)


def _cookie_opener(cookie_header: str):
    def opener(request, timeout):
        if cookie_header:
            request.add_unredirected_header("Cookie", cookie_header)
        return urllib.request.urlopen(request, timeout=timeout)
    return opener


def fetch_pool(
    settings: BlueArmorQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        filename = {
            "body": "blue-body-armor-market-nonseason.json",
            "shield": "blue-shield-market-nonseason.json",
        }[settings.family]
        path = ROOT / "runtime" / "charm-research" / filename
        return (
            json.loads(path.read_text(encoding="utf-8")).get("listings", []),
            [],
            False,
            "",
        )
    realm = core.realm_for(
        settings.season or core.default_realm().season,
        settings.version or "术士君临",
        settings.mode or "普通",
    )
    channel = core.Dd373Channel(core.Fetcher(
        min_interval=0.8,
        timeout=30,
        ttl=300,
        cache_dir=core.LOCAL_CACHE,
        opener=_cookie_opener(settings.cookie_header),
    ))
    rows: dict[str, dict] = {}
    errors = []
    terms = list(search_terms(settings))
    for index, term in enumerate(terms):
        page = 1
        while settings.max_pages is None or page <= settings.max_pages:
            if cancelled and cancelled():
                break
            if progress:
                progress(
                    f"抓取{family_label(settings.family)} · "
                    f"{term or '完整分类'} 第 {page} 页…"
                )
            try:
                result = channel.query(Query(
                    kind="keyword" if term else "category",
                    type_id=TYPE_ID,
                    sub_type_id=SUB_TYPE_IDS[settings.family],
                    realm=realm,
                    keyword=term,
                    page=page,
                    order="price",
                ))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{term or '完整分类'} 第 {page} 页：{exc}")
                break
            if result.warning == core.WARNING_RATE_LIMITED:
                errors.append("DD373 返回了人机验证/WAF 页面")
                return list(rows.values()), errors, True, result.request_url
            if result.warning == core.WARNING_PARSE_BROKEN:
                errors.append(f"{term or '完整分类'}：页面结构无法识别")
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
        if index == len(terms) - 1 and term is not None and not rows:
            terms.append(None)
    return list(rows.values()), errors, False, ""


def run_query(
    settings: BlueArmorQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    import item_capabilities as capabilities
    capability_family_codes = list([b["code"] for b in BASES.get(settings.family,())])
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'blue', '')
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
    return result
