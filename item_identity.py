"""Identify D2R items from structured OCR text lines."""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

import item_affixes
import item_variables
import ocr_alias_resolver


ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
DATA_ROOT = ROOT / "data"
DATABASE_PATH = ROOT / "vendor" / "d2rprice_data" / "final_items_v3.json"

SPACE_AND_PUNCT = re.compile(r"[\s·・,，。:：;；()（）\[\]【】<>《》'\"`★☆]+")
CURRENCY_TERMS = (
    "符文", "宝石", "骷髅", "完美宝石", "恐惧之钥", "憎恨之钥",
    "毁灭之钥", "赦免徽章", "洗点", "精华", "代币", "钥匙",
)
CHARM_BASES = ("小型护身符", "大型护身符", "超大护身符", "护身符")
JEWEL_BASES = ("珠宝",)
ANNOTATION_MARKERS = ("出售", "回收", "代工", "联系")
GENERIC_TYPE_LINES = frozenset({
    "标枪", "长矛", "弓", "十字弓", "斧", "剑", "匕首", "爪子",
    "法杖", "权杖", "手杖", "法球", "盾牌", "死灵法师首级",
    "死灵首级", "首级", "术士法书", "宝典", "头盔", "胸甲",
    "衣服", "手套", "腰带", "鞋子", "靴子", "戒指", "项链",
})
OCR_TRANSLATION = str.maketrans({
    "馬": "马",
    "瑪": "玛",
    "廝": "厮",
    "鎧": "铠",
    "凱": "凯",
    "傑": "杰",
    "殭": "僵",
    "屍": "尸",
    "輕": "轻",
    "帶": "带",
    "盜": "盗",
    "帳": "帐",
    "環": "环",
    "鏈": "链",
    "劍": "剑",
    "斧": "斧",
    "袍": "袍",
})
BASE_ALIAS_OVERRIDES = item_affixes.BASE_ALIAS_OVERRIDES
ENTITY_ALIAS_OVERRIDES = {
    "运气守护": ("运气手", "运气手套", "運氣守護"),
    "黄金裹腰": ("金织带", "金色包袱", "Goldwrap"),
}


@dataclass(frozen=True)
class IdentityCandidate:
    name: str
    category: str
    score: float
    evidence: tuple[str, ...]
    key: str = ""


@dataclass(frozen=True)
class IdentityResult:
    subject: str
    category: str
    quality: str
    base_name: str
    base_line: int | None
    confidence: float
    candidates: tuple[IdentityCandidate, ...]
    evidence: tuple[str, ...]
    unresolved: bool
    quality_color: str = ""


@dataclass(frozen=True)
class _Entity:
    name: str
    category: str
    base_name: str
    aliases: tuple[str, ...]
    slot: str = ""
    key: str = ""
    base_group: str = ""
    base_codes: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Base:
    name: str
    slot: str
    aliases: tuple[str, ...]
    group: str = ""
    codes: tuple[str, ...] = ()


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _compact(text: str) -> str:
    value = unicodedata.normalize("NFKC", text or "")
    value = value.translate(OCR_TRANSLATION).casefold()
    return SPACE_AND_PUNCT.sub("", value)


def _unique(values) -> tuple[str, ...]:
    return tuple(dict.fromkeys(
        value.strip()
        for value in values
        if isinstance(value, str) and value.strip()
    ))


def _item_names(row: dict) -> tuple[str, ...]:
    names = row.get("names") or {}
    return _unique((
        row.get("display_name"),
        names.get("cn"),
        names.get("en"),
        names.get("orig"),
        names.get("tw"),
        *((row.get("search") or "").split(",")),
        *((row.get("aliases") or "").split(",")),
    ))


def _group_from_item_type(item_type: str) -> str:
    key = _compact(item_type)
    if key == "amul":
        return "accessory"
    if key in {"helm", "phlm", "pelt", "circ"}:
        return "helmet"
    if key == "tors":
        return "body_armor"
    if key in {"shie", "ashd", "head", "grim", "book", "scro"}:
        return "shield"
    if key:
        return "weapon"
    return ""


def _base_names() -> tuple[_Base, ...]:
    entries: dict[str, _Base] = {}

    def add_base(
        name: str,
        slot: str,
        aliases,
        *,
        group: str = "",
        codes=(),
    ) -> None:
        if not name:
            return
        key = _compact(name)
        existing = entries.get(key)
        merged_aliases = _unique((
            *(existing.aliases if existing else ()),
            name,
            *aliases,
        ))
        entries[key] = _Base(
            name,
            existing.slot if existing and existing.slot else slot,
            merged_aliases,
            existing.group if existing and existing.group else group,
            _unique((
                *(existing.codes if existing else ()),
                *codes,
            )),
        )

    d2core_path = DATA_ROOT / "d2core_base_names_v1.json"
    d2core_payload = _load_json(d2core_path)
    for row in d2core_payload.get("items", ()):
        name = row.get("name") or ""
        aliases = tuple(row.get("names") or ())
        if str(row.get("code") or "").casefold() == "amu":
            name = "项链"
            aliases = _unique((*aliases, "项链", "护符", "Amulet"))
        add_base(
            name,
            row.get("item_type") or "",
            aliases,
            group=_group_from_item_type(row.get("item_type") or ""),
            codes=(
                row.get("code"),
                row.get("norm_code"),
                row.get("exceptional_code"),
                row.get("elite_code"),
            ),
        )

    files = (
        ("helmet_elite_bases_v1.json", "helmet"),
        ("barbarian_helm_bases_v1.json", "helmet"),
        ("druid_helm_bases_v1.json", "helmet"),
        ("body_armor_elite_bases_v1.json", "body_armor"),
        ("character_body_armor_bases_v1.json", "body_armor"),
        ("white_weapon_bases_v1.json", "weapon"),
        ("general_shields_v1.json", "shield"),
        ("paladin_shields_v1.json", "shield"),
        ("necro_heads_v1.json", "shield"),
        ("warlock_books_v1.json", "shield"),
    )
    for filename, group in files:
        payload = _load_json(DATA_ROOT / filename)
        rows = payload.get("items", payload) if isinstance(payload, dict) else payload
        for row in rows:
            name = row.get("name") or ""
            if not name:
                continue
            aliases = _unique((
                name,
                row.get("name_en"),
                row.get("name_tw"),
                row.get("legacy_name"),
                *(row.get("aliases") or ()),
            ))
            slot = (
                row.get("weapon_kind")
                or row.get("family")
                or row.get("slot")
                or ""
            )
            add_base(
                name,
                slot,
                aliases,
                group=group,
                codes=(row.get("code"),),
            )
    return tuple(entries.values())


def _load_catalog():
    payload = _load_json(DATABASE_PATH)
    uniques = []
    for row in payload.get("items") or ():
        base_name = (row.get("base") or {}).get("cn") or ""
        names = _item_names(row)
        canonical = (row.get("names") or {}).get("cn") or ""
        names = _unique((
            *names,
            *ENTITY_ALIAS_OVERRIDES.get(canonical, ()),
        ))
        if not names:
            continue
        uniques.append(_Entity(
            name=(row.get("names") or {}).get("cn") or names[0],
            category="暗金",
            base_name=base_name,
            aliases=names,
            slot=row.get("slot") or "",
            key=row.get("slug") or "",
        ))

    set_payload = _load_json(DATA_ROOT / "set_items_v1.json")
    set_rows = (
        *set_payload.get("standalone", ()),
        *(
            item
            for group in set_payload.get("sets", ())
            for item in group.get("items", ())
            if item.get("kind") == "item"
        ),
    )
    sets = [
        _Entity(
            name=item.get("canonical_name") or item.get("name") or "",
            category="套装",
            base_name=item.get("base") or "",
            aliases=_unique((
                item.get("name"),
                item.get("canonical_name"),
                *(item.get("aliases") or ()),
                *(item.get("search_terms") or ()),
            )),
            slot=item.get("slot") or "",
            key=item.get("key") or "",
        )
        for item in set_rows
        if item.get("kind") == "item"
    ]

    runewords = []
    for filename in (
        "helmet_runewords_v1.json",
        "body_armor_runewords_v1.json",
        "weapon_runewords_v1.json",
        "shield_runewords_v1.json",
    ):
        payload = _load_json(DATA_ROOT / filename)
        group = filename.removesuffix("_runewords_v1.json")
        for item in payload.get("items", ()):
            runewords.append(_Entity(
                name=item.get("name") or "",
                category="符文之语",
                base_name="",
                aliases=_unique((
                    item.get("name"),
                    *(item.get("aliases") or ()),
                    *(item.get("search_terms") or ()),
                )),
                key=f"runeword:{group}:{item.get('key') or ''}",
                base_group=group,
                base_codes=tuple(item.get("base_codes") or ()),
            ))
    return tuple(uniques), tuple(sets), tuple(runewords)


UNIQUES, SETS, RUNEWORDS = _load_catalog()
BASES = _base_names()
_base_records = {_compact(base.name): base for base in BASES}
for entity in (*UNIQUES, *SETS):
    base_name = entity.base_name
    base_key = _compact(base_name)
    if base_name and base_key not in _base_records:
        base = _Base(
            name=base_name,
            slot=entity.slot,
            aliases=(base_name,),
        )
        _base_records[base_key] = base
for canonical, aliases in BASE_ALIAS_OVERRIDES.items():
    key = _compact(canonical)
    base = _base_records.get(key)
    if base is None:
        base = _Base(canonical, "", (canonical,))
    _base_records[key] = _Base(
        name=base.name,
        slot=base.slot,
        aliases=_unique((*base.aliases, *aliases)),
        group=base.group,
        codes=base.codes,
    )
BASES = tuple(_base_records.values())
UNIQUES_BY_BASE: dict[str, list[_Entity]] = {}
SETS_BY_BASE: dict[str, list[_Entity]] = {}
for entity in UNIQUES:
    UNIQUES_BY_BASE.setdefault(_compact(entity.base_name), []).append(entity)
for entity in SETS:
    SETS_BY_BASE.setdefault(_compact(entity.base_name), []).append(entity)


def _similarity(left: str, right: str) -> float:
    left_key = _compact(left)
    right_key = _compact(right)
    if not left_key or not right_key:
        return 0.0
    if left_key == right_key:
        return 1.0
    if right_key in left_key:
        return 0.92 + 0.07 * len(right_key) / len(left_key)
    if left_key in right_key:
        ratio = len(left_key) / len(right_key)
        return 0.54 + 0.34 * ratio if ratio < 0.8 else 0.86
    return SequenceMatcher(None, left_key, right_key).ratio()


def _best_text_match(
    text: str,
    aliases: tuple[str, ...],
) -> tuple[float, str]:
    best_score = 0.0
    best_alias = ""
    for alias in aliases:
        score = _similarity(text, alias)
        if score > best_score:
            best_score = score
            best_alias = alias
    return best_score, best_alias


def _best_identity_name_match(
    text: str,
    aliases: tuple[str, ...],
) -> tuple[float, str]:
    match = ocr_alias_resolver.best_alias_match(text, aliases)
    return match.score, match.alias


def _runeword_base_compatible(entity: _Entity, base: _Base) -> bool:
    if entity.base_group and base.group != entity.base_group:
        return False
    if entity.base_codes:
        base_codes = {code.casefold() for code in base.codes if code}
        if not base_codes.intersection(
            code.casefold() for code in entity.base_codes
        ):
            return False
    return True


def _variable_evidence(
    entity: _Entity,
    lines: tuple[str, ...],
    start_line: int,
) -> tuple[float, tuple[str, ...]]:
    extraction = item_variables.extract_variables(
        entity.key,
        entity.name,
        entity.category,
        lines,
        start_line=start_line,
        allow_pre_start_metadata=True,
    )
    if not extraction.definitions:
        return 0.0, ()
    matched = [
        match for match in extraction.matches
        if match.status == "matched"
    ]
    evidence = (
        f"变量命中：{len(matched)}/{len(extraction.definitions)}"
        + (
            "（"
            + "、".join(
                f"{match.definition.label}={match.value}"
                for match in matched[:4]
            )
            + "）"
            if matched
            else ""
        ),
    )
    return min(0.08, extraction.completeness * 0.08), evidence


def _find_base(
    lines: tuple[str, ...],
) -> tuple[_Base | None, int | None, float, str]:
    candidates = []
    for index, line in enumerate(lines):
        line = re.sub(r"[|｜]\s*[普扩精][轻中重]?\s*$", "", line)
        for base in BASES:
            score, alias = _best_text_match(line, base.aliases)
            if score >= 0.72:
                candidates.append((score, -index, base, index, alias))
    if not candidates:
        return None, None, 0.0, ""
    score, _negative_index, base, index, alias = max(
        candidates,
        # A display-only entity name must not displace an indexed upgrade family.
        key=lambda item: (
            item[0], item[1],
            bool(item[2].codes) and _compact(item[2].name) == _compact(item[4]),
        ),
    )
    return base, index, score, alias


def _title_quality_color(
    lines: tuple[str, ...],
    colors: tuple[str, ...],
    base_index: int,
) -> str:
    quality_colors = {"blue", "yellow", "orange"}
    if base_index < len(colors) and colors[base_index] in quality_colors:
        # Corroborate the base colour with a title, ignoring numbers and prices.
        for i in range(max(0, base_index - 3), base_index):
            if colors[i] == colors[base_index] and len(_compact(lines[i])) >= 3 and not re.search(r"\d", lines[i]):
                return colors[i]
    for index in range(min(base_index - 1, len(lines) - 1), -1, -1):
        compact = _compact(lines[index])
        if len(compact) < 2 or "dd373" in compact:
            continue
        if any(
            marker in compact
            for marker in ANNOTATION_MARKERS
        ):
            continue
        if index < len(colors) and colors[index] in quality_colors:
            return colors[index]
    return ""


def _has_meaningful_line_above(
    lines: tuple[str, ...],
    base_index: int,
) -> bool:
    return any(
        len(compact) >= 2
        and "dd373" not in compact
        for line in lines[:base_index]
        for compact in (_compact(line),)
    )


def _has_base_metadata_below(
    lines: tuple[str, ...],
    base_index: int,
) -> bool:
    return any(
        re.match(
            r"^(?:防御|护甲|耐久度?|需要\s*(?:力量|敏捷|等级)|"
            r"伤害|单手伤害|双手伤害)",
            _compact(line),
        )
        for line in lines[base_index + 1:base_index + 8]
    )


def _probable_affix_count(
    base_name: str,
    lines: tuple[str, ...],
    base_index: int,
) -> int:
    counts = set()
    for quality in ("蓝装", "黄装"):
        extraction = item_affixes.extract_affixes(
            base_name,
            lines,
            quality=quality,
            base_line=base_index,
        )
        for match in extraction.matches:
            if match.definition.category.startswith("底材技能"):
                continue
            if match.status in {
                "matched", "outside", "value_missing", "ambiguous",
            }:
                counts.add((match.line_index, match.definition.key))
    return len(counts)


def _canonical_charm_term(text: str) -> str:
    return ocr_alias_resolver.canonical_family(text)


def _classify_magic_family(
    base_name: str,
    lines: tuple[str, ...],
    base_index: int,
    title_color: str,
) -> tuple[str, str]:
    direct = {
        "blue": "蓝装",
        "yellow": "黄装",
        "orange": "手工装",
    }.get(title_color, "")
    if direct:
        return direct, f"名称行颜色判断：{direct}"

    count = _probable_affix_count(base_name, lines, base_index)
    if count <= 1:
        return "蓝装", f"名称颜色不可用，独立随机词条不超过 1 条（实际 {count} 条）"
    if count == 2:
        return "蓝装/黄装候选", "名称颜色不可用，且识别到 2 条独立随机词条"
    return "黄装/手工装候选", f"名称颜色不可用，且识别到 {count} 条随机词条"


def _identify_special_item(
    lines: tuple[str, ...],
    colors: tuple[str, ...],
) -> IdentityResult | None:
    charm_hits = []
    for index, line in enumerate(lines):
        charm_term = _canonical_charm_term(line)
        if charm_term:
            charm_hits.append((index, line, charm_term))
    if charm_hits:
        exact_hits = [
            hit for hit in charm_hits
            if _compact(hit[1]) == _compact(hit[2])
        ]
        index, line, charm_term = (
            exact_hits[0] if exact_hits else charm_hits[0]
        )
        entity, score = _match_from_entities(
            lines,
            tuple(
                entity for entity in UNIQUES
                if _canonical_charm_term(entity.base_name)
            ),
            upper_index=index,
        )
        candidates = (
            IdentityCandidate(entity.name, "暗金护身符", score, (
                "护身符类型行",
                "上方暗金名称",
            ), key=entity.key),
        ) if entity else ()
        title_color = _title_quality_color(
            lines,
            colors,
            index,
        )
        charm_quality = {
            "blue": "蓝色护身符",
            "yellow": "黄色护身符",
            "orange": "手工护身符",
        }.get(title_color, "蓝色护身符/其他护身符")
        return IdentityResult(
            subject="道具",
            category="护身符",
            quality="暗金护身符" if entity else charm_quality,
            base_name=charm_term,
            base_line=index,
            confidence=score if entity else 0.86 if title_color else 0.78,
            candidates=candidates,
            evidence=(
                f"识别到护身符类型行：{line} → {charm_term}",
                "在上方文字中匹配暗金护身符名称" if entity else
                "未匹配固定暗金名称",
            ),
            unresolved=not bool(entity) and not bool(title_color),
            quality_color=title_color,
        )

    for index, line in enumerate(lines):
        compact_line = _compact(line)
        jewel_term = next(
            (
                term for term in JEWEL_BASES
                if compact_line == _compact(term)
            ),
            "",
        )
        if jewel_term:
            entity, score = _match_from_entities(
                lines,
                tuple(
                    entity for entity in UNIQUES
                    if _compact(entity.base_name) in {
                        _compact("珠宝"),
                    }
                ),
                upper_index=index,
            )
            title_color = _title_quality_color(
                lines,
                colors,
                index,
            )
            jewel_quality = (
                "暗金珠宝"
                if entity
                else "蓝色珠宝"
                if title_color == "blue"
                else "黄色珠宝"
                if title_color == "yellow"
                else "蓝色/黄色珠宝"
            )
            return IdentityResult(
                subject="道具",
                category="珠宝",
                quality=jewel_quality,
                base_name=jewel_term,
                base_line=index,
                confidence=score if entity else 0.86 if title_color else 0.8,
                candidates=(
                    IdentityCandidate(
                        entity.name,
                        "暗金珠宝",
                        score,
                        ("珠宝类型行",),
                        key=entity.key,
                    ),
                ) if entity else (),
                evidence=(f"识别到珠宝类型行：{line}",),
                unresolved=not bool(entity) and not bool(title_color),
                quality_color=title_color,
            )

    return None


def _identify_currency(lines: tuple[str, ...]) -> IdentityResult | None:
    folded = "\n".join(lines)
    item_terms = [term for term in CURRENCY_TERMS if term in folded]
    if not item_terms:
        return None
    return IdentityResult(
        subject="道具",
        category="通货",
        quality="通货",
        base_name="",
        base_line=None,
        confidence=0.9,
        candidates=(),
        evidence=(f"识别到通货关键词：{', '.join(item_terms[:4])}",),
        unresolved=False,
    )


def _has_generic_type_line(
    lines: tuple[str, ...],
    base_index: int,
) -> bool:
    for line in lines[base_index + 1:base_index + 3]:
        if _compact(line) in {
            _compact(value) for value in GENERIC_TYPE_LINES
        }:
            return True
    return False


def _match_from_entities(
    lines: tuple[str, ...],
    entities: tuple[_Entity, ...] | list[_Entity],
    *,
    upper_index: int | None = None,
) -> tuple[_Entity | None, float]:
    selected = entities
    if upper_index is not None:
        selected = entities
    best_entity = None
    best_score = 0.0
    stop = upper_index if upper_index is not None else len(lines)
    search_lines = lines[:stop]
    for entity in selected:
        for line in search_lines:
            score, _alias = _best_identity_name_match(
                line,
                entity.aliases,
            )
            if score > best_score:
                best_score = score
                best_entity = entity
    return (
        best_entity if best_score >= 0.78 else None,
        best_score,
    )


def identify_lines(
    lines: tuple[str, ...] | list[str],
    *,
    colors: tuple[str, ...] | list[str] | None = None,
) -> IdentityResult:
    source_colors = tuple(colors or ())
    clean_pairs = tuple(
        (
            line.strip(),
            source_colors[index]
            if index < len(source_colors)
            else "",
        )
        for index, line in enumerate(lines)
        if isinstance(line, str) and line.strip()
    )
    clean_lines = tuple(pair[0] for pair in clean_pairs)
    clean_colors = tuple(pair[1] for pair in clean_pairs)
    special = _identify_special_item(clean_lines, clean_colors)
    if special is not None:
        return special

    base, base_index, base_score, matched_base_alias = _find_base(
        clean_lines
    )
    if base is None:
        currency = _identify_currency(clean_lines)
        if currency is not None:
            return currency
        return IdentityResult(
            subject="无法判断",
            category="",
            quality="",
            base_name="",
            base_line=None,
            confidence=0.0,
            candidates=(),
            evidence=("没有在 OCR 文字中找到可靠的底材名称",),
            unresolved=True,
        )

    base_key = _compact(base.name)
    title_color = _title_quality_color(
        clean_lines,
        clean_colors,
        base_index,
    )
    base_evidence = (
        f"底材：{base.name}（截图写作：{matched_base_alias}）"
        if _compact(matched_base_alias) != base_key
        else f"底材：{base.name}"
    )
    name_candidates: list[IdentityCandidate] = []
    for entity in (*UNIQUES_BY_BASE.get(base_key, ()), *SETS_BY_BASE.get(base_key, ())):
        name_score = 0.0
        matched_name = ""
        for line in clean_lines[:base_index]:
            score, alias = _best_identity_name_match(
                line,
                entity.aliases,
            )
            if score > name_score:
                name_score = score
                matched_name = alias
        if name_score >= 0.78:
            variable_bonus, variable_notes = _variable_evidence(
                entity,
                clean_lines,
                base_index + 1,
            )
            confidence = min(
                0.99,
                base_score * 0.42 + name_score * 0.58 + variable_bonus,
            )
            evidence = [
                f"底材行匹配：{matched_base_alias}",
                f"上方名称行匹配：{matched_name}",
                *variable_notes,
            ]
            name_candidates.append(IdentityCandidate(
                entity.name,
                entity.category,
                confidence,
                tuple(evidence),
                key=entity.key,
            ))

    if name_candidates:
        name_candidates.sort(key=lambda item: item.score, reverse=True)
        top = name_candidates[0]
        margin = (
            top.score - name_candidates[1].score
            if len(name_candidates) > 1
            else top.score
        )
        confidence = min(0.99, top.score + min(0.04, margin * 0.1))
        return IdentityResult(
            subject="装备",
            category=top.category,
            quality=top.category,
            base_name=base.name,
            base_line=base_index,
            confidence=confidence,
            candidates=tuple(name_candidates[:4]),
            evidence=(
                base_evidence,
                *top.evidence,
            ),
            unresolved=confidence < 0.72,
        )

    global_name_candidates = []
    for entity in (*UNIQUES, *SETS):
        best_score = 0.0
        matched_alias = ""
        for line in clean_lines[:base_index]:
            score, alias = _best_identity_name_match(
                line,
                entity.aliases,
            )
            if score > best_score:
                best_score = score
                matched_alias = alias
        if best_score >= 0.9:
            variable_bonus, variable_notes = _variable_evidence(
                entity,
                clean_lines,
                base_index + 1,
            )
            global_name_candidates.append(IdentityCandidate(
                entity.name,
                entity.category,
                min(
                    0.97,
                    best_score * 0.9 + base_score * 0.1 + variable_bonus,
                ),
                (
                    f"名称行匹配：{matched_alias}",
                    f"底材与原库不一致，可能使用了升级底材：{base.name}",
                    *variable_notes,
                ),
                key=entity.key,
            ))
    if global_name_candidates:
        global_name_candidates.sort(
            key=lambda item: item.score,
            reverse=True,
        )
        top = global_name_candidates[0]
        return IdentityResult(
            subject="装备",
            category=top.category,
            quality=top.category,
            base_name=base.name,
            base_line=base_index,
            confidence=top.score,
            candidates=tuple(global_name_candidates[:4]),
            evidence=(
                base_evidence,
                *top.evidence,
            ),
            unresolved=top.score < 0.82,
        )

    runeword_candidates = []
    for entity in RUNEWORDS:
        if not _runeword_base_compatible(entity, base):
            continue
        best_score = 0.0
        matched_alias = ""
        for line in clean_lines[:base_index]:
            score, alias = _best_identity_name_match(
                line,
                entity.aliases,
            )
            if score > best_score:
                best_score = score
                matched_alias = alias
        if best_score >= 0.8:
            variable_bonus, variable_notes = _variable_evidence(
                entity,
                clean_lines,
                base_index + 1,
            )
            runeword_candidates.append(IdentityCandidate(
                entity.name,
                "符文之语",
                min(
                    0.99,
                    best_score * 0.7
                    + base_score * 0.3
                    + variable_bonus,
                ),
                (
                    f"上方名称行匹配：{matched_alias}",
                    f"底材与符文之语兼容：{base.name}",
                    *variable_notes,
                ),
                key=entity.key,
            ))
    if runeword_candidates:
        runeword_candidates.sort(key=lambda item: item.score, reverse=True)
        top = runeword_candidates[0]
        return IdentityResult(
            subject="装备",
            category="符文之语",
            quality="符文之语",
            base_name=base.name,
            base_line=base_index,
            confidence=top.score,
            candidates=tuple(runeword_candidates[:4]),
            evidence=(
                base_evidence,
                *top.evidence,
            ),
            unresolved=top.score < 0.72,
            quality_color=title_color,
        )

    is_white = (
        not _has_meaningful_line_above(clean_lines, base_index)
        and (
            base_index == 0
            or _has_base_metadata_below(clean_lines, base_index)
        )
        and not _has_generic_type_line(clean_lines, base_index)
        and not title_color
    )
    quality_by_color = {
        "blue": "蓝装",
        "yellow": "黄装",
        "orange": "手工装",
    }
    colored_quality = quality_by_color.get(title_color, "")
    if not is_white:
        family, family_reason = _classify_magic_family(
            base.name,
            clean_lines,
            base_index,
            title_color,
        )
        return IdentityResult(
            subject="装备",
            category=family,
            quality=family,
            base_name=base.name,
            base_line=base_index,
            confidence=0.9 if "/" not in family else 0.76,
            candidates=(),
            evidence=(base_evidence, family_reason),
            unresolved="/" in family,
            quality_color=title_color,
        )
    evidence = (
        base_evidence,
        "底材位于提示框顶部，优先判断为白色底材"
        if is_white
        else "没有匹配到暗金、套装或符文之语名称",
    )
    return IdentityResult(
        subject="装备",
        category=(
            "白装底材"
            if is_white
            else colored_quality or "蓝装/黄装/手工候选"
        ),
        quality=(
            "白装"
            if is_white
            else colored_quality or "品质待确认"
        ),
        base_name=base.name,
        base_line=base_index,
        confidence=max(0.7, base_score),
        candidates=(),
        evidence=evidence,
        unresolved=not is_white and not bool(colored_quality),
        quality_color=title_color,
    )
