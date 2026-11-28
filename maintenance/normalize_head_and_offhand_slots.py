# -*- coding: utf-8 -*-
"""Normalize class-specific head and offhand records and remove quest loot."""
from __future__ import annotations

import json
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path

DATABASE = Path(r"E:\DSH\d2r-price\data\dictionaries\final_items_v3.json")
BACKUP_DIR = DATABASE.parent / "backups"

HEAD_CATEGORIES = {
    "头盔": {
        "andariels-visage",
        "biggins-bonnet",
        "blackhorns-face",
        "coif-of-glory",
        "crown-of-ages",
        "crown-of-thieves",
        "darksight-helm",
        "duskdeep",
        "giant-skull",
        "griffons-eye",
        "harlequin-crest",
        "hellwardens-will",
        "howltusk",
        "kiras-guardian",
        "nightwings-veil",
        "peasant-crown",
        "rockstopper",
        "stealskull",
        "steel-shade",
        "tarnhelm",
        "the-face-of-horror",
        "undead-crown",
        "valkyrie-wing",
        "vampire-gaze",
        "veil-of-steel",
        "wormskull",
    },
    "头盔（野蛮人专用）": {
        "arreats-face",
        "demonhorns-edge",
        "halaberds-reign",
        "wolfhowl",
    },
    "头盔（德鲁伊专用）": {
        "cerebus-bite",
        "jalals-mane",
        "ravenlore",
        "spirit-keeper",
    },
}

OFFHAND_CATEGORIES = {
    "副手（盾牌）": {
        "blackoak-shield",
        "bverrit-keep",
        "gerkes-sanctuary",
        "head-hunters-glory",
        "lance-guard",
        "lidless-wall",
        "medusas-gaze",
        "mosers-blessed-circle",
        "pelta-lunata",
        "radaments-sphere",
        "spike-thorn",
        "spirit-ward",
        "steelclash",
        "stormchaser",
        "stormguild",
        "stormshield",
        "swordback-hold",
        "the-ward",
        "tiamats-rebuke",
        "umbral-disk",
        "visceratuant",
        "wall-of-the-eyeless",
    },
    "副手（死灵专用）": {
        "boneflame",
        "darkforce-spawn",
        "homunculus",
    },
    "副手（术士专用）": {
        "ars-aldiabolos",
        "ars-dulmephistos",
        "ars-torbaalos",
        "measured-wrath",
    },
    "副手（圣骑士专用）": {
        "alma-negra",
        "dragonscale",
        "herald-of-zakarum",
    },
}

QUEST_ITEM_SLUG = "amulet-of-the-viper"


def expected_slots() -> dict[str, str]:
    result: dict[str, str] = {}
    for slot, slugs in (*HEAD_CATEGORIES.items(), *OFFHAND_CATEGORIES.items()):
        duplicate = result.keys() & slugs
        if duplicate:
            raise RuntimeError(f"slugs assigned twice: {sorted(duplicate)}")
        result.update({slug: slot for slug in slugs})
    return result


def validate(items: list[dict]) -> None:
    expected = expected_slots()
    if len(expected) != 66:
        raise RuntimeError(f"expected 66 head/offhand records, map has {len(expected)}")

    if any(item.get("slug") == QUEST_ITEM_SLUG for item in items):
        raise RuntimeError("Amulet of the Viper is still present")

    actual_records = [
        item
        for item in items
        if (item.get("slot") or "").startswith(("头盔", "副手"))
    ]
    actual_slugs = {item["slug"] for item in actual_records}
    if actual_slugs != expected.keys():
        missing = sorted(expected.keys() - actual_slugs)
        extra = sorted(actual_slugs - expected.keys())
        raise RuntimeError(f"head/offhand set mismatch: missing={missing}, extra={extra}")

    wrong = [
        (item["slug"], item.get("slot"), expected[item["slug"]])
        for item in actual_records
        if item.get("slot") != expected[item["slug"]]
    ]
    if wrong:
        raise RuntimeError(f"wrong head/offhand slots: {wrong}")

    if len(items) != 402:
        raise RuntimeError(f"expected 402 items after removal, found {len(items)}")
    counts = Counter(item["slot"] for item in actual_records)
    if counts["头盔"] != 26:
        raise RuntimeError(f"expected 26 common helmets, found {counts['头盔']}")
    if counts["头盔（野蛮人专用）"] != 4:
        raise RuntimeError(f"expected 4 barbarian helms, found {counts['头盔（野蛮人专用）']}")
    if counts["头盔（德鲁伊专用）"] != 4:
        raise RuntimeError(f"expected 4 druid helms, found {counts['头盔（德鲁伊专用）']}")
    if counts["副手（盾牌）"] != 22:
        raise RuntimeError(f"expected 22 common shields, found {counts['副手（盾牌）']}")
    if counts["副手（死灵专用）"] != 3:
        raise RuntimeError(f"expected 3 necromancer offhands, found {counts['副手（死灵专用）']}")
    if counts["副手（术士专用）"] != 4:
        raise RuntimeError(f"expected 4 warlock offhands, found {counts['副手（术士专用）']}")
    if counts["副手（圣骑士专用）"] != 3:
        raise RuntimeError(f"expected 3 paladin shields, found {counts['副手（圣骑士专用）']}")


def main() -> int:
    payload = json.loads(DATABASE.read_text(encoding="utf-8"))
    items = payload["items"]
    expected = expected_slots()
    by_slug = {item["slug"]: item for item in items}

    missing_slugs = sorted(expected.keys() - by_slug.keys())
    if missing_slugs:
        raise RuntimeError(f"missing expected records: {missing_slugs}")

    slot_changes = [
        (slug, by_slug[slug].get("slot"), slot)
        for slug, slot in expected.items()
        if by_slug[slug].get("slot") != slot
    ]
    remove_quest_item = QUEST_ITEM_SLUG in by_slug
    if not slot_changes and not remove_quest_item:
        validate(items)
        print("no changes: head/offhand categories already current")
        print("items=402")
        return 0

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = BACKUP_DIR / f"final_items_v3.before-head-offhand-audit-{stamp}.json"
    shutil.copy2(DATABASE, backup)

    for slug, _old_slot, new_slot in slot_changes:
        by_slug[slug]["slot"] = new_slot
    if remove_quest_item:
        items.remove(by_slug[QUEST_ITEM_SLUG])

    validate(items)
    temporary = DATABASE.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(DATABASE)

    print(f"slot_changes={len(slot_changes)}")
    for slug, old_slot, new_slot in slot_changes:
        print(f"{slug} | {old_slot} -> {new_slot}")
    print(f"removed={QUEST_ITEM_SLUG if remove_quest_item else 'already absent'}")
    print(f"backup={backup}")
    print("items=402")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
