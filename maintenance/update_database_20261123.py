# -*- coding: utf-8 -*-
"""Apply the approved 2026-11-23 data corrections atomically."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from datetime import datetime
from pathlib import Path

OLD_UNIQUE_CHARMS = {
    "the-black-cleft",
    "the-bone-break",
    "the-cold-rupture",
    "the-crack-of-the-heavens",
    "the-flame-rift",
    "the-rotting-fissure",
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--database",
        type=Path,
        default=Path(r"E:\DSH\d2r-price\data\dictionaries\final_items_v3.json"),
    )
    args = parser.parse_args()
    database = args.database.resolve()
    payload = json.loads(database.read_text(encoding="utf-8"))
    items = payload.get("items")
    if not isinstance(items, list):
        raise SystemExit("database has no items list")

    found = {
        item.get("slug")
        for item in items
        if item.get("status") == "only-old"
    }
    if found != OLD_UNIQUE_CHARMS:
        raise SystemExit(
            "refusing update: only-old set changed; "
            f"expected={sorted(OLD_UNIQUE_CHARMS)} found={sorted(found)}"
        )

    backup_dir = database.parent / "backups"
    backup_dir.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = backup_dir / f"{database.stem}.before-old-charm-removal-{stamp}.json"
    shutil.copy2(database, backup)

    before = len(items)
    payload["items"] = [
        item for item in items if item.get("status") != "only-old"
    ]

    opalvein = next(
        (item for item in payload["items"] if item.get("slug") == "opalvein"),
        None,
    )
    if opalvein is None:
        raise SystemExit("opalvein missing; refusing partial update")
    corrected = 0
    for affix in opalvein.get("affixes") or []:
        text = affix.get("t") or ""
        if text == "{v1}每次消灭恢复的法力":
            affix["写法"] = ["EK", "法力", "击杀法力"]
            corrected += 1
        elif text == "{v1}每次消灭恢复的生命":
            affix["写法"] = ["LK", "生命", "击杀生命"]
            corrected += 1
    if corrected != 2:
        raise SystemExit(f"expected to correct two opalvein affixes, corrected={corrected}")

    temporary = database.with_suffix(database.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, database)

    print(f"backup={backup}")
    print(f"items={before}->{len(payload['items'])}")
    print(f"removed={sorted(OLD_UNIQUE_CHARMS)}")
    print("opalvein_ek_lk=corrected")
    print(f"sha256={digest(database)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

