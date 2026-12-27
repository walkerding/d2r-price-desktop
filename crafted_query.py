"""Orange crafted equipment query."""
from __future__ import annotations


import json
import re
import urllib.request
from dataclasses import dataclass

import crafted_rules as rules
import core
import yellow_accessory_query as yellow
from d2rprice.models import Query


TYPE_ID="txkbm9"
SUB_TYPES = {"gloves":"pbmuca", "ring":"k1r0uv", "amulet":"xwuxkx"}
LABELS = {k: "橙色手工" + v for k,v in rules.SLOTS.items()}
EXTRA_AFFIXES = rules.EXTRAS
GROUPS={
    "核心词条":("fcr","ias","frw","enhanced_damage","enhanced_defense","attack_rating","max_damage","min_damage","life","mana"),
    "配方词条": (),
    "技能词条": (),
    "属性与恢复":("energy","strength","dexterity","life_steal","mana_steal","replenish_life","fhr","defense","block_chance","faster_block"),
    "抗性与其他":("all_resistance","fire_resistance","cold_resistance","lightning_resistance","poison_resistance","damage_reduction","magic_damage_reduction","requirements_reduction","magic_find","gold_find","poison_length_reduction"),
}


def affix_definition(key, slot):
    if slot not in LABELS:
        raise ValueError("手工查价仅支持戒指、项链和手套。")
    return yellow.affix_definition(key, slot, crafted=True)


def affixes_for_category(category, slot, weapon_category="", base_code=""):
    if not rules.supported(slot, base_code):
        return ()
    if category == "配方词条":
        return tuple(affix_definition(r["key"], slot) for r in rules.extra_rows(slot, base_code))
    if category == "技能词条":
        return yellow.affixes_for_category(category, slot, crafted=True)
    keys = {r["key"] for r in yellow.AFFIXES if slot in r["ranges"]}
    return tuple(affix_definition(k, slot) for k in GROUPS.get(category, ()) if k in keys)


def standardize_listing(raw, slot, weapon_category=""):
    if slot not in LABELS:
        raise ValueError("手工查价仅支持戒指、项链和手套。")
    return yellow.standardize_listing(raw, slot, crafted=True)


@dataclass(frozen=True)
class CraftedCondition:
    key:str;minimum:int;maximum:int


@dataclass(frozen=True)
class CraftedSettings:
    slot:str="ring";base_code:str="";form:str="";sockets:int|None=None;source:str="live";conditions:tuple[CraftedCondition,...]=();season:str="";mode:str="";version:str="";cookie_header:str="";max_pages:int|None=None


def evaluate_rows(rows:list[dict],settings:CraftedSettings)->dict:
    if not rules.supported(settings.slot, settings.base_code):
        raise ValueError("手工查价仅支持戒指、项链和有效手套底材。")
    if settings.slot == "gloves":
        families = {rules.SPECIAL[c.key] for c in settings.conditions if c.key in rules.SPECIAL}
        if settings.base_code:
            families.add(rules.FAMILY[settings.base_code])
        if len(families) > 1:
            raise ValueError("手套配方与词条冲突，请核对底材、击退、压碎性打击和法力回复。")
    converted = yellow.YellowAccessorySettings(
        slot=settings.slot, base_code=settings.base_code, form=settings.form,
        sockets=settings.sockets, conditions=settings.conditions, source=settings.source)
    result = yellow.evaluate_rows(rows, converted, crafted=True)
    result["name"]=LABELS[settings.slot]
    result["route"]="DD373 橙色手工饰品 · "+LABELS[settings.slot]
    return result


def search_terms(settings:CraftedSettings)->tuple[str|None,...]:
    if not settings.conditions:
        return (None,)
    if settings.conditions[0].key == "crushing_blow":
        return ("CB", "压碎", "粉碎")
    d=affix_definition(settings.conditions[0].key,settings.slot)
    return tuple(d.get("aliases") or (d["label"],))[:2]


def fetch_pool(settings:CraftedSettings,progress=None,cancelled=None):
    if settings.slot not in LABELS:
        raise ValueError("不支持该手工部位。")
    if settings.source=="sample":
        data=json.loads((yellow.ROOT/"runtime"/"charm-research"/"crafted-equipment-survey-nonseason.json").read_text(encoding="utf-8"))["parts"]
        return data[rules.SLOTS[settings.slot]],[],False,""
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
        if index==len(terms)-1 and not rows and None not in terms:terms.append(None)
    return list(rows.values()),errors,False,""


def run_query(settings:CraftedSettings,progress=None,cancelled=None):
    evaluate_rows([], settings)
    raw,errors,verified,url=fetch_pool(settings,progress,cancelled)
    result=evaluate_rows(raw,settings);result["fetch_errors"]=errors;result["verification_required"]=verified;result["verification_url"]=url
    return result
