# -*- coding: utf-8 -*-
"""Triage current-season generic-helmet and chest-armor listings."""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
SOURCE_PATH = (
    DESKTOP_ROOT / "runtime" / "base-research" / "helmet-chest-market.json"
)
OUTPUT_PATH = (
    DESKTOP_ROOT / "runtime" / "base-research" / "helmet-chest-triage.csv"
)

SOCKET_NUMBER = r"[0-9一二三四五六七八九]"
TASK_SOCKET = re.compile(
    rf"任务(?:必|直接)?\s*({SOCKET_NUMBER})\s*孔|可(?:打|堵)孔"
)
ACTUAL_SOCKET = re.compile(
    rf"(?<!任务)(?:天然|已)?\s*({SOCKET_NUMBER})\s*孔"
)
ETHEREAL = re.compile(r"无形|非有形|ETH(?!\w)", re.I)
ENHANCED = re.compile(r"(?<!\d)(\d{1,3})\s*(?:ED|增强防御)", re.I)
FINAL_DEFENSE = re.compile(r"(\d{2,5})\s*(?:防|防御)")
RUNEWORD_CONTEXT = re.compile(
    r"底材|材料|天底|知识|摇曳|女巫团|治愈|解药|梦境|"
    r"谜团|刚毅|强制|背信|财富|和平|权威|催促|荣耀之链"
)
RANDOM_STOCK = re.compile(r"随机发|优先发|自选|任选|随几发|先到先得")
BUNDLE = re.compile(r"送|赠|打包|买一送一|拍\s*1\s*发\s*[2-9]")

CLASS_HELMET = re.compile(
    r"野蛮人|德鲁伊|战斗命令|战斗号令|战斗怒吼|战吼|"
    r"(?<![A-Za-z])BO(?![A-Za-z])|[245]\s*波|波头|波底材|"
    r"娃娃头|飞机头|狂暴连击|尖牙盔|暴怒面具|鹿角头盔|"
    r"复仇者头盔|知识底材角盔",
    re.I,
)
NON_HELMET_OR_FINISHED = re.compile(
    r"法师之铠|3孔甲\s|轻甲\s+大半身甲|"
    r"^知识，|毁天灭地"
)

CHEST_BASES = (
    ("执政官铠甲", re.compile(r"执政官|统御者|统治者板甲|统治者铠甲")),
    ("灰幕寿衣", re.compile(r"灰幕|灰暮")),
    ("法师铠甲", re.compile(r"法师铠甲|法师铠")),
    ("炎魔皮板甲", re.compile(r"炎魔皮")),
    ("圣甲虫壳皮甲", re.compile(r"圣甲虫")),
    ("甲壳铠鳞甲", re.compile(r"甲壳铠鳞甲")),
    ("绵羊毛皮甲", re.compile(r"绵羊毛皮甲|羊绒")),
    ("地狱锻甲", re.compile(r"地狱锻甲|地狱铸甲")),
    ("阴影铠甲", re.compile(r"阴影铠甲")),
    ("钻石锁子甲", re.compile(r"钻石锁子甲|钻石锁甲")),
    ("龙皮甲", re.compile(r"龙皮甲")),
    ("骸骨链甲", re.compile(r"骸骨链甲")),
    ("漆甲", re.compile(r"漆甲")),
    ("骨织甲", re.compile(r"骨织甲")),
    ("海怪之壳", re.compile(r"海怪之壳")),
    ("缀鳞战甲", re.compile(r"缀鳞战甲")),
    ("华丽战甲", re.compile(r"华丽战甲")),
    ("巨型鳞铠胸甲", re.compile(r"巨型鳞铠")),
    ("混沌护甲", re.compile(r"混沌护甲")),
    ("哥特甲", re.compile(r"哥特甲")),
)

HELMET_BASES = (
    ("日冕之冠", re.compile(r"日冕之冠")),
    ("三重冠", re.compile(r"三重冠")),
    ("冠冕", re.compile(r"冠冕")),
    ("权冠", re.compile(r"权冠")),
    ("巨大皇冠", re.compile(r"巨大皇冠|巨皇冠")),
    ("王冠", re.compile(r"王冠|(?<!巨大)(?<!巨)皇冠")),
    ("重盔", re.compile(r"重盔")),
    ("战帽", re.compile(r"战帽")),
    ("螺旋头盔", re.compile(r"螺旋头盔")),
    ("巨角头盔", re.compile(r"巨角头盔")),
    ("巨贝头盔", re.compile(r"巨贝头盔")),
    ("恶魔面甲", re.compile(
        r"恶魔面甲|恶魔脸|恶魔面具|恶魔头盖骨|恶魔头骨|恶魔头"
    )),
    ("白骨面甲", re.compile(r"白骨面甲|骸骨面具|骸骨面罩")),
    ("死者面甲", re.compile(r"死亡面具|死者面甲")),
    ("翼盔", re.compile(r"翼盔")),
    ("塔盔", re.compile(r"塔盔")),
    ("巨型头盔", re.compile(r"巨型头盔")),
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


def actual_sockets(title: str) -> list[int]:
    return numbers(ACTUAL_SOCKET, TASK_SOCKET.sub(" ", title))


def classify_base(slot: str, title: str) -> str:
    definitions = CHEST_BASES if slot == "衣服" else HELMET_BASES
    matches = [
        name
        for name, pattern in definitions
        if pattern.search(title)
    ]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        return "多个候选：" + "/".join(matches)
    return "未确认"


def main() -> int:
    payload = json.loads(SOURCE_PATH.read_text(encoding="utf-8"))
    rows = []
    for row in payload["listings"]:
        slot = row["slot"]
        title = row["title"]
        category = "普通头盔" if slot == "头盔" else "胸甲"
        if slot == "头盔" and CLASS_HELMET.search(title):
            category = "职业专属/技能型头盔"
        elif slot == "头盔" and NON_HELMET_OR_FINISHED.search(title):
            category = "非头盔或完成品"
        elif slot == "衣服" and NON_HELMET_OR_FINISHED.search(title):
            category = "非目标底材"
        enhanced = numbers(ENHANCED, title)
        task = numbers(TASK_SOCKET, title)
        rows.append({
            "slot": "头盔" if slot == "头盔" else "胸甲",
            "title": title,
            "category": category,
            "base_guess": classify_base(slot, title),
            "actual_sockets": "/".join(map(str, actual_sockets(title))),
            "task_socket_mentioned": int(bool(TASK_SOCKET.search(title))),
            "task_sockets": "/".join(map(str, task)),
            "ethereal": int(bool(ETHEREAL.search(title))),
            "enhanced_values": "/".join(map(str, enhanced)),
            "enhanced_over_15": "/".join(
                map(str, [value for value in enhanced if value > 15])
            ),
            "final_defense": "/".join(map(str, numbers(FINAL_DEFENSE, title))),
            "runeword_context": int(bool(RUNEWORD_CONTEXT.search(title))),
            "random_stock": int(bool(RANDOM_STOCK.search(title))),
            "bundle": int(bool(BUNDLE.search(title))),
        })

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    print(f"rows={len(rows)}")
    print("categories")
    print(json.dumps(dict(Counter(row["category"] for row in rows)), ensure_ascii=False))
    print("bases")
    print(json.dumps(
        dict(Counter(
            row["base_guess"]
            for row in rows
            if row["category"] in {"普通头盔", "胸甲"}
        ).most_common()),
        ensure_ascii=False,
    ))
    print(f"output={OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
