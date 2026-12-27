"""Presentation-only grouping for existing skill pools. Never expands a pool."""
from bow_query import STAFF_GROUPS
from claw_query import SKILL_TREES

GROUPS = (*STAFF_GROUPS, *SKILL_TREES,
    ("元素系", ("龙卷风","毁天灭地","飓风","火山爆")),
    ("变形系", ("狼怒","震波","饥饿","焰爪","猛槌")),
    ("召唤系", ("狼獾之心","召唤灰熊","复生骷髅法师","召唤物抗性","重生")),
    ("毒素与白骨系", ("剧毒新星","骨矛","骨魂","尸体爆炸","毒爆")),
    ("诅咒系", ("降低抗性","衰老","致命吸引")),
    ("战吼系", ("战斗命令","战斗命令 BO","战斗指挥","战斗指挥 BC","寻找物品","寻找物品 FI")),
    ("战斗技能", ("祝福之锤","天堂之拳","圣光弹")),
    ("攻击性灵气", ("专注",)),
    ("恶魔契约", ("束缚恶魔","红液沸腾","召唤污染魔","召唤污秽者")),
    ("邪术武装", ("邪术冲击",)),
    ("混沌秘法", ("深渊","瘴气锁链","烈焰波","强化之熵","末日")),
    ("待核候选", ("黑暗傀儡",)) ,
    # Warlock skill trees are filled from the confirmed pool separately.
)
GROUP_BY_NAME={name:group for group,names in GROUPS for name in names}

def group_for(name,key='',family_hint=''):
    """Fallback is an honest existing-candidate bucket, not a guessed game tree."""
    import white_specific_skills as specific
    if family_hint in specific.GROUPS:
        canonical=specific.canonical(family_hint,name)
        for tree,skills in specific.GROUPS[family_hint]:
            if canonical in skills:return tree
    for token,family in (('staff_skill:warlock_dagger:','warlock'),('staff_skill:warlock_book:','warlock'),
                         ('staff_skill:scepter:','paladin'),('staff_skill:barbarian_helm:','barbarian'),
                         ('staff_skill:druid:','druid'),('staff_skill:necro:','necromancer'),
                         ('staff_skill:necro_wand:','necromancer'),('wand:','necromancer'),
                         ('staff:','druid')):
        if token in key:
            canonical=specific.canonical(family,name)
            for tree,skills in specific.GROUPS[family]:
                if canonical in skills:return tree
    for family in specific.GROUPS:
        canonical=specific.canonical(family,name)
        if canonical:
            for tree,skills in specific.GROUPS[family]:
                if canonical in skills:return tree
    if name in GROUP_BY_NAME:return GROUP_BY_NAME[name]
    tail=key.rsplit(':',1)[-1]
    if tail in GROUP_BY_NAME:return GROUP_BY_NAME[tail]
    return "其他已收录技能"

def grouped_choices(choices):
    """[(display, data, group)] -> groups in stable first-occurrence order."""
    groups={}
    for label,data,group in choices:groups.setdefault(group,[]).append((label,data))
    return groups
