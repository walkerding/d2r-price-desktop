"""Blue magic jewel query."""
from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import core
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
TYPE_ID = "hpehn7"
SUB_TYPE_ID = "qdwgvw"
PAYLOAD = json.loads(
    (ROOT / "data" / "blue_jewel_affixes_v1.json").read_text(
        encoding="utf-8"
    )
)
AFFIXES = tuple(PAYLOAD["affixes"])
AFFIX_BY_KEY = {
    row["key"]: {**row, "kind": "stat"}
    for row in AFFIXES
}
EXTRA_COMPONENTS = {
    "demon_damage": {
        "key": "demon_damage",
        "label": "恶魔伤害",
        "minimum": 0,
        "maximum": 40,
        "aliases": [
            "对恶魔伤害", "对恶魔的伤害", "恶魔伤害", "恶魔伤",
        ],
    },
    "demon_attack_rating": {
        "key": "demon_attack_rating",
        "label": "恶魔准确率",
        "minimum": 0,
        "maximum": 50,
        "aliases": [
            "对恶魔准确率", "对恶魔的命中", "恶魔准确率",
            "恶魔准确", "恶魔命中",
        ],
    },
    "undead_damage": {
        "key": "undead_damage",
        "label": "不死伤害",
        "minimum": 0,
        "maximum": 50,
        "aliases": [
            "对不死伤害", "对不死生物的伤害", "对亡灵的伤害",
            "不死伤害", "亡灵伤害",
        ],
    },
    "undead_attack_rating": {
        "key": "undead_attack_rating",
        "label": "不死准确率",
        "minimum": 0,
        "maximum": 50,
        "aliases": [
            "对不死准确率", "对不死生物的准确率",
            "对亡灵的命中", "不死准确率", "不死准确",
            "亡灵命中",
        ],
    },
}
COMPOSITE_AFFIXES = {
    "demon_damage_ar": {
        "key": "demon_damage_ar",
        "label": "恶魔伤害与恶魔准确率",
        "kind": "composite",
        "minimum": 0,
        "maximum": 40,
        "components": ("demon_damage", "demon_attack_rating"),
        "search_terms": ("恶魔",),
    },
    "undead_damage_ar": {
        "key": "undead_damage_ar",
        "label": "不死伤害与不死准确率",
        "kind": "composite",
        "minimum": 0,
        "maximum": 50,
        "components": ("undead_damage", "undead_attack_rating"),
        "search_terms": ("不死", "亡灵"),
    },
}
AFFIX_BY_KEY.update(EXTRA_COMPONENTS)
AFFIX_BY_KEY.update(COMPOSITE_AFFIXES)
AFFIX_GROUPS = {
    "核心词条": (
        "enhanced_damage", "ias", "max_damage", "attack_rating",
        "demon_damage_ar", "undead_damage_ar", "min_damage",
    ),
    "属性与恢复": (
        "life", "mana", "energy", "strength", "dexterity",
    ),
    "抗性与防御": (
        "all_resistance", "lightning_resistance",
        "fire_resistance", "cold_resistance",
        "poison_resistance", "defense", "fhr",
    ),
    "其他词条": (
        "magic_find", "gold_find", "damage_to_mana", "mana_after_kill",
        "requirements_reduction", "fire_damage",
        "cold_damage", "lightning_damage", "poison_damage",
    ),
}
PRIMARY_SEARCH_TERMS = {
    "enhanced_damage": ("ED", "增强伤害", "伤害强化", "增伤"),
    "ias": ("攻速", "IAS", "提速", "狂热"),
    "max_damage": ("最大伤害", "最大", "MAX"),
    "attack_rating": ("命中", "准确", "AR"),
    "demon_damage_ar": ("恶魔",),
    "undead_damage_ar": ("不死", "亡灵"),
    "min_damage": ("最小伤害", "MIN"),
    "life": ("生命",),
    "mana": ("法力",),
    "strength": ("力量",),
    "dexterity": ("敏捷",),
    "all_resistance": ("全抗", "所有抗性"),
    "fhr": ("打击恢复", "打回", "FHR"),
    "magic_find": ("MF", "打宝"),
    "mana_after_kill": ("击杀后回蓝", "击杀回蓝", "回蓝", "EK"),
}

SPACE = re.compile(r"\s+")
BUNDLE = re.compile(
    r"送|赠|打包|任选|自选|一起|套装|"
    r"(?:[1-9]\d+|[2-9]|[两二三四五六七八九十百千]+|多|几)\s*"
    r"(?:颗|个|套|车|页)|一车|"
    r"拍\s*(?:[1-9一二三四五六七八九十])\s*发\s*"
    r"(?:[2-9二三四五六七八九十]|多)"
)
SERVICE = re.compile(r"代练|代做|教学|教程|陪玩|手工项链材料", re.I)
CRAFT_MATERIAL = re.compile(
    r"洗衣粉|垃圾[珠豬猪]|垃圾珠宝|废珠宝|杂珠宝|洗货珠宝|"
    r"洗装备珠宝|手工珠宝|手工用垃圾珠宝|合成用珠宝|"
    r"未(?:辨|鉴)定.{0,8}(?:珠宝|蓝珠)|耗材|材料|"
    r"(?:1[0-9]{2}|[二三四五六七八九十百]+)\s*一车",
    re.I,
)
UNIQUE_FACET = re.compile(
    r"彩虹刻面|彩虹魔石|新(?:火|冰|电|毒|物理|魔法)珠(?!宝)|"
    r"(?<!怒)(?:火|冰|电|毒|物理|魔法)珠(?!宝)",
    re.I,
)
STAT_HINT = re.compile(
    r"强化伤害|增强伤害|伤害强化|增伤|\bED\b|攻击速度|攻速|"
    r"\bIAS\b|提速|最大伤害|最大伤|最大|\bMAX\b|最小伤害|"
    r"最小伤|最小|\bMIN\b|准确率|准确|命中|\bAR\b|生命|法力|"
    r"精力|能量|力量|敏捷|全抗|所有抗性|四抗|抗性|防御|"
    r"打击恢复|打回|\bFHR\b|\bMF\b|打宝|金币|打钱|"
    r"伤害转化为法力|需求降低|恶魔|不死|亡灵|火焰伤害|"
    r"冰冷伤害|冰霜伤害|闪电伤害|电系伤害|毒素伤害",
    re.I,
)
PLAIN_DAMAGE = re.compile(
    r"(?<!\d)(\d{1,3})\s*[%％]?\s*满?\s*"
    r"(?:提升|增加)?(?:强化|增强)?伤害(?:珠|珠宝)?"
)


def _compact(text: str) -> str:
    return SPACE.sub("", text or "")


def _labelled_number(title: str, aliases: tuple[str, ...]) -> int | None:
    labels = "|".join(map(re.escape, aliases))
    for pattern in (
        rf"(?<!\d)(\d{{1,3}})\s*[%％]?\s*满?\s*"
        rf"(?:提升|增加)?\s*(?:{labels})",
        rf"(?:{labels})\s*(?:提升|增加)?\s*"
        rf"[:：+]?\s*(\d{{1,3}})(?!\d)",
    ):
        match = re.search(pattern, title, re.I)
        if match:
            return int(match.group(1))
    return None


def _values(title: str) -> dict[str, int]:
    values = {}
    for row in (*AFFIXES, *EXTRA_COMPONENTS.values()):
        value = _labelled_number(
            title,
            tuple(row.get("aliases") or (row["label"],)),
        )
        if (
            value is not None
            and row["minimum"] <= value <= row["maximum"]
        ):
            values[row["key"]] = value
    if "恶魔" in title:
        numbers = [
            int(value)
            for value in re.findall(r"(?<!\d)(\d{1,2})(?!\d)", title)
            if 25 <= int(value) <= 50
        ]
        if len(numbers) >= 2:
            values.setdefault("demon_damage", numbers[0])
            values.setdefault("demon_attack_rating", numbers[1])
    if "伤害" in title and "enhanced_damage" not in values:
        match = PLAIN_DAMAGE.search(title)
        if match:
            value = int(match.group(1))
            if 0 <= value <= 40:
                values["enhanced_damage"] = value
    return values


def affix_definition(key: str) -> dict:
    try:
        return AFFIX_BY_KEY[key]
    except KeyError as exc:
        raise ValueError(f"未知蓝色珠宝词条：{key}") from exc


def affixes_for_category(category: str) -> tuple[dict, ...]:
    return tuple(
        AFFIX_BY_KEY[key]
        for key in AFFIX_GROUPS.get(category, ())
    )


def standardize_listing(raw: dict) -> dict:
    title = raw.get("title") or ""
    values = _values(title)
    category = "candidate"
    reason = ""
    if SERVICE.search(title):
        category = "unrecognised"
        reason = "标题属于材料、代做或服务"
    elif CRAFT_MATERIAL.search(title):
        category = "unrecognised"
        reason = "手工装备耗材或批量垃圾珠宝，不属于单颗蓝珠宝"
    elif UNIQUE_FACET.search(title):
        category = "unrecognised"
        reason = "这是暗金珠宝，不属于蓝色魔法珠宝"
    elif BUNDLE.search(title):
        category = "bundle"
        reason = "标题包含多颗、赠送、自选或搭售"
    elif not values and not STAT_HINT.search(title):
        category = "unrecognised"
        reason = "没有识别出蓝色珠宝词条"
    return {
        "module": "blue_jewel",
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "values": values,
    }


@dataclass(frozen=True)
class BlueJewelCondition:
    key: str
    minimum: int
    maximum: int
    component_ranges: tuple[tuple[str, int, int], ...] = ()


@dataclass(frozen=True)
class BlueJewelQuerySettings:
    source: str = "live"
    conditions: tuple[BlueJewelCondition, ...] = ()
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None


def _component_ranges(
    condition: BlueJewelCondition,
) -> tuple[tuple[str, int, int], ...]:
    definition = affix_definition(condition.key)
    if definition["kind"] == "composite":
        return condition.component_ranges
    return ((condition.key, condition.minimum, condition.maximum),)


def evaluate_rows(
    raw_rows: list[dict],
    settings: BlueJewelQuerySettings,
) -> dict:
    seen = set()
    for condition in settings.conditions:
        if condition.key in seen:
            raise ValueError(
                f"词条重复：{affix_definition(condition.key)['label']}"
            )
        seen.add(condition.key)
        for key, low, high in _component_ranges(condition):
            definition = affix_definition(key)
            if low > high:
                raise ValueError(
                    f"{definition['label']}低值不能大于高值。"
                )
            if low < definition["minimum"] or high > definition["maximum"]:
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
        row = standardize_listing(raw)
        if row["category"] != "candidate":
            row["group"] = row["category"]
            groups[row["category"]].append(row)
            continue
        failed = False
        for condition in settings.conditions:
            for key, low, high in _component_ranges(condition):
                definition = affix_definition(key)
                value = row["values"].get(key)
                if value is None:
                    row["group"] = "unknown"
                    row["reason"] = f"没有写出{definition['label']}"
                    groups["unknown"].append(row)
                    failed = True
                    break
                if not low <= value <= high:
                    row["group"] = "outside"
                    row["reason"] = (
                        f"{definition['label']} {value} 不在 {low}–{high}"
                    )
                    groups["outside"].append(row)
                    failed = True
                    break
            if failed:
                break
        if failed:
            continue
        row["group"] = "matched"
        groups["matched"].append(row)

    for rows in groups.values():
        rows.sort(key=lambda row: float(row.get("price") or 0))
    return {
        "name": "蓝色魔法珠宝",
        "route": "DD373 珠宝 · 蓝色品质珠宝",
        "pool_size": len(raw_rows),
        "groups": groups,
        "fetch_errors": [],
        "verification_required": False,
        "standardization": {
            "structured": sum(
                bool(row.get("values"))
                for rows in groups.values()
                for row in rows
            ),
            "counts": {"conflict": 0},
        },
    }


def search_terms(settings: BlueJewelQuerySettings) -> tuple[str | None, ...]:
    if not settings.conditions:
        return (None,)
    definition = affix_definition(settings.conditions[0].key)
    if definition.get("search_terms"):
        return tuple(definition["search_terms"])
    if PRIMARY_SEARCH_TERMS.get(definition["key"]):
        return PRIMARY_SEARCH_TERMS[definition["key"]]
    aliases = tuple(
        alias for alias in definition.get("aliases") or ()
        if len(alias) >= 2
    )
    return aliases[:2] or (definition["label"],)


def _cookie_opener(cookie_header: str):
    def opener(request, timeout):
        if cookie_header:
            request.add_unredirected_header("Cookie", cookie_header)
        return urllib.request.urlopen(request, timeout=timeout)
    return opener


def fetch_pool(
    settings: BlueJewelQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        path = (
            ROOT / "runtime" / "charm-research"
            / "blue-jewel-market-nonseason.json"
        )
        return (
            json.loads(path.read_text(encoding="utf-8")).get("listings", []),
            [],
            False,
            "",
        )
    realm = core.realm_for(settings.season, settings.version, settings.mode)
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
                    f"抓取蓝色魔法珠宝 · "
                    f"{term or '完整分类'} 第 {page} 页…"
                )
            try:
                result = channel.query(Query(
                    kind="keyword" if term else "category",
                    type_id=TYPE_ID,
                    sub_type_id=SUB_TYPE_ID,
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
                errors.append(
                    f"{term or '完整分类'}：页面结构无法识别"
                )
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
        if (
            index == len(terms) - 1
            and term is not None
            and not rows
        ):
            terms.append(None)
    return list(rows.values()), errors, False, ""


def run_query(
    settings: BlueJewelQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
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
