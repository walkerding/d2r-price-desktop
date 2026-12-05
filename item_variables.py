"""Variable definitions and OCR-line matching for unique and set items."""
from __future__ import annotations

import json
import math
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from unique_skill_pools import ORMUS_SKILLS


ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
DATABASE_PATH = ROOT / "vendor" / "d2rprice_data" / "final_items_v3.json"
SETS_PATH = ROOT / "data" / "set_items_v1.json"

VAR_TOKEN = re.compile(r"\{v\d*\}")
NUMBERS = re.compile(r"[-+]?\d+(?:\.\d+)?")
LABEL_NOISE = re.compile(r"[\s+＋%％()（）\[\]【】]")

VARIABLE_ALIASES = {
    "冰霜技能伤害": ("冰伤", "冰系伤害", "CSD"),
    "闪电技能伤害": ("电伤", "雷伤", "闪电伤害", "LD"),
    "火焰技能伤害": ("火伤", "火焰伤害", "FD"),
    "毒素技能伤害": ("毒伤", "毒素伤害", "PD"),
    "魔法技能伤害": ("魔法伤害", "魔伤", "MD"),
    "强化防御": ("增强防御", "防御强化", "ED", "EDef"),
    "防御": ("DEF", "Defense"),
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
    return value.strip()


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
            aliases = _unique((
                label,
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
                *(variable.get("aliases") or ()),
                *VARIABLE_ALIASES.get(variable.get("label") or "", ()),
                *SET_VARIABLE_ALIASES.get(variable.get("key") or "", ()),
            )),
        )
        for variable in item.get("variables") or ()
    )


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
    return profiles


PROFILES = _profiles()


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
    return ()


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


def _match_definition(
    definition: VariableDefinition,
    lines: tuple[str, ...],
    used_lines: set[int],
) -> VariableMatch:
    for line_index, line in enumerate(lines):
        if line_index in used_lines:
            continue
        normalized_line = _normalize(line)
        matched_aliases = [
            alias for alias in definition.aliases
            if len(_normalize(alias)) >= 2
            and _normalize(alias) in normalized_line
        ]
        if not matched_aliases:
            continue
        matched_alias = max(matched_aliases, key=len)
        if definition.choices:
            choice_aliases = [
                (choice, alias)
                for choice in definition.choices
                for alias in choice.aliases
                if len(_normalize(alias)) >= 2
                and _normalize(alias) in normalized_line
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
                used_lines.add(line_index)
                return VariableMatch(
                    definition,
                    values[0] if not values[0].is_integer() else int(values[0]),
                    line_index,
                    line,
                    choice.name,
                    0.96,
                    "matched",
                )
            return VariableMatch(
                definition,
                None,
                line_index,
                line,
                choice.name,
                0.6,
                "ambiguous",
            )

        values = [
            value for value in _number_candidates(line)
            if definition.minimum <= value <= definition.maximum
        ]
        if len(values) == 1:
            used_lines.add(line_index)
            return VariableMatch(
                definition,
                int(values[0]) if values[0].is_integer() else values[0],
                line_index,
                line,
                matched_alias,
                0.94,
                "matched",
            )
        if len(values) > 1:
            return VariableMatch(
                definition,
                None,
                line_index,
                line,
                matched_alias,
                0.58,
                "ambiguous",
            )
        return VariableMatch(
            definition,
            None,
            line_index,
            line,
            matched_alias,
            0.55,
            "value_missing",
        )
    return VariableMatch(
        definition,
        None,
        None,
        "",
        "",
        0.0,
        "missing",
    )


def extract_variables(
    item_key: str,
    item_name: str,
    category: str,
    lines: tuple[str, ...] | list[str],
    *,
    start_line: int = 0,
) -> VariableExtraction:
    definitions = definitions_for(item_key, category)
    searchable = tuple(lines[max(0, start_line):])
    used_lines: set[int] = set()
    matches = tuple(
        _match_definition(definition, searchable, used_lines)
        for definition in definitions
    )
    return VariableExtraction(
        item_key=item_key,
        item_name=item_name,
        category=category,
        definitions=definitions,
        matches=matches,
    )
