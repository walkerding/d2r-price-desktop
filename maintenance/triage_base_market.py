# -*- coding: utf-8 -*-
"""Turn collected white-base listings into a field-level research table."""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
RESEARCH_DIR = DESKTOP_ROOT / "runtime" / "base-research"
TARGETS_PATH = RESEARCH_DIR / "base-market-targets.json"
OUTPUT_PATH = RESEARCH_DIR / "base-market-triage.csv"

SOCKET_NUMBER = r"[0-9一二三四五六七八九]"
ACTUAL_SOCKET = re.compile(
    rf"(?<!任务)(?:天然|已)?\s*({SOCKET_NUMBER})\s*孔"
)
TASK_SOCKET = re.compile(
    rf"任务(?:必|直接)?\s*({SOCKET_NUMBER})\s*孔|"
    rf"可(?:打|堵)孔"
)
ETHEREAL = re.compile(r"无形|非有形|ETH(?!\w)", re.I)
ENHANCED = re.compile(r"(?<!\d)(\d{1,3})\s*(?:ED|增伤)", re.I)
FINAL_DEFENSE = re.compile(r"(\d{2,5})\s*(?:防|防御)")
RUNEWORD_CONTEXT = re.compile(
    r"底材|材料|无限|谜团|刚毅|精神|催促|战争召唤|"
    r"橡树之心|眼光|新月|悔恨|遵从|顺从|流亡|凤凰"
)
RANDOM_STOCK = re.compile(r"随机发|优先发|自选|随便挑|拍\s*1\s*发\s*[2-9]")
BUNDLE = re.compile(r"送|赠|打包|全套|一套")


def numbers(pattern: re.Pattern[str], title: str) -> list[int]:
    result = []
    for match in pattern.finditer(title):
        value = match.group(1)
        if value is None:
            continue
        if value.isdigit():
            result.append(int(value))
        else:
            result.append("一二三四五六七八九".index(value) + 1)
    return sorted(set(result))


def target_rows(payload: dict) -> list[tuple[str, dict]]:
    rows = []
    for target in payload["targets"]:
        prefix = f"{target}第"
        for row in payload["listings"]:
            if any(source.startswith(prefix) for source in row["source"]):
                rows.append((target, row))
    return rows


def actual_sockets(title: str) -> list[int]:
    # Remove task-socket phrases first. In ``任务直接3孔`` the number is not
    # immediately adjacent to the word ``任务``.
    without_task = TASK_SOCKET.sub(" ", title)
    return numbers(ACTUAL_SOCKET, without_task)


def main() -> int:
    payload = json.loads(TARGETS_PATH.read_text(encoding="utf-8"))
    rows = target_rows(payload)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "target",
            "title",
            "price",
            "shop_number",
            "actual_sockets",
            "task_socket_mentioned",
            "task_sockets",
            "ethereal",
            "enhanced_values",
            "enhanced_over_15",
            "final_defense",
            "runeword_context",
            "random_stock",
            "bundle",
        ])
        for target, row in rows:
            title = row["title"]
            enhanced = numbers(ENHANCED, title)
            task = numbers(TASK_SOCKET, title)
            task_mentioned = bool(TASK_SOCKET.search(title))
            writer.writerow([
                target,
                title,
                row["price"],
                row["shop_number"],
                "/".join(map(str, actual_sockets(title))),
                int(task_mentioned),
                "/".join(map(str, task)),
                int(bool(ETHEREAL.search(title))),
                "/".join(map(str, enhanced)),
                "/".join(map(str, [value for value in enhanced if value > 15])),
                "/".join(map(str, numbers(FINAL_DEFENSE, title))),
                int(bool(RUNEWORD_CONTEXT.search(title))),
                int(bool(RANDOM_STOCK.search(title))),
                int(bool(BUNDLE.search(title))),
            ])
    print(f"rows={len(rows)}")
    print(f"output={OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
