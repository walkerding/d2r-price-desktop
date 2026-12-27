"""Random prefix eligibility, separate from staffmods and triggered effects.

D2R Reign of the Warlock, MagicPrefix groups 115 and 125.
Keys refer to the game's item types, not translated names.
"""
GLOVES = frozenset(("amazon_bow", "amazon_passive", "amazon_javelin", "assassin_martial"))
HELM = {"barbarian_combat", "assassin_shadow"}
BARB = {"barbarian_combat", "barbarian_masteries", "barbarian_warcries"}
PAL = {"paladin", "paladin_combat", "paladin_offensive"}
SHIELD = PAL | {"paladin_defensive"}
DRUID = {"druid", "druid_summon", "druid_shape", "druid_elemental"}
NECRO = {"necromancer", "necrocurse", "necropoison_bone", "necro_summon"}
WARLOCK = {"warlock", "warlock_demon", "warlock_occult", "warlock_chaos"}
SORC = {"sorceress", "sorceress_fire", "sorceress_lightning", "sorceress_cold"}
ASSASSIN = {"assassin", "assassin_traps", "assassin_shadow", "assassin_martial"}
AMULET = (BARB | {"barbarian", "amazon", "amazon_passive"} | SHIELD | DRUID
          | NECRO | WARLOCK | SORC | ASSASSIN) - {"barbarian_combat"}
CIRCLET = (AMULET | HELM) - {"paladin_combat", "paladin_offensive",
                             "barbarian_warcries", "barbarian_masteries"}
ARMOR = {
    "helm": HELM, "circ": CIRCLET, "phlm": BARB | {"barbarian"},
    "pelt": DRUID, "shie": SHIELD, "ashd": SHIELD, "head": NECRO,
    "grim": WARLOCK, "book": WARLOCK,
}
WEAPON = {}
def _register(types, keys):
    for kind in types.split():
        WEAPON[kind] = keys

_register("bow abow xbow", {"amazon", "amazon_bow"})
_register("aspe spea ajav jave", {"amazon", "amazon_javelin", "barbarian"} | BARB)
_register("h2h h2h2", ASSASSIN)
_register("orb", SORC)
_register("staf", {"sorceress"})
_register("wand", NECRO)
_register("scep", PAL)
_register("knif", WARLOCK | {"necropoison_bone", "necromancer"} | BARB)
_register("swor", PAL | BARB | {"warlock_occult", "barbarian"})
_register("axe taxe tkni", BARB | {"barbarian"})
_register("club", DRUID | BARB | {"barbarian"})
_register("mace", PAL | BARB)
_register("hamm", BARB | {"barbarian", "paladin"})
_register("pole", BARB)
TYPES = {
    "弓": "abow bow", "十字弓": "xbow", "标枪": "jave ajav", "长矛": "aspe spea",
    "爪子": "h2h h2h2", "法球": "orb", "法杖": "staf", "手杖": "wand",
    "权杖": "scep", "匕首": "knif", "剑": "swor", "斧": "axe", "投掷武器": "taxe tkni",
    "钉头锤": "club mace hamm", "长柄武器": "pole",
}


def mana_cap(quality, slot):
    if slot in {"ring", "amulet"}:
        # No recipe selector for jewellery. Include the Caster recipe's +10–20.
        return {"黄装": 90, "手工装": 110, "蓝装": 120}.get(quality)


def allowed(slot, category="", kind="", crafted=False):
    if slot == "amulet":
        return AMULET
    if slot == "gloves":
        return GLOVES
    if slot == "weapon":
        kinds = TYPES.get(category, "").split() or WEAPON
        if kind and kind not in kinds:
            return set()
        pool = WEAPON.get(kind, set()) if kind else set().union(*(WEAPON[k] for k in kinds))
        if category == "战吼武器":
            return pool & {"barbarian", "barbarian_warcries"}
        return pool
    if slot not in {"helmet", "offhand"}:
        return set()
    types = ("helm", "circ", "phlm", "pelt") if slot == "helmet" else ("shie", "ashd", "head", "grim", "book")
    if crafted:
        types = types[:1]
    if kind:
        return ARMOR[kind] if kind in types else set()
    return set().union(*(ARMOR[k] for k in types))


def item_type(base):
    return base.get("d2_type") or base.get("item_type", "")


def filter_hits(skills, classes, pool, maximum):
    def valid(source, high):
        return {k: v for k, v in source.items()
                if k in pool and (v is None or 1 <= v <= high)}
    return valid(skills, maximum), valid(classes, 2)


def check_prefixes(keys, pool):
    if set(keys) - pool:
        raise ValueError("当前部位或底材不能出现该技能，请调整筛选条件。")
    if len(keys) > 1:
        raise ValueError("职业全技能和技能树属于同组前缀，最多选择一项。")
