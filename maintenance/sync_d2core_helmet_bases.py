# -*- coding: utf-8 -*-
"""Build the elite general-helmet base dictionary from D2Core game data."""
from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = DESKTOP_ROOT / "data" / "helmet_elite_bases_v1.json"
BARBARIAN_OUTPUT_PATH = (
    DESKTOP_ROOT / "data" / "barbarian_helm_bases_v1.json"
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
    armor = payload["armor"]
    names = payload["itemNames"]

    items = []
    barbarian_items = []
    for code, row in armor.items():
        if row.get("type") == "phlm":
            localized = names.get(row.get("namestr"), [])
            if not isinstance(localized, list) or len(localized) < 4:
                raise ValueError(f"missing localized barbarian names: {code}")
            if code == row.get("ultracode"):
                tier = "精华"
            elif code == row.get("ubercode"):
                tier = "扩展"
            else:
                tier = "普通"
            strength = int(row.get("reqstr") or 0)
            barbarian_items.append({
                "slug": f"barb-helm-{code}",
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
                "slot": "头盔",
                "family": "野蛮人专属头盔",
                "grade": tier,
                "class_restriction": "野蛮人",
                "can_roll_skill_mods": True,
                "required_level": int(row.get("levelreq") or 0),
                "required_strength": strength,
                "required_strength_ethereal": (
                    strength - strength // 10
                ),
                "defense_min": int(row.get("minac") or 0),
                "defense_max": int(row.get("maxac") or 0),
                "max_sockets": int(row.get("gemsockets") or 0),
            })
            continue
        if row.get("type") not in {"helm", "circ"}:
            continue
        # D2Core represents the elite tier by using the item whose code equals
        # the final upgrade code. This also correctly selects Diadem while
        # excluding Circlet, Coronet, and Tiara.
        if not row.get("ultracode") or code != row["ultracode"]:
            continue
        if int(row.get("gemsockets") or 0) < 3:
            continue
        localized = names.get(row.get("namestr"), [])
        if not isinstance(localized, list) or len(localized) < 4:
            raise ValueError(f"missing localized names: {code}")
        strength = int(row.get("reqstr") or 0)
        minimum_defense = int(row.get("minac") or 0)
        maximum_defense = int(row.get("maxac") or 0)
        items.append({
            "slug": f"base-{code}",
            "code": code,
            "name": localized[0],
            "name_en": localized[1] or row.get("name") or "",
            "name_tw": localized[2],
            "legacy_name": localized[3],
            "aliases": list(dict.fromkeys(
                value for value in localized if isinstance(value, str) and value
            )),
            "slot": "头盔",
            "family": "头环" if row.get("type") == "circ" else "通用头盔",
            "grade": "精华",
            "minimum_useful_sockets": 3,
            "class_restriction": "",
            "can_roll_skill_mods": False,
            "required_level": int(row.get("levelreq") or 0),
            "required_strength": strength,
            "required_strength_ethereal": (
                strength - strength // 10
            ),
            "defense_min": minimum_defense,
            "defense_max": maximum_defense,
            "defense_min_ethereal": minimum_defense * 3 // 2,
            "defense_max_ethereal": maximum_defense * 3 // 2,
            "superior_base_defense_max": maximum_defense + 1,
            "superior_base_defense_max_ethereal": (
                (maximum_defense + 1) * 3 // 2
            ),
            "defense_max_tangible_15ed": (
                (maximum_defense + 1) * 115 // 100
            ),
            "defense_max_ethereal_15ed": (
                ((maximum_defense + 1) * 3 // 2) * 115 // 100
            ),
            "max_sockets": int(row.get("gemsockets") or 0),
            "item_level": int(row.get("level") or 0),
            "upgrade_chain": {
                "normal": row.get("normcode"),
                "exceptional": row.get("ubercode"),
                "elite": row.get("ultracode"),
            },
        })

    items.sort(key=lambda row: (
        0 if row["name"] == "权冠" else 1,
        row["name"],
    ))
    barbarian_items.sort(key=lambda row: (
        {"普通": 0, "扩展": 1, "精华": 2}[row["grade"]],
        row["name"],
    ))
    runeword_names = sorted({
        value
        for key, localized in names.items()
        if key.startswith("runeword") and isinstance(localized, list)
        for value in localized
        if isinstance(value, str) and value
    })
    if len(items) != 5:
        raise ValueError(f"expected 5 useful elite general helmets, got {len(items)}")
    if len(barbarian_items) != 15:
        raise ValueError(
            f"expected 15 barbarian helmets, got {len(barbarian_items)}"
        )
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
        "scope": {
            "slot": "头盔",
            "grade": "精华",
            "general_only": True,
            "excluded": [
                "普通级通用头盔",
                "扩展级通用头盔",
                "最大孔数低于3的通用头盔",
                "野蛮人专属头盔",
                "德鲁伊专属头盔",
            ],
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
    barbarian_output = {
        "schema_version": 1,
        "generated_at": output["generated_at"],
        "source": output["source"],
        "scope": {
            "slot": "头盔",
            "class_restriction": "野蛮人",
            "grades": ["普通", "扩展", "精华"],
            "purpose": "5BO底材查询",
        },
        "runeword_names": runeword_names,
        "items": barbarian_items,
    }
    barbarian_temporary = BARBARIAN_OUTPUT_PATH.with_suffix(".tmp")
    barbarian_temporary.write_text(
        json.dumps(barbarian_output, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    barbarian_temporary.replace(BARBARIAN_OUTPUT_PATH)
    print(f"items={len(items)}")
    for item in items:
        print(
            f"{item['name']} ({item['name_en']}) "
            f"def={item['defense_min']}-{item['defense_max']} "
            f"eth_def={item['defense_min_ethereal']}-"
            f"{item['defense_max_ethereal']} "
            f"str={item['required_strength']}/"
            f"{item['required_strength_ethereal']} "
            f"sockets={item['max_sockets']}"
        )
    print(f"output={OUTPUT_PATH}")
    print(f"barbarian_output={BARBARIAN_OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
