# -*- coding: utf-8 -*-
"""Specialized normalizer for Rainbow Facet listings."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

ELEMENTS = {"毒": "毒素", "冰": "冰霜", "电": "闪电", "火": "火焰"}
TRIGGERS = {
    "death": "死亡时触发",
    "level": "升级时触发",
}


@dataclass(frozen=True)
class RainbowFacetResult:
    is_facet: bool
    system: str | None = None
    trigger: str | None = None
    skill_damage: int | None = None
    enemy_resistance: int | None = None
    conflicts: dict[str, tuple] = field(default_factory=dict)


def _normalize(text: str) -> str:
    return (
        text.replace("－", "-")
        .replace("−", "-")
        .replace("＋", "+")
        .replace("／", "/")
        .replace("％", "%")
        .replace("，", ",")
        .replace("、", "/")
    )


def _choose(values: list[int]) -> tuple[int | None, tuple[int, ...]]:
    unique = tuple(dict.fromkeys(values))
    if not unique:
        return None, ()
    return (unique[0], ()) if len(unique) == 1 else (None, unique)


def parse_title(title: str) -> RainbowFacetResult:
    text = _normalize(title)
    normalized = text.lower()
    new_jewel_marker = bool(
        re.search(r"新\s*[毒冰电火]\s*(?:珠|猪)", text)
    )

    # New/other unique jewels are fetched by the same one-character search.
    has_facet_name = any(word in text for word in ("彩虹", "刻面", "魔石"))
    element_tokens = re.findall(r"([毒冰电火])\s*(?:珠|猪)", normalized)
    if has_facet_name:
        element_tokens += re.findall(r"([毒冰电火])", text)
    is_facet = has_facet_name or bool(element_tokens)
    if not is_facet:
        return RainbowFacetResult(False)

    conflicts: dict[str, tuple[int, ...]] = {}
    elements = tuple(dict.fromkeys(ELEMENTS[value] for value in element_tokens))
    system = elements[0] if len(elements) == 1 else None
    if len(elements) > 1:
        conflicts["伤害体系"] = elements

    death = bool(re.search(r"(?<![未不])死", text))
    level = bool(re.search(r"升|生|活", text))
    trigger = None
    if death and not level:
        trigger = TRIGGERS["death"]
    elif level and not death:
        trigger = TRIGGERS["level"]
    elif death and level and not ("死亡" in text or "死" not in text):
        conflicts["触发方式"] = ("升级时触发", "死亡时触发")

    damage_values: list[int] = []
    resistance_values: list[int] = []

    for match in re.finditer(
        r"([+\-]?\d{1,2})\s*%?\s*[毒冰电火]?\s*(?:技能)?(?:伤害|伤)",
        text,
    ):
        damage_values.append(abs(int(match.group(1))))
    for match in re.finditer(
        r"([+\-]?\d{1,2})\s*%?\s*[毒冰电火]?\s*(?:敌人)?抗(?:性)?",
        text,
    ):
        resistance_values.append(abs(int(match.group(1))))

    pair_candidates: list[tuple[int, int, int, int]] = []
    # Signed pair: -3+4 / +4-3 / +5/-4 / -5 + 3
    for match in re.finditer(
        r"([+\-])\s*(\d{1,2})\s*[/,\-]?\s*([+\-])\s*(\d{1,2})",
        text,
    ):
        sign_a, value_a, sign_b, value_b = match.groups()
        a, b = int(value_a), int(value_b)
        if sign_a == "-" and sign_b == "+":
            damage, resistance = b, a
        elif sign_a == "+" and sign_b == "-":
            damage, resistance = a, b
        else:
            continue
        pair_candidates.append((1, damage, resistance, match.start()))

    # Unsigned pair: 5-4 / 5/4 / 电珠 5 4
    for match in re.finditer(
        r"(?<!\d)([1-5])\s*[-/, ]\s*([+\-]?[1-5])(?!\d)",
        text,
    ):
        damage, resistance = int(match.group(1)), abs(int(match.group(2)))
        pair_candidates.append((2, damage, resistance, match.start()))

    # Compact pair before a colour word: 电珠活55祖母绿.
    for match in re.finditer(
        r"(?<!\d)([1-5])([1-5])\s*"
        r"(?:祖母绿|翠绿|绿色|红色|蓝色|黄色|紫色|粉色|白色|黑色|金色|橙色)",
        text,
    ):
        damage, resistance = int(match.group(1)), int(match.group(2))
        pair_candidates.append((3, damage, resistance, match.start()))

    # Compact convention: 35珠 = +3 skill damage / -5 resistance.
    for match in re.finditer(
        r"(?<!\d)([1-5])([1-5])\s*[新老升生死活]?\s*[毒冰电火](?:珠|伤|抗)?",
        text,
    ):
        damage, resistance = int(match.group(1)), int(match.group(2))
        pair_candidates.append((3, damage, resistance, match.start()))

    # Some sellers put the compact pair after the jewel: 冰珠子-44.
    for match in re.finditer(
        r"([毒冰电火])\s*珠(?:子)?\s*-?([1-5])([1-5])",
        text,
    ):
        damage, resistance = int(match.group(2)), int(match.group(3))
        pair_candidates.append((3, damage, resistance, match.start()))

    # Compact pair followed by a short qualifier: 33极品lj冰珠.
    for match in re.finditer(
        r"(?<!\d)([1-5])([1-5])[^0-9]{0,8}?([毒冰电火])珠",
        text,
    ):
        damage, resistance = int(match.group(1)), int(match.group(2))
        pair_candidates.append((3, damage, resistance, match.start()))

    # A lone digit next to 元素珠 means both values for common max/max and
    # low/low shorthand, unless explicit labeled values exist.
    for match in re.finditer(r"(?<!\d)([1-5])\s*[新老]?\s*[毒冰电火]珠", text):
        value = int(match.group(1))
        pair_candidates.append((4, value, value, match.start()))

    usable_pairs = [item for item in pair_candidates if item[1] and item[2]]
    if usable_pairs:
        best_priority = min(item[0] for item in usable_pairs)
        best = [item for item in usable_pairs if item[0] == best_priority]
        earliest = min(best, key=lambda item: item[3])
        pair_damage, damage_conflict = earliest[1], ()
        pair_resistance, resistance_conflict = earliest[2], ()
        if pair_damage is not None:
            if not damage_values:
                damage_values.append(pair_damage)
        elif damage_conflict:
            conflicts["技能伤害"] = damage_conflict
        if pair_resistance is not None:
            if not resistance_values:
                resistance_values.append(pair_resistance)
        elif resistance_conflict:
            conflicts["敌人抗性"] = resistance_conflict

    damage, damage_conflict = _choose(damage_values)
    resistance, resistance_conflict = _choose(resistance_values)
    if damage_conflict:
        conflicts["技能伤害"] = damage_conflict
    if resistance_conflict:
        conflicts["敌人抗性"] = resistance_conflict

    # "新电珠/新冰珠" usually refers to the newer unique jewels that the
    # platform sometimes files under the Rainbow Facet subtype. Their values
    # exceed the Rainbow Facet range. If the numeric values happen to remain
    # in 3..5, keep treating the listing as a possible Rainbow Facet.
    if new_jewel_marker and (
        (damage is not None and not 3 <= damage <= 5)
        or (resistance is not None and not 3 <= resistance <= 5)
        or damage is None
        or resistance is None
    ):
        return RainbowFacetResult(False)

    return RainbowFacetResult(
        is_facet=True,
        system=system,
        trigger=trigger,
        skill_damage=damage,
        enemy_resistance=resistance,
        conflicts=conflicts,
    )

