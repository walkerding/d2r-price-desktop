# -*- coding: utf-8 -*-
"""Split DD373 scepter weapons out of the legacy staff bucket."""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

DATABASE = Path(r"E:\DSH\d2r-price\data\dictionaries\final_items_v3.json")
BACKUP_DIR = DATABASE.parent / "backups"

SCEPTER_SLUGS = {
    "knell-striker",
    "hand-of-blessed-light",
    "heavens-light",
    "the-redeemer",
    "the-fetid-sprinkler",
    "zakarums-hand",
    "stormeye",
    "astreons-iron-ward",
    "rusthandle",
}


def main() -> int:
    payload = json.loads(DATABASE.read_text(encoding="utf-8"))
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    shutil.copy2(
        DATABASE,
        BACKUP_DIR / f"final_items_v3.before-scepter-split-{stamp}.json",
    )

    changed = []
    for item in payload["items"]:
        if item.get("slug") in SCEPTER_SLUGS:
            if item.get("slot") != "武器" or item.get("weapon_kind") != "法杖":
                raise SystemExit(
                    f"unexpected item: {item.get('slug')} "
                    f"slot={item.get('slot')} kind={item.get('weapon_kind')}"
                )
            item["weapon_kind"] = "权杖"
            changed.append(item["slug"])

    if set(changed) != SCEPTER_SLUGS:
        raise SystemExit(f"expected {len(SCEPTER_SLUGS)}, changed {len(changed)}")

    temporary = DATABASE.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(DATABASE)
    print(f"changed={len(changed)}")
    print(",".join(sorted(changed)))
    print(f"backup_stamp={stamp}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
