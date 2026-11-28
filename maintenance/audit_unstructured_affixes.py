# -*- coding: utf-8 -*-
"""Audit every ranged affix not currently included in comparison."""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

DATABASE = Path(r"E:\DSH\d2r-price\data\dictionaries\final_items_v3.json")
OUTPUT = Path(__file__).resolve().parent.parent / "runtime" / "affix_audit.csv"


def main() -> int:
    payload = json.loads(DATABASE.read_text(encoding="utf-8"))
    items = payload["items"]
    rows = []
    names = Counter()
    slots = defaultdict(Counter)

    for item in items:
        item_name = (item.get("names") or {}).get("cn") or item.get("slug")
        item_slot = item.get("slot") or ""
        for index, affix in enumerate(item.get("affixes") or []):
            value_range = affix.get("v")
            if not (
                isinstance(value_range, list)
                and len(value_range) == 2
                and all(isinstance(value, int) for value in value_range)
            ):
                continue
            text = affix.get("t") or ""
            counted = bool(affix.get("数字匹配"))
            writings = affix.get("写法") or []
            if not counted:
                names[text] += 1
                slots[text][item_slot] += 1
                rows.append({
                    "slug": item.get("slug") or "",
                    "item": item_name,
                    "slot": item_slot,
                    "affix_index": index,
                    "affix": text,
                    "minimum": value_range[0],
                    "maximum": value_range[1],
                    "writings": " | ".join(map(str, writings)),
                    "source": affix.get("来源") or "",
                })

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]) if rows else ["slug"])
        writer.writeheader()
        writer.writerows(rows)

    print(f"items={len(items)}")
    print(f"unstructured_entries={len(rows)}")
    print(f"distinct_affixes={len(names)}")
    print(f"items_affected={len({row['slug'] for row in rows})}")
    print(f"report={OUTPUT}")
    print("top_affixes")
    for name, count in names.most_common(80):
        slot_text = ",".join(
            f"{slot}:{amount}" for slot, amount in slots[name].most_common(5)
        )
        print(f"{count:3d}\t{name}\t{slot_text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

