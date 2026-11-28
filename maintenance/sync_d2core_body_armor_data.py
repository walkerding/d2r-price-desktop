# -*- coding: utf-8 -*-
"""Build the elite body-armor dictionary from D2Core public data."""
from __future__ import annotations

import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = DESKTOP_ROOT / "data" / "body_armor_elite_bases_v1.json"
CHARACTER_OUTPUT_PATH = (
    DESKTOP_ROOT / "data" / "character_body_armor_bases_v1.json"
)
SOURCE_URL = (
    "https://cdn.d2core.com/data/d2r/3.4.0/planner.json"
    "?env=prod&v=2026110606"
)


def main() -> int:
    request = urllib.request.Request(
        SOURCE_URL,
        headers={"User-Agent": "D2RPriceResearch/1.0"},
    )
    raw = urllib.request.urlopen(request, timeout=60).read()
    payload = json.loads(raw)
    names = payload["itemNames"]
    items = []
    character_items = []
    for code, row in payload["armor"].items():
        if row.get("type") != "tors":
            continue
        if not row.get("ultracode") or code != row["ultracode"]:
            continue
        localized = names.get(row.get("namestr"), [])
        if not isinstance(localized, list) or len(localized) < 4:
            raise ValueError(f"missing localized body armor names: {code}")
        strength = int(row.get("reqstr") or 0)
        defense_max = int(row.get("maxac") or 0)
        items.append({
            "slug": f"body-armor-{code}",
            "code": code,
            "name": localized[0],
            "name_en": localized[1],
            "name_tw": localized[2],
            "legacy_name": localized[3],
            "aliases": list(dict.fromkeys(
                value
                for value in localized
                if isinstance(value, str) and value
            )),
            "slot": "衣服",
            "grade": "精华",
            "required_level": int(row.get("levelreq") or 0),
            "required_strength": strength,
            "required_strength_ethereal": (
                strength - strength // 10
            ),
            "strength_over_200": strength > 200,
            "defense_min": int(row.get("minac") or 0),
            "defense_max": defense_max,
            "defense_min_ethereal": (
                int(row.get("minac") or 0) * 3 // 2
            ),
            "defense_max_ethereal": defense_max * 3 // 2,
            "defense_max_ethereal_15ed": (
                ((defense_max + 1) * 3 // 2) * 115 // 100
            ),
            "max_sockets": int(row.get("gemsockets") or 0),
            "item_level": int(row.get("level") or 0),
        })
    # Character-use bases are the same elite set plus exceptional Mage Plate.
    mage_plate = payload["armor"]["xtp"]
    mage_names = names.get(mage_plate.get("namestr"), [])
    character_items = [dict(item) for item in items]
    character_items.append({
        "slug": "body-armor-xtp",
        "code": "xtp",
        "name": mage_names[0],
        "name_en": mage_names[1],
        "name_tw": mage_names[2],
        "legacy_name": mage_names[3],
        "aliases": list(dict.fromkeys(
            value for value in (*mage_names, "法师之铠")
            if isinstance(value, str) and value
        )),
        "slot": "衣服",
        "grade": "扩展",
        "required_level": int(mage_plate.get("levelreq") or 0),
        "required_strength": int(mage_plate.get("reqstr") or 0),
        "required_strength_ethereal": (
            int(mage_plate.get("reqstr") or 0)
            - int(mage_plate.get("reqstr") or 0) // 10
        ),
        "strength_over_200": False,
        "defense_min": int(mage_plate.get("minac") or 0),
        "defense_max": int(mage_plate.get("maxac") or 0),
        "defense_min_ethereal": int(mage_plate.get("minac") or 0) * 3 // 2,
        "defense_max_ethereal": int(mage_plate.get("maxac") or 0) * 3 // 2,
        "defense_max_ethereal_15ed": (
            ((int(mage_plate.get("maxac") or 0) + 1) * 3 // 2)
            * 115 // 100
        ),
        "max_sockets": int(mage_plate.get("gemsockets") or 0),
        "item_level": int(mage_plate.get("level") or 0),
    })
    items.sort(key=lambda row: (
        row["strength_over_200"],
        row["name"],
    ))
    if len(items) != 15:
        raise ValueError(f"expected 15 elite body armors, got {len(items)}")
    runeword_names = sorted({
        value
        for key, localized in names.items()
        if key.startswith("runeword") and isinstance(localized, list)
        for value in localized
        if isinstance(value, str) and value
    })
    output = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": {
            "provider": "D2Core",
            "url": SOURCE_URL,
            "game_version": payload.get("version"),
            "data_version": payload.get("dataVersion"),
            "sha256": hashlib.sha256(raw).hexdigest(),
        },
        "rules": {
            "grade": "精华",
            "strength_warning_threshold": 200,
            "preferred_sockets": [0, 3, 4],
        },
        "runeword_names": runeword_names,
        "items": items,
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUTPUT_PATH.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(OUTPUT_PATH)
    character_output = {
        "schema_version": 1,
        "generated_at": output["generated_at"],
        "source": output["source"],
        "rules": {
            "forms": ["有形"],
            "grades": ["扩展（仅法师之铠）", "精华"],
            "excluded_sockets": [1, 2],
        },
        "runeword_names": runeword_names,
        "items": character_items,
    }
    character_temporary = CHARACTER_OUTPUT_PATH.with_suffix(".tmp")
    character_temporary.write_text(
        json.dumps(character_output, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    character_temporary.replace(CHARACTER_OUTPUT_PATH)
    print(f"items={len(items)}")
    for item in items:
        print(
            f"{item['name']} {item['defense_max_ethereal']} "
            f"str={item['required_strength']}/"
            f"{item['required_strength_ethereal']} "
            f"sockets={item['max_sockets']}"
        )
    print(f"output={OUTPUT_PATH}")
    print(f"character_output={CHARACTER_OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
