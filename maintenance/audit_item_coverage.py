# -*- coding: utf-8 -*-
"""Audit every catalog item for UI, parser and live-route coverage."""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

import core  # noqa: E402


def validate_field(slug: str, field: dict, context: str) -> None:
    minimum = field.get("minimum")
    maximum = field.get("maximum")
    text = field.get("text") or field.get("display") or ""
    if not isinstance(minimum, int) or not isinstance(maximum, int):
        raise ValueError(f"{context}: non-numeric range")
    if minimum > maximum:
        raise ValueError(f"{context}: reversed range {minimum}>{maximum}")
    if any(marker in text for marker in ("()", "（）", "None")):
        raise ValueError(f"{context}: malformed display text {text!r}")


def main() -> int:
    errors: list[tuple[str, str]] = []
    slots: Counter[str] = Counter()
    with_samples = 0
    with_variables = 0
    with_mutex = 0

    for slug, item in core.DB.items():
        slots[item.get("slot") or "missing"] += 1
        try:
            detail = core.item_detail(slug)
            config = core._config_for(item)
            type_id, _sub_type_id, keywords = core._route_for(item)
            if not detail["name"] or not detail["base"] or not detail["slot"]:
                raise ValueError("missing display metadata")
            if len(config.infos) != len(detail["variable"]):
                raise ValueError("UI/config variable count mismatch")
            if len(config.mutex_groups) != len(detail["groups"]):
                raise ValueError("UI/config mutex count mismatch")
            for field in detail["variable"]:
                validate_field(slug, field, field.get("key") or "variable")
            for group in detail["groups"]:
                for option in group.get("options") or []:
                    validate_field(
                        slug,
                        option,
                        f"{group.get('title') or 'mutex'}:"
                        f"{option.get('name') or 'option'}",
                    )
            if not type_id or not keywords:
                raise ValueError("missing live query route")
            if (core.SAMPLE_DIR / f"{slug}.json").is_file():
                with_samples += 1
            if detail["variable"]:
                with_variables += 1
            if detail["groups"]:
                with_mutex += 1
        except Exception as exc:  # noqa: BLE001 - collect every bad record
            errors.append((slug, f"{type(exc).__name__}: {exc}"))

    print(f"items={len(core.DB)}")
    print(f"with_samples={with_samples}")
    print(f"without_samples={len(core.DB) - with_samples}")
    print(f"with_variables={with_variables}")
    print(f"with_mutex={with_mutex}")
    print(f"errors={len(errors)}")
    for name, count in slots.most_common():
        print(f"slot | {name} | {count}")
    for slug, message in errors:
        print(f"ERROR | {slug} | {message}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
