"""Blue magic ring and amulet query."""
from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import core
import grand_charm_query
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
TYPE_ID = "w7rwe3"
SUB_TYPE_IDS = {
    "ring": "ab0c6n",
    "amulet": "g21hah",
    "gloves": "bs355v",
}
SLOT_LABELS = {
    "ring": "蓝色魔法戒指",
    "amulet": "蓝色魔法项链",
    "gloves": "蓝色魔法手套",
}
SLOT_PARTS = {
    "ring": "戒指",
    "amulet": "项链",
    "gloves": "手套",
}
PAYLOAD = json.loads(
    (ROOT / "data" / "blue_accessory_affixes_v1.json").read_text(
        encoding="utf-8"
    )
)
AFFIXES = tuple(PAYLOAD["affixes"])
SKILL_TABS = grand_charm_query.SKILL_TABS
SKILL_BY_KEY = grand_charm_query.SKILL_BY_KEY

CLASS_SKILLS = (
    {
        "key": "amazon",
        "label": "亚马逊全职业技能",
        "aliases": ("亚马逊技能", "亚马逊"),
    },
    {
        "key": "sorceress",
        "label": "法师全职业技能",
        "aliases": ("法师技能", "法师", "女巫技能"),
    },
    {
        "key": "necromancer",
        "label": "死灵法师全职业技能",
        "aliases": ("死灵法师技能", "死灵技能", "死灵法师"),
    },
    {
        "key": "paladin",
        "label": "圣骑士全职业技能",
        "aliases": ("圣骑士技能", "圣骑技能", "圣骑士", "圣骑"),
    },
    {
        "key": "barbarian",
        "label": "野蛮人全职业技能",
        "aliases": ("野蛮人技能", "野人技能", "野蛮人"),
    },
    {
        "key": "druid",
        "label": "德鲁伊全职业技能",
        "aliases": ("德鲁伊技能", "小德技能", "德鲁伊", "德鲁依"),
    },
    {
        "key": "assassin",
        "label": "刺客全职业技能",
        "aliases": ("刺客技能", "刺客"),
    },
    {
        "key": "warlock",
        "label": "术士全职业技能",
        "aliases": ("术士技能", "术士"),
    },
)
CLASS_BY_KEY = {
    row["key"]: {
        **row,
        "kind": "class_skill",
        "minimum": 1,
        "maximum": 2,
    }
    for row in CLASS_SKILLS
}
PROFESSION_BY_SKILL = {
    "amazon_bow": "amazon",
    "amazon_passive": "amazon",
    "amazon_javelin": "amazon",
    "sorceress_fire": "sorceress",
    "sorceress_lightning": "sorceress",
    "sorceress_cold": "sorceress",
    "necrocurse": "necromancer",
    "necropoison_bone": "necromancer",
    "necro_summon": "necromancer",
    "paladin_combat": "paladin",
    "paladin_offensive": "paladin",
    "paladin_defensive": "paladin",
    "barbarian_combat": "barbarian",
    "barbarian_masteries": "barbarian",
    "barbarian_warcries": "barbarian",
    "druid_summon": "druid",
    "druid_shape": "druid",
    "druid_elemental": "druid",
    "assassin_traps": "assassin",
    "assassin_shadow": "assassin",
    "assassin_martial": "assassin",
    "warlock_demon": "warlock",
    "warlock_occult": "warlock",
    "warlock_chaos": "warlock",
}
PROFESSION_LABELS = {
    "amazon": "亚马逊",
    "sorceress": "法师",
    "necromancer": "死灵法师",
    "paladin": "圣骑士",
    "barbarian": "野蛮人",
    "druid": "德鲁伊",
    "assassin": "刺客",
    "warlock": "术士",
}
PROFESSION_ORDER = (
    "amazon", "sorceress", "necromancer", "paladin",
    "barbarian", "druid", "assassin", "warlock",
)
GLOVE_SKILL_KEYS = {
    "amazon_bow",
    "amazon_passive",
    "amazon_javelin",
    "assassin_martial",
}
CLASS_CONTEXT_ALIASES = {
    "amazon": ("亚马逊",),
    "sorceress": ("法师", "女巫"),
    "necromancer": ("死灵法师", "死灵"),
    "paladin": ("圣骑士", "圣骑"),
    "barbarian": ("野蛮人", "野人"),
    "druid": ("德鲁伊", "德鲁依", "小德"),
    "assassin": ("刺客",),
    "warlock": ("术士",),
}
STAT_GROUPS = {
    "核心词条": ("fcr", "ias", "attack_rating", "mana", "life"),
    "属性与战斗": (
        "strength", "dexterity", "energy",
        "life_steal", "mana_steal", "min_damage", "max_damage",
    ),
    "抗性与防御": (
        "all_resistance", "fire_resistance", "cold_resistance",
        "lightning_resistance", "poison_resistance",
        "damage_reduction", "magic_damage_reduction",
        "poison_length_reduction",
    ),
    "其他词条": (
        "magic_find", "gold_find", "damage_to_mana",
        "mana_after_kill", "replenish_life", "stamina",
        "teleport_charges", "fire_damage", "cold_damage",
        "lightning_damage", "poison_damage",
    ),
}
CATEGORY_ORDER = {
    "ring": tuple(STAT_GROUPS),
    "amulet": ("技能词条", *STAT_GROUPS),
    "gloves": ("技能树", *STAT_GROUPS),
}
PRIMARY_SEARCH_TERMS = {
    "fcr": ("FCR", "施法", "快速施法"),
    "ias": ("攻速", "提速", "IAS"),
    "attack_rating": ("准确", "命中", "AR"),
    "mana": ("法力", "Mana"),
    "life": ("生命", "Life"),
    "energy": ("精力", "能量", "ENR"),
    "strength": ("力量", "STR"),
    "dexterity": ("敏捷", "DEX"),
    "all_resistance": ("全抗", "所有抗性"),
    "fire_resistance": ("火抗", "火焰抗性", "FR"),
    "cold_resistance": ("冰抗", "冰霜抗性", "CR"),
    "lightning_resistance": ("电抗", "闪电抗性", "LR"),
    "poison_resistance": ("毒抗", "毒素抗性", "PR"),
    "magic_find": ("MF", "打宝", "寻魔"),
    "gold_find": ("打钱", "金币", "EG"),
    "life_steal": ("吸血", "LL"),
    "mana_steal": ("吸蓝", "LM"),
    "damage_to_mana": ("转法力", "DTM"),
    "mana_after_kill": ("击杀", "EK"),
    "replenish_life": ("补充生命", "生命恢复"),
    "min_damage": ("最小伤害", "最小", "MIN"),
    "max_damage": ("最大伤害", "最大", "MAX"),
    "fire_damage": ("火焰伤害", "火伤"),
    "cold_damage": ("冰冷伤害", "冰伤"),
    "lightning_damage": ("闪电伤害", "电伤"),
    "poison_damage": ("毒素伤害", "毒伤"),
    "damage_reduction": ("伤害降低", "DR"),
    "magic_damage_reduction": ("魔法伤害降低", "MDR"),
    "poison_length_reduction": ("毒缩", "中毒时间"),
    "stamina": ("耐力",),
    "teleport_charges": ("传送", "TP"),
}
SPACE = re.compile(r"\s+")
BUNDLE = re.compile(
    r"送|赠|打包|任选|自选|一起出|套装|全职业|自选3",
)
SERVICE = re.compile(r"代练|代做|教学|教程|陪玩", re.I)
BLIND = re.compile(r"未鉴定|未辨识|未辩识|盲盒|随机发", re.I)
SET_ITEM = re.compile(
    r"塔拉夏|塔链|天使戒指|天使项链|天使套|卡珊|西刚|"
    r"依森哈德|华宁|希弗伯|塔格奥|手掌的安置|安置手|"
    r"山德的|霍拉松|运气守护",
    re.I,
)
STAT_HINT = re.compile(
    "|".join(
        re.escape(alias)
        for row in AFFIXES
        for alias in tuple(row.get("aliases") or (row["label"],))
        if len(alias) >= 2
    ),
    re.I,
)
ELEMENTAL_DAMAGE_KEYS = {
    "fire_damage", "cold_damage", "lightning_damage", "poison_damage",
}


def slot_label(slot: str) -> str:
    try:
        return SLOT_LABELS[slot]
    except KeyError as exc:
        raise ValueError(f"未知蓝色饰品部位：{slot}") from exc


def _compact(text: str) -> str:
    return SPACE.sub("", text or "")


def _class_context(title: str) -> str:
    matches = []
    for profession, aliases in CLASS_CONTEXT_ALIASES.items():
        for alias in aliases:
            position = title.find(alias)
            if position >= 0:
                matches.append((position, -len(alias), profession))
    matches.sort()
    return matches[0][2] if matches else ""


def _skill_hits(title: str) -> dict[str, int | None]:
    folded = _compact(title).casefold()
    context = _class_context(title)
    candidates = []
    for row in SKILL_TABS:
        for alias in row["aliases"]:
            start = folded.find(alias.casefold())
            if start >= 0:
                candidates.append((start, -len(alias), row["key"], alias))
    candidates.sort()
    occupied = []
    hits: dict[str, int | None] = {}
    for start, negative_length, key, alias in candidates:
        end = start - negative_length
        if key in hits:
            continue
        profession = PROFESSION_BY_SKILL.get(key, "")
        if context and profession and profession != context:
            continue
        if any(
            start < used_end and end > used_start
            for used_start, used_end in occupied
        ):
            continue
        hits[key] = _skill_level(title, alias)
        occupied.append((start, end))
    if context == "druid" and "druid_summon" not in hits:
        generic = _skill_level(title, "召唤")
        if generic is not None or "召唤" in title:
            hits["druid_summon"] = generic
    return hits


def _skill_level(title: str, alias: str) -> int | None:
    escaped = re.escape(alias)
    for pattern in (
        rf"(?<!\d)([1-3])\s*(?:级)?\s*{escaped}",
        rf"{escaped}\s*[:：+]?\s*([1-3])(?!\d)",
    ):
        match = re.search(pattern, title, re.I)
        if match:
            return int(match.group(1))
    return None


def _class_hits(title: str) -> dict[str, int | None]:
    hits = {}
    for row in CLASS_SKILLS:
        for alias in row["aliases"]:
            match = re.search(
                rf"(?<!\d)([12])\s*(?:级)?\s*{re.escape(alias)}",
                title,
                re.I,
            )
            if match:
                hits[row["key"]] = int(match.group(1))
                break
    return hits


def _unique_terms(slot: str) -> tuple[str, ...]:
    terms = []
    for row in core.ITEMS:
        if row["slot"] != SLOT_PARTS[slot]:
            continue
        for value in (
            row["name"],
            row.get("canonical_name") or "",
            *(row.get("search") or "").split(","),
        ):
            value = value.strip()
            if len(value) >= 2 and value not in terms:
                terms.append(value)
    return tuple(terms)


UNIQUE_TERMS = {
    "ring": _unique_terms("ring"),
    "amulet": _unique_terms("amulet"),
    "gloves": _unique_terms("gloves"),
}


def _is_unique(title: str, slot: str) -> bool:
    terms = (
        *UNIQUE_TERMS["ring"],
        *UNIQUE_TERMS["amulet"],
        *UNIQUE_TERMS["gloves"],
    )
    return any(term in title for term in terms)


def _labelled_number(
    title: str,
    aliases: tuple[str, ...],
    *,
    allow_label_first: bool = True,
) -> int | None:
    labels = "|".join(map(re.escape, aliases))
    patterns = [
        rf"(?<!\d)(\d{{1,3}})\s*[%％]?\s*满?\s*"
        rf"(?:提升|增加)?\s*(?:{labels})(?!(?:恢复|补充|于))",
    ]
    if allow_label_first:
        patterns.append(
            rf"(?:{labels})\s*(?:提升|增加)?\s*"
            rf"[:：+]?\s*(\d{{1,3}})(?!\d)"
        )
    for pattern in patterns:
        match = re.search(pattern, title, re.I)
        if match:
            return int(match.group(1))
    return None


def _stat_definition(row: dict, slot: str) -> dict:
    minimum, maximum = row["ranges"][slot]
    return {
        **row,
        "kind": "stat",
        "minimum": minimum,
        "maximum": maximum,
    }


def _stat_values(title: str, slot: str) -> dict[str, int]:
    values = {}
    for row in AFFIXES:
        if slot not in row["ranges"]:
            continue
        definition = _stat_definition(row, slot)
        value = _labelled_number(
            title,
            tuple(row.get("aliases") or (row["label"],)),
            allow_label_first=row["key"] not in {"life"},
        )
        if (
            value is not None
            and definition["minimum"] <= value <= definition["maximum"]
        ):
            values[row["key"]] = value
    return values


def affix_definition(key: str, slot: str) -> dict:
    if key in SKILL_BY_KEY:
        if slot == "gloves" and key not in GLOVE_SKILL_KEYS:
            raise ValueError(f"蓝色手套不能出现该技能树：{key}")
        return {
            **SKILL_BY_KEY[key],
            "kind": "skill_tab",
            "minimum": 1,
            "maximum": 3,
        }
    if key in CLASS_BY_KEY:
        return CLASS_BY_KEY[key]
    for row in AFFIXES:
        if row["key"] == key and slot in row["ranges"]:
            return _stat_definition(row, slot)
    raise ValueError(f"未知蓝色饰品词条：{slot}/{key}")


def _skill_affix(
    row: dict,
    profession: str,
    maximum: int,
    kind: str,
) -> dict:
    return {
        **row,
        "kind": kind,
        "minimum": 1,
        "maximum": maximum,
        "group": PROFESSION_LABELS[profession],
    }


def amulet_skill_affixes(maximum: int = 3) -> tuple[dict, ...]:
    """Return class and skill-tree rows grouped by character class."""
    skills_by_profession = {
        profession: tuple(
            row for row in SKILL_TABS
            if PROFESSION_BY_SKILL.get(row["key"]) == profession
        )
        for profession in PROFESSION_ORDER
    }
    result = []
    for profession in PROFESSION_ORDER:
        result.append(_skill_affix(
            CLASS_BY_KEY[profession],
            profession,
            min(2, maximum),
            "class_skill",
        ))
        result.extend(
            _skill_affix(row, profession, maximum, "skill_tab")
            for row in skills_by_profession[profession]
        )
    return tuple(result)


def affixes_for_category(slot: str, category: str) -> tuple[dict, ...]:
    if slot == "amulet" and category == "技能词条":
        return amulet_skill_affixes(3)
    if category == "技能树":
        if slot not in {"amulet", "gloves"}:
            return ()
        rows = (
            tuple(row for row in SKILL_TABS if row["key"] in GLOVE_SKILL_KEYS)
            if slot == "gloves" else SKILL_TABS
        )
        return tuple(
            _skill_affix(
                row,
                PROFESSION_BY_SKILL[row["key"]],
                3,
                "skill_tab",
            )
            for row in rows
        )
    if category == "职业全技能":
        if slot != "amulet":
            return ()
        return tuple(
            _skill_affix(
                CLASS_BY_KEY[row["key"]],
                row["key"],
                2,
                "class_skill",
            )
            for row in CLASS_SKILLS
        )
    return tuple(
        _stat_definition(row, slot)
        for key in STAT_GROUPS.get(category, ())
        for row in AFFIXES
        if row["key"] == key and slot in row["ranges"]
    )


def standardize_listing(raw: dict, slot: str) -> dict:
    title = raw.get("title") or ""
    if slot == "amulet":
        skills = _skill_hits(title)
    elif slot == "gloves":
        skills = {
            key: value
            for key, value in _skill_hits(title).items()
            if key in GLOVE_SKILL_KEYS
        }
    else:
        skills = {}
    classes = _class_hits(title) if slot == "amulet" else {}
    values = _stat_values(title, slot)
    category = "candidate"
    reason = ""
    if SERVICE.search(title):
        category = "unrecognised"
        reason = "标题属于代练或服务"
    elif SET_ITEM.search(title) or _is_unique(title, slot):
        category = "unrecognised"
        reason = "这是套装或暗金饰品，不属于蓝色魔法装备"
    elif BUNDLE.search(title):
        category = "bundle"
        reason = "标题包含多件、赠送、自选或整套"
    elif BLIND.search(title):
        category = "blind"
        reason = "未鉴定或随机发货"
    elif (
        slot == "gloves"
        and len(values) + len(skills) + len(classes) > 2
    ):
        category = "unrecognised"
        reason = "超过蓝色手套的一前缀一后缀词缀上限"
    elif len(skills) > 1 or len(classes) > 1:
        category = "bundle"
        reason = "标题同时提到多个技能或职业"
    elif (
        not values
        and not skills
        and not classes
        and not STAT_HINT.search(title)
    ):
        category = "unrecognised"
        reason = "没有识别出蓝色饰品词条"
    return {
        "module": "blue_accessory",
        "slot": slot,
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "values": values,
        "skills": skills,
        "classes": classes,
    }


@dataclass(frozen=True)
class BlueAccessoryCondition:
    key: str
    minimum: int
    maximum: int


@dataclass(frozen=True)
class BlueAccessoryQuerySettings:
    slot: str = "ring"
    source: str = "live"
    conditions: tuple[BlueAccessoryCondition, ...] = ()
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None


def evaluate_rows(
    raw_rows: list[dict],
    settings: BlueAccessoryQuerySettings,
) -> dict:
    if settings.slot not in SLOT_LABELS:
        raise ValueError(f"未知蓝色饰品部位：{settings.slot}")
    if len(settings.conditions) > 2:
        raise ValueError("蓝色魔法饰品最多只能组合2条词缀。")
    seen = set()
    skill_conditions = 0
    for condition in settings.conditions:
        definition = affix_definition(condition.key, settings.slot)
        if condition.key in seen:
            raise ValueError(
                f"词条重复：{definition['label']}"
            )
        seen.add(condition.key)
        if definition["kind"] in {"skill_tab", "class_skill"}:
            skill_conditions += 1
        if condition.minimum > condition.maximum:
            raise ValueError(
                f"{definition['label']}低值不能大于高值。"
            )
        if (
            condition.minimum < definition["minimum"]
            or condition.maximum > definition["maximum"]
        ):
            raise ValueError(
                f"{definition['label']}范围必须在"
                f"{definition['minimum']}–{definition['maximum']}之间。"
            )
    if skill_conditions > 1:
        raise ValueError("技能树和职业全技能最多只能选择一项。")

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
        row = standardize_listing(raw, settings.slot)
        if row["category"] != "candidate":
            row["group"] = row["category"]
            groups[row["category"]].append(row)
            continue
        failed = False
        for condition in settings.conditions:
            definition = affix_definition(
                condition.key,
                settings.slot,
            )
            if definition["kind"] == "skill_tab":
                if condition.key not in row["skills"]:
                    row["group"] = (
                        "unknown" if not row["skills"] else "outside"
                    )
                    row["reason"] = (
                        "没有写出技能树"
                        if not row["skills"]
                        else "不是指定的技能树"
                    )
                    groups[row["group"]].append(row)
                    failed = True
                    break
                value = row["skills"][condition.key]
            elif definition["kind"] == "class_skill":
                if condition.key not in row["classes"]:
                    row["group"] = (
                        "unknown" if not row["classes"] else "outside"
                    )
                    row["reason"] = (
                        "没有写出职业全技能"
                        if not row["classes"]
                        else "不是指定的职业全技能"
                    )
                    groups[row["group"]].append(row)
                    failed = True
                    break
                value = row["classes"][condition.key]
            else:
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
        "name": slot_label(settings.slot),
        "route": (
            "DD373 魔法装备&饰品 · "
            + SLOT_PARTS[settings.slot]
        ),
        "pool_size": len(raw_rows),
        "groups": groups,
        "fetch_errors": [],
        "verification_required": False,
        "standardization": {
            "structured": sum(
                bool(row.get("values"))
                or bool(row.get("skills"))
                or bool(row.get("classes"))
                for rows in groups.values()
                for row in rows
            ),
            "counts": {"conflict": 0},
        },
    }


def search_terms(
    settings: BlueAccessoryQuerySettings,
) -> tuple[str | None, ...]:
    if not settings.conditions:
        return (None,)
    definition = affix_definition(
        settings.conditions[0].key,
        settings.slot,
    )
    if definition["kind"] == "skill_tab":
        return tuple(
            grand_charm_query.SKILL_SEARCH_TERMS.get(
                definition["key"],
                (definition["label"],),
            )
        )
    if definition["kind"] == "class_skill":
        return tuple(definition["aliases"][:1])
    return PRIMARY_SEARCH_TERMS.get(
        definition["key"],
        tuple(definition.get("aliases") or (definition["label"],))[:2],
    )


def _cookie_opener(cookie_header: str):
    def opener(request, timeout):
        if cookie_header:
            request.add_unredirected_header("Cookie", cookie_header)
        return urllib.request.urlopen(request, timeout=timeout)
    return opener


def fetch_pool(
    settings: BlueAccessoryQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        filename = {
            "ring": "blue-ring-market-nonseason.json",
            "amulet": "blue-amulet-market-nonseason.json",
            "gloves": "blue-gloves-market-nonseason.json",
        }[settings.slot]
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
                    f"抓取{slot_label(settings.slot)} · "
                    f"{term or '完整分类'} 第 {page} 页…"
                )
            try:
                result = channel.query(Query(
                    kind="keyword" if term else "category",
                    type_id=TYPE_ID,
                    sub_type_id=SUB_TYPE_IDS[settings.slot],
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
    settings: BlueAccessoryQuerySettings,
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
