"""Optional, explicit white armour filters. No missing title field is guessed as zero."""
from __future__ import annotations
import re
from white_base_attributes import DUR
from helmet_base_logic import defense_from_ed

# Numeric suffix (the usual DD373 form) or explicit label:value. A bare
# label followed by the next attribute's number must not double-consume it.
DEF = (
    re.compile(r'(?<![\d%％])([0-9]{1,5})\s*(?:点\s*)?(?:防御|防|DEF(?![A-Za-z]))',re.I),
    re.compile(r'(?<!增强)(?<!强化)(?<!增加)(?:防御|防|DEF)\s*[:：+]\s*([0-9]{1,5})(?![\d%％])',re.I),
)
DEF_BARE=re.compile(r'(?<!增强)(?<!强化)(?<!增加)(?<!\d)(?:防御|防|DEF)\s*([0-9]{1,5})(?![\d%％])(?!(?:\s*(?:ED|DUR|孔|增强|强化)))',re.I)
ED = (
    re.compile(r'(?<!\d)(\d{1,2})\s*[%％]?\s*(?:ED(?![A-Za-z])|增强防御|强化防御)',re.I),
    re.compile(r'(?:增强防御|强化防御|ED)\s*[:：+]\s*(\d{1,2})(?!\d)\s*[%％]?',re.I),
)
ED_BARE=re.compile(r'(?<!\d)(?:增强防御|强化防御|ED)\s*(\d{1,2})(?!\d)(?!(?:\s*(?:DUR|DEF|孔|防御|增强耐久)))',re.I)
DUR_ALIAS=re.compile(r'(?<!\d)(\d{1,2})\s*[%％]?\s*DUR(?![A-Za-z])|(?<![A-Za-z0-9])DUR\s*[:：+]\s*(\d{1,2})(?!\d)',re.I)
DUR_MAX=re.compile(r'(?<!\d)(\d{1,2})\s*[%％]\s*(?:最大耐久(?:度)?|增强耐久(?:度)?|提高耐久(?:度)?)|(?:最大耐久(?:度)?|增强耐久(?:度)?)\s*[:：+]\s*(\d{1,2})\s*[%％]',re.I)
DUR_BARE=re.compile(r'(?<![A-Za-z0-9])DUR\s*(\d{1,2})(?!\d)(?!(?:\s*[/／]))',re.I)
LABELS={'defense':'防御值','enhanced_defense':'底材ED','enhanced_durability':'增强耐久'}
BOUNDS={'defense':(0,2500),'enhanced_defense':(0,15),'enhanced_durability':(0,15)}

def _unique(title, patterns, maximum, fallback=None):
    values={int(v) for p in patterns for m in p.finditer(title) for v in m.groups() if v and v.isdigit()}
    if not values and fallback is not None:values={int(v) for m in fallback.finditer(title) for v in m.groups() if v and v.isdigit()}
    return next(iter(values)) if len(values)==1 and next(iter(values))<=maximum else None

def populate(row, bases=(), *, derive=False):
    title=row.get('title') or ''
    if 'enhanced_defense' not in row:
        row['enhanced_defense']=_unique(title,ED,15,ED_BARE)
    if 'enhanced_durability' not in row:
        row['enhanced_durability']=_unique(title,(DUR,DUR_ALIAS,DUR_MAX),15,DUR_BARE)
    if 'defense' not in row:
        row['defense']=_unique(title,DEF,2500,DEF_BARE)
        row['defense_source']='explicit' if row['defense'] is not None else 'missing'
        if derive and row['defense'] is None and row.get('enhanced_defense') and not any(p.search(title) for p in (*DEF,DEF_BARE)):
            # Ambiguous/missing form is not used to derive an exact numeric value.
            form=row.get('form')
            if form not in ('有形','无形') and row.get('ethereal') is True:form='无形'
            base=next((b for b in bases if b.get('code')==row.get('base_code')),None)
            if base and base.get('defense_max') is not None and form in ('有形','无形'):
                row['defense']=defense_from_ed(base,row['enhanced_defense'],ethereal=form=='无形')
                row['defense_source']='derived'
    return row

def validate(settings, keys, bases=()):
    code=getattr(settings,'base_code','')
    if code and bases and not any(x['code']==code for x in bases):
        raise ValueError('未知防具底材')
    for key in keys:
        want=getattr(settings,key,None)
        if want is not None and not BOUNDS[key][0]<=want[0]<=want[1]<=BOUNDS[key][1]:
            raise ValueError(f'{LABELS[key]}范围不合法')

def apply(groups, settings, keys, bases=(), *, derive=False, select_base=False):
    validate(settings,keys,bases if select_base else ())
    selected=getattr(settings,'base_code','') if select_base else ''
    for rows in groups.values():
        for row in rows:populate(row,bases,derive=derive)
    if selected:
        for key in groups:
            groups[key][:]=[r for r in groups[key] if not r.get('base_code') or r['base_code']==selected]
    for row in groups['matched'][:]:
        outside=[];missing=[]
        if selected and not row.get('base_code'):missing.append('底材')
        for key in keys:
            want=getattr(settings,key,None)
            if want is None or want==BOUNDS[key]:continue
            actual=row.get(key)
            if actual is None:missing.append(LABELS[key])
            elif not want[0]<=actual<=want[1]:outside.append(f'{LABELS[key]} {actual} 不在 {want[0]}–{want[1]}')
        target='outside' if outside else 'unknown' if missing else ''
        if target:
            groups['matched'].remove(row)
            row['group']=target;row['reason']='；'.join(outside) if outside else '没有写明：'+'、'.join(missing)
            groups[target].append(row)
