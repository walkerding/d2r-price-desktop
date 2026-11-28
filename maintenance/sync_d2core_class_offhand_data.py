# -*- coding: utf-8 -*-
"""Build provisional Warlock-book and Necromancer-head base tables."""
from __future__ import annotations

import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


DESKTOP_ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = DESKTOP_ROOT / "data"
SOURCE_URL = (
    "https://cdn.d2core.com/data/d2r/3.4.0/planner.json"
    "?env=prod&v=2026110606"
)

WARLOCK_CANDIDATES = (
    ("深渊", ("深渊",)),
    ("束缚恶魔", ("束缚恶魔", "束缚")),
    ("召唤污染魔", ("召唤污染魔", "污染魔")),
    ("召唤污秽者", ("召唤污秽者", "污秽者", "污绥者")),
    ("瘴气锁链", ("瘴气锁链", "瘴气链", "锁链")),
    ("邪术冲击", ("邪术冲击", "邪术")),
    ("烈焰波", ("烈焰波", "烈焰")),
    ("强化之熵", ("强化之熵", "强化之殇", "强化之嫡")),
    ("末日", ("末日",)),
)
NECRO_CANDIDATES = (
    ("剧毒新星", ("剧毒新星", "毒环")),
    ("降低抗性", ("降低抗性", "降抗")),
    ("衰老", ("衰老",)),
    ("骨矛", ("骨矛",)),
    ("骨魂", ("骨魂",)),
    ("尸体爆炸", ("尸体爆炸", "尸爆")),
    ("复生骷髅法师", ("复生骷髅法师", "骷髅法师")),
    ("黑暗傀儡", ("黑暗傀儡", "傀儡")),
    ("召唤物抗性", ("召唤物抗性",)),
    ("重生", ("重生",)),
    ("毒爆", ("毒爆",)),
    ("致命吸引", ("致命吸引",)),
)


def fetch_planner() -> tuple[bytes, dict]:
    request = urllib.request.Request(
        SOURCE_URL,
        headers={"User-Agent": "D2RPriceResearch/1.0"},
    )
    raw = urllib.request.urlopen(request, timeout=60).read()
    return raw, json.loads(raw)


def grade_for(code: str, row: dict) -> str:
    if code == row.get("ultracode"):
        return "精华"
    if code == row.get("ubercode"):
        return "扩展"
    return "普通"


def collect_bases(planner: dict, item_type: str, *, label: str) -> list[dict]:
    names = planner["itemNames"]
    max_sockets = 2
    rows = []
    for code, row in planner["armor"].items():
        if row.get("type") != item_type:
            continue
        localized = names.get(row.get("namestr"), [])
        if not isinstance(localized, list) or len(localized) < 3:
            raise ValueError(f"missing localized names: {code}")
        aliases = list(dict.fromkeys(
            value for value in localized
            if isinstance(value, str) and value
        ))
        rows.append({
            "slug": f"{label}-{code}",
            "code": code,
            "name": localized[0],
            "name_en": localized[1],
            "name_tw": localized[2],
            "legacy_name": localized[3] if len(localized) > 3 else "",
            "aliases": aliases,
            "grade": grade_for(code, row),
            "required_level": int(row.get("levelreq") or 0),
            "required_strength": int(row.get("reqstr") or 0),
            "defense_min": int(row.get("minac") or 0),
            "defense_max": int(row.get("maxac") or 0),
            "max_sockets": max_sockets,
            "class_restriction": "术士" if item_type == "grim" else "死灵法师",
            "can_roll_skill_mods": True,
        })
    rows.sort(key=lambda row: (
        {"普通": 0, "扩展": 1, "精华": 2}[row["grade"]],
        row["name"],
    ))
    if len(rows) != 15:
        raise ValueError(f"expected 15 {item_type} bases, got {len(rows)}")
    return rows


def candidate_payload(
    family: str,
    candidates: tuple[tuple[str, tuple[str, ...]], ...],
) -> dict:
    return {
        "schema_version": 1,
        "status": "provisional",
        "complete": False,
        "family": family,
        "note": (
            "核心技能来自当前DD373市场观察和已确认玩法方向；"
            "不是完整staffmod概率表，后续再补充。"
        ),
        "items": [
            {
                "name": name,
                "aliases": list(aliases),
                "status": "provisional",
            }
            for name, aliases in candidates
        ],
    }


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def main() -> int:
    raw, planner = fetch_planner()
    source = {
        "provider": "D2Core",
        "url": SOURCE_URL,
        "game_version": planner.get("version"),
        "data_version": planner.get("dataVersion"),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    generated = datetime.now(timezone.utc).isoformat(timespec="seconds")

    warlock = collect_bases(planner, "grim", label="warlock-book")
    necro = collect_bases(planner, "head", label="necro-head")
    common = {
        "schema_version": 1,
        "generated_at": generated,
        "source": source,
        "rules": {
            "max_sockets": 2,
            "forms": ["有形", "无形"],
            "selection": "主+3技能、可选副技能、0/2孔",
        },
    }
    write_json(
        DATA_ROOT / "warlock_books_v1.json",
        {**common, "family": "术士书", "items": warlock},
    )
    write_json(
        DATA_ROOT / "necro_heads_v1.json",
        {**common, "family": "死灵首级", "items": necro},
    )
    write_json(
        DATA_ROOT / "warlock_book_skill_candidates_v1.json",
        candidate_payload("术士书", WARLOCK_CANDIDATES),
    )
    write_json(
        DATA_ROOT / "necro_head_skill_candidates_v1.json",
        candidate_payload("死灵首级", NECRO_CANDIDATES),
    )
    print("warlock_bases=15")
    print("necro_bases=15")
    print(f"warlock_candidates={len(WARLOCK_CANDIDATES)}")
    print(f"necro_candidates={len(NECRO_CANDIDATES)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
