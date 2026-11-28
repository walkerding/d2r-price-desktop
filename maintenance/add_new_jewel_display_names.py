# -*- coding: utf-8 -*-
"""Add clear element-based display names for the six new unique jewels."""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

DATABASE = Path(r"E:\DSH\d2r-price\data\dictionaries\final_items_v3.json")
BACKUP_DIR = DATABASE.parent / "backups"

JEWELS = {
    "protectors-stone": (
        "新珠子-物理",
        ("新物珠", "新物理珠", "物理新珠"),
    ),
    "protectors-frost": (
        "新珠子-冰霜",
        ("新冰珠", "新冰霜珠", "冰霜新珠"),
    ),
    "guardians-light": (
        "新珠子-魔法",
        ("新魔珠", "新魔法珠", "魔法新珠"),
    ),
    "guardians-thunder": (
        "新珠子-闪电",
        ("新电珠", "新雷珠", "新闪电珠", "闪电新珠"),
    ),
    "defenders-bile": (
        "新珠子-毒素",
        ("新毒珠", "新毒素珠", "毒素新珠"),
    ),
    "defenders-fire": (
        "新珠子-火焰",
        ("新火珠", "新火焰珠", "火焰新珠"),
    ),
}


def merge_csv(current: str, values: tuple[str, ...] | list[str]) -> str:
    result = []
    for value in [*(current or "").split(","), *values]:
        value = value.strip()
        if value and value not in result:
            result.append(value)
    return ",".join(result)


def main() -> int:
    payload = json.loads(DATABASE.read_text(encoding="utf-8"))
    by_slug = {item["slug"]: item for item in payload["items"]}
    missing = sorted(set(JEWELS) - by_slug.keys())
    if missing:
        raise RuntimeError(f"missing jewels: {missing}")

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = BACKUP_DIR / f"final_items_v3.before-new-jewel-names-{stamp}.json"
    shutil.copy2(DATABASE, backup)
    for slug, (display_name, aliases) in JEWELS.items():
        item = by_slug[slug]
        names = item.get("names") or {}
        item["display_name"] = display_name
        item["aliases"] = merge_csv(
            item.get("aliases") or "",
            [*aliases, names.get("cn") or ""],
        )
        item["search"] = merge_csv(
            item.get("search") or "",
            [*aliases, names.get("cn") or "", names.get("tw") or ""],
        )

    temporary = DATABASE.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(DATABASE)
    print(f"updated={len(JEWELS)}")
    print(",".join(JEWELS))
    print(f"backup={backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
