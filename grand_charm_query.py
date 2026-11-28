"""Blue grand-charm skill-tab and suffix query."""
from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import class_offhand_query
import core
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
TYPE_ID = "9gg8qa"
SUB_TYPE_ID = "qc887u"
PAYLOAD = json.loads(
    (ROOT / "data" / "grand_charm_affixes_v1.json").read_text(
        encoding="utf-8"
    )
)
SKILL_TABS = tuple(PAYLOAD["skill_tabs"])
SKILL_BY_KEY = {row["key"]: row for row in SKILL_TABS}
SUFFIXES = tuple(PAYLOAD["suffixes"])
SUFFIX_BY_KEY = {row["key"]: row for row in SUFFIXES}
SKILL_BY_KEY = {
    key: {
        **row,
        "kind": "skill",
        "category": "技能类",
        "minimum": 1,
        "maximum": 1,
    }
    for key, row in SKILL_BY_KEY.items()
}
SUFFIX_BY_KEY = {
    key: {**row, "kind": "stat"}
    for key, row in SUFFIX_BY_KEY.items()
}
COMPOSITE_AFFIXES = {
    "max_damage_ar": {
        "key": "max_damage_ar",
        "label": "最大伤害与命中率",
        "kind": "composite",
        "category": "伤害类",
        "minimum": 0,
        "maximum": 14,
        "components": ("max_damage", "attack_rating"),
        "aliases": ("最大伤害", "最大", "MAX", "尖锐", "准确", "AR"),
        "search_terms": ("最大伤害", "最大", "MAX", "尖锐"),
    }
}
AFFIX_BY_KEY = {
    **SKILL_BY_KEY,
    **SUFFIX_BY_KEY,
    **COMPOSITE_AFFIXES,
}
PROFESSION_GROUPS = (
    ("亚马逊", ("amazon_bow", "amazon_passive", "amazon_javelin")),
    ("法师", ("sorceress_fire", "sorceress_lightning", "sorceress_cold")),
    ("死灵法师", ("necrocurse", "necropoison_bone", "necro_summon")),
    ("圣骑士", ("paladin_combat", "paladin_offensive", "paladin_defensive")),
    ("野蛮人", ("barbarian_combat", "barbarian_masteries", "barbarian_warcries")),
    ("德鲁伊", ("druid_summon", "druid_shape", "druid_elemental")),
    ("刺客", ("assassin_traps", "assassin_shadow", "assassin_martial")),
    ("术士", ("warlock_demon", "warlock_occult", "warlock_chaos")),
)
AFFIX_GROUPS = {
    "技能类": (),
    "基础属性": ("life", "mana", "strength", "dexterity"),
    "伤害类": (
        "attack_rating", "max_damage_ar", "min_damage",
        "fire_damage", "cold_damage", "lightning_damage",
        "poison_damage",
    ),
    "其他属性": (
        "fhr", "frw", "gold_find", "magic_find",
        "all_resistance", "lightning_resistance",
        "fire_resistance", "cold_resistance",
        "poison_resistance", "defense",
    ),
}
SKILL_SEARCH_TERMS = {
    "amazon_bow": ("弓技能", "弓箭"),
    "amazon_passive": ("被动技能", "被动"),
    "amazon_javelin": ("标枪", "枪矛"),
    "sorceress_fire": ("火焰", "火系"),
    "sorceress_lightning": ("闪电", "电系", "电技能"),
    "sorceress_cold": ("冰冷", "冰系", "冰技能"),
    "necrocurse": ("诅咒",),
    "necropoison_bone": ("毒骨", "毒素", "白骨"),
    "necro_summon": ("死灵召唤", "召唤"),
    "paladin_combat": ("骑士战斗",),
    "paladin_offensive": ("攻击灵气", "攻击光环"),
    "paladin_defensive": ("防御灵气", "防御光环"),
    "barbarian_combat": ("战斗",),
    "barbarian_masteries": ("支配",),
    "barbarian_warcries": ("战吼", "呐喊", "战嚎", "战壕"),
    "druid_summon": ("德鲁伊召唤",),
    "druid_shape": ("变形",),
    "druid_elemental": ("元素",),
    "assassin_traps": ("陷阱",),
    "assassin_shadow": ("影子",),
    "assassin_martial": ("武学", "武艺"),
    "warlock_demon": ("恶魔",),
    "warlock_occult": ("邪术",),
    "warlock_chaos": ("混沌",),
}
PRIMARY_SEARCH_TERMS = {
    "max_damage": ("最大伤害", "最大", "MAX", "尖锐"),
    "max_damage_ar": ("最大伤害", "最大", "MAX", "尖锐"),
    "all_resistance": ("全抗", "所有抗性", "15全抗"),
    "life": ("生命",),
    "mana": ("法力",),
    "strength": ("力量",),
    "dexterity": ("敏捷",),
    "fhr": ("打击恢复", "FHR"),
    "frw": ("高跑", "跑步", "FRW"),
    "gold_find": ("金币", "打钱", "EG"),
    "magic_find": ("MF", "打宝"),
    "attack_rating": ("钢肉", "命中率", "命中", "准确", "AR"),
    "min_damage": ("最小伤害", "最小", "MIN"),
    "fire_damage": ("火焰伤害", "火伤"),
    "cold_damage": ("冰冷伤害", "冰伤"),
    "lightning_damage": ("闪电伤害", "电伤"),
    "poison_damage": ("毒素伤害", "毒伤"),
    "lightning_resistance": ("电抗", "闪电抗性"),
    "fire_resistance": ("火抗", "火焰抗性"),
    "cold_resistance": ("冰抗", "冰霜抗性"),
    "poison_resistance": ("毒抗", "毒素抗性"),
    "defense": ("防御",),
}

SPACE = re.compile(r"\s+")
BUNDLE = re.compile(
    r"送|赠|打包|任选|自选|一起出|一对|"
    r"拍\s*[2-9]|拍\s*1\s*发\s*[2-9]"
)
SERVICE = re.compile(r"代练|代做|教学|教程|陪玩", re.I)


def _compact(text: str) -> str:
    return SPACE.sub("", text or "")


def _skill_hits(title: str) -> list[str]:
    folded = _compact(title).casefold()
    candidates = []
    for row in SKILL_TABS:
        for alias in row["aliases"]:
            start = folded.find(alias.casefold())
            if start >= 0:
                candidates.append((
                    start,
                    -len(alias),
                    row["key"],
                ))
    candidates.sort()
    hits = []
    occupied = []
    for start, negative_length, key in candidates:
        end = start - negative_length
        if key in hits:
            continue
        if any(
            start < used_end and end > used_start
            for used_start, used_end in occupied
        ):
            continue
        hits.append(key)
        occupied.append((start, end))
    return hits


def _labelled_number(title: str, aliases: tuple[str, ...]) -> int | None:
    labels = "|".join(map(re.escape, aliases))
    for pattern in (
        rf"(?<!\d)(\d{{1,3}})\s*[%％]?\s*满?\s*(?:{labels})",
        rf"(?:{labels})\s*[:：+]?\s*(\d{{1,3}})(?!\d)",
    ):
        match = re.search(pattern, title, re.I)
        if match:
            return int(match.group(1))
    return None


def _suffix_values(title: str) -> dict[str, int]:
    values = {}
    for row in SUFFIXES:
        value = _labelled_number(
            title,
            tuple(row.get("aliases") or (row["label"],)),
        )
        if (
            value is not None
            and row["minimum"] <= value <= row["maximum"]
        ):
            values[row["key"]] = value
    return values


def _skill_label(key: str) -> str:
    row = SKILL_BY_KEY.get(key)
    return row["label"] if row else ""


def affix_definition(key: str) -> dict:
    try:
        return AFFIX_BY_KEY[key]
    except KeyError as exc:
        raise ValueError(f"未知超大护身符词条：{key}") from exc


def affixes_for_category(
    category: str,
    profession: str = "",
) -> tuple[dict, ...]:
    if category == "技能类":
        keys = next(
            (
                group_keys
                for label, group_keys in PROFESSION_GROUPS
                if label == profession
            ),
            (),
        )
        return tuple(SKILL_BY_KEY[key] for key in keys)
    keys = AFFIX_GROUPS.get(category, ())
    return tuple(AFFIX_BY_KEY[key] for key in keys)


def standardize_listing(raw: dict) -> dict:
    title = raw.get("title") or ""
    skill_keys = _skill_hits(title)
    suffix_values = _suffix_values(title)
    category = "candidate"
    reason = ""
    if SERVICE.search(title):
        category = "unrecognised"
        reason = "标题属于代练或服务"
    elif BUNDLE.search(title):
        category = "bundle"
        reason = "标题包含赠送、多件或搭售"
    elif len(skill_keys) > 1:
        category = "bundle"
        reason = "标题同时提到多个技能板"
    elif not skill_keys and not suffix_values:
        category = "unrecognised"
        reason = "没有识别出技能板或后缀词条"
    return {
        "module": "grand_charm",
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "skill_tab_key": skill_keys[0] if len(skill_keys) == 1 else "",
        "skill_tab": (
            _skill_label(skill_keys[0])
            if len(skill_keys) == 1 else ""
        ),
        "suffixes": suffix_values,
    }


@dataclass(frozen=True)
class GrandCharmCondition:
    key: str
    minimum: int
    maximum: int
    component_ranges: tuple[tuple[str, int, int], ...] = ()


@dataclass(frozen=True)
class GrandCharmQuerySettings:
    source: str = "live"
    conditions: tuple[GrandCharmCondition, ...] = ()
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None


def evaluate_rows(
    raw_rows: list[dict],
    settings: GrandCharmQuerySettings,
) -> dict:
    seen_keys = set()
    for condition in settings.conditions:
        definition = affix_definition(condition.key)
        if condition.key in seen_keys:
            raise ValueError(
                f"词条重复：{definition['label']}"
            )
        seen_keys.add(condition.key)
        component_ranges = (
            condition.component_ranges
            if definition["kind"] == "composite"
            else ((
                condition.key,
                condition.minimum,
                condition.maximum,
            ),)
        )
        for component_key, low, high in component_ranges:
            component = AFFIX_BY_KEY[component_key]
            if low > high:
                raise ValueError(
                    f"{component['label']}范围低值不能大于高值。"
                )
            if low < component["minimum"] or high > component["maximum"]:
                raise ValueError(
                    f"{component['label']}范围必须在"
                    f"{component['minimum']}–{component['maximum']}之间。"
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
    skill_conditions = [
        condition
        for condition in settings.conditions
        if AFFIX_BY_KEY[condition.key]["kind"] == "skill"
    ]
    if len(skill_conditions) > 1:
        raise ValueError("同一块蓝色超大护身符最多只能有一个技能板词条。")
    for raw in raw_rows:
        row = standardize_listing(raw)
        if row["category"] != "candidate":
            row["group"] = row["category"]
            groups[row["category"]].append(row)
            continue
        failed = False
        for condition in settings.conditions:
            definition = AFFIX_BY_KEY[condition.key]
            if definition["kind"] == "skill":
                if not row["skill_tab_key"]:
                    row["group"] = "unknown"
                    row["reason"] = "没有识别出技能板"
                    groups["unknown"].append(row)
                    failed = True
                    break
                if row["skill_tab_key"] != condition.key:
                    row["group"] = "outside"
                    row["reason"] = "不是指定的技能板"
                    groups["outside"].append(row)
                    failed = True
                    break
                continue
            component_ranges = (
                condition.component_ranges
                if definition["kind"] == "composite"
                else ((
                    condition.key,
                    condition.minimum,
                    condition.maximum,
                ),)
            )
            for component_key, low, high in component_ranges:
                component = AFFIX_BY_KEY[component_key]
                value = row["suffixes"].get(component_key)
                if value is None:
                    row["group"] = "unknown"
                    row["reason"] = f"没有写出{component['label']}"
                    groups["unknown"].append(row)
                    failed = True
                    break
                if not low <= value <= high:
                    row["group"] = "outside"
                    row["reason"] = (
                        f"{component['label']} {value} 不在 "
                        f"{low}–{high}"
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
        "name": "蓝色超大护身符",
        "route": "DD373 魔法装备 · GC超大符咒",
        "pool_size": len(raw_rows),
        "groups": groups,
        "fetch_errors": [],
        "verification_required": False,
        "standardization": {
            "structured": sum(
                bool(row.get("skill_tab_key")) or bool(row.get("suffixes"))
                for rows in groups.values()
                for row in rows
            ),
            "counts": {"conflict": 0},
        },
    }


def search_terms(
    settings: GrandCharmQuerySettings,
) -> tuple[str | None, ...]:
    skill = next(
        (
            condition.key
            for condition in settings.conditions
            if AFFIX_BY_KEY[condition.key]["kind"] == "skill"
        ),
        "",
    )
    if skill:
        return tuple(dict.fromkeys(SKILL_SEARCH_TERMS.get(skill, ())))
    if settings.conditions:
        definition = AFFIX_BY_KEY[settings.conditions[0].key]
        if definition.get("search_terms"):
            return tuple(definition["search_terms"])
        if PRIMARY_SEARCH_TERMS.get(definition["key"]):
            return PRIMARY_SEARCH_TERMS[definition["key"]]
        aliases = tuple(
            alias
            for alias in definition.get("aliases") or (definition["label"],)
            if len(alias) >= 2
        )
        if aliases:
            return aliases[:2]
    return (None,)


def _cookie_opener(cookie_header: str):
    def opener(request, timeout):
        if cookie_header:
            request.add_unredirected_header("Cookie", cookie_header)
        return urllib.request.urlopen(request, timeout=timeout)
    return opener


def fetch_pool(
    settings: GrandCharmQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        path = (
            ROOT / "runtime" / "charm-research"
            / "grand-charm-market-nonseason.json"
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
    terms = search_terms(settings)
    for term in terms:
        page = 1
        while settings.max_pages is None or page <= settings.max_pages:
            if cancelled and cancelled():
                break
            if progress:
                label = term or "完整分类"
                progress(
                    f"抓取蓝色超大护身符 · {label} 第 {page} 页…"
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
                    "dd373_labels": [],
                    "matched_terms": [],
                })
                row = rows[listing.shop_number or listing.title]
                if term and term not in row["matched_terms"]:
                    row["matched_terms"].append(term)
            if not result.has_more:
                break
            page += 1
    return list(rows.values()), errors, False, ""


def run_query(
    settings: GrandCharmQuerySettings,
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
