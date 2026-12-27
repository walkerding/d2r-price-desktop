"""Slot-aware OCR matching for blue, yellow, and crafted item affixes."""
from __future__ import annotations
import market_skill_aliases as market

import affix_rules as rules

import json
import re
import charm_poison
import crafted_rules
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
DATA_ROOT = ROOT / "data"

SPACE_AND_PUNCT = re.compile(
    r"[\s·・,，。:：;；()（）\[\]【】<>《》'\"`/★☆]+"
)
NUMBERS = re.compile(
    r"(?<!\d)([-+]?\d{1,5})"
    r"(?:\s*[-~～—–]\s*(\d{1,5}))?"
)
CHINESE_NUMBER = re.compile(r"([0-3一二三])\s*(?:级)?")
METADATA_LINE = re.compile(
    r"(?:需要\s*(?:等级|力量|敏捷|精力|体力)|"
    r"(?:物品|角色)?等级\s*[:：]|"
    r"耐久度?|已打孔|未打孔|无形|有形)",
    re.I,
)
CLASS_RESTRICTION_ONLY_LINE = re.compile(
    r"^\s*(?:[（(]\s*)?(?:仅限|限|专用|专属)",
    re.I,
)
BASE_FIELD_LINE = re.compile(
    r"^\s*(?:防御|护甲|单手伤害|双手伤害|投掷伤害|伤害)\s*[:：]",
    re.I,
)
INVALID_UI_LINE = re.compile(
    r"(?:Shift|Ctrl|Alt|左键|物品栏|进行对比|即可装备|移动到|DD373|"
    r"第\s*\d+\s*页|储藏箱|堆叠仓库|共享仓库)",
    re.I,
)
MATCH_SUPPRESSIONS = {
    "life": {"life_steal", "damage_to_mana"},
    "mana": {"mana_steal", "damage_to_mana"},
}
GENERIC_TYPE_LINES = frozenset({
    "标枪", "长矛", "弓", "十字弓", "斧", "剑", "匕首", "爪子",
    "法杖", "权杖", "手杖", "法球", "盾牌", "死灵法师首级",
    "死灵首级", "首级", "术士法书", "宝典", "头盔", "胸甲",
    "衣服", "手套", "腰带", "鞋子", "靴子", "戒指", "项链",
    "珠宝",
})

SLOT_LABELS = {
    "ring": "戒指",
    "amulet": "项链",
    "gloves": "手套",
    "belt": "腰带",
    "boots": "鞋子",
    "helmet": "头盔",
    "body": "胸甲",
    "offhand": "副手",
    "weapon": "武器",
    "jewel": "珠宝",
    "grand_charm": "超大护身符",
    "small_charm": "小型护身符",
}

ARMOR_SLOTS = {
    "ring": "ring",
    "amul": "amulet",
    "glov": "gloves",
    "belt": "belt",
    "boot": "boots",
    "helm": "helmet",
    "circ": "helmet",
    "pelt": "helmet",
    "phlm": "helmet",
    "tors": "body",
    "body": "body",
    "shie": "offhand",
    "ashd": "offhand",
    "head": "offhand",
    "grim": "offhand",
    "book": "offhand",
    "jewl": "jewel",
    "cjwl": "jewel",
}

WEAPON_SUBTYPES = {
    "orb": "法球",
    "h2h": "爪子",
    "h2h2": "爪子",
    "bow": "弓",
    "abow": "弓",
    "jave": "标枪",
    "ajav": "标枪",
    "spea": "长矛",
    "aspe": "长矛",
    "knif": "匕首",
    "tkni": "匕首",
    "wand": "手杖",
    "staf": "法杖",
    "scep": "权杖",
    "axe": "斧",
    "taxe": "斧",
    "swor": "剑",
    "mace": "钉头锤",
    "hamm": "钉头锤",
    "club": "钉头锤",
    "pole": "长柄武器",
    "xbow": "十字弓",
}

QUALITY_LABELS = {
    "蓝装": "蓝色魔法装备",
    "黄装": "亮金装备",
    "手工装": "橙色手工装备",
    "蓝色护身符": "蓝色护身符",
    "黄色护身符": "黄色护身符",
    "手工护身符": "橙色手工护身符",
}
QUALITY_CLASS_FALLBACKS = {
    "蓝装/黄装候选": "蓝装",
    "黄装/手工装候选": "黄装",
}

BLUE_CATALOGS = {
    "ring": "blue_accessory_affixes_v1.json",
    "amulet": "blue_accessory_affixes_v1.json",
    "gloves": "blue_accessory_affixes_v1.json",
    "helmet": "blue_helmet_affixes_v1.json",
    "body": "blue_armor_affixes_v1.json",
    "offhand": "blue_armor_affixes_v1.json",
    "weapon": "blue_weapon_affixes_v1.json",
    "jewel": "blue_jewel_affixes_v1.json",
}

YELLOW_CATALOG = "yellow_accessory_affixes_v1.json"
RARE_JEWEL_CATALOG = "rare_jewel_affixes_v1.json"

CLASS_SKILLS = (
    ("amazon", "亚马逊技能", ("亚马逊全职业技能", "亚马逊技能", "亚马逊职业")),
    ("sorceress", "法师技能", ("法师全职业技能", "法师技能", "女巫技能", "法师职业")),
    ("necromancer", "死灵法师技能", ("死灵法师全职业技能", "死灵法师技能", "死灵技能", "死灵职业")),
    ("paladin", "圣骑士技能", ("圣骑士全职业技能", "圣骑士技能", "圣骑技能", "圣骑职业")),
    ("barbarian", "野蛮人技能", ("野蛮人全职业技能", "野蛮人技能", "野人技能", "野蛮人职业")),
    ("druid", "德鲁伊技能", ("德鲁伊全职业技能", "德鲁伊技能", "德鲁依技能", "小德技能")),
    ("assassin", "刺客技能", ("刺客全职业技能", "刺客技能", "刺客职业")),
    ("warlock", "术士技能", ("术士全职业技能", "术士技能", "术士职业")),
)

AMAZON_STAFF_SKILLS = (
    (
        "bow_staff",
        "亚马逊弓技能",
        (
            "亚马逊弓技能", "亚马逊技能", "弓箭技能", "弓技能",
            "弓系技能", "弓和十字弓技能", "弓和弩技能",
            "弓与弩技能",
        ),
    ),
    (
        "javelin_staff",
        "亚马逊标枪技能",
        ("亚马逊标枪技能", "标枪和长矛技能", "长矛和标枪技能", "标枪技能", "长矛技能"),
    ),
)

BARBARIAN_STAFF_SKILLS = (
    ("bo", "战斗命令 BO", ("战斗命令", "战斗号令", "战争命令", "BO")),
    ("bc", "战斗指挥 BC", ("战斗指挥", "战争指挥", "BC")),
    ("fi", "寻找物品 FI", ("寻找物品", "寻物技能", "寻物", "FI")),
    ("speed", "增强速度", ("增强速度", "加快速度", "速度提升")),
)

ORB_STAFF_SKILLS = (
    ("火焰弹", ("火焰弹", "火弹", "火球弹")),
    ("温暖", ("温暖", "暖气")),
    ("电荷弹", ("电荷弹", "充能弹", "电能弹", "电球")),
    ("冰弹", ("冰弹",)),
    ("冰封装甲", ("冰封装甲", "冰甲")),
    ("地狱火", ("地狱火", "火墙喷火")),
    ("静电力场", ("静电力场", "静电")),
    ("心灵传动", ("心灵传动",)),
    ("冰霜新星", ("冰霜新星", "霜之新星")),
    ("冰球爆", ("冰球爆", "冰爆", "冰爆术")),
    ("烈焰之径", ("烈焰之径", "炽烈之径", "火径")),
    ("火球", ("火球", "火球术")),
    ("新星", ("新星", "闪电新星", "电新星")),
    ("闪电", ("闪电术", "直流电")),
    ("碎冰甲", ("碎冰甲",)),
    ("火墙", ("火墙", "火焰墙")),
    ("附魔", ("附魔", "强化火焰", "火焰强化", "QH")),
    ("连锁闪电", ("连锁闪电", "连锁电")),
    ("传送", ("传送术", "传送")),
    ("冰尖柱", ("冰尖柱", "冰尖")),
    ("陨石", ("陨石", "陨石术")),
    ("雷云风暴", ("雷云风暴", "雷暴术", "雷电风暴")),
    ("能量护盾", ("能量护盾", "能量盾", "蛋")),
    ("暴风雪", ("暴风雪",)),
    ("冰棱甲", ("冰棱甲", "寒冰甲")),
    ("火焰精通", ("火焰精通", "火系精通", "火支配")),
    ("多头蛇", ("多头蛇", "火蛇", "九头蛇")),
    ("闪电精通", ("闪电精通", "雷系精通", "电系精通", "电支配")),
    ("冰封球", ("冰封球",)),
    ("冰冷精通", ("冰冷精通", "冰系精通", "冰支配")),
)

CLAW_STAFF_SKILLS = (
    ("投火弹", ("投火弹", "火焰爆震")),
    ("利爪精通", ("利爪精通", "爪精通")),
    ("心灵重锤", ("心灵重锤", "心灵战锤")),
    ("猛虎攻击", ("猛虎攻击", "虎击")),
    ("龙爪", ("龙爪",)),
    ("雷电网", ("雷电网",)),
    ("刀刃守卫", ("刀刃守卫",)),
    ("速度爆发", ("速度爆发", "爆发", "BOS")),
    ("烈焰拳", ("烈焰拳", "焰拳")),
    ("双龙爪", ("双龙爪",)),
    ("电能守卫", ("电能守卫", "电能")),
    ("伏地火", ("伏地火",)),
    ("武器格挡", ("武器格挡", "格挡", "WB")),
    ("暗影斗篷", ("暗影斗篷", "魔影斗篷", "斗篷")),
    ("眼镜蛇攻击", ("眼镜蛇攻击", "眼镜蛇", "灵蛇击")),
    ("利刃之怒", ("利刃之怒",)),
    ("消隐", ("消隐", "影散", "能量消解", "FADE")),
    ("影身战士", ("影身战士", "暗影战士", "影子战士")),
    ("雷电爪", ("雷电爪", "电爪")),
    ("神龙摆尾", ("神龙摆尾", "龙摆尾", "翔龙脚", "DT")),
    ("雷光守卫", ("雷光守卫", "雷光卫哨", "雷光", "LS")),
    ("狱火尾焰", ("狱火尾焰", "狱火守卫", "地狱卫哨", "狱火")),
    ("心灵爆震", ("心灵爆震", "心灵震爆", "心灵")),
    ("寒冰刃", ("寒冰刃", "寒冰", "冰爪")),
    ("飞龙在天", ("飞龙在天", "飞龙", "DF")),
    ("死亡守卫", ("死亡守卫", "死亡卫哨", "死亡首位")),
    ("刀刃之盾", ("刀刃之盾", "利刃之盾", "利刃护盾", "刃盾", "BS")),
    ("涂毒", ("涂毒", "淬毒")),
    ("影身大师", ("影身大师", "暗影宗师", "影子大师")),
    ("凤凰攻击", ("凤凰攻击", "凤凰击", "凤凰", "凤")),
)

NECROMANCER_STAFF_SKILLS = (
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

SCEPTER_STAFF_SKILLS = (
    ("blessed_hammer", "祝福之锤", ("祝福之锤", "祝福锤", "锤子", "BH")),
    ("concentration", "专注", ("专注", "专注光环", "CONC")),
    ("fist_of_heaven", "天堂之拳", ("天堂之拳", "天堂拳", "天拳", "FOH")),
    ("holy_bolt", "圣光弹", ("圣光弹", "圣光球")),
)

ORB_STAFF_SKILLS=market.merge_rows('sorceress',ORB_STAFF_SKILLS)
CLAW_STAFF_SKILLS=market.merge_rows('assassin',CLAW_STAFF_SKILLS)
NECROMANCER_STAFF_SKILLS=market.merge_rows('necromancer',NECROMANCER_STAFF_SKILLS)
SPECIFIC_SKILLS = {
    "amazon_bow": AMAZON_STAFF_SKILLS[:1],
    "amazon_javelin": AMAZON_STAFF_SKILLS[1:],
    "barbarian_helm": BARBARIAN_STAFF_SKILLS,
    "orb": tuple((f"orb:{name}", name, aliases) for name, aliases in ORB_STAFF_SKILLS),
    "claw": tuple((f"claw:{name}", name, aliases) for name, aliases in CLAW_STAFF_SKILLS),
    "sorceress_staff": tuple((
        f"staff:{name}", name, aliases
    ) for name, aliases in ORB_STAFF_SKILLS),
    "necro_wand": tuple((
        f"wand:{name}", name, aliases
    ) for name, aliases in NECROMANCER_STAFF_SKILLS),
    "scepter": SCEPTER_STAFF_SKILLS,
}

GENERIC_SKILL_ALIASES = frozenset({
    "弓箭", "标枪", "火系", "火焰", "雷系", "电系", "闪电", "冰系",
    "冰冷", "毒素", "召唤", "战斗", "支配", "元素", "变形", "陷阱",
    "影子", "武学", "武艺", "恶魔", "邪术", "混沌",
})

ALIAS_VARIANTS = (
    ("强化", "增强"),
    ("增强", "强化"),
    ("提升", "增加"),
    ("增加", "提升"),
    ("提高", "增加"),
    ("更快速", "快速"),
    ("冰霜", "冰冷"),
    ("冰冷", "冰霜"),
    ("闪电", "电系"),
    ("电系", "闪电"),
    ("准确率", "命中率"),
    ("准确", "命中"),
    ("所有抗性", "全抗"),
    ("全抗", "所有抗性"),
    ("魔法装备", "魔法物品"),
    ("魔法物品", "魔法装备"),
    ("每次消灭", "击杀"),
    ("击杀", "每次消灭"),
)

EXTRA_ALIASES = {
    "fhr": ("快速再度攻击", "快速恢复打击", "快速打击回复"),
    "magic_find": (
        "更佳机会取得魔法物品", "取得魔法物品", "获取魔法物品",
        "魔法物品几率", "Better Chance of Getting Magic Items",
        "Magic Find",
    ),
    "mana_after_kill": ("每次消灭恢复法力", "消灭恢复法力", "杀怪回蓝", "杀敌回蓝"),
    "replenish_life": ("恢复生命", "生命重生", "生命回复"),
    "replenish_stamina": ("恢复耐力", "耐力恢复"),
    "fire_resistance": ("抗火", "火抗性", "Fire Resist", "Fire Resistance"),
    "cold_resistance": ("抗寒", "冰抗性", "Cold Resist", "Cold Resistance"),
    "lightning_resistance": (
        "抗电", "电抗性", "Lightning Resist", "Lightning Resistance",
    ),
    "poison_resistance": ("抗毒", "毒抗性", "Poison Resist", "Poison Resistance"),
    "all_resistance": (
        "全抗性", "所有抗力", "全部抗性",
        "All Resistances", "All Resistance",
    ),
    "damage_reduction": ("物理抗性", "物理抵抗", "减物理伤害"),
    "magic_damage_reduction": ("法术伤害降低", "魔法减伤"),
    "requirements_reduction": ("需求减少", "减低需求", "减少需求"),
    "enhanced_damage": (
        "伤害增强", "伤害提升", "增加伤害",
        "Enhanced Damage", "Damage Enhanced",
    ),
    "enhanced_defense": (
        "防御增强", "防御提升", "增加防御",
        "Enhanced Defense", "Defense Enhanced",
    ),
    "attack_rating": ("攻击命中", "增加准确"),
    "sockets": ("凹槽", "插槽"),
    "fcr": ("Faster Cast Rate", "Cast Rate", "高速施法"),
    "ias": ("Increased Attack Speed", "Attack Speed", "快速攻击"),
    "life_steal": ("Life Stolen per Hit", "Life Leech"),
    "mana_steal": ("Mana Stolen per Hit", "Mana Leech"),
}
NORMALIZED_GENERIC_TYPE_LINES = frozenset(
    SPACE_AND_PUNCT.sub("", value).casefold()
    for value in GENERIC_TYPE_LINES
)


@dataclass(frozen=True)
class AffixDefinition:
    key: str
    label: str
    minimum: int
    maximum: int
    aliases: tuple[str, ...]
    category: str
    kind: str = "stat"
    scope: str = ""


CLASS_SCOPE_NAMES = {
    "amazon": ("亚马逊",),
    "sorceress": ("法师", "女巫"),
    "necromancer": ("死灵法师", "死灵"),
    "paladin": ("圣骑士", "圣骑"),
    "barbarian": ("野蛮人", "野人"),
    "druid": ("德鲁伊", "德鲁依", "小德"),
    "assassin": ("刺客",),
    "warlock": ("术士",),
}
CLASS_SCOPE_BY_NAME = {
    name: scope
    for scope, names in CLASS_SCOPE_NAMES.items()
    for name in names
}


@dataclass(frozen=True)
class AffixMatch:
    definition: AffixDefinition
    value: int | float | None
    value_text: str
    line_index: int | None
    line: str
    matched_text: str
    confidence: float
    status: str


@dataclass(frozen=True)
class BaseSkillExtraction:
    base_name: str
    definitions: tuple[AffixDefinition, ...]
    matches: tuple[AffixMatch, ...]


@dataclass(frozen=True)
class AffixExtraction:
    item_name: str
    quality: str
    slot: str
    weapon_subtype: str
    definitions_loaded: int
    matches: tuple[AffixMatch, ...]
    unmatched_lines: tuple[str, ...]
    note: str = ""


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _normalize(text: str) -> str:
    value = unicodedata.normalize("NFKC", text or "")
    value = (
        value
        .replace("巫师", "法师")
        .replace("魔法师", "法师")
        .replace("法术", "技能")
    )
    return SPACE_AND_PUNCT.sub("", value).casefold()


def _unique(values) -> tuple[str, ...]:
    return tuple(dict.fromkeys(
        str(value).strip()
        for value in values
        if isinstance(value, str) and value.strip()
    ))


def _alias_variants(values) -> tuple[str, ...]:
    aliases = list(values)
    for value in tuple(aliases):
        for source, target in ALIAS_VARIANTS:
            if source in value:
                aliases.append(value.replace(source, target))
    return _unique(aliases)


BASE_ITEMS = tuple(_load_json(DATA_ROOT / "d2core_base_names_v1.json").get("items", ()))


def base_name_index(rows, normalize):
    """Index aliases first so a different item's alias cannot mask a primary name."""
    index = {normalize(alias): row for row in rows for alias in row.get("names") or () if alias}
    index.update({normalize(row["name"]): row for row in rows if row.get("name")})
    return index


BASE_BY_NAME = base_name_index(BASE_ITEMS, _normalize)

BASE_ALIAS_OVERRIDES = {
    "项链": ("项链", "护符", "项链★", "Amulet"),
    "女族长标枪": ("女杰标枪", "女傑標槍", "女士标枪"),
    "轻板甲靴": ("轻铠靴", "輕鎧靴", "轻型铠靴"),
    "邪身头骨": ("僵尸头颅", "殭屍頭顱", "僵尸头骨"),
    "链甲手套": ("锁链手套", "鎖鏈手套", "锁子甲手套"),
    "重腰带": ("重扣带", "重腰帶"),
    "巨战腰带": ("巨战腰带", "戰爭腰帶", "战争腰带"),
}
for canonical, aliases in BASE_ALIAS_OVERRIDES.items():
    record = BASE_BY_NAME.get(_normalize(canonical))
    if record:
        for alias in aliases:
            BASE_BY_NAME.setdefault(_normalize(alias), record)

GRAND_CHARM = _load_json(DATA_ROOT / "grand_charm_affixes_v1.json")
SKILL_TABS = tuple(GRAND_CHARM.get("skill_tabs", ()))


def _base_record(base_name: str, lines: tuple[str, ...]) -> dict | None:
    direct = BASE_BY_NAME.get(_normalize(base_name))
    if direct is not None:
        return direct
    normalized_lines = tuple(_normalize(line) for line in lines)
    candidates = []
    for key, row in BASE_BY_NAME.items():
        for index, line in enumerate(normalized_lines):
            if key and (key == line or (len(key) >= 2 and key in line)):
                candidates.append((len(key), -index, row.get("code") or "", row))
    return max(candidates, key=lambda item: item[:3])[3] if candidates else None


def _slot_for_base(row: dict | None, base_name: str) -> tuple[str, str]:
    charm_slot = {
        "超大护身符": "grand_charm",
        "Grand Charm": "grand_charm",
        "小型护身符": "small_charm",
        "Small Charm": "small_charm",
    }.get(base_name)
    if charm_slot:
        return charm_slot, ""
    if row is None:
        key = _normalize(base_name)
        fallback_slots = {
            "戒指": "ring",
            "项链": "amulet",
            "珠宝": "jewel",
            "手套": "gloves",
            "腰带": "belt",
            "鞋子": "boots",
            "靴子": "boots",
            "头盔": "helmet",
            "胸甲": "body",
            "衣服": "body",
            "盾牌": "offhand",
            "副手": "offhand",
            "武器": "weapon",
        }
        if key in fallback_slots:
            return fallback_slots[key], ""
        return "weapon", ""
    item_type = row.get("item_type") or ""
    if row.get("category") == "armor":
        return ARMOR_SLOTS.get(item_type, "body"), ""
    if row.get("category") == "weapons":
        return "weapon", WEAPON_SUBTYPES.get(item_type, "")
    if item_type in ARMOR_SLOTS:
        return ARMOR_SLOTS[item_type], ""
    if item_type in WEAPON_SUBTYPES:
        return "weapon", WEAPON_SUBTYPES[item_type]
    return "weapon", ""


def _catalog_file(quality: str, slot: str) -> str:
    if slot == "grand_charm":
        return "grand_charm_affixes_v1.json"
    if slot == "small_charm":
        return "small_charm_affixes_v1.json"
    if slot == "jewel" and quality in {"蓝装", "蓝色珠宝"}:
        return BLUE_CATALOGS["jewel"]
    if slot == "jewel":
        return RARE_JEWEL_CATALOG
    if quality == "蓝装":
        return BLUE_CATALOGS.get(slot, "")
    return YELLOW_CATALOG


def _stat_definitions(
    quality: str,
    slot: str,
    base_row: dict | None,
) -> tuple[AffixDefinition, ...]:
    filename = _catalog_file(quality, slot)
    if not filename:
        return ()
    payload = _load_json(DATA_ROOT / filename)
    definitions = []
    rows = (
        payload.get("affixes")
        or payload.get("suffixes")
        or ()
    )
    if quality == "手工装":
        rows = (*rows, *crafted_rules.extra_rows(slot, (base_row or {}).get("code", "")))
    for affix in rows:
        ranges = affix.get("ranges")
        if ranges is not None:
            span = ranges.get(slot)
            if span is None and slot == "helmet":
                family = (
                    "circlet"
                    if (base_row or {}).get("item_type") == "circ"
                    else "general"
                )
                span = ranges.get(family)
            if span is None and slot == "offhand":
                span = ranges.get("shield")
            if span is None and slot == "weapon" and "weapons" in ranges:
                span = ranges["weapons"]
            if span is None:
                continue
            minimum, maximum = span
        else:
            minimum, maximum = affix["minimum"], affix["maximum"]
        if quality == "手工装":
            maximum = crafted_rules.limit(slot, affix["key"], maximum)
        if affix.get("key") == "mana":
            maximum = rules.mana_cap(quality, slot) or maximum
        aliases = _alias_variants((
            affix.get("label") or "",
            *(affix.get("aliases") or ()),
            *EXTRA_ALIASES.get(affix.get("key") or "", ()),
            *(
                ("ED",)
                if affix.get("key") == "enhanced_defense"
                and slot != "weapon"
                else ()
            ),
        ))
        definitions.append(AffixDefinition(
            key=affix.get("key") or "",
            label=affix.get("label") or "",
            minimum=int(minimum),
            maximum=int(maximum),
            aliases=aliases,
            category="普通词条",
        ))
    return tuple(definitions)


def _skill_tab_definitions(quality: str, slot: str, subtype: str) -> tuple[AffixDefinition, ...]:
    if slot not in {
        "amulet", "gloves", "helmet", "weapon", "offhand",
        "grand_charm",
    }:
        return ()
    definitions = []
    maximum = (
        1
        if slot == "grand_charm"
        else 2
        if quality in {"黄装", "手工装", "黄色护身符", "手工护身符"}
        else 3
    )
    for row in SKILL_TABS:
        label = row.get("label") or ""
        label_match = re.search(r"（([^）]+)）", label)
        scope = (
            CLASS_SCOPE_BY_NAME.get(label_match.group(1), "")
            if label_match
            else ""
        )
        generic_label = re.sub(r"（[^）]+）", "", label)
        generic_aliases = [generic_label]
        if "系" in generic_label:
            generic_aliases.append(generic_label.replace("系", ""))
        definitions.append(AffixDefinition(
            key=f"skill_tab:{row.get('key')}",
            label=label,
            minimum=1,
            maximum=maximum,
            aliases=_alias_variants((
                label,
                *generic_aliases,
                *(row.get("aliases") or ()),
            )),
            category="技能树词条",
            kind="skill_tab",
            scope=scope,
        ))
    return tuple(definitions)


def _class_skill_definitions(quality: str, slot: str) -> tuple[AffixDefinition, ...]:
    if slot not in {"amulet", "helmet", "weapon", "offhand"}:
        return ()
    maximum = 2
    return tuple(AffixDefinition(
        key=f"class:{key}",
        label=label,
        minimum=1,
        maximum=maximum,
        aliases=_alias_variants(aliases),
        category="职业技能",
        kind="class_skill",
    ) for key, label, aliases in CLASS_SKILLS)


def _specific_skill_definitions(
    row: dict | None,
    slot: str,
    subtype: str,
    *, expanded=False,
) -> tuple[AffixDefinition, ...]:
    groups = []
    item_type = (row or {}).get("item_type") or ""
    if slot == "weapon":
        if item_type == "abow":
            groups.append("amazon_bow")
        elif item_type in {"ajav", "aspe"}:
            groups.append("amazon_javelin")
        elif subtype == "法球":
            groups.append("orb")
        elif subtype == "法杖":
            groups.append("sorceress_staff")
        elif item_type == "h2h2":
            groups.append("claw")
        elif subtype == "匕首":
            groups.append("warlock_dagger")
        elif subtype == "手杖":
            groups.append("necro_wand")
        elif subtype == "权杖":
            groups.append("scepter")
    elif slot == "helmet":
        if item_type == "phlm":
            groups.append("barbarian_helm")
        elif item_type == "pelt":
            groups.append("druid_helm")
        elif item_type == "head":
            groups.append("necro_head")
    elif slot == "offhand":
        if item_type == "head":
            groups.append("necro_head")
        elif item_type in {"grim", "book"}:
            groups.append("warlock_book")

    definitions = []
    for group in groups:
        rows = SPECIFIC_SKILLS.get(group, ())
        expanded_family={"warlock_dagger":"warlock","warlock_book":"warlock","scepter":"paladin",
                         "barbarian_helm":"barbarian","druid_helm":"druid","necro_head":"necromancer",
                         "necro_wand":"necromancer"}.get(group)
        if expanded_family:
            import white_specific_skills as specific
            legacy={specific.canonical(expanded_family,label):(key,label,aliases) for key,label,aliases in rows}
            rows=tuple((legacy.get(n,(n,n,()))[0],legacy.get(n,(n,n,()))[1],tuple(dict.fromkeys((n,*legacy.get(n,(n,n,()))[2],*specific.ALIASES.get(expanded_family,{}).get(n,()))))) for n in specific.names(expanded_family))
            if group=="necro_wand":
                rows=tuple((key if key.startswith("wand:") else f"wand:{key}",label,aliases) for key,label,aliases in rows)
            if expanded_family=='paladin':
                rows=tuple((key,label,tuple(a for a in aliases if a not in {'力量','精力'})) if label in {'力量','精力'} else (key,label,aliases) for key,label,aliases in rows)
        for key, label, aliases in rows:
            definitions.append(AffixDefinition(
                key=f"staff_skill:{dict(druid_helm='druid',necro_head='necro').get(group,group)}:{key}",
                label=label,
                minimum=1,
                maximum=3,
                aliases=_alias_variants(aliases),
                category="底材技能",
                kind="staff_skill",
            ))
    return tuple(definitions)


def _generic_skill_alias_allowed(alias: str, line: str, start: int, end: int) -> bool:
    normalized_alias = _normalize(alias)
    if normalized_alias not in GENERIC_SKILL_ALIASES:
        return True
    suffix = _normalize(line[end:end + 8])
    return not suffix or suffix.startswith((
        "技能", "系", "板", "和", "与", "职业", "全职业",
    ))


def _scoped_alias_allowed(
    definition: AffixDefinition,
    alias: str,
    line: str,
) -> bool:
    if not definition.scope:
        return True
    alias_key = _normalize(alias)
    scope_names = CLASS_SCOPE_NAMES.get(definition.scope, ())
    if any(_normalize(name) in alias_key for name in scope_names):
        return True
    if any(_normalize(name) in line for name in scope_names):
        return True
    contextual = re.search(
        r"(?:仅限|限|专用|专属)(亚马逊|女巫|法师|死灵法师|死灵|"
        r"圣骑士|圣骑|野蛮人|野人|德鲁伊|德鲁依|小德|刺客|术士)",
        line,
    )
    if not contextual:
        return False
    return CLASS_SCOPE_BY_NAME.get(contextual.group(1), "") == definition.scope


def _short_alias_allowed(alias: str, line: str, start: int, end: int) -> bool:
    key = _normalize(alias)
    if not key or len(key) > 3 or not key.isascii():
        return True
    before = line[start - 1] if start else ""
    after = line[end] if end < len(line) else ""
    return not (
        before.isascii() and before.isalpha()
        or after.isascii() and after.isalpha()
    )


def _number_value(token: str) -> int | float | None:
    try:
        value = float(token)
    except ValueError:
        return None
    return int(value) if value.is_integer() else value


def _chinese_level(value: str) -> int | None:
    return {"一": 1, "二": 2, "三": 3}.get(value)


def _value_near_alias(
    line: str,
    start: int,
    end: int,
    definition: AffixDefinition,
) -> tuple[int | float | None, str, str]:
    if definition.key == "poison_damage":
        value = charm_poison.total(line)
        if value is None:
            return None, "", "value_missing"
        return value, str(value), "matched" if definition.minimum <= value <= definition.maximum else "outside"
    candidates = []
    for match in NUMBERS.finditer(line):
        if match.start() < end and match.end() > start:
            continue
        distance = (
            start - match.end()
            if match.end() <= start
            else match.start() - end
        )
        candidates.append((distance, match))
    candidates.sort(key=lambda item: item[0])
    for _distance, match in candidates:
        first = _number_value(match.group(1))
        second = _number_value(match.group(2)) if match.group(2) else None
        if first is None:
            continue
        if second is not None:
            low, high = sorted((first, second))
            text = f"{low}–{high}"
            status = (
                "matched"
                if definition.minimum <= low
                and high <= definition.maximum
                else "outside"
            )
            return high, text, status
        status = (
            "matched"
            if definition.minimum <= first <= definition.maximum
            else "outside"
        )
        return first, match.group(0), status

    for match in CHINESE_NUMBER.finditer(line):
        if match.start() < end and match.end() > start:
            continue
        value = _chinese_level(match.group(1))
        if value is None:
            continue
        status = (
            "matched"
            if definition.minimum <= value <= definition.maximum
            else "outside"
        )
        return value, match.group(0), status
    return None, "", "value_missing"


def _candidate_matches(
    line: str,
    line_index: int,
    definitions: tuple[AffixDefinition, ...],
) -> list[tuple[int, int, int, AffixDefinition, str]]:
    normalized_line = _normalize(line)
    if not normalized_line:
        return []
    matches = []
    for definition in definitions:
        priority = (
            3 if definition.kind == "staff_skill"
            else 2 if definition.kind == "skill_tab"
            else 1 if definition.kind == "class_skill"
            else 0
        )
        for alias in definition.aliases:
            key = _normalize(alias)
            if len(key) < 2 and not (
                definition.key == "sockets" and key in {"孔", "s"}
            ):
                continue
            start = normalized_line.find(key)
            while start >= 0:
                end = start + len(key)
                if definition.key == "attack_rating" and re.match(r"命中(?:时)?(?:有|释放|施放|触发)",normalized_line[start:]):
                    start = normalized_line.find(key, end)
                    continue
                if definition.kind=="staff_skill" and not market.safe_short_boundary(key,normalized_line,start,end,suffix=not bool(re.search(r"[123一二三]$",normalized_line[:start]))):
                    start = normalized_line.find(key, end)
                    continue
                if _generic_skill_alias_allowed(
                    alias,
                    normalized_line,
                    start,
                    end,
                ) and _scoped_alias_allowed(
                    definition,
                    alias,
                    normalized_line,
                ) and _short_alias_allowed(
                    alias,
                    normalized_line,
                    start,
                    end,
                ):
                    matches.append((
                        start,
                        end,
                        priority,
                        definition,
                        alias,
                    ))
                start = normalized_line.find(key, start + 1)
    return matches


def extract_base_skills(
    base_name: str,
    lines: tuple[str, ...] | list[str],
    *,
    base_line: int | None = None,
) -> BaseSkillExtraction:
    clean_lines = tuple(
        line.strip()
        for line in lines
        if isinstance(line, str) and line.strip()
    )
    row = _base_record(base_name, clean_lines)
    slot, subtype = _slot_for_base(row, base_name)
    definitions = _specific_skill_definitions(row, slot, subtype, expanded=True)
    start = max(0, (base_line or 0) + 1)
    matches = []
    for line_index in range(start, len(clean_lines)):
        line = clean_lines[line_index]
        if _is_metadata_line(line):
            continue
        candidates = _candidate_matches(line, line_index, definitions)
        if not candidates:
            continue
        candidates.sort(key=lambda item: (
            -(item[1] - item[0]),
            item[0],
            item[3].key,
        ))
        selected = []
        occupied = []
        selected_definitions = set()
        for start_at, end_at, priority, definition, alias in candidates:
            if definition.key == "defense" and re.search(r"强化防御|增强防御|防御强化|EDef", line, re.I):
                continue
            if definition.key == "life" and re.search(r"生命回复|恢复生命|生命重生|Life Rep", line, re.I):
                continue
            if definition.key in selected_definitions:
                continue
            if any(
                start_at < used_end and end_at > used_start
                for used_start, used_end in occupied
            ):
                continue
            selected.append((start_at, end_at, priority, definition, alias))
            occupied.append((start_at, end_at))
            selected_definitions.add(definition.key)
        for start_at, end_at, _priority, definition, alias in selected:
            value, value_text, status = _value_near_alias(
                _normalize(line),
                start_at,
                end_at,
                definition,
            )
            matches.append(AffixMatch(
                definition=definition,
                value=value,
                value_text=value_text,
                line_index=line_index,
                line=line,
                matched_text=alias,
                confidence=0.96 if status == "matched" else 0.7,
                status=status,
            ))
    return BaseSkillExtraction(
        base_name=base_name,
        definitions=definitions,
        matches=tuple(matches),
    )


def _is_metadata_line(line: str) -> bool:
    if re.search(r"类\s*[-—–:：]\s*攻击速度", line) and not re.search(r"\d+\s*[%％]", line):
        return True
    if re.match(r"^\s*(?:单手|双手|投掷)?伤害\s*[:：]?\s*\d+\s*[-~～—–至]\s*\d+", line):
        return True
    if _normalize(line) in NORMALIZED_GENERIC_TYPE_LINES:
        return True
    if METADATA_LINE.search(line):
        return True
    if CLASS_RESTRICTION_ONLY_LINE.search(line):
        return True
    if BASE_FIELD_LINE.search(line):
        return True
    if INVALID_UI_LINE.search(line):
        return True
    if re.match(r"^\s*[^\d+\-]*\d+\s*/\s*\d+\s*$", line):
        return True
    return False


def available(base_name, quality, clean_lines=()):
    quality = QUALITY_CLASS_FALLBACKS.get(quality, quality)
    row = _base_record(base_name, clean_lines)
    slot, subtype = _slot_for_base(row, base_name)
    if quality == "手工装" and not crafted_rules.supported(slot, (row or {}).get("code", "")):
        return ()
    pool = rules.allowed(slot, subtype, rules.item_type(row or {}), quality == "手工装")
    if slot == "weapon" and not subtype and not row:
        pool = set()
    prefixes = (_skill_tab_definitions(quality, slot, subtype)
                + _class_skill_definitions(quality, slot))
    staff = _specific_skill_definitions(row, slot, subtype)
    return (
        *_stat_definitions(quality, slot, row),
        *(d for d in prefixes if slot == "grand_charm" or d.key.split(":")[-1] in pool),
        *staff,
    )


def extract_affixes(
    base_name: str,
    lines: tuple[str, ...] | list[str],
    *,
    quality: str,
    base_line: int | None = None,
) -> AffixExtraction:
    requested_quality = quality
    quality = QUALITY_CLASS_FALLBACKS.get(quality, quality)
    clean_lines = tuple(line.strip() for line in lines if isinstance(line, str))
    row = _base_record(base_name, clean_lines)
    slot, subtype = _slot_for_base(row, base_name)
    definitions = available(base_name, quality, clean_lines)
    start = (
        max(0, base_line + 1)
        if base_line is not None
        else 0
    )
    matched = []
    unmatched = []
    for line_index in range(start, len(clean_lines)):
        line = clean_lines[line_index]
        if not line or _is_metadata_line(line):
            continue
        candidates = _candidate_matches(line, line_index, definitions)
        if not candidates:
            unmatched.append(line)
            continue
        candidates.sort(key=lambda item: (
            -item[2],
            -(item[1] - item[0]),
            item[0],
            item[3].key,
        ))
        selected = []
        occupied = []
        selected_definitions = set()
        for start_at, end_at, priority, definition, alias in candidates:
            if definition.key == "defense" and re.search(r"强化防御|增强防御|防御强化|EDef", line, re.I):
                continue
            if definition.key == "life" and re.search(r"生命回复|恢复生命|生命重生|Life Rep", line, re.I):
                continue
            if definition.key in selected_definitions:
                continue
            if any(
                start_at < used_end and end_at > used_start
                for used_start, used_end in occupied
            ):
                continue
            selected.append((start_at, end_at, priority, definition, alias))
            occupied.append((start_at, end_at))
            selected_definitions.add(definition.key)
        if not selected:
            unmatched.append(line)
            continue
        specific_keys = {
            definition.key
            for _start, _end, _priority, definition, _alias in selected
        }
        selected = [
            candidate
            for candidate in selected
            if not (
                candidate[3].key in MATCH_SUPPRESSIONS
                and specific_keys.intersection(
                    MATCH_SUPPRESSIONS[candidate[3].key]
                )
            )
        ]
        for start_at, end_at, _priority, definition, alias in selected:
            value, value_text, status = _value_near_alias(
                _normalize(line),
                start_at,
                end_at,
                definition,
            )
            if definition.key in {"amplify_damage", "knockback"}:
                value, value_text, status = True, "有", "matched"
            matched.append(AffixMatch(
                definition=definition,
                value=value,
                value_text=value_text,
                line_index=line_index,
                line=line,
                matched_text=alias,
                confidence=(
                    0.96 if status == "matched"
                    else 0.72 if status == "outside"
                    else 0.55
                ),
                status=status,
            ))
    notes = []
    if quality == "手工装":
        notes.append(
            "橙色手工装使用亮金词缀范围提取随机属性，"
            "手工配方固定属性仍按 OCR 原文保留。"
        )
    if any(
        "临时表" in match.definition.category
        for match in matched
    ):
        notes.append(
            "德鲁伊头盔、死灵首级和术士法书使用临时底材技能表，"
            "完整 staffmod 表仍待后续补充。"
        )
    return AffixExtraction(
        item_name=base_name,
        quality=requested_quality,
        slot=slot,
        weapon_subtype=subtype,
        definitions_loaded=len(definitions),
        matches=tuple(matched),
        unmatched_lines=tuple(unmatched),
        note=" ".join(notes),
    )
