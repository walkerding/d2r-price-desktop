# -*- coding: utf-8 -*-
"""Build Druid pelt and skill dictionaries from D2Core public data."""
from __future__ import annotations

import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
HELM_OUTPUT = DESKTOP_ROOT / "data" / "druid_helm_bases_v1.json"
SKILL_OUTPUT = DESKTOP_ROOT / "data" / "druid_skills_v1.json"
BASE_URL = "https://cdn.d2core.com/data/d2r/3.4.0/"
QUERY = "?env=prod&v=2026110606"


def fetch_json(url: str) -> tuple[bytes, dict | list]:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "D2RPriceResearch/1.0"},
    )
    raw = urllib.request.urlopen(request, timeout=60).read()
    return raw, json.loads(raw)


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def main() -> int:
    planner_url = BASE_URL + "planner.json" + QUERY
    strings_url = BASE_URL + "strings_zhCN.json" + QUERY
    raw, planner = fetch_json(planner_url)
    _, strings = fetch_json(strings_url)
    localized = {
        row[1]: row[2]
        for row in strings
        if isinstance(row, list) and len(row) >= 3
    }
    names = planner["itemNames"]

    bases = []
    for code, row in planner["armor"].items():
        if row.get("type") != "pelt":
            continue
        item_names = names.get(row.get("namestr"), [])
        if not isinstance(item_names, list) or len(item_names) < 4:
            raise ValueError(f"missing localized pelt names: {code}")
        if code == row.get("ultracode"):
            grade = "精华"
        elif code == row.get("ubercode"):
            grade = "扩展"
        else:
            grade = "普通"
        bases.append({
            "slug": f"druid-helm-{code}",
            "code": code,
            "name": item_names[0],
            "name_en": item_names[1],
            "name_tw": item_names[2],
            "legacy_name": item_names[3],
            "aliases": list(dict.fromkeys(
                value
                for value in item_names
                if isinstance(value, str) and value
            )),
            "slot": "头盔",
            "family": "德鲁伊专属头盔",
            "grade": grade,
            "class_restriction": "德鲁伊",
            "can_roll_skill_mods": True,
            "required_level": int(row.get("levelreq") or 0),
            "required_strength": int(row.get("reqstr") or 0),
            "required_strength_ethereal": (
                int(row.get("reqstr") or 0)
                - int(row.get("reqstr") or 0) // 10
            ),
            "defense_min": int(row.get("minac") or 0),
            "defense_max": int(row.get("maxac") or 0),
            "max_sockets": int(row.get("gemsockets") or 0),
        })
    bases.sort(key=lambda row: (
        {"普通": 0, "扩展": 1, "精华": 2}[row["grade"]],
        row["name"],
    ))
    if len(bases) != 15:
        raise ValueError(f"expected 15 Druid pelts, got {len(bases)}")

    skills = []
    for key, row in planner["skills"].items():
        if row.get("charclass") != "dru":
            continue
        skill_id = int(row.get("id") or key)
        # Skillname IDs are offset by one in the D2 string tables. Skillan is
        # used as a fallback for reordered or newly added skills.
        skill_name = (
            localized.get(f"Skillname{skill_id + 1}")
            or localized.get(f"Skillan{skill_id + 1}")
            or row.get("skill")
        )
        skills.append({
            "id": skill_id,
            "key": row.get("skill") or key,
            "name": skill_name,
            "required_level": int(row.get("reqlevel") or 0),
            "aliases": list(dict.fromkeys(filter(None, (
                skill_name,
                localized.get(f"Skillan{skill_id + 1}"),
                row.get("skill"),
            )))),
        })
    skills.sort(key=lambda row: row["id"])
    if len(skills) != 30:
        raise ValueError(f"expected 30 Druid skills, got {len(skills)}")

    source = {
        "provider": "D2Core",
        "planner_url": planner_url,
        "strings_url": strings_url,
        "game_version": planner.get("version"),
        "data_version": planner.get("dataVersion"),
        "planner_sha256": hashlib.sha256(raw).hexdigest(),
    }
    generated = datetime.now(timezone.utc).isoformat(timespec="seconds")
    write_json(HELM_OUTPUT, {
        "schema_version": 1,
        "generated_at": generated,
        "source": source,
        "items": bases,
    })
    write_json(SKILL_OUTPUT, {
        "schema_version": 1,
        "generated_at": generated,
        "source": source,
        "items": skills,
    })
    print(f"helm_bases={len(bases)}")
    print(f"skills={len(skills)}")
    print(f"helm_output={HELM_OUTPUT}")
    print(f"skill_output={SKILL_OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
