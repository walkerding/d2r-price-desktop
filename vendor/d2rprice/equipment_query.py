# -*- coding: utf-8 -*-
"""按装备查价：一条独立于旧「词缀概念」体系的链路。

和旧链路的区别
--------------
旧链路（`domain.extract_affix_values`）只按人工配的「写法」正则在标题里
找数值，找不到就整条放弃。它对「卖家写连数 `5733`」「写了镶嵌后总值」
「两处说法矛盾」这些情况无能为力。

这条链路直接用 `affix_parse.parse_title`：
    人工写法 → 同义词 → 英文缩写 → 单字标记 → 连数对齐 → 裸数字归属
每一层都会把候选值汇总起来，有冲突就整条废弃（不挑「看起来对」的那个）。

数据来源
--------
`data/dictionaries/final_items_v3.json`（v3 结构 + 迁移回来的「数字匹配」）：
    {"t": "{v1}%强化伤害", "v": [40, 75], "写法": ["ED"], "数字匹配": true}
    {"text": "+30% 更快速格挡"}
    {"one_of": [{"t": "{v1}%魔法技能伤害", "lo": 3, "hi": 5}, ...]}
"""
from __future__ import annotations

import json
import pathlib
import re
import statistics
from dataclasses import dataclass, field
from decimal import Decimal

from d2rprice.affix_parse import (ParsedAffix, MutexGroup, MutexOption,
                                  parse_jewel, parse_title, unembed)

# v3 库里「{v1}」「{v}」这类占位符
_VAR_TOKEN = re.compile(r"\{v\d*\}")


def _clean(name: str) -> str:
    """`{v1}%强化伤害` → `强化伤害`。"""
    text = _VAR_TOKEN.sub("", name or "")
    text = text.replace("%", "").replace("+", "")
    return re.sub(r"\s+", "", text).strip()


def _range_of(entry: dict) -> tuple[int, int] | None:
    """取可变词条区间。双变量（`[[1,2],[3,5]]`）返回 None —— 暂不支持。"""
    span = entry.get("v")
    if (isinstance(span, list) and len(span) == 2
            and all(isinstance(x, int) for x in span)):
        return span[0], span[1]
    return None


@dataclass(frozen=True)
class AffixInfo:
    """界面上要展示的一个可变词条。"""

    name: str
    minimum: int
    maximum: int
    writings: tuple[str, ...]
    counted: bool          # 数字匹配：参与区间比对
    key: str               # 稳定标识（清洗后的名字）


@dataclass(frozen=True)
class GroupInfo:
    """一个互斥组（N 选 1）。"""

    options: tuple[tuple[str, int, int], ...]     # (名字, 下限, 上限)


@dataclass
class EquipmentConfig:
    """一件装备的解析配置。"""

    slug: str
    name: str
    slot: str
    search: tuple[str, ...]
    affixes: list[ParsedAffix] = field(default_factory=list)
    fixed_values: set[int] = field(default_factory=set)
    mutex_groups: list[MutexGroup] = field(default_factory=list)
    infos: list[AffixInfo] = field(default_factory=list)
    groups: list[GroupInfo] = field(default_factory=list)

    def counted_keys(self) -> set[str]:
        return {info.key for info in self.infos if info.counted}

    def affix_by_key(self, key: str) -> AffixInfo | None:
        for info in self.infos:
            if info.key == key:
                return info
        return None


class DatabaseError(Exception):
    """数据库读取/结构问题。"""


# --------------------------------------------------------------------------- 读取

_DB_CACHE: dict[str, dict] = {}


def load_database(path: pathlib.Path) -> dict:
    """读 v3 数据库，按 mtime 缓存。返回 {slug: item}。"""
    key = str(path)
    stamp = path.stat().st_mtime
    cached = _DB_CACHE.get(key)
    if cached is not None and cached.get("_stamp") == stamp:
        return cached["items"]

    raw = json.loads(path.read_text(encoding="utf-8"))
    entries = raw.get("items")
    if not isinstance(entries, list):
        raise DatabaseError("数据库缺少 items 数组：%s" % path)
    items = {item["slug"]: item for item in entries if item.get("slug")}
    _DB_CACHE[key] = {"_stamp": stamp, "items": items}
    return items


def build_config(item: dict) -> EquipmentConfig:
    """把一条 v3 记录转成解析配置。

    **只有 `数字匹配` 为真的可变词条参与区间比对** —— 这个字段决定噪音词条
    （防御、对亡灵伤害之类）是否会把「全部解析出」这件事搞砸。
    实测：不加这层过滤，狮鹫之眼的完全解析率从 50.6% 掉到 5.5%。
    """
    slug = item.get("slug") or ""
    names = item.get("names") or {}
    name = names.get("cn") or slug
    search = tuple(w.strip() for w in (item.get("search") or "").split(",")
                   if w.strip())

    affixes: list[ParsedAffix] = []
    fixed: set[int] = set()
    groups: list[MutexGroup] = []
    infos: list[AffixInfo] = []
    group_infos: list[GroupInfo] = []

    for entry in item.get("affixes") or []:
        if "one_of" in entry:
            options: list[MutexOption] = []
            display: list[tuple[str, int, int]] = []
            for opt in entry["one_of"]:
                opt_name = _clean(opt.get("t") or "")
                lo, hi = opt.get("lo"), opt.get("hi")
                if not (isinstance(lo, int) and isinstance(hi, int) and opt_name):
                    continue
                options.append(MutexOption(opt_name, lo, hi))
                display.append((opt_name, lo, hi))
            if options:
                groups.append(MutexGroup(tuple(options)))
                group_infos.append(GroupInfo(tuple(display)))
            continue

        span = _range_of(entry)
        if span is not None:
            affix_name = _clean(entry.get("t") or "") or (entry.get("t") or "")
            writings = tuple(entry.get("写法") or ())
            counted = bool(entry.get("数字匹配"))
            if counted:
                affixes.append(ParsedAffix(affix_name, span[0], span[1], writings))
            infos.append(AffixInfo(name=affix_name, minimum=span[0],
                                   maximum=span[1], writings=writings,
                                   counted=counted, key=affix_name))
            continue

        for match in re.finditer(r"\d+", entry.get("text") or ""):
            fixed.add(int(match.group(0)))

    return EquipmentConfig(slug=slug, name=name, slot=item.get("slot") or "",
                           search=search, affixes=affixes, fixed_values=fixed,
                           mutex_groups=groups, infos=infos, groups=group_infos)


# --------------------------------------------------------------------------- 解析

@dataclass
class ParsedListing:
    """一条挂单的解析结果。"""

    title: str
    price: Decimal
    url: str
    shop_number: str
    values: dict[str, int] = field(default_factory=dict)
    mutex: list[str] = field(default_factory=list)
    conflicts: dict[str, tuple[int, ...]] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)   # 参与比对但没解析出的
    # 解析出来但超出装备区间的值 —— 可能是镶嵌后总值、也可能是卖家写错。
    # 不丢弃，单独归一类给用户自己看。
    overflow: dict[str, int] = field(default_factory=dict)
    unrecognised: bool = False


def parse_listing(title: str, price, url: str, shop_number: str,
                  config: EquipmentConfig) -> ParsedListing:
    """解析一条挂单。

    `values` 只保留**参与比对**的词条（数字匹配为真的那些）。
    珠宝描述会让「镶嵌后总值」超出区间，所以解析完要过一次 unembed。
    """
    result = parse_title(title, config.affixes, config.fixed_values,
                         config.mutex_groups)
    jewel = parse_jewel(title)
    if jewel is not None and config.affixes:
        result = unembed(result, jewel, config.affixes)

    counted = config.counted_keys()
    values = {name: value for name, value in result.values.items()
              if not counted or name in counted}
    missing = [info.name for info in config.infos
               if info.counted and info.name not in values]

    return ParsedListing(
        title=title,
        price=Decimal(str(price)),
        url=url,
        shop_number=shop_number,
        values=values,
        mutex=list(result.mutex_choices),
        conflicts=dict(result.conflicts),
        missing=missing,
        overflow=dict(result.out_of_range),
        unrecognised=not values and not result.mutex_choices,
    )


# --------------------------------------------------------------------------- 离线样本

SAMPLE_DIR = pathlib.Path(__file__).resolve().parent.parent / "data" / "samples"


def load_samples(slug: str, directory: pathlib.Path | None = None) -> list[dict]:
    """读某件装备的历史抓取样本（真实标题，不是编的）。

    网络受限或想先看看效果时用它 —— 数据来自之前实地抓取的挂单，
    价格是当时的成交/挂单价，只用于演示解析链路是否正常。
    """
    folder = pathlib.Path(directory or SAMPLE_DIR)
    path = folder / ("%s.json" % slug)
    if not path.exists():
        return []
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(rows, list):
        return []
    cleaned = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or not row.get("title"):
            continue
        cleaned.append({
            "title": row["title"],
            "price": row.get("price") or 1,
            "url": row.get("url") or "",
            "shop_number": row.get("shop_number") or "sample-%d" % index,
        })
    return cleaned


def available_samples(directory: pathlib.Path | None = None) -> set[str]:
    """有样本的装备 slug 集合。"""
    folder = pathlib.Path(directory or SAMPLE_DIR)
    if not folder.is_dir():
        return set()
    return {path.stem for path in folder.glob("*.json")}


# --------------------------------------------------------------------------- 阶梯

@dataclass(frozen=True)
class LadderBucket:
    """价格阶梯的一档。"""

    value: int
    count: int
    min_price: Decimal
    median_price: Decimal
    max_price: Decimal
    small_sample: bool

    def as_dict(self) -> dict:
        return {
            "value": self.value,
            "count": self.count,
            "min_price": str(self.min_price),
            "median_price": str(self.median_price),
            "max_price": str(self.max_price),
            "small_sample": self.small_sample,
        }


SMALL_SAMPLE = 5


def build_ladder(pairs: list[tuple[int, Decimal]]) -> tuple[LadderBucket, ...]:
    """(数值, 价格) → 按数值分档的阶梯表。"""
    by_value: dict[int, list[Decimal]] = {}
    for value, price in pairs:
        by_value.setdefault(value, []).append(price)

    buckets = []
    for value in sorted(by_value):
        prices = sorted(by_value[value])
        buckets.append(LadderBucket(
            value=value,
            count=len(prices),
            min_price=prices[0],
            median_price=Decimal(str(statistics.median(prices))),
            max_price=prices[-1],
            small_sample=len(prices) < SMALL_SAMPLE,
        ))
    return tuple(buckets)


def value_stats(pairs: list[tuple[int, Decimal]]) -> dict:
    """给界面用的总览数字。"""
    if not pairs:
        return {"count": 0, "min": None, "median": None, "max": None}
    prices = sorted(price for _value, price in pairs)
    return {
        "count": len(prices),
        "min": str(prices[0]),
        "median": str(Decimal(str(statistics.median(prices)))),
        "max": str(prices[-1]),
    }


# --------------------------------------------------------------------------- 编排

BLIND_WORDS = ("未鉴定", "未辨识", "未辩识", "概率出", "随机发", "打包",
               "件套", "任选", "拍1发", "拍5发")


def is_blind(title: str) -> bool:
    """盲盒 / 打包 / 任选帖 —— 没有确定的属性，不能拿来比价。"""
    return any(word in title for word in BLIND_WORDS)


@dataclass
class QueryOutcome:
    """一次查价的完整结果。"""

    equipment: dict
    listings: list[dict] = field(default_factory=list)
    unrecognised: list[dict] = field(default_factory=list)
    filtered_out: int = 0
    pool_size: int = 0
    blind_skipped: int = 0
    ladder_axis: str = ""
    ladder: list[dict] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    errors: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "equipment": self.equipment,
            "listings": self.listings,
            "unrecognised": self.unrecognised,
            "filtered_out": self.filtered_out,
            "pool_size": self.pool_size,
            "blind_skipped": self.blind_skipped,
            "ladder_axis": self.ladder_axis,
            "ladder": self.ladder,
            "stats": self.stats,
            "errors": self.errors,
        }


def summarise(config: EquipmentConfig) -> dict:
    """把解析配置整理成界面能渲染的结构。"""
    return {
        "slug": config.slug,
        "name": config.name,
        "slot": config.slot,
        "search": list(config.search),
        "affixes": [
            {"key": info.key, "name": info.name,
             "minimum": info.minimum, "maximum": info.maximum,
             "writings": list(info.writings), "counted": info.counted}
            for info in config.infos
        ],
        "groups": [
            {"options": [{"name": name, "minimum": lo, "maximum": hi}
                         for name, lo, hi in group.options]}
            for group in config.groups
        ],
    }


def matches_range(parsed: ParsedListing, wanted: dict[str, tuple[int | None, int | None]]) -> bool:
    """解析结果是否落在用户要的区间里。

    `wanted` 是 {词条名: (下限, 上限)}，None 表示不限。
    没解析出的词条**不算通过** —— 用户定了区间就是要筛，猜出来的不算数。
    """
    for name, (low, high) in wanted.items():
        if name not in parsed.values:
            return False
        value = parsed.values[name]
        if low is not None and value < low:
            return False
        if high is not None and value > high:
            return False
    return True


def build_outcome(config: EquipmentConfig, raw_listings: list[dict],
                  wanted: dict[str, tuple[int | None, int | None]] | None = None,
                  ladder_axis: str = "") -> QueryOutcome:
    """把抓来的原始挂单跑成完整结果。

    `raw_listings` 每项至少要有 title / price / url / shop_number。
    """
    wanted = wanted or {}
    outcome = QueryOutcome(equipment=summarise(config))
    outcome.pool_size = len(raw_listings)

    per_value: dict[str, list[tuple[int, Decimal]]] = {}

    for raw in raw_listings:
        title = raw.get("title") or ""
        if is_blind(title):
            outcome.blind_skipped += 1
            continue

        parsed = parse_listing(title, raw.get("price") or 0,
                               raw.get("url") or "",
                               raw.get("shop_number") or "", config)
        if parsed.unrecognised:
            outcome.unrecognised.append({
                "title": parsed.title,
                "price": str(parsed.price),
                "url": parsed.url,
                "reason": "没有解析出任何词条",
            })
            continue

        for name, value in parsed.values.items():
            per_value.setdefault(name, []).append((value, parsed.price))

        if wanted and not matches_range(parsed, wanted):
            outcome.filtered_out += 1
            continue

        outcome.listings.append({
            "title": parsed.title,
            "price": str(parsed.price),
            "url": parsed.url,
            "shop_number": parsed.shop_number,
            "values": parsed.values,
            "mutex": parsed.mutex,
            "missing": parsed.missing,
            "conflicts": {name: list(vals)
                          for name, vals in parsed.conflicts.items()},
        })

    # 阶梯轴：默认选**区分度最高**的那个词条。
    #
    # 早先是「取第一个词条」，结果是狮鹫之眼默认按「减电抗」分档（18/19/20），
    # 而真正决定价格的是「电伤」；死亡之网默认按「毒骨技能」（只有 1-2 两档）。
    # 区分度用「不同取值的个数」衡量 —— 档位越多，价格梯度越有信息量。
    counted = [info for info in config.infos if info.counted]
    axis = ladder_axis
    if not axis or axis not in per_value:
        best = None
        for info in counted:
            pairs = per_value.get(info.name, [])
            if not pairs:
                continue
            score = (len({value for value, _ in pairs}), len(pairs))
            if best is None or score > best[0]:
                best = (score, info.name)
        if best is not None:
            axis = best[1]
        elif counted:
            axis = counted[0].name
        else:
            axis = ""
    outcome.ladder_axis = axis
    outcome.ladder = [bucket.as_dict()
                      for bucket in build_ladder(per_value.get(axis, []))]
    outcome.stats = value_stats(per_value.get(axis, []))
    outcome.listings.sort(key=lambda row: Decimal(row["price"]))
    return outcome
