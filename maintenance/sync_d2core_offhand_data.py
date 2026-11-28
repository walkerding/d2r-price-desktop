# -*- coding: utf-8 -*-
"""Build general-shield and Paladin-shield data from D2Core."""
from __future__ import annotations

import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
GENERAL_OUTPUT = DESKTOP_ROOT / "data" / "general_shields_v1.json"
PALADIN_OUTPUT = DESKTOP_ROOT / "data" / "paladin_shields_v1.json"
SOURCE_URL = (
    "https://cdn.d2core.com/data/d2r/3.4.0/planner.json"
    "?env=prod&v=2026110606"
)


def grade_for(code: str, row: dict) -> str:
    if code == row.get("ultracode"):
        return "精华"
    if code == row.get("ubercode"):
        return "扩展"
    return "普通"


def main() -> int:
    request = urllib.request.Request(
        SOURCE_URL,
        headers={"User-Agent": "D2RPriceResearch/1.0"},
    )
    raw = urllib.request.urlopen(request, timeout=60).read()
    planner = json.loads(raw)
    names = planner["itemNames"]
    source = {
        "provider": "D2Core",
        "url": SOURCE_URL,
        "game_version": planner.get("version"),
        "data_version": planner.get("dataVersion"),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    generated = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def collect(item_type: str) -> list[dict]:
        rows = []
        for code, row in planner["armor"].items():
            if row.get("type") != item_type:
                continue
            localized = names.get(row.get("namestr"), [])
            if not isinstance(localized, list) or len(localized) < 3:
                raise ValueError(f"missing localized names: {code}")
            rows.append({
                "slug": f"{item_type}-{code}",
                "code": code,
                "name": localized[0],
                "name_en": localized[1],
                "name_tw": localized[2],
                "legacy_name": localized[3] if len(localized) > 3 else "",
                "aliases": list(dict.fromkeys(
                    value for value in localized
                    if isinstance(value, str) and value
                )),
                "slot": "副手（盾牌）",
                "grade": grade_for(code, row),
                "required_level": int(row.get("levelreq") or 0),
                "required_strength": int(row.get("reqstr") or 0),
                "defense_min": int(row.get("minac") or 0),
                "defense_max": int(row.get("maxac") or 0),
                "max_sockets": int(row.get("gemsockets") or 0),
                "item_level": int(row.get("level") or 0),
                "class_restriction": (
                    "圣骑士" if item_type == "ashd" else ""
                ),
            })
        rows.sort(key=lambda row: (
            {"普通": 0, "扩展": 1, "精华": 2}[row["grade"]],
            row["name"],
        ))
        return rows

    general = collect("shie")
    paladin = collect("ashd")
    for item in general:
        item["valuable_general_shield"] = item["code"] == "uit"
    if len(general) != 24:
        raise ValueError(f"expected 24 general shields, got {len(general)}")
    if len(paladin) != 15:
        raise ValueError(f"expected 15 Paladin shields, got {len(paladin)}")

    write_payload(GENERAL_OUTPUT, {
        "schema_version": 1,
        "generated_at": generated,
        "source": source,
        "rules": {
            "valuable_general_shields": ["统治者大盾"],
        },
        "items": general,
    })
    write_payload(PALADIN_OUTPUT, {
        "schema_version": 1,
        "generated_at": generated,
        "source": source,
        "rules": {
            "scope": "精华圣骑士盾",
            "forms": ["有形", "无形"],
            "preferred_sockets": [0, 3, 4],
            "primary_variable": "全抗",
        },
        "items": paladin,
    })
    print(f"general_shields={len(general)}")
    print(f"paladin_shields={len(paladin)}")
    print(f"general_output={GENERAL_OUTPUT}")
    print(f"paladin_output={PALADIN_OUTPUT}")
    return 0


def write_payload(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


if __name__ == "__main__":
    raise SystemExit(main())
