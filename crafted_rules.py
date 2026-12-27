"""Supported crafted searches and the four glove base families."""
SLOTS = {"ring": "戒指", "amulet": "项链", "gloves": "手套"}
GLOVES = {
    "施法者": ("lgl", "xlg", "ulg"),
    "鲜血": ("vgl", "xvg", "uvg"),
    "击退": ("mgl", "xmg", "umg"),
    "安全": ("hgl", "xhg", "uhg"),
}
FAMILY = {code: name for name, codes in GLOVES.items() for code in codes}
SPECIAL = {"crushing_blow": "鲜血", "knockback": "击退", "mana_regen": "施法者"}
EXTRAS = (
    dict(key="crushing_blow", label="压碎性打击 CB", minimum=5, maximum=10,
         aliases=("压碎性打击", "压碎打击", "粉碎打击", "CB")),
    dict(key="knockback", label="击退 KB", minimum=1, maximum=1,
         aliases=("击退", "KB"), presence=True),
    dict(key="mana_regen", label="法力回复", minimum=0, maximum=10,
         aliases=("法力回复", "回蓝", "恢法")),
)


def supported(slot, code=""):
    return slot in SLOTS and (slot != "gloves" or not code or code in FAMILY)


def extra_rows(slot, code=""):
    if slot not in SLOTS:
        return ()
    if slot != "gloves":
        return (EXTRAS[-1],)
    return tuple(r for r in EXTRAS if not code or FAMILY.get(code) == SPECIAL[r["key"]])


def limit(slot, key, maximum):
    return {("amulet", "fcr"): 20, ("ring", "life_steal"): 12,
            ("gloves", "life_steal"): 6}.get((slot, key), maximum)
