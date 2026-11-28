"""White weapon-base taxonomy shared by the desktop UI and future modules."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PAYLOAD = json.loads(
    (ROOT / "data" / "white_weapon_bases_v1.json").read_text(
        encoding="utf-8"
    )
)
ALL_KIND_ORDER = tuple(PAYLOAD["rules"]["weapon_kind_order"])
EXCLUDED_KINDS = tuple(PAYLOAD["rules"]["excluded_weapon_kinds"])
KIND_ORDER = tuple(
    kind for kind in ALL_KIND_ORDER if kind not in EXCLUDED_KINDS
)
ALL_BASES = tuple(PAYLOAD["items"])
BASES = tuple(
    base for base in ALL_BASES if base["weapon_kind"] in KIND_ORDER
)
BY_KIND: dict[str, tuple[dict, ...]] = {}
ALL_BY_KIND: dict[str, tuple[dict, ...]] = {}

_grouped: dict[str, list[dict]] = defaultdict(list)
for _base in ALL_BASES:
    _grouped[_base["weapon_kind"]].append(_base)
for _kind in ALL_KIND_ORDER:
    ALL_BY_KIND[_kind] = tuple(_grouped[_kind])
for _kind in KIND_ORDER:
    BY_KIND[_kind] = tuple(_grouped[_kind])


def matching_kinds(needle: str) -> set[str]:
    needle = needle.strip().casefold()
    if not needle:
        return set(KIND_ORDER)
    matches = set()
    for kind, bases in BY_KIND.items():
        if needle in kind.casefold():
            matches.add(kind)
            continue
        if any(
            needle in alias.casefold()
            for base in bases
            for alias in base.get("aliases", ())
        ):
            matches.add(kind)
    return matches
