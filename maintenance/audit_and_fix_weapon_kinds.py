# -*- coding: utf-8 -*-
"""Audit every unique weapon against the D2core 3.4.0 weapon table.

The database stores DD373-facing categories. D2core exposes the authoritative
base item type, so this map is keyed by the localized base name and never by an
item name or a substring such as "Axe" in "Lochaber Axe".
"""
from __future__ import annotations

import json
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path

DATABASE = Path(r"E:\DSH\d2r-price\data\dictionaries\final_items_v3.json")
BACKUP_DIR = DATABASE.parent / "backups"

WEAPON_KINDS = {
    "斧", "剑", "钉头锤", "弓", "十字弓", "匕首", "长柄武器",
    "标枪", "权杖", "法杖", "爪子", "手杖", "长矛", "投掷武器", "法球",
}

# Generated from D2core 3.4.0 weapons.json and strings_zhCN.json.
# Duplicate bases are collapsed because they share the same D2 item type.
WEAPON_KIND_BY_BASE = {
    "三叉戟": "长矛",
    "九头蛇弓": "弓",
    "五指短剑": "匕首",
    "亥伯龙矛": "长矛",
    "仪式弓": "弓",
    "仪式标枪": "标枪",
    "仪式长枪": "长矛",
    "传奇重锤": "钉头锤",
    "传说剑": "剑",
    "传说匕刺": "匕首",
    "使者杖": "权杖",
    "军刀": "剑",
    "军斧": "斧",
    "军镐": "斧",
    "冠军剑": "剑",
    "冠军斧": "斧",
    "凸缘钉锤": "钉头锤",
    "出土魔杖": "手杖",
    "刀锋弓": "弓",
    "刃弓": "弓",
    "剁肉斧": "斧",
    "匕首": "匕首",
    "十字军弓": "弓",
    "叉戟枪": "长矛",
    "双刃斧": "斧",
    "双刃矛戟": "长柄武器",
    "双头斧": "斧",
    "双手剑": "剑",
    "双手大剑": "剑",
    "双手重剑": "剑",
    "双股叉": "标枪",
    "双臂弓": "弓",
    "双锋斧": "斧",
    "古代剑": "剑",
    "古代斧": "斧",
    "叶根刀": "剑",
    "哥特剑": "剑",
    "哥特弓": "弓",
    "哥特斧": "斧",
    "哥特杖": "法杖",
    "土著战斧": "斧",
    "圣水礼杖": "权杖",
    "塔巴战斧": "斧",
    "塔瓦弯刀": "剑",
    "复合弓": "弓",
    "多节杖": "法杖",
    "大型刃爪": "爪子",
    "大型攻城弓": "弓",
    "大斧": "斧",
    "大权杖": "权杖",
    "大棒": "钉头锤",
    "大砍刀": "长柄武器",
    "大锤": "钉头锤",
    "女族长弓": "弓",
    "女族长标枪": "标枪",
    "女族长矛": "长矛",
    "宽刃斧": "斧",
    "小剑": "匕首",
    "小型攻城弓": "弓",
    "小斧": "斧",
    "尖刺棒": "钉头锤",
    "尖头锤": "钉头锤",
    "尖枪": "长矛",
    "巧工弩": "十字弓",
    "巨剑": "剑",
    "巨型砍斧": "长柄武器",
    "巨弩": "十字弓",
    "巨斧": "斧",
    "巨神刃": "剑",
    "巨神弩": "十字弓",
    "巨镰": "长柄武器",
    "幽灵梭戟": "标枪",
    "弩": "十字弓",
    "弩炮": "十字弓",
    "弯刀": "剑",
    "弯刃剑": "剑",
    "强威权杖": "权杖",
    "怪异法珠": "法球",
    "恐怖镰刀": "长柄武器",
    "恐怖魔杖": "手杖",
    "恶魔弩": "十字弓",
    "恶魔流星": "钉头锤",
    "戒律棒": "钉头锤",
    "战争剑": "剑",
    "战争尖斧": "斧",
    "战争权杖": "权杖",
    "战争镰刀": "长柄武器",
    "战争长枪": "长矛",
    "战叉": "长矛",
    "战斗剑": "剑",
    "战斗斧": "斧",
    "战斗杖": "法杖",
    "战斗缠刃拳套": "爪子",
    "战斗锤": "钉头锤",
    "战斗镖": "投掷武器",
    "战斗镰刀": "长柄武器",
    "战斧": "斧",
    "战杖": "法杖",
    "战棒": "钉头锤",
    "战矛": "长矛",
    "战锤": "钉头锤",
    "手半剑": "剑",
    "手斧": "斧",
    "捕人叉": "长矛",
    "接骨木杖": "法杖",
    "攻城弩": "十字弓",
    "斧": "斧",
    "斧戟": "长柄武器",
    "斧枪": "长柄武器",
    "斩首斧": "斧",
    "暴君棒": "钉头锤",
    "木棒": "钉头锤",
    "权杖": "权杖",
    "杖棍": "法杖",
    "次元之刃": "剑",
    "次元碎片": "法球",
    "沙漠弯刀": "剑",
    "法兰飞斧": "投掷武器",
    "波刃剑": "匕首",
    "流星锤": "钉头锤",
    "漩涡水晶": "法球",
    "炎魔剑": "剑",
    "炎魔矛": "标枪",
    "烧制魔杖": "手杖",
    "焰刃剑": "剑",
    "牙刃刀": "匕首",
    "狂战斧": "斧",
    "狂野钩爪": "爪子",
    "狼牙棒": "钉头锤",
    "猎弓": "弓",
    "獠牙剑": "剑",
    "白骨魔杖": "手杖",
    "相位之刃": "剑",
    "矛": "长矛",
    "短刃": "匕首",
    "短剑": "剑",
    "短弓": "弓",
    "短弯刀": "剑",
    "短战争弓": "弓",
    "短战弓": "弓",
    "短杖": "法杖",
    "石化魔杖": "手杖",
    "砍斧": "长柄武器",
    "神圣权杖": "权杖",
    "秘文剑": "剑",
    "秘文斧": "长柄武器",
    "秘银刺": "匕首",
    "符文剑": "剑",
    "符文弓": "弓",
    "符文权杖": "权杖",
    "符文杖": "法杖",
    "精致剑": "剑",
    "紫杉魔杖": "手杖",
    "统治者之杖": "法杖",
    "罗佳伯长斧": "长柄武器",
    "羽剑杖": "长矛",
    "翼刀": "投掷武器",
    "翼斧": "投掷武器",
    "腕剑": "爪子",
    "荣耀之斧": "斧",
    "蛇妖斧": "斧",
    "行刑剑": "剑",
    "袖匕": "匕首",
    "西铁大剑": "剑",
    "角斗短剑": "剑",
    "轻弩": "十字弓",
    "达契亚镰剑": "剑",
    "连击弩": "十字弓",
    "连枷": "钉头锤",
    "邪妖魔杖": "手杖",
    "重剑": "剑",
    "重弩": "十字弓",
    "重斧": "斧",
    "重锤": "钉头锤",
    "钉锤": "钉头锤",
    "钩斧": "斧",
    "钩镰枪": "长柄武器",
    "铁头棒": "法杖",
    "链子锤": "钉头锤",
    "锐匕": "匕首",
    "锯齿星锤": "钉头锤",
    "镀银斧": "斧",
    "镋钯": "长矛",
    "长剑": "剑",
    "长匕首": "匕首",
    "长弓": "弓",
    "长战争弓": "弓",
    "长战弓": "弓",
    "长杖": "法杖",
    "长枪": "长矛",
    "长柄斧": "长柄武器",
    "阔剑": "剑",
    "防护弓": "弓",
    "陪葬魔杖": "手杖",
    "随葬魔杖": "手杖",
    "雪松弓": "弓",
    "雪松杖": "法杖",
    "雷锤": "钉头锤",
    "鞭锤": "钉头锤",
    "飞斧": "投掷武器",
    "食肉魔斧": "长柄武器",
    "食肉魔锤": "钉头锤",
    "骑枪": "长矛",
    "骨刀": "匕首",
    "魔杖": "手杖",
    "鸦喙锤戟": "长柄武器",
    "鸦嘴锄": "斧",
}

GRIMOIRE_SLUG = "measured-wrath"
GRIMOIRE_BASE = "焦黑文本"
GRIMOIRE_SLOT = "副手（术士专用）"


def validate_weapon_payload(items: list[dict]) -> None:
    weapons = [item for item in items if item.get("slot") == "武器"]
    if len(weapons) != 212:
        raise RuntimeError(f"expected 212 weapons, found {len(weapons)}")

    missing = [item["slug"] for item in weapons if not item.get("weapon_kind")]
    if missing:
        raise RuntimeError(f"weapons without kind: {', '.join(missing)}")

    invalid = [
        (item["slug"], item.get("weapon_kind"))
        for item in weapons
        if item.get("weapon_kind") not in WEAPON_KINDS
    ]
    if invalid:
        raise RuntimeError(f"invalid weapon kinds: {invalid}")

    grim = next(item for item in items if item.get("slug") == GRIMOIRE_SLUG)
    if grim.get("slot") != GRIMOIRE_SLOT or grim.get("weapon_kind"):
        raise RuntimeError(
            f"unexpected grimoire classification: "
            f"slot={grim.get('slot')} kind={grim.get('weapon_kind')}"
        )


def main() -> int:
    payload = json.loads(DATABASE.read_text(encoding="utf-8"))
    items = payload["items"]
    by_slug = {item["slug"]: item for item in items}

    grim = by_slug.get(GRIMOIRE_SLUG)
    if not grim or (grim.get("base") or {}).get("cn") != GRIMOIRE_BASE:
        raise RuntimeError("Measured Wrath / 焦黑文本 record is missing")

    kind_changes = []
    unknown_bases = []
    for item in items:
        if item is grim:
            continue
        if item.get("slot") != "武器" and not item.get("weapon_kind"):
            continue
        base_cn = (item.get("base") or {}).get("cn", "")
        expected_kind = WEAPON_KIND_BY_BASE.get(base_cn)
        if expected_kind is None:
            unknown_bases.append((item["slug"], base_cn))
            continue
        if item.get("slot") != "武器":
            raise RuntimeError(
                f"unexpected non-weapon record with weapon kind: {item['slug']}"
            )
        if item.get("weapon_kind") != expected_kind:
            kind_changes.append(
                (
                    item["slug"],
                    item.get("names", {}).get("cn", ""),
                    base_cn,
                    item.get("weapon_kind"),
                    expected_kind,
                )
            )

    if unknown_bases:
        raise RuntimeError(f"unmapped weapon bases: {unknown_bases}")

    move_grimoire = (
        grim.get("slot") != GRIMOIRE_SLOT or bool(grim.get("weapon_kind"))
    )
    if not kind_changes and not move_grimoire:
        validate_weapon_payload(items)
        print("no changes: weapon classification already current")
        print("weapons=212")
        return 0

    if len(kind_changes) != 27:
        raise RuntimeError(
            f"expected 27 kind corrections before migration, "
            f"found {len(kind_changes)}"
        )

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = BACKUP_DIR / f"final_items_v3.before-weapon-audit-{stamp}.json"
    shutil.copy2(DATABASE, backup)

    for slug, _, _, _, expected_kind in kind_changes:
        by_slug[slug]["weapon_kind"] = expected_kind

    grim["slot"] = GRIMOIRE_SLOT
    grim.pop("weapon_kind", None)

    validate_weapon_payload(items)
    temporary = DATABASE.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(DATABASE)

    counts = Counter(item["weapon_kind"] for item in items if item["slot"] == "武器")
    print(f"corrected={len(kind_changes)}")
    for slug, name, base_cn, old_kind, new_kind in kind_changes:
        print(f"{slug} | {name} | {base_cn} | {old_kind} -> {new_kind}")
    print(
        f"moved={GRIMOIRE_SLUG} | {GRIMOIRE_BASE}"
        f" | 武器 -> {GRIMOIRE_SLOT}"
    )
    print(f"backup={backup}")
    print("weapons=212")
    for kind in sorted(WEAPON_KINDS):
        print(f"{kind}={counts[kind]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
