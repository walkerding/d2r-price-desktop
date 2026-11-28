# -*- coding: utf-8 -*-
"""Apply the documented D2R 3.4 changes to the 18 affected unique items."""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

DATABASE = Path(r"E:\DSH\d2r-price\data\dictionaries\final_items_v3.json")
BACKUP_DIR = DATABASE.parent / "backups"


def variable(text: str, low: int, high: int, writings=()) -> dict:
    return {
        "t": text,
        "v": [low, high],
        "来源": "3.4 补丁说明",
        "写法": list(writings),
        "数字匹配": True,
    }


def fixed(text: str) -> dict:
    return {"text": text, "来源": "3.4 补丁说明"}


def replace_fixed(item: dict, old: str, new: str) -> None:
    for index, entry in enumerate(item["affixes"]):
        if entry.get("text") == old:
            item["affixes"][index] = fixed(new)
            return
    raise RuntimeError(f"{item['slug']}: fixed text not found: {old}")


def replace_fixed_with_variable(
    item: dict,
    old: str,
    text: str,
    low: int,
    high: int,
    writings=(),
) -> None:
    for index, entry in enumerate(item["affixes"]):
        if entry.get("text") == old:
            item["affixes"][index] = variable(text, low, high, writings)
            return
    raise RuntimeError(f"{item['slug']}: fixed text not found: {old}")


def replace_variable(
    item: dict,
    text: str,
    low: int,
    high: int,
    writings=(),
) -> None:
    for index, entry in enumerate(item["affixes"]):
        if entry.get("t") == text:
            item["affixes"][index] = variable(text, low, high, writings)
            return
    raise RuntimeError(f"{item['slug']}: variable not found: {text}")


def append(item: dict, entry: dict) -> None:
    marker = entry.get("text") or entry.get("t")
    if marker and not any(
        (row.get("text") or row.get("t")) == marker
        for row in item["affixes"]
    ):
        item["affixes"].append(entry)


def main() -> int:
    payload = json.loads(DATABASE.read_text(encoding="utf-8"))
    items = {item["slug"]: item for item in payload["items"]}
    affected = {
        "dimoaks-hew", "serpent-lord", "griswolds-edge",
        "the-salamander", "the-tannr-gorerod", "the-grim-reaper",
        "silks-of-the-victor", "the-impaler", "coldkill",
        "the-atlantean", "lava-gout", "earthshaker",
        "grims-burning-dead", "swordguard", "demonhorns-edge",
        "veil-of-steel", "ethereal-edge", "executioners-justice",
    }
    missing = sorted(affected - items.keys())
    if missing:
        raise RuntimeError(f"missing unique items: {missing}")

    hew = items["dimoaks-hew"]
    replace_fixed_with_variable(
        hew, "+100% 强化伤害", "{v1}%强化伤害",
        100, 150, ("ED", "强化伤害"),
    )
    replace_fixed(hew, "+15 敏捷", "+20 力量")

    serpent = items["serpent-lord"]
    append(serpent, fixed("+15% 提高攻击速度"))
    append(serpent, fixed("+5 最小伤害"))

    griswolds = items["griswolds-edge"]
    replace_fixed(
        griswolds,
        "击退",
        "4% 几率在击中时施放1级伤害加深",
    )
    append(griswolds, fixed("减速目标25%"))

    salamander = items["the-salamander"]
    replace_fixed(salamander, "+2 火焰技能", "+3 火焰技能")
    replace_fixed(salamander, "+2 至火球术(仅限巫师)", "+4 至火球术(仅限巫师)")
    append(salamander, fixed("10% 更快速施法"))

    tannr = items["the-tannr-gorerod"]
    append(
        tannr,
        variable("{v1}%击中时偷取生命", 5, 9, ("LL", "吸血")),
    )

    reaper = items["the-grim-reaper"]
    replace_fixed_with_variable(
        reaper, "+20% 强化伤害", "{v1}%强化伤害",
        80, 120, ("ED", "强化伤害"),
    )
    replace_fixed_with_variable(
        reaper, "5% 击中时偷取法力", "{v1}%击中时偷取法力",
        5, 9, ("LM", "吸蓝"),
    )

    silks = items["silks-of-the-victor"]
    append(silks, fixed("+20% 更快速跑步/步行"))
    append(silks, fixed("+30% 提高攻击速度"))
    append(
        silks,
        variable("{v1}%强化伤害", 50, 100, ("ED", "强化伤害")),
    )
    append(
        silks,
        fixed("+15% 额外几率获得魔法物品"),
    )

    impaler = items["the-impaler"]
    append(impaler, fixed("每4秒恢复1点耐久度"))

    coldkill = items["coldkill"]
    replace_fixed(coldkill, "+40 冰霜伤害", "+80-100 冰霜伤害")

    atlantean = items["the-atlantean"]
    append(
        atlantean,
        variable("{v1}至热忱 (仅限圣骑士)", 2, 5, ("热忱", "Zeal")),
    )
    append(
        atlantean,
        variable("{v1}命中值", 100, 125, ("AR", "命中")),
    )
    append(atlantean, fixed("需求减少20%"))

    lava = items["lava-gout"]
    replace_fixed(
        lava,
        "2% 几率在击中时施放10级附魔火焰",
        "5% 几率在击中时施放10级附魔火焰",
    )
    replace_fixed(lava, "冻结时间减半", "无法被冰冻")

    earthshaker = items["earthshaker"]
    append(
        earthshaker,
        variable("{v1}至焰爪 (仅限德鲁伊)", 3, 5, ("焰爪", "火爪")),
    )

    burning_dead = items["grims-burning-dead"]
    replace_fixed(
        burning_dead,
        "+3 死灵法师技能等级",
        "+4 死灵法师技能等级",
    )
    append(burning_dead, fixed("15% 复生为：燃烧死灵弓手"))
    append(
        burning_dead,
        variable("{v1}至火焰石魔 (仅限死灵法师)", 3, 5, ("火魔", "火焰石魔")),
    )

    swordguard = items["swordguard"]
    replace_fixed(
        swordguard,
        "+495 防御 (基于角色等级)",
        "+7-779 防御 (基于角色等级)",
    )
    append(
        swordguard,
        variable("{v1}生命回复", 10, 15, ("生命回复", "回血", "REP")),
    )
    append(
        swordguard,
        variable("攻击者受到{v1}点伤害", 15, 25, ("反伤", "攻击者")),
    )

    demonhorn = items["demonhorns-edge"]
    replace_fixed(demonhorn, "+10% 提高攻击速度", "+20% 提高攻击速度")
    append(demonhorn, fixed("+1 野蛮人技能等级"))

    veil = items["veil-of-steel"]
    append(veil, fixed("+2 所有技能"))
    append(
        veil,
        variable("{v1}%受到的物理伤害降低", 15, 25, ("DR", "物免")),
    )
    append(
        veil,
        variable("魔法抗性{v1}%", 20, 40, ("魔抗", "MR")),
    )

    ethereal = items["ethereal-edge"]
    replace_fixed(ethereal, "+25% 提高攻击速度", "+40% 提高攻击速度")
    append(
        ethereal,
        variable("{v1}最大伤害 (基于角色等级)", 2, 198, ("MAX", "最大伤害")),
    )

    justice = items["executioners-justice"]
    replace_fixed(
        justice,
        "50% 几率在消灭一名敌人时施放6级衰老",
        "25% 几率在消灭一名敌人时施放13级伤害加深",
    )
    replace_fixed(justice, "+30% 提高攻击速度", "+40% 提高攻击速度")
    append(justice, fixed("+15 每次消灭恢复的生命"))
    append(justice, fixed("+5 每次消灭恢复的法力"))

    for slug in affected:
        items[slug]["patch_revision"] = "3.4"

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = BACKUP_DIR / f"final_items_v3.before-patch34-uniques-{stamp}.json"
    shutil.copy2(DATABASE, backup)
    temporary = DATABASE.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(DATABASE)
    print(f"updated={len(affected)}")
    print(",".join(sorted(affected)))
    print(f"backup={backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
