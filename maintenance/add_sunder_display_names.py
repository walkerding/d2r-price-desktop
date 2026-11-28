# -*- coding: utf-8 -*-
"""Add player-facing names and aliases for the twelve sundering charms."""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

DATABASE = Path(r"E:\DSH\d2r-price\data\dictionaries\final_items_v3.json")
BACKUP_DIR = DATABASE.parent / "backups"

SUNDER_NAMES = {
    "latent-flame-rift": ("未升级的破火", "破火"),
    "latent-cold-rupture": ("未升级的破冰", "破冰"),
    "latent-crack-of-the-heavens": ("未升级的破电", "破电"),
    "latent-rotting-fissure": ("未升级的破毒", "破毒"),
    "latent-bone-break": ("未升级的破物", "破物"),
    "latent-black-cleft": ("未升级的破魔", "破魔"),
    "renewed-flame-rift": ("升级后的破火", "破火"),
    "renewed-cold-rupture": ("升级后的破冰", "破冰"),
    "renewed-crack-of-the-heavens": ("升级后的破电", "破电"),
    "renewed-rotting-fissure": ("升级后的破毒", "破毒"),
    "renewed-bone-break": ("升级后的破物", "破物"),
    "renewed-black-cleft": ("升级后的破魔", "破魔"),
}


def unique(values):
    return list(dict.fromkeys(value for value in values if value))


def main() -> int:
    payload = json.loads(DATABASE.read_text(encoding="utf-8"))
    by_slug = {item["slug"]: item for item in payload["items"]}
    missing = sorted(set(SUNDER_NAMES) - by_slug.keys())
    if missing:
        raise RuntimeError(f"missing sundering charms: {missing}")

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = BACKUP_DIR / f"final_items_v3.before-sunder-names-{stamp}.json"
    shutil.copy2(DATABASE, backup)

    changed = []
    for slug, (display_name, short_name) in SUNDER_NAMES.items():
        item = by_slug[slug]
        names = item.get("names") or {}
        original_names = [
            names.get("cn"),
            names.get("tw"),
            names.get("orig"),
        ]
        aliases = [
            short_name,
            short_name + "板",
            short_name + "板子",
            "未升级" + short_name if slug.startswith("latent-")
            else "升级" + short_name,
            "潜在" + short_name if slug.startswith("latent-")
            else "焕新" + short_name,
            "破免板",
            "破免板子",
            *original_names,
        ]
        if short_name == "破物":
            aliases.extend(("破雾", "破雾板", "破雾板子"))

        item["display_name"] = display_name
        item["aliases"] = ",".join(unique(aliases))
        version_term = (
            "未升级" + short_name
            if slug.startswith("latent-")
            else "升级" + short_name
        )
        item["search"] = ",".join(unique([
            version_term,
            short_name,
            *(("破雾",) if short_name == "破物" else ()),
            names.get("cn"),
            names.get("tw"),
        ]))
        changed.append(slug)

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
