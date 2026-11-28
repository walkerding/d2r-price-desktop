# -*- coding: utf-8 -*-
"""Fill missing live-query keywords from each item's known names."""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

DATABASE = Path(r"E:\DSH\d2r-price\data\dictionaries\final_items_v3.json")
BACKUP_DIR = DATABASE.parent / "backups"
EXPECTED_MISSING = 12


def main() -> int:
    payload = json.loads(DATABASE.read_text(encoding="utf-8"))
    missing = [
        item for item in payload["items"]
        if not (item.get("search") or "").strip()
    ]
    if not missing:
        print("no changes: all items have search terms")
        return 0
    if len(missing) != EXPECTED_MISSING:
        raise RuntimeError(
            f"expected {EXPECTED_MISSING} missing search terms, "
            f"found {len(missing)}"
        )

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = BACKUP_DIR / f"final_items_v3.before-search-fill-{stamp}.json"
    shutil.copy2(DATABASE, backup)

    changed = []
    for item in missing:
        names = item.get("names") or {}
        terms = []
        for key in ("cn", "tw", "orig"):
            value = (names.get(key) or "").strip()
            if value and value not in terms:
                terms.append(value)
        if not terms:
            raise RuntimeError(f"no usable name for {item.get('slug')}")
        item["search"] = ",".join(terms)
        changed.append(item["slug"])

    temporary = DATABASE.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(DATABASE)
    print(f"filled={len(changed)}")
    print(",".join(changed))
    print(f"backup={backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
