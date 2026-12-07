"""Variable definitions and OCR-line matching for unique and set items."""
from __future__ import annotations

import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass, replace
from pathlib import Path

from unique_skill_pools import ORMUS_SKILLS


ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
DATABASE_PATH = ROOT / "vendor" / "d2rprice_data" / "final_items_v3.json"
SETS_PATH = ROOT / "data" / "set_items_v1.json"
BASE_INDEX_PATH = ROOT / "data" / "d2core_base_names_v1.json"
RUNEWORD_PATHS = (
    ("helmet", "helmet_runewords_v1.json"),
    ("body_armor", "body_armor_runewords_v1.json"),
    ("weapon", "weapon_runewords_v1.json"),
    ("shield", "shield_runewords_v1.json"),
)

VAR_TOKEN = re.compile(r"\{v\d*\}")
NUMBERS = re.compile(r"[-+]?\d+(?:\.\d+)?")
LABEL_NOISE = re.compile(r"[\s+＋%％()（）\[\]【】]")
CANONICAL_METADATA_LINE = re.compile(
    r"^\s*\[\s*(?:MAX|MIN)\s*:\s*\d{1,5}\s*[A-Za-z]+\s*\]\s*$",
    re.I,
)
VARIABLE_METADATA_LINE = re.compile(
    r"需要\s*(?:等级|力量|敏捷|体力|精力)|"
    r"(?:物品|角色)等级|"
    r"等级\s*\d+\s*(?:沙漠)?佣",
    re.I,
)

VARIABLE_ALIASES = {
    "冰霜技能伤害": ("冰伤", "冰系伤害", "CSD"),
    "闪电技能伤害": ("电伤", "雷伤", "闪电伤害", "LD"),
    "火焰技能伤害": ("火伤", "火焰伤害", "FD"),
    "毒素技能伤害": ("毒伤", "毒素伤害", "PD"),
    "魔法技能伤害": ("魔法伤害", "魔伤", "MD"),
    "强化防御": ("增强防御", "防御强化", "ED", "EDef"),
    "防御": ("DEF", "Defense", "防御值"),
    "击中时偷取生命": (
        "吸血", "生命偷取", "吸取生命", "吸取生命值",
        "生命于击中时偷取", "击中偷取生命", "LL",
    ),
    "力量": ("STR", "力量值"),
    "敏捷": ("DEX", "敏捷值"),
    "体力": ("VIT", "体力值"),
    "精力": ("ENR", "ENG", "精力值"),
    "法力回复": ("回蓝", "法力重生", "Mana Regen"),
    "每次消灭恢复的法力": ("EK", "击杀回蓝", "杀敌回蓝"),
    "每次消灭恢复的生命": ("LK", "击杀回血", "杀敌回血"),
    "敌人的魔法抗性": ("魔法抗性", "魔抗", "减魔抗"),
    "敌人的火焰抗性": ("火焰抗性", "火抗", "减火抗"),
    "敌人的冰霜抗性": ("冰霜抗性", "冰抗", "减冰抗"),
    "敌人的闪电抗性": ("闪电抗性", "电抗", "减电抗"),
    "敌人的毒素抗性": ("毒素抗性", "毒抗", "减毒抗"),
    "所有抗性": ("全抗", "四抗", "RES"),
    "额外几率获得魔法物品": ("MF", "寻魔", "打宝"),
    "怪物额外掉落金币": ("EG", "打钱", "金币"),
    "更快速施法": ("FCR", "施法速度"),
    "提高攻击速度": ("IAS", "攻速"),
    "快速打击恢复": ("FHR", "打击恢复"),
    "高速跑步/行走": ("FRW", "高跑"),
    "孔数": ("镶孔", "Sockets"),
}
SET_VARIABLE_ALIASES = {
    "magic_find": (
        "MF", "魔法装备", "额外几率获得魔法物品", "寻魔",
    ),
    "enhanced_defense": ("强化防御", "增强防御", "ED"),
    "attack_rating": ("准确", "命中", "AR"),
    "magic_damage_reduction": ("魔法伤害降低", "减伤", "MDR"),
    "all_resistance": ("全抗", "所有抗性", "RES"),
}


@dataclass(frozen=True)
class VariableChoice:
    name: str
    minimum: int
    maximum: int
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class VariableDefinition:
    key: str
    label: str
    minimum: int
    maximum: int
    aliases: tuple[str, ...]
    choices: tuple[VariableChoice, ...] = ()
    number_mode: str = "unique"


@dataclass(frozen=True)
class VariableMatch:
    definition: VariableDefinition
    value: float | None
    line_index: int | None
    line: str
    matched_text: str
    confidence: float
    status: str


@dataclass(frozen=True)
class VariableExtraction:
    item_key: str
    item_name: str
    category: str
    definitions: tuple[VariableDefinition, ...]
    matches: tuple[VariableMatch, ...]

    @property
    def matched_count(self) -> int:
        return sum(
            match.status == "matched"
            for match in self.matches
        )

    @property
    def completeness(self) -> float:
        if not self.definitions:
            return 0.0
        return self.matched_count / len(self.definitions)


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _unique(values) -> tuple[str, ...]:
    return tuple(dict.fromkeys(
        str(value).strip()
        for value in values
        if isinstance(value, str) and value.strip()
    ))


def _normalize(text: str) -> str:
    value = unicodedata.normalize("NFKC", text or "")
    return LABEL_NOISE.sub("", value).casefold()


def _clean_label(template: str) -> str:
    value = VAR_TOKEN.sub("", template or "")
    value = value.replace("%", "").replace("+", "").strip(" -－")
    value = re.sub(r"[（(]\s*[)）]", "", value)
    return value.strip()


def _scope_free_aliases(label: str) -> tuple[str, ...]:
    aliases = [label]
    plain = re.sub(
        r"\s*[（(]\s*(?:仅限|限|专用|专属)[^）)]*[）)]",
        "",
        label,
    ).strip()
    if plain and plain != label:
        aliases.append(plain)
    if plain.startswith("至") and len(plain) > 2:
        aliases.append(plain[1:].strip())
    return _unique(aliases)


def _simple_range(entry: dict) -> tuple[int, int] | None:
    value = entry.get("v")
    if (
        isinstance(value, list)
        and len(value) == 2
        and all(isinstance(item, int) for item in value)
    ):
        return value[0], value[1]
    return None


def _unique_definitions(item: dict) -> tuple[VariableDefinition, ...]:
    variables = []
    for index, entry in enumerate(item.get("affixes") or ()):
        if "one_of" in entry:
            choices = []
            for option in entry.get("one_of") or ():
                name = _clean_label(option.get("t") or "")
                low = option.get("lo")
                high = option.get("hi")
                if (
                    name
                    and isinstance(low, int)
                    and isinstance(high, int)
                ):
                    choices.append(VariableChoice(
                        name,
                        low,
                        high,
                        (name,),
                    ))
            if choices:
                variables.append(VariableDefinition(
                    key=f"choice_{index}",
                    label=f"互斥词条 {index + 1}",
                    minimum=min(choice.minimum for choice in choices),
                    maximum=max(choice.maximum for choice in choices),
                    aliases=_unique(
                        alias
                        for choice in choices
                        for alias in choice.aliases
                    ),
                    choices=tuple(choices),
                ))
            continue

        span = _simple_range(entry)
        if span is not None:
            label = _clean_label(entry.get("t") or "")
            if not label:
                continue
            if "镶孔" in label or "孔数" in label:
                label = "孔数"
            aliases = _unique((
                *_scope_free_aliases(label),
                *(entry.get("写法") or ()),
                *VARIABLE_ALIASES.get(label, ()),
            ))
            variables.append(VariableDefinition(
                key=f"variable_{index}",
                label=label,
                minimum=span[0],
                maximum=span[1],
                aliases=aliases,
            ))
            continue

        text = entry.get("text") or ""
        fixed_socket = re.search(
            r"镶孔\s*[（(]?\s*(\d+)\s*[)）]?",
            text,
        )
        if fixed_socket:
            sockets = int(fixed_socket.group(1))
            variables.append(VariableDefinition(
                key=f"fixed_socket_{index}",
                label="孔数",
                minimum=sockets,
                maximum=sockets,
                aliases=("孔数", "镶孔", "Sockets"),
            ))

    if item.get("slug") == "ormus-robes":
        aliases = _unique(
            alias
            for _name, names in ORMUS_SKILLS
            for alias in names
        )
        variables.append(VariableDefinition(
            key="ormus_random_skill",
            label="随机法师技能（+3）",
            minimum=3,
            maximum=3,
            aliases=aliases,
            choices=tuple(
                VariableChoice(name, 3, 3, names)
                for name, names in ORMUS_SKILLS
            ),
        ))
    return tuple(variables)


def _set_definitions(item: dict) -> tuple[VariableDefinition, ...]:
    return tuple(
        VariableDefinition(
            key=variable["key"],
            label=variable["label"],
            minimum=variable["minimum"],
            maximum=variable["maximum"],
            aliases=_unique((
                variable.get("label"),
                *_scope_free_aliases(variable.get("label") or ""),
                *(variable.get("aliases") or ()),
                *VARIABLE_ALIASES.get(variable.get("label") or "", ()),
                *SET_VARIABLE_ALIASES.get(variable.get("key") or "", ()),
            )),
        )
        for variable in item.get("variables") or ()
    )


def _runeword_definitions(item: dict) -> tuple[VariableDefinition, ...]:
    definitions = []
    for index, variable in enumerate(item.get("variables") or ()):
        label = variable.get("label") or ""
        aliases = _unique((
            label,
            *(variable.get("aliases") or ()),
            *VARIABLE_ALIASES.get(label, ()),
            *(("DEF", "MAXDEF") if label == "符文防御" else ()),
        ))
        definitions.append(VariableDefinition(
            key=variable.get("key") or f"runeword_variable_{index}",
            label=label,
            minimum=variable["minimum"],
            maximum=variable["maximum"],
            aliases=aliases,
        ))
    return tuple(definitions)


def _base_definitions(base_name: str) -> tuple[VariableDefinition, ...]:
    key = _normalize(base_name)
    row = BASE_PROFILE_BY_NAME.get(key)
    if row is None:
        return ()
    definitions = []

    maximum_defense = row.get("maximum_defense") or 0
    minimum_defense = row.get("minimum_defense") or 0
    if maximum_defense:
        definitions.append(VariableDefinition(
            key="defense",
            label="防御",
            minimum=minimum_defense,
            maximum=math.ceil(maximum_defense * 1.5 * 1.15),
            aliases=("防御", "DEF", "Defense"),
        ))

    maximum_damage = row.get("maximum_damage") or 0
    minimum_damage = row.get("minimum_damage") or 0
    if maximum_damage:
        definitions.append(VariableDefinition(
            key="damage",
            label="基础伤害",
            minimum=minimum_damage,
            maximum=math.ceil(maximum_damage * 1.15),
            aliases=("伤害", "基础伤害", "Damage"),
        ))

    maximum_throw = row.get("maximum_throw_damage") or 0
    minimum_throw = row.get("minimum_throw_damage") or 0
    if maximum_throw:
        definitions.append(VariableDefinition(
            key="throw_damage",
            label="投掷伤害",
            minimum=minimum_throw,
            maximum=math.ceil(maximum_throw * 1.15),
            aliases=("投掷伤害", "投掷", "Throw"),
        ))

    durability = row.get("durability") or 0
    if durability:
        definitions.append(VariableDefinition(
            key="durability",
            label="耐久度",
            minimum=1,
            maximum=math.ceil(durability * 1.15),
            aliases=("耐久度", "耐久", "DUR"),
            number_mode="last",
        ))

    sockets = row.get("max_sockets") or 0
    if sockets:
        definitions.append(VariableDefinition(
            key="sockets",
            label="孔数",
            minimum=0,
            maximum=sockets,
            aliases=("镶孔", "孔数", "Sockets"),
        ))
    return tuple(definitions)


def _profiles() -> dict[tuple[str, str], dict]:
    profiles = {}
    unique_payload = _load_json(DATABASE_PATH)
    for item in unique_payload.get("items") or ():
        key = item.get("slug") or ""
        if key:
            profiles[(key, "暗金")] = item

    set_payload = _load_json(SETS_PATH)
    set_items = [
        *set_payload.get("standalone", ()),
        *(
            item
            for group in set_payload.get("sets", ())
            for item in group.get("items", ())
            if item.get("kind") == "item"
        ),
    ]
    for item in set_items:
        key = item.get("key") or ""
        if key:
            profiles[(key, "套装")] = item
    for group, filename in RUNEWORD_PATHS:
        payload = _load_json(ROOT / "data" / filename)
        for item in payload.get("items", ()):
            key = f"runeword:{group}:{item.get('key') or ''}"
            profiles[(key, "符文之语")] = item
    return profiles


PROFILES = _profiles()
BASE_PROFILE_BY_NAME = {
    _normalize(item.get("name") or ""): item
    for item in _load_json(BASE_INDEX_PATH).get("items", ())
}


def definitions_for(
    item_key: str,
    category: str,
) -> tuple[VariableDefinition, ...]:
    item = PROFILES.get((item_key, category))
    if item is None:
        return ()
    if category == "暗金":
        return _unique_definitions(item)
    if category == "套装":
        return _set_definitions(item)
    if category == "符文之语":
        return _runeword_definitions(item)
    if category == "白装底材":
        return _base_definitions(item.get("name") or "")
    return ()


def definitions_for_base(
    base_name: str,
) -> tuple[VariableDefinition, ...]:
    return _base_definitions(base_name)


def _number_candidates(line: str) -> list[float]:
    result = []
    for token in NUMBERS.findall(line):
        try:
            value = float(token)
        except ValueError:
            continue
        if math.isfinite(value):
            result.append(value)
            if value < 0:
                result.append(abs(value))
    return list(dict.fromkeys(result))


def _alias_in_line(alias: str, line: str) -> bool:
    alias_key = _normalize(alias)
    if len(alias_key) < 2:
        return False
    if alias_key.isascii() and len(alias_key) <= 4:
        searchable = unicodedata.normalize("NFKC", line or "").casefold()
        return bool(re.search(
            rf"(?<![A-Za-z]){re.escape(alias_key)}(?![A-Za-z])",
            searchable,
        ))
    return alias_key in _normalize(line)


def _match_definition(
    definition: VariableDefinition,
    lines: tuple[str, ...],
    used_lines: set[int],
    line_indices: tuple[int, ...] | None = None,
) -> VariableMatch:
    candidates: list[tuple[tuple[int, int], VariableMatch]] = []
    for offset, line in enumerate(lines):
        line_index = (
            line_indices[offset]
            if line_indices is not None
            else offset
        )
        if line_index in used_lines or VARIABLE_METADATA_LINE.search(line):
            continue
        matched_aliases = [
            alias for alias in definition.aliases
            if _alias_in_line(alias, line)
        ]
        if not matched_aliases:
            continue
        matched_alias = max(matched_aliases, key=len)
        if definition.choices:
            choice_aliases = [
                (choice, alias)
                for choice in definition.choices
                for alias in choice.aliases
                if _alias_in_line(alias, line)
            ]
            if not choice_aliases:
                continue
            choice, matched_alias = max(
                choice_aliases,
                key=lambda item: len(item[1]),
            )
            values = [
                value for value in _number_candidates(line)
                if choice.minimum <= value <= choice.maximum
            ]
            if len(values) == 1:
                match = VariableMatch(
                    definition,
                    values[0] if not values[0].is_integer() else int(values[0]),
                    line_index,
                    line,
                    choice.name,
                    0.96,
                    "matched",
                )
                candidates.append(((3, len(matched_alias)), match))
            else:
                match = VariableMatch(
                    definition,
                    None,
                    line_index,
                    line,
                    choice.name,
                    0.6,
                    "ambiguous",
                )
                candidates.append(((2, len(matched_alias)), match))
            continue

        values = [
            value for value in _number_candidates(line)
            if definition.minimum <= value <= definition.maximum
        ]
        selected_value = None
        if values:
            if definition.number_mode == "first":
                selected_value = values[0]
            elif definition.number_mode == "last":
                selected_value = values[-1]
            elif len(values) == 1:
                selected_value = values[0]
        if selected_value is not None:
            match = VariableMatch(
                definition,
                (
                    int(selected_value)
                    if selected_value.is_integer()
                    else selected_value
                ),
                line_index,
                line,
                matched_alias,
                0.94,
                "matched",
            )
            candidates.append(((3, len(matched_alias)), match))
        elif len(values) > 1:
            match = VariableMatch(
                definition,
                None,
                line_index,
                line,
                matched_alias,
                0.58,
                "ambiguous",
            )
            candidates.append(((2, len(matched_alias)), match))
        else:
            match = VariableMatch(
                definition,
                None,
                line_index,
                line,
                matched_alias,
                0.55,
                "value_missing",
            )
            candidates.append(((1, len(matched_alias)), match))
    if not candidates:
        return VariableMatch(
            definition,
            None,
            None,
            "",
            "",
            0.0,
            "missing",
        )
    _rank, match = max(candidates, key=lambda item: item[0])
    if match.status == "matched" and match.line_index is not None:
        used_lines.add(match.line_index)
    return match


def extract_variables(
    item_key: str,
    item_name: str,
    category: str,
    lines: tuple[str, ...] | list[str],
    *,
    start_line: int = 0,
    allow_pre_start_metadata: bool = False,
) -> VariableExtraction:
    definitions = definitions_for(item_key, category)
    offset = max(0, start_line)
    indexed_lines = tuple(
        (index, line)
        for index, line in enumerate(lines)
        if index >= offset
        or (
            allow_pre_start_metadata
            and CANONICAL_METADATA_LINE.match(line)
        )
    )
    searchable = tuple(line for _index, line in indexed_lines)
    line_indices = tuple(index for index, _line in indexed_lines)
    used_lines: set[int] = set()
    matches = []
    for definition in definitions:
        match = _match_definition(
            definition,
            searchable,
            used_lines,
            line_indices,
        )
        matches.append(match)
    return VariableExtraction(
        item_key=item_key,
        item_name=item_name,
        category=category,
        definitions=definitions,
        matches=tuple(matches),
    )


def extract_base_variables(
    base_name: str,
    lines: tuple[str, ...] | list[str],
    *,
    start_line: int = 0,
) -> VariableExtraction:
    definitions = definitions_for_base(base_name)
    offset = max(0, start_line)
    searchable = tuple(lines[offset:])
    used_lines: set[int] = set()
    matches = []
    for definition in definitions:
        match = _match_definition(definition, searchable, used_lines)
        if match.line_index is not None:
            match = replace(match, line_index=match.line_index + offset)
        matches.append(match)
    return VariableExtraction(
        item_key=_normalize(base_name),
        item_name=base_name,
        category="白装底材",
        definitions=definitions,
        matches=tuple(matches),
    )
