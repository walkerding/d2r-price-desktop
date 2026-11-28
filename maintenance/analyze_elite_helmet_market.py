# -*- coding: utf-8 -*-
"""Map DD373 helmet listings onto D2Core elite general-helmet bases."""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

import helmet_base_logic as base_logic  # noqa: E402

SOURCE_PATH = (
    DESKTOP_ROOT / "runtime" / "base-research" / "helmet-chest-market.json"
)
BASE_PATH = DESKTOP_ROOT / "data" / "helmet_elite_bases_v1.json"
OUTPUT_PATH = (
    DESKTOP_ROOT / "runtime" / "base-research"
    / "elite-helmet-market-triage.csv"
)

EXTRA_ALIASES = {
    "uhm": ("巨角头盔",),
    "urn": ("日冕之冠",),
    "usk": (
        "恶魔头骨",
        "恶魔头盖骨",
        "恶魔头盖面具",
        "恶魔头骨面具",
        "恶魔脸",
        "恶魔面具",
        "恶魔头",
    ),
    "uh9": ("骸骨面具",),
}
CLASS_HELMET = re.compile(
    r"野蛮人|德鲁伊|战斗命令|战斗号令|战斗怒吼|战吼|"
    r"(?<![A-Za-z])BO(?![A-Za-z])|[245]\s*波|波头|波底材|"
    r"娃娃头|飞机头|狂暴连击|尖牙盔|暴怒面具|鹿角头盔|"
    r"复仇者头盔|知识底材角盔",
    re.I,
)
NON_ELITE_OR_OTHER = re.compile(
    r"法师之铠|轻甲|中甲|重甲|"
    r"军帽|多头蛇颅|巨贝盔|巨贝头盔|武装盔|"
    r"^知识，|毁天灭地|"
    r"王冠|重盔|战帽|翼盔|三重冠|冠冕|死者面甲|死亡面具|"
    r"巨皇冠|塔盔\s*$",
)
SOCKET_NUMBER = r"[0-9一二三四五六七八九]"
ACTUAL_SOCKET = re.compile(
    rf"(?<!任务)(?:天然|已)?\s*({SOCKET_NUMBER})\s*孔"
)
TASK_SOCKET = re.compile(
    rf"任务(?:必|直接)?\s*({SOCKET_NUMBER})\s*孔|可(?:打|堵)孔"
)
ETHEREAL = re.compile(r"无形|非有形|ETH(?!\w)", re.I)
MATERIAL = re.compile(r"有形", re.I)
ENHANCED = re.compile(r"(?<!\d)(\d{1,3})\s*(?:ED|增强防御)", re.I)
FINAL_DEFENSE = re.compile(r"(\d{2,5})\s*(?:防|防御)")
RANDOM_STOCK = re.compile(r"随机发|优先发|自选|任选|随几发|先到先得")
BUNDLE = re.compile(r"送|赠|打包|买一送一|拍\s*1\s*发\s*[2-9]")
MIXED_HELMET_STOCK = re.compile(r"巨皇冠.*(?:恶魔头盖骨|恶魔头骨|恶魔面甲)")
EXCLUDED_HELMET_BASE = re.compile(r"军帽|多头蛇颅|巨贝盔|巨贝头盔|武装盔")
COMPLETED_RUNEWORD = re.compile(
    r"^(?:\+?\d+\s*)?(?:知识|毁天灭地)(?:[，,\s]|$)"
)


def numbers(pattern: re.Pattern[str], title: str) -> list[int]:
    found = []
    for match in pattern.finditer(title):
        value = match.group(1)
        if value.isdigit():
            found.append(int(value))
        else:
            found.append("一二三四五六七八九".index(value) + 1)
    return sorted(set(found))


def main() -> int:
    payload = json.loads(SOURCE_PATH.read_text(encoding="utf-8"))
    bases = json.loads(BASE_PATH.read_text(encoding="utf-8"))["items"]
    aliases = {
        item["code"]: tuple(dict.fromkeys((
            *item["aliases"],
            *EXTRA_ALIASES.get(item["code"], ()),
        )))
        for item in bases
    }
    by_code = {item["code"]: item for item in bases}

    rows = []
    for listing in payload["listings"]:
        if listing["slot"] != "头盔":
            continue
        title = listing["title"]
        if CLASS_HELMET.search(title):
            category = "职业专属/技能型头盔"
            matched = []
        elif COMPLETED_RUNEWORD.search(title):
            category = "已完成符文之语"
            matched = []
        elif MIXED_HELMET_STOCK.search(title):
            category = "多件或混合底材"
            matched = []
        else:
            matched = [
                code for code, names in aliases.items()
                if any(name.casefold() in title.casefold() for name in names)
            ]
            if matched and EXCLUDED_HELMET_BASE.search(title):
                category = "多件或混合底材"
                matched = []
            elif len(matched) == 1:
                category = "精华通用头盔"
            elif len(matched) > 1:
                category = "多个候选底材"
            elif NON_ELITE_OR_OTHER.search(title):
                category = "非精华或非目标底材"
            else:
                category = "底材未确认"
        code = matched[0] if len(matched) == 1 else ""
        base = by_code.get(code, {})
        task_title = TASK_SOCKET.sub(" ", title)
        enhanced = numbers(ENHANCED, title)
        valid_enhanced = [value for value in enhanced if 1 <= value <= 15]
        invalid_enhanced = [value for value in enhanced if value > 15]
        final_defense = numbers(FINAL_DEFENSE, title)
        defense_from_ed_tangible = []
        defense_from_ed_ethereal = []
        if base:
            defense_from_ed_tangible = [
                base_logic.defense_from_ed(
                    base,
                    value,
                    ethereal=False,
                )
                for value in valid_enhanced
            ]
            defense_from_ed_ethereal = [
                base_logic.defense_from_ed(
                    base,
                    value,
                    ethereal=True,
                )
                for value in valid_enhanced
            ]
        if len(final_defense) == 1:
            defense_source = "挂单明确防御"
        elif len(final_defense) > 1:
            defense_source = "多件/多个防御"
        elif defense_from_ed_tangible or defense_from_ed_ethereal:
            defense_source = "由ED推导"
        elif invalid_enhanced:
            defense_source = "疑似最终防御写成ED"
        else:
            defense_source = "无防御信息"
        rows.append({
            "title": title,
            "category": category,
            "base_name": base.get("name", ""),
            "base_name_en": base.get("name_en", ""),
            "base_code": code,
            "candidate_bases": "/".join(
                by_code[item]["name"] for item in matched
            ),
            "form": (
                "无形" if ETHEREAL.search(title)
                else "有形" if MATERIAL.search(title)
                else "未写"
            ),
            "required_strength": base.get("required_strength", ""),
            "required_strength_ethereal": (
                base.get("required_strength_ethereal", "")
            ),
            "actual_sockets": "/".join(
                map(str, numbers(ACTUAL_SOCKET, task_title))
            ),
            "task_socket_mentioned": int(bool(TASK_SOCKET.search(title))),
            "task_sockets": "/".join(map(str, numbers(TASK_SOCKET, title))),
            "enhanced_values": "/".join(map(str, valid_enhanced)),
            "suspected_final_defense_from_ed": "/".join(
                map(str, invalid_enhanced)
            ),
            "final_defense": "/".join(map(str, final_defense)),
            "defense_from_ed_tangible": "/".join(
                map(str, defense_from_ed_tangible)
            ),
            "defense_from_ed_ethereal": "/".join(
                map(str, defense_from_ed_ethereal)
            ),
            "defense_source": defense_source,
            "random_stock": int(bool(RANDOM_STOCK.search(title))),
            "bundle": int(bool(BUNDLE.search(title))),
            "price": listing["price"],
            "shop_number": listing["shop_number"],
            "url": listing["url"],
        })

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    clean = [
        row for row in rows
        if row["category"] == "精华通用头盔"
    ]
    print(f"helmet_listings={len(rows)}")
    print("categories=" + json.dumps(
        dict(Counter(row["category"] for row in rows)),
        ensure_ascii=False,
    ))
    print("bases=" + json.dumps(
        dict(Counter(row["base_name"] for row in clean)),
        ensure_ascii=False,
    ))
    print("forms=" + json.dumps(
        dict(Counter(row["form"] for row in clean)),
        ensure_ascii=False,
    ))
    print("with_final_defense=" + str(sum(
        bool(row["final_defense"]) for row in clean
    )))
    print("with_enhanced=" + str(sum(
        bool(row["enhanced_values"]) for row in clean
    )))
    print("defense_sources=" + json.dumps(
        dict(Counter(row["defense_source"] for row in clean)),
        ensure_ascii=False,
    ))
    print("with_actual_sockets=" + str(sum(
        bool(row["actual_sockets"]) for row in clean
    )))
    print("with_task_sockets=" + str(sum(
        bool(row["task_socket_mentioned"]) for row in clean
    )))
    print(f"output={OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
