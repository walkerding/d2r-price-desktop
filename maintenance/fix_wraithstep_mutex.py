# -*- coding: utf-8 -*-
"""Represent Wraithstep's three class-skill branches as one real mutex group."""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

DATABASE = Path(r"E:\DSH\d2r-price\data\dictionaries\final_items_v3.json")
BACKUP_DIR = DATABASE.parent / "backups"
SLUG = "wraithstep"
OPTIONS = ("恶魔技能", "邪术技能", "混沌技能")


def main() -> int:
    payload = json.loads(DATABASE.read_text(encoding="utf-8"))
    item = next((row for row in payload["items"] if row.get("slug") == SLUG), None)
    if item is None:
        raise RuntimeError(f"missing item: {SLUG}")
    if (item.get("base") or {}).get("cn") != "镜化靴":
        raise RuntimeError("Wraithstep base item changed unexpectedly")

    existing_groups = [
        entry for entry in item.get("affixes") or []
        if "one_of" in entry and entry.get("one_of")
    ]
    if (
        len(existing_groups) == 1
        and [option.get("t") for option in existing_groups[0]["one_of"]] == list(OPTIONS)
    ):
        print("no changes: Wraithstep mutex is already correct")
        return 0

    old_affixes = item.get("affixes") or []
    empty_positions = [
        index for index, entry in enumerate(old_affixes)
        if "one_of" in entry and not entry.get("one_of")
    ]
    fixed_texts = {f"+1 {name} （仅限术士）" for name in OPTIONS}
    if len(empty_positions) != 1:
        raise RuntimeError(f"expected one empty mutex group, found {empty_positions}")

    group = {
        "one_of": [
            {"t": name, "lo": 1, "hi": 1}
            for name in OPTIONS
        ],
        "来源": "互斥组（新源）",
        "title": "技能分支（三选一）",
    }
    new_affixes = []
    for entry in old_affixes:
        if entry.get("text") in fixed_texts:
            continue
        if "one_of" in entry and not entry.get("one_of"):
            new_affixes.append(group)
            continue
        new_affixes.append(entry)
    if group not in new_affixes:
        raise RuntimeError("failed to insert Wraithstep mutex group")

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = BACKUP_DIR / f"final_items_v3.before-wraithstep-mutex-{stamp}.json"
    shutil.copy2(DATABASE, backup)

    item["affixes"] = new_affixes
    temporary = DATABASE.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(DATABASE)
    print(f"updated={SLUG}")
    print(f"options={','.join(OPTIONS)}")
    print(f"backup={backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
