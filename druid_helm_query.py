"""Provisional query engine for Druid class-specific helmets."""
from __future__ import annotations
import socket_evidence as socket_info
import white_search_plan as search_plan

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import helmet_query


ROOT = Path(__file__).resolve().parent
BASE_DATA = json.loads(
    (ROOT / "data" / "druid_helm_bases_v1.json").read_text(encoding="utf-8")
)
SKILL_DATA = json.loads(
    (ROOT / "data" / "druid_skills_v1.json").read_text(encoding="utf-8")
)
CANDIDATE_DATA = json.loads(
    (ROOT / "data" / "druid_helm_skill_candidates_v1.json").read_text(
        encoding="utf-8"
    )
)
GENERAL_DATA = json.loads(
    (ROOT / "data" / "helmet_elite_bases_v1.json").read_text(encoding="utf-8")
)
BARBARIAN_DATA = json.loads(
    (ROOT / "data" / "barbarian_helm_bases_v1.json").read_text(
        encoding="utf-8"
    )
)

BASES = tuple(BASE_DATA["items"])
SKILLS = tuple(SKILL_DATA["items"])
# Keep original sampled evidence independent from complete selectable skill names.
import white_specific_skills as specific
HISTORICAL_COUNTS = {item["name"]:item.get("observed_listings") for item in CANDIDATE_DATA["items"]}
CANDIDATE_NAMES = specific.names("druid")
SKILL_CHOICES = tuple({"name":name,"observed_listings":HISTORICAL_COUNTS.get(name)} for name in CANDIDATE_NAMES)
CANDIDATE_SET = set(CANDIDATE_NAMES)
SKILL_BY_NAME = {item["name"]: item for item in SKILLS}
RUNEWORD_NAMES = tuple(
    sorted(GENERAL_DATA.get("runeword_names") or (), key=len, reverse=True)
)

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

ALIAS_TO_SKILL: dict[str, str] = {}
for skill in SKILLS:
    for alias in (
        *skill.get("aliases", ()),
        *SELLER_SKILL_ALIASES.get(skill["name"], ()),
    ):
        if alias:
            ALIAS_TO_SKILL.setdefault(alias.casefold(), skill["name"])
ALIAS_PATTERN = "|".join(
    re.escape(alias)
    for alias in sorted(ALIAS_TO_SKILL, key=len, reverse=True)
)

SOCKET_NUMBER = r"[0-9一二三四五六七八九]"
ACTUAL_SOCKET = re.compile(
    rf"(?:天然|天生|已)?\s*({SOCKET_NUMBER})\s*孔|"
    rf"({SOCKET_NUMBER})\s*S(?!\w)",
    re.I,
)
TASK_THREE_SOCKET = re.compile(
    r"任务(?:必|直接)?\s*[3三]\s*孔|"
    r"可(?:打|堵|任务打)\s*[3三]\s*孔"
)
EMPTY_SOCKET = re.compile(r"无孔|未打孔|没有孔|0\s*孔|光板")
ETHEREAL = re.compile(r"无形|非有形|ETH(?!\w)", re.I)
MATERIAL = re.compile(r"有形", re.I)
BUNDLE = re.compile(
    r"送|赠|打包|买一送一|任选|自选|随便挑|"
    r"拍\s*1\s*发\s*[2-9]|拍\s*[2-9]"
)
COMPLETED_RUNEWORD = re.compile(r"成品|已完成|已经做好|做好的")


def _number(value: str | None) -> int | None:
    if value is None:
        return None
    if value.isdigit():
        return int(value)
    return "一二三四五六七八九".index(value) + 1


def _base(title: str) -> dict | None:
    matches = [
        base for base in BASES
        if any(alias.casefold() in title.casefold() for alias in base["aliases"])
    ]
    return matches[0] if len(matches) == 1 else None


def _has_other_helmet_base(title: str) -> bool:
    others = (
        GENERAL_DATA["items"]
        + BARBARIAN_DATA["items"]
    )
    return any(
        any(alias.casefold() in title.casefold() for alias in base["aliases"])
        for base in others
    )


def skill_levels(title: str) -> dict[str,int]:
    return specific.levels("druid",title)


def plus3_skills(title: str) -> list[str]:
    return sorted(n for n,v in skill_levels(title).items() if v==3)


def _socket_state(title: str) -> tuple[str, int | None]:
    actual = []
    title_without_task = TASK_THREE_SOCKET.sub(" ", title)
    for match in ACTUAL_SOCKET.finditer(title_without_task):
        value = match.group(1) or match.group(2)
        parsed = _number(value)
        if parsed is not None:
            actual.append(parsed)
    unique = sorted(set(actual))
    if unique:
        if unique == [3]:
            return "natural3", 3
        if unique == [0]:
            return "empty", 0
        return "invalid", unique[0]
    if TASK_THREE_SOCKET.search(title):
        return "task3", 0
    if EMPTY_SOCKET.search(title):
        return "empty", 0
    return "unknown", None


def _completed_runeword(title: str) -> bool:
    if COMPLETED_RUNEWORD.search(title):
        return True
    if re.search(r"底材|材料|任务|可(?:打|堵)孔", title):
        return False
    prefix = title.lstrip("+ ").casefold()
    return any(prefix.startswith(name.casefold()) for name in RUNEWORD_NAMES)


def standardize_listing(raw: dict) -> dict:
    title = raw.get("title") or ""
    base = _base(title)
    skills = plus3_skills(title)
    candidates = [name for name in skills if name in CANDIDATE_SET]
    other_plus3 = [name for name in skills if name not in CANDIDATE_SET]
    socket_state, sockets = _socket_state(title)
    ethereal = bool(ETHEREAL.search(title))
    material = bool(MATERIAL.search(title))
    enhanced = [
        value
        for value in helmet_query._numbers(helmet_query.ENHANCED, title)
        if 1 <= value <= helmet_query.helmet_base_logic.MAX_ENHANCED_DEFENSE
    ]
    category = "candidate"
    reason = ""
    if _completed_runeword(title):
        category = "unrecognised"
        reason = "标题描述的是已经完成的符文之语"
    elif BUNDLE.search(title):
        category = "bundle"
        reason = "标题包含赠品、多件或搭售"
    elif _has_other_helmet_base(title) and base is None:
        category = "unrecognised"
        reason = "标题命中其他通用或野蛮人底材"
    elif base is None and not skills:
        category = "unrecognised"
        reason = "没有确认到德鲁伊专属头盔或德鲁伊+3技能"
    return {
        "module": "druid_helmet",
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "base": base["name"] if base else "未写底材",
        "base_code": base["code"] if base else "",
        "base_grade": base["grade"] if base else "",
        "required_strength": base["required_strength"] if base else None,
        "plus3_skills": skills,
        "primary_candidates": candidates,
        "other_plus3_skills": other_plus3,
        "socket_state": socket_state,
        "sockets": sockets,
        "enhanced_defense": enhanced[0] if len(enhanced) == 1 else None,
        "form": "无形" if ethereal else "有形" if material else "未写",
    }


@dataclass(frozen=True)
class DruidHelmetQuerySettings:
    source: str = "live"
    primary_skill: str = "不限"
    socket_mode: str = "不限"
    form: str = "不限"
    enhanced_defense: tuple[int, int] | None = None
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None
    defense: tuple[int, int] | None = None
    enhanced_durability: tuple[int, int] | None = None
    base_code: str = ""
    search_mode: str = 'fast'


def evaluate_rows(
    raw_rows: list[dict],
    settings: DruidHelmetQuerySettings,
) -> dict:
    if (
        settings.primary_skill != "不限"
        and settings.primary_skill not in CANDIDATE_SET
    ):
        raise ValueError("未知的德鲁伊主技能。")
    if settings.socket_mode not in {"不限", "天然3孔", "无孔/任务3孔"}:
        raise ValueError("未知孔状态。")
    if settings.form not in {"不限", "有形", "无形"}:
        raise ValueError("未知形态。")
    if settings.enhanced_defense:
        low, high = settings.enhanced_defense
        if low > high or low < 0 or high > 15:
            raise ValueError("底材 ED 范围必须在0–15之间且低值不大于高值。")
    groups = {
        "matched": [],
        "outside": [],
        "unknown": [],
        "unrecognised": [],
        "blind": [],
        "bundle": [],
        "over": [],
    }
    for raw in raw_rows:
        row = standardize_listing(raw)
        socket_info.enrich(row,raw,'category',maximum=3)
        if row["category"] != "candidate":
            row["group"] = row["category"]
            groups[row["category"]].append(row)
            continue
        if not row["primary_candidates"]:
            row["group"] = "outside"
            row["reason"] = "未识别出德鲁伊+3技能"
            groups["outside"].append(row)
            continue
        if (
            settings.primary_skill != "不限"
            and settings.primary_skill not in row["primary_candidates"]
        ):
            row["group"] = "outside"
            row["reason"] = f"没有+3{settings.primary_skill}"
            groups["outside"].append(row)
            continue
        if settings.form == "有形" and row["form"] == "无形":
            row["group"] = "outside"
            row["reason"] = "不符合有形筛选"
            groups["outside"].append(row)
            continue
        if settings.form == "无形" and row["form"] != "无形":
            row["group"] = "outside"
            row["reason"] = "不符合无形筛选"
            groups["outside"].append(row)
            continue
        if row["socket_state"] == "invalid":
            row["group"] = "outside"
            row["reason"] = "当前孔数为1孔、2孔或非法孔数"
            groups["outside"].append(row)
            continue
        if row["socket_state"] == "unknown" and settings.socket_mode != "不限":
            row["group"] = "unknown"
            row["reason"] = "没有写当前孔数"
            groups["unknown"].append(row)
            continue
        if row.get('socket_current') is not None and row['socket_current'] not in {0,3}:
            row['group']='outside';row['reason']='当前孔数不在本路线可筛范围';groups['outside'].append(row);continue
        if settings.socket_mode == "天然3孔" and row["socket_state"] != "natural3":
            row["group"] = "outside"
            row["reason"] = "不是天然3孔"
            groups["outside"].append(row)
            continue
        if (
            settings.socket_mode == "无孔/任务3孔"
            and row["socket_state"] not in {"empty", "task3"}
        ):
            row["group"] = "outside"
            row["reason"] = "不是无孔/任务3孔"
            groups["outside"].append(row)
            continue
        if (
            settings.enhanced_defense
            and settings.enhanced_defense != (0, 15)
        ):
            if row["enhanced_defense"] is None:
                row["group"] = "unknown"
                row["reason"] = "没有写出底材 ED"
                groups["unknown"].append(row)
                continue
            low, high = settings.enhanced_defense
            if not low <= row["enhanced_defense"] <= high:
                row["group"] = "outside"
                row["reason"] = (
                    f"底材 ED {row['enhanced_defense']}% "
                    f"不在 {low}–{high}%"
                )
                groups["outside"].append(row)
                continue
        row["group"] = "matched"
        groups["matched"].append(row)

    import white_armor_attributes as armor_attrs
    armor_attrs.apply(groups, settings, ('defense', 'enhanced_durability'), BASES, derive=True, select_base=True)
    for rows in groups.values():
        rows.sort(key=lambda row: (
            0 if row.get("socket_state") == "natural3" else 1,
            float(row.get("price") or 0),
        ))
    return {
        "name": "德鲁伊头盔（候选技能不完整）",
        "route": "DD373 白色底材 · 德鲁伊头盔",
        "pool_size": len(raw_rows),
        "groups": groups,
        "fetch_errors": [],
        "verification_required": False,
        "standardization": {
            "structured": sum(
                bool(row["primary_candidates"])
                for rows in groups.values()
                for row in rows
            ),
            "counts": {"conflict": 0},
        },
    }


def run_query(
    settings: DruidHelmetQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    evaluate_rows([], settings)
    if settings.source == "sample":
        sample_path = (
            ROOT / "runtime" / "base-research" / "druid-helmet-pool.json"
        )
        payload = json.loads(sample_path.read_text(encoding="utf-8"))
        raw = payload.get("listings") or []
        errors, verification, verification_url = [], False, ""
    else:
        raw, errors, verification, verification_url = (
            helmet_query.fetch_helmet_pool(
                helmet_query.HelmetQuerySettings(
                    source=settings.source,
                    season=settings.season,
                    mode=settings.mode,
                    version=settings.version,
                    cookie_header=settings.cookie_header,
                    max_pages=settings.max_pages,
                form=settings.form,
                sockets=3 if settings.socket_mode=='天然3孔' else 0 if settings.socket_mode=='无孔/任务3孔' else None,
                keyword_terms=search_plan.helm_terms(settings),
                ),
                progress,
                cancelled,
            )
        )
    result = evaluate_rows(raw, settings)
    result["fetch_errors"] = errors
    result["verification_required"] = verification
    result["verification_url"] = verification_url
    if settings.source != 'sample':result['search_plan']=search_plan.describe(settings)
    result['cancelled']=bool(cancelled and cancelled())
    return result
