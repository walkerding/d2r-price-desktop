"""Grouped innate skill terms with exact title aliases; ambiguous levels remain unknown."""
import market_skill_aliases as market
import re,json
from pathlib import Path
GROUPS={
'warlock':(('恶魔契约',tuple('恶魔精通 召唤羊头人 血誓 死亡印记 召唤污染魔 红液沸腾 召唤污秽者 暴食 吞噬 束缚恶魔'.split())),('邪术武装',('悬浮精通','咒术: 灾祸','劈斩','回响打击','咒术: 净化','飞刃传形','会心守御','邪术冲击','咒术: 吸取','镜影锋刃')),('混沌秘法',('瘴气弹','火焰之环','符徽: 迟缓','符徽: 怨恨','瘴气锁链','烈焰波','符徽: 死亡','强化之熵','末日','深渊'))),
'paladin':(('战斗技能',tuple('牺牲 盾击 圣光弹 热忱 冲锋 复仇 祝福之锤 圣光转化 圣盾术 天堂之拳'.split())),('攻击性灵气',tuple('力量 神圣之火 荆棘 祝福瞄准 专注 神圣之冰 神圣之雷 庇护之光 狂热 定罪'.split())),('防御性灵气',tuple('祈祷 抗火 反抗 抗冰 净化 抗雷 精力 冥思 救赎 拯救'.split()))),
'barbarian':(('战斗技能',tuple('猛击 跳斩 双手挥击 击昏 双手投掷 腾空斩 专注 狂乱 旋风斩 狂战士'.split())),('战斗精通',tuple('刀剑精通 斧类精通 锤类精通 长柄精通 投掷精通 长矛精通 增强耐力 钢铁之肤 增强速度 自然抗性'.split())),('呐喊技能',tuple('狂嗥 寻药 嘲讽 大吼 寻找物品 战嗥 战斗命令 骇物阻吓 怒嗥 战斗指挥'.split()))),}
ALIASES={'warlock':{'红液沸腾':('鲜血沸腾',),'末日':('末日浩劫',)},'paladin':{'祝福之锤':('祝福锤','锤子','BH'),'专注':('专注光环','CONC'),'天堂之拳':('天堂之泉','天拳','天堂拳','FOH'),'圣光弹':('圣光球',)},'barbarian':{'战斗命令':('战斗号令','战争命令','BO','波'),'战斗指挥':('战争指挥','BC'),'寻找物品':('寻物技能','寻物','FI'),'增强速度':('加快速度','速度提升','加速'),'旋风斩':('旋风',),'专注':('专心',),'钢铁之肤':('铁布衫',),'自然抗性':('自然抵抗',),'增强耐力':('增加耐力',),'寻药':('寻找药水',),'刀剑精通':('剑精通',),'斧类精通':('斧精通',),'锤类精通':('钉头锤精通',)}}
path=Path(__file__).resolve().parent/'data'/'warlock_book_skill_candidates_v1.json'
for item in json.loads(path.read_text(encoding='utf-8'))['items']:
    n=item['name'];ALIASES['warlock'][n]=tuple(dict.fromkeys((*ALIASES['warlock'].get(n,()),*item.get('aliases',()))))
ALIASES['paladin']['力量']=('力量技能','力量光环','Might')
ALIASES['paladin']['精力']=('精力技能','精力光环','Vigor')
for n,a in [('战斗命令','战斗命令 BO'),('战斗指挥','战斗指挥 BC'),('寻找物品','寻找物品 FI')]:ALIASES['barbarian'][n]+= (a,)
# English labels from the 3.4 skill-tree reference, scoped per class.
_ENGLISH={
'warlock':('Demonic Mastery|Summon Goatman|Blood Oath|Death Mark|Summon Tainted|Blood Boil|Summon Defiler|Engorge|Consume|Bind Demon|Levitation Mastery|Hex: Bane|Cleave|Echoing Strike|Hex: Purge|Blade Warp|Psychic Ward|Eldritch Blast|Hex: Siphon|Mirrored Blades|Miasma Bolt|Ring of Fire|Sigil: Lethargy|Sigil: Rancor|Miasma Chain|Flame Wave|Sigil: Death|Enhanced Entropy|Apocalypse|Abyss').split('|'),
'paladin':('Sacrifice|Smite|Holy Bolt|Zeal|Charge|Vengeance|Blessed Hammer|Conversion|Holy Shield|Fist of the Heavens|Might|Holy Fire|Thorns|Blessed Aim|Concentration|Holy Freeze|Holy Shock|Sanctuary|Fanaticism|Conviction|Prayer|Resist Fire|Defiance|Resist Cold|Cleansing|Resist Lightning|Vigor|Meditation|Redemption|Salvation').split('|'),
'barbarian':('Bash|Leap|Double Swing|Stun|Double Throw|Leap Attack|Concentrate|Frenzy|Whirlwind|Berserk|Blade Mastery|Axe Mastery|Mace Mastery|Polearm Mastery|Throwing Mastery|Spear Mastery|Increased Stamina|Iron Skin|Increased Speed|Natural Resistance|Howl|Find Potion|Taunt|Shout|Find Item|Battle Cry|Battle Orders|Grim Ward|War Cry|Battle Command').split('|')}
for family,english in _ENGLISH.items():
    for name,alias in zip((n for _,group in GROUPS[family] for n in group),english,strict=True):
        ALIASES[family][name]=tuple(dict.fromkeys((*ALIASES[family].get(name,()),alias)))
ALIASES['barbarian']['跳斩']+=('跳跃',)
ALIASES['warlock']['瘴气锁链']+=('Miasma Chains',)
# Complete skill-tree names, not a staffmod probability/legality table.
# Druid: existing validated data/druid_skills_v1.json (D2Core).
# Necromancer: D2R 3.4.95032 https://diabloforfans.com/skills?cls=nec&lang=zhCN
# Project legacy labels are stable identifiers; current client names are aliases.
GROUPS.update({
 'druid':(('元素系',tuple('火焰风暴 熔岩巨石 极地冰暴 熔岩裂地 气旋护甲 小旋风 火山爆 龙卷风 毁天灭地 飓风'.split())),
          ('变形系',tuple('狼人变化 变形术 熊人变化 野性狂暴 猛槌 狂犬 焰爪 饥饿 震波 狼怒'.split())),
          ('召唤系',tuple('渡鸦 毒花藤 橡木智灵 召唤灵狼 食腐藤 狼獾之心 召唤狂狼 太阳藤 棘灵 召唤灰熊'.split()))),
 'necromancer':(('诅咒系',tuple('伤害加深 微暗灵视 削弱 铁处女 恐惧 迷乱 生命吸取 致命吸引 衰老 降低抗性'.split())),
                ('毒素与白骨系',tuple('骨牙 骨甲 毒匕 尸体爆炸 骨墙 毒爆 骨矛 骨牢 剧毒新星 骨魂'.split())),
                ('召唤系',tuple('骷髅精通 复生骷髅 黏土傀儡 傀儡精通 复生骷髅法师 精华傀儡 召唤物抗性 钢铁傀儡 火焰傀儡 重生'.split()))),
})
_druid_data=json.loads((path.parent/'druid_skills_v1.json').read_text(encoding='utf-8'))
ALIASES['druid']={item['name']:tuple(item.get('aliases',())) for item in _druid_data['items']}
for n,aliases in {
 '渡鸦':('乌鸦',),'狼人变化':('狼人','变狼'),'变形术':('变形',),'熊人变化':('熊人','变熊'),
 '橡木智灵':('橡木智者',),'熔岩巨石':('熔火巨石',),'召唤灵狼':('召唤狼灵','灵狼'),
 '极地冰暴':('极地风暴',),'召唤狂狼':('召唤恶狼','狂狼','恐狼'),'狂犬':('狂犬病',),
 '焰爪':('火爪',),'狼獾之心':('狼獾','狼灌'),'棘灵':('荆棘之灵',),'气旋护甲':('飓风装甲','风甲'),
 '猛槌':('撞锤',),'饥饿':('饥饿撕咬',),'火山爆':('火山喷发','火山'),
 '召唤灰熊':('灰熊',),'狼怒':('狂怒连击','狂怒','狂暴连击','狂暴')}.items():
 ALIASES['druid'][n]=tuple(dict.fromkeys((*ALIASES['druid'].get(n,()),*aliases)))
_nec_english='Amplify Damage|Dim Vision|Weaken|Iron Maiden|Terror|Confuse|Life Tap|Attract|Decrepify|Lower Resist|Teeth|Bone Armor|Poison Dagger|Corpse Explosion|Bone Wall|Poison Explosion|Bone Spear|Bone Prison|Poison Nova|Bone Spirit|Skeleton Mastery|Raise Skeleton|Clay Golem|Golem Mastery|Raise Skeletal Mage|Blood Golem|Summon Resist|Iron Golem|Fire Golem|Revive'.split('|')
ALIASES['necromancer']={n:(a,) for n,a in zip((n for _,g in GROUPS['necromancer'] for n in g),_nec_english,strict=True)}
for n,aliases in {'致命吸引':('吸引',),'尸体爆炸':('邪爆','尸爆'),'骨魂':('骨灵',),
 '召唤物抗性':('召唤抗性',),'剧毒新星':('毒环',),'降低抗性':('降抗',),'复生骷髅法师':('骷髅法师',)}.items():
 ALIASES['necromancer'][n]+=aliases
# "黑暗傀儡" has no confirmed corresponding skill ID; historical candidate JSON
# records it as provisional, but it is not an additional selectable skill.
ALIASES['paladin']['天堂之拳']+=('天泉',)

for _family in GROUPS:
    for _tree,_names in GROUPS[_family]:
        for _name in _names:
            ALIASES.setdefault(_family,{})[_name]=market.merge(_family,_name,ALIASES.get(_family,{}).get(_name,()))

def normalize(text):return re.sub(r'\s+','',str(text)).replace('：',':').casefold()
def names(family):return tuple(x for _,xs in GROUPS[family] for x in xs)
def alias_map(family):return {normalize(a):n for n in names(family) for a in (n,*ALIASES.get(family,{}).get(n,())) if not(family=='paladin' and a in {'力量','精力'})}
def canonical(family,name):return name if name in names(family) else alias_map(family).get(normalize(name))
def level_sets(family,title):
    amap=alias_map(family)
    t=str(title).replace('：',':').casefold()
    # Keep separators: a digit introducing the next skill is not a suffix
    # of the preceding skill. Normalize only alias whitespace for comparison.
    pat='|'.join(r'\s*'.join(map(re.escape,a)) for a in sorted(amap,key=len,reverse=True))
    out={}
    pattern=rf'(?<![0-9])(?:[+＋]\s*)?([1-3一二三])\s*(?:级|至|到)?\s*({pat})(?![a-z])|(?<![a-z])({pat})\s*(?:[+＋:]\s*([1-3一二三])(?![0-9%孔])|([1-3一二三])(?![0-9%孔]|\s*(?:{pat})))'
    for m in re.finditer(pattern,t):
        val,a=(m.group(1),m.group(2)) if m.group(1) else (m.group(4) or m.group(5),m.group(3))
        start,end=m.span(2 if m.group(1) else 3)
        if not market.safe_short_boundary(normalize(a),t,start,end,suffix=not bool(m.group(1))):continue
        n=amap[normalize(a)];v=int(val) if val.isdigit() else '一二三'.index(val)+1
        out.setdefault(n,set()).add(v)
    return out
def levels(family,title):return {n:next(iter(v)) for n,v in level_sets(family,title).items() if len(v)==1}
def validate(family,conditions,limit=3):
    if len(conditions)>limit or len({n for n,_ in conditions})!=len(conditions):raise ValueError(f'最多添加{limit}个不同技能')
    if any(n not in names(family) or not 1<=v<=3 for n,v in conditions):raise ValueError('技能名称或等级无效')
def match(row_levels,conditions):
    bad=[f'{n}低于+{v}' for n,v in conditions if n in row_levels and row_levels[n]<v];missing=[n for n,v in conditions if n not in row_levels]
    return ('outside','；'.join(bad)) if bad else ('unknown','未写明技能：'+'、'.join(missing)) if missing else ('matched','')
