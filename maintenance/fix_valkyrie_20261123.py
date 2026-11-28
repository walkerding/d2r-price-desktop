# -*- coding: utf-8 -*-
"""Fix Valkyrie Wing data and the ambiguous enhanced-defense synonym."""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(r"E:\DSH\d2r-price")
DATABASE = ROOT / "data" / "dictionaries" / "final_items_v3.json"
PARSER = ROOT / "d2rprice" / "affix_parse.py"
BACKUPS = ROOT / "data" / "dictionaries" / "backups"


def atomic_write(path: Path, text: str) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
        handle.flush()
    temporary.replace(path)


def main() -> int:
    BACKUPS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    shutil.copy2(DATABASE, BACKUPS / f"final_items_v3.before-valkyrie-{stamp}.json")
    shutil.copy2(PARSER, BACKUPS / f"affix_parse.before-defense-fix-{stamp}.py")

    payload = json.loads(DATABASE.read_text(encoding="utf-8"))
    item = next(
        (row for row in payload["items"] if row.get("slug") == "valkyrie-wing"),
        None,
    )
    if item is None:
        raise SystemExit("valkyrie-wing missing")

    expected = {
        "{v1}亚马逊技能等级": {
            "写法": ["亚马逊技能", "亚马逊技", "技能", "技"],
            "数字匹配": True,
        },
        "{v1}%强化防御": {
            "写法": ["强化防御", "ED", "ed"],
            "数字匹配": True,
        },
        "{v1}每次消灭恢复的法力": {
            "写法": ["EK", "ek", "回蓝", "击杀回蓝", "杀敌回蓝", "击杀法力"],
            "数字匹配": True,
        },
    }
    updated = 0
    for affix in item.get("affixes") or []:
        values = expected.get(affix.get("t") or "")
        if values:
            affix.update(values)
            updated += 1
    if updated != 3:
        raise SystemExit(f"expected 3 Valkyrie affixes, updated={updated}")

    atomic_write(
        DATABASE,
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
    )

    parser_text = PARSER.read_text(encoding="utf-8")
    synonym = '    "强化防御": ("防御",),\n'
    ambiguous_name = (
        '        if len(core) >= 2 and (core in word or word in core):\n'
    )
    strict_name = '        if len(core) >= 2 and core in word:\n'
    if synonym not in parser_text:
        raise SystemExit("expected enhanced-defense synonym was not found")
    if ambiguous_name not in parser_text:
        raise SystemExit("expected bidirectional name match was not found")
    parser_text = parser_text.replace(synonym, "")
    parser_text = parser_text.replace(
        ambiguous_name,
        strict_name,
        1,
    )
    atomic_write(PARSER, parser_text)

    print("valkyrie_affixes=3")
    print("defense_synonym=removed")
    print("name_match=strict")
    print(f"backup_stamp={stamp}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

