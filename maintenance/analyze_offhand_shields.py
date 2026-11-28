# -*- coding: utf-8 -*-
"""Analyze general and Paladin shield listings from the DD373 sample."""
from __future__ import annotations

import csv
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
POOL_PATH = (
    DESKTOP_ROOT / "runtime" / "base-research" / "offhand-shield-market.json"
)
GENERAL_PATH = DESKTOP_ROOT / "data" / "general_shields_v1.json"
PALADIN_PATH = DESKTOP_ROOT / "data" / "paladin_shields_v1.json"
OUTPUT_JSON = (
    DESKTOP_ROOT / "runtime" / "base-research"
    / "offhand-shield-analysis.json"
)
OUTPUT_CSV = (
    DESKTOP_ROOT / "runtime" / "base-research"
    / "offhand-shield-listings.csv"
)

GENERAL_ALIASES = {
    "uit": (
        "统治者大盾",
        "君主盾",
        "统盾",
        "白统盾",
        "统治者之盾",
    ),
}
PALADIN_ALIASES = {
    "pab": ("神圣小盾",),
    "pac": ("神圣轻圆盾", "神圣青圆盾"),
    "pad": ("库拉斯特盾", "库盾", "库拉斯特之盾"),
    "pae": ("萨卡兰姆盾", "撒卡兰姆盾", "萨卡兰姆盾牌"),
    "paf": ("漩涡盾", "旋风盾", "涡旋盾"),
}

SOCKET_NUMBER = r"[0-9一二三四五六七八九]"
ACTUAL_SOCKET = re.compile(
    rf"(?:天然|天生|已)?\s*({SOCKET_NUMBER})\s*孔|"
    rf"({SOCKET_NUMBER})\s*S(?![A-Za-z0-9])",
    re.I,
)
TASK_SOCKET = re.compile(
    rf"任务(?:必|直接)?(?:打孔)?\s*({SOCKET_NUMBER})\s*(?:孔|空|[sS])|"
    rf"可(?:打|堵|任务打)\s*({SOCKET_NUMBER})\s*(?:孔|空|[sS])|"
    rf"(?:打孔)(?:必|直接)?\s*({SOCKET_NUMBER})\s*(?:孔|空|[sS])",
    re.I,
)
EMPTY_SOCKET = re.compile(r"无孔|未打孔|没有孔|0\s*孔|光板")
ETHEREAL = re.compile(r"无形|非有形|ETH(?!\w)", re.I)
MATERIAL = re.compile(r"有型|有形", re.I)
DEFENSE = re.compile(r"(\d{2,4})\s*(?:防|防御|def)(?!\w)", re.I)
ALL_RESISTANCE = re.compile(
    r"(\d{1,2})\s*(?:全抗|所有抗性|四抗|抗性|抗|RES|R)"
    r"(?![A-Za-z])|"
    r"(?:全抗|所有抗性|四抗|抗性)\s*[:：]?\s*(\d{1,2})",
    re.I,
)
BUNDLE = re.compile(r"送|赠|打包|任选|自选|买一送一|拍\s*1\s*发\s*[2-9]")
COMPLETED_RUNEWORD = re.compile(r"成品|已完成|已经做好|做好的")


def numbers(pattern: re.Pattern[str], title: str) -> list[int]:
    title = unicodedata.normalize("NFKC", title)
    result = []
    for match in pattern.finditer(title):
        value = next((part for part in match.groups() if part), None)
        if value is None:
            continue
        result.append(
            int(value) if value.isdigit()
            else "一二三四五六七八九".index(value) + 1
        )
    return sorted(set(result))


def matched_base(title: str, mapping: dict[str, tuple[str, ...]]) -> str:
    identity = re.split(r"关联|可换|也可|或者|比|类似|类同", title)[0]
    matches = []
    for code, aliases in mapping.items():
        positions = [
            identity.casefold().find(alias.casefold())
            for alias in aliases
            if alias.casefold() in identity.casefold()
        ]
        if positions:
            matches.append((min(positions), code))
    if not matches:
        return ""
    matches.sort()
    return matches[0][1]


def main() -> int:
    pool = json.loads(POOL_PATH.read_text(encoding="utf-8"))
    general_items = json.loads(
        GENERAL_PATH.read_text(encoding="utf-8")
    )["items"]
    paladin_items = json.loads(
        PALADIN_PATH.read_text(encoding="utf-8")
    )["items"]
    general_by_code = {item["code"]: item for item in general_items}
    paladin_by_code = {item["code"]: item for item in paladin_items}

    rows = []
    categories = Counter()
    sockets = Counter()
    general_forms = Counter()
    paladin_forms = Counter()
    paladin_resistance = Counter()
    paladin_bases = Counter()
    for listing in pool["listings"]:
        title = listing["title"]
        general_code = matched_base(title, GENERAL_ALIASES)
        paladin_code = matched_base(title, PALADIN_ALIASES)
        if general_code and paladin_code:
            category = "ambiguous"
            base = {}
        elif general_code:
            category = "general"
            base = general_by_code[general_code]
        elif paladin_code:
            category = "paladin"
            base = paladin_by_code[paladin_code]
        else:
            category = "unrecognised"
            base = {}

        ethereal = bool(ETHEREAL.search(title))
        material = bool(MATERIAL.search(title))
        actual = numbers(ACTUAL_SOCKET, TASK_SOCKET.sub(" ", title))
        task = numbers(TASK_SOCKET, title)
        socket_value = actual[0] if len(actual) == 1 else None
        socket_state = "unknown"
        if len(actual) > 1:
            socket_state = "ambiguous"
        elif socket_value is not None:
            socket_state = f"natural{socket_value}"
        elif task:
            socket_state = f"task{task[0]}"
            socket_value = 0
        elif EMPTY_SOCKET.search(title):
            socket_state = "empty"
            socket_value = 0
        elif category in {"general", "paladin"}:
            socket_state = "implicit_empty"
            socket_value = 0

        defenses = numbers(DEFENSE, title)
        resistances = numbers(ALL_RESISTANCE, title)
        if category == "paladin":
            paladin_forms["无形" if ethereal else "有形" if material else "未写"] += 1
            paladin_bases[base["name"]] += 1
            for value in resistances:
                paladin_resistance[value] += 1
        if category == "general":
            general_forms["无形" if ethereal else "有形" if material else "未写"] += 1
        categories[category] += 1
        sockets[(category, socket_state)] += 1
        rows.append({
            "title": title,
            "price": listing["price"],
            "shop_number": listing["shop_number"],
            "url": listing["url"],
            "category": category,
            "base": base.get("name", ""),
            "grade": base.get("grade", ""),
            "form": "无形" if ethereal else "有形" if material else "未写",
            "socket_state": socket_state,
            "sockets": "" if socket_value is None else socket_value,
            "defense_values": "/".join(map(str, defenses)),
            "all_resistance": "/".join(map(str, resistances)),
        })

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = {
        "generated_at": pool.get("generated_at"),
        "pool_size": len(rows),
        "categories": dict(categories),
        "general_forms": dict(general_forms),
        "paladin_forms": dict(paladin_forms),
        "paladin_bases": dict(paladin_bases.most_common()),
        "paladin_resistance_values": dict(paladin_resistance.most_common()),
        "socket_states": {
            f"{category}:{state}": count
            for (category, state), count in sockets.items()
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
