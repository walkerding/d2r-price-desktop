"""Public, submitted query fields; never read editor state or credentials."""
import blue_accessory_query
import blue_armor_query
import blue_helmet_query
import blue_jewel_query
import blue_weapon_query
import crafted_query
import grand_charm_query
import rare_jewel_query
import small_charm_query
import yellow_accessory_query

def criteria(settings):
    # Resolve from the submitted settings, never from mutable editor widgets.
    if settings is None:
        return (), ""
    more_labels, parts, variable_names = _more_fields(settings)
    ranges = getattr(settings, "ranges", None)
    fields = {variable_names.get(key, key): span for key, span in (ranges or {}).items()}
    labels = [*more_labels, *fields]
    providers = (
        (yellow_accessory_query.YellowAccessorySettings, yellow_accessory_query, "slot"),
        (crafted_query.CraftedSettings, crafted_query, "slot"),
        (blue_accessory_query.BlueAccessoryQuerySettings, blue_accessory_query, "slot"),
        (blue_armor_query.BlueArmorQuerySettings, blue_armor_query, "family"),
        (blue_helmet_query.BlueHelmetQuerySettings, blue_helmet_query, "family"),
        (blue_weapon_query.BlueWeaponQuerySettings, blue_weapon_query, ""),
        (grand_charm_query.GrandCharmQuerySettings, grand_charm_query, ""),
        (small_charm_query.SmallCharmQuerySettings, small_charm_query, ""),
        (rare_jewel_query.RareJewelQuerySettings, rare_jewel_query, ""),
        (blue_jewel_query.BlueJewelQuerySettings, blue_jewel_query, ""),
    )
    for kind, module, scope in providers:
        if not isinstance(settings, kind):
            continue
        args = (getattr(settings, scope),) if scope else ()
        for condition in settings.conditions:
            components = getattr(condition, "component_ranges", ()) or (
                (condition.key, condition.minimum, condition.maximum),)
            for key, low, high in components:
                definition = module.affix_definition(key, *args)
                label = definition["label"]
                labels.extend((key, label))
                fields[label] = None if definition.get("presence") else (low, high)
        break
    for label, span in fields.items():
        if not isinstance(span, (tuple, list)) or len(span) != 2:
            parts.append(str(label))
        else:
            low, high = span
            parts.append(f"{label} {low}" if low == high else f"{label} {low}–{high}")
    return tuple(str(k) for k in labels if k), "查询条件：" + ("   ·   ".join(parts) or "未限定额外条件")


# Explicit allow-list: backend controls, cookies and comparison-only "mine" never
# enter a label. A new Settings field must be classified in the coverage test.
FIELD_LABELS = {
    "slot": "部位", "family": "类别", "category": "类别", "weapon_category": "武器类别",
    "base_code": "底材", "weapon_kind": "武器种类", "base_type": "底材类别",
    "runeword_key": "符文之语", "item_key": "目标", "route": "技能路线",
    "form": "形态", "sockets": "孔数", "socket_mode": "孔数", "strength_mode": "力量需求",
    "defense": "防御", "defense_min": "最低防御", "defense_max": "最高防御",
    "enhanced_damage": "强化伤害", "enhanced_defense": "强化防御",
    "enhanced_durability": "增强耐久", "base_enhanced_defense": "底材ED",
    "base_enhanced_durability": "底材增强耐久", "attack_rating": "准确",
    "resistance": "全抗", "all_resistance": "底材全抗", "primary_skill": "主技能",
    "primary_level": "主技能最低等级", "secondary_level": "骨魂最低等级",
    "required_skill": "指定技能", "required_claw_skill": "爪类技能",
    "require_amazon_skill_3": "亚马逊技能 +3", "required_base_skill": "底材弓技能 +3",
    "require_bo": "基础3BO（战斗命令）", "require_bc": "要求战斗指挥（BC）", "require_fi": "要求寻找物品（FI）",
    "upgraded_only": "仅升级版", "abyss_level": "深渊最低等级",
    "miasma_chains_level": "瘴气锁链最低等级", "blessing_hammer": "祝福之锤",
    "focus": "专注", "fist_of_heavens": "天堂之拳", "holy_bolt": "圣光弹",
    "season": "赛季", "version": "游戏版本", "mode": "模式",
}
SPECIAL = {"ranges", "states", "mutex", "skill_conditions", "conditions", "staff"}
NOT_FILTERS = {"mine", "source", "cookie_header", "max_pages", "keyword_limit", "search_mode", "socket_unrestricted", "keyword_terms"}
PRIORITY_WORDS = {"sockets": ("孔",), "socket_mode": ("孔",), "strength_mode": ("力量",),
                  "require_amazon_skill_3": ("亚马逊",), "defense_min": ("防御",),
                  "defense_max": ("防御",), "require_bc": ("BC",), "require_fi": ("FI",),
                  "base_enhanced_durability": ("耐久",), "required_base_skill": ("底材弓技能",), "abyss_level": ("深渊",), "miasma_chains_level": ("瘴气锁链",), "secondary_level": ("骨魂",)}


def _more_fields(settings):
    import sys
    import base_info
    mod = sys.modules[type(settings).__module__]
    item_id = getattr(settings, "item_key", "") or getattr(settings, "runeword_key", "")
    item = getattr(mod, "ITEM_BY_KEY", {}).get(item_id, {})
    labels, parts = [], []
    def add(label, value=None, words=()):
        parts.append(label if value is None else f"{label}：{value}")
        labels.extend(words or (label,))
    if hasattr(settings, "staff"):
        add("类型", "双手法杖" if settings.staff else "精华弓")
    property_aliases = {
        "base_code": ("base",), "item_key": ("item_name","label"), "runeword_key": ("runeword",),
        "strength_mode": ("required_strength",), "defense_min": ("defense",), "defense_max": ("defense",),
        "required_base_skill": ("base_skill_level",), "resistance": ("all_resistance",),
        "all_resistance": ("base_all_resistance",), "enhanced_damage": ("base_enhanced_damage",),
        "attack_rating": ("base_attack_rating",), "enhanced_durability": ("base_enhanced_durability",),
    }
    for name, label in FIELD_LABELS.items():
        if getattr(settings,'skill_conditions',None) is not None and name in {'route','abyss_level','miasma_chains_level','blessing_hammer','focus','fist_of_heavens','holy_bolt','require_bc','require_fi'}:continue
        x = getattr(settings, name, None)
        if name == "sockets" and getattr(settings, "socket_unrestricted", False):
            add("孔数", "不限")
            continue
        if x is None or x is False or x in ("", "不限", "任意"):
            continue
        if name in {"blessing_hammer", "focus", "fist_of_heavens", "holy_bolt"}:
            if not x or (settings.route == "祝福之锤") != (name in {"blessing_hammer", "focus"}):
                continue
        if name == "secondary_level" and (settings.primary_skill != "骨矛" or not x):
            continue
        if name == "miasma_chains_level" and not x:
            continue
        labels.extend("field:" + k for k in (name, *property_aliases.get(name, ())))
        if x is True:
            if name == "require_amazon_skill_3":
                label = "亚马逊弓和十字弓技能 +3" if type(settings).__module__ == "bow_query" else "长矛和标枪技能 +3"
            add(label, words=PRIORITY_WORDS.get(name, ()))
            continue
        if name in {"runeword_key", "item_key"}:
            x = item.get("name") or item.get("label") or x
        elif name == "base_code":
            x = next((b["name"] for b in base_info.BASE_ROWS if b["code"] == x), x)
        elif name == "base_type":
            x = getattr(mod, "BASE_TYPE_LABELS", {}).get(x, x)
        elif name == "slot":
            x = getattr(mod, "LABELS", getattr(mod, "SLOT_LABELS", {})).get(x, x)
        elif name == "family":
            x = getattr(mod, "FAMILY_LABELS", {}).get(x, x)
            family = getattr(mod, "FAMILIES", {}).get(x)
            if isinstance(family, dict):
                x = family.get("name", x)
        elif isinstance(x, (tuple, list)):
            x = ("、" if name == "sockets" else "–").join(map(str, x))
        words = PRIORITY_WORDS.get(name, (label,))
        if name in {"required_skill","primary_skill","required_claw_skill","route","family","slot","base_code","item_key","runeword_key"}:
            words = (str(x),)
        add(label, x, words)
    for name, level in (getattr(settings, "skill_conditions", ()) or ()):
        add(str(name), f"+{level}")
    for name in getattr(settings, "mutex", ()):
        if name and name not in {"不限", "任意"}:
            add("互斥词条", name, (name,))
    for name, value in (getattr(settings, "states", None) or {}).items():
        if value and value not in {"不限", "任意"}:
            add(name, value, (name, value))
    return labels, parts, {v["key"]:v["label"] for v in item.get("variables", ())}
