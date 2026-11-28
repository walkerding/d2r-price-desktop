# -*- coding: utf-8 -*-
"""Build the white weapon-base table using the unique-item weapon taxonomy."""
from __future__ import annotations

import hashlib
import json
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


DESKTOP_ROOT = Path(__file__).resolve().parents[1]
OUTPUT = DESKTOP_ROOT / "data" / "white_weapon_bases_v1.json"
SOURCE_URL = (
    "https://cdn.d2core.com/data/d2r/3.4.0/planner.json"
    "?env=prod&v=2026110606"
)

KIND_BY_TYPE = {
    "axe": "斧",
    "swor": "剑",
    "mace": "钉头锤",
    "club": "钉头锤",
    "hamm": "钉头锤",
    "bow": "弓",
    "abow": "弓",
    "xbow": "十字弓",
    "knif": "匕首",
    "pole": "长柄武器",
    "jave": "标枪",
    "ajav": "标枪",
    "scep": "权杖",
    "staf": "法杖",
    "h2h": "爪子",
    "h2h2": "爪子",
    "wand": "手杖",
    "spea": "长矛",
    "aspe": "长矛",
    "taxe": "投掷武器",
    "tkni": "投掷武器",
    "orb": "法球",
}
EXCLUDED_KINDS = ("法球", "标枪", "投掷武器", "法杖", "十字弓")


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
    item_types = planner["itemTypes"]
    rows = []
    for code, row in planner["weapons"].items():
        item_type = row.get("type")
        kind = KIND_BY_TYPE.get(item_type)
        if kind is None:
            continue
        localized = names.get(row.get("namestr"), [])
        if not isinstance(localized, list) or len(localized) < 3:
            continue
        if not row.get("spawnable"):
            continue
        aliases = list(dict.fromkeys(
            value for value in localized
            if isinstance(value, str) and value
        ))
        type_rule = item_types.get(item_type) or {}
        rows.append({
            "slug": f"white-weapon-{code}",
            "code": code,
            "name": localized[0],
            "name_en": localized[1],
            "name_tw": localized[2],
            "aliases": aliases,
            "weapon_kind": kind,
            "d2_type": item_type,
            "grade": grade_for(code, row),
            "required_level": int(row.get("levelreq") or 0),
            "required_strength": int(row.get("reqstr") or 0),
            "required_dexterity": int(row.get("reqdex") or 0),
            "base_max_sockets": int(row.get("gemsockets") or 0),
            "max_sockets": int(type_rule.get("maxsock40") or 0),
            "speed": int(row.get("speed") or 0),
            "min_damage": int(row.get("mindam") or 0),
            "max_damage": int(row.get("maxdam") or 0),
        })
    rows.sort(key=lambda row: (
        row["weapon_kind"],
        {"普通": 0, "扩展": 1, "精华": 2}[row["grade"]],
        row["name"],
    ))
    if len(rows) != 291:
        raise ValueError(f"expected 291 white weapon bases, got {len(rows)}")
    counts = Counter(row["weapon_kind"] for row in rows)
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(
            timespec="seconds"
        ),
        "source": {
            "provider": "D2Core",
            "url": SOURCE_URL,
            "game_version": planner.get("version"),
            "data_version": planner.get("dataVersion"),
            "sha256": hashlib.sha256(raw).hexdigest(),
        },
        "rules": {
            "weapon_kind_order": [
                "斧", "剑", "钉头锤", "弓", "十字弓", "匕首",
                "长柄武器", "标枪", "权杖", "法杖", "爪子",
                "手杖", "长矛", "投掷武器", "法球",
            ],
            "excluded_weapon_kinds": list(EXCLUDED_KINDS),
            "excluded_types": ["tpot"],
        },
        "counts": dict(counts),
        "items": rows,
    }
    temporary = OUTPUT.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(OUTPUT)
    print(f"bases={len(rows)}")
    print(json.dumps(dict(counts), ensure_ascii=False))
    print(f"output={OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
