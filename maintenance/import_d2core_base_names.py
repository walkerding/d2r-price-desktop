"""Build the D2R base-name index from D2Core's planner data."""
from __future__ import annotations

import argparse
import json
import urllib.request
from pathlib import Path


DEFAULT_URL = (
    "https://cdn.d2core.com/data/d2r/3.4.0/"
    "planner.json?env=prod&v=2026110606"
)
OUTPUT = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "d2core_base_names_v1.json"
)


def fetch_json(url: str) -> dict:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def unique_names(values) -> list[str]:
    return list(dict.fromkeys(
        value.strip()
        for value in values
        if isinstance(value, str) and value.strip()
    ))


def build_index(payload: dict, source_url: str) -> dict:
    item_names = payload.get("itemNames") or {}
    items = []
    grade_labels = {
        0: "普通",
        1: "扩展",
        2: "精华",
    }
    for category in ("armor", "weapons", "misc"):
        for code, row in (payload.get(category) or {}).items():
            keys = (row.get("namestr"), row.get("code"), code)
            translated = next(
                (item_names[key] for key in keys if key in item_names),
                None,
            )
            names = unique_names(translated or ())
            if not names and row.get("name"):
                names = [str(row["name"])]
            if not names:
                continue
            items.append({
                "code": code,
                "name": names[0],
                "names": names,
                "category": category,
                "item_type": row.get("type") or "",
                "grade": grade_labels.get(row.get("version"), ""),
                "norm_code": row.get("normcode") or "",
                "exceptional_code": row.get("ubercode") or "",
                "elite_code": row.get("ultracode") or "",
                "level": row.get("level"),
                "required_level": row.get("levelreq"),
                "required_strength": row.get("reqstr"),
                "required_dexterity": row.get("reqdex"),
                "minimum_defense": row.get("minac"),
                "maximum_defense": row.get("maxac"),
                "minimum_damage": row.get("mindam"),
                "maximum_damage": row.get("maxdam"),
                "minimum_two_hand_damage": row.get("2handmindam"),
                "maximum_two_hand_damage": row.get("2handmaxdam"),
                "minimum_throw_damage": row.get("minmisdam"),
                "maximum_throw_damage": row.get("maxmisdam"),
                "durability": row.get("durability"),
                "speed": row.get("speed"),
                "max_sockets": row.get("gemsockets"),
            })
    return {
        "schema_version": 1,
        "source": {
            "provider": "D2Core",
            "url": "https://www.d2core.com/d2r/data/normal",
            "data_url": source_url,
            "data_version": payload.get("dataVersion"),
        },
        "items": items,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--planner-json")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()

    if args.planner_json:
        payload = json.loads(
            Path(args.planner_json).read_text(encoding="utf-8")
        )
    else:
        payload = fetch_json(args.url)
    result = build_index(payload, args.url)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(result['items'])} base names to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
