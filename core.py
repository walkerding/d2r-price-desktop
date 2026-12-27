# -*- coding: utf-8 -*-
"""Native desktop adapter around the existing D2R price core.

This prototype deliberately has no HTTP server and no WebView. Qt calls these
functions directly. The existing project remains read-only and supplies the
item database, samples, and DD373 adapters.
"""
from __future__ import annotations

import json
import re
import statistics
import griffon
import sys
import urllib.request
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from app_paths import (
    CATALOG_PATH,
    DATABASE_PATH,
    LOCAL_CACHE,
    LOCAL_RUNTIME,
    SAMPLE_DIR,
    SOURCE_ROOT,
    USER_DATA_ROOT,
    ensure_user_data_dirs,
)
import base_info
import item_capabilities as caps

if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

from d2rprice import catalog as item_catalog, equipment_query, template_parse  # noqa: E402
from d2rprice.affix_parse import (  # noqa: E402
    MutexGroup,
    MutexOption,
    ParsedAffix,
    parse_title,
)
from d2rprice.catalog import _mutex_aliases  # noqa: E402
from d2rprice.channels.dd373.channel import Dd373Channel  # noqa: E402
from d2rprice.channels.dd373.urls import all_realms, default_realm, realm_for  # noqa: E402
from d2rprice.domain import (  # noqa: E402
    WARNING_PARSE_BROKEN,
    WARNING_RATE_LIMITED,
    WARNING_REALLY_EMPTY,
    WARNING_RELAXED,
)
from d2rprice.fetch import Fetcher  # noqa: E402
from d2rprice.models import Query  # noqa: E402
from rainbow_facet import parse_title as parse_rainbow_title  # noqa: E402
from unique_skill_pools import (  # noqa: E402
    ORMUS_SKILL_NAMES,
    mask_ormus_random_skill,
    ormus_random_skill,
    ormus_skill_group,
)

ensure_user_data_dirs()

BLIND_WORDS = (
    "未鉴定", "未辨识", "未辩识", "未鉴识", "未辨认",
    "概率出", "随机发", "任选",
)

# Common seller wording shared by many unique items. Explicit database
# writings still take priority; these only fill gaps so each item does not need
# to repeat the same `MF` / `LL` / `闪电伤害吸收` aliases manually.
from affix_registry import DEFAULT_AFFIX_WRITINGS, EXTRA_AFFIX_WRITINGS, aliases as affix_aliases

SUNDER_RESISTANCE_FIELDS = {
    "renewed-black-cleft": (
        "敌人的魔法抗性",
        ("魔法抗性", "魔法抗", "魔抗", "抗魔"),
        "魔法",
    ),
    "renewed-flame-rift": (
        "敌人的火焰抗性",
        ("火焰抗性", "火焰抗", "火抗", "抗火", "火炕"),
        "火焰",
    ),
    "renewed-cold-rupture": (
        "敌人的冰霜抗性",
        ("冰霜抗性", "冰霜抗", "冰抗", "抗冰", "寒抗"),
        "冰霜",
    ),
    "renewed-crack-of-the-heavens": (
        "敌人的闪电抗性",
        ("闪电抗性", "闪电抗", "电抗", "抗电", "雷抗"),
        "闪电",
    ),
    "renewed-rotting-fissure": (
        "敌人的毒素抗性",
        ("毒素抗性", "毒素抗", "毒抗", "抗毒"),
        "毒素",
    ),
    "renewed-bone-break": (
        "敌人的物理伤害抗性",
        ("物理伤害抗性", "物理抗性", "物理抗", "物抗"),
        "物理伤害",
    ),
}

BARE_NON_RESISTANCE_SUFFIX = re.compile(
    r"^(?:"
    r"物免|减伤|魔伤|火伤|冰伤|电伤|毒伤|生命|法力|防御|"
    r"打击|恢复|高跑|跑速|属性|力量|敏捷|体力|精力|"
    r"经验|金币|寻魔|增强|强化|"
    r"MF|EG|FHR|FRW|ED|DR|MDR"
    r")",
    re.I,
)

# The legacy source stores the two latent physical fields as display text with
# an empty placeholder (`火焰抗性-()`). Translate those malformed labels to the
# same canonical property names used by the renewed versions.
LATENT_SUNDER_FIELDS = {
    "latent-flame-rift": (
        "火焰抗性-(",
        "-{v1}%敌人的火焰抗性",
        ("火抗", "抗火", "火焰抗性"),
    ),
    "latent-cold-rupture": (
        "冰霜抗性-(",
        "-{v1}%敌人的冰霜抗性",
        ("冰抗", "抗冰", "冰霜抗性"),
    ),
    "latent-crack-of-the-heavens": (
        "闪电抗性-(",
        "-{v1}%敌人的闪电抗性",
        ("电抗", "抗电", "闪电抗性"),
    ),
    "latent-rotting-fissure": (
        "毒素抗性-(",
        "-{v1}%敌人的毒素抗性",
        ("毒抗", "抗毒", "毒素抗性"),
    ),
    "latent-black-cleft": (
        "魔法抗性-(",
        "-{v1}%敌人的魔法抗性",
        ("魔抗", "抗魔", "魔法抗性"),
    ),
    "latent-bone-break": (
        "受到的物理伤害降低-(",
        "-{v1}%敌人的物理伤害抗性",
        ("物抗", "物理抗性", "物理伤害抗性"),
    ),
}

QUALITATIVE_MARKERS = (
    ("准满变", ("准满变", "差1", "差一")),
    ("满变", ("满变", "全满")),
    ("高变量", ("高变量",)),
    ("极品", ("准极品", "极品")),
    ("随机变量", ("随机", "变量如图")),
)


@dataclass(frozen=True)
class QuerySettings:
    source: str = "sample"
    max_pages: int | None = None
    keyword_limit: int | None = None
    season: str = ""
    mode: str = ""
    version: str = ""
    ranges: dict[str, tuple[float, float]] | None = None
    mine: dict[str, float] | None = None
    mutex: tuple[str, ...] = ()
    states: dict[str, str] | None = None
    cookie_header: str = ""


STANDARDIZATION_SCHEMA_VERSION = 1


@dataclass
class StandardizedListing:
    """One DD373 title in the canonical format used by filtering and UI."""

    slug: str
    title: str
    price: str
    url: str = ""
    shop_number: str = ""
    values: dict[str, int] | None = None
    value_labels: dict[str, str] | None = None
    mutex: list[str] | None = None
    mutex_values: dict[str, int] | None = None
    derived: dict[str, object] | None = None
    jewel: dict[str, int] | None = None
    final_values: dict[str, int] | None = None
    overflow: dict[str, int] | None = None
    conflicts: dict[str, tuple[int, ...]] | None = None
    qualitative: list[str] | None = None
    sale_scope: str = "single"
    bundle_reason: str = ""
    identity_confident: bool = True
    confidence: str = "partial"
    missing_fields: list[str] | None = None
    notes: list[str] | None = None

    def as_row(self) -> dict:
        return {
            "schema_version": STANDARDIZATION_SCHEMA_VERSION,
            "slug": self.slug,
            "title": self.title,
            "price": self.price,
            "url": self.url,
            "shop_number": self.shop_number,
            "values": dict(self.values or {}),
            "value_labels": dict(self.value_labels or {}),
            "mutex": list(self.mutex or []),
            "mutex_values": dict(self.mutex_values or {}),
            "derived": dict(self.derived or {}),
            "jewel": dict(self.jewel) if self.jewel is not None else None,
            "final_values": dict(self.final_values or {}),
            "overflow": dict(self.overflow or {}),
            "conflicts": dict(self.conflicts or {}),
            "qualitative": list(self.qualitative or []),
            "sale_scope": self.sale_scope,
            "bundle_reason": self.bundle_reason,
            "identity_confident": self.identity_confident,
            "confidence": self.confidence,
            "missing_fields": list(self.missing_fields or []),
            "notes": list(self.notes or []),
        }


@dataclass(frozen=True)
class JewelInfo:
    reduced: int
    added: int
    system: str = ""
    count: int = 1
    is_new: bool = False

    @property
    def plausible(self) -> bool:
        low, high = (5, 10) if self.is_new else (3, 5)
        return (
            self.count == 1
            and low <= self.reduced <= high
            and low <= self.added <= high
        )

    def as_dict(self) -> dict:
        return {
            "reduced": self.reduced,
            "added": self.added,
            "system": self.system,
            "count": self.count,
            "is_new": self.is_new,
            "plausible": self.plausible,
        }


def _load_database() -> dict:
    return equipment_query.load_database(DATABASE_PATH)


DB = _load_database()


def load_cookie_header(
    runtime: Path,
    *,
    filename: str = "dd373-cookies.txt",
    session_filename: str = "dd373-session.json",
) -> str:
    """Load the verified DD373 cookie header from text or Playwright JSON."""
    runtime = Path(runtime)
    text_file = runtime / filename
    if text_file.is_file():
        header = text_file.read_text(encoding="utf-8").strip()
        if header:
            return header

    session_file = runtime / session_filename
    if not session_file.is_file():
        return ""
    try:
        cookies = json.loads(session_file.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return ""
    if not isinstance(cookies, list):
        return ""

    by_name: dict[str, str] = {}
    for cookie in cookies:
        if not isinstance(cookie, dict):
            continue
        domain = str(cookie.get("domain") or "").lower()
        name = str(cookie.get("name") or "").strip()
        value = cookie.get("value")
        if "dd373.com" not in domain or not name or not value:
            continue
        by_name[name] = str(value)
    return "; ".join(f"{name}={value}" for name, value in by_name.items())


def all_items() -> list[dict]:
    """Return lightweight records used by the item browser."""
    items = []
    for slug, item in DB.items():
        names = item.get("names") or {}
        base = item.get("base") or {}
        items.append({
            "slug": slug,
            "name": item.get("display_name") or names.get("cn") or slug,
            "canonical_name": names.get("cn") or slug,
            "name_en": names.get("en") or "",
            "name_tw": names.get("tw") or "",
            "alias": names.get("orig") or "",
            "aliases": item.get("aliases") or "",
            "search": item.get("search") or "",
            "slot": item.get("slot") or "其他",
            "base": base.get("cn") or "",
            "grade": base.get("grade") or "",
            "weapon_kind": item.get("weapon_kind") or "",
            "value_tier": item.get("value_tier") or "other",
            "status": item.get("status") or "",
            "has_samples": (SAMPLE_DIR / f"{slug}.json").is_file(),
            "has_fetch_override": bool(item.get("fetch")),
        })
    items.sort(key=lambda row: (row["slot"], row["name"]))
    return items


ITEMS = all_items()
ITEMS_BY_SLUG = {row["slug"]: row for row in ITEMS}

SLOT_SEARCH_ALIASES = {
    "项链": ("项链", "护符", "amulet"),
    "戒指": ("戒指", "ring"),
    "头盔": ("头盔", "helm", "helmet"),
    "头盔（野蛮人专用）": ("头盔", "野蛮人头盔", "barbarian helm"),
    "头盔（德鲁伊专用）": ("头盔", "德鲁伊头盔", "druid pelt"),
    "衣服": ("衣服", "胸甲", "护甲", "body armor"),
    "腰带": ("腰带", "belt"),
    "手套": ("手套", "gloves"),
    "鞋子": ("鞋子", "靴子", "靴", "boots"),
    "武器": ("武器", "weapon"),
    "副手（盾牌）": ("副手", "盾牌", "shield"),
    "副手（圣骑士专用）": ("副手", "盾牌", "圣骑士盾", "paladin shield"),
    "副手（死灵专用）": ("副手", "死灵首级", "尿壶", "necro head"),
    "副手（术士专用）": ("副手", "术士书", "魔典", "宝典", "warlock book"),
    "UGC": ("护身符", "超大护身符", "超大符咒", "grand charm"),
    "ULC": ("护身符", "大型护身符", "火炬", "torch"),
    "USC": ("护身符", "小型护身符", "毁灭", "annihilus"),
    "镶嵌物": ("珠宝", "珠子", "镶嵌物", "jewel"),
}


def search_items(needle: str, items: list[dict] | None = None) -> list[dict]:
    needle = (needle or "").strip().casefold()
    if not needle:
        return list(items or ITEMS)
    found = []
    for row in items or ITEMS:
        slot = row.get("slot", "")
        haystack = " ".join((
            row.get("name", ""),
            row.get("canonical_name", ""),
            row.get("name_en", ""),
            row.get("name_tw", ""),
            row.get("alias", ""),
            row.get("aliases", ""),
            row.get("search", ""),
            row.get("slug", ""),
            row.get("base", ""),
            slot,
            *SLOT_SEARCH_ALIASES.get(slot, ()),
        )).casefold()
        if needle in haystack:
            found.append(row)
    return found


OTHER_ITEM_NAMES = tuple(sorted({
    name
    for slug, item in DB.items()
    if slug != "rainbow-facet"
    for name in (
        item.get("display_name"),
        *(
            (item.get("names") or {}).get(key)
            for key in ("cn", "tw", "orig")
        ),
        *(
            value.strip()
            for value in (item.get("aliases") or "").split(",")
        ),
    )
    if isinstance(name, str) and len(name) >= 2
}, key=len, reverse=True))
ITEM_DISPLAY_NAMES = tuple(sorted({
    (name, slug)
    for slug, item in DB.items()
    for name in (
        item.get("display_name"),
        *(
            (item.get("names") or {}).get(key)
            for key in ("cn", "tw", "orig")
        ),
        *(
            value.strip()
            for value in (item.get("aliases") or "").split(",")
        ),
    )
    if isinstance(name, str) and len(name) >= 2
}, key=lambda pair: len(pair[0]), reverse=True))
ITEM_IDENTITY_NAMES = tuple(sorted({
    (name, slug)
    for slug, item in DB.items()
    for name in (
        item.get("display_name"),
        (item.get("names") or {}).get("cn"),
        (item.get("names") or {}).get("tw"),
        (item.get("names") or {}).get("orig"),
    )
    if isinstance(name, str) and len(name) >= 2
}, key=lambda pair: len(pair[0]), reverse=True))


def currency_cards() -> list[dict]:
    try:
        bundle = item_catalog.load_catalog(CATALOG_PATH)
        cards = item_catalog.build_cards(bundle)
    except Exception:
        return []
    return [
        {
            "name": card.name,
            "chips": [
                {
                    "label": chip.label,
                    "kind": chip.kind,
                    "type_id": chip.type_id,
                    "sub_type_id": chip.sub_type_id,
                    "keyword": chip.keyword,
                }
                for chip in card.chips
            ],
        }
        for card in cards
    ]


def _known_names_for_item(item: dict) -> set[str]:
    names = item.get("names") or {}
    values = [
        item.get("display_name"),
        names.get("cn"),
        names.get("tw"),
        names.get("orig"),
        *((item.get("aliases") or "").split(",")),
    ]
    return {
        value.strip()
        for value in values
        if isinstance(value, str) and len(value.strip()) >= 2
    }


FORM_INCAPABLE_SLOTS = frozenset({
    "戒指", "项链", "护身符", "珠宝", "咒符",
    "超大护身符", "大型护身符", "小型护身符",
})
NO_ETHEREAL_BASES = frozenset({"相位之刃"})


def _item_base_code(item):
    return (base_info.base_row((item.get("base") or {}).get("cn") or "") or {}).get("code","")


def _item_slot_key(item):
    return {"戒指":"ring", "项链":"amulet", "手套":"gloves", "鞋子":"boots", "靴子":"boots", "腰带":"belt"}.get(item.get("slot"), "")


def _natural_item_form(item: dict) -> str | None:
    """Return a form fixed by the unique item definition, if any."""
    for entry in item.get("affixes") or []:
        text = entry.get("text") or entry.get("t") or ""
        if "无形的" in text:
            return "无形"
    if (item.get("base") or {}).get("cn") in NO_ETHEREAL_BASES:
        return "有型"
    return None


def _supports_form_state(item: dict) -> bool:
    return (
        item.get("slot") not in FORM_INCAPABLE_SLOTS
        and caps.allows_ethereal(_item_base_code(item),"unique")
        and _natural_item_form(item) is None
    )


def _implicit_defense_info(item: dict) -> dict | None:
    """Return base defense bounds for armor without its own defense affix.

    Items such as Harlequin Crest have no enhanced-defense variable, so their
    rolled defense is simply the underlying armor base's normal range. It is
    still a real market filter and must be exposed alongside ordinary variable
    affixes. Items that already contain a defense/ED affix are left untouched.
    """
    base_name = (item.get("base") or {}).get("cn") or ""
    base = base_info.base_row(base_name)
    if not base or base.get("category") != "armor":
        return None
    minimum = base.get("minimum_defense")
    maximum = base.get("maximum_defense")
    if (
        not isinstance(minimum, int)
        or not isinstance(maximum, int)
        or minimum <= 0
        or maximum < minimum
    ):
        return None
    texts = []
    for entry in item.get("affixes") or []:
        texts.extend((entry.get("text") or "", entry.get("t") or ""))
        texts.extend(
            option.get("t") or ""
            for option in entry.get("one_of") or ()
        )
    if any("防御" in equipment_query._clean(text) for text in texts if text):
        return None
    normal = (minimum, maximum)
    ethereal = (minimum * 3 // 2, maximum * 3 // 2)
    return {
        "normal": normal,
        "ethereal": ethereal,
        "all": (normal[0], ethereal[1]),
    }


ELEMENTAL_SKILL_DAMAGE_FIELDS = {
    "闪电": "闪电技能伤害",
    "雷电": "闪电技能伤害",
    "火焰": "火焰技能伤害",
    "冰霜": "冰霜技能伤害",
    "毒素": "毒素技能伤害",
    "魔法": "魔法技能伤害",
    "电": "闪电技能伤害",
    "雷": "闪电技能伤害",
    "火": "火焰技能伤害",
    "冰": "冰霜技能伤害",
    "毒": "毒素技能伤害",
    "魔": "魔法技能伤害",
}


def _extract_elemental_skill_damage(title: str, config) -> dict[str, int]:
    """Recover compact wording such as ``18电 18火`` or ``20电伤``.

    Sellers regularly omit the suffix 伤害. The generic one-character writes
    are too ambiguous for aligned-number parsing, so this parser only accepts
    a number directly attached to an elemental token and never crosses a
    resistance/jewel wording boundary.
    """
    ranges = {
        affix.name: (affix.minimum, affix.maximum)
        for affix in config.affixes
        if affix.name in set(ELEMENTAL_SKILL_DAMAGE_FIELDS.values())
    }
    if not ranges:
        return {}
    element_pattern = "|".join(
        re.escape(value)
        for value in sorted(ELEMENTAL_SKILL_DAMAGE_FIELDS, key=len, reverse=True)
    )
    pattern = re.compile(
        rf"(?<![\d\-－−])\+?\s*(\d{{1,3}})\s*[%％]?\s*"
        rf"(?:满(?:变)?)?\s*({element_pattern})"
        rf"(?:技能伤害|伤(?:害)?|系(?:伤害)?|"
        rf"(?!抗|免|吸|珠|板|蛋|球|蛋白|技能|充能))"
    )
    found: dict[str, set[int]] = {}
    for match in pattern.finditer(title):
        name = ELEMENTAL_SKILL_DAMAGE_FIELDS[match.group(2)]
        if name not in ranges:
            continue
        value = int(match.group(1))
        minimum, maximum = ranges[name]
        if minimum <= value <= maximum:
            found.setdefault(name, set()).add(value)
    return {
        name: values.pop()
        for name, values in found.items()
        if len(values) == 1
    }


def _mask_item_names(item: dict, title: str) -> str:
    """Blank known item names before short aliases are matched.

    Otherwise a one-character resistance alias such as ``火`` can be found in
    the item's own name ``火焰裂隙`` and make a mutex group look ambiguous.
    """
    masked = title
    for name in sorted(_known_names_for_item(item), key=len, reverse=True):
        masked = re.sub(re.escape(name), lambda found: " " * len(found.group(0)), masked)
    return masked


def _identity_conflict_from_longer_name(slug: str, title: str) -> str:
    """Return another item name when this title only contains it as a prefix.

    `鬼火` is a real item, but every occurrence of it in `鬼火投射者` belongs
    to the longer item name. Treating that title as ghostflame creates phantom
    structured fields and pollutes the comparable set.
    """
    item = DB[slug]
    current_names = _known_names_for_item(item)
    for current_name in current_names:
        if current_name not in title:
            continue
        for other_name, other_slug in ITEM_DISPLAY_NAMES:
            if (
                other_slug != slug
                and len(other_name) > len(current_name)
                and other_name not in current_names
                and current_name in other_name
                and other_name in title
                and current_name not in title.replace(other_name, "")
            ):
                return other_name
    return ""


REFERENCE_MARKER = re.compile(
    r"(?:完美|廉价|平民|低配|下位|上位)?(?:平替|替代|代餐)"
)


def _identity_conflict_from_reference_context(slug: str, title: str) -> str:
    """Reject titles where the requested item is only a comparison target."""
    current_names = _known_names_for_item(DB[slug])
    for current_name in current_names:
        if current_name not in title:
            continue
        for other_name, other_slug in ITEM_DISPLAY_NAMES:
            if (
                other_slug == slug
                or other_name not in title
                or other_name in current_names
            ):
                continue
            current_then_marker = re.search(
                rf"{re.escape(current_name)}.*?"
                rf"{REFERENCE_MARKER.pattern}.*?"
                rf"{re.escape(other_name)}",
                title,
            )
            other_then_current = re.search(
                rf"{re.escape(other_name)}.*?"
                rf"(?:是|作为|用作|算)?.*?"
                rf"{re.escape(current_name)}.*?"
                rf"{REFERENCE_MARKER.pattern}",
                title,
            )
            if current_then_marker or other_then_current:
                return other_name
    return ""


def _identity_conflict_from_gift_context(slug: str, title: str) -> str:
    """Detect titles where the requested item is only a giveaway.

    `矮人之星送地狱阔步` is a Dwarf Star listing that includes Infernostride as
    a free gift. It must not be priced as an Infernostride listing.
    """
    item = DB[slug]
    current_names = _known_names_for_item(item)
    gift_prefix = re.compile(
        r"(?:赠送|附送|加送|(?<![传元发])送|(?<!赠)赠)"
        r"\s*[：:]?\s*$"
    )
    for current_name in current_names:
        position = title.find(current_name)
        while position >= 0:
            prefix = title[:position].rstrip(" ，,。:：-")
            context = prefix[-8:]
            gift_match = gift_prefix.search(context)
            if gift_match:
                for other_name, other_slug in ITEM_DISPLAY_NAMES:
                    if other_slug != slug and other_name in prefix:
                        return other_name
                main_end = len(prefix) - len(context) + gift_match.start()
                main_text = prefix[:main_end].strip(" ，,。:：-")
                if main_text:
                    return "其他主商品"
            position = title.find(current_name, position + 1)
    return ""


def _sunder_version_conflict(slug: str, title: str) -> str:
    if not slug.startswith(("latent-", "renewed-")):
        return ""
    current = DB[slug]
    display_name = current.get("display_name") or ""
    short_name = display_name[-2:] if display_name else ""
    if not short_name:
        return ""

    counterpart_slug = (
        slug.replace("latent-", "renewed-", 1)
        if slug.startswith("latent-")
        else slug.replace("renewed-", "latent-", 1)
    )
    counterpart = DB.get(counterpart_slug) or {}

    def full_names(item: dict) -> tuple[str, ...]:
        names = item.get("names") or {}
        return tuple(
            name
            for name in (names.get("cn"), names.get("tw"))
            if isinstance(name, str) and len(name) >= 4
        )

    upgraded_names = full_names(counterpart if slug.startswith("latent-") else current)
    latent_names = full_names(counterpart if slug.startswith("renewed-") else current)
    upgraded_name = next(
        (name for name in upgraded_names if name in title),
        "",
    )
    latent_name = next(
        (name for name in latent_names if name in title),
        "",
    )

    upgraded = bool(upgraded_name) or bool(re.search(
        rf"(?<!未)(?<!可)(?<!没)(?<!不)"
        rf"(?:升级后的?|升级){re.escape(short_name)}"
        rf"|焕新的|新生",
        title,
    ))
    latent = bool(latent_name) or bool(re.search(
        rf"未升级{re.escape(short_name)}|潜在|潜伏|可升级|不可升级|"
        rf"不能升级|没升级|不升级",
        title,
    ))
    if upgraded and latent:
        return "标题同时包含升级和未升级版本信息"
    if slug.startswith("latent-") and upgraded:
        return "标题描述的是升级后的破免板"
    if slug.startswith("renewed-") and latent:
        return "标题描述的是未升级的破免板"

    if slug.startswith("latent-"):
        # The renewed charms are the only versions with these additional
        # property groups. Seeing one in a latent listing means the seller is
        # describing a different version, even if they also pasted the old
        # item name into the title.
        renewed_property = re.search(
            r"\d+\s*(?:生命|法力|MF|EG|FHR|FRW|高跑|跑速|"
            r"打击回复|全属性|伤害降低|MDR|DR|"
            r"火焰技能伤害|冰霜技能伤害|闪电技能伤害|"
            r"毒素技能伤害|魔法技能伤害|火伤|冰伤|电伤|毒伤)",
            title,
            re.I,
        )
        if renewed_property:
            return "标题属性符合升级后的破免板，不属于未升级版"
    return ""


def _normalize_item_field(slug: str, field: dict) -> dict:
    """Return a parser/UI field with canonical labels for malformed data."""
    override = LATENT_SUNDER_FIELDS.get(slug)
    if override is None:
        return field
    prefix, display_text, extra_writings = override
    if not field["text"].startswith(prefix):
        return field
    normalized = dict(field)
    normalized["text"] = display_text
    normalized["writings"] = list(dict.fromkeys(
        (*field.get("writings", ()), *extra_writings)
    ))
    return normalized


def _normalize_sunder_title(slug: str, title: str) -> str:
    """Expand compact resistance wording used for renewed sunder charms."""
    definition = SUNDER_RESISTANCE_FIELDS.get(slug)
    if definition is None:
        return title
    field_name, aliases, _element = definition
    alias_pattern = "|".join(
        re.escape(alias)
        for alias in sorted(aliases, key=len, reverse=True)
    )
    marked_pattern = re.compile(
        rf"(?:减|[-－−])\s*((?:[5-9]|10))\s*"
        rf"(?:敌人的?)?(?:{alias_pattern})(?:性)?",
        re.I,
    )
    title = marked_pattern.sub(
        lambda found: f"{found.group(1)}{field_name}",
        title,
    )

    # Compact listings often omit the resistance wording entirely:
    # `新破电-10极品...`, `-10满破电...`, `极品破电板-10/7高跑`.
    # The item identity already fixes the resistance element, so a single
    # remaining negative value in this field's legal range is unambiguous.
    # Values followed by another known suffix stay untouched.
    bare_pattern = re.compile(r"(?<!\d)[-－−]\s*((?:[5-9]|10))(?!\d)")

    def replace_bare(found: re.Match[str]) -> str:
        tail = title[found.end():].lstrip(" \t/／,，:：;；%％")
        if BARE_NON_RESISTANCE_SUFFIX.match(tail):
            return found.group(0)
        return f"{found.group(1)}{field_name}"

    return bare_pattern.sub(replace_bare, title)


def _sunder_resistance_value(
    slug: str,
    title: str,
) -> tuple[str, int] | None:
    """Read the signed enemy-resistance option of an upgraded sunder charm.

    The generic aligned-number parser only sees the numeric magnitude. In the
    first sunder mutex group, "电/冰/毒" are also aliases of elemental skill
    damage, so a title such as ``-10电抗`` is otherwise recorded as +10 damage.
    This parser uses the sign and the item identity before alignment.
    """
    definition = SUNDER_RESISTANCE_FIELDS.get(slug)
    if definition is None:
        return None
    field_name, aliases, _element = definition
    alias_pattern = "|".join(
        re.escape(alias)
        for alias in sorted(aliases, key=len, reverse=True)
    )
    marked_pattern = re.compile(
        rf"(?:减|[-－−])\s*((?:[5-9]|10))\s*"
        rf"(?:敌人的?)?(?:{alias_pattern}|抗)(?:性)?",
        re.I,
    )
    marked_matches = list(marked_pattern.finditer(title))
    marked_values = {int(found.group(1)) for found in marked_matches}
    if len(marked_values) == 1:
        return field_name, marked_values.pop()
    if len(marked_values) > 1:
        return None

    bare_pattern = re.compile(r"(?<!\d)[-－−]\s*((?:[5-9]|10))(?!\d)")
    bare_values = []
    for found in bare_pattern.finditer(title):
        tail = title[found.end():].lstrip(" \t/／,，:：;；%％")
        if BARE_NON_RESISTANCE_SUFFIX.match(tail):
            continue
        bare_values.append(int(found.group(1)))
    unique = set(bare_values)
    if len(unique) == 1:
        return field_name, unique.pop()
    return None


def _sunder_positive_resistance_value(
    slug: str,
    title: str,
) -> int | None:
    """Read seller shorthand such as ``+10电抗`` meaning skill damage.

    For upgraded sunder charms the first group is one-of: elemental skill
    damage or enemy resistance reduction. Sellers sometimes type ``抗`` for
    the damage branch. The explicit plus sign disambiguates it.
    """
    definition = SUNDER_RESISTANCE_FIELDS.get(slug)
    if definition is None:
        return None
    _field_name, aliases, _element = definition
    alias_pattern = "|".join(
        re.escape(alias)
        for alias in sorted(aliases, key=len, reverse=True)
    )
    pattern = re.compile(
        rf"[+＋]\s*((?:[5-9]|1[0-5]))\s*(?:{alias_pattern})(?:性)?",
        re.I,
    )
    values = {int(found.group(1)) for found in pattern.finditer(title)}
    return values.pop() if len(values) == 1 else None


def _bundle_reason(slug: str, title: str) -> str:
    """Classify multi-item sales so they never enter single-item prices."""
    gift_item = _identity_conflict_from_gift_context(slug, title)
    if gift_item:
        return f"当前物品只是主商品的赠品：{gift_item}"

    package_marker = re.search(
        r"整套|全套|套装|套餐|打包|一对(?:儿)?|任选|先买先挑|买一送一|"
        r"帮打|带打|代打|代练|"
        r"拍\s*1\s*发\s*[2-9一二三四五六七八九]|"
        r"拍\s*[2-9]\s*(?:件|个|把|火炬)?|"
        r"[二三四五六七八九十0-9]+\s*件套",
        title,
    )
    if package_marker:
        return f"标题包含套餐或搭售标记：{package_marker.group(0)}"

    item = DB[slug]
    current_names = _known_names_for_item(item)
    gift_marker = re.search(
        r"赠送|附送|加送|(?<![传元发])送|(?<!赠)赠",
        title,
    )
    if gift_marker and any(name in title for name in current_names):
        trailing = title[gift_marker.end():].strip(" ，,。:：")
        if len(trailing) >= 2:
            return f"标题包含赠品或搭售：{gift_marker.group(0)}"

    if slug == "hellfire-torch" and len(_hellfire_torch_classes(title)) > 1:
        return "标题同时列出多个职业火炬"

    known_slugs = {
        other_slug
        for other_name, other_slug in ITEM_IDENTITY_NAMES
        if other_name in title
    }
    if len(known_slugs) >= 3 and title.count("+") >= 2:
        return "标题组合了多个可识别物品"
    return ""


def _expanded_entry_fields(entry: dict) -> list[dict]:
    """Expand flat or min/max nested range entries into UI/parser fields."""
    if "one_of" in entry:
        return []
    value_range = entry.get("v")
    text = entry.get("t") or ""
    writings = list(entry.get("写法") or ())
    if (
        isinstance(value_range, list)
        and len(value_range) == 2
        and all(isinstance(value, int) for value in value_range)
    ):
        return [{
            "text": text,
            "minimum": value_range[0],
            "maximum": value_range[1],
            "writings": writings,
        }]
    if (
        not isinstance(value_range, list)
        or len(value_range) != 2
        or not all(
            isinstance(pair, list)
            and len(pair) == 2
            and all(isinstance(value, int) for value in pair)
            for pair in value_range
        )
    ):
        return []

    labels = list(entry.get("双变量") or ("下限", "上限"))
    base = text
    for placeholder in ("{v1}", "{v2}"):
        base = base.replace(placeholder, "")
    base = base.strip(" +＋-－")
    return [
        {
            "text": f"{labels[index]}{base}",
            "minimum": pair[0],
            "maximum": pair[1],
            "writings": writings + [labels[index]],
        }
        for index, pair in enumerate(value_range)
    ]


def item_detail(slug: str) -> dict:
    item = DB[slug]
    names = item.get("names") or {}
    base = item.get("base") or {}
    fixed: list[str] = []
    variable: list[dict] = []
    groups: list[dict] = []

    for entry in item.get("affixes") or []:
        if "one_of" in entry:
            groups.append({
                "title": entry.get("title") or "互斥词条",
                "options": [
                    {
                        "text": option.get("t") or "",
                        "display": (
                            (option.get("t") or "")
                            .replace("{v1}", "X")
                            .replace("{v}", "X")
                        ),
                        "name": equipment_query._clean(option.get("t") or ""),
                        "group": option.get("group") or "",
                        "minimum": option.get("lo"),
                        "maximum": option.get("hi"),
                        "default": bool(option.get("default")),
                    }
                    for option in entry.get("one_of") or []
                ],
            })
            continue
        if "text" in entry:
            fixed.append(entry.get("text") or "")
            continue
        for field in _expanded_entry_fields(entry):
            field = _normalize_item_field(slug, field)
            text = field["text"]
            variable.append({
                "key": equipment_query._clean(text),
                "text": text,
                "minimum": field["minimum"],
                "maximum": field["maximum"],
                "writings": list(field["writings"]),
                "counted": True,
            })

    implicit_defense = _implicit_defense_info(item)
    if implicit_defense is not None:
        variable.insert(0, {
            "key": "防御",
            "text": "{v1}防御",
            "minimum": implicit_defense["all"][0],
            "maximum": implicit_defense["all"][1],
            "writings": ["防御", "防御值", "防", "DEF"],
            "counted": True,
            "implicit": True,
        })

    if slug == "ormus-robes":
        fixed = [
            text
            for text in fixed
            if "<技能>" not in text and "<职业>" not in text
        ]
        groups.insert(0, ormus_skill_group())

    fetch = item.get("fetch") or {}
    socket_variable = next(
        (
            row for row in variable
            if "镶孔" in row["text"]
        ),
        None,
    )
    fixed_sockets = max((int(m.group(1)) for text in fixed if (m := re.search(r"镶孔\s*[（(]?\s*(\d+)",text))), default=0)
    natural_sockets = int(socket_variable["maximum"]) if socket_variable is not None else fixed_sockets
    absolute_cap = caps.socket_cap(_item_base_code(item),slot=_item_slot_key(item))
    socket_capacity = natural_sockets if natural_sockets else (0 if absolute_cap == 0 else 1 if any(state.get("key")=="打孔" for state in item.get("states") or []) else 0)
    socket_locked = bool(natural_sockets)
    states = [state for state in item.get("states") or []
              if (state.get("key") != "形态" or _supports_form_state(item))
              and not (state.get("key") in {"打孔","镶嵌"} and socket_capacity == 0)]
    return {
        "slug": slug,
        "name": item.get("display_name") or names.get("cn") or slug,
        "canonical_name": names.get("cn") or slug,
        "name_en": names.get("en") or "",
        "name_tw": names.get("tw") or "",
        "alias": names.get("orig") or "",
        "base": base.get("cn") or "",
        "grade": base.get("grade") or "",
        "slot": item.get("slot") or "",
        "value_tier": item.get("value_tier") or "other",
        "status": item.get("status") or "",
        "search": [word.strip() for word in (item.get("search") or "").split(",")
                   if word.strip()],
        "aliases": [
            word.strip()
            for word in (item.get("aliases") or "").split(",")
            if word.strip()
        ],
        "fixed": fixed,
        "variable": variable,
        "groups": groups,
        "states": states,
        "fetch": fetch,
        "has_samples": (SAMPLE_DIR / f"{slug}.json").is_file(),
        "socket_capacity": socket_capacity,
        "socket_locked": socket_locked,
        "fixed_sockets": fixed_sockets,
        "base_code": _item_base_code(item),
        "natural_form": _natural_item_form(item) or ("有型" if not caps.allows_ethereal(_item_base_code(item),"unique") else None),
        "implicit_defense": implicit_defense is not None,
        "defense_bounds": (
            {
                "不限": list(implicit_defense["all"]),
                "有形": list(implicit_defense["normal"]),
                "无形": list(implicit_defense["ethereal"]),
            }
            if implicit_defense is not None
            else {}
        ),
    }


def realms() -> list[dict]:
    default = default_realm()
    return [
        {
            "season": realm.season,
            "mode": realm.mode,
            "version": realm.version,
            "label": realm.label(),
            "is_default": (
                realm.season == default.season
                and realm.mode == default.mode
                and realm.version == default.version
            ),
        }
        for realm in all_realms()
    ]


def _config_for(item: dict):
    """Build the existing parser config and restore mutually-exclusive aliases.

    The older equipment_query path omitted aliases that catalog.build_parse_plan
    already knew about. We restore them here so the new desktop flow can test
    real player wording such as "毒蛋白".
    """
    config = equipment_query.build_config(item)
    # Treat every ranged affix as a real item property. The old
    # "数字匹配" switch is no longer allowed to hide variables from the UI.
    ranged_fields = [
        _normalize_item_field(item["slug"], field)
        for entry in item.get("affixes") or []
        for field in _expanded_entry_fields(entry)
    ]

    def writings_for(field: dict) -> tuple[str, ...]:
        name = equipment_query._clean(field["text"])
        return affix_aliases(name, field["writings"])

    config.affixes = [
        ParsedAffix(
            name=equipment_query._clean(field["text"]),
            minimum=field["minimum"],
            maximum=field["maximum"],
            writings=writings_for(field),
        )
        for field in ranged_fields
    ]
    config.infos = [
        equipment_query.AffixInfo(
            name=equipment_query._clean(field["text"]),
            minimum=field["minimum"],
            maximum=field["maximum"],
            writings=writings_for(field),
            counted=True,
            key=equipment_query._clean(field["text"]),
        )
        for field in ranged_fields
    ]
    implicit_defense = _implicit_defense_info(item)
    if implicit_defense is not None:
        config.infos.append(equipment_query.AffixInfo(
            name="防御",
            minimum=implicit_defense["all"][0],
            maximum=implicit_defense["all"][1],
            writings=("防御", "防御值", "防", "DEF"),
            counted=True,
            key="防御",
        ))
    repaired = []
    for group in config.groups:
        options = []
        for name, minimum, maximum in group.options:
            options.append(MutexOption(
                name=name,
                minimum=minimum,
                maximum=maximum,
                aliases=tuple(dict.fromkeys((
                    *_mutex_aliases(name),
                    *DEFAULT_AFFIX_WRITINGS.get(name, ()),
                    *EXTRA_AFFIX_WRITINGS.get(name, ()),
                ))),
            ))
        repaired.append(MutexGroup(tuple(options)))
    if item["slug"] == "ormus-robes":
        repaired.append(MutexGroup(tuple(
            MutexOption(
                name=option["name"],
                minimum=option["minimum"],
                maximum=option["maximum"],
            )
            for option in ormus_skill_group()["options"]
        )))
    config.mutex_groups = repaired
    return config


def _matched_mutex_values(title: str, config) -> list[dict]:
    """Return one trusted option and value from each matched mutex group.

    The upstream parser handles most groups, but it treats a short option as
    ambiguous when that text is contained in a longer option, for example
    ``魔法伤害降低`` also matching ``伤害降低``. Resolve those nested matches by
    keeping the longer, more specific option and recover each group's value.
    """
    lower_title = title.casefold()
    matched: list[dict] = []
    for group in config.mutex_groups:
        hits: list[tuple[int, int, int, int]] = []
        for option_index, option in enumerate(group.options):
            candidates = tuple(dict.fromkeys((option.name, *option.aliases)))
            for candidate in candidates:
                if not candidate:
                    continue
                for found in re.finditer(re.escape(candidate.casefold()), lower_title):
                    hits.append((
                        option_index,
                        len(candidate),
                        found.start(),
                        found.end(),
                    ))

        mentioned: set[int] = set()
        for option_index, length, start, end in hits:
            covered_by_longer_option = any(
                other_index != option_index
                and other_length > length
                and other_start <= start
                and end <= other_end
                for other_index, other_length, other_start, other_end in hits
            )
            if not covered_by_longer_option:
                mentioned.add(option_index)
        if len(mentioned) != 1:
            continue

        option = group.options[next(iter(mentioned))]
        values = group._values_of(option, title)
        unique = sorted(set(values))
        if len(unique) != 1:
            continue
        matched.append({
            "name": option.name,
            "key": equipment_query._clean(option.name),
            "value": unique[0],
            "minimum": option.minimum,
            "maximum": option.maximum,
        })
    return matched


def _missing_mutex_fields(detail: dict, mutex_values: dict[str, int]) -> list[str]:
    missing = []
    for index, group in enumerate(detail.get("groups") or [], start=1):
        option_names = {
            option.get("name") or option.get("text") or ""
            for option in group.get("options") or []
        }
        if not option_names & mutex_values.keys():
            title = group.get("title") or "互斥词条"
            missing.append(f"{title} #{index}")
    return missing


def _extract_final_defense(title: str) -> int | None:
    patterns = (
        r"(?:成品)?(?:防御|防)\s*[：:]\s*(\d{1,4})",
        r"(?<![\d强])(?<!强化)(?:成品)?防御\s*(\d{1,4})(?![\d%％])",
        r"(?<!\d)(\d{1,4})\s*(?:点)?(?:防御|防)(?![御光环强化度])",
    )
    for pattern in patterns:
        found = re.search(pattern, title)
        if found:
            return int(found.group(1))
    return None


def _extract_contextual_final_defense(
    slug: str,
    title: str,
    detail: dict,
) -> int | None:
    if not any(row.get("key") == "防御" for row in detail.get("variable") or []):
        return None
    names = [
        name
        for name in (
            (DB[slug].get("names") or {}).get("cn"),
            (DB[slug].get("names") or {}).get("tw"),
            (DB[slug].get("names") or {}).get("orig"),
        )
        if isinstance(name, str) and len(name) >= 2
    ]
    if not names:
        return None
    alternatives = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
    found = re.search(
        rf"(?<!\d)(\d{{1,4}})\s*(?:{alternatives})\s*$",
        title,
    )
    return int(found.group(1)) if found else None


def _qualitative_marks(title: str) -> list[str]:
    marks = []
    for label, words in QUALITATIVE_MARKERS:
        if any(word in title for word in words):
            marks.append(label)
    return marks


def _separate_numeric_alias_suffix(title: str, config) -> str:
    """Insert a boundary between a known alias and a following item name.

    `13冰伤夜翼面纱` otherwise looks like one six-character word. A boundary is
    only added after an alias already configured for the current item.
    """
    aliases = {
        writing
        for affix in config.affixes
        for writing in affix.writings
        if (
            len(writing) >= 2
            and re.search(r"[\u4e00-\u9fff]", writing)
            and writing not in {"防御", "防"}
        )
    }
    for alias in sorted(aliases, key=len, reverse=True):
        title = re.sub(
            rf"(?<!\d)(\d{{1,3}})\s*[%％]?\s*({re.escape(alias)})"
            rf"(?=[\u4e00-\u9fff])",
            r"\1\2 ",
            title,
        )
    return title


def _expand_single_char_resistance_numbers(title: str, config) -> str:
    """Replace `8火6魔` with full field names when that item has those fields."""
    field_names = {info.key for info in config.infos}
    expansions = (
        ("火", "火焰抗性"),
        ("冰", "冰霜抗性"),
        ("电", "闪电抗性"),
        ("毒", "毒素抗性"),
        ("魔", "魔法抗性"),
    )
    for short, full in expansions:
        if not any(full in name for name in field_names):
            continue
        title = re.sub(
            rf"(?<!\d)(\d{{1,3}})\s*{short}(?![\u4e00-\u9fffA-Za-z])",
            rf"\1{full}",
            title,
        )
    return title


def _repair_alias_collisions(title: str, values: dict[str, int], config) -> None:
    """Move ambiguous short aliases back to the more specific property."""
    field_names = {info.key for info in config.infos}
    value = values.get("魔法技能伤害")
    if (
        value is not None
        and "魔法伤害降低" in field_names
        and re.search(
            rf"(?<!\d){value}\s*[%％]?\s*魔法伤害降低",
            title,
        )
    ):
        values.pop("魔法技能伤害", None)
        values["魔法伤害降低"] = value


def _repair_contextual_aliases(
    slug: str,
    title: str,
    values: dict[str, int],
    config,
) -> set[str]:
    """Resolve abbreviations whose meaning depends on the item.

    ``ED`` normally means enhanced damage, but sellers of Silks of the Victor
    commonly list enhanced damage as ``增伤`` and enhanced defense as ``ED``.
    Only resolve that pattern when both labels are explicitly present.
    """
    if slug != "silks-of-the-victor":
        return set()
    damage = re.search(r"(?<!\d)(\d{1,3})\s*(?:增伤|强化伤害)", title)
    defense = re.search(r"(?<!\d)(\d{1,3})\s*(?:ED|ed|防御)", title)
    if damage is None or defense is None:
        return set()
    affixes = {affix.name: affix for affix in config.affixes}
    damage_value = int(damage.group(1))
    defense_value = int(defense.group(1))
    damage_affix = affixes.get("强化伤害")
    defense_affix = affixes.get("强化防御")
    if (
        damage_affix is None
        or defense_affix is None
        or not damage_affix.minimum <= damage_value <= damage_affix.maximum
        or not defense_affix.minimum <= defense_value <= defense_affix.maximum
    ):
        return set()
    values["强化伤害"] = damage_value
    values["强化防御"] = defense_value
    return {"强化伤害"}


def _extract_min_max_damage_fields(
    title: str,
    config,
) -> tuple[str, dict[str, int]]:
    affixes = {affix.name: affix for affix in config.affixes}
    for minimum_name, minimum_affix in affixes.items():
        if not minimum_name.startswith("最小"):
            continue
        maximum_name = "最大" + minimum_name[2:]
        maximum_affix = affixes.get(maximum_name)
        if maximum_affix is None:
            continue
        base = minimum_name[2:]
        suffixes = [base]
        suffixes.extend({
            "冰霜伤害": ("冰伤害", "冰伤"),
            "火焰伤害": ("火伤害", "火伤"),
            "闪电伤害": ("电伤害", "电伤"),
            "毒素伤害": ("毒伤害", "毒伤"),
        }.get(base, ()))
        for suffix in dict.fromkeys(suffixes):
            found = re.search(
                rf"(?<!\d)(\d{{1,3}})\s*[-–—~]\s*(\d{{1,3}})\s*"
                rf"{re.escape(suffix)}",
                title,
            )
            if not found:
                continue
            low, high = int(found.group(1)), int(found.group(2))
            if (
                minimum_affix.minimum <= low <= minimum_affix.maximum
                and maximum_affix.minimum <= high <= maximum_affix.maximum
            ):
                masked = (
                    title[:found.start()]
                    + " " * (found.end() - found.start())
                    + title[found.end():]
                )
                return masked, {
                    minimum_name: low,
                    maximum_name: high,
                }
    return title, {}


_JEWEL_COUNT = {
    "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9,
}
def _direction_words(text):
    return re.sub(r"(减|加)\s*(\d{1,2})\s*(加|减)\s*(\d{1,2})(?=\s*[新老]?[毒冰电火]?[珠猪])",
                  lambda m: m[0].replace("减", "-").replace("加", "+"), text)


_JEWEL_PATTERNS = (
    re.compile(
        r"[-－](\d{1,2})\s*\+\s*(\d{1,2})"
        r"\s*([新老]?)\s*([火冰电毒])?\s*[珠豬猪]"
    ),
    re.compile(
        r"\+(\d{1,2})\s*[-－]\s*(\d{1,2})"
        r"\s*([新老]?)\s*([火冰电毒])?\s*[珠豬猪]"
    ),
    re.compile(
        r"(?<!\d)(\d)(\d)\s*([新老]?)\s*([火冰电毒])?\s*[珠豬猪]"
    ),
)


def _jewel_count_near(title: str, start: int, end: int) -> int:
    before = title[max(0, start - 12):start]
    found = re.search(
        r"([2-9一二三四五六七八九])\s*(?:颗|个|粒)"
        r"(?:\s*(?:镶嵌|镶(?:嵌)?|in))?\s*$",
        before,
        re.I,
    )
    if found:
        token = found.group(1)
        return int(token) if token.isdigit() else _JEWEL_COUNT[token]
    after = title[end:end + 12]
    found = re.search(
        r"^\s*(?:([2-9一二三四五六七八九])\s*(?:颗|个|粒)|"
        r"[xX×]\s*([2-9一二三四五六七八九]))",
        after,
    )
    if found:
        token = found.group(1) or found.group(2)
        return int(token) if token.isdigit() else _JEWEL_COUNT[token]
    return 1


def _parse_single_jewel(title: str) -> JewelInfo | None:
    """Parse one facet-like jewel without stealing unrelated nearby numbers."""
    for index, pattern in enumerate(_JEWEL_PATTERNS):
        found = pattern.search(title)
        if not found:
            continue
        if index == 1:
            added, reduced = int(found.group(1)), int(found.group(2))
        else:
            reduced, added = int(found.group(1)), int(found.group(2))
        age, system = found.group(3), found.group(4) or ""
        return JewelInfo(
            reduced=reduced,
            added=added,
            system=system,
            count=_jewel_count_near(title, found.start(), found.end()),
            is_new=(age == "新" or (age != "老" and max(reduced, added) > 5)),
        )
    return None


def _mask_jewel_descriptions(title: str) -> str:
    for pattern in _JEWEL_PATTERNS:
        title = pattern.sub(lambda found: " " * len(found.group(0)), title)
    return title


TORCH_CLASS_ALIASES = (
    ("野蛮人", "野蛮人技能等级"),
    ("圣骑士", "圣骑士技能等级"),
    ("死灵法师", "死灵法师技能等级"),
    ("德鲁伊", "德鲁伊技能等级"),
    ("德鲁依", "德鲁伊技能等级"),
    ("亚马逊", "亚马逊技能等级"),
    ("刺客", "刺客技能等级"),
    ("法师", "法师技能等级"),
    ("术士", "术士技能等级"),
    ("野人", "野蛮人技能等级"),
    ("骑士", "圣骑士技能等级"),
    ("死灵", "死灵法师技能等级"),
    ("德鲁", "德鲁伊技能等级"),
    ("AMA", "亚马逊技能等级"),
    ("BAR", "野蛮人技能等级"),
    ("PAL", "圣骑士技能等级"),
    ("NEC", "死灵法师技能等级"),
    ("SOR", "法师技能等级"),
    ("DRU", "德鲁伊技能等级"),
    ("ASS", "刺客技能等级"),
    ("WAR", "术士技能等级"),
)


def _hellfire_torch_classes(title: str) -> set[str]:
    return {
        class_name
        for token, class_name in TORCH_CLASS_ALIASES
        if (
            re.search(rf"(?<![A-Za-z]){re.escape(token)}(?![A-Za-z])", title, re.I)
            if token.isascii()
            else token in title
        )
    }


def _hellfire_torch_fields(title: str) -> tuple[str, dict[str, int]]:
    found_classes = _hellfire_torch_classes(title)
    class_name = next(iter(found_classes)) if len(found_classes) == 1 else ""

    def valid_pair(left: str, right: str) -> bool:
        return (
            left.isdigit()
            and right.isdigit()
            and 10 <= int(left) <= 20
            and 10 <= int(right) <= 20
        )

    values: dict[str, int] = {}
    pair_patterns = (
        r"(?<!\d)(\d{1,2})\s*[-–—/，,或]\s*(\d{1,2})(?!\d)",
        r"(?<!\d)(\d{1,2})\s+(\d{1,2})(?!\d)",
        r"(?<!\d)(\d{2})(\d{2})(?!\d)",
    )
    for pattern in pair_patterns:
        for found in re.finditer(pattern, title):
            left, right = found.group(1), found.group(2)
            if valid_pair(left, right):
                values = {
                    "所有属性": int(left),
                    "所有抗性": int(right),
                }
                break
        if values:
            break
    return class_name, values


def _torch_profession_label(mutex: tuple[str, ...]) -> str:
    class_option = next(
        (
            value for value in mutex
            if value.endswith("技能等级")
            and value.removesuffix("技能等级")
            in {
                canonical.removesuffix("技能等级")
                for _alias, canonical in TORCH_CLASS_ALIASES
            }
        ),
        "",
    )
    return class_option.removesuffix("技能等级")


def _preferred_search_terms(slug: str, mutex: tuple[str, ...]) -> tuple[str, ...] | None:
    if slug == "rainbow-facet":
        keywords = {"闪电":"电", "火焰":"火", "毒素":"毒", "冰霜":"冰"}
        return tuple(keywords[name] for name in mutex if name in keywords) or None
    if slug != "hellfire-torch":
        return None
    class_name = _torch_profession_label(mutex)
    if not class_name:
        return ("火炬", "ULC")
    return (
        f"{class_name}火炬",
        f"{class_name}地狱火炬",
        "ULC",
    )


def _annihilus_fields(title: str) -> dict[str, int]:
    found = re.search(
        r"(?<!\d)(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{1,2})(?!\d)",
        title,
    )
    if not found:
        return {}
    attributes, resistances, experience = (
        int(found.group(1)),
        int(found.group(2)),
        int(found.group(3)),
    )
    if not (
        10 <= attributes <= 20
        and 10 <= resistances <= 20
        and 5 <= experience <= 10
    ):
        return {}
    return {
        "所有属性": attributes,
        "所有抗性": resistances,
        "获得的经验": experience,
    }


NEW_JEWEL_SLUGS = {
    "protectors-stone",
    "protectors-frost",
    "guardians-light",
    "guardians-thunder",
    "defenders-bile",
    "defenders-fire",
}
NEW_JEWEL_FIELD_ORDER = {
    "protectors-stone": (
        "-敌人的物理伤害抗性", "强化伤害",
        "获得的经验", "怪物额外掉落金币", "额外几率获得魔法物品",
    ),
    "protectors-frost": (
        "-敌人的冰霜抗性", "冰霜技能伤害",
        "获得的经验", "怪物额外掉落金币", "额外几率获得魔法物品",
    ),
    "guardians-light": (
        "-敌人的魔法抗性", "魔法技能伤害",
        "获得的经验", "怪物额外掉落金币", "额外几率获得魔法物品",
    ),
    "guardians-thunder": (
        "-敌人的闪电抗性", "闪电技能伤害",
        "获得的经验", "怪物额外掉落金币", "额外几率获得魔法物品",
    ),
    "defenders-bile": (
        "-敌人的毒素抗性", "毒素技能伤害",
        "获得的经验", "怪物额外掉落金币", "额外几率获得魔法物品",
    ),
    "defenders-fire": (
        "-敌人的火焰抗性", "火焰技能伤害",
        "获得的经验", "怪物额外掉落金币", "额外几率获得魔法物品",
    ),
}

SIGNED_NEW_JEWEL_FIELDS = {
    "protectors-frost": (
        ("冰伤", "冰霜伤害"),
        "-敌人的冰霜抗性",
        "冰霜技能伤害",
    ),
    "guardians-light": (
        ("魔法伤害", "魔伤"),
        "-敌人的魔法抗性",
        "魔法技能伤害",
    ),
    "guardians-thunder": (
        ("电伤", "闪电伤害"),
        "-敌人的闪电抗性",
        "闪电技能伤害",
    ),
    "defenders-bile": (
        ("毒伤", "毒素伤害"),
        "-敌人的毒素抗性",
        "毒素技能伤害",
    ),
    "defenders-fire": (
        ("火伤", "火焰伤害"),
        "-敌人的火焰抗性",
        "火焰技能伤害",
    ),
}


def _signed_new_jewel_values(
    slug: str,
    title: str,
    config,
) -> dict[str, int]:
    """Map jewel shorthand such as ``-10毒伤 +6毒伤`` by its sign.

    For an elemental jewel the negative number is enemy resistance reduction
    and the positive number is the matching skill damage. Requiring one of
    each keeps this rule from interpreting unrelated signed numbers.
    """
    definition = SIGNED_NEW_JEWEL_FIELDS.get(slug)
    if definition is None:
        return {}
    tokens, resistance_name, damage_name = definition
    token_pattern = "|".join(map(re.escape, tokens))
    matches = list(re.finditer(
        rf"([+\-＋－])\s*(\d{{1,3}})\s*(?:{token_pattern})",
        title,
    ))
    negative = [
        int(found.group(2))
        for found in matches
        if found.group(1) in "-－"
    ]
    positive = [
        int(found.group(2))
        for found in matches
        if found.group(1) in "+＋"
    ]
    if len(negative) != 1 or len(positive) != 1:
        return {}
    affixes = {affix.name: affix for affix in config.affixes}
    resistance = affixes.get(resistance_name)
    damage = affixes.get(damage_name)
    if resistance is None or damage is None:
        return {}
    if not (
        resistance.minimum <= negative[0] <= resistance.maximum
        and damage.minimum <= positive[0] <= damage.maximum
    ):
        return {}
    return {
        resistance_name: negative[0],
        damage_name: positive[0],
    }


def _new_jewel_compact_values(slug: str, title: str, config) -> dict[str, int]:
    found = re.search(
        r"珠(?:宝)?\s*"
        r"([+\-－]?\d{1,3}(?:\s*[～~、，,/]\s*[+\-－]?\d{1,3}){4})",
        title,
    )
    if not found:
        return {}
    numbers = [
        abs(int(value.replace("－", "-")))
        for value in re.findall(r"[+\-－]?\d{1,3}", found.group(1))
    ]
    keys = NEW_JEWEL_FIELD_ORDER[slug]
    if len(numbers) != len(keys):
        return {}
    affixes = {affix.name: affix for affix in config.affixes}
    if any(key not in affixes for key in keys):
        return {}
    if not all(
        affixes[key].minimum <= value <= affixes[key].maximum
        for key, value in zip(keys, numbers)
    ):
        return {}
    return {
        key: value
        for key, value in zip(keys, numbers)
    }


def _jewel_fields(system: str, config) -> tuple[str | None, str | None]:
    resistance_name = ""
    damage_name = ""
    for info in config.infos:
        name = info.name
        if system not in name:
            continue
        if "抗性" in name and "敌人" in name:
            resistance_name = name
        if "技能伤害" in name:
            damage_name = name
    return resistance_name or None, damage_name or None


def _unembed_single_jewel(
    parsed,
    jewel: JewelInfo | None,
    config,
    socket_capacity: int,
) -> tuple[dict[str, int], dict[str, int]]:
    values = dict(parsed.values)
    overflow = dict(parsed.out_of_range)
    if (
        jewel is None
        or socket_capacity != 1
        or jewel.count != 1
        or not jewel.plausible
        or not jewel.system
        or getattr(parsed, "conflicts", None)
    ):
        return values, overflow

    resistance_name, damage_name = _jewel_fields(jewel.system, config)
    adjustments = {
        resistance_name: -jewel.reduced,
        damage_name: -jewel.added,
    }
    affixes = {affix.name: affix for affix in config.affixes}
    for name, adjustment in adjustments.items():
        if not name or name not in overflow:
            continue
        candidate = overflow[name] + adjustment
        affix = affixes.get(name)
        if affix is not None and affix.minimum <= candidate <= affix.maximum:
            values[name] = candidate
            overflow.pop(name, None)
    return values, overflow


def _standardize_listing(
    slug: str,
    raw_row: dict,
    *,
    detail: dict | None = None,
    config=None,
    final_mode=False,
) -> dict:
    """Convert one raw listing into the desktop program's canonical schema."""
    item = DB[slug]
    detail = detail or item_detail(slug)
    config = config or _config_for(item)
    title = raw_row.get("title") or ""
    ormus_skill = (
        ormus_random_skill(title)
        if slug == "ormus-robes"
        else None
    )
    price = str(raw_row.get("price") or "0")
    url = raw_row.get("url") or ""
    shop_number = raw_row.get("shop_number") or ""

    bundle_reason = _bundle_reason(slug, title)
    if bundle_reason:
        return StandardizedListing(
            slug=slug,
            title=title,
            price=price,
            url=url,
            shop_number=shop_number,
            sale_scope="bundle",
            bundle_reason=bundle_reason,
            identity_confident=not bundle_reason.startswith("当前物品只是"),
            confidence="bundle",
            notes=[bundle_reason],
        ).as_row()

    if _is_blind(title):
        return StandardizedListing(
            slug=slug,
            title=title,
            price=price,
            url=url,
            shop_number=shop_number,
            identity_confident=False,
            confidence="blind",
            notes=["未鉴定或随机结果，无法作为结构化比价样本"],
        ).as_row()

    sunder_conflict = _sunder_version_conflict(slug, title)
    if sunder_conflict:
        return StandardizedListing(
            slug=slug,
            title=title,
            price=price,
            url=url,
            shop_number=shop_number,
            identity_confident=False,
            confidence="empty",
            notes=[sunder_conflict],
        ).as_row()

    longer_item_name = (
        ""
        if slug.startswith(("latent-", "renewed-"))
        else _identity_conflict_from_longer_name(slug, title)
    )
    if longer_item_name:
        return StandardizedListing(
            slug=slug,
            title=title,
            price=price,
            url=url,
            shop_number=shop_number,
            identity_confident=False,
            confidence="empty",
            notes=[f"标题中的名称属于更长的物品名：{longer_item_name}"],
        ).as_row()

    reference_item = _identity_conflict_from_reference_context(slug, title)
    if reference_item:
        return StandardizedListing(
            slug=slug,
            title=title,
            price=price,
            url=url,
            shop_number=shop_number,
            identity_confident=False,
            confidence="empty",
            notes=[f"标题中的当前物品只是平替参照，实际主商品是：{reference_item}"],
        ).as_row()

    if slug == "rainbow-facet":
        has_explicit_facet_name = any(
            word in title for word in ("彩虹", "刻面", "魔石")
        )
        mentions_other_item = any(
            name in title for name in OTHER_ITEM_NAMES
        )
        if mentions_other_item and not has_explicit_facet_name:
            return StandardizedListing(
                slug=slug,
                title=title,
                price=price,
                url=url,
                shop_number=shop_number,
                identity_confident=False,
                confidence="empty",
                notes=["标题对应其他装备，不是彩虹刻面"],
            ).as_row()

        facet = parse_rainbow_title(_normalize_rainbow_title(title))
        if not facet.is_facet:
            return StandardizedListing(
                slug=slug,
                title=title,
                price=price,
                url=url,
                shop_number=shop_number,
                identity_confident=False,
                confidence="empty",
                notes=["不是彩虹刻面"],
            ).as_row()

        values: dict[str, int] = {}
        overflow: dict[str, int] = {}
        if facet.skill_damage is not None:
            if 3 <= facet.skill_damage <= 5:
                values["技能伤害"] = facet.skill_damage
            else:
                overflow["技能伤害"] = facet.skill_damage
        if facet.enemy_resistance is not None:
            if 3 <= facet.enemy_resistance <= 5:
                values["-敌人抗性"] = facet.enemy_resistance
            else:
                overflow["-敌人抗性"] = facet.enemy_resistance
        confidence = (
            "conflict" if facet.conflicts
            else "overflow" if overflow
            else "trusted"
        )
        return StandardizedListing(
            slug=slug,
            title=title,
            price=price,
            url=url,
            shop_number=shop_number,
            values=_ordered_values(values, config),
            value_labels={
                "技能伤害": (
                    f"{facet.system}技能伤害" if facet.system else "技能伤害"
                ),
                "-敌人抗性": (
                    f"敌人{facet.system}抗性降低"
                    if facet.system else "敌人抗性降低"
                ),
            },
            mutex=[facet.system] if facet.system else [],
            derived={},
            final_values=overflow,
            overflow=overflow,
            conflicts=facet.conflicts,
            identity_confident=True,
            confidence=confidence,
            notes=(
                [
                    "标准化冲突：" + "；".join(
                        "%s=%s" % (key, "/".join(map(str, value)))
                        for key, value in facet.conflicts.items()
                    )
                ]
                if facet.conflicts else []
            ),
        ).as_row()

    # Sellers commonly write `12%冰伤`; the upstream marked-number parser
    # expects the unit after the Chinese suffix and otherwise misses the value.
    parser_title = re.sub(
        r"(?<=\d)[%％](?=[\u4e00-\u9fff])",
        "",
        title,
    )
    parser_title = _normalize_sunder_title(slug, parser_title)
    parser_title = re.sub(
        r"(?<!\d)(\d{1,3})抗(?![性电火冰毒魔])",
        r"\1全抗",
        parser_title,
    )
    parser_title = _expand_single_char_resistance_numbers(parser_title, config)
    parser_title = _separate_numeric_alias_suffix(parser_title, config)
    if ormus_skill:
        parser_title = mask_ormus_random_skill(parser_title)
    parser_title, paired_values = _extract_min_max_damage_fields(
        parser_title,
        config,
    )
    jewel_info = _parse_single_jewel(_direction_words(title))
    parser_title = _mask_jewel_descriptions(_direction_words(parser_title))
    parsed = parse_title(
        parser_title,
        config.affixes,
        config.fixed_values,
        config.mutex_groups,
    )
    final_values = dict(parsed.out_of_range)
    parsed_values, residual_overflow = _unembed_single_jewel(
        parsed,
        jewel_info,
        config,
        int(detail.get("socket_capacity") or 0),
    )
    parsed_values.update(paired_values)
    elemental_title = _mask_item_names(item, parser_title)
    for term in detail.get("search") or []:
        if len(term) >= 2:
            elemental_title = re.sub(
                re.escape(term),
                lambda found: " " * len(found.group(0)),
                elemental_title,
            )
    elemental_values = _extract_elemental_skill_damage(
        elemental_title,
        config,
    )
    parsed_values.update(elemental_values)
    for name in elemental_values:
        residual_overflow.pop(name, None)
    _repair_alias_collisions(title, parsed_values, config)
    resolved_conflicts = _repair_contextual_aliases(
        slug,
        title,
        parsed_values,
        config,
    )
    for name in resolved_conflicts:
        residual_overflow.pop(name, None)
    if slug == "annihilus":
        anni_values = _annihilus_fields(title)
        parsed_values.update(anni_values)
        for name in anni_values:
            residual_overflow.pop(name, None)
    elif slug in NEW_JEWEL_SLUGS:
        jewel_values = _new_jewel_compact_values(slug, title, config)
        jewel_values.update(_signed_new_jewel_values(slug, title, config))
        parsed_values.update(jewel_values)
        for name in jewel_values:
            residual_overflow.pop(name, None)
        definition = SIGNED_NEW_JEWEL_FIELDS.get(slug)
        if definition is not None and definition[2] in jewel_values:
            resolved_conflicts.add(definition[2])
    mutex_title = _normalize_sunder_title(slug, title)
    if slug.startswith(("latent-", "renewed-")):
        mutex_title = _mask_item_names(item, mutex_title)
    matched_mutex = _matched_mutex_values(mutex_title, config)
    signed_sunder = _sunder_resistance_value(slug, title)
    if signed_sunder is not None:
        resistance_name, resistance_value = signed_sunder
        first_group_names = {
            option.name
            for option in (
                config.mutex_groups[0].options
                if config.mutex_groups
                else ()
            )
        }
        matched_mutex = [
            entry
            for entry in matched_mutex
            if entry["key"] not in first_group_names
        ]
        first_group = next(
            (
                option
                for option in (
                    config.mutex_groups[0].options
                    if config.mutex_groups
                    else ()
                )
                if option.name in {resistance_name, f"-{resistance_name}"}
            ),
            None,
        )
        if first_group is not None:
            matched_mutex.append({
                "name": first_group.name,
                "key": equipment_query._clean(first_group.name),
                "value": resistance_value,
                "minimum": first_group.minimum,
                "maximum": first_group.maximum,
            })
    else:
        positive_shorthand = _sunder_positive_resistance_value(slug, title)
        if positive_shorthand is not None:
            first_group_names = {
                option.name
                for option in (
                    config.mutex_groups[0].options
                    if config.mutex_groups
                    else ()
                )
            }
            matched_mutex = [
                entry
                for entry in matched_mutex
                if entry["key"] not in first_group_names
            ]
            damage_option = next(
                (
                    option
                    for option in (
                        config.mutex_groups[0].options
                        if config.mutex_groups
                        else ()
                    )
                    if (
                        not option.name.startswith("-敌人的")
                        and option.minimum
                        <= positive_shorthand
                        <= option.maximum
                    )
                ),
                None,
            )
            if damage_option is not None:
                matched_mutex.append({
                    "name": damage_option.name,
                    "key": equipment_query._clean(damage_option.name),
                    "value": positive_shorthand,
                    "minimum": damage_option.minimum,
                    "maximum": damage_option.maximum,
                })
    if slug == "ormus-robes":
        matched_mutex = [
            entry
            for entry in matched_mutex
            if entry["key"] not in ORMUS_SKILL_NAMES
        ]
        if ormus_skill:
            matched_mutex.append({
                "name": ormus_skill,
                "key": equipment_query._clean(ormus_skill),
                "value": 3,
                "minimum": 3,
                "maximum": 3,
            })
    if slug == "hellfire-torch":
        torch_class, torch_values = _hellfire_torch_fields(title)
        parsed_values.update(torch_values)
        if torch_class and not matched_mutex:
            group = detail.get("groups", [{}])[0]
            option = next(
                (
                    row for row in group.get("options") or []
                    if row.get("name") == torch_class
                ),
                None,
            )
            if option is not None:
                matched_mutex = [{
                    "name": option["name"],
                    "key": equipment_query._clean(option["name"]),
                    "value": 3,
                    "minimum": option["minimum"],
                    "maximum": option["maximum"],
                }]
    mutex_values = {
        entry["key"]: entry["value"]
        for entry in matched_mutex
    }
    jewel = jewel_info.as_dict() if jewel_info is not None else None
    natural_form = _natural_item_form(item)
    masked_title = _mask_item_names(item, title)
    detected_form = template_parse.detect_ethereal(masked_title)
    form = (
        None
        if not _supports_form_state(item) and natural_form is None
        else natural_form or detected_form
    )
    derived = {
        "形态": form,
        "打孔": template_parse.detect_socket(title),
        "镶嵌": template_parse.detect_inlaid(title),
        "镶嵌物": template_parse.jewel_text(title) if jewel_info else None,
        "珠减抗": jewel_info.reduced if jewel_info else None,
        "珠加伤": jewel_info.added if jewel_info else None,
        "成品防御": (
            _extract_final_defense(title)
            or _extract_contextual_final_defense(slug, title, detail)
        ),
    }
    if detail.get("implicit_defense"):
        defense = derived.get("成品防御")
        defense_info = next(
            (
                info
                for info in config.infos
                if info.key == "防御"
            ),
            None,
        )
        if isinstance(defense, int) and defense_info is not None:
            if defense_info.minimum <= defense <= defense_info.maximum:
                parsed_values["防御"] = defense
            else:
                residual_overflow["防御"] = defense
    alternatives = parsed.alternatives
    hint = ""
    if slug == "griffons-eye":
        source = _mask_jewel_descriptions(_direction_words(title))
        alternatives, hint = griffon.resolve(source, jewel_info, parsed_values, final_values,
                                             residual_overflow, parsed.conflicts, config.affixes, final_mode)
        if final_mode and not derived["镶嵌"] and (
                any(final_values.get(v["key"], 0) > v["maximum"]
                    for v in detail["variable"] if v["key"] in griffon.FIELDS)
                or (alternatives and all(r.get(griffon.RES,0)>20 or r.get(griffon.DMG,0)>15 for r in alternatives))):
            derived["镶嵌"] = "已镶嵌"
            hint += " 电系数值超过原生上限，推定已镶嵌"
    values = _ordered_values(parsed_values, config)
    missing_fields = [
        info.name
        for info in config.infos
        if info.name not in parsed_values
    ]
    missing_fields.extend(_missing_mutex_fields(detail, mutex_values))
    conflicts = {
        key: value
        for key, value in parsed.conflicts.items()
        if key not in resolved_conflicts
    }
    qualitative = _qualitative_marks(title)
    observed = bool(
        values
        or mutex_values
        or jewel
        or qualitative
        or any(value for value in derived.values())
    )
    expected_fields = len(detail.get("variable") or []) + len(
        detail.get("groups") or []
    )
    if conflicts:
        confidence = "conflict"
    elif residual_overflow:
        confidence = "overflow"
    elif not observed:
        confidence = "identity_only" if expected_fields == 0 else "empty"
    elif missing_fields:
        confidence = "partial"
    else:
        confidence = "trusted"
    notes = []
    if conflicts:
        notes.append(
            "数值冲突：" + "；".join(
                f"{key}={values}"
                for key, values in conflicts.items()
            )
        )
    if residual_overflow:
        notes.append(
            "数值超出合法范围：" + "；".join(
                f"{key}={value}"
                for key, value in residual_overflow.items()
            )
        )
        notes.append(
            "未执行反推，保留挂单中的最终数值"
            if jewel_info is None
            else "镶嵌信息不足以可靠反推，保留挂单中的最终数值"
        )
    elif final_values:
        notes.append("已保留挂单终值")
    if hint:
        notes.append(hint)
    row = StandardizedListing(
        slug=slug,
        title=title,
        price=price,
        url=url,
        shop_number=shop_number,
        values=values,
        mutex=[entry["name"] for entry in matched_mutex],
        mutex_values=mutex_values,
        derived=derived,
        jewel=jewel,
        final_values=final_values,
        overflow=dict(residual_overflow),
        conflicts=conflicts,
        qualitative=qualitative,
        identity_confident=True,
        confidence=confidence,
        missing_fields=missing_fields,
        notes=notes,
    ).as_row()
    if alternatives:
        row["alternatives"] = alternatives
        row["confidence"] = "partial"
        if not hint:
            row["notes"].append("词条区间重叠，存在多种数值组合")
    return row


def _is_blind(title: str) -> bool:
    return any(word in title for word in BLIND_WORDS)


def _normalize_rainbow_title(title: str) -> str:
    if re.search(r"[毒冰电火]\s*[珠豬猪]", title):
        return title

    poison_typo = re.search(r"毒株\s*([3-5])\s+([3-5])", title)
    if poison_typo:
        return (
            title[:poison_typo.start()]
            + poison_typo.group(1)
            + poison_typo.group(2)
            + "毒珠"
            + title[poison_typo.end():]
        )

    compact = re.search(
        r"(?<!\d)([3-5])([3-5])\s*(死|升|新|老)?\s*([毒冰电火])(?!珠)",
        title,
    )
    if compact:
        return (
            title[:compact.start()]
            + compact.group(1)
            + compact.group(2)
            + (compact.group(3) or "")
            + compact.group(4)
            + "珠"
            + title[compact.end():]
        )

    signed = re.search(
        r"([+\-]\s*[3-5][+\-]\s*[3-5])\s*([毒冰电火])(?!珠)",
        title,
    )
    if signed:
        return (
            title[:signed.start()]
            + signed.group(1).replace(" ", "")
            + signed.group(2)
            + "珠"
            + title[signed.end():]
        )
    return title


def _comparison_quality(row: dict, config, mine: dict[str, float]) -> dict:
    values = row.get("values") or {}
    mutex_values = row.get("mutex_values") or {}
    expected_variables = {info.key for info in config.infos}
    observed_variables = expected_variables & values.keys()
    expected_fields = len(expected_variables) + len(config.mutex_groups)
    observed_fields = len(observed_variables) + min(
        len(mutex_values),
        len(config.mutex_groups),
    )
    exact_fields = sorted(
        name
        for name, wanted in mine.items()
        if (
            name in values and float(values[name]) == float(wanted)
        )
        or (
            name in mutex_values
            and float(mutex_values[name]) == float(wanted)
        )
    )

    if not expected_fields and not observed_fields:
        quality = "identity_only"
    elif mine and len(exact_fields) == len(mine):
        quality = "same_values"
    elif observed_fields and not row.get("missing_fields"):
        quality = "complete"
    else:
        quality = "partial"
    return {
        "quality": quality,
        "expected_fields": expected_fields,
        "observed_fields": observed_fields,
        "missing_fields": list(row.get("missing_fields") or []),
        "exact_fields": exact_fields,
    }


def _ordered_values(values: dict, config) -> dict:
    """Return values in item-definition order, not parser-hit order."""
    ordered = {
        info.key: values[info.key]
        for info in config.infos
        if info.key in values
    }
    # Preserve any future extension field instead of silently dropping it.
    for key, value in values.items():
        ordered.setdefault(key, value)
    return ordered


def _route_for(item: dict) -> tuple[str, str | None, list[str]]:
    fetch = item.get("fetch") or {}
    slot = item.get("slot") or ""
    if fetch.get("mode") == "category_keyword":
        type_id = fetch.get("type_id") or "h0gmsc"
        sub_type_id = fetch.get("sub_type_id")
        keywords = list(fetch.get("keywords") or ())
    else:
        if slot in {"USC", "ULC", "UGC"}:
            type_id = "9gg8qa"       # DD373: 咒符
            sub_type_id = {
                "USC": "1vuk7x",     # 暗金SC(小)
                "ULC": "1jhmkp",     # 暗金LC(大)
                "UGC": "82q1nh",     # 暗金GC(超大)
            }[slot]
        elif slot == "镶嵌物":
            type_id = "hpehn7"       # DD373: 珠宝
            sub_type_id = None
        else:
            type_id = "h0gmsc"       # DD373: 暗金装备
            sub_type_id = None
        keywords = []
        for value in (
            item.get("search") or "",
            item.get("aliases") or "",
        ):
            for word in value.split(","):
                word = word.strip()
                if word and word not in keywords:
                    keywords.append(word)
        names = item.get("names") or {}
        for key in ("orig", "tw", "cn"):
            word = (names.get(key) or "").strip()
            if word and word not in keywords:
                keywords.append(word)
    return type_id, sub_type_id, keywords


def _fetch_live(
    item: dict,
    pages: int | None,
    realm: dict,
    progress: Callable[[str], None] | None,
    cancelled: Callable[[], bool] | None,
    cookie_header: str = "",
    keyword_limit: int | None = None,
    preferred_terms: tuple[str, ...] | None = None,
    profession_label: str = "",
) -> tuple[list[dict], list[str], bool, str]:
    type_id, sub_type_id, keywords = _route_for(item)
    if item.get("slug") == "hellfire-torch":
        type_id = "9gg8qa"
        sub_type_id = "1jhmkp"
    if preferred_terms:
        keywords = list(preferred_terms)
    if not keywords:
        raise ValueError("这件物品没有配置检索词")
    if cancelled and cancelled():
        return [], [], False, ""

    realm_value = realm_for(
        realm["season"],
        realm["version"],
        realm["mode"],
    )
    def cookie_opener(request, timeout):
        if cookie_header:
            request.add_unredirected_header("Cookie", cookie_header)
        return urllib.request.urlopen(request, timeout=timeout)

    channel = Dd373Channel(Fetcher(
        min_interval=0.6,
        timeout=30,
        ttl=60,
        cache_dir=LOCAL_CACHE,
        opener=cookie_opener,
    ))
    attach_property = ""
    if item.get("slug") == "hellfire-torch" and profession_label:
        options = channel.attached_filter_options(
            Query(
                kind="category",
                type_id=type_id,
                sub_type_id=sub_type_id,
                realm=realm_value,
            ),
            "职业：",
        )
        attach_property = options.get(profession_label, "")
        if attach_property:
            keywords = [None]
    seen: dict[str, dict] = {}
    errors: list[str] = []
    verification_required = False
    verification_url = ""
    warning_messages = {
        WARNING_RATE_LIMITED: (
            "DD373 返回了阿里云人机验证/WAF 页面，实时抓取被平台拦截。"
            "请先在浏览器中完成验证并降低查询频率。"
        ),
        WARNING_PARSE_BROKEN: "页面结构无法识别，可能需要更新 DD373 解析规则。",
    }
    # A few items intentionally have many aliases. Cap here so one click cannot
    # accidentally send dozens of requests. Diagnostics may use a smaller cap.
    keyword_cap = min(
        len(keywords),
        8,
        keyword_limit if keyword_limit is not None else 8,
    )
    for index, keyword in enumerate(keywords[:keyword_cap], start=1):
        if cancelled and cancelled():
            break
        if progress:
            label = keyword or (
                "职业筛选" if attach_property else "完整分类"
            )
            progress(f"实时抓取 {index}/{keyword_cap} · {label}")
        blocked = False
        page = 1
        while pages is None or page <= max(1, pages):
            if cancelled and cancelled():
                blocked = True
                break
            query = Query(
                kind="keyword",
                type_id=type_id,
                sub_type_id=sub_type_id,
                attach_property=attach_property,
                realm=realm_value,
                keyword=keyword,
                page=page,
            )
            try:
                result = channel.query(query)
            except Exception as exc:  # noqa: BLE001 - surfaced to the UI
                errors.append(f"{keyword} 第 {page} 页：{exc}")
                break

            warning = result.warning
            if warning in warning_messages:
                message = f"{keyword}：{warning_messages[warning]}"
                if message not in errors:
                    errors.append(message)
                if warning == WARNING_RATE_LIMITED:
                    verification_required = True
                    verification_url = result.request_url
                    return (
                        list(seen.values()),
                        errors,
                        verification_required,
                        verification_url,
                    )
            elif warning == WARNING_RELAXED:
                errors.append(f"{keyword}：严格检索无结果，平台已放宽关键词后返回。")
            elif warning == WARNING_REALLY_EMPTY:
                break

            for listing in result.listings:
                key = listing.shop_number or listing.title
                seen.setdefault(key, {
                    "title": listing.title,
                    "price": str(listing.price_cny),
                    "url": listing.url,
                    "shop_number": listing.shop_number,
                })
            if not result.has_more:
                break
            page += 1
    return list(seen.values()), errors, verification_required, verification_url


def _load_sample(item: dict) -> list[dict]:
    return equipment_query.load_samples(item["slug"], SAMPLE_DIR)


def validate_ranges(detail: dict, ranges: dict, states: dict) -> None:
    """Same bounds for manual entry, OCR, and direct calls before any I/O."""
    drilled,inlaid,form = states.get("打孔"),states.get("镶嵌"),states.get("形态")
    if detail.get("socket_capacity") == 0 and (drilled=="已打孔" or inlaid=="已镶嵌" or re.fullmatch(r"[1-9]孔",drilled or "")):
        raise ValueError("当前装备不可打孔或镶嵌")
    number = re.fullmatch(r"(\d+)孔", drilled or "")
    if number and int(number.group(1)) > detail.get("socket_capacity",1):
        raise ValueError("孔数超过该装备孔位上限")
    if detail.get("fixed_sockets") and (number and int(number.group(1)) != detail["fixed_sockets"] or drilled == "未打孔"):
        raise ValueError("孔数与该装备固定天然孔数矛盾")
    if not detail.get("socket_locked") and caps.contradictory_states(drilled,inlaid):
        raise ValueError("未打孔与已镶嵌不能同时作为条件")
    natural = detail.get("natural_form")
    if natural and form in {"有形","有型","无形"} and (form=="无形") != (natural=="无形"):
        raise ValueError("所选形态与装备固定形态矛盾")
    limits = {v["key"]: (v["minimum"], v["maximum"])
              for v in detail["variable"] if v["counted"]}
    for group in detail["groups"]:
        for option in group["options"]:
            limits[equipment_query._clean(option["name"])] = (
                option["minimum"], option["maximum"])
    if detail.get("implicit_defense"):
        form = states.get("形态") or "不限"
        if form == "有型":
            form = "有形"
        bounds = detail.get("defense_bounds", {}).get(form)
        if bounds:
            limits["防御"] = bounds
    for key, pair in ranges.items():
        if key not in limits:
            raise ValueError(f"当前装备没有可筛选的词条「{key}」")
        if not isinstance(pair, (tuple, list)) or len(pair) != 2 or not all(
            type(v) is int or (type(v) is float and v.is_integer()) for v in pair
        ):
            raise ValueError(f"「{key}」请填写整数范围")
        low, high = pair
        minimum, maximum = limits[key]
        if detail.get("slug") == "griffons-eye":
            minimum, maximum = griffon.bounds(key, minimum, maximum, states.get("镶嵌"))
        if not (minimum <= low <= maximum and minimum <= high <= maximum):
            raise ValueError(f"「{key}」允许范围为 {minimum}–{maximum}")
        if low > high:
            raise ValueError(f"「{key}」下限不能大于上限（{low:g} > {high:g}）")


def run_query(
    slug: str,
    settings: QuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    item = DB[slug]
    detail = item_detail(slug)
    validate_ranges(detail, settings.ranges or {}, settings.states or {})
    config = _config_for(item)
    verification_required = False
    verification_url = ""

    if settings.source == "sample":
        raw = _load_sample(item)
        if not raw:
            raise ValueError("这件物品没有本地样本，请切换为“实时抓取”")
        fetch_errors: list[str] = []
        route = "本地历史样本"
    else:
        realm = {
            "season": settings.season,
            "mode": settings.mode,
            "version": settings.version,
        }
        if not all(realm.values()):
            raise ValueError("请选择完整的区服组合")
        raw, fetch_errors, verification_required, verification_url = _fetch_live(
            item,
            settings.max_pages,
            realm,
            progress,
            cancelled,
            settings.cookie_header,
            settings.keyword_limit,
            _preferred_search_terms(slug, settings.mutex),
            _torch_profession_label(settings.mutex)
            if slug == "hellfire-torch"
            else "",
        )
        type_id, _sub_type_id, _keywords = _route_for(item)
        route = f"DD373 · {type_id}"

    ranges = settings.ranges or {}
    mine = settings.mine or {}
    state_filters = {
        key: value for key, value in (settings.states or {}).items() if value and value != "不限"
    }
    mutex_filters = [
        value for value in settings.mutex
        if value and value != "任意"
    ]

    option_groups = [{o["name"] for o in group["options"]} for group in detail["groups"]]
    groups: dict[str, list[dict]] = {
        "matched": [],
        "possible": [],
        "outside": [],
        "unknown": [],
        "unrecognised": [],
        "blind": [],
        "bundle": [],
        "over": [],
    }

    for raw_row in raw:
        if cancelled and cancelled():
            break
        row = _standardize_listing(
            slug,
            raw_row,
            detail=detail,
            config=config,
            final_mode=slug == "griffons-eye" and (settings.states or {}).get("镶嵌") in ("已镶嵌", "不限"),
        )
        row["comparison"] = _comparison_quality(row, config, mine)
        if row["sale_scope"] == "bundle":
            row["group"] = "bundle"
            row["reason"] = row["bundle_reason"]
            groups["bundle"].append(row)
            continue
        if row["confidence"] == "blind":
            row["group"] = "blind"
            groups["blind"].append(row)
            continue
        if not row["identity_confident"]:
            row["group"] = "unrecognised"
            row["reason"] = "；".join(row["notes"])
            groups["unrecognised"].append(row)
            continue
        drilled = row["derived"].get("打孔")
        inlaid = row["derived"].get("镶嵌")
        count_match = re.fullmatch(r"(\d+)孔",drilled or "")
        count = int(count_match.group(1)) if count_match else None
        # Fixed or variable natural holes are distinct from additional drilling.
        cause = caps.impossible_listing(detail.get("base_code",""),"unique",_item_slot_key(item),count,
                    template_parse.detect_ethereal(_mask_item_names(item,row["title"])),
                    None if detail.get("socket_locked") else drilled,inlaid)
        if count is not None and count>detail.get("socket_capacity",1):
            cause = cause or "标题孔数超过该暗金装备孔位上限"
        fixed_count = detail.get("fixed_sockets")
        if fixed_count and (count is not None and count != fixed_count or drilled == "未打孔"):
            cause = cause or "标题孔数与固定天然孔数矛盾"
        explicit_form = template_parse.detect_ethereal(_mask_item_names(item,row["title"]))
        natural_form = detail.get("natural_form")
        if explicit_form and natural_form and (explicit_form=="无形") != (natural_form=="无形"):
            cause = cause or "标题形态与该装备固定形态矛盾"
        if cause:
            row["group"]="unknown";row["reason"]=cause
            groups["unknown"].append(row);continue
        if row["conflicts"]:
            row["group"] = "unknown"
            row["reason"] = "；".join(row["notes"])
            groups["unknown"].append(row)
            continue
        if row["overflow"]:
            row["group"] = "over"
            row["reason"] = "；".join(row["notes"])
            groups["over"].append(row)
            continue

        # A known mismatch is decisive even if another requested field is missing.
        missing = []
        outside = []
        for key, wanted in state_filters.items():
            actual = row["derived"].get(key)
            if slug == "griffons-eye" and key == "镶嵌" and wanted == "未镶嵌" and actual is None:
                continue
            if key == "形态" and wanted == "有型" and actual is None:
                if not template_parse.has_form_mention(_mask_item_names(item, row["title"])):
                    continue  # preserve the existing default for unmarked tangible items
            if actual is None:
                missing.append(key)
            elif wanted == "已打孔" and actual.endswith("孔") and actual != "未打孔":
                continue
            elif actual != wanted:
                outside.append(f"{key}为{actual}，要求{wanted}")

        for wanted in mutex_filters:
            if wanted in row["mutex"]:
                continue
            alternatives = next((names for names in option_groups if wanted in names), set())
            observed = [value for value in row["mutex"] if value in alternatives]
            if observed:
                outside.append(f"要求{wanted}，识别为{observed[0]}")
            else:
                missing.append(wanted)

        choices = row.get("alternatives") or []
        variants = [{**row["mutex_values"], **row["values"], **opt} for opt in (choices or [{}])]
        def fits(variant):
            return all(name not in variant or low <= variant[name] <= high
                       for name, (low, high) in ranges.items())
        viable = [v for v in variants if fits(v)]
        if not viable:
            for name, (low, high) in ranges.items():
                if all(name in v and not low <= v[name] <= high for v in variants):
                    outside.append(f"{name}={variants[0][name]}，要求 {low:g}–{high:g}")
            if not outside:
                outside.append("没有同一组候选能同时满足全部条件")
        else:
            missing.extend(name for name in ranges if all(name not in v for v in viable))
        if choices and not (outside or missing):
            certain = len(viable) == len(variants) and all(
                all(name in v for name in ranges) for v in variants)
            row["reason"] = "；".join(row["notes"])
            if not certain or not ranges:
                row["group"] = "possible"
                groups["possible"].append(row)
                continue
        if outside or missing:
            group = "outside" if outside else "unknown"
            row["group"] = group
            row["reason"] = "；".join(outside) if outside else "缺少：" + "、".join(missing)
            groups[group].append(row)
            continue

        counted_keys = set(config.counted_keys())
        if detail.get("implicit_defense"):
            counted_keys.discard("防御")
        has_tradeable_fields = bool(counted_keys or detail["groups"])
        has_observation = bool(
            row["values"]
            or choices
            or row["mutex"]
            or row.get("mutex_values")
            or row["jewel"]
            or any(row["derived"].values())
        )
        if has_tradeable_fields and not has_observation:
            row["group"] = "unknown"
            row["reason"] = "已确认物品身份，但标题没有提供可用的可变词条"
            groups["unknown"].append(row)
            continue

        row["group"] = "matched"
        groups["matched"].append(row)

    for rows in groups.values():
        rows.sort(key=lambda row: float(row.get("price") or 0))

    prices = {"未标镶嵌": [], "镶嵌": []}
    for row in groups["matched"]:
        if row.get("alternatives"):
            continue
        embedded = row.get("jewel") or row["derived"].get("镶嵌") == "已镶嵌"
        price = float(row["price"] or 0)
        if price > 0:
            prices["镶嵌" if embedded else "未标镶嵌"].append(price)
    summary = {k: {"count": len(v), "median": statistics.median(v)}
               for k, v in prices.items() if v}

    confidence_counts = Counter(
        row.get("confidence") or "empty"
        for rows in groups.values()
        for row in rows
    )
    return {
        "slug": slug,
        "name": detail["name"],
        "route": route,
        "pool_size": len(raw),
        "price_summary": summary,
        "fetch_errors": fetch_errors,
        "groups": groups,
        "standardization": {
            "schema_version": STANDARDIZATION_SCHEMA_VERSION,
            "counts": dict(confidence_counts),
            "structured": sum(
                confidence_counts[key]
                for key in ("trusted", "partial", "conflict")
            ),
        },
        "ranges": ranges,
        "mine": mine,
        "cancelled": bool(cancelled and cancelled()),
        "verification_required": verification_required,
        "verification_url": verification_url,
    }

