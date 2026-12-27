"""Blue magic circlet and general helmet query."""
from __future__ import annotations
import socket_evidence as socket_info

import affix_rules as rules

import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import blue_accessory_query
import barbarian_helm_query
import core
import druid_helm_query
import grand_charm_query
import helmet_query
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
TYPE_ID = "w7rwe3"
SUB_TYPE_ID = "4evq7f"
FAMILY_LABELS = {
    "circlet": "蓝色魔法头环",
    "general": "蓝色通用头盔",
    "barbarian": "蓝色野蛮人头盔",
    "druid": "蓝色德鲁伊头盔",
}
PAYLOAD = json.loads(
    (ROOT / "data" / "blue_helmet_affixes_v1.json").read_text(
        encoding="utf-8"
    )
)
AFFIXES = tuple(PAYLOAD["affixes"])
CIRCLET_BASES = (
    {
        "code": "ci0",
        "name": "头环",
        "grade": "普通",
        "max_sockets": 2,
        "aliases": ("头环", "头饰", "Circlet"),
    },
    {
        "code": "ci1",
        "name": "头冠",
        "grade": "扩展",
        "max_sockets": 2,
        "aliases": ("头冠", "宝冠", "Coronet"),
    },
    {
        "code": "ci2",
        "name": "冠冕",
        "grade": "精华",
        "max_sockets": 3,
        "aliases": ("冠冕", "三重冠", "Tiara"),
    },
    {
        "code": "ci3",
        "name": "权冠",
        "grade": "精华",
        "max_sockets": 3,
        "aliases": ("权冠", "Diadem"),
    },
)
_helmet_payload = json.loads(
    (ROOT / "data" / "helmet_elite_bases_v1.json").read_text(
        encoding="utf-8"
    )
)
GENERAL_BASES = tuple(
    {
        **base,
        "aliases": tuple(dict.fromkeys((
            *base["aliases"],
            *helmet_query.EXTRA_ALIASES.get(base["code"], ()),
        ))),
    }
    for base in _helmet_payload["items"]
    if base["code"] != "ci3"
)
BASES = {
    "circlet": CIRCLET_BASES,
    "general": GENERAL_BASES,
    "barbarian": tuple(barbarian_helm_query.BASES),
    "druid": tuple(druid_helm_query.BASES),
}
BASE_BY_FAMILY_CODE = {
    family: {base["code"]: base for base in bases}
    for family, bases in BASES.items()
}
STAT_GROUPS = {
    "circlet": {
        "核心词条": ("fcr", "frw", "life", "all_resistance"),
        "属性与战斗": (
            "mana", "energy", "strength", "dexterity",
            "life_steal", "mana_steal",
        ),
        "其他词条": (
            "magic_find", "gold_find", "damage_reduction",
            "magic_damage_reduction", "poison_length_reduction",
            "requirements_reduction", "fire_resistance",
            "cold_resistance", "lightning_resistance",
            "poison_resistance",
        ),
    },
    "general": {
        "核心词条": ("life", "energy", "requirements_reduction"),
        "减伤与抗性": (
            "damage_reduction", "magic_damage_reduction",
            "poison_length_reduction", "poison_resistance",
        ),
        "其他词条": ("mana", "strength"),
    },
}
for _family in ("barbarian", "druid"):
    STAT_GROUPS[_family] = STAT_GROUPS["general"]
CATEGORY_ORDER = {
    "circlet": ("技能树", "职业全技能", *STAT_GROUPS["circlet"]),
    "general": ("职业技能", *STAT_GROUPS["general"]),
    "barbarian": (
        "职业技能", "底材技能", *STAT_GROUPS["barbarian"],
    ),
    "druid": (
        "职业技能", "底材技能", *STAT_GROUPS["druid"],
    ),
}
CLASS_SKILL_KEYS = {
    "general": tuple(sorted(rules.HELM)),
    "barbarian": (
        "barbarian",
        "barbarian_combat",
        "barbarian_masteries",
        "barbarian_warcries",
    ),
    "druid": (
        "druid",
        "druid_summon",
        "druid_shape",
        "druid_elemental",
    ),
}
import white_specific_skills as specific
STAFF_SKILLS = {
    "barbarian": (
        {
            "key": "bo",
            "label": "战斗命令 BO",
            "minimum": 0,
            "maximum": 3,
        },
        {
            "key": "bc",
            "label": "战斗指挥 BC",
            "minimum": 0,
            "maximum": 3,
        },
        {
            "key": "fi",
            "label": "寻找物品 FI",
            "minimum": 0,
            "maximum": 3,
        },
    )+tuple({"key":f"staff:{name}", "label":name, "minimum":0, "maximum":3}
           for name in specific.names("barbarian") if name not in {"战斗命令","战斗指挥","寻找物品"}),
    "druid": tuple({
        "key": f"staff:{name}",
        "label": name,
        "minimum": 0,
        "maximum": 3,
    } for name in druid_helm_query.CANDIDATE_NAMES),
}
PRIMARY_SEARCH_TERMS = {
    "fcr": ("FCR", "施法", "快速施法"),
    "frw": ("高跑", "FRW", "跑速"),
    "life": ("生命",),
    "mana": ("法力", "Mana"),
    "energy": ("精力", "能量", "ENR"),
    "strength": ("力量", "STR"),
    "dexterity": ("敏捷", "DEX"),
    "all_resistance": ("全抗", "所有抗性"),
    "fire_resistance": ("火抗", "火焰抗性", "FR"),
    "cold_resistance": ("冰抗", "冰霜抗性", "CR"),
    "lightning_resistance": ("电抗", "闪电抗性", "LR"),
    "poison_resistance": ("毒抗", "毒素抗性", "PR"),
    "magic_find": ("MF", "打宝"),
    "gold_find": ("打钱", "金币", "EG"),
    "life_steal": ("吸血", "LL"),
    "mana_steal": ("吸蓝", "LM"),
    "damage_reduction": ("物免", "DR"),
    "magic_damage_reduction": ("魔法伤害降低", "MDR"),
    "poison_length_reduction": ("毒缩", "PLR"),
    "requirements_reduction": ("减需", "需求降低"),
}
SPACE = re.compile(r"\s+")
BUNDLE = re.compile(
    r"送|赠|打包|任选|自选|随便挑|买一送一|"
    r"(?:[1-9]\d+|[2-9]|[两二三四五六七八九十百千]+)\s*"
    r"(?:件|套|个|页)|"
    r"拍\s*(?:[1-9一二三四五六七八九十])\s*发\s*"
    r"(?:[2-9二三四五六七八九十]|多)"
)
SERVICE = re.compile(r"代练|代做|教学|教程|陪玩", re.I)
BLIND = re.compile(r"未鉴定|未辨识|未辩识|盲盒|随机发", re.I)
COMPLETED = re.compile(r"成品|已完成|做好的|精神|谜团|知识|梦境|闪烁火焰")
SOCKET_NUMBER = r"[0-9一二三四五六七八九]"
ACTUAL_SOCKET = re.compile(
    rf"(?<!\d)({SOCKET_NUMBER})\s*(?:孔|镶孔)|"
    rf"({SOCKET_NUMBER})\s*S(?![A-Za-z0-9])",
    re.I,
)
TASK_SOCKET = re.compile(
    rf"(?:可|能|任务|铁匠|拉苏克|自己)?(?:拍去|去)?\s*"
    rf"(?:打孔|开孔|堵孔|赌孔|赌)\s*[:：]?\s*"
    rf"({SOCKET_NUMBER})\s*(?:孔|S)",
    re.I,
)
CIRCLET_HINT = re.compile(r"头环|头饰|头冠|宝冠|三重冠|冠冕|权冠|宝冠")
GENERAL_CLASS_HINT = re.compile(r"塔盔|恶魔面甲|恶魔头|白骨面甲|骸骨面具")
SET_HINT = re.compile(
    r"塔拉夏|霍拉松|娜塔亚|马维娜|格瑞斯华尔德|军帽|谐角之冠|"
    r"基拉|安达利尔|夜翼|狮鹫|岁月|盗贼|吉永|手掌的安置",
    re.I,
)
CLASS_BASE_ALIASES = tuple(dict.fromkeys(
    alias
    for base in (*barbarian_helm_query.BASES, *druid_helm_query.BASES)
    for alias in base["aliases"]
    if len(alias) >= 2
))
CLASS_HELMET_HINT = re.compile(
    "|".join(map(re.escape, CLASS_BASE_ALIASES))
    + r"|飞机头|娃娃头|5BO头|5波头|BO头"
)


def family_label(family: str) -> str:
    try:
        return FAMILY_LABELS[family]
    except KeyError as exc:
        raise ValueError(f"未知蓝色头盔类别：{family}") from exc


def _number(value: str | None) -> int | None:
    if value is None:
        return None
    if value.isdigit():
        return int(value)
    if value == "两":
        return 2
    return "一二三四五六七八九".index(value) + 1


def _match_bases(title: str, family: str) -> list[str]:
    matches = []
    for code, base in BASE_BY_FAMILY_CODE[family].items():
        positions = [
            title.find(alias)
            for alias in base["aliases"]
            if alias.casefold() in title.casefold()
        ]
        if positions:
            matches.append((min(positions), code))
    return [code for _position, code in sorted(matches)]


def _socket_info(
    title: str,
) -> tuple[int | None, int | None, str]:
    task_values = [
        value
        for match in TASK_SOCKET.finditer(title)
        for value in [_number(match.group(1))]
        if value in {1, 2}
    ]
    title_without_task = TASK_SOCKET.sub(" ", title)
    values = [
        value
        for match in ACTUAL_SOCKET.finditer(title_without_task)
        for value in [_number(next(
            (part for part in match.groups() if part is not None),
            None,
        ))]
        if value is not None
    ]
    if values:
        current = max(values)
        return current, None, "written"
    if re.search(
        r"无孔|未打孔|未开孔|未堵孔|未赌孔|可赌孔",
        title,
    ):
        return 0, max(task_values) if task_values else None, "task"
    if task_values:
        return 0, max(task_values), "task"
    if re.search(r"珠宝匠", title):
        return 3, None, "jeweler"
    return None, None, ""


def _unique_hits(title: str) -> bool:
    for row in core.ITEMS:
        if row["slot"] != "头盔":
            continue
        terms = (
            row["name"],
            row.get("canonical_name") or "",
            *(row.get("search") or "").split(","),
        )
        if any(len(term.strip()) >= 2 and term.strip() in title for term in terms):
            return True
    return False


def _stat_definition(row: dict, family: str) -> dict:
    range_family = family if family in row["ranges"] else "general"
    if range_family not in row["ranges"]:
        raise ValueError(f"{row['label']}不能出现在{family_label(family)}")
    minimum, maximum = row["ranges"][range_family]
    return {
        **row,
        "kind": "stat",
        "minimum": minimum,
        "maximum": maximum,
    }


def _labelled_number(
    title: str,
    aliases: tuple[str, ...],
    *,
    allow_label_first: bool = True,
) -> int | None:
    rendered = []
    for alias in aliases:
        escaped = re.escape(alias)
        if re.search(r"[A-Za-z]", alias):
            escaped = rf"(?<![A-Za-z]){escaped}(?![A-Za-z])"
        rendered.append(escaped)
    labels = "|".join(rendered)
    patterns = [
        rf"(?<!\d)(\d{{1,3}})\s*[%％]?\s*满?\s*(?:{labels})"
        rf"(?!(?:恢复|转|于))",
    ]
    if allow_label_first:
        patterns.append(
            rf"(?:{labels})\s*[:：+]?\s*(\d{{1,3}})(?!\d)"
        )
    for pattern in patterns:
        match = re.search(pattern, title, re.I)
        if match:
            return int(match.group(1))
    return None


def _stat_values(title: str, family: str) -> dict[str, int]:
    values = {}
    for row in AFFIXES:
        if family not in row["ranges"] or row["key"] == "sockets":
            continue
        value = _labelled_number(
            title,
            tuple(row.get("aliases") or (row["label"],)),
            allow_label_first=row["key"] != "life",
        )
        definition = _stat_definition(row, family)
        if (
            value is not None
            and definition["minimum"] <= value <= definition["maximum"]
        ):
            values[row["key"]] = value
    return values


def _family_skill_hits(title: str, family: str) -> dict[str, int | None]:
    if family not in CLASS_SKILL_KEYS:
        return {}
    folded = title.casefold()
    hits = {}
    for key in CLASS_SKILL_KEYS[family]:
        if key not in blue_accessory_query.SKILL_BY_KEY:
            continue
        row = blue_accessory_query.SKILL_BY_KEY[key]
        for alias in row["aliases"]:
            if alias.casefold() in folded:
                hits[key] = blue_accessory_query._skill_level(title, alias)
                break
    if family == "druid" and "druid_summon" not in hits:
        summon = blue_accessory_query._skill_level(title, "召唤")
        if summon is not None:
            hits["druid_summon"] = summon
    return hits


def _family_class_hits(title: str, family: str) -> dict[str, int | None]:
    if family not in {"barbarian", "druid"}:
        return {}
    return {
        key: value
        for key, value in blue_accessory_query._class_hits(title).items()
        if key == family
    }


def _staff_values(title: str, family: str) -> dict[str, int]:
    result = {}
    if family == "barbarian":
        bo = barbarian_helm_query._skill_level(
            barbarian_helm_query.BO_PATTERN, title
        )
        if bo != 3 and re.search(r"(?:5|五)\s*(?:BO|波头|波)", title, re.I):
            bo = 3
        for key, value in (
            ("bo", bo),
            ("bc", barbarian_helm_query._skill_level(
                barbarian_helm_query.BC_PATTERN, title
            )),
            ("fi", barbarian_helm_query._skill_level(
                barbarian_helm_query.FI_PATTERN, title
            )),
        ):
            if value is not None:
                result[key] = value
    elif family == "druid":
        for name,value in specific.levels("druid",title).items():
            result[f"staff:{name}"] = value
    if family == "barbarian":
        for name,value in specific.levels("barbarian",title).items():
            key={"战斗命令":"bo","战斗指挥":"bc","寻找物品":"fi"}.get(name,f"staff:{name}")
            if key not in result or key not in {"bo","bc","fi"}:
                result[key]=value
    return result


def affix_definition(key: str, family: str) -> dict:
    if family in STAFF_SKILLS:
        for row in STAFF_SKILLS[family]:
            if row["key"] == key:
                return {**row, "kind": "staff_skill", "skill_family":family}
    if key in blue_accessory_query.SKILL_BY_KEY:
        allowed = (
            (family == "circlet" and key in rules.CIRCLET)
            or (
                family in CLASS_SKILL_KEYS
                and key in CLASS_SKILL_KEYS[family]
            )
        )
        if not allowed:
            raise ValueError("当前头盔类别不能选择该技能树。")
        return {
            **blue_accessory_query.SKILL_BY_KEY[key],
            "kind": "skill_tab",
            "minimum": 1,
            "maximum": 3,
        }
    if key in blue_accessory_query.CLASS_BY_KEY:
        if not (
            family == "circlet"
            or (family in CLASS_SKILL_KEYS and key == family)
        ):
            raise ValueError("当前头盔类别不能选择该职业全技能。")
        return blue_accessory_query.CLASS_BY_KEY[key]
    for row in AFFIXES:
        if row["key"] == key and family in row["ranges"]:
            return _stat_definition(row, family)
    raise ValueError(f"未知蓝色头盔词条：{family}/{key}")


def affixes_for_category(family: str, category: str) -> tuple[dict, ...]:
    if category == "底材技能":
        return tuple({**row,"skill_family":family} for row in STAFF_SKILLS.get(family, ()))
    if category == "职业技能":
        if family not in CLASS_SKILL_KEYS:
            return ()
        rows = []
        for key in CLASS_SKILL_KEYS[family]:
            if key in blue_accessory_query.CLASS_BY_KEY:
                rows.append(blue_accessory_query.CLASS_BY_KEY[key])
            else:
                rows.append({
                    **blue_accessory_query.SKILL_BY_KEY[key],
                    "kind": "skill_tab",
                    "minimum": 1,
                    "maximum": 3,
                })
        return tuple(rows)
    if category == "技能树":
        if family != "circlet":
            return ()
        return tuple({
            **row,
            "kind": "skill_tab",
            "minimum": 1,
            "maximum": 3,
        } for row in blue_accessory_query.SKILL_TABS if row["key"] in rules.CIRCLET)
    if category == "职业全技能":
        if family != "circlet":
            return ()
        return tuple(
            blue_accessory_query.CLASS_BY_KEY[row["key"]]
            for row in blue_accessory_query.CLASS_SKILLS
        )
    return tuple(
        _stat_definition(row, family)
        for key in STAT_GROUPS[family].get(category, ())
        for row in AFFIXES
        if row["key"] == key and family in row["ranges"]
    )


def base_options(family: str) -> tuple[dict, ...]:
    return BASES[family]


def standardize_listing(raw: dict, family: str) -> dict:
    title = raw.get("title") or ""
    bases = _match_bases(title, family)
    base_code = bases[0] if len(bases) == 1 else ""
    base = BASE_BY_FAMILY_CODE[family].get(base_code, {})
    sockets, task_sockets, socket_source = _socket_info(title)
    values = _stat_values(title, family)
    if family == "circlet":
        skills = {k:v for k,v in blue_accessory_query._skill_hits(title).items() if k in rules.CIRCLET}
        classes = blue_accessory_query._class_hits(title)
        staff = {}
    elif family == "general":
        skills = _family_skill_hits(title, family)
        classes, staff = {}, {}
    elif family in {"barbarian", "druid"}:
        skill_title = title
        if family == "barbarian":
            skill_title = re.sub(
                r"战斗命令|战斗号令|BO|战斗指挥|BC|寻找物品|FI",
                " ",
                skill_title,
                flags=re.I,
            )
        else:
            skill_title = re.sub(
                druid_helm_query.ALIAS_PATTERN,
                " ",
                skill_title,
                flags=re.I,
            )
        skills = _family_skill_hits(skill_title, family)
        classes = _family_class_hits(title, family)
        staff = _staff_values(title, family)
        total_bo = re.search(
            r"(?<!\d)([4-6])\s*(?:BO|波头|波)",
            title,
            re.I,
        )
        if family == "barbarian" and total_bo:
            total_level = int(total_bo.group(1))
            staff["bo"] = 3
            if "barbarian_warcries" not in skills:
                skills["barbarian_warcries"] = total_level - 3
        for key in ("bo", "bc", "fi"):
            if key in staff:
                staff[key] = min(staff[key], 3)
        if (
            family == "barbarian"
            and staff.get("bo") == 3
            and "barbarian_warcries" not in skills
            and re.search(r"(?:5|五)\s*(?:BO|波)", title, re.I)
        ):
            skills["barbarian_warcries"] = 2
    else:
        skills = {}
        classes = {}
        staff = {}
    category = "candidate"
    reason = ""
    if SERVICE.search(title):
        category = "unrecognised"
        reason = "标题属于代练或服务"
    elif SET_HINT.search(title) or _unique_hits(title):
        category = "unrecognised"
        reason = "这是暗金或套装头盔"
    elif BUNDLE.search(title):
        category = "bundle"
        reason = "标题包含多件、赠送、自选或整套"
    elif BLIND.search(title):
        category = "blind"
        reason = "未鉴定或随机发货"
    elif COMPLETED.search(title):
        category = "unrecognised"
        reason = "标题描述的是成品符文之语"
    elif (
        family in {"circlet", "general"}
        and CLASS_HELMET_HINT.search(title)
    ):
        category = "unrecognised"
        reason = "这是野蛮人或德鲁伊专属头盔，当前另行处理"
    elif family == "circlet" and GENERAL_CLASS_HINT.search(title):
        category = "unrecognised"
        reason = "这是通用头盔，不属于头环"
    elif family == "general" and CIRCLET_HINT.search(title):
        category = "unrecognised"
        reason = "这是头环，不属于通用头盔"
    elif (
        not base
        and not values
        and not skills
        and not classes
        and not staff
        and sockets is None
    ):
        category = "unrecognised"
        reason = "没有识别出蓝色头盔底材或词条"
    return {
        "module": "blue_helmet",
        "family": family,
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "base": base.get("name", ""),
        "base_code": base_code,
        "base_grade": base.get("grade", ""),
        "form": "无形" if re.search(r"无形|ETH", title, re.I) else "有形",
        "sockets": sockets,
        "task_sockets": task_sockets,
        "socket_source": socket_source,
        "values": values,
        "skills": skills,
        "classes": classes,
        "staff": staff,
    }


@dataclass(frozen=True)
class BlueHelmetCondition:
    key: str
    minimum: int
    maximum: int


@dataclass(frozen=True)
class BlueHelmetQuerySettings:
    family: str = "circlet"
    base_code: str = ""
    form: str = ""
    sockets: int | None = None
    source: str = "live"
    conditions: tuple[BlueHelmetCondition, ...] = ()
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None


def evaluate_rows(
    raw_rows: list[dict],
    settings: BlueHelmetQuerySettings,
) -> dict:
    import item_capabilities as capabilities
    capability_family_codes = list([b["code"] for b in BASES.get(settings.family,())])
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'blue', '')
    if settings.family not in FAMILY_LABELS:
        raise ValueError(f"未知蓝色头盔类别：{settings.family}")
    if len(settings.conditions) > 2:
        raise ValueError("蓝色魔法头盔最多只能组合2条词缀。")
    seen = set()
    skill_count = 0
    for condition in settings.conditions:
        definition = affix_definition(condition.key, settings.family)
        if condition.key in seen:
            raise ValueError(f"词条重复：{definition['label']}")
        seen.add(condition.key)
        if definition["kind"] in {"skill_tab", "class_skill"}:
            skill_count += 1
        if condition.minimum > condition.maximum:
            raise ValueError(f"{definition['label']}低值不能大于高值。")
        if (
            condition.minimum < definition["minimum"]
            or condition.maximum > definition["maximum"]
        ):
            raise ValueError(
                f"{definition['label']}范围必须在"
                f"{definition['minimum']}–{definition['maximum']}之间。"
            )
    if skill_count > 1:
        raise ValueError("技能树和职业全技能最多只能选择一项。")
    groups = {
        "matched": [], "outside": [], "unknown": [],
        "unrecognised": [], "blind": [], "bundle": [], "over": [],
    }
    for raw in raw_rows:
        row = standardize_listing(raw, settings.family)
        socket_info.enrich(row,raw,'category')
        capabilities.flag_impossible_row(row, 'category', capability_family_codes, 'blue', '')
        if row["category"] != "candidate":
            row["group"] = row["category"]
            groups[row["category"]].append(row)
            continue
        failed = False
        if settings.form and row["form"] != settings.form:
            row["group"] = "outside"
            row["reason"] = "形态不符合"
            failed = True
        if not failed and settings.base_code:
            if not row["base_code"]:
                row["group"] = "unknown"
                row["reason"] = "没有识别出底材"
                groups["unknown"].append(row)
                failed = True
            elif row["base_code"] != settings.base_code:
                row["group"] = "outside"
                row["reason"] = "不是指定底材"
                groups["outside"].append(row)
                failed = True
        if not failed and settings.sockets is not None:
            if row["sockets"] is None:
                row["group"] = "unknown"
                row["reason"] = "没有写出孔数"
                groups["unknown"].append(row)
                failed = True
            elif row["sockets"] != settings.sockets:
                row["group"] = "outside"
                row["reason"] = "孔数不符合"
                groups["outside"].append(row)
                failed = True
        if failed:
            continue
        for condition in settings.conditions:
            definition = affix_definition(condition.key, settings.family)
            if definition["kind"] == "skill_tab":
                value = row["skills"].get(condition.key)
            elif definition["kind"] == "class_skill":
                value = row["classes"].get(condition.key)
            elif definition["kind"] == "staff_skill":
                value = row["staff"].get(condition.key)
            else:
                value = row["values"].get(condition.key)
            if value is None:
                row["group"] = "unknown"
                row["reason"] = f"没有写出{definition['label']}"
                groups["unknown"].append(row)
                failed = True
                break
            if not condition.minimum <= value <= condition.maximum:
                row["group"] = "outside"
                row["reason"] = (
                    f"{definition['label']} {value} 不在 "
                    f"{condition.minimum}–{condition.maximum}"
                )
                groups["outside"].append(row)
                failed = True
                break
        if failed:
            continue
        row["group"] = "matched"
        groups["matched"].append(row)
    for rows in groups.values():
        rows.sort(key=lambda row: float(row.get("price") or 0))
    return {
        "name": family_label(settings.family),
        "route": "DD373 魔法装备&饰品 · 头盔",
        "pool_size": len(raw_rows),
        "groups": groups,
        "fetch_errors": [],
        "verification_required": False,
        "standardization": {
            "structured": sum(
                bool(row.get("base"))
                or bool(row.get("values"))
                or bool(row.get("skills"))
                or bool(row.get("classes"))
                or bool(row.get("staff"))
                or row.get("sockets") is not None
                for rows in groups.values()
                for row in rows
            ),
            "counts": {"conflict": 0},
        },
    }


def search_terms(settings: BlueHelmetQuerySettings) -> tuple[str | None, ...]:
    if settings.conditions:
        definition = affix_definition(
            settings.conditions[0].key,
            settings.family,
        )
        if definition["kind"] == "skill_tab":
            return tuple(
                grand_charm_query.SKILL_SEARCH_TERMS.get(
                    definition["key"],
                    (definition["label"],),
                )
            )
        if definition["kind"] == "class_skill":
            return tuple(definition["aliases"][:1])
        if definition["kind"] == "staff_skill":
            if definition["key"] == "bo":
                return ("战斗命令", "BO")
            if definition["key"] == "bc":
                return ("战斗指挥", "BC")
            if definition["key"] == "fi":
                return ("寻找物品", "FI")
            return (definition["label"],)
        return PRIMARY_SEARCH_TERMS.get(
            definition["key"],
            tuple(definition.get("aliases") or (definition["label"],))[:2],
        )
    if settings.base_code:
        base = BASE_BY_FAMILY_CODE[settings.family][settings.base_code]
        return tuple(base["aliases"][:2])
    return (None,)


def _cookie_opener(cookie_header: str):
    def opener(request, timeout):
        if cookie_header:
            request.add_unredirected_header("Cookie", cookie_header)
        return urllib.request.urlopen(request, timeout=timeout)
    return opener


def fetch_pool(
    settings: BlueHelmetQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        path = (
            ROOT / "runtime" / "charm-research"
            / "blue-helmet-market-nonseason.json"
        )
        return (
            json.loads(path.read_text(encoding="utf-8")).get("listings", []),
            [], False, "",
        )
    realm = core.realm_for(
        settings.season or core.default_realm().season,
        settings.version or "术士君临",
        settings.mode or "普通",
    )
    channel = core.Dd373Channel(core.Fetcher(
        min_interval=0.8, timeout=30, ttl=300,
        cache_dir=core.LOCAL_CACHE,
        opener=_cookie_opener(settings.cookie_header),
    ))
    rows: dict[str, dict] = {}
    errors = []
    terms = list(search_terms(settings))
    for index, term in enumerate(terms):
        page = 1
        while settings.max_pages is None or page <= settings.max_pages:
            if cancelled and cancelled():
                break
            if progress:
                progress(
                    f"抓取{family_label(settings.family)} · "
                    f"{term or '完整分类'} 第 {page} 页…"
                )
            try:
                result = channel.query(Query(
                    kind="keyword" if term else "category",
                    type_id=TYPE_ID,
                    sub_type_id=SUB_TYPE_ID,
                    realm=realm,
                    keyword=term,
                    page=page,
                    order="price",
                ))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{term or '完整分类'} 第 {page} 页：{exc}")
                break
            if result.warning == core.WARNING_RATE_LIMITED:
                errors.append("DD373 返回了人机验证/WAF 页面")
                return list(rows.values()), errors, True, result.request_url
            if result.warning == core.WARNING_PARSE_BROKEN:
                errors.append(f"{term or '完整分类'}：页面结构无法识别")
                break
            for listing in result.listings:
                rows.setdefault(listing.shop_number or listing.title, {
                    "title": listing.title,
                    "price": str(listing.price_cny),
                    "url": listing.url,
                    "shop_number": listing.shop_number,
                })
            if not result.has_more:
                break
            page += 1
        if index == len(terms) - 1 and term is not None and not rows:
            terms.append(None)
    return list(rows.values()), errors, False, ""


def run_query(
    settings: BlueHelmetQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    import item_capabilities as capabilities
    capability_family_codes = list([b["code"] for b in BASES.get(settings.family,())])
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'blue', '')
    evaluate_rows([], settings)
    raw, errors, verification, verification_url = fetch_pool(
        settings, progress, cancelled
    )
    result = evaluate_rows(raw, settings)
    result["fetch_errors"] = errors
    result["verification_required"] = verification
    result["verification_url"] = verification_url
    return result
