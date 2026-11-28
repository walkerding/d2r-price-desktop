# -*- coding: utf-8 -*-
"""Update common affix ranges that differ from D2core 3.4.0."""
from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

DATABASE = Path(r"E:\DSH\d2r-price\data\dictionaries\final_items_v3.json")
BACKUP_DIR = DATABASE.parent / "backups"
DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

import core  # noqa: E402

UPDATES = {
    "coldkill": {"强化伤害": ((150, 190), (160, 200))},
    "ethereal-edge": {"强化伤害": ((150, 180), (220, 260))},
    "executioners-justice": {"强化伤害": ((240, 290), (260, 300))},
    "griswolds-edge": {"强化伤害": ((80, 120), (100, 160))},
    "serpent-lord": {"强化伤害": ((30, 40), (40, 80))},
    "swordguard": {
        "强化伤害": ((170, 180), (180, 230)),
        "所有抗性": ((10, 20), (20, 30)),
    },
    "the-atlantean": {"强化伤害": ((200, 250), (250, 300))},
    "the-impaler": {"强化伤害": ((140, 170), (170, 240))},
    "the-tannr-gorerod": {"强化伤害": ((80, 100), (200, 220))},
}


def main() -> int:
    payload = json.loads(DATABASE.read_text(encoding="utf-8"))
    by_slug = {item["slug"]: item for item in payload["items"]}
    changed = []
    for slug, fields in UPDATES.items():
        item = by_slug.get(slug)
        if item is None:
            raise RuntimeError(f"missing item: {slug}")
        for field, (old, new) in fields.items():
            found = False
            for entry in item.get("affixes") or []:
                if core.equipment_query._clean(entry.get("t") or "") != field:
                    continue
                if entry.get("v") != list(old):
                    raise RuntimeError(
                        f"{slug} {field}: expected {old}, found {entry.get('v')}"
                    )
                entry["v"] = list(new)
                changed.append((slug, field, old, new))
                found = True
                break
            if not found:
                raise RuntimeError(f"{slug}: field not found: {field}")

    expected = sum(len(fields) for fields in UPDATES.values())
    if len(changed) != expected:
        raise RuntimeError(f"expected {expected} updates, applied {len(changed)}")

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = BACKUP_DIR / f"final_items_v3.before-d2core-ranges-{stamp}.json"
    shutil.copy2(DATABASE, backup)
    temporary = DATABASE.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(DATABASE)
    print(f"updated={len(changed)}")
    for slug, field, old, new in changed:
        print(f"{slug} | {field} | {old[0]}-{old[1]} -> {new[0]}-{new[1]}")
    print(f"backup={backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
