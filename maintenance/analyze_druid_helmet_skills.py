# -*- coding: utf-8 -*-
"""Extract +3 Druid staffmods from DD373 helmet listings."""
from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
POOL_PATH = (
    DESKTOP_ROOT / "runtime" / "base-research" / "druid-helmet-pool.json"
)
BASE_PATH = DESKTOP_ROOT / "data" / "druid_helm_bases_v1.json"
SKILL_PATH = DESKTOP_ROOT / "data" / "druid_skills_v1.json"
GENERAL_HELM_PATH = DESKTOP_ROOT / "data" / "helmet_elite_bases_v1.json"
BARBARIAN_HELM_PATH = (
    DESKTOP_ROOT / "data" / "barbarian_helm_bases_v1.json"
)
OUTPUT_JSON = (
    DESKTOP_ROOT / "runtime" / "base-research"
    / "druid-helmet-skill-analysis.json"
)
OUTPUT_CSV = (
    DESKTOP_ROOT / "runtime" / "base-research"
    / "druid-helmet-listings.csv"
)
CANDIDATE_OUTPUT = (
    DESKTOP_ROOT / "data" / "druid_helm_skill_candidates_v1.json"
)

# Seller wording observed outside the current D2Core display names.
SELLER_SKILL_ALIASES = {
    "渡鸦": ("乌鸦",),
    "狼人变化": ("狼人", "变狼"),
    "变形术": ("变形",),
    "熊人变化": ("熊人", "变熊"),
    "橡木智灵": ("橡木智者",),
    "熔岩巨石": ("熔火巨石",),
    "召唤灵狼": ("召唤狼灵", "灵狼"),
    "极地冰暴": ("极地风暴",),
    "召唤狂狼": ("召唤恶狼", "狂狼", "恐狼"),
    "狂犬": ("狂犬病",),
    "焰爪": ("火爪",),
    "狼獾之心": ("狼獾", "狼灌"),
    "棘灵": ("荆棘之灵",),
    "气旋护甲": ("飓风装甲", "风甲"),
    "猛槌": ("撞锤",),
    "饥饿": ("饥饿撕咬",),
    "火山爆": ("火山喷发", "火山"),
    "召唤灰熊": ("灰熊",),
    "狼怒": ("狂怒连击", "狂怒", "狂暴连击", "狂暴"),
}


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    pool = load_json(POOL_PATH)
    bases = load_json(BASE_PATH)["items"]
    skills = load_json(SKILL_PATH)["items"]
    other_helmets = (
        load_json(GENERAL_HELM_PATH)["items"]
        + load_json(BARBARIAN_HELM_PATH)["items"]
    )
    aliases = {
        skill["name"]: tuple(dict.fromkeys((
            *skill.get("aliases", ()),
            *SELLER_SKILL_ALIASES.get(skill["name"], ()),
        )))
        for skill in skills
    }
    alias_to_skill = {}
    for skill_name, names in aliases.items():
        for name in names:
            if name:
                alias_to_skill.setdefault(name.casefold(), skill_name)
    ordered_aliases = sorted(
        (name for name in alias_to_skill),
        key=len,
        reverse=True,
    )
    alias_pattern = "|".join(map(re.escape, ordered_aliases))
    base_aliases = {
        base["name"]: tuple(base["aliases"])
        for base in bases
    }
    other_base_aliases = {
        base["name"]: tuple(base["aliases"])
        for base in other_helmets
    }

    rows = []
    unmatched_plus3 = Counter()
    skill_counts = Counter()
    base_counts = Counter()
    for listing in pool["listings"]:
        title = listing["title"]
        found_aliases = []
        for match in re.finditer(
            rf"(?<!\d)[+＋]?\s*3\s*({alias_pattern})",
            title,
            re.I,
        ):
            found_aliases.append(match.group(1))
        for match in re.finditer(
            rf"(?<!\d)(?<!\d\s)({alias_pattern})\s*[+＋]?\s*3"
            rf"(?!\d|\s*(?:孔|[sS](?!\w)))",
            title,
            re.I,
        ):
            found_aliases.append(match.group(1))
        matched_skills = [
            alias_to_skill[alias.casefold()]
            for alias in found_aliases
            if alias.casefold() in alias_to_skill
        ]
        matched_skills = sorted(set(matched_skills))

        matched_bases = [
            base_name for base_name, names in base_aliases.items()
            if any(alias.casefold() in title.casefold() for alias in names)
        ]
        if matched_bases:
            base_counts.update(matched_bases[:1])

        blocked_other_base = any(
            any(alias.casefold() in title.casefold() for alias in names)
            for names in other_base_aliases.values()
        )
        is_druid = bool(matched_bases or matched_skills) and not blocked_other_base
        if blocked_other_base and not matched_bases:
            matched_skills = []
        if is_druid and matched_skills:
            skill_counts.update(matched_skills)
        if is_druid:
            for found in re.finditer(
                r"(?<!\d)[+＋]?\s*3\s*([\u4e00-\u9fff]{1,8})",
                title,
            ):
                token = found.group(1)
                if token.startswith("孔"):
                    continue
                if not any(
                    any(alias in token or token in alias for alias in names)
                    for names in aliases.values()
                ):
                    unmatched_plus3[token] += 1

        rows.append({
            "title": title,
            "price": listing["price"],
            "shop_number": listing["shop_number"],
            "url": listing["url"],
            "is_druid_candidate": int(is_druid),
            "excluded_other_base": int(blocked_other_base and not matched_bases),
            "base_candidates": "/".join(matched_bases),
            "plus3_skills": "/".join(matched_skills),
            "plus3_count": len(matched_skills),
        })

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "generated_at": pool.get("generated_at"),
        "pool_size": len(rows),
        "druid_candidates": sum(
            row["is_druid_candidate"] for row in rows
        ),
        "listings_with_plus3_skill": sum(
            row["plus3_count"] > 0 for row in rows
        ),
        "plus3_skill_counts": dict(skill_counts.most_common()),
        "base_counts": dict(base_counts.most_common()),
        "unmatched_plus3_tokens": dict(unmatched_plus3.most_common()),
    }
    temporary = OUTPUT_JSON.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(OUTPUT_JSON)
    candidate_payload = {
        "schema_version": 1,
        "status": "provisional",
        "complete": False,
        "note": (
            "候选主技能来自当前DD373挂单中的+3技能，"
            "不代表德鲁伊头盔staffmod完整表。"
        ),
        "source_sample": {
            "generated_at": pool.get("generated_at"),
            "pool_size": len(rows),
            "druid_candidates": sum(
                row["is_druid_candidate"] for row in rows
            ),
        },
        "items": [
            {
                "name": skill_name,
                "observed_listings": count,
                "status": "provisional",
            }
            for skill_name, count in skill_counts.most_common()
        ],
    }
    candidate_temporary = CANDIDATE_OUTPUT.with_suffix(".tmp")
    candidate_temporary.write_text(
        json.dumps(candidate_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    candidate_temporary.replace(CANDIDATE_OUTPUT)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"csv={OUTPUT_CSV}")
    print(f"json={OUTPUT_JSON}")
    print(f"candidates={CANDIDATE_OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
