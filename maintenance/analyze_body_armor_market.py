# -*- coding: utf-8 -*-
"""Rebuild ethereal body-armor reports from the canonical query parser."""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

import body_armor_query  # noqa: E402

POOL_PATH = (
    DESKTOP_ROOT / "runtime" / "base-research" / "body-armor-market.json"
)
OUTPUT_JSON = (
    DESKTOP_ROOT / "runtime" / "base-research" / "body-armor-analysis.json"
)
OUTPUT_CSV = (
    DESKTOP_ROOT / "runtime" / "base-research" / "body-armor-listings.csv"
)


def main() -> int:
    pool = json.loads(POOL_PATH.read_text(encoding="utf-8"))
    standardized = [
        body_armor_query.standardize_listing(row)
        for row in pool["listings"]
    ]
    rows = []
    for row in standardized:
        socket_group = (
            3 if row["socket_state"] in {"natural3", "task3"}
            else 0 if row["socket_state"] in {
                "empty", "implicit_empty", "task4",
            }
            else row["sockets"]
        )
        rows.append({
            "title": row["title"],
            "price": row["price"],
            "shop_number": row["shop_number"],
            "url": row["url"],
            "category": row["category"],
            "base": row["base"],
            "form": row["form"],
            "socket_state": row["socket_state"],
            "socket_group": "" if socket_group is None else socket_group,
            "defense": "" if row["defense"] is None else row["defense"],
            "defense_source": row["defense_source"],
            "enhanced_defense": (
                "" if row["enhanced_defense"] is None
                else row["enhanced_defense"]
            ),
            "required_strength_normal": (
                "" if row["required_strength_normal"] is None
                else row["required_strength_normal"]
            ),
            "required_strength_ethereal": (
                "" if row["required_strength"] is None
                else row["required_strength"]
            ),
            "strength_over_200": int(row["strength_over_200"]),
            "reason": row["reason"],
        })

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    candidates = [
        row for row in standardized if row["category"] == "candidate"
    ]
    default_result = body_armor_query.evaluate_rows(
        pool["listings"],
        body_armor_query.BodyArmorQuerySettings(),
    )
    summary = {
        "generated_at": pool.get("generated_at"),
        "pool_size": len(rows),
        "categories": dict(Counter(row["category"] for row in rows)),
        "candidate_socket_states": dict(Counter(
            row["socket_state"] for row in candidates
        )),
        "candidate_defense_sources": dict(Counter(
            row["defense_source"] for row in candidates
        )),
        "candidate_bases": dict(Counter(
            row["base"] for row in candidates
        ).most_common()),
        "candidate_strength_over_200": sum(
            row["strength_over_200"] for row in candidates
        ),
        "default_query": {
            key: len(value)
            for key, value in default_result["groups"].items()
        },
    }
    temporary = OUTPUT_JSON.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(OUTPUT_JSON)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"csv={OUTPUT_CSV}")
    print(f"json={OUTPUT_JSON}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
