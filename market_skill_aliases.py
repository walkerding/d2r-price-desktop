"""User-confirmed DD373 skill aliases (26 filled E rows, 29 terms)."""
import re,unicodedata,json
from functools import lru_cache
from pathlib import Path
# Excel row / family / canonical / E terms / preferred. D is NOT a market alias source.
ROWS=(
(50,'sorceress','闪电',('直闪',),''),(51,'sorceress','连锁闪电',('连闪',),''),
(85,'necromancer','骨魂',('骨灵',),''),(105,'paladin','天堂之拳',('天拳',),''),
(115,'paladin','定罪',('审判',),''),(123,'paladin','冥思',('冥想',),''),
(150,'barbarian','寻找物品',('寻物',),''),(162,'druid','火山爆',('火山',),'火山'),
(175,'druid','狼怒',('狂怒','狂暴连击'),''),(182,'druid','召唤狂狼',('狂狼',),''),(185,'druid','召唤灰熊',('灰熊',),''),
(191,'assassin','雷电爪',('雷电',),'雷电'),(194,'assassin','飞龙在天',('翔龙',),'翔龙'),
(195,'assassin','凤凰攻击',('凤凰',),'凤凰'),(200,'assassin','伏地火',('焰痕',),'焰痕'),
(202,'assassin','雷光守卫',('雷光',),'雷光'),(203,'assassin','狱火尾焰',('狱火',),'狱火'),
(204,'assassin','死亡守卫',('死亡',),'死亡'),(210,'assassin','暗影斗篷',('斗篷',),''),
(215,'assassin','影身大师',('影子','影子大师'),''),(220,'warlock','召唤污染魔',('污染魔',),''),
(221,'warlock','红液沸腾',('沸血',),''),(225,'warlock','束缚恶魔',('束缚',),''),
(229,'warlock','回响打击',('回响',),''),(231,'warlock','飞刃传形',('飞刃','飞刀传形'),''),
(240,'warlock','瘴气锁链',('锁链',),''),)
E={(family,name):aliases for _,family,name,aliases,_ in ROWS}
PREFERRED={(family,name):p for _,family,name,_,p in ROWS if p}
# Exact translation reference verified against the user's WillPlus 3.4 data;
# not additional market terms. 翔龙脚 existing misassignment corrected.
LOCAL_REFERENCE={('assassin','飞龙在天'):('翔龙脚',),('assassin','伏地火'):('焰痕卫哨',)}
STRICT_SHORT={a for _,_,_,aliases,_ in ROWS for a in aliases if len(a)<=2}|{'凤'}

def merge(family,name,existing):
    old=tuple(existing)
    if (family,name)==('assassin','神龙摆尾'):old=tuple(a for a in old if a!='翔龙脚')
    return tuple(dict.fromkeys((*old,*E.get((family,name),()),*LOCAL_REFERENCE.get((family,name),()))))
def merge_rows(family,rows):return tuple((name,merge(family,name,aliases)) for name,aliases in rows)
def search_terms(family,name,terms):
    """Confirmed preferred substrings suppress only redundant longer same-skill terms."""
    terms=tuple(dict.fromkeys(merge(family,name,terms)));preferred=PREFERRED.get((family,name))
    if not preferred:return tuple(a for a in terms if a not in LOCAL_REFERENCE.get((family,name),()))
    result=[preferred]
    for term in terms:
        if term==preferred or preferred.casefold() in term.casefold():continue
        if term in LOCAL_REFERENCE.get((family,name),()):continue
        if len(term.strip())<2:continue
        result.append(term)
    return tuple(result)
def _han(c):return bool(c and '\u3400'<=c<='\u9fff')
@lru_cache(maxsize=1)
def _equip_aliases():
    # Existing project base lists, not newly inferred skill legality.
    root=Path(__file__).resolve().parent/'data'
    mapping={'assassin':('爪子',),'warlock':('匕首',),'sorceress':('法杖','法球'),
             'paladin':('权杖',),'necromancer':('手杖',)}
    result={}
    def names(items):
        return tuple(dict.fromkeys(a for item in items for a in (item.get('name'),*item.get('aliases',())) if isinstance(a,str) and len(a)>1 and _han(a[0])))
    weapons=json.loads((root/'white_weapon_bases_v1.json').read_text(encoding='utf-8'))['items']
    for family,kinds in mapping.items():
        result[family]=names(x for x in weapons if x.get('weapon_kind') in kinds)
    for family,file in [('druid','druid_helm_bases_v1.json'),('barbarian','barbarian_helm_bases_v1.json'),('necromancer','necro_heads_v1.json'),('warlock','warlock_books_v1.json')]:
        result[family]=tuple(dict.fromkeys((*result.get(family,()),*names(json.loads((root/file).read_text(encoding='utf-8'))['items']))))
    return result

def safe_short_boundary(alias,text,start,end,*,suffix=False):
    """Reject a short skill embedded in another Chinese word; allow explicit OCR class suffix."""
    if alias not in STRICT_SHORT:return True
    tail=text[end:];head=text[:start]
    equip={'assassin':('爪子','爪','拳套'),'warlock':('匕首','术士书','古书','魔典'),
           'sorceress':('法杖','双手杖','法球'),'paladin':('权杖',),
           'druid':('头盔','兽头','头'),'barbarian':('头盔','头'),
           'necromancer':('手杖','魔杖','首级')}
    families={f for (f,n), aliases in E.items() if alias in aliases}
    if alias=='凤':families.add('assassin')
    allowed=tuple(x for f in families for x in (*equip.get(f,()),*_equip_aliases().get(f,())))
    if suffix and head and _han(head[-1]) and not head.endswith(allowed):return False
    # Existing seller notation "无毛" (no extra innate skills) can occur directly
    # before a known claw model, e.g. 3凤无毛符文爪. Only permit with known base.
    if 'assassin' in families and tail.startswith('无毛') and tail[2:].startswith(allowed):return True
    if tail and _han(tail[0]) and not tail.startswith(allowed+('限刺客','仅限刺客','限法师','仅限法师','限术士','仅限术士','限德鲁伊','仅限德鲁伊','限圣骑士','仅限圣骑士','限野蛮人','仅限野蛮人','限死灵法师','仅限死灵法师')):return False
    return True

def spans(aliases_by_name,title):
    """Longest non-overlapping explicit numbered skill phrases, class-scoped at caller."""
    text=unicodedata.normalize('NFKC',str(title));candidates=[]
    all_aliases=tuple(dict.fromkeys(a for _,aliases in aliases_by_name.items() for a in aliases if a))
    all_pattern='|'.join(re.escape(a) for a in sorted(all_aliases,key=len,reverse=True))
    for name,aliases in aliases_by_name.items():
        for alias in aliases:
            if not alias:continue
            a=re.escape(alias)
            for suffix,pattern in ((False,rf'(?<!\d)(?:[+＋]\s*)?([1-3一二三])\s*(?:级|等级|LV|至|到)?\s*({a})(?![A-Za-z]|系|技能|板|伤害|抗性|吸收|免疫)'),(True,rf'(?<![A-Za-z])({a})\s*(?:等级|LV)?\s*([+＋:：]?)\s*([1-3一二三])(?![0-9%孔镶])')):
                for m in re.finditer(pattern,text,re.I):
                    start,end=m.span(1 if suffix else 2)
                    if not safe_short_boundary(alias,text,start,end,suffix=suffix):continue
                    if suffix and not m.group(2) and all_pattern:
                        rest=text[m.end():]
                        next_alias=re.match(rf'\s*(?:{all_pattern})',rest,re.I)
                        # A following skill with its own suffix level is a separate
                        # phrase (电能守卫3 心灵爆震3); otherwise this digit introduces it.
                        if next_alias and not re.match(r'\s*(?:[+＋:：]\s*)?[1-3一二三](?![0-9%孔镶])',rest[next_alias.end():]):continue
                    raw=m.group(3) if suffix else m.group(1);v=int(raw) if raw.isdigit() else '一二三'.index(raw)+1
                    candidates.append((m.start(),m.end(),len(alias),name,v))
    selected=[];occupied=[]
    for lo,hi,length,name,v in sorted(candidates,key=lambda x:(x[0],-x[2],-(x[1]-x[0]))):
        if any(lo<b and hi>a for a,b in occupied):continue
        selected.append((lo,hi,name,v));occupied.append((lo,hi))
    return selected

def levels(aliases_by_name,title):
    found={}
    for _,_,n,v in spans(aliases_by_name,title):found.setdefault(n,set()).add(v)
    return {n:next(iter(v)) for n,v in found.items() if len(v)==1}
def mask(aliases_by_name,title):
    chars=list(title)
    if len(unicodedata.normalize('NFKC',title))!=len(title):return title
    for lo,hi,_,_ in spans(aliases_by_name,title):chars[lo:hi]=' '*(hi-lo)
    return ''.join(chars)

