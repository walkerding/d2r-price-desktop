"""Map OCR identities and affixes onto existing price-query pages."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

import barbarian_helm_query
import base_info
import blue_accessory_query
import blue_armor_query
import blue_helmet_query
import blue_jewel_query
import blue_weapon_query
import body_armor_query
import character_body_armor_query
import class_offhand_query
import claw_query
import crafted_rules
import currency_query
import dagger_query
import druid_helm_query
import grand_charm_query
import helmet_base_logic
import item_affixes
import offhand_shield_query
import bow_query
import polearm_query
import rare_jewel_query
import scepter_query
import selected_weapon_query
import small_charm_query
import small_scepter_query
import wand_query
import white_weapon_bases
import yellow_accessory_query


_NOISE = re.compile(r"[\s·・,，。:：;；()（）\[\]【】<>《》'\"`★☆/]+")


def compact(text: str) -> str:
    value = unicodedata.normalize("NFKC", text or "")
    return _NOISE.sub("", value).casefold()


@dataclass(frozen=True)
class OCRQueryRoute:
    mode: str
    base_code: str = ""
    weapon_kind: str = ""
    family: str = ""
    slot: str = ""
    base_type: str = ""
    runeword_group: str = ""
    runeword_key: str = ""
    currency_key: str = ""


def _row_code(name: str) -> str:
    row = base_info._base_row(name)
    return str((row or {}).get("code") or "")


def _codes(rows) -> set[str]:
    return {
        str(row.get("code") or "")
        for row in rows
        if row.get("code")
    }


HELMET_CODES = _codes(base_info.BASE_ROWS)
GENERAL_HELMET_CODES = {
    str(base.get("code") or "")
    for base in helmet_base_logic.load_bases()
}
BARBARIAN_HELMET_CODES = _codes(barbarian_helm_query.BASES)
DRUID_HELMET_CODES = _codes(druid_helm_query.BASES)
MERCENARY_BODY_CODES = _codes(body_armor_query.BASES)
CHARACTER_BODY_CODES = _codes(character_body_armor_query.BASES)
PALADIN_SHIELD_CODES = _codes(offhand_shield_query.ELITE_PALADIN_BASES)
WARLOCK_BOOK_CODES = _codes(
    class_offhand_query.FAMILIES["warlock_book"]["bases"]
)
NECRO_HEAD_CODES = _codes(
    class_offhand_query.FAMILIES["necro_head"]["bases"]
)
BOW_CODES = _codes(bow_query.ELITE_BASES)
POLEARM_CODES = _codes(polearm_query.BASES)
SELECTED_WEAPON_CODES = set(selected_weapon_query.BASE_BY_CODE)
WAND_CODES = _codes(wand_query.BASES)
SCEPTER_CODES = _codes(scepter_query.BASES)
SMALL_SCEPTER_CODES = _codes(small_scepter_query.BASES)
DAGGER_CODES = _codes(dagger_query.BASES)
CLAW_CODES = _codes(claw_query.BASES)

_PAGE_BASE_ROWS = {}
for _family in ("circlet", "general", "barbarian", "druid"):
    for _base in blue_helmet_query.base_options(_family):
        _PAGE_BASE_ROWS.setdefault(_base["code"], _base)
for _family in ("body", "shield"):
    for _base in blue_armor_query.base_options(_family):
        _PAGE_BASE_ROWS.setdefault(_base["code"], _base)
for _category in blue_weapon_query.CATEGORY_ORDER:
    for _base in blue_weapon_query.base_options(_category):
        _PAGE_BASE_ROWS.setdefault(_base["code"], _base)
for _slot, _bases in yellow_accessory_query.BASE_OPTIONS.items():
    for _base in _bases:
        _PAGE_BASE_ROWS.setdefault(_base["code"], _base)


def _page_base(base_name: str) -> dict | None:
    target = compact(base_name)
    exact = [
        base for base in _PAGE_BASE_ROWS.values()
        if compact(base.get("name") or "") == target
    ]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        # Some normal/exceptional/elite shields share a localized name. Keep
        # the page route but leave the concrete base unselected.
        return None
    candidates = []
    for base in _PAGE_BASE_ROWS.values():
        aliases = {
            compact(base.get("name") or ""),
            *(compact(value) for value in base.get("aliases", ())),
        }
        aliases.discard("")
        if target in aliases:
            candidates.append((max(map(len, aliases & {target})), base))
            continue
        if any(target in alias or alias in target for alias in aliases):
            candidates.append((max(len(alias) for alias in aliases), base))
    return max(candidates, key=lambda row: row[0])[1] if candidates else None


def white_base_route(
    base_name: str,
    *,
    form: str = "",
) -> OCRQueryRoute | None:
    code = _row_code(base_name)
    page_base = _page_base(base_name)
    if page_base is not None:
        code = str(page_base.get("code") or code)
    if not code:
        return None
    weapon = next(
        (
            item for item in white_weapon_bases.ALL_BASES
            if code in {
                str(item.get("code") or ""),
                *(
                    str(value)
                    for value in item.get("upgrade_chain", {}).values()
                    if value
                ),
            }
            or base_name in item.get("aliases", ())
        ),
        None,
    )
    weapon_kind = str((weapon or {}).get("weapon_kind") or "")
    if code in BARBARIAN_HELMET_CODES:
        return OCRQueryRoute("barbarian_helmet", code)
    if code in GENERAL_HELMET_CODES:
        return OCRQueryRoute("helmet_base", code, family="general")
    if code in DRUID_HELMET_CODES:
        return OCRQueryRoute("druid_helmet", code, family="druid")
    if code in CHARACTER_BODY_CODES and form != "无形":
        return OCRQueryRoute("character_body_armor", code, family="body")
    if code in MERCENARY_BODY_CODES:
        return OCRQueryRoute("mercenary_body_armor", code, family="body")
    if code in CHARACTER_BODY_CODES:
        return OCRQueryRoute("character_body_armor", code, family="body")
    if code == str(offhand_shield_query.MONARCH_BASE["code"]):
        return OCRQueryRoute("monarch_shield", code, family="shield")
    if code in PALADIN_SHIELD_CODES:
        return OCRQueryRoute("paladin_shield", code, family="shield")
    if code in WARLOCK_BOOK_CODES:
        return OCRQueryRoute("warlock_book", code, family="warlock_book")
    if code in NECRO_HEAD_CODES:
        return OCRQueryRoute("necro_head", code, family="necro_head")
    if code in bow_query.STAFFS:
        return OCRQueryRoute("bow_elite", code, weapon_kind="法杖")
    if code in BOW_CODES:
        return OCRQueryRoute("bow_elite", code, weapon_kind="弓")
    if code in POLEARM_CODES:
        return OCRQueryRoute("polearm_elite", code, weapon_kind="长柄武器")
    if code in SELECTED_WEAPON_CODES:
        return OCRQueryRoute(
            "selected_weapon",
            code,
            weapon_kind=selected_weapon_query.BASE_BY_CODE[code][
                "weapon_kind"
            ],
        )
    if code in WAND_CODES:
        return OCRQueryRoute("wand_skill", code, weapon_kind="手杖")
    if code in SCEPTER_CODES:
        return OCRQueryRoute("scepter_skill", code, weapon_kind="权杖")
    if code in SMALL_SCEPTER_CODES:
        return OCRQueryRoute("small_scepter", code, weapon_kind="权杖")
    if code in DAGGER_CODES:
        return OCRQueryRoute("dagger_skill", code, weapon_kind="匕首")
    if code in CLAW_CODES:
        return OCRQueryRoute("claw_skill", code, weapon_kind="爪子")
    return None


def runeword_route(item_key: str) -> OCRQueryRoute | None:
    parts = item_key.split(":", 2)
    if len(parts) != 3 or parts[0] != "runeword":
        return None
    group = {
        "shield": "shield_runeword",
        "helmet": "helmet_runeword",
        "body_armor": "body_runeword",
        "weapon": "weapon_runeword",
    }.get(parts[1])
    if group is None or not parts[2]:
        return None
    return OCRQueryRoute(
        group,
        runeword_group=parts[1],
        runeword_key=parts[2],
    )


def magic_quality(quality: str, condition_count: int = 0) -> str:
    value = compact(quality)
    if "手工" in value:
        return "手工装"
    if "黄" in value or "亮金" in value:
        return "黄装"
    if "蓝" in value:
        return "蓝装"
    return "蓝装" if condition_count <= 2 else "黄装"


def magic_route(
    base_name: str,
    quality: str,
    *,
    condition_count: int = 0,
) -> OCRQueryRoute | None:
    quality_key = compact(quality)
    if base_name == "大型护身符":
        # Large charms are only supported when an exact dark unique
        # identity was resolved earlier in the pipeline.
        return None
    if compact(base_name) == compact("珠宝"):
        if quality_key in {"蓝装", "蓝色珠宝"}:
            return OCRQueryRoute("blue_jewel")
        if quality_key in {"黄装", "黄色珠宝"}:
            return OCRQueryRoute("rare_jewel")
        # A color-ambiguous jewel must be confirmed by the user rather
        # than silently choosing one quality.
        return None
    tier = magic_quality(quality, condition_count)
    if base_name == "超大护身符":
        return OCRQueryRoute("grand_charm_blue") if tier == "蓝装" else None
    if base_name == "小型护身符":
        return OCRQueryRoute("small_charm_blue") if tier == "蓝装" else None
    page_base = _page_base(base_name)
    exact_page_codes = {
        str(base.get("code") or "")
        for base in _PAGE_BASE_ROWS.values()
        if compact(base.get("name") or "") == compact(base_name)
    }
    code = (
        str(page_base.get("code") or "")
        if page_base is not None
        else ""
        if len(exact_page_codes) > 1
        else _row_code(base_name)
    )
    row = base_info._base_row(base_name)
    if page_base is not None and page_base.get("weapon_kind"):
        slot, subtype = "weapon", page_base["weapon_kind"]
    else:
        slot, subtype = item_affixes._slot_for_base(row, base_name)
    if slot == 'weapon':
        from blue_weapon_query import TYPE_BY_CODE
        if TYPE_BY_CODE.get(code) in {'标枪', '长矛'}:
            subtype = TYPE_BY_CODE[code]
    if tier == "蓝装":
        if slot in {"ring", "amulet", "gloves"}:
            return OCRQueryRoute("blue_accessory", slot=slot)
        if slot == "body":
            return OCRQueryRoute(
                "blue_armor",
                code,
                family="body",
                slot=slot,
            )
        if slot == "offhand" and (
            code == str(offhand_shield_query.MONARCH_BASE["code"])
            or code in PALADIN_SHIELD_CODES
        ):
            return OCRQueryRoute(
                "blue_armor",
                code,
                family="shield",
                slot=slot,
            )
        if slot == "helmet":
            family = (
                "barbarian"
                if code in BARBARIAN_HELMET_CODES or (row or {}).get("item_type") == "phlm"
                else "druid"
                if code in DRUID_HELMET_CODES or (row or {}).get("item_type") == "pelt"
                else "circlet"
                if (row or {}).get("item_type") == "circ"
                else "general"
            )
            return OCRQueryRoute(
                "blue_helmet",
                code,
                family=family,
                slot=slot,
            )
        if slot == "weapon" and subtype:
            category = (
                "长矛"
                if subtype == "长矛"
                and code in blue_weapon_query.AMAZON_SPEAR_CODES
                else subtype
            )
            return OCRQueryRoute(
                "blue_weapon",
                code,
                weapon_kind=category,
                slot=slot,
            )
        return None
    if tier == "手工装" and base_name == "手套":
        return OCRQueryRoute("crafted", slot="gloves")
    if tier == "手工装" and not crafted_rules.supported(slot, code):
        return None
    if tier in {"黄装", "手工装"}:
        mode = "crafted" if tier == "手工装" else "yellow_accessory"
        if slot in {
            "weapon", "helmet", "offhand", "body",
            "belt", "gloves", "boots", "ring", "amulet",
        }:
            return OCRQueryRoute(
                mode,
                code,
                weapon_kind=subtype if slot == "weapon" else "",
                slot=slot,
            )
    return None


def currency_route(lines: tuple[str, ...] | list[str]) -> OCRQueryRoute | None:
    normalized_lines = [(compact(line), line) for line in lines if line]
    candidates = []
    for item in currency_query.ITEMS:
        labels = {
            compact(item.get("label") or ""),
            compact(item.get("keyword") or ""),
        }
        combined = compact(
            f"{item.get('card') or ''} {item.get('label') or ''}"
        )
        labels.discard("")
        for index, (line_key, _line) in enumerate(normalized_lines):
            if combined and combined in line_key:
                candidates.append((
                    (5, len(combined), -index),
                    item["key"],
                ))
            for label in labels:
                if not label:
                    continue
                if line_key == label:
                    score = (4, len(label), -index)
                elif label in line_key:
                    score = (3, len(label), -index)
                else:
                    continue
                candidates.append((score, item["key"]))
    if not candidates:
        return None
    return OCRQueryRoute("currency", currency_key=max(candidates)[1])


def _source_key(key: str, label: str) -> str:
    value = key or ""
    for prefix in ("skill_tab:", "class:"):
        if value.startswith(prefix):
            return compact(value[len(prefix):])
    if value.startswith("staff_skill:"):
        return compact(value.rsplit(":", 1)[-1])
    return compact(value or label)


def condition_match_score(match, candidate: dict) -> int:
    source_key = _source_key(
        getattr(getattr(match, "definition", None), "key", ""),
        getattr(getattr(match, "definition", None), "label", ""),
    )
    candidate_key = compact(candidate.get("key") or "")
    if source_key and source_key == candidate_key:
        return 100
    source_values = {
        compact(getattr(getattr(match, "definition", None), "label", "")),
        *(
            compact(value)
            for value in getattr(
                getattr(match, "definition", None),
                "aliases",
                (),
            )
        ),
    }
    candidate_values = {
        compact(candidate.get("label") or ""),
        compact(candidate.get("key") or ""),
        *(
            compact(value)
            for value in candidate.get("aliases", ())
        ),
    }
    source_values.discard("")
    candidate_values.discard("")
    intersection = source_values & candidate_values
    if intersection:
        return 50 + max(len(value) for value in intersection)
    if any(
        len(source) >= 2
        and len(target) >= 2
        and (source in target or target in source)
        for source in source_values
        for target in candidate_values
    ):
        return 20
    return 0


def matching_condition(match, candidates: tuple[dict, ...]) -> dict | None:
    scored = [
        (condition_match_score(match, candidate), index, candidate)
        for index, candidate in enumerate(candidates)
    ]
    valid = [row for row in scored if row[0] > 0]
    if not valid:
        return None
    return max(valid, key=lambda row: (row[0], -row[1]))[2]


CONDITION_PROVIDERS = {
    "grand_charm_blue": lambda category: grand_charm_query.affixes_for_category(
        category,
        "",
    ),
    "small_charm_blue": lambda category: small_charm_query.affixes_for_category(
        category
    ),
    "blue_jewel": lambda category: blue_jewel_query.affixes_for_category(
        category
    ),
    "rare_jewel": lambda category: rare_jewel_query.affixes_for_category(
        category
    ),
}


def field_text(values, *keys):
    """Distinguish explicit numeric zero from missing/cleared OCR inputs."""
    for key in keys:
        if key in values and values[key] is not None:
            return str(values[key]).strip()
    return ""
