# -*- coding: utf-8 -*-
"""Import the user's complete equipment-value review export."""
from __future__ import annotations

import json
import re
import shutil
from datetime import datetime
from pathlib import Path

DATABASE = Path(r"E:\DSH\d2r-price\data\dictionaries\final_items_v3.json")
BACKUP_DIR = DATABASE.parent / "backups"
DEFAULT_INPUT = Path(
    r"C:\Users\WINDOWS\.codex\attachments"
    r"\2ed9c077-1fdc-45ce-935e-a1f70e53e877\已粘贴的文本.txt"
)
TIER_MAP = {
    "高价值": "high",
    "常用/日用": "common",
    "有价值": "valuable",
    "其他/无价值": "other",
}


def main() -> int:
    text = DEFAULT_INPUT.read_text(encoding="utf-8")
    current_tier = ""
    assignments: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        heading = re.match(r"^【(.+)】$", line)
        if heading:
            current_tier = TIER_MAP.get(heading.group(1), "")
            continue
        item = re.match(r"^-\s+.+?\s+\[([^\]]+)\]$", line)
        if item and current_tier:
            slug = item.group(1)
            if slug in assignments:
                raise RuntimeError(f"duplicate slug: {slug}")
            assignments[slug] = current_tier

    payload = json.loads(DATABASE.read_text(encoding="utf-8"))
    by_slug = {item["slug"]: item for item in payload["items"]}
    missing = sorted(by_slug.keys() - assignments.keys())
    unknown = sorted(assignments.keys() - by_slug.keys())
    if missing or unknown:
        raise RuntimeError(f"missing={missing}, unknown={unknown}")

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = BACKUP_DIR / f"final_items_v3.before-value-tiers-{stamp}.json"
    shutil.copy2(DATABASE, backup)
    for slug, tier in assignments.items():
        by_slug[slug]["value_tier"] = tier
        by_slug[slug]["value_reviewed_at"] = "2026-11-25"

    temporary = DATABASE.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(DATABASE)
    counts = {
        tier: sum(1 for value in assignments.values() if value == tier)
        for tier in TIER_MAP.values()
    }
    print(f"updated={len(assignments)}")
    print(counts)
    print(f"backup={backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
