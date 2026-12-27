"""Skill-first candidate retrieval. Existing local filters remain authoritative."""
import market_skill_aliases as market
import importlib

def _selected(settings):
    module=type(settings).__module__.split('.')[-1]
    pairs=getattr(settings,'skill_conditions',None)
    if module=='barbarian_helm_query':
        extra=tuple(n for n,v in (pairs or ()) if v>0)
        return tuple(dict.fromkeys((('战斗命令',) if getattr(settings,'require_bo',False) else ())+extra+ (('战斗指挥',) if getattr(settings,'require_bc',False) else ())+(('寻找物品',) if getattr(settings,'require_fi',False) else ())))
    if pairs is not None and pairs:return tuple(n for n,v in pairs if v>0)
    if pairs is not None and module in {'dagger_query','scepter_query','small_scepter_query','claw_query'}:return ()
    if module=='dagger_query':return tuple(n for n,v in (('深渊',settings.abyss_level),('瘴气锁链',settings.miasma_chains_level)) if v)
    if module=='scepter_query':return tuple(n for n,v in ((('祝福之锤',settings.blessing_hammer),('专注',settings.focus)) if settings.route=='祝福之锤' else (('天堂之拳',settings.fist_of_heavens),('圣光弹',settings.holy_bolt))) if v)
    if module in {'wand_query','druid_helm_query','class_offhand_query'}:
        p=getattr(settings,'primary_skill','不限');out=[p] if p and p!='不限' else []
        if module=='wand_query' and p=='骨矛' and getattr(settings,'secondary_level',0):out.append('骨魂')
        return tuple(out)
    # Amazon class-tree skill bonus may be advertised simply as 3技能, 3弓, or omitted.
    # Until coverage is proven, preserve the selected base route rather than
    # assume a skill-only keyword accounts for these listings.
    return ()

def _aliases(settings,name):
    module=type(settings).__module__.split('.')[-1];m=importlib.import_module(module)
    family={'dagger_query':'warlock','scepter_query':'paladin','small_scepter_query':'paladin','barbarian_helm_query':'barbarian','druid_helm_query':'druid','wand_query':'necromancer','claw_query':'assassin','bow_query':'sorceress'}.get(module)
    if module=='class_offhand_query':family='warlock' if settings.family=='warlock_book' else 'necromancer'
    import white_specific_skills as specific
    out=[name,*specific.ALIASES.get(family,{}).get(name,())]
    if module=='bow_query' and getattr(settings,'staff',False):out.extend(m.STAFF_NAMES.get(name,()))
    if module=='claw_query':out.extend(m.SKILL_ALIASES_BY_NAME.get(name,()))
    if module=='wand_query':out.extend(m.SKILL_ALIASES.get(name,()))
    if module=='druid_helm_query':out.extend(a for a,n in m.ALIAS_TO_SKILL.items() if n==name)
    if module=='class_offhand_query':out.extend(a for a,n in m.FAMILIES[settings.family]['aliases'].items() if n==name)
    if name=='天堂之拳':out.append('天泉')
    # Do not prepend a numeric level or combine separate required terms.
    return market.search_terms(family,name,tuple(x.strip() for x in out if isinstance(x,str) and x.strip() and not any(c.isdigit() for c in x)))

def skill_terms(settings):
    mode=getattr(settings,'search_mode','fast')
    if mode not in {'fast','full'}:raise ValueError('未知检索模式')
    chosen=_selected(settings)
    if not chosen:return ()
    # All chosen skills are necessary. Choose a single condition deterministically,
    # prefer a specific distinct skill over generic stat-like word(s).
    anchor=next((n for n in chosen if n not in {'力量','精力','专注','祈祷','反抗'}),chosen[0])
    result=[];seen=set()
    for alias in _aliases(settings,anchor):
        if anchor in {'力量','精力'} and alias == anchor:continue
        k=alias.casefold()
        if k not in seen:seen.add(k);result.append(alias)
    return tuple(result)

def terms(settings,legacy):
    keywords=skill_terms(settings);legacy=tuple(legacy)
    if not keywords:return legacy
    if getattr(settings,'search_mode','fast')=='full':return tuple(dict.fromkeys((*keywords,*legacy)))
    return keywords

def helm_terms(settings):
    keywords=skill_terms(settings)
    if not keywords:return ()
    # Full category scan already includes any keyword hits, so avoid duplicate requests.
    return () if getattr(settings,'search_mode','fast')=='full' else keywords

def describe(settings):
    keywords=skill_terms(settings);mode=getattr(settings,'search_mode','fast')
    fast=bool(keywords) and mode=='fast'
    if not fast and type(settings).__module__.split('.')[-1] in {'barbarian_helm_query','druid_helm_query'}:keywords=()
    return {'mode':'fast' if fast else 'full','terms':list(keywords),
            'coverage':'按已收录必要技能别称检索，并非全量；未注明技能或新别称可能漏单' if fast else '原有底材/类别补查（仍受平台、页数及网络状态限制）'}
