"""Read-only descriptions of recognized DD373 listing evidence."""
import re
import blue_accessory_query
import blue_armor_query
import blue_helmet_query
import blue_jewel_query
import blue_weapon_query
import body_armor_runeword_query
import crafted_query
import grand_charm_query
import helmet_runeword_query
import rare_jewel_query
import set_query
import shield_runeword_query
import small_charm_query
import weapon_runeword_query
import yellow_accessory_query


class Evidence(str):
    """One visible fact, keyed independently of its translated label."""
    def __new__(cls, key, label, value, source):
        prefix = "挂单最终值：" if source == "final" else ""
        text = prefix + (str(label) if value is True else f"{label}={value}")
        fact = super().__new__(cls, text)
        fact.key, fact.label, fact.source = key, label, source
        return fact


def detail_field(key, text):
    """A standalone structured property, not a variable with the same label."""
    fact = str.__new__(Evidence, text)
    fact.key, fact.label, fact.source = "field:" + key, None, "property"
    return fact


def value_fields(values, labels, source="intrinsic"):
    return [Evidence(key, labels.get(key, key), value, source)
            for key, value in values.items()]


def _format_yellow_accessory(row, bits):
    module=crafted_query if row.get("module")=="crafted" else yellow_accessory_query
    bits.append(module.LABELS[row.get("slot") or "ring"])
    if row.get("base"):
        bits.append(detail_field("base", f"底材：{row['base']}（{row.get('base_grade') or '未知'}）"))
    if row.get("form") and row.get("slot") not in {"ring","amulet"}:
        bits.append(detail_field("form", f"形态：{row['form']}"))
    if row.get("sockets") is not None:
        text=f"孔数：{row['sockets']}"
        if row.get("task_sockets") is not None:text+=f"（任务可赌{row['task_sockets']}孔）"
        bits.append(text)
    values=row.get("values") or {}
    if values:
        labels={r["key"]:r["label"] for r in yellow_accessory_query.AFFIXES}
        if row.get("module") == "crafted":
            labels.update({r["key"]:r["label"] for r in crafted_query.EXTRA_AFFIXES})
        bits.extend(value_fields(values, labels))
    for k,v in (row.get("skills") or {}).items():
        if k in blue_accessory_query.SKILL_BY_KEY: bits.append(f"技能树：{blue_accessory_query.SKILL_BY_KEY[k]['label']} +{v}")
    for k,v in (row.get("classes") or {}).items():
        if k in blue_accessory_query.CLASS_BY_KEY: bits.append(f"职业全技能：{blue_accessory_query.CLASS_BY_KEY[k]['label']} +{v}")
    for k,v in (row.get("staff") or {}).items():
        try:
            name = module.affix_definition(k, row.get("slot") or "ring")["label"]
        except ValueError:
            name = k.split(":")[-1]
        bits.append(f"底材技能：{name} +{v}")


def _format_blue_weapon(row, bits):
    bits.append(detail_field("category", f"蓝色魔法武器 · {row.get('category') or ''}"))
    if row.get("base"):
        bits.append(detail_field("base", f"底材：{row['base']}（{row.get('base_grade') or '未知'}）"))
    if row.get("sockets") is not None:
        text = f"孔数：{row['sockets']}"
        if row.get("task_sockets") is not None:
            text += f"（任务可赌{row['task_sockets']}孔）"
        bits.append(text)
    values = row.get("values") or {}
    if values:
        labels = {item["key"]: item["label"] for item in blue_weapon_query.AFFIXES}
        bits.extend(value_fields(values, labels))
    for key, value in (row.get("skills") or {}).items():
        if key in blue_accessory_query.SKILL_BY_KEY:
            bits.append(f"技能树：{blue_accessory_query.SKILL_BY_KEY[key]['label']} +{value}")
    for key, value in (row.get("classes") or {}).items():
        if key in blue_accessory_query.CLASS_BY_KEY:
            bits.append(f"职业全技能：{blue_accessory_query.CLASS_BY_KEY[key]['label']} +{value}")
    for key, value in (row.get("staff") or {}).items():
        try:
            label = blue_weapon_query.affix_definition(key)["label"]
        except ValueError:
            label = key.upper()
        bits.append(f"底材技能：{label} +{value}")


def _format_blue_helmet(row, bits):
    bits.append(
        blue_helmet_query.family_label(
            row.get("family") or "circlet"
        )
    )
    if row.get("base"):
        bits.append(detail_field("base", f"底材：{row['base']}（{row.get('base_grade') or '未知'}）"))
    if row.get("sockets") is not None:
        socket_text = f"孔数：{row['sockets']}"
        if row.get("task_sockets") is not None:
            socket_text += (
                f"（任务可赌{row['task_sockets']}孔）"
            )
        bits.append(socket_text)
    values = row.get("values") or {}
    if values:
        labels = {
            item["key"]: item["label"]
            for item in blue_helmet_query.AFFIXES
        }
        bits.extend(value_fields(values, labels))
    for key, value in (row.get("skills") or {}).items():
        skill = blue_accessory_query.SKILL_BY_KEY[key]
        bits.append(
            f"技能树：{skill['label']}"
            + (f" +{value}" if value is not None else "")
        )
    for key, value in (row.get("classes") or {}).items():
        skill = blue_accessory_query.CLASS_BY_KEY[key]
        bits.append(
            f"职业全技能：{skill['label']}"
            + (f" +{value}" if value is not None else "")
        )
    for key, value in (row.get("staff") or {}).items():
        try:
            definition = blue_helmet_query.affix_definition(
                key, row.get("family") or "barbarian"
            )
            label = definition["label"]
        except ValueError:
            label = key
        bits.append(f"底材技能：{label} +{value}")


def _format_blue_armor(row, bits):
    bits.append(
        blue_armor_query.family_label(
            row.get("family") or "body"
        )
    )
    if row.get("base"):
        bits.append(detail_field("base", f"底材：{row['base']}（{row.get('base_grade') or '未知'}）"))
    if row.get("sockets") is not None:
        bits.append(detail_field("sockets", f"孔数：{row['sockets']}"))
    if row.get("defense") is not None:
        bits.append(detail_field("defense", f"防御：{row['defense']}"))
    values = row.get("values") or {}
    if values:
        labels = {
            item["key"]: item["label"]
            for item in blue_armor_query.AFFIXES
        }
        bits.extend(value_fields(values, labels))


def _format_blue_accessory(row, bits):
    bits.append(
        blue_accessory_query.slot_label(row.get("slot") or "ring")
    )
    values = row.get("values") or {}
    if values:
        labels = {
            item["key"]: item["label"]
            for item in blue_accessory_query.AFFIXES
        }
        bits.extend(value_fields(values, labels))
    for key, value in (row.get("skills") or {}).items():
        skill = blue_accessory_query.SKILL_BY_KEY[key]
        bits.append(
            f"技能树：{skill['label']}"
            + (f" +{value}" if value is not None else "")
        )
    for key, value in (row.get("classes") or {}).items():
        skill = blue_accessory_query.CLASS_BY_KEY[key]
        bits.append(
            f"职业全技能：{skill['label']}"
            + (f" +{value}" if value is not None else "")
        )
    if not bits[1:]:
        bits.append("词条：未识别")


def _format_blue_jewel(row, bits):
    bits.append("蓝色魔法珠宝")
    values = row.get("values") or {}
    if values:
        labels = {
            item["key"]: item["label"]
            for item in (
                *blue_jewel_query.AFFIXES,
                *blue_jewel_query.EXTRA_COMPONENTS.values(),
            )
        }
        bits.extend(value_fields(values, labels))
    else:
        bits.append("词条：未识别")


def _format_rare_jewel(row, bits):
    bits.append("黄色亮金珠宝")
    values = row.get("values") or {}
    if values:
        labels = {
            item["key"]: item["label"]
            for item in (
                *rare_jewel_query.AFFIXES,
                *rare_jewel_query.EXTRA_COMPONENTS.values(),
            )
        }
        bits.extend(value_fields(values, labels))
    else:
        bits.append("词条：未识别")


def _format_small_charm(row, bits):
    bits.append("蓝色小型护身符")
    values = row.get("values") or {}
    if values:
        labels = {
            item["key"]: item["label"]
            for item in small_charm_query.SUFFIXES
        }
        bits.extend(value_fields(values, labels))
    else:
        bits.append("词条：未识别")


def _format_grand_charm(row, bits):
    bits.append("蓝色超大护身符")
    if row.get("skill_tab"):
        bits.append(f"技能板：{row['skill_tab']}")
    else:
        bits.append("技能板：未识别")
    if row.get("suffixes"):
        labels = {
            item["key"]: item["label"]
            for item in grand_charm_query.SUFFIXES
        }
        bits.extend(value_fields(row["suffixes"], labels))
    else:
        bits.append("后缀：未识别")


def _format_currency(row, bits):
    bits.append(detail_field("label", f"通货：{row['label']}"))
    bits.append(f"分类：{row['card']}")
    if row.get("quantity") is not None:
        bits.append(f"数量：{row['quantity']}")
    if row.get("unit_price"):
        bits.append(f"单价：{row['unit_price']}元")
    if row.get("ratio_text"):
        bits.append(f"比例：{row['ratio_text']}")
    if row.get("stock") is not None:
        bits.append(f"库存：{row['stock']}")
    if row.get("ship_eta"):
        bits.append(f"发货：{row['ship_eta']}")
    if row.get("variant"):
        bits.append(f"平台分类：{row['variant']}")


def _format_character_body_armor(row, bits):
    bits.append(detail_field("base", f"底材：{row['base']}（{row['base_grade']}）"))
    if row.get("defense") is not None:
        source = row.get("defense_source")
        source_note = {
            "derived": "（由ED推导）",
            "suspected_ed_typo": "（疑似最终防御写成ED）",
            "contextual": "（按上下文识别）",
        }.get(source, "")
        bits.append(detail_field("defense", f"最终防御：{row['defense']}{source_note}"))
    if row.get("enhanced_defense") is not None:
        note = (
            "（由满防御推定）"
            if row.get("enhanced_defense_source")
            == "inferred_from_max_defense"
            else ""
        )
        bits.append(detail_field("enhanced_defense", f"强化防御：{row['enhanced_defense']}%{note}"))
    if row.get("enhanced_durability") is not None:
        bits.append(detail_field("enhanced_durability", f"增强耐久：{row['enhanced_durability']}%"))
    socket_labels = {
        "natural4": "天然4孔",
        "natural3": "天然3孔",
        "empty": "当前无孔",
        "implicit_empty": "无孔（未特别标注）",
        "task4": "任务4孔",
        "task3": "任务3孔",
    }
    if row.get("socket_state") in socket_labels:
        bits.append(socket_labels[row["socket_state"]])
    if row.get("required_strength") is not None:
        bits.append(detail_field("required_strength", f"力量需求：{row['required_strength']}"))
    bits.append(detail_field("form", f"形态：{row.get('form') or '未写'}"))


def _format_paladin_shield(row, bits):
    bits.append(detail_field("base", f"底材：{row['base']}（精华）"))
    if row.get("all_resistance") is not None:
        bits.append(detail_field("all_resistance", f"全抗：{row['all_resistance']}"))
    elif row.get("all_resistance_source") == "mention_without_value":
        bits.append("全抗：提到但无数值")
    if row.get("enhanced_defense") is not None:
        bits.append(detail_field("enhanced_defense", f"强化防御：{row['enhanced_defense']}%"))
    if row.get("socket_state") == "natural4":
        bits.append("天然4孔")
    elif row.get("socket_state") == "natural3":
        bits.append("天然3孔")
    elif row.get("socket_state") == "task4":
        bits.append("无孔/任务4孔")
    elif row.get("socket_state") == "implicit_empty":
        bits.append("无孔（未特别标注）")
    elif row.get("socket_state") in {"empty", "natural0"}:
        bits.append("当前无孔")
    if row.get("required_strength") is not None:
        bits.append(detail_field("required_strength", f"力量需求：{row['required_strength']}"))
    bits.append(detail_field("form", f"形态：{row.get('form') or '未写'}"))


def _format_monarch_shield(row, bits):
    bits.append("底材：统治者大盾（精华）")
    if row.get("defense") is not None:
        source_note = (
            "（由ED推导）"
            if row.get("defense_source") == "derived"
            else ""
        )
        bits.append(detail_field("defense", f"最终防御：{row['defense']}{source_note}"))
    if row.get("enhanced_defense") is not None:
        bits.append(detail_field("enhanced_defense", f"强化防御：{row['enhanced_defense']}%"))
    if row.get("socket_state") == "natural4":
        bits.append("天然4孔")
    elif row.get("socket_state") == "natural3":
        bits.append("天然3孔")
    elif row.get("socket_state") == "task4":
        bits.append("无孔/任务4孔")
    elif row.get("socket_state") == "implicit_empty":
        bits.append("无孔（未特别标注）")
    elif row.get("socket_state") in {"empty", "natural0"}:
        bits.append("当前无孔")
    if row.get("required_strength") is not None:
        bits.append(detail_field("required_strength", f"力量需求：{row['required_strength']}"))
    bits.append(detail_field("form", f"形态：{row.get('form') or '未写'}"))


def _format_warlock_book(row, bits):
    bits.append(detail_field("base", f"底材：{row['base']}"))
    if row.get("base_grade"):
        bits.append(row["base_grade"])
    if row.get("primary_candidates"):
        bits.append(
            "核心+3技能：" + " / ".join(row["primary_candidates"])
        )
    if row.get("other_plus3_skills"):
        bits.append(
            "其他+3技能：" + " / ".join(row["other_plus3_skills"])
        )
    socket_labels = {
        "natural2": "天然2孔",
        "task2": "无孔/任务2孔",
        "empty": "当前无孔",
        "unknown": "孔数未写",
    }
    if row.get("socket_state") in socket_labels:
        bits.append(socket_labels[row["socket_state"]])
    if row.get("required_strength") is not None:
        bits.append(detail_field("required_strength", f"力量需求：{row['required_strength']}"))
    bits.append(detail_field("form", f"形态：{row.get('form') or '未写'}"))


def _format_white_bow(row, bits):
    bits.append(detail_field("base", f"底材：{row['base']}（{row['base_grade']}）"))
    if row.get("staff_skills") is not None:
        bits.extend(f"+{v} {k}" for k,v in row["staff_skills"].items())
    elif row.get("amazon_skill_base"):
        skill = row.get("amazon_skill_level")
        bits.append(
            f"亚马逊弓和十字弓技能：+{skill}" if skill is not None
            else "亚马逊弓和十字弓技能底材"
        )
    else:
        bits.append("普通精华弓底材")
    if row.get("enhanced_damage") is not None:
        bits.append(detail_field("enhanced_damage", f"强化伤害：{row['enhanced_damage']}%"))
    if row.get("attack_rating") is not None:
        bits.append(detail_field("attack_rating", f"准确：{row['attack_rating']}"))
    socket_labels = {
        "empty":"当前无孔", "unknown":"孔数未写",
        **{f"natural{n}":f"天然{n}孔" for n in range(1,7)},
        **{f"task{n}":f"无孔/任务{n}孔" for n in range(1,7)},
    }
    if row.get("socket_state") in socket_labels:
        bits.append(socket_labels[row["socket_state"]])
    if row.get("required_strength") is not None:
        bits.append(detail_field("required_strength", f"力量需求：{row['required_strength']}"))
    if row.get("required_dexterity") is not None:
        bits.append(f"敏捷需求：{row['required_dexterity']}")
    if row.get("form") and row["form"] != "未写":
        bits.append(detail_field("form", f"形态：{row['form']}"))


def _format_white_polearm(row, bits):
    bits.append(detail_field("base", f"底材：{row['base']}（{row['base_grade']}）"))
    if row.get("enhanced_damage") is not None:
        bits.append(detail_field("enhanced_damage", f"强化伤害：{row['enhanced_damage']}%"))
    if row.get("attack_rating") is not None:
        bits.append(detail_field("attack_rating", f"准确：{row['attack_rating']}"))
    socket_labels = {
        "empty": "当前无孔",
        "natural1": "天然1孔",
        "natural2": "天然2孔",
        "natural3": "天然3孔",
        "natural4": "天然4孔",
        "natural5": "天然5孔",
        "natural6": "天然6孔",
        "task1": "无孔/任务1孔",
        "task2": "无孔/任务2孔",
        "task3": "无孔/任务3孔",
        "task4": "无孔/任务4孔",
        "task5": "无孔/任务5孔",
        "task6": "无孔/任务6孔",
        "unknown": "孔数未写",
    }
    if row.get("socket_state") in socket_labels:
        bits.append(socket_labels[row["socket_state"]])
    if row.get("required_strength") is not None:
        bits.append(detail_field("required_strength", f"力量需求：{row['required_strength']}"))
    if row.get("required_dexterity") is not None:
        bits.append(f"敏捷需求：{row['required_dexterity']}")
    bits.append(detail_field("form", f"形态：{row.get('form') or '未写'}"))


def _format_selected_weapon(row, bits):
    bits.append(detail_field("base", f"底材：{row['base']}（{row['base_grade']}）"))
    if row.get("amazon_skill_base"):
        skill = row.get("amazon_skill_level")
        bits.append(
            f"亚马逊长矛/标枪技能：+{skill}"
            if skill is not None
            else "亚马逊长矛/标枪技能底材"
        )
    if row.get("enhanced_damage") is not None:
        bits.append(detail_field("enhanced_damage", f"强化伤害：{row['enhanced_damage']}%"))
    if row.get("attack_rating") is not None:
        bits.append(detail_field("attack_rating", f"准确：{row['attack_rating']}"))
    socket_labels = {
        "empty": "当前无孔",
        "natural1": "天然1孔",
        "natural2": "天然2孔",
        "natural3": "天然3孔",
        "natural4": "天然4孔",
        "natural5": "天然5孔",
        "natural6": "天然6孔",
        "task1": "无孔/任务1孔",
        "task2": "无孔/任务2孔",
        "task3": "无孔/任务3孔",
        "task4": "无孔/任务4孔",
        "task5": "无孔/任务5孔",
        "task6": "无孔/任务6孔",
        "unknown": "孔数未写",
    }
    if row.get("socket_state") in socket_labels:
        bits.append(socket_labels[row["socket_state"]])
    if row.get("required_strength") is not None:
        bits.append(detail_field("required_strength", f"力量需求：{row['required_strength']}"))
    if row.get("required_dexterity") is not None:
        bits.append(f"敏捷需求：{row['required_dexterity']}")
    bits.append(detail_field("form", f"形态：{row.get('form') or '未写'}"))


def _format_white_wand(row, bits):
    bits.append(detail_field("base", f"底材：{row['base']}（{row['base_grade']}）"))
    if row.get("skill_levels"):
        bits.append("技能：" + " / ".join(
            f"+{level}{skill}"
            for skill, level in row["skill_levels"].items()
        ))
    if row.get("value_hint"):
        bits.append(row["value_hint"])
    socket_labels = {
        "empty": "无孔/任务2孔",
        "task2": "无孔/任务2孔",
        "natural2": "天然2孔",
        "unknown": "孔数未写",
    }
    if row.get("socket_state") in socket_labels:
        bits.append(socket_labels[row["socket_state"]])


def _format_white_scepter(row, bits):
    bits.append(detail_field("base", f"底材：{row['base']}（{row['base_grade']}）"))
    levels = row.get("skill_levels") or {}
    if levels:
        bits.append("技能：" + " / ".join(
            f"+{value}{name}"
            for name, value in levels.items()
        ))
    socket_labels = {
        "empty": "当前无孔",
        "task4": "无孔/任务4孔",
        "task5": "无孔/任务5孔",
        "natural4": "天然4孔",
        "natural5": "天然5孔",
        "unknown": "孔数未写",
    }
    if row.get("socket_state") in socket_labels:
        bits.append(socket_labels[row["socket_state"]])
    bits.append(detail_field("form", f"形态：{row.get('form') or '未写'}"))


def _format_small_scepter(row, bits):
    bits.append(detail_field("base", f"底材：{row['base']}（{row['base_grade']}）"))
    if row.get("enhanced_damage") is not None:
        bits.append(detail_field("enhanced_damage", f"强化伤害：{row['enhanced_damage']}%"))
    if row.get("attack_rating") is not None:
        bits.append(detail_field("attack_rating", f"准确：{row['attack_rating']}"))
    if row.get("enhanced_durability") is not None:
        bits.append(detail_field("enhanced_durability", f"增强耐久：{row['enhanced_durability']}%"))
    socket_labels = {
        "empty": "当前无孔",
        "natural1": "天然1孔",
        "natural2": "天然2孔",
        "natural3": "天然3孔",
        "task1": "无孔/任务1孔",
        "task2": "无孔/任务2孔",
        "task3": "无孔/任务3孔",
        "unknown": "孔数未写",
    }
    if row.get("socket_state") in socket_labels:
        bits.append(socket_labels[row["socket_state"]])
    bits.append(detail_field("form", f"形态：{row.get('form') or '未写'}"))
    if row.get('skill_levels'):
        bits.append('技能：'+' / '.join(f'+{value}{name}' for name,value in row['skill_levels'].items()))


def _format_white_claw(row, bits):
    bits.append(detail_field("base", f"底材：{row['base']}（{row['base_grade'] or '未写'}）"))
    levels = row.get("skill_levels") or {}
    if levels:
        bits.append("技能：" + " / ".join(
            f"+{value}{name}"
            for name, value in levels.items()
        ))
    conditions = row.get("skill_conditions") or []
    if conditions:
        bits.append("筛选要求：" + " / ".join(
            f"+{condition['minimum']}{condition['name']}"
            for condition in conditions
        ))
    socket_labels = {
        "empty": "无孔/任务3孔",
        "task3": "无孔/任务3孔",
        "natural3": "天然3孔",
        "unknown": "孔数未写",
    }
    if row.get("socket_state") in socket_labels:
        bits.append(socket_labels[row["socket_state"]])
    bits.append(detail_field("form", f"形态：{row.get('form') or '未写'}"))


def _format_helmet_runeword(row, bits):
    bits.append(detail_field("runeword", f"符文之语：{row['runeword']}头"))
    bits.append(detail_field("base", f"底材：{row.get('base') or '未写'}"))
    if row.get("base_grade"):
        bits.append(row["base_grade"])
    if row.get("defense") is not None:
        bits.append(detail_field("defense", f"防御：{row['defense']}"))
    if row.get("enhanced_defense") is not None:
        bits.append(detail_field("enhanced_defense", f"底材ED：{row['enhanced_defense']}%"))
    if row.get("enhanced_durability") is not None:
        bits.append(detail_field("enhanced_durability", f"增强耐久：{row['enhanced_durability']}%"))
    if row.get("skills"):
        bits.append("底材技能：" + " / ".join(
            f"+{value}{name}"
            for name, value in row["skills"].items()
        ))
    values = row.get("values") or {}
    if values:
        runeword = helmet_runeword_query.item_for(
            row["runeword_key"]
        )
        labels = {
            variable["key"]: variable["label"]
            for variable in runeword["variables"]
        }
        bits.extend(value_fields(values, labels))
    bits.append(detail_field("form", f"形态：{row.get('form') or '未写'}"))


def _format_body_armor_runeword(row, bits):
    bits.append(
        f"符文之语：{row['runeword']}胸甲"
        + (
            "（DD373搜索匹配）"
            if row.get("runeword_source") == "dd373_search"
            else "（变量特征匹配）"
            if row.get("runeword_source") == "variable_signature"
            else ""
        )
    )
    bits.append(detail_field("base", f"底材：{row.get('base') or '未写'}"))
    if row.get("base_grade"):
        bits.append(row["base_grade"])
    if row.get("defense") is not None:
        bits.append(detail_field("defense", f"防御：{row['defense']}"))
    if row.get("base_enhanced_defense") is not None:
        bits.append(detail_field("base_enhanced_defense", f"底材ED：{row['base_enhanced_defense']}%"))
    if row.get("base_enhanced_durability") is not None:
        bits.append(detail_field("base_enhanced_durability", f"增强耐久：{row['base_enhanced_durability']}%"))
    values = row.get("values") or {}
    if values:
        runeword = body_armor_runeword_query.item_for(
            row["runeword_key"]
        )
        labels = {
            variable["key"]: variable["label"]
            for variable in runeword["variables"]
        }
        bits.extend(value_fields(values, labels))
    bits.append(detail_field("form", f"形态：{row.get('form') or '未写'}"))


def _format_weapon_runeword(row, bits):
    bits.append(detail_field("runeword", f"符文之语：{row['runeword']}武器"))
    bits.append(detail_field("base", f"底材：{row.get('base') or '未写'}"))
    if row.get("weapon_kind"):
        bits.append(detail_field("weapon_kind", f"{row['weapon_kind']} · {row.get('base_grade')}"))
    if row.get("base_enhanced_damage") is not None:
        bits.append(detail_field("base_enhanced_damage", f"底材ED：{row['base_enhanced_damage']}%"))
    if row.get("base_attack_rating") is not None:
        bits.append(detail_field("base_attack_rating", f"底材AR：{row['base_attack_rating']}"))
    if row.get("base_enhanced_durability") is not None:
        bits.append(detail_field("base_enhanced_durability", f"增强耐久：{row['base_enhanced_durability']}%"))
    if row.get("base_skill_level") is not None:
        bits.append(detail_field("base_skill_level", f"底材弓技能：+{row['base_skill_level']}"))
    if row.get("claw_skills"):
        bits.append("爪类技能：" + " / ".join(
            f"+{value}{name}"
            for name, value in row["claw_skills"].items()
        ))
    values = row.get("values") or {}
    if values:
        runeword = weapon_runeword_query.item_for(
            row["runeword_key"]
        )
        labels = {
            variable["key"]: variable["label"]
            for variable in runeword["variables"]
        }
        bits.extend(value_fields(values, labels))
    bits.append(detail_field("form", f"形态：{row.get('form') or '未写'}"))


def _format_shield_runeword(row, bits):
    bits.append(
        f"符文之语：{row['runeword']}盾"
        + (
            "（DD373搜索匹配）"
            if row.get("runeword_source") == "dd373_search"
            else "（变量特征匹配）"
            if row.get("runeword_source") == "variable_signature"
            else ""
        )
    )
    bits.append(detail_field("base", f"底材：{row.get('base') or '未写'}"))
    if row.get("base_grade"):
        bits.append(row["base_grade"])
    if row.get("defense") is not None:
        bits.append(detail_field("defense", f"防御：{row['defense']}"))
    if row.get("base_all_resistance") is not None:
        bits.append(detail_field("base_all_resistance", f"底材全抗：{row['base_all_resistance']}"))
    if row.get("skills"):
        bits.append("+3技能：" + " / ".join(row["skills"]))
    values = row.get("values") or {}
    if values:
        runeword = shield_runeword_query.item_for(
            row["runeword_key"]
        )
        labels = {
            variable["key"]: variable["label"]
            for variable in runeword["variables"]
        }
        bits.extend(value_fields(values, labels))
    bits.append(detail_field("form", f"形态：{row.get('form') or '未写'}"))


def _format_set_item(row, bits):
    bits.append(detail_field("set_name", f"套装：{row.get('set_name') or '未写'}"))
    if row.get("item_name"):
        bits.append(detail_field("item_name", f"目标：{row['item_name']}"))
    if row.get("matched_items"):
        names = [
            set_query.ITEM_BY_KEY[key]["name"]
            for key in row["matched_items"]
            if key in set_query.ITEM_BY_KEY
        ]
        if names:
            bits.append("标题包含：" + " / ".join(names))
    values = row.get("values") or {}
    if values:
        item = set_query.ITEM_BY_KEY.get(row.get("item_key") or "")
        labels = {
            variable["key"]: variable["label"]
            for variable in (item or {}).get("variables", [])
        }
        bits.extend(value_fields(values, labels))
    if row.get("socket_state") not in {None, "none", "unknown"}:
        bits.append(
            "当前无孔"
            if row["socket_state"] == "0"
            else "1孔/已打孔"
        )
    bits.append(detail_field("form", f"形态：{row.get('form') or '未写'}"))


def _format_white_dagger(row, bits):
    bits.append(detail_field("base", f"底材：{row['base']}（{row['base_grade']}）"))
    levels = row.get("skill_levels") or {}
    if levels:
        bits.append("技能：" + " / ".join(
            f"+{value}{name}"
            for name, value in levels.items()
        ))
    socket_labels = {
        "empty": "无孔/任务3孔",
        "task3": "无孔/任务3孔",
        "natural3": "天然3孔",
        "unknown": "孔数未写",
    }
    if row.get("socket_state") in socket_labels:
        bits.append(socket_labels[row["socket_state"]])
    bits.append(detail_field("form", f"形态：{row.get('form') or '未写'}"))


def _format_mercenary_body_armor(row, bits):
    bits.append(detail_field("base", f"底材：{row['base']}"))
    if row.get("defense") is not None:
        source = row.get("defense_source")
        source_note = {
            "derived": "（由ED推导）",
            "suspected_ed_typo": "（疑似最终防御写成ED）",
            "contextual": "（按上下文识别）",
        }.get(source, "")
        bits.append(detail_field("defense", f"最终防御：{row['defense']}{source_note}"))
    if row.get("enhanced_defense") is not None:
        bits.append(detail_field("enhanced_defense", f"强化防御：{row['enhanced_defense']}%"))
    if row.get("socket_state") == "natural4":
        bits.append("天然4孔")
    elif row.get("socket_state") in {"empty", "task4"}:
        bits.append(
            "无孔/任务4孔"
            if row.get("socket_state") == "task4"
            else "当前无孔"
        )
    elif row.get("socket_state") == "implicit_empty":
        bits.append("无孔（未特别标注）")
    elif row.get("socket_state") == "natural3":
        bits.append("天然3孔")
    elif row.get("socket_state") == "task3":
        bits.append("任务3孔")
    if row.get("required_strength") is not None:
        bits.append(detail_field("required_strength", f"无形力量：{row['required_strength']}"))
    if row.get("strength_over_200"):
        bits.append("力量超过200")
    bits.append("形态：无形")


def _format_druid_helmet(row, bits):
    bits.append(detail_field("base", f"底材：{row['base']}"))
    if row.get("base_grade"):
        bits.append(row["base_grade"])
    if row.get("enhanced_defense") is not None:
        bits.append(detail_field("enhanced_defense", f"强化防御：{row['enhanced_defense']}%"))
    if row.get("primary_candidates"):
        bits.append(
            "+3技能：" + " / ".join(row["primary_candidates"])
        )
    else:
        bits.append("+3候选技能：无")
    if row.get("other_plus3_skills"):
        bits.append(
            "未纳入候选的+3技能："
            + " / ".join(row["other_plus3_skills"])
        )
    if row.get("socket_state") == "natural3":
        bits.append("天然3孔")
    elif row.get("socket_state") == "task3":
        bits.append("任务3孔")
    elif row.get("socket_state") == "empty":
        bits.append("无孔/可任务3孔")
    elif row.get("sockets") is not None:
        bits.append(detail_field("sockets", f"当前{row['sockets']}孔"))
    form = row.get("form") or "未写"
    bits.append(f"形态：{form}")
    if row.get("required_strength") is not None:
        bits.append(detail_field("required_strength", f"力量需求：{row['required_strength']}"))


def _format_barbarian_helmet(row, bits):
    bits.append(detail_field("base", f"底材：{row['base']}"))
    if row.get("base_grade"):
        bits.append(row["base_grade"])
    if row.get("enhanced_defense") is not None:
        bits.append(detail_field("enhanced_defense", f"强化防御：{row['enhanced_defense']}%"))
    bo_label = f"{row.get('bo')}BO" if row.get("bo") else "BO未知"
    if row.get("bo_source") == "5BO简称":
        bo_label += "（由5BO底材推定3BO）"
    bits.append(bo_label)
    if row.get("socket_state") == "natural3":
        bits.append("天然3孔")
    elif row.get("socket_state") == "socketable3":
        bits.append("无孔/任务可3孔")
    elif row.get("sockets") is not None:
        bits.append(detail_field("sockets", f"当前{row['sockets']}孔"))
    bits.append(f"BC：{row['bc']}" if row.get("bc") else "BC：无")
    bits.append(f"FI：{row['fi']}" if row.get("fi") else "FI：无")
    dynamic={n:v for n,v in row.get("skill_levels",{}).items() if n not in {"战斗命令","战斗指挥","寻找物品"}}
    if dynamic:bits.append("其他技能："+" / ".join(f"+{v} {n}" for n,v in dynamic.items()))
    if row.get("other_skills"):bits.append("标题其他技能：" + " / ".join(row["other_skills"]))
    if row.get("ethereal"):
        bits.append("形态：无形")
    if row.get("required_strength") is not None:
        bits.append(detail_field("required_strength", f"力量需求：{row['required_strength']}"))


def _format_generic_base(row, bits):
    bits.append(detail_field("base", f"底材：{row['base']}"))
    form = row.get("effective_form") or row.get("form") or "未写"
    bits.append(f"形态：{form}")
    if row.get("defense") is not None:
        source = row.get("defense_source")
        source_note = "（由ED推导）" if source == "derived" else ""
        bits.append(detail_field("defense", f"最终防御：{row['defense']}{source_note}"))
    if row.get("enhanced_defense") is not None:
        bits.append(detail_field("enhanced_defense", f"强化防御：{row['enhanced_defense']}%"))
    if row.get("enhanced_durability") is not None:bits.append(detail_field("enhanced_durability",f"增强耐久：{row['enhanced_durability']}%"))
    if row.get("sockets") is not None:
        bits.append(detail_field("sockets", f"当前孔数：{row['sockets']}"))
    elif row.get("task_sockets") is not None:
        bits.append(f"任务可打：{row['task_sockets']}孔")
    elif row.get("task_socket_mentioned"):
        bits.append("任务可打孔")
    if row.get("required_strength") is not None:
        bits.append(detail_field("required_strength", f"力量需求：{row['required_strength']}"))


RENDERERS = {
    "yellow_accessory": _format_yellow_accessory,
    "crafted": _format_yellow_accessory,
    "blue_weapon": _format_blue_weapon,
    "blue_helmet": _format_blue_helmet,
    "blue_armor": _format_blue_armor,
    "blue_accessory": _format_blue_accessory,
    "blue_jewel": _format_blue_jewel,
    "rare_jewel": _format_rare_jewel,
    "small_charm": _format_small_charm,
    "grand_charm": _format_grand_charm,
    "currency": _format_currency,
    "character_body_armor": _format_character_body_armor,
    "paladin_shield": _format_paladin_shield,
    "monarch_shield": _format_monarch_shield,
    "warlock_book": _format_warlock_book,
    "necro_head": _format_warlock_book,
    "white_bow": _format_white_bow,
    "white_polearm": _format_white_polearm,
    "selected_weapon": _format_selected_weapon,
    "white_wand": _format_white_wand,
    "white_scepter": _format_white_scepter,
    "small_scepter": _format_small_scepter,
    "white_claw": _format_white_claw,
    "helmet_runeword": _format_helmet_runeword,
    "body_armor_runeword": _format_body_armor_runeword,
    "weapon_runeword": _format_weapon_runeword,
    "shield_runeword": _format_shield_runeword,
    "set_item": _format_set_item,
    "white_dagger": _format_white_dagger,
    "mercenary_body_armor": _format_mercenary_body_armor,
    "druid_helmet": _format_druid_helmet,
    "barbarian_helmet": _format_barbarian_helmet,
}


def describe_row(row: dict) -> tuple[list[str], str]:
    values = row.get("values") or {}
    names = row.get("mutex") or []
    mv = row.get("mutex_values") or {}
    val_labels = row.get("value_labels") or {}
    mutex = " / ".join(dict.fromkeys(
        [f"{val_labels.get(k,k)}={v}" for k,v in mv.items()] + [k for k in names if k not in mv]))
    comparison = row.get("comparison") or {}
    derived_bits = []
    for key, value in (row.get("derived") or {}).items():
        if value is None or value is False or value == "" or key in {"珠减抗", "珠加伤"}:
            continue
        if key in {"形态", "打孔", "镶嵌", "镶嵌物"}:
            derived_bits.append(str(value))
        else:
            derived_bits.append(f"{key}={value}")
    derived = " / ".join(derived_bits)
    bits = []
    renderer = RENDERERS.get(row.get("module"))
    if renderer is not None:
        renderer(row, bits)
    elif row.get("base"):
        _format_generic_base(row, bits)
    # V0.2.4: evidence, not a renderer's old zero/task shorthand, owns the
    # visible current-hole value. Preserve legacy format for old diagnostic rows.
    if row.get("socket_display"):
        bits = [bit for bit in bits if not (
            getattr(bit, "key", "") == "field:sockets" or
            re.match(r"^(?:孔数[:：]|孔数未写|天然[0-9]+孔|当前(?:[0-9]+孔|无孔)|无孔|任务[0-9]+孔|[0-9]+孔)", str(bit))
        )]
        bits.append(detail_field("sockets", str(row["socket_display"])))
    if row.get("base_note"):
        bits.append(str(row["base_note"]))
    extra_modules = {"white_bow":("enhanced_durability",),"white_polearm":("enhanced_durability",),
                     "selected_weapon":("enhanced_durability",),
                     "white_wand":("enhanced_damage","attack_rating","enhanced_durability"),
                     "white_scepter":("enhanced_damage","attack_rating","enhanced_durability"),
                     "white_dagger":("enhanced_damage","attack_rating","enhanced_durability"),
                     "white_claw":("enhanced_damage","attack_rating","enhanced_durability")}
    for module in ('helmet','mercenary_body_armor','monarch_shield','paladin_shield','barbarian_helmet','druid_helmet','warlock_book','necro_head'):
        extra_modules[module]=('enhanced_durability',)
    for module in ('paladin_shield','barbarian_helmet','druid_helmet','warlock_book','necro_head'):
        extra_modules[module]=('defense',*extra_modules[module])
    for module in ('warlock_book','necro_head'):
        extra_modules[module]=('enhanced_defense',*extra_modules[module])
    extra_labels={"defense":"最终防御","enhanced_defense":"增强防御 ED","enhanced_damage":"增强伤害 ED","attack_rating":"命中率 AR","enhanced_durability":"增强耐久 DUR"}
    for key in extra_modules.get(row.get("module"),()):
        if row.get(key) is not None:
            bits.append(detail_field(key,f"{extra_labels[key]}：{row[key]}" + ("%" if key not in ("attack_rating","defense") else "")))
    if row.get("module") == "white_wand" and row.get("form") not in (None,"未写"):
        bits.append(f"形态：{row['form']}")
    if row.get("form") and row.get("module") in {
        "blue_weapon", "blue_helmet", "blue_armor",
    }:
        bits.append(f"形态：{row['form']}")
    if values and row.get("module") not in {
        "blue_weapon", "blue_helmet", "blue_armor", "blue_accessory", "blue_jewel",
        "yellow_accessory", "grand_charm", "set_item", "helmet_runeword",
        "body_armor_runeword", "weapon_runeword", "shield_runeword", "crafted",
        "rare_jewel", "small_charm",
    }:
        labels = row.get("value_labels") or {}
        bits.extend(value_fields(values, labels))
    if mutex:
        bits.append(f"互斥：{mutex}")
    for choice in row.get("alternatives") or ():
        if isinstance(choice, dict):
            bits.append("备选组合：" + "、".join(f"{val_labels.get(k,k)}={v}" for k,v in choice.items()))
    if derived:
        bits.append(derived)
    final_values = row.get("final_values") or {}
    if final_values:
        bits.extend(value_fields(final_values, val_labels, "final"))
    if row.get("overflow"):
        bits.append("未反推：" + "、".join(f"{val_labels.get(k,k)}={v}" for k,v in row["overflow"].items()))
    if row.get("qualitative"):
        bits.append("标记：" + " / ".join(row["qualitative"]))
    if row.get("jewel"):
        jewel = row["jewel"]
        system = jewel.get("system") or ""
        age = "新" if jewel.get("is_new") else "老"
        count = jewel.get("count") or 1
        bits.append(
            f"珠宝：{system}{age}珠×{count}"
            f"（减抗 {jewel['reduced']} / 加伤 {jewel['added']}）"
        )
        if count > 1:
            bits.append("多孔镶嵌，不做单品反推")
        elif not jewel.get("plausible"):
            bits.append("珠宝数值异常，不做反推")
    filter_reason = not row.get("module") and row.get("group") in {"unknown", "outside"}
    if row.get("reason") and not filter_reason:
        bits.append(row["reason"])
    if row.get("conflicts"):
        bits.append(
            "冲突：" + "；".join(
                f"{key}={values}"
                for key, values in row["conflicts"].items()
            )
        )
    if comparison.get("expected_fields"):
        bits.append(
            f"字段 {comparison.get('observed_fields', 0)}"
            f"/{comparison.get('expected_fields', 0)}"
        )

    status = {
        "matched": "匹配",
        "outside": "区间外",
        "unknown": "信息不足",
        "over": "超范围", "possible": "可能匹配",
        "unrecognised": "未识别",
        "blind": "盲盒",
        "bundle": "套餐/搭售",
    }.get(row.get("group"), "")
    if (
        row.get("module") == "barbarian_helmet"
        and row.get("group") == "matched"
    ):
        status = (
            "匹配 · 天然3孔"
            if row.get("socket_state") == "natural3"
            else "匹配 · 无孔/任务3孔"
        )
    if row.get("module") == "druid_helmet" and row.get("group") == "matched":
        status = (
            "匹配 · 天然3孔"
            if row.get("socket_state") == "natural3"
            else "匹配 · 无孔/任务3孔"
        )
    if (
        row.get("module") == "mercenary_body_armor"
        and row.get("group") == "matched"
    ):
        status = {
            "natural4": "匹配 · 4孔",
            "empty": "匹配 · 无孔",
            "implicit_empty": "匹配 · 无孔",
            "task4": "匹配 · 任务4孔",
            "natural3": "匹配 · 3孔",
            "task3": "匹配 · 任务3孔",
        }.get(row.get("socket_state"), "匹配")
    if (
        row.get("module") == "character_body_armor"
        and row.get("group") == "matched"
    ):
        status = {
            "natural4": "匹配 · 4孔",
            "natural3": "匹配 · 3孔",
            "empty": "匹配 · 无孔",
            "implicit_empty": "匹配 · 无孔",
            "task4": "匹配 · 任务4孔",
            "task3": "匹配 · 任务3孔",
        }.get(row.get("socket_state"), "匹配")
    if row.get("module") in {"warlock_book", "necro_head"} and row.get("group") == "matched":
        status = {
            "natural2": "匹配 · 天然2孔",
            "task2": "匹配 · 任务2孔",
            "empty": "匹配 · 无孔",
            "unknown": "匹配 · 孔数未写",
        }.get(row.get("socket_state"), "匹配")
    if row.get("module") == "white_bow" and row.get("group") == "matched":
        status = {
            "empty": "匹配 · 无孔",
            "natural4": "匹配 · 4孔",
            "natural5": "匹配 · 5孔",
            "natural6": "匹配 · 6孔",
            "task4": "匹配 · 任务4孔",
            "task5": "匹配 · 任务5孔",
            "task6": "匹配 · 任务6孔",
            "unknown": "匹配 · 孔数未写",
        }.get(row.get("socket_state"), "匹配")
    if row.get("module") == "white_polearm" and row.get("group") == "matched":
        status = (
            "匹配 · 当前无孔"
            if row.get("socket_state") == "empty"
            or str(row.get("socket_state", "")).startswith("task")
            else f"匹配 · {row.get('sockets')}孔"
        )
    if row.get("module") == "selected_weapon" and row.get("group") == "matched":
        status = (
            "匹配 · 当前无孔"
            if row.get("socket_state") == "empty"
            or str(row.get("socket_state", "")).startswith("task")
            else f"匹配 · {row.get('sockets')}孔"
        )
    if row.get("module") == "white_wand" and row.get("group") == "matched":
        status = (
            "匹配 · 0孔/任务2孔"
            if row.get("socket_state") in {"empty", "task2"}
            else "匹配 · 2孔"
        )
    if row.get("module") == "white_scepter" and row.get("group") == "matched":
        status = {
            "empty": "匹配 · 0孔",
            "task4": "匹配 · 任务4孔",
            "task5": "匹配 · 任务5孔",
            "natural4": "匹配 · 4孔",
            "natural5": "匹配 · 5孔",
        }.get(row.get("socket_state"), "匹配")
    if row.get("module") == "small_scepter" and row.get("group") == "matched":
        status = (
            "匹配 · 当前无孔"
            if row.get("socket_state") == "empty"
            or str(row.get("socket_state", "")).startswith("task")
            else f"匹配 · {row.get('sockets')}孔"
        )
    if row.get("module") == "white_dagger" and row.get("group") == "matched":
        status = (
            "匹配 · 0孔/任务3孔"
            if row.get("socket_state") in {"empty", "task3"}
            else "匹配 · 3孔"
        )
    if row.get("module") == "white_claw" and row.get("group") == "matched":
        status = (
            "匹配 · 0孔/任务3孔"
            if row.get("socket_state") in {"empty", "task3"}
            else "匹配 · 3孔"
        )
    if row.get("module") == "set_item" and row.get("group") == "matched":
        status = "匹配 · 整套" if row.get("item_key", "").endswith(
            "_full"
        ) else "匹配 · 散件"
    if row.get("module") == "shield_runeword" and row.get("group") == "matched":
        status = (
            f"匹配 · {row['base']}"
            if row.get("base") and row["base"] != "未写底材"
            else "匹配"
        )
    if row.get("module") == "helmet_runeword" and row.get("group") == "matched":
        status = "匹配 · 头盔"
    if row.get("module") == "body_armor_runeword" and row.get("group") == "matched":
        status = (
            f"匹配 · {row['base']}"
            if row.get("base") and row["base"] != "未写底材"
            else "匹配 · 胸甲"
        )
    if row.get("module") == "weapon_runeword" and row.get("group") == "matched":
        status = (
            f"匹配 · {row['base']}"
            if row.get("base") and row["base"] != "未写底材"
            else "匹配 · 武器"
        )
    if row.get("module") == "currency" and row.get("group") == "matched":
        status = "匹配 · 通货"
    if row.get("module") == "grand_charm" and row.get("group") == "matched":
        status = (
            f"匹配 · {row['skill_tab']}"
            if row.get("skill_tab")
            else "匹配 · 蓝色超大护身符"
        )
    if row.get("module") == "small_charm" and row.get("group") == "matched":
        status = "匹配 · 蓝色小型护身符"
    if row.get("module") == "blue_jewel" and row.get("group") == "matched":
        status = "匹配 · 蓝色魔法珠宝"
    if row.get("module") == "blue_accessory" and row.get("group") == "matched":
        status = "匹配 · " + blue_accessory_query.slot_label(
            row.get("slot") or "ring"
        )
    if row.get("module") == "blue_armor" and row.get("group") == "matched":
        status = "匹配 · " + blue_armor_query.family_label(
            row.get("family") or "body"
        )
    if row.get("module") == "blue_helmet" and row.get("group") == "matched":
        status = "匹配 · " + blue_helmet_query.family_label(
            row.get("family") or "circlet"
        )
    if row.get("module") == "blue_weapon" and row.get("group") == "matched":
        status = "匹配 · " + (row.get("category") or "武器")
    if row.get("module") == "yellow_accessory" and row.get("group") == "matched":
        status = "匹配 · " + yellow_accessory_query.LABELS[row.get("slot") or "ring"]
    if row.get("module") == "crafted" and row.get("group") == "matched":
        status = "匹配 · " + crafted_query.LABELS[row.get("slot") or "ring"]
    if row.get("module") == "rare_jewel" and row.get("group") == "matched":
        status = "匹配 · 黄色亮金珠宝"
    if (
        row.get("module") in {"monarch_shield", "paladin_shield"}
        and row.get("group") == "matched"
    ):
        status = {
            "natural4": "匹配 · 4孔",
            "natural3": "匹配 · 3孔",
            "empty": "匹配 · 无孔",
            "natural0": "匹配 · 无孔",
            "implicit_empty": "匹配 · 无孔",
            "task4": "匹配 · 任务4孔",
        }.get(row.get("socket_state"), "匹配")
    if row.get("group") == "over" and row.get("overflow"):
        status = "超范围 · 最终值"
    if row.get("socket_display") and row.get("group") == "matched" and row.get("module") in {
        "white_bow","white_polearm","selected_weapon","white_wand","white_scepter","small_scepter","white_dagger","white_claw",
        "helmet","barbarian_helmet","druid_helmet","warlock_book","necro_head","mercenary_body_armor","character_body_armor","monarch_shield","paladin_shield",
    }:
        status = "匹配 · " + str(row["socket_display"])
    return [bit for bit in bits if bit], status

