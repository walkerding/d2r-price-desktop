"""Orange crafted equipment query."""
from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass

import blue_weapon_query
import core
import yellow_accessory_query as yellow
from d2rprice.models import Query


TYPE_ID="txkbm9"
SUB_TYPES={"weapon":"5um9xe","helmet":"rkadnh","offhand":"rc1w47","body":"ten22b","belt":"vkwf3b","gloves":"pbmuca","boots":"q6qm93","ring":"k1r0uv","amulet":"xwuxkx"}
LABELS={"weapon":"橙色手工武器","helmet":"橙色手工头盔","offhand":"橙色手工副手","body":"橙色手工胸甲","belt":"橙色手工腰带","gloves":"橙色手工手套","boots":"橙色手工鞋子","ring":"橙色手工戒指","amulet":"橙色手工项链"}
RECIPES={
    "Blood 斧": {"category":"斧","detail":"LL + 生命 + ED"},
    "Caster 棒": {"category":"法杖","detail":"法力回复 + 法力 + 最大法力%"},
    "Safety 矛": {"category":"长矛","detail":"DR + MDR + 防御"},
    "Hit 钝器": {"category":"钉头锤","detail":"击中施法 + 反伤 + ED"},
}
EXTRA_AFFIXES=(
    {"key":"fcr","label":"施法速度 FCR","minimum":0,"maximum":10,"aliases":["快速施法","施法速度","FCR","FRC","施法"]},
    {"key":"life_steal","label":"生命偷取 LL","minimum":0,"maximum":12,"aliases":["偷取生命","生命偷取","吸血","LL"]},
    {"key":"mana_steal","label":"法力偷取 LM","minimum":0,"maximum":12,"aliases":["偷取法力","法力偷取","吸蓝","LM"]},
    {"key":"deadly_strike","label":"致命打击 DS","minimum":0,"maximum":20,"aliases":["致命打击","致死打击","致命","DS"]},
    {"key":"open_wounds","label":"撕裂伤口 OW","minimum":0,"maximum":20,"aliases":["撕裂伤口","开创性伤口","开放伤口","OW"]},
    {"key":"crushing_blow","label":"压碎打击 CB","minimum":0,"maximum":15,"aliases":["压碎打击","粉碎打击","CB"]},
    {"key":"mana_regen","label":"法力回复","minimum":0,"maximum":15,"aliases":["法力回复","回蓝","恢法"]},
    {"key":"max_mana_percent","label":"最大法力%","minimum":0,"maximum":10,"aliases":["最大法力","法力上限","最大魔力"]},
    {"key":"knockback","label":"击退","minimum":0,"maximum":1,"aliases":["击退"]},
)
EXTRA_BY_KEY={row["key"]:{**row,"kind":"stat"} for row in EXTRA_AFFIXES}
GROUPS={
    "核心词条":("fcr","ias","frw","enhanced_damage","enhanced_defense","attack_rating","max_damage","min_damage","life","mana"),
    "配方词条":("fcr","life_steal","mana_steal","deadly_strike","open_wounds","crushing_blow","mana_regen","max_mana_percent","knockback"),
    "技能词条":(),
    "属性与恢复":("energy","strength","dexterity","life_steal","mana_steal","replenish_life","fhr","defense","block_chance","faster_block"),
    "抗性与其他":("all_resistance","fire_resistance","cold_resistance","lightning_resistance","poison_resistance","damage_reduction","magic_damage_reduction","requirements_reduction","magic_find","gold_find","poison_length_reduction"),
}


def affix_definition(key:str,slot:str)->dict:
    if key=="fcr":
        return {
            **EXTRA_BY_KEY["fcr"],
            "maximum":20 if slot=="amulet" else 10,
        }
    if key in EXTRA_BY_KEY:return EXTRA_BY_KEY[key]
    return yellow.affix_definition(key,slot)


def affixes_for_category(category:str,slot:str,weapon_category:str="")->tuple[dict,...]:
    if category=="配方词条":return tuple(affix_definition(k,slot) for k in GROUPS[category])
    if category=="技能词条":return yellow.affixes_for_category(category,slot,weapon_category)
    if category=="底材技能":return yellow.affixes_for_category(category,slot,weapon_category)
    return tuple(yellow.affix_definition(k,slot) for k in GROUPS.get(category,()) if _supports(k,slot))


def recipe_base_options(recipe:str)->tuple[dict,...]:
    row=RECIPES.get(recipe)
    return tuple(blue_weapon_query.base_options(row["category"])) if row else ()


def _supports(key:str,slot:str)->bool:
    try:yellow.affix_definition(key,slot);return True
    except ValueError:return False


def _extra_values(title:str,slot:str)->dict[str,int]:
    result={}
    for row in EXTRA_AFFIXES:
        definition=affix_definition(row["key"],slot)
        value=yellow._number(title,tuple(row["aliases"]))
        if value is not None and definition["minimum"]<=value<=definition["maximum"]:result[row["key"]]=value
    return result


def standardize_listing(raw:dict,slot:str,weapon_category:str="")->dict:
    row=yellow.standardize_listing(raw,slot,weapon_category)
    extra=_extra_values(row["title"],slot)
    row["module"]="crafted";row["values"].update(extra)
    if row["category_group"]=="unrecognised" and extra:row["category_group"]="candidate";row["reason"]=""
    return row


@dataclass(frozen=True)
class CraftedCondition:
    key:str;minimum:int;maximum:int


@dataclass(frozen=True)
class CraftedSettings:
    slot:str="ring";recipe:str="";weapon_category:str="";base_code:str="";form:str="";sockets:int|None=None;source:str="live";conditions:tuple[CraftedCondition,...]=();season:str="";mode:str="";version:str="";cookie_header:str="";max_pages:int|None=None


def evaluate_rows(rows:list[dict],settings:CraftedSettings)->dict:
    weapon_category=RECIPES.get(settings.recipe,{}).get("category",settings.weapon_category)
    converted=yellow.YellowAccessorySettings(slot=settings.slot,weapon_category=weapon_category,base_code=settings.base_code,form=settings.form,sockets=settings.sockets,source=settings.source,conditions=tuple(yellow.YellowAccessoryCondition(c.key,c.minimum,c.maximum) for c in settings.conditions if c.key not in EXTRA_BY_KEY),season=settings.season,mode=settings.mode,version=settings.version,cookie_header=settings.cookie_header,max_pages=settings.max_pages)
    # Reuse the yellow engine for shared fields, then apply crafted-only conditions.
    result=yellow.evaluate_rows(rows,converted)
    extras=[c for c in settings.conditions if c.key in EXTRA_BY_KEY]
    if extras:
        for row in result["groups"]["matched"]:
            row["module"]="crafted";row["values"].update(_extra_values(row["title"],settings.slot))
            if not all(c.minimum<=row["values"].get(c.key,-1)<=c.maximum for c in extras):
                row["group"]="outside";row["reason"]="配方词条不在范围"
        moved=[r for r in result["groups"]["matched"] if r["group"]=="outside"]
        result["groups"]["matched"]=[r for r in result["groups"]["matched"] if r["group"]=="matched"]
        result["groups"]["outside"].extend(moved)
    result["name"]=LABELS[settings.slot]
    result["route"]="DD373 橙色手工饰品 · "+LABELS[settings.slot]
    return result


def search_terms(settings:CraftedSettings)->tuple[str|None,...]:
    if not settings.conditions:
        if settings.slot=="weapon" and settings.recipe:
            return (RECIPES[settings.recipe]["category"],)
        return (settings.weapon_category,) if settings.slot=="weapon" and settings.weapon_category else (None,)
    d=affix_definition(settings.conditions[0].key,settings.slot)
    return tuple(d.get("aliases") or (d["label"],))[:2]


def fetch_pool(settings:CraftedSettings,progress=None,cancelled=None):
    if settings.source=="sample":
        data=json.loads((yellow.ROOT/"runtime"/"charm-research"/"crafted-equipment-survey-nonseason.json").read_text(encoding="utf-8"))["parts"]
        labels={"weapon":"武器","helmet":"头盔","offhand":"副手","body":"衣服","belt":"腰带","gloves":"手套","boots":"鞋子","ring":"戒指","amulet":"项链"}
        return data[labels[settings.slot]],[],False,""
    realm=core.realm_for(
        settings.season or core.default_realm().season,
        settings.version or "术士君临",
        settings.mode or "普通",
    )
    def opener(req,timeout):
        if settings.cookie_header:req.add_unredirected_header("Cookie",settings.cookie_header)
        return urllib.request.urlopen(req,timeout=timeout)
    channel=core.Dd373Channel(core.Fetcher(min_interval=.8,timeout=30,ttl=300,cache_dir=core.LOCAL_CACHE,opener=opener))
    rows={};errors=[];terms=list(search_terms(settings))
    for index,term in enumerate(terms):
        page=1
        while settings.max_pages is None or page<=settings.max_pages:
            if cancelled and cancelled():break
            if progress:progress(f"抓取{LABELS[settings.slot]} · {term or '完整分类'} 第 {page} 页…")
            try:r=channel.query(Query(kind="keyword" if term else "category",type_id=TYPE_ID,sub_type_id=SUB_TYPES[settings.slot],realm=realm,keyword=term,page=page,order="price"))
            except Exception as exc:errors.append(f"{term or '完整分类'} 第 {page} 页：{exc}");break
            if r.warning==core.WARNING_RATE_LIMITED:return list(rows.values()),errors+["DD373 返回验证页"],True,r.request_url
            if r.warning==core.WARNING_PARSE_BROKEN:errors.append("页面结构无法识别");break
            for x in r.listings:rows.setdefault(x.shop_number or x.title,{"title":x.title,"price":str(x.price_cny),"url":x.url,"shop_number":x.shop_number})
            if not r.has_more:break
            page+=1
        if index==len(terms)-1 and not rows:terms.append(None)
    return list(rows.values()),errors,False,""


def run_query(settings:CraftedSettings,progress=None,cancelled=None):
    raw,errors,verified,url=fetch_pool(settings,progress,cancelled)
    result=evaluate_rows(raw,settings);result["fetch_errors"]=errors;result["verification_required"]=verified;result["verification_url"]=url
    return result
