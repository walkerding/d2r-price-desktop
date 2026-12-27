"""Query engine for Barbarian three-socket 5BO helmets."""
from __future__ import annotations
import socket_evidence as socket_info
import white_search_plan as search_plan
import white_specific_skills as specific

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import helmet_query


DATA_PATH = (
    Path(__file__).resolve().parent
    / "data" / "barbarian_helm_bases_v1.json"
)
PAYLOAD = json.loads(DATA_PATH.read_text(encoding="utf-8"))
BASES = tuple(PAYLOAD["items"])
RUNEWORD_NAMES = tuple(
    sorted(PAYLOAD.get("runeword_names") or (), key=len, reverse=True)
)

BO_PATTERN = re.compile(
    r"(?<!\d)([1-6]|[一二三四五六])\s*"
    r"(?:BO|战斗命令|战斗号令|战争命令|波)",
    re.I,
)
BC_PATTERN = re.compile(
    r"(?<!\d)([1-6]|[一二三四五六])\s*"
    r"(?:BC|战斗指挥|战争指挥)",
    re.I,
)
FI_PATTERN = re.compile(
    r"(?<!\d)([1-6]|[一二三四五六])\s*"
    r"(?:FI|寻物|寻找物品)",
    re.I,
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
BUNDLE = re.compile(
    r"送|赠|打包|买一送一|任选|自选|随便挑|"
    r"拍\s*1\s*发\s*[2-9]|拍\s*[2-9]"
)
COMPLETED_RUNEWORD = re.compile(r"成品|已完成|已经做好|做好的")
OTHER_SKILLS = re.compile(
    r"战嚎|战嗥|战斗怒吼|狂战士|旋风|狂乱|专心|"
    r"跳跃|加速|铁布衫|自然抵抗|增加耐力|"
    r"双手挥击|双手投掷|投掷精通|斧精通|剑精通|"
    r"长柄精通|长矛精通|钉头锤精通|寻找药水"
)


def _number(value: str | None) -> int | None:
    if value is None:
        return None
    if value.isdigit():
        return int(value)
    return "一二三四五六".index(value) + 1


def _skill_level(pattern: re.Pattern[str], title: str) -> int | None:
    levels = [
        level for match in pattern.finditer(title)
        if (level := _number(match.group(1))) is not None
    ]
    return max(levels) if levels else None


def _base(title: str) -> dict | None:
    matches = [
        base for base in BASES
        if any(alias.casefold() in title.casefold() for alias in base["aliases"])
    ]
    return matches[0] if len(matches) == 1 else None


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
            return "socketable3", 0
        return "invalid", unique[0]
    if TASK_THREE_SOCKET.search(title):
        return "socketable3", 0
    if EMPTY_SOCKET.search(title):
        return "socketable3", 0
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
    bo = _skill_level(BO_PATTERN, title)
    if bo != 3 and re.search(
        r"(?<!\d)(?:5|五)\s*(?:BO|波头|波底材)",
        title,
        re.I,
    ):
        bo = 3
        bo_source = "5BO/5波简称"
    else:
        bo_source = "明确3BO" if bo == 3 else ""
    bc = _skill_level(BC_PATTERN, title)
    fi = _skill_level(FI_PATTERN, title)
    socket_state, sockets = _socket_state(title)
    ethereal = bool(ETHEREAL.search(title))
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
    elif base is None and bo is None:
        category = "unrecognised"
        reason = "没有确认到野蛮人三孔头盔底材或BO技能"
    return {
        "module": "barbarian_helmet",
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
        "bo": bo,
        "bo_source": bo_source,
        "bc": bc,
        "fi": fi,
        "other_skills": sorted(set(OTHER_SKILLS.findall(title))),
        "skill_levels": specific.levels("barbarian",title),
        "socket_state": socket_state,
        "sockets": sockets,
        "enhanced_defense": enhanced[0] if len(enhanced) == 1 else None,
        "ethereal": ethereal,
    }


@dataclass(frozen=True)
class BarbarianHelmetQuerySettings:
    source: str = "live"
    form: str = "不限"
    socket_mode: str = "不限"
    require_bc: bool = False
    require_fi: bool = False
    enhanced_defense: tuple[int, int] | None = None
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None
    defense: tuple[int, int] | None = None
    enhanced_durability: tuple[int, int] | None = None
    base_code: str = ""
    require_bo: bool = True
    skill_conditions: tuple[tuple[str,int], ...] | None = None
    search_mode: str = 'fast'


def evaluate_rows(
    raw_rows: list[dict],
    settings: BarbarianHelmetQuerySettings,
) -> dict:
    if settings.skill_conditions is not None:
        specific.validate('barbarian',settings.skill_conditions,3-int(settings.require_bo))
        if any(n=='战斗命令' for n,_ in settings.skill_conditions):raise ValueError('战斗命令请通过3BO复选框选择')
    if settings.form not in {"不限", "有形", "无形"}:
        raise ValueError("未知形态。")
    if settings.socket_mode not in {"不限", "天然3孔", "无孔/任务3孔"}:
        raise ValueError("未知孔状态。")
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
        if settings.form == "有形" and row["ethereal"]:
            row["group"] = "outside"
            row["reason"] = "标题为无形，不符合有形筛选"
            groups["outside"].append(row)
            continue
        if settings.form == "无形" and not row["ethereal"]:
            row["group"] = "outside"
            row["reason"] = "没有明确写无形，不符合无形筛选"
            groups["outside"].append(row)
            continue
        if settings.require_bo and settings.skill_conditions is not None and len(specific.level_sets('barbarian',row['title']).get('战斗命令',()))>1:
            row['group']='unknown';row['reason']='BO等级标注冲突';groups['unknown'].append(row);continue
        if settings.require_bo and row["bo"] != 3 and row.get('skill_levels',{}).get('战斗命令') != 3:
            row["group"] = "unknown" if settings.skill_conditions is not None and row['bo'] is None and '战斗命令' not in row['skill_levels'] else 'outside' 
            row["reason"] = "没有达到基础3BO"
            groups[row["group"]].append(row)
            continue
        if row["socket_state"] == "invalid":
            row["group"] = "outside"
            row["reason"] = "当前孔数为1孔、2孔或非法孔数"
            groups["outside"].append(row)
            continue
        if row["socket_state"] == "unknown" and settings.socket_mode != "不限":
            row["group"] = "unknown"
            row["reason"] = "没有写当前孔数，无法确认三孔条件"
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
            and row["socket_state"] not in {"empty","task3","socketable3"}
        ):
            row["group"] = "outside"
            row["reason"] = "不是无孔/任务可3孔"
            groups["outside"].append(row)
            continue
        if settings.skill_conditions is not None:
            group,reason=specific.match(row['skill_levels'],settings.skill_conditions)
            if group!='matched':row['group']=group;row['reason']=reason;groups[group].append(row);continue
        if settings.require_bc and not row["bc"]:
            row["group"] = "unknown"
            row["reason"] = "没有明确提供BC"
            groups["unknown"].append(row)
            continue
        if settings.require_fi and not row["fi"]:
            row["group"] = "unknown"
            row["reason"] = "没有明确提供FI"
            groups["unknown"].append(row)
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
        "name": "野蛮人头盔 · 5BO底材",
        "route": "DD373 白色底材 · 野蛮人头盔",
        "pool_size": len(raw_rows),
        "groups": groups,
        "fetch_errors": [],
        "verification_required": False,
        "standardization": {
            "structured": sum(
                row["bo"] == 3
                for rows in groups.values()
                for row in rows
            ),
            "counts": {"conflict": 0},
        },
    }


def run_query(
    settings: BarbarianHelmetQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    evaluate_rows([], settings)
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
