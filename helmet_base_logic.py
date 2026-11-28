"""Query bounds for the elite general-helmet base module."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

DATA_PATH = (
    Path(__file__).resolve().parent / "data" / "helmet_elite_bases_v1.json"
)
MAX_ENHANCED_DEFENSE = 15


@dataclass(frozen=True)
class DefenseBounds:
    minimum: int
    maximum: int


def load_bases() -> tuple[dict, ...]:
    payload = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    return tuple(payload["items"])


def _maximum_with_ed(
    base_maximum: int,
    ed: int = MAX_ENHANCED_DEFENSE,
    *,
    ethereal: bool = False,
) -> int:
    """Return the integer defense of a superior item.

    D2 gives armor with enhanced defense a base roll of normal maximum + 1.
    All calculations are integer operations and fractions are truncated.
    """
    superior_base = (
        (base_maximum + 1) * 3 // 2
        if ethereal
        else base_maximum + 1
    )
    return superior_base * (100 + ed) // 100


def defense_from_ed(
    base: dict,
    enhanced_defense: int,
    *,
    ethereal: bool,
) -> int:
    """Apply the user-confirmed maximum-defense plus ED formula."""
    if not 1 <= enhanced_defense <= MAX_ENHANCED_DEFENSE:
        raise ValueError(
            f"超强 ED 必须在 1–{MAX_ENHANCED_DEFENSE} 之间。"
        )
    return _maximum_with_ed(
        base["defense_max"],
        enhanced_defense,
        ethereal=ethereal,
    )


def defense_bounds(
    form: str,
    base_codes: tuple[str, ...] = (),
) -> DefenseBounds:
    """Return possible integer defense bounds for a helmet query.

    ``form`` is ``有形``, ``无形`` or ``不限``. An empty ``base_codes`` means
    all useful elite general helmets.
    """
    if form not in {"有形", "无形", "不限"}:
        raise ValueError(f"未知形态：{form}")
    bases = load_bases()
    if base_codes:
        wanted = set(base_codes)
        bases = tuple(base for base in bases if base["code"] in wanted)
        missing = wanted - {base["code"] for base in bases}
        if missing:
            raise ValueError(f"未知底材：{', '.join(sorted(missing))}")

    forms = ("有形", "无形") if form == "不限" else (form,)
    minimums = []
    maximums = []
    for base in bases:
        if "有形" in forms:
            minimums.append(base["defense_min"])
            maximums.append(_maximum_with_ed(base["defense_max"]))
        if "无形" in forms:
            minimums.append(base["defense_min_ethereal"])
            maximums.append(_maximum_with_ed(
                base["defense_max"],
                ethereal=True,
            ))
    return DefenseBounds(minimum=min(minimums), maximum=max(maximums))


def validate_defense_input(
    low: int,
    high: int,
    form: str,
    base_codes: tuple[str, ...] = (),
) -> None:
    if low > high:
        raise ValueError("防御范围的低值不能大于高值。")
    bounds = defense_bounds(form, base_codes)
    if low < bounds.minimum or high > bounds.maximum:
        raise ValueError(
            f"防御范围超出可能值：当前形态和底材允许 "
            f"{bounds.minimum}–{bounds.maximum}。"
        )
