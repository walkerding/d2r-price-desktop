"""Special random-skill pools for unique items."""
from __future__ import annotations
import market_skill_aliases as market

import re


# Ormus' Robes chooses one of 25 Sorceress skills at +3. The five
# level-30 skills, Hydra, and the three masteries never enter this pool.
ORMUS_SKILLS = (
    ("火焰弹", ("火焰弹", "火弹")),
    ("温暖", ("温暖", "暖气")),
    ("电荷弹", ("电荷弹", "电能弹", "电球", "充能弹")),
    ("冰弹", ("冰弹",)),
    ("冰封装甲", ("冰封装甲", "冰甲")),
    ("地狱火", ("地狱火", "炼狱火")),
    ("静电力场", ("静电力场", "静电")),
    ("心灵传动", ("心灵传动",)),
    ("冰霜新星", ("冰霜新星", "霜之新星")),
    ("冰球爆", ("冰球爆", "冰爆术", "冰爆")),
    ("烈焰之径", ("烈焰之径", "炽烈之径", "火径")),
    ("火球", ("火球术", "火球")),
    ("新星", ("闪电新星", "电新星", "新星")),
    ("闪电", ("闪电术", "直流电", "闪电")),
    ("碎冰甲", ("碎冰甲",)),
    ("火墙", ("火焰墙", "火墙")),
    ("附魔", ("火焰强化", "强化火焰", "附魔", "QH")),
    ("连锁闪电", ("连锁闪电", "连锁电")),
    ("传送", ("传送术", "传送")),
    ("冰尖柱", ("冰尖柱", "冰尖")),
    ("陨石", ("陨石术", "陨石")),
    ("雷云风暴", ("雷云风暴", "雷电风暴", "雷暴术")),
    ("能量护盾", ("能量护盾", "能量盾", "蛋")),
    ("暴风雪", ("暴风雪",)),
    ("冰棱甲", ("冰棱甲", "寒冰甲")),
)
ORMUS_SKILLS=market.merge_rows("sorceress",ORMUS_SKILLS)
ORMUS_SKILL_NAMES = frozenset(name for name, _aliases in ORMUS_SKILLS)
ORMUS_EXCLUDED_SKILLS = (
    "火焰精通",
    "冰冷精通",
    "闪电精通",
    "多头蛇",
    "冰封球",
)
ORMUS_SKILL_GROUPS = {
    "冰系": (
        "冰弹",
        "冰封装甲",
        "冰霜新星",
        "冰球爆",
        "碎冰甲",
        "冰尖柱",
        "暴风雪",
        "冰棱甲",
    ),
    "火系": (
        "火焰弹",
        "温暖",
        "地狱火",
        "烈焰之径",
        "火球",
        "火墙",
        "附魔",
        "陨石",
    ),
    "电系": (
        "电荷弹",
        "静电力场",
        "心灵传动",
        "新星",
        "闪电",
        "连锁闪电",
        "传送",
        "雷云风暴",
        "能量护盾",
    ),
}
ORMUS_GROUP_BY_SKILL = {
    skill: group
    for group, skills in ORMUS_SKILL_GROUPS.items()
    for skill in skills
}


def ormus_skill_group() -> dict:
    by_name = dict(ORMUS_SKILLS)
    return {
        "title": "随机法师技能（+3）",
        "options": [
            {
                "text": name,
                "display": f"+3 {name}",
                "name": name,
                "group": group,
                "minimum": 3,
                "maximum": 3,
                "default": False,
            }
            for group, skills in ORMUS_SKILL_GROUPS.items()
            for name in skills
            if name in by_name
        ],
    }


def _ormus_skill_matches(title: str) -> tuple[list[tuple[int,int,str]],list[str]]:
    searchable=title
    for excluded in ORMUS_EXCLUDED_SKILLS:searchable=searchable.replace(excluded,'\0'*len(excluded))
    matches=[(lo,hi,n) for lo,hi,n,v in market.spans(dict(ORMUS_SKILLS),searchable) if v==3]
    # Historical Ormus listing convention: when an explicit separate valid
    # lightning damage roll is present, "+3闪电技能伤害" has been accepted as
    # the +3 Lightning selection. Do not extend this exception to plain
    # "3闪电伤害", percentages, other qualities, or other skills.
    if not matches and re.search(r"(?<![0-9])1[0-5]\s*%?\s*电伤",searchable):
        legacy=re.search(r"[+＋]\s*3\s*闪电技能伤害(?![0-9%％])",searchable)
        if legacy:
            matches=[(legacy.start(),legacy.end(),"闪电")]
    return matches,list(dict.fromkeys(n for _,_,n in matches))


def ormus_random_skill(title: str) -> str | None:
    """Return the single explicit +3 Sorceress skill, if it is unambiguous."""
    _matches, names = _ormus_skill_matches(title)
    return names[0] if len(names) == 1 else None


def mask_ormus_random_skill(title: str) -> str:
    """Mask an already identified +3 skill before parsing normal item values."""
    matches, names = _ormus_skill_matches(title)
    if len(names) != 1:
        return title
    characters = list(title)
    for start, end, _name in matches:
        characters[start:end] = " " * (end - start)
    return "".join(characters)
