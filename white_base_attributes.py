"""Explicit optional superior white weapon attributes: unknown is not zero."""
import re
BOUNDS={'enhanced_damage':15,'attack_rating':3,'enhanced_durability':15}
LABELS={'enhanced_damage':'强化伤害','attack_rating':'准确','enhanced_durability':'增强耐久'}
DUR=re.compile(r'(?<!\d)(\d{1,2})\s*[%％]\s*(?:增强)?耐久|(?:增强|提高|增加)\s*(?:耐久\s*[:：]?\s*(\d{1,2})(?!\d)|([0-9]{1,2})\s*[%％]?\s*耐久)|(?<!\d)(\d{1,2})\s*NJ(?!\w)',re.I)
ED_PREFIX=re.compile(r'(?<![A-Za-z])(?:ED|增强伤害|强化伤害)\s*[:：+]?\s*(\d{1,3})(?!\d)\s*[%％]?',re.I)
AR_PREFIX=re.compile(r'(?<![A-Za-z])(?:AR|准确|命中(?:率)?|攻击准确率)\s*[:：+]?\s*(\d{1,4})(?!\d)',re.I)
def no_durability(code):
    import item_capabilities as c
    return code == '7cr' or c.base_type(code) in {'bow','abow','xbow','taxe','tkni','jave','ajav'}
def validate(settings,keys):
    for key in keys:
        want=getattr(settings,key,None)
        if want is not None:
            lo,hi=want
            if not 0 <= lo <= hi <= BOUNDS[key]:raise ValueError(f'{LABELS[key]}范围必须在0–{BOUNDS[key]}之间')
    if getattr(settings,'enhanced_durability',None) is not None and getattr(settings,'base_code','') and no_durability(settings.base_code):
        raise ValueError('当前底材没有增强耐久属性')
    if getattr(settings,'form','不限') not in ('','不限','有形','无形'):
        raise ValueError('未知形态')
def populate(row,keys):
    from small_scepter_query import ENHANCED_DAMAGE, ATTACK_RATING
    patterns={'enhanced_damage':(ENHANCED_DAMAGE,ED_PREFIX),'attack_rating':(ATTACK_RATING,AR_PREFIX),'enhanced_durability':(DUR,)}
    title=row.get('title') or ''
    for key in keys:
        hits={int(x) for pattern in patterns[key] for m in pattern.finditer(title) for x in m.groups() if x and x.isdigit()}
        row[key]=next(iter(hits)) if len(hits)==1 and next(iter(hits))<=BOUNDS[key] else None
def classify(row,settings,keys):
    missing=[];outside=[]
    for key in keys:
        want=getattr(settings,key,None)
        if want is None or want==(0,BOUNDS[key]):continue
        if key=='enhanced_durability' and no_durability(row.get('base_code','')):
            outside.append('该底材不具备增强耐久');continue
        actual=row.get(key)
        if actual is None:missing.append(LABELS[key])
        elif not want[0]<=actual<=want[1]:outside.append(f'{LABELS[key]} {actual} 不在 {want[0]}–{want[1]}')
    if outside:return 'outside','；'.join(outside)
    if missing:return 'unknown','未写明：'+'、'.join(missing)
    return 'matched',''
def parse_form(title):
    from core import template_parse
    value = template_parse.detect_ethereal(title)
    return '有形' if value=='有型' else value or '未写'
def form_group(row, settings, fixed_tangible=False):
    wanted=getattr(settings,'form','不限')
    if wanted in ('','不限'):return 'matched',''
    actual=row.get('form','未写')
    if fixed_tangible and actual=='未写':actual='有形'
    if actual=='未写':return 'unknown','没有明确写形态'
    if actual!=wanted:return 'outside','形态与条件不符'
    return 'matched',''
