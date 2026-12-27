"""Blue magic weapon query across all DD373 weapon kinds."""
from __future__ import annotations
import market_skill_aliases as market
import socket_evidence as socket_info

import affix_rules as rules

import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import blue_accessory_query
import blue_helmet_query
import claw_query
import core
import grand_charm_query
import white_weapon_bases
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
TYPE_ID = "w7rwe3"
SUB_TYPE_ID = "xmmxt0"
PAYLOAD = json.loads(
    (ROOT / "data" / "blue_weapon_affixes_v1.json").read_text(
        encoding="utf-8"
    )
)
AFFIXES = tuple(PAYLOAD["affixes"])
TYPE_BASES = {
    kind: tuple(bases)
    for kind, bases in white_weapon_bases.ALL_BY_KIND.items()
}
ALL_BASES = tuple(
    base
    for bases in TYPE_BASES.values()
    for base in bases
)
ALL_BY_CODE = {base["code"]: base for base in ALL_BASES}
TYPE_BY_CODE = {
    base["code"]: kind
    for kind, bases in TYPE_BASES.items()
    for base in bases
}
EXTRA_ALIASES = {
    "7tw": ("符文爪", "符文刃爪"),
    "9tw": ("巨鹰爪", "大型刃爪"),
    "7cr": ("幻化之刃", "相位之刃"),
    "7wa": ("狂战斧", "战斧"),
    "crs": ("水晶剑",),
    "7gd": ("巨神刃",),
    "7fb": ("巨神剑",),
    "7gm": ("雷锤", "雷神锤"),
    "ame": ("女杰长枪", "女族长尖枪"),
    "amd": ("女杰矛", "女族长矛", "女杰长矛", "女族长长矛"),
}
ALIASES = {
    code: tuple(dict.fromkeys((
        *base["aliases"],
        *EXTRA_ALIASES.get(code, ()),
    )))
    for code, base in ALL_BY_CODE.items()
}
CATEGORY_ORDER = (
    "法球", "爪子", "标枪", "匕首", "法杖", "手杖",
    "弓", "长矛", "权杖", "斧", "剑", "钉头锤",
    "长柄武器", "投掷武器", "十字弓", "战吼武器",
)
GRADE_ORDER = {"普通": 0, "扩展": 1, "精华": 2}
HOT_CATEGORIES = {
    "法球", "爪子", "标枪", "匕首", "法杖", "手杖", "战吼武器",
}
STAT_CATEGORIES = (
    "核心词条", "技能词条", "底材技能", "属性词条", "其他词条",
)
STAT_KEYS = {
    "核心词条": (
        "ias", "fcr", "enhanced_damage", "attack_rating",
        "max_damage", "min_damage",
    ),
    "技能词条": (),
    "底材技能": (),
    "属性词条": ("life", "mana", "strength", "dexterity"),
    "其他词条": (
        "all_resistance", "magic_find", "gold_find",
        "requirements_reduction",
    ),
}
ORB_SKILLS = (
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
ORB_SKILLS=market.merge_rows("sorceress",ORB_SKILLS)
ORB_STAFF_DEFS = tuple({
    "key": f"orb:{label}",
    "label": label,
    "aliases": aliases,
    "kind": "staff_skill",
    "minimum": 0,
    "maximum": 3,
} for label, aliases in ORB_SKILLS)
ORB_STAFF_BY_KEY = {row["key"]: row for row in ORB_STAFF_DEFS}
ORB_ALIAS_PATTERN = "|".join(
    re.escape(alias)
    for row in ORB_STAFF_DEFS
    for alias in row["aliases"]
)
CLAW_STAFF_DEFS = tuple({
    "key": f"claw:{name}",
    "label": name,
    "aliases": claw_query.SKILL_ALIASES_BY_NAME[name],
    "kind": "staff_skill",
    "minimum": 0,
    "maximum": 3,
} for name in claw_query.SKILL_NAMES)
CLAW_STAFF_BY_KEY = {row["key"]: row for row in CLAW_STAFF_DEFS}
CLAW_ALIAS_PATTERN = "|".join(
    re.escape(alias)
    for alias in sorted(claw_query.SKILL_ALIASES, key=len, reverse=True)
)
AMAZON_BOW_CODES = frozenset(
    base["code"] for base in TYPE_BASES["弓"]
    if base.get("d2_type") == "abow"
)
AMAZON_JAVELIN_CODES = frozenset(
    base["code"] for base in TYPE_BASES["标枪"]
    if base.get("d2_type") == "ajav"
)
AMAZON_SPEAR_CODES = frozenset(
    base["code"] for base in TYPE_BASES["长矛"]
    if base.get("d2_type") == "aspe"
)
AMAZON_JAVELIN_ALL_CODES = AMAZON_JAVELIN_CODES | AMAZON_SPEAR_CODES
AMAZON_SPEAR_BASES = tuple(
    base for base in TYPE_BASES["长矛"]
    if base["code"] in AMAZON_SPEAR_CODES
)
for _base in AMAZON_SPEAR_BASES:
    ALL_BY_CODE.setdefault(_base["code"], _base)
    TYPE_BY_CODE.setdefault(_base["code"], "长矛")
    ALIASES.setdefault(
        _base["code"],
        tuple(dict.fromkeys((*_base["aliases"], *_base["aliases"]))),
    )
AMAZON_STAFF_DEFS = (
    {"key":"bow_staff","label":"亚马逊弓技能","aliases":("弓箭技能","弓技能","弓系技能"),"kind":"staff_skill","minimum":0,"maximum":3},
    {"key":"javelin_staff","label":"亚马逊标枪技能","aliases":("标枪和长矛技能","长矛和标枪技能","标枪技能","长矛技能"),"kind":"staff_skill","minimum":0,"maximum":3},
)
AMAZON_STAFF_BY_KEY={row["key"]:row for row in AMAZON_STAFF_DEFS}
BUNDLE = re.compile(
    r"送|赠|打包|任选|自选|买一送一|一对|两把|"
    r"拍\s*1\s*发\s*[2-9]|拍\s*[2-9]"
)
SERVICE = re.compile(r"代练|代做|教学|教程|陪玩", re.I)
COMPLETED = re.compile(r"成品|已完成|做好的")
SOCKET_NUMBER = r"[0-9一二三四五六七八九]"
TASK_SOCKET = re.compile(
    rf"(?:可|能|任务|铁匠|拉苏克)?(?:打孔|开孔|堵孔|赌孔|赌)"
    rf"\s*({SOCKET_NUMBER})\s*(?:孔|S)",
    re.I,
)
ACTUAL_SOCKET = re.compile(
    rf"(?<!\d)({SOCKET_NUMBER})\s*(?:孔|镶孔)|"
    rf"({SOCKET_NUMBER})\s*S(?![A-Za-z0-9])",
    re.I,
)


def _number(value: str | None) -> int | None:
    if value is None:
        return None
    if value.isdigit():
        return int(value)
    if value == "两":
        return 2
    return "一二三四五六七八九".index(value) + 1


def _socket_info(title: str) -> tuple[int | None, int | None]:
    task = [
        value
        for match in TASK_SOCKET.finditer(title)
        for value in [_number(match.group(1))]
        if value is not None
    ]
    actual = [
        value
        for match in ACTUAL_SOCKET.finditer(TASK_SOCKET.sub(" ", title))
        for value in [_number(next(
            (part for part in match.groups() if part), None
        ))]
        if value is not None
    ]
    if actual:
        return max(actual), None
    if re.search(r"无孔|未打孔|未开孔|可赌孔", title):
        return 0, max(task) if task else None
    if task:
        return 0, max(task)
    return None, None


def _match_bases(title: str) -> list[str]:
    identity = re.split(r"关联|可换|也可|或者|比|类似", title, maxsplit=1)[0]
    candidates = []
    for code, aliases in ALIASES.items():
        for alias in aliases:
            if len(alias) < 2:
                continue
            start = identity.casefold().find(alias.casefold())
            if start >= 0:
                suffix = identity[start + len(alias):]
                if re.match(r"\s*(?:技能|板)", suffix):
                    continue
                candidates.append((start, -len(alias), code))
    candidates.sort()
    selected, occupied = [], []
    for start, negative_length, code in candidates:
        end = start - negative_length
        if any(start < used_end and end > used_start for used_start, used_end in occupied):
            continue
        selected.append(code)
        occupied.append((start, end))
    return selected


def _labelled_number(
    title: str,
    aliases: tuple[str, ...],
    *,
    label_first: bool = True,
) -> int | None:
    parts = []
    for alias in aliases:
        value = re.escape(alias)
        if re.search(r"[A-Za-z]", alias):
            value = rf"(?<![A-Za-z]){value}(?![A-Za-z])"
        parts.append(value)
    labels = "|".join(parts)
    patterns = [
        rf"(?<!\d)(\d{{1,4}})\s*[%％]?\s*(?:{labels})",
    ]
    if label_first:
        patterns.append(rf"(?:{labels})\s*[:：+]?\s*(\d{{1,4}})(?!\d)")
    for pattern in patterns:
        match = re.search(pattern, title, re.I)
        if match:
            return int(match.group(1))
    return None


def _stat_values(title: str) -> dict[str, int]:
    result = {}
    for row in AFFIXES:
        if row["key"] == "sockets":
            continue
        value = _labelled_number(
            title,
            tuple(row.get("aliases") or (row["label"],)),
        )
        if value is not None and row["minimum"] <= value <= row["maximum"]:
            result[row["key"]] = value
    return result


def _orb_staff_values(title: str, definitions=ORB_STAFF_DEFS) -> dict[str,int]:
    return market.levels({r['key']:tuple(dict.fromkeys((r['label'],*r['aliases']))) for r in definitions},title)


def _claw_staff_values(title: str) -> dict[str,int]:
    return {f'claw:{n}':v for n,v in market.levels(claw_query.SKILL_ALIASES_BY_NAME,title).items()}


def _amazon_staff_values(title: str, category: str) -> dict[str, int]:
    result={}
    if category=="弓":
        row=AMAZON_STAFF_BY_KEY["bow_staff"]
    elif category in {"标枪", "长矛"}:
        row=AMAZON_STAFF_BY_KEY["javelin_staff"]
    else:
        return result
    aliases="|".join(map(re.escape,row["aliases"]))
    match=re.search(rf"(?<!\d)([1-3])\s*(?:级)?\s*(?:{aliases})",title,re.I)
    if match:result[row["key"]]=int(match.group(1))
    return result


def _extra_staff():
    import item_affixes
    result = {}
    for category in ("法杖", "手杖", "权杖", "匕首"):
        rows = item_affixes._specific_skill_definitions({}, "weapon", category)
        result[category] = tuple({
            "key": d.key.split(":", 2)[-1], "label": d.label, "aliases": d.aliases,
            "kind": "staff_skill", "minimum": 1, "maximum": 3,
            "skill_family":{"手杖":"necromancer","权杖":"paladin","匕首":"warlock"}.get(category,""),
        } for d in rows)
    return result


EXTRA_STAFF = _extra_staff()
EXTRA_BY_KEY = {r["key"]: r for rows in EXTRA_STAFF.values() for r in rows}


def staff_options(category, kind):
    if kind and kind not in rules.TYPES.get(category, "").split():
        return ()
    if category == "法球":
        return ORB_STAFF_DEFS
    if category == "爪子" and kind != "h2h":
        return CLAW_STAFF_DEFS
    if category == "弓" and kind in ("", "abow"):
        return (AMAZON_STAFF_BY_KEY["bow_staff"],)
    if category in ("标枪", "长矛") and kind in ("", "ajav", "aspe"):
        return (AMAZON_STAFF_BY_KEY["javelin_staff"],)
    return EXTRA_STAFF.get(category, ())


def affix_definition(key: str) -> dict:
    if key in EXTRA_BY_KEY:
        return EXTRA_BY_KEY[key]
    if key in ORB_STAFF_BY_KEY:
        return ORB_STAFF_BY_KEY[key]
    if key in CLAW_STAFF_BY_KEY:
        return CLAW_STAFF_BY_KEY[key]
    if key in AMAZON_STAFF_BY_KEY:
        return AMAZON_STAFF_BY_KEY[key]
    if key in blue_accessory_query.SKILL_BY_KEY:
        return {
            **blue_accessory_query.SKILL_BY_KEY[key],
            "kind": "skill_tab",
            "minimum": 1,
            "maximum": 3,
        }
    if key in blue_accessory_query.CLASS_BY_KEY:
        return blue_accessory_query.CLASS_BY_KEY[key]
    if key == "bo":
        return {
            "key": "bo", "label": "战斗命令 BO", "kind": "staff_skill",
            "minimum": 0, "maximum": 3,
        }
    for row in AFFIXES:
        if row["key"] == key:
            return {**row, "kind": "stat"}
    raise ValueError(f"未知蓝色武器词条：{key}")


def affixes_for_category(
    category: str,
    weapon_category: str = "",
    base_code: str = "",
) -> tuple[dict, ...]:
    kind = rules.item_type(ALL_BY_CODE.get(base_code, {}))
    if category == "底材技能":
        return staff_options(weapon_category, kind)
    if category == "技能词条":
        pool = rules.allowed("weapon", weapon_category, kind)
        return tuple(affix_definition(k) for k in (
            *blue_accessory_query.SKILL_BY_KEY, *blue_accessory_query.CLASS_BY_KEY
        ) if k in pool)
    return tuple(
        {**row, "kind": "stat"}
        for key in STAT_KEYS.get(category, ())
        for row in AFFIXES
        if row["key"] == key
    )


def base_options(category: str) -> tuple[dict, ...]:
    if category == "战吼武器":
        return ALL_BASES
    bases=tuple(TYPE_BASES.get(category, ()))
    if category=="弓":
        bases=tuple(sorted(bases,key=lambda b:(b["code"] not in AMAZON_BOW_CODES,GRADE_ORDER.get(b["grade"],9),b["name"])))
    elif category=="标枪":
        bases=tuple(sorted(bases,key=lambda b:(b["code"] not in AMAZON_JAVELIN_CODES,GRADE_ORDER.get(b["grade"],9),b["name"])))
    return bases


def base_label(base: dict) -> str:
    if base["code"] in AMAZON_BOW_CODES:
        return f"亚马逊弓·{base['name']}"
    if base["code"] in AMAZON_JAVELIN_CODES:
        return f"亚马逊标枪·{base['name']}"
    if base["code"] in AMAZON_SPEAR_CODES:
        return f"亚马逊长矛·{base['name']}"
    return f"{base['name']}（{base['grade']}）"


def standardize_listing(raw: dict, category: str) -> dict:
    title = raw.get("title") or ""
    matches = _match_bases(title)
    base_code = matches[0] if len(matches) == 1 else ""
    base = ALL_BY_CODE.get(base_code, {})
    base_type = TYPE_BY_CODE.get(base_code, "")
    staff = _orb_staff_values(title, EXTRA_STAFF.get(category, ()))
    if category == "法球":
        staff.update(_orb_staff_values(title))
        skill_title=market.mask({r["key"]:tuple(dict.fromkeys((r["label"],*r["aliases"]))) for r in ORB_STAFF_DEFS},title)
    elif category == "爪子":
        staff.update(_claw_staff_values(title))
        skill_title=market.mask(claw_query.SKILL_ALIASES_BY_NAME,title)
    elif category in {"弓","标枪","长矛"}:
        staff.update(_amazon_staff_values(title,category))
        skill_title=title
    else:
        skill_title = title
    skills = blue_accessory_query._skill_hits(skill_title)
    classes = blue_accessory_query._class_hits(title)
    if category == "战吼武器" and re.search(r"(?<!\d)3\s*BO(?![A-Za-z])", title, re.I):
        skills.setdefault("barbarian_warcries", 3)
    total_skill = re.search(
        r"(?<!\d)([4-6])\s*(?:标枪|陷阱|火系|冰系|电系|闪电)",
        title,
    )
    if total_skill:
        level = int(total_skill.group(1))
        if "标枪" in total_skill.group(0):
            skills["amazon_javelin"] = max(
                skills.get("amazon_javelin") or 0,
                min(3, level),
            )
        elif "陷阱" in total_skill.group(0):
            skills["assassin_traps"] = max(
                skills.get("assassin_traps") or 0,
                min(3, level),
            )
    kind = rules.item_type(base)
    skills, classes = rules.filter_hits(skills, classes, rules.allowed("weapon", category, kind), 3)
    staff = {r["key"]: staff[r["key"]] for r in staff_options(category, kind) if r["key"] in staff}
    sockets, task_sockets = _socket_info(title)
    values = _stat_values(title)
    reason = ""
    if SERVICE.search(title):
        result = "unrecognised", "标题属于代练或服务"
    elif BUNDLE.search(title):
        result = "bundle", "标题包含一对、多件或搭售"
    elif COMPLETED.search(title):
        result = "unrecognised", "标题描述的是成品"
    elif (
        category != "战吼武器"
        and base_type
        and base_type != category
    ):
        result = "unrecognised", f"底材属于{base_type}，不属于{category}"
    elif not values and not skills and not classes and not staff and sockets is None:
        result = "unrecognised", "没有识别出蓝色武器底材或词条"
    else:
        result = "candidate", reason
    return {
        "module": "blue_weapon", "category": category,
        "title": title, "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "", "shop_number": raw.get("shop_number") or "",
        "category_group": result[0], "reason": result[1],
        "base": base.get("name", ""), "base_code": base_code,
        "base_grade": base.get("grade", ""), "base_type": base_type,
        "form": "无形" if re.search(r"无形|ETH", title, re.I) else "有形",
        "sockets": sockets, "task_sockets": task_sockets,
        "values": values, "skills": skills, "classes": classes, "staff": staff,
    }


@dataclass(frozen=True)
class BlueWeaponCondition:
    key: str
    minimum: int
    maximum: int


@dataclass(frozen=True)
class BlueWeaponQuerySettings:
    category: str = "法球"
    form: str = ""
    base_code: str = ""
    sockets: int | None = None
    source: str = "live"
    conditions: tuple[BlueWeaponCondition, ...] = ()
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None


def evaluate_rows(raw_rows: list[dict], settings: BlueWeaponQuerySettings) -> dict:
    import item_capabilities as capabilities
    capability_family_codes = list([b["code"] for b in base_options(settings.category)])
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'blue', 'weapon')
    if settings.category not in CATEGORY_ORDER:
        raise ValueError("未知蓝色武器子类。")
    if len(settings.conditions) > 3:
        raise ValueError("蓝色武器最多只能组合2条词缀和1条底材技能。")
    seen = set()
    skill_count = 0
    staff_count = 0
    for condition in settings.conditions:
        definition = affix_definition(condition.key)
        if definition["kind"] != "stat":
            group = "底材技能" if definition["kind"] == "staff_skill" else "技能词条"
            if condition.key not in {r["key"] for r in affixes_for_category(group, settings.category, settings.base_code)}:
                raise ValueError("所选武器不能出现该技能。")
        if condition.key in seen:
            raise ValueError(f"词条重复：{definition['label']}")
        seen.add(condition.key)
        if definition["kind"] in {"skill_tab", "class_skill"}:
            skill_count += 1
        if definition["kind"] == "staff_skill":
            staff_count += 1
        if condition.minimum > condition.maximum:
            raise ValueError(f"{definition['label']}低值不能大于高值。")
        if condition.minimum < definition["minimum"] or condition.maximum > definition["maximum"]:
            raise ValueError(f"{definition['label']}范围超限。")
    if skill_count > 1:
        raise ValueError("技能树和职业全技能最多只能选择一项。")
    if staff_count > 1:
        raise ValueError("底材技能最多只能选择一个。")
    if len(settings.conditions) - staff_count > 2:
        raise ValueError("蓝色装备本身最多只能组合两条词缀。")
    groups = {"matched": [], "outside": [], "unknown": [], "unrecognised": [], "blind": [], "bundle": [], "over": []}
    for raw in raw_rows:
        row = standardize_listing(raw, settings.category)
        socket_info.enrich(row,raw,'category_group')
        if capabilities.union_socket_cap(capability_family_codes,'blue','weapon')==0:
            socket_info.non_socketable(row)
        capabilities.flag_impossible_row(row, 'category_group', capability_family_codes, 'blue', 'weapon')
        if row["category_group"] != "candidate":
            row["group"] = row["category_group"]
            groups[row["group"]].append(row)
            continue
        failed = False
        if settings.form and row["form"] != settings.form:
            row["group"]="outside";row["reason"]="形态不符合";failed=True
        if not failed and settings.base_code:
            if not row["base_code"]:
                row["group"] = "unknown"; row["reason"] = "没有写出底材"; failed = True
            elif row["base_code"] != settings.base_code:
                row["group"] = "outside"; row["reason"] = "不是指定底材"; failed = True
        if not failed and settings.sockets is not None:
            if row["sockets"] is None:
                row["group"] = "unknown"; row["reason"] = "没有写出孔数"; failed = True
            elif row["sockets"] != settings.sockets:
                row["group"] = "outside"; row["reason"] = "孔数不符合"; failed = True
        if failed:
            groups[row["group"]].append(row); continue
        for condition in settings.conditions:
            definition = affix_definition(condition.key)
            if definition["kind"] == "skill_tab":
                value = row["skills"].get(condition.key)
            elif definition["kind"] == "class_skill":
                value = row["classes"].get(condition.key)
            elif definition["kind"] == "staff_skill":
                value = row["staff"].get(condition.key)
            else:
                value = row["values"].get(condition.key)
            if value is None:
                row["group"] = "unknown"; row["reason"] = f"没有写出{definition['label']}"; failed = True; break
            if not condition.minimum <= value <= condition.maximum:
                row["group"] = "outside"; row["reason"] = f"{definition['label']} {value} 不在范围"; failed = True; break
        if failed:
            groups[row["group"]].append(row); continue
        row["group"] = "matched"; groups["matched"].append(row)
    for rows in groups.values():
        rows.sort(key=lambda row: float(row.get("price") or 0))
    return {
        "name": f"蓝色魔法武器 · {settings.category}",
        "route": f"DD373 魔法装备&饰品 · 武器 · {settings.category}",
        "pool_size": len(raw_rows), "groups": groups,
        "fetch_errors": [], "verification_required": False,
        "standardization": {
            "structured": sum(bool(r.get("base")) or bool(r.get("values")) or bool(r.get("skills")) or bool(r.get("staff")) for rows in groups.values() for r in rows),
            "counts": {"conflict": 0},
        },
    }


def search_terms(settings: BlueWeaponQuerySettings) -> tuple[str | None, ...]:
    if settings.conditions:
        definition = affix_definition(settings.conditions[0].key)
        if definition["kind"] == "skill_tab":
            return tuple(grand_charm_query.SKILL_SEARCH_TERMS.get(definition["key"], (definition["label"],)))
        if definition["kind"] == "class_skill":
            return (definition["aliases"][0],)
        if definition["kind"] == "staff_skill":
            if definition["key"] == "bo":
                return ("战斗命令", "BO")
            return tuple(definition.get("aliases") or (definition["label"],))[:2]
        return tuple(definition.get("aliases") or (definition["label"],))[:2]
    if settings.base_code:
        return ALIASES[settings.base_code][:2]
    if settings.category == "战吼武器":
        return ("战吼", "呐喊", "BO")
    return (settings.category,)


def _cookie_opener(cookie_header: str):
    def opener(request, timeout):
        if cookie_header:
            request.add_unredirected_header("Cookie", cookie_header)
        return urllib.request.urlopen(request, timeout=timeout)
    return opener


def fetch_pool(settings, progress=None, cancelled=None):
    if settings.source == "sample":
        path = ROOT / "runtime" / "charm-research" / "blue-weapon-market-nonseason.json"
        return json.loads(path.read_text(encoding="utf-8")).get("listings", []), [], False, ""
    realm = core.realm_for(
        settings.season or core.default_realm().season,
        settings.version or "术士君临",
        settings.mode or "普通",
    )
    channel = core.Dd373Channel(core.Fetcher(min_interval=0.8, timeout=30, ttl=300, cache_dir=core.LOCAL_CACHE, opener=_cookie_opener(settings.cookie_header)))
    rows, errors = {}, []
    terms = list(search_terms(settings))
    for index, term in enumerate(terms):
        page = 1
        while settings.max_pages is None or page <= settings.max_pages:
            if cancelled and cancelled():
                break
            if progress:
                progress(f"抓取蓝色武器 · {term or '完整分类'} 第 {page} 页…")
            try:
                result = channel.query(Query(kind="keyword" if term else "category", type_id=TYPE_ID, sub_type_id=SUB_TYPE_ID, realm=realm, keyword=term, page=page, order="price"))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{term or '完整分类'} 第 {page} 页：{exc}"); break
            if result.warning == core.WARNING_RATE_LIMITED:
                return list(rows.values()), errors + ["DD373 返回验证页"], True, result.request_url
            if result.warning == core.WARNING_PARSE_BROKEN:
                errors.append("页面结构无法识别"); break
            for item in result.listings:
                rows.setdefault(item.shop_number or item.title, {"title": item.title, "price": str(item.price_cny), "url": item.url, "shop_number": item.shop_number})
            if not result.has_more:
                break
            page += 1
        if (
            index == len(terms) - 1
            and term is not None
            and not rows
        ):
            terms.append(None)
    return list(rows.values()), errors, False, ""


def run_query(settings, progress=None, cancelled=None):
    import item_capabilities as capabilities
    capability_family_codes = list([b["code"] for b in base_options(settings.category)])
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'blue', 'weapon')
    evaluate_rows([], settings)
    raw, errors, verification, url = fetch_pool(settings, progress, cancelled)
    result = evaluate_rows(raw, settings)
    result["fetch_errors"] = errors
    result["verification_required"] = verification
    result["verification_url"] = url
    return result
