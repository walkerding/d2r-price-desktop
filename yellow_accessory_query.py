"""Yellow rare ring and amulet query."""
from __future__ import annotations
import market_skill_aliases as market
import socket_evidence as socket_info

import affix_rules as rules
import crafted_rules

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
    "抗性与其他": ("all_resistance", "fire_resistance", "cold_resistance", "lightning_resistance", "poison_resistance", "damage_reduction", "magic_damage_reduction", "requirements_reduction", "magic_find", "gold_find", "poison_length_reduction"),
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

# Derive tier from the actual family links. The legacy grade field is
# incomplete for several exceptional and elite armour rows.
def armour_choices(*kinds):
    from base_info import BASE_ROWS
    result = []
    for kind in kinds:
        rows = [r for r in BASE_ROWS if r["item_type"] == kind]
        families = list(dict.fromkeys(r["norm_code"] for r in rows))
        def tier(row):
            code = row["code"]
            return 2 if code == row["elite_code"] else 1 if code == row["exceptional_code"] else 0
        for row in sorted(rows, key=lambda r:(families.index(r["norm_code"]),tier(r))):
            level = tier(row)
            if kind == "shie" and level != 2:
                continue
            group = {"head":"死灵法师", "grim":"术士", "ashd":"圣骑士", "shie":"通用盾牌"}.get(kind,"")
            result.append({**row, "name":{"lbl":"饰带","mbl":"扣带"}.get(row["code"],row["name"]), "grade":("普通","扩展","精华")[level],
                           "aliases":row.get("names",()), "section":group})
    return tuple(result)


BASE_OPTIONS = {
    "weapon": tuple(white_weapon_bases.ALL_BASES),
    "helmet": armour_choices("helm", "circ", "phlm", "pelt"),
    "offhand": armour_choices("shie","ashd","head","grim"),
    "body": tuple(body_armor_query.BASES),
    "boots": armour_choices("boot"),
    "gloves": armour_choices("glov"),
    "belt": armour_choices("belt"),
    "ring": (), "amulet": (),
}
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


def _definition(row: dict, slot: str, crafted=False) -> dict:
    low,high=row["ranges"][slot]
    if row["key"] == "mana":
        high = rules.mana_cap("手工装" if crafted else "黄装", slot) or high
    if crafted:
        high = crafted_rules.limit(slot, row["key"], high)
    return {**row,"kind":"stat","minimum":low,"maximum":high}


def affix_definition(key: str, slot: str, crafted=False) -> dict:
    if crafted:
        for extra in crafted_rules.extra_rows(slot):
            if extra["key"] == key:
                return {**extra, "kind":"stat"}
    if key in blue_accessory_query.SKILL_BY_KEY or key in blue_accessory_query.CLASS_BY_KEY:
        rules.check_prefixes([key], rules.allowed(slot, crafted=crafted))
    if slot=="helmet" and not crafted:
        for family in ("barbarian","druid"):
            if key in {r["key"] for r in blue_helmet_query.STAFF_SKILLS[family]}:
                return blue_helmet_query.affix_definition(key,family)
    if key in {"bo","bc","fi"} or key.startswith("staff:") and slot!="weapon":
        raise ValueError("当前装备不支持单项底材技能。")
    if key in blue_weapon_query.EXTRA_BY_KEY:
        return blue_weapon_query.EXTRA_BY_KEY[key]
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
        if row["key"]==key and slot in row["ranges"]:return _definition(row,slot,crafted)
    raise ValueError(f"未知黄色饰品词条：{key}")


def affixes_for_category(
    category: str,
    slot: str,
    weapon_category: str = "",
    base_code: str = "",
    crafted: bool = False,
) -> tuple[dict,...]:
    kind = rules.item_type(BASE_BY_CODE.get(slot, {}).get(base_code, {}))
    if category == "底材技能":
        if slot == "weapon":
            return blue_weapon_query.staff_options(weapon_category, kind)
        if slot == "helmet" and not crafted:
            helmet_families=("barbarian",) if kind=="phlm" else ("druid",) if kind=="pelt" else ("barbarian","druid") if not kind else ()
            return tuple(blue_helmet_query.affix_definition(r["key"],family) for family in helmet_families for r in blue_helmet_query.STAFF_SKILLS[family])
        return ()
    if category == "技能词条":
        if slot == "amulet":
            return blue_accessory_query.amulet_skill_affixes(2)
        pool = rules.allowed(slot, weapon_category, kind, crafted)
        return tuple(affix_definition(k, slot, crafted) for k in (
            *blue_accessory_query.SKILL_BY_KEY, *blue_accessory_query.CLASS_BY_KEY
        ) if k in pool)
    return tuple(_definition(r,slot) for key in GROUPS.get(category,()) for r in AFFIXES if r["key"]==key and slot in r["ranges"])


def standardize_listing(
    raw: dict,
    slot: str,
    weapon_category: str = "",
    crafted: bool = False,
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
                if slot=="belt" and alias=="腰带":
                    continue  # both Sash and Belt share this translation
                primary = alias == BASE_BY_CODE[slot][code]["name"]
                candidates.append((len(alias),code,primary))
    candidates.sort(key=lambda c:(c[0],c[2],c[1]),reverse=True)
    all_candidates.sort(reverse=True)
    base_code=candidates[0][1] if candidates else ""
    base=BASE_BY_CODE.get(slot,{}).get(base_code,{})
    values={}
    for row in AFFIXES:
        if slot not in row["ranges"]:continue
        if row.get("presence"):
            pattern = _terms(row["aliases"])
            hit = re.search(pattern, title, re.I)
            if hit and not re.search(r"(?:没有|不带|无|未带|不含)\s*$", title[:hit.start()]):
                values[row["key"]] = True
            continue
        source = re.sub(r"命中(?:时)?\s*(?=有|释放|施放|触发)", " ", title) if row["key"]=="attack_rating" else title
        value=_number(source,tuple(row.get("aliases") or (row["label"],)))
        definition=_definition(row,slot,crafted)
        if value is not None and definition["minimum"]<=value<=definition["maximum"]:values[row["key"]]=value
    if crafted:
        for extra in crafted_rules.extra_rows(slot, base_code):
            if extra.get("presence"):
                if re.search(r"击退|(?<![a-z])KB(?![a-z])", title, re.I) and not re.search(r"(?:无|不带|没有)\s*(?:击退|KB)", title, re.I):
                    values[extra["key"]] = True
            else:
                value = _number(title, extra["aliases"])
                if value is not None and extra["minimum"] <= value <= extra["maximum"]:
                    values[extra["key"]] = value
    skills=blue_accessory_query._skill_hits(title)
    classes=blue_accessory_query._class_hits(title)
    staff={}
    if slot=="helmet" and not crafted:
        kind=rules.item_type(base)
        for family in (("barbarian",) if kind=="phlm" else ("druid",) if kind=="pelt" else ("barbarian","druid") if not kind else ()):
            staff.update(blue_helmet_query._staff_values(title,family))
    if slot == "weapon" and weapon_category in blue_weapon_query.EXTRA_STAFF:
        staff.update(blue_weapon_query._orb_staff_values(title, blue_weapon_query.EXTRA_STAFF[weapon_category]))
    if slot=="weapon" and weapon_category=="法球":
        staff.update(blue_weapon_query._orb_staff_values(title))
        skill_title=market.mask({r["key"]:tuple(dict.fromkeys((r["label"],*r["aliases"]))) for r in blue_weapon_query.ORB_STAFF_DEFS},title)
        skills=blue_accessory_query._skill_hits(skill_title)
    elif slot=="weapon" and weapon_category=="爪子":
        staff.update(blue_weapon_query._claw_staff_values(title))
        skill_title=market.mask(blue_weapon_query.claw_query.SKILL_ALIASES_BY_NAME,title)
        skills=blue_accessory_query._skill_hits(skill_title)
    elif slot=="weapon" and weapon_category in {"弓","标枪","长矛"}:
        staff.update(blue_weapon_query._amazon_staff_values(title,weapon_category))
    pool = rules.allowed(slot, weapon_category, rules.item_type(base), crafted)
    skills, classes = rules.filter_hits(skills, classes, pool, 2)
    if staff:
        options = affixes_for_category("底材技能", slot, weapon_category, base_code, crafted)
        staff = {r["key"]: staff[r["key"]] for r in options if r["key"] in staff}
    form="无形" if re.search(r"无形|ETH",title,re.I) else "有形"
    sockets,task_sockets,_=blue_helmet_query._socket_info(title)
    category="candidate"; reason=""
    if BUNDLE.search(title):category="bundle";reason="标题包含多件或搭售"
    elif BLIND.search(title):category="blind";reason="未鉴定或随机发货"
    elif slot=="weapon" and weapon_category and all_candidates and not base_code:
        category="unrecognised";reason=f"已知底材不属于{weapon_category}"
    elif crafted and not crafted_rules.supported(slot, base_code):
        category="unrecognised";reason="不支持该手工底材"
    elif not values and not skills and not classes and not staff and not base and sockets is None:category="unrecognised";reason="没有识别出黄色装备词条"
    return {"module":"crafted" if crafted else "yellow_accessory","slot":slot,"title":title,"price":str(raw.get("price") or "0"),"url":raw.get("url") or "","shop_number":raw.get("shop_number") or "","category_group":category,"reason":reason,"base":base.get("name",""),"base_code":base_code,"base_grade":base.get("grade",""),"form":form,"sockets":sockets,"task_sockets":task_sockets,"values":values,"skills":skills,"classes":classes,"staff":staff}


@dataclass(frozen=True)
class YellowAccessoryCondition:
    key:str
    minimum:int
    maximum:int


@dataclass(frozen=True)
class YellowAccessorySettings:
    slot:str="ring";weapon_category:str="";base_code:str="";form:str="";sockets:int|None=None;source:str="live";conditions:tuple[YellowAccessoryCondition,...]=();season:str="";mode:str="";version:str="";cookie_header:str="";max_pages:int|None=None


def evaluate_rows(rows:list[dict],settings:YellowAccessorySettings, *, crafted=False)->dict:
    import item_capabilities as capabilities
    capability_family_codes = list([b["code"] for b in base_options_for(settings.slot, settings.weapon_category)])
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'crafted' if crafted else 'yellow', settings.slot)
    if len(settings.conditions)>6:raise ValueError("黄色饰品最多组合6条词缀。")
    seen=set()
    checks = []
    prefixes = []
    kind = rules.item_type(BASE_BY_CODE.get(settings.slot, {}).get(settings.base_code, {}))
    pool = rules.allowed(settings.slot, settings.weapon_category, kind, crafted)
    for c in settings.conditions:
        if c.key in seen:raise ValueError("词条重复。")
        seen.add(c.key);d=affix_definition(c.key,settings.slot,crafted)
        if d["kind"] in ("skill_tab", "class_skill"):
            prefixes.append(c.key)
            rules.check_prefixes(prefixes, pool)
        if d["kind"] == "staff_skill":
            options = affixes_for_category("底材技能", settings.slot, settings.weapon_category, settings.base_code, crafted)
            if c.key not in {r["key"] for r in options}:
                raise ValueError("当前底材不能出现该技能。")
        field = {"skill_tab": "skills", "class_skill": "classes", "staff_skill": "staff"}.get(d["kind"], "values")
        checks.append((c, d, field))
        if d.get("presence"):continue
        if c.minimum>c.maximum:raise ValueError(f"{d['label']}低值不能大于高值。")
        if c.minimum<d["minimum"] or c.maximum>d["maximum"]:raise ValueError(f"{d['label']}范围超限。")
    groups={k:[] for k in ("matched","outside","unknown","unrecognised","blind","bundle","over")}
    for raw in rows:
        r=standardize_listing(raw,settings.slot,settings.weapon_category,crafted)
        if settings.slot in {'ring','amulet','gloves','boots','belt'}:
            # These slots cannot have sockets; retain explicit illegal evidence for capability validation,
            # but do not add an assumed-zero display field when absent.
            ev=socket_info.parse(r.get('title',''),raw.get('dd373_labels',()))
            if ev['conflict'] or ev['current'] is not None or ev['task'] is not None:
                socket_info.enrich(r,raw,'category_group')
        else:
            socket_info.enrich(r,raw,'category_group')
        if capabilities.union_socket_cap(capability_family_codes,'crafted' if crafted else 'yellow',settings.slot)==0:
            socket_info.non_socketable(r)
        capabilities.flag_impossible_row(r, 'category_group', capability_family_codes, 'crafted' if crafted else 'yellow', settings.slot)
        if r["category_group"]!="candidate":r["group"]=r["category_group"];groups[r["group"]].append(r);continue
        missing, outside = [], []
        if settings.form and settings.slot not in {"ring","amulet"} and r["form"] != settings.form:
            outside.append("形态不符合")
        if settings.base_code:
            if not r["base_code"]:
                missing.append("没有写出底材")
            elif r["base_code"] != settings.base_code:
                outside.append("不是指定底材")
        if settings.sockets is not None:
            if r["sockets"] is None:
                missing.append("没有写出孔数")
            elif r["sockets"] != settings.sockets:
                outside.append("孔数不符合")
        conflict = prefixes and sum(v is not None for v in (*r["skills"].values(), *r["classes"].values())) > 1
        if conflict:
            missing.append("标题包含多个互斥的技能前缀，请核对原图")
        for c, d, field in checks:
            if conflict and field in ("skills", "classes"):
                continue
            value = r[field].get(c.key)
            if value is None:
                missing.append(f"没有写出{d['label']}")
            elif not d.get("presence") and not c.minimum <= value <= c.maximum:
                outside.append(f"{d['label']} {value} 不在范围")
        # Missing evidence cannot undo a known mismatch. Keep explanations stable too.
        r["group"] = "outside" if outside else "unknown" if missing else "matched"
        if outside or missing:
            r["reason"] = "；".join(sorted(outside or missing))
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
    import item_capabilities as capabilities
    capability_family_codes = list([b["code"] for b in base_options_for(settings.slot, settings.weapon_category)])
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'yellow', settings.slot)
    evaluate_rows([], settings)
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
    import item_capabilities as capabilities
    capability_family_codes = list([b["code"] for b in base_options_for(settings.slot, settings.weapon_category)])
    capability_codes = capabilities.query_codes(getattr(settings, "base_code", ""), capability_family_codes)
    settings = capabilities.checked_settings(settings, capability_codes, 'yellow', settings.slot)
    evaluate_rows([], settings)
    raw,errors,verified,url=fetch_pool(settings,progress,cancelled)
    result=evaluate_rows(raw,settings)
    result["fetch_errors"]=errors;result["verification_required"]=verified;result["verification_url"]=url
    return result
