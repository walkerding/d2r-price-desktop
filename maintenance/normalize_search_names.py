# -*- coding: utf-8 -*-
"""Ensure every known item name is also available as a live search keyword."""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

DATABASE = Path(r"E:\DSH\d2r-price\data\dictionaries\final_items_v3.json")
BACKUP_DIR = DATABASE.parent / "backups"


def merge_csv(current: str, values: list[str]) -> str:
    result = []
    for value in [*(current or "").split(","), *values]:
        value = value.strip()
        if value and value not in result:
            result.append(value)
    return ",".join(result)


def main() -> int:
    payload = json.loads(DATABASE.read_text(encoding="utf-8"))
    changed = []
    for item in payload["items"]:
        names = item.get("names") or {}
        known = [
            item.get("display_name") or "",
            names.get("cn") or "",
            names.get("tw") or "",
            names.get("orig") or "",
            *(item.get("aliases") or "").split(","),
        ]
        before = item.get("search") or ""
        after = merge_csv(before, known)
        if after != before:
            item["search"] = after
            changed.append(item["slug"])

    if not changed:
        print("no changes: all known names are already searchable")
        return 0
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = BACKUP_DIR / f"final_items_v3.before-search-names-{stamp}.json"
    shutil.copy2(DATABASE, backup)
    temporary = DATABASE.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(DATABASE)
    print(f"updated={len(changed)}")
    print(",".join(changed))
    print(f"backup={backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
