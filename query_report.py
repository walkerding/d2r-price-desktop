"""Local, opt-in diagnostics. Only include fields needed to reproduce a query."""
from dataclasses import fields, is_dataclass
from datetime import datetime, timezone
import json
import re

from app_paths import APP_VERSION

FILTERS = set("""
source season mode version ranges mutex states conditions slot sockets socket_unrestricted search_mode form recipe
key minimum maximum component_ranges base_code base_type category family item_key
attack_rating all_resistance defense defense_min defense_max enhanced_damage
enhanced_defense enhanced_durability base_enhanced_defense base_enhanced_durability
primary_skill primary_level secondary_level required_skill required_base_skill
required_claw_skill skill_conditions require_amazon_skill_3 require_bc require_fi
runeword_key weapon_category weapon_kind strength_mode socket_mode upgraded_only
resistance abyss_level miasma_chains_level blessing_hammer fist_of_heavens focus holy_bolt
""".split())
ROW = set("""
title price module values derived missing_fields conflicts overflow final_values alternatives
mutex mutex_values jewel comparison reason notes confidence sale_scope bundle_reason
base base_code form socket_state sockets actual_sockets assumed_sockets socket_evidence task_sockets skills staff classes defense
""".split())
PRIVATE = re.compile(r"cookie|session|token|authorization|password|secret|url|shop_number|headers?", re.I)


def clean(value):
    if is_dataclass(value):
        return {f.name: clean(getattr(value, f.name)) for f in fields(value)
                if f.name in FILTERS}
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items() if not PRIVATE.search(str(k))}
    if isinstance(value, (tuple, list, set, frozenset)):
        return [clean(v) for v in value]
    if isinstance(value, str):
        value = re.sub(r"(?i)(?:https?://|www\.)\S+|[\w.+-]+@[\w.-]+|(?<!\d)1[3-9]\d{9}(?!\d)", "[已隐藏]", value)
        return re.sub(r"(?i)(?:cookie|session|token|authorization|password|secret)\s*[:=].*", "[已隐藏]", value)
    return value if isinstance(value, (int, float, bool)) else None


def make_report(result, settings, group, row, note=""):
    query = clean(settings) if is_dataclass(settings) else {}
    report = {
        "schema": 1, "app_version": APP_VERSION,
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "item": clean(result.get("name")), "slug": clean(result.get("slug")),
        "query": query, "pool_size": result.get("pool_size"),
        "counts": {k: len(v) for k, v in result["groups"].items()},
        "fetch_error_count": len(result.get("fetch_errors") or []),
        "search_plan": clean(result.get("search_plan") or {}),
        "verification_required": bool(result.get("verification_required")),
        "cancelled": bool(result.get("cancelled")),
        "group": group, "listing": None, "note": clean(note),
    }
    if row is not None:
        report["listing"] = clean({k: v for k, v in row.items() if k in ROW})
        values = {**(row.get("mutex_values") or {}), **(row.get("values") or {})}
        checks = {}
        for key, bounds in (query.get("ranges") or {}).items():
            if isinstance(bounds, list) and len(bounds) == 2:
                checks[key] = {"requested": bounds, "parsed": clean(values.get(key)),
                               "overflow": clean((row.get("overflow") or {}).get(key))}
        report["range_evidence"] = checks
    return json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
