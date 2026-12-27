"""Name-only retrieval for former reference-only white weapon leaves."""
from __future__ import annotations
from collections import defaultdict
from dataclasses import dataclass
import re
import unicodedata
import base_info
import class_offhand_query
import core
import dagger_query
import dd373_white_filters
import item_capabilities as cap
import polearm_query
import selected_weapon_query
import socket_evidence
import white_weapon_bases
from d2rprice.models import Query

WHITE_TYPE_ID='tk989m'
WEAPON_SUB_TYPE_ID='u0u8cn'
ALL={x['code']:x for x in white_weapon_bases.ALL_BASES}
OPEN_CODES=frozenset(
    set(dagger_query.EXCLUDED_CODES) |
    {r['code'] for k in (*selected_weapon_query.BY_KIND,'长柄武器')
     for r in white_weapon_bases.BY_KIND[k]} -
    (set(selected_weapon_query.BASE_BY_CODE) | {r['code'] for r in polearm_query.BASES})
)

def normalize(s):
    return re.sub(r'\s+',' ',unicodedata.normalize('NFKC',str(s or '').strip()).casefold())

formal=defaultdict(set); aliases=defaultdict(set); raw_names={}
for row in base_info.BASE_ROWS:
    code=row['code']; base=ALL.get(code,{})
    names=tuple(dict.fromkeys(x for x in (row['name'],base.get('name'),base.get('name_tw'),base.get('name_en'),*(row.get('names') or ()),*(base.get('aliases') or ())) if isinstance(x,str) and x.strip()))
    raw_names[code]=names
    formal[normalize(row['name'])].add(code)
    for x in names: aliases[normalize(x)].add(code)
NAME_CODES={x:frozenset(formal.get(x) or codes) for x,codes in aliases.items() if x}
NAME_CODES={x:codes for x,codes in NAME_CODES.items() if len(x)>1 or x in formal}
PATTERN=re.compile('|'.join((r'(?<![a-z])'+re.escape(x)+r'(?![a-z])' if x.isascii() else re.escape(x)) for x in sorted(NAME_CODES,key=lambda x:(-len(x),x))),re.I)

def terms_for_code(code):
    if code not in OPEN_CODES: raise ValueError('当前底材不属于普通名称查询入口。')
    out=[]; seen=set()
    for name in raw_names[code]:
        n=normalize(name)
        if NAME_CODES.get(n)!=frozenset({code}) or n in seen: continue
        if any(x in name for x in ('关联','可换','也可','或者','参考')):continue
        seen.add(n);out.append(name)
    return tuple(out)

_ASSOC=re.compile(r'关联|可换|也可|或者|类似|类同|参考')
_NONWHITE=re.compile(r'(?:^|[\s、，,·/])(?:蓝色(?:魔法)?|黄色(?:亮金)?|暗金|亮金|蓝装|黄装|橙装|橙色手工|绿色套装|绿装|套装|符文之语成品)(?![底材用])')
_NONWHITE_LABELS={'暗金','暗金装备','亮金','亮金装备','黄色亮金装备','黄色装备','蓝色','蓝色装备','魔法','魔法装备','蓝色魔法装备','橙色手工','手工装备','套装','绿装','绿色套装','符文之语'}
_MULTI=re.compile(r'赠送|赠品|买一送一|(?<!配)(?<!发)送(?:一|二|两|三|[0-9]|符文|材料|装备)|打包|任选|自选|随便挑|拍\s*1\s*发\s*[2-9]|拍\s*[2-9]')

def identity_codes(title):
    t=normalize(_ASSOC.split(title,maxsplit=1)[0]);out=[]
    for m in PATTERN.finditer(t):
        key=normalize(m.group())
        if re.match(r'技能|和标枪|与标枪|类技能',t[m.end():]):continue
        if (len(key)==1 and re.match(r'类|系列|任选|任意|子|头',t[m.end():])) or (key in {'长矛','長矛'} and re.match(r'类|系列|任选|任意',t[m.end():])):continue
        out.append(NAME_CODES[key])
    return tuple(out)

@dataclass(frozen=True)
class WhiteReferenceSettings:
    base_code:str=''
    source:str='live'
    season:str=''
    mode:str=''
    version:str=''
    cookie_header:str=''
    max_pages:int|None=None


def evaluate_rows(raw_rows, settings):
    terms_for_code(settings.base_code)
    base=ALL[settings.base_code]; code=settings.base_code
    groups={k:[] for k in ('matched','outside','unknown','unrecognised','blind','bundle','over')}
    for raw in raw_rows:
        title=raw.get('title') or ''; labels=tuple(raw.get('dd373_labels') or ())
        hits=identity_codes(title)
        unique={next(iter(x)) for x in hits if len(x)==1}
        row=dict(module='white_reference', title=title,price=str(raw.get('price') or '0'),url=raw.get('url') or '',shop_number=raw.get('shop_number') or '',dd373_labels=list(labels),base='',base_code='',form='未写',category='candidate',reason='')
        if len(unique)==1:
            found=next(iter(unique));row.update(base=cap.ROWS[found]['name'],base_code=found,base_grade=cap.ROWS[found]['grade'])
        if selected_weapon_query.COMPLETED_RUNEWORD.search(title) or set(labels)&_NONWHITE_LABELS or _NONWHITE.search(title) or re.search(r'(?:已做(?:成)?|已经做成|已制作(?:成)?)[^，,。;；]{0,16}符文之语',title):
            row.update(category='unrecognised',reason='明确非白色底材或成品')
        elif _MULTI.search(title) or len(unique)>1:
            row.update(category='bundle',reason='多件、赠品或多个不同底材')
        elif not hits:
            row.update(category='unknown',reason='标题未确认具体底材')
        elif len(unique)!=1 or any(not x.intersection(unique) for x in hits):
            row.update(category='unknown',reason='底材别名存在歧义或身份冲突')
        elif code not in unique:
            row.update(category='outside',reason='不是当前指定底材')
        else:
            socket_evidence.check_weapon_category(row,raw,base['weapon_kind'])
            socket_evidence.enrich(row,raw,maximum=cap.socket_cap(code,'white','weapon'))
            cap.flag_impossible_row(row,'category',[code],'white','weapon')
            row['base_note']='仅按名称查询；未专门筛选属性，其他词条请核挂单原文'
        group='matched' if row['category']=='candidate' else row['category'];row['group']=group
        groups[group].append(row)
    return {'name':base['name']+' · 白色底材','route':'DD373 白色底材 · 武器 · '+base['weapon_kind'],'pool_size':len(raw_rows),'groups':groups,'fetch_errors':[],'verification_required':False,'standardization':{'structured':sum(bool(r['base_code']) for g in groups.values() for r in g),'counts':{'conflict':sum(bool(r.get('socket_conflict') or r.get('form_evidence')=='conflict') for g in groups.values() for r in g)}}}


def fetch_pool(settings, progress=None, cancelled=None):
    terms=terms_for_code(settings.base_code)
    if settings.source!='live': raise ValueError('名称查询只支持联机候选；无历史样本。')
    realm=core.realm_for(settings.season,settings.version,settings.mode)
    fetcher=core.Fetcher(min_interval=0.8,timeout=30,ttl=300,cache_dir=core.LOCAL_CACHE,opener=selected_weapon_query._cookie_opener(settings.cookie_header))
    channel=core.Dd373Channel(fetcher); rows={};errors=[]
    if cancelled and cancelled():return [],[],False,''
    attach=dd373_white_filters.filter_property(channel,type_id=WHITE_TYPE_ID,sub_type_id=WEAPON_SUB_TYPE_ID,realm=realm,weapon_kind=ALL[settings.base_code]['weapon_kind'])
    for index,term in enumerate(terms,1):
        page=1
        while settings.max_pages is None or page<=settings.max_pages:
            if cancelled and cancelled():return list(rows.values()),errors,False,''
            if progress:progress(f'名称 {index}/{len(terms)} · {term} 第 {page} 页…')
            try:
                result=channel.query(Query(kind='keyword',type_id=WHITE_TYPE_ID,sub_type_id=WEAPON_SUB_TYPE_ID,realm=realm,keyword=term,attach_property=attach or None,page=page))
                if cancelled and cancelled():return list(rows.values()),errors,False,''
                if result.warning==core.WARNING_RATE_LIMITED:
                    return list(rows.values()),errors+['DD373 返回了人机验证/WAF 页面'],True,result.request_url
                if result.warning==core.WARNING_PARSE_BROKEN:
                    errors.append(f'{term}：页面结构无法识别');break
                page_html=fetcher.fetch(result.request_url).html
                labels=class_offhand_query._dd373_card_labels(page_html)
                for listing in result.listings:
                    key=listing.shop_number or listing.url or (listing.title,str(listing.price_cny))
                    rows.setdefault(key,dict(title=listing.title,price=str(listing.price_cny),url=listing.url,shop_number=listing.shop_number,dd373_labels=list(labels.get(listing.shop_number,()))))
                if not result.has_more:break
                page+=1
            except Exception as exc:
                errors.append(f'{term} 第 {page} 页：{exc}');break
    return list(rows.values()),errors,False,''


def run_query(settings,progress=None,cancelled=None):
    raw,errors,verification,url=fetch_pool(settings,progress,cancelled)
    result=evaluate_rows(raw,settings)
    result.update(fetch_errors=errors,verification_required=verification,verification_url=url,cancelled=bool(cancelled and cancelled()),search_plan={'mode':'name','terms':list(terms_for_code(settings.base_code)),'coverage':'按收录正式名称、翻译名及无冲突别名独立检索；不等于全市场，也不表示无货。仅按具体白色底材身份检查，不按其他词条/估价筛选。'})
    return result
