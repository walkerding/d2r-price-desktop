"""Cross-base query engine for useful elite general helmets."""
from __future__ import annotations
import socket_evidence as socket_info

import json
import re
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import core
import dd373_white_filters
import helmet_base_logic
from d2rprice.models import Query


DATA_PATH = (
    Path(__file__).resolve().parent / "data" / "helmet_elite_bases_v1.json"
)
WHITE_TYPE_ID = "tk989m"
HELMET_SUB_TYPE_ID = "qt016s"

EXTRA_ALIASES = {
    "uhm": ("巨角头盔",),
    "urn": ("日冕之冠",),
    "usk": (
        "恶魔头骨",
        "恶魔头盖骨",
        "恶魔头盖面具",
        "恶魔头骨面具",
        "恶魔脸",
        "恶魔面具",
        "恶魔头",
    ),
    "uh9": ("骸骨面具",),
}
CLASS_HELMET = re.compile(
    r"野蛮人|德鲁伊|战斗命令|战斗号令|战斗怒吼|战吼|"
    r"(?<![A-Za-z])BO(?![A-Za-z])|[245]\s*波|波头|波底材|"
    r"娃娃头|飞机头|狂暴连击|尖牙盔|暴怒面具|鹿角头盔|"
    r"复仇者头盔|知识底材角盔",
    re.I,
)
SOCKET_NUMBER = r"[0-9一二三四五六七八九]"
ACTUAL_SOCKET = re.compile(
    rf"(?<!任务)(?:天然|已)?\s*({SOCKET_NUMBER})\s*孔"
)
TASK_SOCKET = re.compile(
    rf"任务(?:必|直接)?\s*({SOCKET_NUMBER})\s*孔|可(?:打|堵)孔"
)
ETHEREAL = re.compile(r"无形|非有形|ETH(?!\w)", re.I)
MATERIAL = re.compile(r"有形", re.I)
ENHANCED = re.compile(r"(?<!\d)(\d{1,3})\s*(?:ED|增强防御)", re.I)
FINAL_DEFENSE_PATTERNS = (
    re.compile(r"(\d{2,5})\s*(?:点)?(?:防|防御)", re.I),
    re.compile(r"(?:防御|防)\s*[：:]?\s*(\d{2,5})", re.I),
    re.compile(r"(\d{2,5})\s*DEF(?!\w)", re.I),
)
RANDOM_STOCK = re.compile(r"随机发|优先发|自选|任选|随几发|先到先得")
BUNDLE = re.compile(r"送|赠|打包|买一送一|拍\s*1\s*发\s*[2-9]")


def _load_payload() -> dict:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


PAYLOAD = _load_payload()
BASES = tuple(PAYLOAD["items"])
BASE_BY_CODE = {item["code"]: item for item in BASES}
ALIASES = {
    item["code"]: tuple(dict.fromkeys((
        *item["aliases"],
        *EXTRA_ALIASES.get(item["code"], ()),
    )))
    for item in BASES
}


def parse_defense_text(text: str) -> tuple[int, int] | None:
    """Parse ``210`` or ``200-215`` into an inclusive defense range."""
    cleaned = text.strip().replace("～", "-").replace("~", "-")
    if not cleaned:
        return None
    found = re.fullmatch(
        r"\s*(\d{1,5})\s*(?:[-–—]\s*(\d{1,5})\s*)?",
        cleaned,
    )
    if not found:
        raise ValueError("防御值请输入单个整数或“最小值-最大值”。")
    low = int(found.group(1))
    high = int(found.group(2) or low)
    if low > high:
        raise ValueError("防御范围的低值不能大于高值。")
    return low, high


def _numbers(pattern: re.Pattern[str], title: str) -> list[int]:
    found = []
    for match in pattern.finditer(title):
        value = match.group(1)
        if value.isdigit():
            found.append(int(value))
        else:
            found.append("一二三四五六七八九".index(value) + 1)
    return sorted(set(found))


def _final_defense(title: str) -> list[int]:
    found = []
    for pattern in FINAL_DEFENSE_PATTERNS:
        found.extend(_numbers(pattern, title))
    return sorted(set(found))


def _match_bases(title: str) -> list[str]:
    return [
        code for code, aliases in ALIASES.items()
        if any(alias.casefold() in title.casefold() for alias in aliases)
    ]


def _is_completed_runeword(title: str, *, has_base: bool) -> bool:
    if has_base or re.search(r"底材|材料|任务|可(?:打|堵)孔", title):
        return False
    if re.search(r"成品|已完成|已经做好|做好的", title):
        return True
    names = sorted(PAYLOAD.get("runeword_names") or (), key=len, reverse=True)
    prefix = title.lstrip("+ ").lower()
    return any(prefix.startswith(name.lower()) for name in names)


def standardize_listing(raw: dict) -> dict:
    title = raw.get("title") or ""
    matches = _match_bases(title)
    category = "candidate"
    reason = ""
    if CLASS_HELMET.search(title):
        category = "unrecognised"
        reason = "职业专属或技能型头盔，不属于通用头盔底材"
    elif _is_completed_runeword(title, has_base=bool(matches)):
        category = "unrecognised"
        reason = "标题描述的是已经完成的符文之语"
    elif len(matches) > 1:
        category = "unrecognised"
        reason = "标题同时包含多个有效头盔底材"
    elif not matches:
        category = "unrecognised"
        reason = "没有命中精华通用头盔白名单"
    elif BUNDLE.search(title):
        category = "bundle"
        reason = "标题包含赠品、多件或搭售"

    base = BASE_BY_CODE[matches[0]] if len(matches) == 1 else {}
    title_without_task = TASK_SOCKET.sub(" ", title)
    actual_sockets = _numbers(ACTUAL_SOCKET, title_without_task)
    if re.search(r"无孔|未打孔|没有孔|光板",title_without_task) and not actual_sockets:
        actual_sockets = [0]
    task_sockets = _numbers(TASK_SOCKET, title)
    ethereal = bool(ETHEREAL.search(title))
    material = bool(MATERIAL.search(title))
    final_defense = _final_defense(title)
    enhanced = [
        value for value in _numbers(ENHANCED, title)
        if 1 <= value <= helmet_base_logic.MAX_ENHANCED_DEFENSE
    ]
    invalid_enhanced = [
        value for value in _numbers(ENHANCED, title)
        if value > helmet_base_logic.MAX_ENHANCED_DEFENSE
    ]
    if len(final_defense) == 1:
        defense = final_defense[0]
        defense_source = "explicit"
    elif len(final_defense) > 1:
        defense = None
        defense_source = "ambiguous"
    elif invalid_enhanced:
        defense = None
        defense_source = "suspected_ed_typo"
    else:
        defense = None
        defense_source = "missing"

    strength = None
    if base:
        strength = (
            base["required_strength_ethereal"]
            if ethereal
            else base["required_strength"]
        )
    return {
        "title": title,
        "price": str(raw.get("price") or "0"),
        "url": raw.get("url") or "",
        "shop_number": raw.get("shop_number") or "",
        "category": category,
        "reason": reason,
        "base": base.get("name") or "",
        "base_code": base.get("code") or "",
        "form": "无形" if ethereal else "有形" if material else "未写",
        "defense": defense,
        "defense_source": defense_source,
        "enhanced_defense": enhanced[0] if len(enhanced) == 1 else None,
        "sockets": actual_sockets[0] if len(actual_sockets) == 1 else None,
        "task_socket_mentioned": bool(TASK_SOCKET.search(title)),
        "task_sockets": task_sockets[0] if len(task_sockets) == 1 else None,
        "required_strength": strength,
        "random_stock": bool(RANDOM_STOCK.search(title)),
    }


@dataclass(frozen=True)
class HelmetQuerySettings:
    source: str = "live"
    form: str = "无形"
    base_code: str = ""
    defense: tuple[int, int] | None = None
    enhanced_defense: tuple[int, int] | None = None
    season: str = ""
    mode: str = ""
    version: str = ""
    cookie_header: str = ""
    max_pages: int | None = None
    sockets: int | None = None
    enhanced_durability: tuple[int, int] | None = None
    keyword_terms: tuple[str,...] = ()


def evaluate_rows(
    raw_rows: list[dict],
    settings: HelmetQuerySettings,
) -> dict:
    import item_capabilities as caps
    codes=[settings.base_code] if settings.base_code else list(BASE_BY_CODE)
    caps.validate_socket_selection(codes, "white","helmet",settings.sockets)
    if settings.form not in {"有形", "无形"}:
        raise ValueError("形态必须选择有形或无形。")
    if settings.base_code and settings.base_code not in BASE_BY_CODE:
        raise ValueError("未知头盔底材。")
    if settings.defense:
        codes = (settings.base_code,) if settings.base_code else ()
        helmet_base_logic.validate_defense_input(
            settings.defense[0],
            settings.defense[1],
            settings.form,
            codes,
        )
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
    pool = 0
    for raw in raw_rows:
        row = standardize_listing(raw)
        socket_info.enrich(row,raw,'category')
        caps.flag_impossible_row(row,'category',codes,'white','helmet')
        if settings.base_code and row["base_code"] != settings.base_code:
            continue
        pool += 1
        if row["category"] != "candidate":
            row["group"] = row["category"]
            groups[row["category"]].append(row)
            continue

        if settings.form == "无形":
            if row["form"] == "有形":
                row["group"] = "outside"
                row["reason"] = "明确为有形，不符合佣兵无形查询"
                groups["outside"].append(row)
                continue
            if row["form"] == "未写":
                row["group"] = "unknown"
                row["reason"] = "没有明确写无形"
                groups["unknown"].append(row)
                continue
        elif row["form"] == "无形":
            row["group"] = "outside"
            row["reason"] = "明确为无形，不符合角色有形查询"
            groups["outside"].append(row)
            continue
        else:
            row["effective_form"] = (
                row["form"] if row["form"] == "有形"
                else "有形（未标注无形）"
            )

        defense = row["defense"]
        if defense is None and row["enhanced_defense"] is not None:
            defense = helmet_base_logic.defense_from_ed(
                BASE_BY_CODE[row["base_code"]],
                row["enhanced_defense"],
                ethereal=(settings.form == "无形"),
            )
            row["defense_source"] = "derived"
            row["defense"] = defense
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
        if settings.defense:
            if defense is None:
                row["group"] = "unknown"
                row["reason"] = (
                    "隐藏的ED疑似最终防御，但没有明确防御值"
                    if row["defense_source"] == "suspected_ed_typo"
                    else "没有最终防御或可推导的ED"
                )
                groups["unknown"].append(row)
                continue
            low, high = settings.defense
            if not low <= defense <= high:
                row["group"] = "outside"
                row["reason"] = f"防御 {defense} 不在 {low}–{high}"
                groups["outside"].append(row)
                continue
        if settings.sockets is not None:
            actual=row["sockets"]
            if actual is None and row["task_socket_mentioned"]:actual=0
            if actual is None:
                row["group"]="unknown";row["reason"]="没有写当前孔数"
                groups["unknown"].append(row);continue
            if actual != settings.sockets:
                row["group"]="outside";row["reason"]="孔数不符合条件"
                groups["outside"].append(row);continue
        row["group"] = "matched"
        groups["matched"].append(row)

    import white_armor_attributes as armor_attrs
    armor_attrs.apply(groups, settings, ('enhanced_durability',), BASES, derive=False, select_base=False)
    for rows in groups.values():
        rows.sort(key=lambda row: float(row.get("price") or 0))
    return {
        "name": "精华通用头盔",
        "route": "DD373 白色底材 · 头盔",
        "pool_size": pool,
        "groups": groups,
        "fetch_errors": [],
        "verification_required": False,
        "standardization": {
            "structured": sum(
                bool(row["base"]) for rows in groups.values() for row in rows
            ),
            "counts": {"conflict": 0},
        },
    }


def _cookie_opener(cookie_header: str):
    def opener(request, timeout):
        if cookie_header:
            request.add_unredirected_header("Cookie", cookie_header)
        return urllib.request.urlopen(request, timeout=timeout)
    return opener


def fetch_helmet_pool(
    settings: HelmetQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[list[dict], list[str], bool, str]:
    if settings.source == "sample":
        path = (
            Path(__file__).resolve().parent
            / "runtime" / "base-research" / "helmet-chest-market.json"
        )
        payload = json.loads(path.read_text(encoding="utf-8"))
        return [
            row for row in payload.get("listings", [])
            if row.get("slot") == "头盔"
        ], [], False, ""
    realm = core.realm_for(settings.season, settings.version, settings.mode)
    channel = core.Dd373Channel(core.Fetcher(
        min_interval=0.8,
        timeout=30,
        ttl=300,
        cache_dir=core.LOCAL_CACHE,
        opener=_cookie_opener(settings.cookie_header),
    ))
    attach_property = dd373_white_filters.filter_property(
        channel,
        type_id=WHITE_TYPE_ID,
        sub_type_id=HELMET_SUB_TYPE_ID,
        realm=realm,
        form=settings.form,
        sockets=(settings.sockets,) if settings.sockets is not None else (),
    )
    rows: dict[str, dict] = {}
    errors: list[str] = []
    for term in settings.keyword_terms or (None,):
        if cancelled and cancelled():break
        page = 1
        while settings.max_pages is None or page <= settings.max_pages:
            if cancelled and cancelled():
                break
            if progress:
                progress(f"抓取头盔 {term or '类别'} {page} 页…")
            try:
                result = channel.query(Query(
                    kind="keyword" if term else "category",
                    keyword=term or "",
                    type_id=WHITE_TYPE_ID,
                    sub_type_id=HELMET_SUB_TYPE_ID,
                    realm=realm,
                    attach_property=attach_property or None,
                    page=page,
                ))
            except Exception as exc:  # noqa: BLE001 - surfaced in the UI
                errors.append(f"头盔第 {page} 页：{exc}")
                break
            if result.warning == core.WARNING_RATE_LIMITED:
                errors.append("DD373 返回了人机验证/WAF 页面")
                return list(rows.values()), errors, True, result.request_url
            if result.warning == core.WARNING_PARSE_BROKEN:
                errors.append("DD373 页面结构无法识别")
                break
            for listing in result.listings:
                rows.setdefault(listing.shop_number or listing.title, {
                    "title": listing.title,
                    "price": str(listing.price_cny),
                    "url": listing.url,
                    "shop_number": listing.shop_number,
                })
            if not result.has_more:
                break
            page += 1
    return list(rows.values()), errors, False, ""


def run_query(
    settings: HelmetQuerySettings,
    progress: Callable[[str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> dict:
    evaluate_rows([], settings)
    raw, errors, verification, verification_url = fetch_helmet_pool(
        settings,
        progress,
        cancelled,
    )
    result = evaluate_rows(raw, settings)
    result["fetch_errors"] = errors
    result["verification_required"] = verification
    result["verification_url"] = verification_url
    return result
