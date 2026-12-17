"""Yellow rare ring and amulet query."""
from __future__ import annotations

import json
import math
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import blue_accessory_query
import blue_helmet_query
import blue_weapon_query
import body_armor_query
import class_offhand_query
import core
import offhand_shield_query
import white_weapon_bases
from d2rprice.models import Query


ROOT = Path(__file__).resolve().parent
TYPE_ID = "rm8068"
SUB_TYPES = {
    "weapon":"q1fjam","helmet":"k266f1","offhand":"27wujv",
    "body":"qaqnkt","belt":"vaathc","gloves":"1kgwre",
    "boots":"c0gsrx","ring":"64rksx","amulet":"3rwdne",
}
LABELS = {
    "weapon":"黄色亮金武器","helmet":"黄色亮金头盔",
    "offhand":"黄色亮金副手","body":"黄色亮金胸甲",
    "belt":"黄色亮金腰带","gloves":"黄色亮金手套",
    "boots":"黄色亮金鞋子","ring":"黄色亮金戒指",
    "amulet":"黄色亮金项链",
}
AFFIXES = tuple(json.loads((ROOT / "data" / "yellow_accessory_affixes_v1.json").read_text(encoding="utf-8"))["affixes"])
GROUPS = {
    "核心词条": ("fcr", "ias", "frw", "enhanced_damage", "enhanced_defense", "attack_rating", "max_damage", "min_damage", "life", "mana", "amplify_damage"),
    "技能词条": (),
    "底材技能": (),
    "属性与恢复": ("energy", "strength", "dexterity", "life_steal", "mana_steal", "replenish_life", "fhr", "defense", "block_chance", "faster_block"),
    "抗性与其他": ("all_resistance", "fire_resistance", "cold_resistance", "lightning_resistance", "poison_resistance", "damage_reduction", "magic_damage_reduction", "requirements_reduction", "magic_find", "gold_find", "poison_length_reduction", "fire_damage", "cold_damage", "lightning_damage", "poison_damage"),
}
BUNDLE = re.compile(r"送|赠|打包|任选|自选|拍\s*1\s*发\s*[2-9]|拍\s*[2-9]")
BLIND = re.compile(r"未鉴定|未辨识|盲盒|随机发")
SEARCH_ALIAS_OVERRIDES = {
    "life_steal": "吸血",
    "mana_steal": "吸蓝",
}
INITIAL_RESULT_PAGES = 8
BACKGROUND_FETCH_INTERVAL = 1.5
PAGE_SIZE = 20


def _dedupe_bases(*groups):
    result={}
    for group in groups:
        for base in group:
            result.setdefault(base["code"],base)
    return tuple(result.values())

BASE_OPTIONS = {
    "weapon": tuple(white_weapon_bases.ALL_BASES),
    "helmet": _dedupe_bases(
        blue_helmet_query.CIRCLET_BASES,
        blue_helmet_query.GENERAL_BASES,
        blue_helmet_query.BASES["barbarian"],
        blue_helmet_query.BASES["druid"],
    ),
    "offhand": tuple(
        (*offhand_shield_query.GENERAL_BASES,
         *offhand_shield_query.PALADIN_BASES,
         *class_offhand_query.WARLOCK_BASE_DATA["items"],
         *class_offhand_query.NECRO_BASE_DATA["items"])
    ),
    "body": tuple(body_armor_query.BASES),
}
for _slot in ("belt","gloves","boots","ring","amulet"):
    BASE_OPTIONS[_slot] = ()
BASE_BY_CODE = {
    slot: {base["code"]: base for base in bases}
    for slot, bases in BASE_OPTIONS.items()
}
BASE_ALIASES = {
    slot: {
        base["code"]: tuple(dict.fromkeys((
            *base.get("aliases", ()),
            base.get("name", ""),
        )))
        for base in bases
    }
    for slot, bases in BASE_OPTIONS.items()
}


def base_options_for(slot: str, weapon_category: str = "") -> tuple[dict, ...]:
    if slot == "weapon" and weapon_category:
        return tuple(blue_weapon_query.base_options(weapon_category))
    return tuple(BASE_OPTIONS.get(slot, ()))


def _terms(value: str) -> str:
    parts=[]
    for alias in value:
        escaped=re.escape(alias)
        if re.search(r"[A-Za-z]",alias): escaped=rf"(?<![A-Za-z]){escaped}(?![A-Za-z])"
        parts.append(escaped)
    return "|".join(parts)


def _number(title: str, aliases: tuple[str, ...]) -> int | None:
    labels=_terms(aliases)
    for pattern in (rf"(?<!\d)(\d{{1,4}})\s*[%％]?\s*(?:{labels})", rf"(?:{labels})\s*[:：+]?\s*(\d{{1,4}})(?!\d)"):
        match=re.search(pattern,title,re.I)
        if match:return int(match.group(1))
    return None


def _definition(row: dict, slot: str) -> dict:
    low,high=row["ranges"][slot]
    return {**row,"kind":"stat","minimum":low,"maximum":high}


def affix_definition(key: str, slot: str) -> dict:
    if key in blue_weapon_query.ORB_STAFF_BY_KEY:
        return blue_weapon_query.ORB_STAFF_BY_KEY[key]
    if key in blue_weapon_query.CLAW_STAFF_BY_KEY:
        return blue_weapon_query.CLAW_STAFF_BY_KEY[key]
    if key in blue_weapon_query.AMAZON_STAFF_BY_KEY:
        return blue_weapon_query.AMAZON_STAFF_BY_KEY[key]
    if key == "bo":
        return {"key":"bo","label":"战斗命令 BO","kind":"staff_skill","minimum":0,"maximum":3}
    if key in blue_accessory_query.SKILL_BY_KEY:
        return {**blue_accessory_query.SKILL_BY_KEY[key],"kind":"skill_tab","minimum":1,"maximum":2}
    if key in blue_accessory_query.CLASS_BY_KEY:
        return blue_accessory_query.CLASS_BY_KEY[key]
    for row in AFFIXES:
        if row["key"]==key and slot in row["ranges"]:return _definition(row,slot)
    raise ValueError(f"未知黄色饰品词条：{key}")


def affixes_for_category(
    category: str,
    slot: str,
    weapon_category: str = "",
) -> tuple[dict,...]:
    if category=="底材技能":
        if slot != "weapon":
            return ()
        if weapon_category == "法球":
            return tuple(blue_weapon_query.ORB_STAFF_DEFS)
        if weapon_category == "爪子":
            return tuple(blue_weapon_query.CLAW_STAFF_DEFS)
        if weapon_category in {"弓","标枪"}:
            return tuple(blue_weapon_query.AMAZON_STAFF_DEFS)
        return ()
    if category=="技能词条":
        if slot == "amulet":
            return blue_accessory_query.amulet_skill_affixes(2)
        skills=tuple({**r,"kind":"skill_tab","minimum":1,"maximum":2} for r in blue_accessory_query.SKILL_TABS)
        return skills+tuple(blue_accessory_query.CLASS_BY_KEY.values())+(affix_definition("bo",slot),)
    return tuple(_definition(r,slot) for key in GROUPS.get(category,()) for r in AFFIXES if r["key"]==key and slot in r["ranges"])


def standardize_listing(
    raw: dict,
    slot: str,
    weapon_category: str = "",
) -> dict:
    title=raw.get("title") or ""
    allowed_codes = None
    if slot == "weapon" and weapon_category:
        allowed_codes = {
            base["code"]
            for base in blue_weapon_query.base_options(weapon_category)
        }
    aliases=BASE_ALIASES.get(slot,{})
    all_candidates=[]
    for code, values_alias in aliases.items():
        for alias in values_alias:
            if alias and len(alias)>=2 and alias.casefold() in title.casefold():
                all_candidates.append((len(alias),code))
    candidates=[]
    for code, values_alias in aliases.items():
        if allowed_codes is not None and code not in allowed_codes:
            continue
        for alias in values_alias:
            if alias and len(alias)>=2 and alias.casefold() in title.casefold():
                candidates.append((len(alias),code))
    candidates.sort(reverse=True)
    all_candidates.sort(reverse=True)
    base_code=candidates[0][1] if candidates else ""
    base=BASE_BY_CODE.get(slot,{}).get(base_code,{})
    values={}
    for row in AFFIXES:
        if slot not in row["ranges"]:continue
        value=_number(title,tuple(row.get("aliases") or (row["label"],)))
        definition=_definition(row,slot)
        if value is not None and definition["minimum"]<=value<=definition["maximum"]:values[row["key"]]=value
    skills=blue_accessory_query._skill_hits(title)
    classes=blue_accessory_query._class_hits(title)
    staff=blue_helmet_query._staff_values(title,"barbarian")
    if slot=="weapon" and weapon_category=="法球":
        staff.update(blue_weapon_query._orb_staff_values(title))
        skill_title=re.sub(blue_weapon_query.ORB_ALIAS_PATTERN," ",title,flags=re.I)
        skills=blue_accessory_query._skill_hits(skill_title)
    elif slot=="weapon" and weapon_category=="爪子":
        staff.update(blue_weapon_query._claw_staff_values(title))
        skill_title=re.sub(blue_weapon_query.CLAW_ALIAS_PATTERN," ",title,flags=re.I)
        skills=blue_accessory_query._skill_hits(skill_title)
    elif slot=="weapon" and weapon_category in {"弓","标枪"}:
        staff.update(blue_weapon_query._amazon_staff_values(title,weapon_category))
    form="无形" if re.search(r"无形|ETH",title,re.I) else "有形"
    sockets,task_sockets,_=blue_helmet_query._socket_info(title)
    category="candidate"; reason=""
    if BUNDLE.search(title):category="bundle";reason="标题包含多件或搭售"
    elif BLIND.search(title):category="blind";reason="未鉴定或随机发货"
    elif slot=="weapon" and weapon_category and all_candidates and not base_code:
        category="unrecognised";reason=f"已知底材不属于{weapon_category}"
    elif not values and not skills and not classes and not staff and not base and sockets is None:category="unrecognised";reason="没有识别出黄色装备词条"
    return {"module":"yellow_accessory","slot":slot,"title":title,"price":str(raw.get("price") or "0"),"url":raw.get("url") or "","shop_number":raw.get("shop_number") or "","category_group":category,"reason":reason,"base":base.get("name",""),"base_code":base_code,"base_grade":base.get("grade",""),"form":form,"sockets":sockets,"task_sockets":task_sockets,"values":values,"skills":skills,"classes":classes,"staff":staff}


@dataclass(frozen=True)
class YellowAccessoryCondition:
    key:str
    minimum:int
    maximum:int


@dataclass(frozen=True)
class YellowAccessorySettings:
    slot:str="ring";weapon_category:str="";base_code:str="";form:str="";sockets:int|None=None;source:str="live";conditions:tuple[YellowAccessoryCondition,...]=();season:str="";mode:str="";version:str="";cookie_header:str="";max_pages:int|None=None


def evaluate_rows(rows:list[dict],settings:YellowAccessorySettings)->dict:
    if len(settings.conditions)>6:raise ValueError("黄色饰品最多组合6条词缀。")
    seen=set()
    for c in settings.conditions:
        if c.key in seen:raise ValueError("词条重复。")
        seen.add(c.key);d=affix_definition(c.key,settings.slot)
        if c.minimum>c.maximum:raise ValueError(f"{d['label']}低值不能大于高值。")
        if c.minimum<d["minimum"] or c.maximum>d["maximum"]:raise ValueError(f"{d['label']}范围超限。")
    groups={k:[] for k in ("matched","outside","unknown","unrecognised","blind","bundle","over")}
    for raw in rows:
        r=standardize_listing(raw,settings.slot,settings.weapon_category)
        if r["category_group"]!="candidate":r["group"]=r["category_group"];groups[r["group"]].append(r);continue
        fail=False
        if settings.form and settings.slot not in {"ring","amulet"} and r["form"] != settings.form:
            r["group"]="outside";r["reason"]="形态不符合";fail=True
        if not fail and settings.base_code:
            if not r["base_code"]:r["group"]="unknown";r["reason"]="没有写出底材";fail=True
            elif r["base_code"]!=settings.base_code:r["group"]="outside";r["reason"]="不是指定底材";fail=True
        if not fail and settings.sockets is not None:
            if r["sockets"] is None:r["group"]="unknown";r["reason"]="没有写出孔数";fail=True
            elif r["sockets"]!=settings.sockets:r["group"]="outside";r["reason"]="孔数不符合";fail=True
        if fail:groups[r["group"]].append(r);continue
        for c in settings.conditions:
            d=affix_definition(c.key,settings.slot)
            value=r["skills"].get(c.key) if d["kind"]=="skill_tab" else r["classes"].get(c.key) if d["kind"]=="class_skill" else r["staff"].get(c.key) if d["kind"]=="staff_skill" else r["values"].get(c.key)
            if value is None:r["group"]="unknown";r["reason"]=f"没有写出{d['label']}";fail=True;break
            if not c.minimum<=value<=c.maximum:r["group"]="outside";r["reason"]=f"{d['label']} {value} 不在范围";fail=True;break
        if not fail:r["group"]="matched"
        groups[r["group"]].append(r)
    for rs in groups.values():rs.sort(key=lambda r:float(r.get("price") or 0))
    return {"name":LABELS[settings.slot],"route":f"DD373 亮金装备&饰品 · {LABELS[settings.slot]}","pool_size":len(rows),"groups":groups,"fetch_errors":[],"verification_required":False,"standardization":{"structured":sum(bool(r.get("values")) or bool(r.get("skills")) or bool(r.get("classes")) for rs in groups.values() for r in rs),"counts":{"conflict":0}}}


def search_terms(settings:YellowAccessorySettings)->tuple[str|None,...]:
    if not settings.conditions:
        if settings.slot == "weapon" and settings.weapon_category:
            return (settings.weapon_category,)
        return (None,)
    d=affix_definition(settings.conditions[0].key,settings.slot)
    if d["kind"]=="skill_tab":return (d["label"],)
    if d["kind"]=="class_skill":return (d["aliases"][0],)
    aliases=tuple(d.get("aliases") or (d["label"],))
    override=SEARCH_ALIAS_OVERRIDES.get(d["key"])
    if override and override in aliases:
        aliases=(override,)+tuple(alias for alias in aliases if alias!=override)
    return aliases


def _live_channel(settings:YellowAccessorySettings):
    def opener(req, timeout):
        if settings.cookie_header:
            req.add_unredirected_header("Cookie", settings.cookie_header)
        return urllib.request.urlopen(req, timeout=timeout)

    return core.Dd373Channel(core.Fetcher(
        min_interval=BACKGROUND_FETCH_INTERVAL,
        timeout=30,
        ttl=300,
        cache_dir=core.LOCAL_CACHE,
        opener=opener,
    ))


def _page_count(result) -> int:
    total = max(0, int(getattr(result, "total_count", 0) or 0))
    if total:
        return math.ceil(total / PAGE_SIZE)
    if getattr(result, "has_more", False):
        return 2
    return 1 if getattr(result, "listings", ()) else 0


def _batch_metadata(
    *,
    initial_pages: int,
    total_pages: int,
    analyzed_pages: int,
    complete: bool,
) -> dict:
    analyzed_pages = min(analyzed_pages, total_pages)
    return {
        "initial_pages": initial_pages,
        "total_pages": total_pages,
        "analyzed_pages": analyzed_pages,
        "remaining_pages": max(0, total_pages - analyzed_pages),
        "complete": complete,
        "background_pending": total_pages > initial_pages,
    }


def fetch_pool(settings:YellowAccessorySettings,progress=None,cancelled=None):
    if settings.source=="sample":
        path=ROOT/"runtime"/"charm-research"/"yellow-equipment-survey-nonseason.json"
        data=json.loads(path.read_text(encoding="utf-8"))["parts"]
        labels={"weapon":"武器","helmet":"头盔","offhand":"副手","body":"衣服","belt":"腰带","gloves":"手套","boots":"鞋子","ring":"戒指","amulet":"项链"}
        return data[labels[settings.slot]],[],False,""
    realm=core.realm_for(
        settings.season or core.default_realm().season,
        settings.version or "术士君临",
        settings.mode or "普通",
    )
    channel=_live_channel(settings)
    rows={};errors=[];terms=list(search_terms(settings))
    for term in terms:
        page=1
        while settings.max_pages is None or page<=settings.max_pages:
            if cancelled and cancelled():break
            if progress:progress(f"抓取{LABELS[settings.slot]} · {term or '完整分类'} 第 {page} 页…")
            try:
                result=channel.query(Query(kind="keyword" if term else "category",type_id=TYPE_ID,sub_type_id=SUB_TYPES[settings.slot],realm=realm,keyword=term,page=page,order="price"))
            except Exception as exc:
                errors.append(f"{term or '完整分类'} 第 {page} 页：{exc}");break
            if result.warning==core.WARNING_RATE_LIMITED:
                return list(rows.values()),errors+["DD373 返回验证页"],True,result.request_url
            if result.warning==core.WARNING_PARSE_BROKEN:
                errors.append("页面结构无法识别");break
            for item in result.listings:
                rows.setdefault(item.shop_number or item.title,{"title":item.title,"price":str(item.price_cny),"url":item.url,"shop_number":item.shop_number})
            if not result.has_more:break
            page+=1
    return list(rows.values()),errors,False,""


def run_query_batched(
    settings:YellowAccessorySettings,
    progress=None,
    cancelled=None,
    partial_callback=None,
    notice_callback=None,
    initial_pages:int=INITIAL_RESULT_PAGES,
):
    """Fetch a quick first batch, then finish the remaining pages in place."""
    if settings.source=="sample":
        result=run_query(settings,progress,cancelled)
        result["fetch_batch"]=_batch_metadata(
            initial_pages=initial_pages,
            total_pages=1,
            analyzed_pages=1,
            complete=True,
        )
        return result

    realm=core.realm_for(
        settings.season or core.default_realm().season,
        settings.version or "术士君临",
        settings.mode or "普通",
    )
    channel=_live_channel(settings)
    rows={};errors=[];plans=[]
    total_pages=0;analyzed_pages=0
    verification_required=False;verification_url=""
    failed_pages=0;was_cancelled=False

    def collect(result) -> None:
        for item in result.listings:
            rows.setdefault(item.shop_number or item.title,{
                "title":item.title,
                "price":str(item.price_cny),
                "url":item.url,
                "shop_number":item.shop_number,
            })

    def fetch_page(term:str|None,page:int,stage:str):
        nonlocal analyzed_pages,failed_pages,was_cancelled
        nonlocal verification_required,verification_url
        if cancelled and cancelled():
            was_cancelled=True
            return None
        if progress:
            if stage=="后台分析" and total_pages:
                next_page=min(total_pages,analyzed_pages+1)
                stage_text=(
                    f"后台分析 {next_page}/{total_pages} 页"
                    f" · 剩余 {max(0,total_pages-analyzed_pages)} 页"
                )
            else:
                next_page=min(initial_pages,analyzed_pages+1)
                stage_text=f"首批抓取 {next_page}/{initial_pages} 页"
            progress(
                f"{stage_text} · {LABELS[settings.slot]} · "
                f"{term or '完整分类'} 第 {page} 页…"
            )
        try:
            result=channel.query(Query(
                kind="keyword" if term else "category",
                type_id=TYPE_ID,
                sub_type_id=SUB_TYPES[settings.slot],
                realm=realm,
                keyword=term,
                page=page,
                order="price",
            ))
        except Exception as exc:
            errors.append(f"{term or '完整分类'} 第 {page} 页：{exc}")
            failed_pages+=1
            return None
        analyzed_pages+=1
        if result.warning==core.WARNING_RATE_LIMITED:
            errors.append(f"{term or '完整分类'} 第 {page} 页：DD373 返回验证页")
            verification_required=True
            verification_url=result.request_url
            return None
        if result.warning==core.WARNING_PARSE_BROKEN:
            errors.append(f"{term or '完整分类'} 第 {page} 页：页面结构无法识别")
            failed_pages+=1
            return None
        collect(result)
        return result

    def build_result(complete:bool) -> dict:
        result=evaluate_rows(list(rows.values()),settings)
        result["fetch_errors"]=errors
        result["verification_required"]=verification_required
        result["verification_url"]=verification_url
        result["cancelled"]=was_cancelled
        result["fetch_batch"]=_batch_metadata(
            initial_pages=initial_pages,
            total_pages=total_pages,
            analyzed_pages=analyzed_pages,
            complete=complete,
        )
        return result

    terms=list(search_terms(settings))
    for term in terms:
        result=fetch_page(term,1,"首批抓取")
        if verification_required or was_cancelled:
            return build_result(False)
        if result is None:
            continue
        pages=_page_count(result)
        if settings.max_pages is not None:
            pages=min(pages,max(0,settings.max_pages))
        plans.append((term,pages))
        total_pages+=pages

    if total_pages>initial_pages and notice_callback:
        notice_callback({
            "initial_pages":initial_pages,
            "total_pages":total_pages,
            "slot":settings.slot,
        })

    max_planned_pages=max((pages for _,pages in plans),default=1)
    remaining_tasks=[
        (term,page)
        for page in range(2,max_planned_pages+1)
        for term,pages in plans
        if page<=pages
    ]
    first_batch_budget=max(0,initial_pages-analyzed_pages)
    for term,page in remaining_tasks[:first_batch_budget]:
        fetch_page(term,page,"首批抓取")
        if verification_required or was_cancelled:
            break

    if total_pages>initial_pages and partial_callback and not verification_required:
        partial_callback(build_result(False))

    if not verification_required and not was_cancelled:
        for term,page in remaining_tasks[first_batch_budget:]:
            fetch_page(term,page,"后台分析")
            if verification_required or was_cancelled:
                break

    complete=(
        not verification_required
        and not was_cancelled
        and failed_pages==0
        and analyzed_pages>=total_pages
    )
    return build_result(complete)


def run_query(settings:YellowAccessorySettings,progress=None,cancelled=None):
    raw,errors,verified,url=fetch_pool(settings,progress,cancelled)
    result=evaluate_rows(raw,settings)
    result["fetch_errors"]=errors;result["verification_required"]=verified;result["verification_url"]=url
    return result
