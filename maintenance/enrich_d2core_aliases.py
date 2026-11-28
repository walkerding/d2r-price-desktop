# -*- coding: utf-8 -*-
"""Merge current D2core simplified-Chinese names into item aliases/search."""
from __future__ import annotations

import json
import shutil
import unicodedata
from datetime import datetime
from pathlib import Path

DATABASE = Path(r"E:\DSH\d2r-price\data\dictionaries\final_items_v3.json")
BACKUP_DIR = DATABASE.parent / "backups"
DATA_ROOT = Path(r"D:\Codex Project\.codex-temp\d2data")
PLANNER = DATA_ROOT / "d2core-planner.json"
STRINGS_ZH = DATA_ROOT / "d2core-strings-zhCN.json"


def normalize(value: str) -> str:
    return "".join(
        character
        for character in unicodedata.normalize("NFKD", value).casefold()
        if character.isalnum()
    )


def merge_csv(current: str, values: list[str]) -> str:
    result = []
    for value in [*(current or "").split(","), *values]:
        value = value.strip()
        if value and value not in result:
            result.append(value)
    return ",".join(result)


def main() -> int:
    payload = json.loads(DATABASE.read_text(encoding="utf-8"))
    planner = json.loads(PLANNER.read_text(encoding="utf-8"))
    strings = json.loads(STRINGS_ZH.read_text(encoding="utf-8"))
    zh_names = {row[1]: row[2] for row in strings}
    d2core_names = {
        normalize(row["index"]): zh_names.get(row["index"], "")
        for row in planner["uniqueItems"].values()
    }

    changed = []
    for item in payload["items"]:
        english = (item.get("names") or {}).get("en") or ""
        alias = d2core_names.get(normalize(english), "").strip()
        if not alias:
            continue
        known = {
            item.get("display_name"),
            (item.get("names") or {}).get("cn"),
            (item.get("names") or {}).get("tw"),
            (item.get("names") or {}).get("orig"),
        }
        if alias in known:
            continue
        before_alias = item.get("aliases") or ""
        before_search = item.get("search") or ""
        item["aliases"] = merge_csv(before_alias, [alias])
        item["search"] = merge_csv(before_search, [alias])
        if item["aliases"] != before_alias or item["search"] != before_search:
            changed.append(item["slug"])

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = BACKUP_DIR / f"final_items_v3.before-d2core-aliases-{stamp}.json"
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
