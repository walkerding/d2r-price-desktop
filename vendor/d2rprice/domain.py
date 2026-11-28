# -*- coding: utf-8 -*-
"""领域层：把原始挂单算成可比的东西（单价归一）。

本模块是纯计算，不许 import 网络 / 解析 / 渠道层。所有金额用 Decimal。
"""
from __future__ import annotations

import functools
import re
import statistics

from d2rprice.models import AffixValue, ChannelError, LadderBucket, SearchSpec
from decimal import Decimal

# 373 每页固定条数；QueryResult.has_more 的定义依赖它
PAGE_SIZE = 20

_EXPLICIT_QUANTITY = re.compile(r"(\d+)\s*个\s*[=＝]")     # 「202个=2.00元」唯一无歧义
_WAN_QUANTITY = re.compile(r"(\d+)\s*万\s*[金个]")
_PIECE_QUANTITY = re.compile(r"(\d+)\s*个")
# 「库存200个」说的是库存，不是这一单卖多少个 —— 差 20 倍，宁可不报
_STOCK_LIKE = re.compile(r"(?:库存|剩余|现存|还剩|共计|总量|现货)\s*\d+\s*个")
_RATIO = re.compile(r"1\s*元\s*=\s*([\d.]+)\s*(万)?")


def parse_quantity(title: str) -> int | None:
    """从标题里抽「这一单卖多少个」。

    优先级（顺序即语义）：
      1. `202个=2.00元` —— 唯一无歧义的写法，见到就信它
      2. `3600万金=2.40元` / `100万个` —— 「万」要 ×10000
      3. 先剔掉「库存 N 个」这类片段，再取剩下的 `N个`
      4. 都没有 → None

    抽不到就返回 None —— **绝不用 1 兜底**：把「不确定」当成「1 个」会让单价假得离谱。
    """
    if not title:
        return None
    match = _EXPLICIT_QUANTITY.search(title)
    if match:
        return int(match.group(1))
    match = _WAN_QUANTITY.search(title)
    if match:
        return int(match.group(1)) * 10000
    match = _PIECE_QUANTITY.search(_STOCK_LIKE.sub(" ", title))
    if match:
        return int(match.group(1))
    return None


def parse_ratio_count(ratio_text: str | None) -> Decimal | None:
    """解析「1元=K个」里的 K；带「万」要换算。抽不到返回 None。"""
    if not ratio_text:
        return None
    match = _RATIO.search(ratio_text)
    if not match:
        return None
    value = Decimal(match.group(1))
    if match.group(2):
        value *= Decimal(10000)
    return value


def compute_unit_price(price_cny: Decimal, quantity: int | None,
                       ratio_text: str | None) -> Decimal | None:
    """算「元/个」。标题里的数量优先，退化到比例；两条都不行就 None。

    单价是通货比价的地基：`202个=2.00元` 与 `8个=2.00元` 总价一样，单价差 25 倍。

    ⚠️ 比例字段是「1元=K个」，K 是**每元的个数**，所以单价 = `1/K`，**与这一单总价无关**。
    反证：`3600万金=2.40元` 配 `1元=1500万金`，2.40 × 1500万 = 3600万 ✓ —— 所以 K 是「每元的个数」。
    （曾经这里写成 `price_cny / ratio`，而旧测试恰用 price=1.00 使得两种公式同值，于是测不出来。）
    """
    if quantity:
        return price_cny / Decimal(quantity)
    ratio = parse_ratio_count(ratio_text)
    if ratio and ratio > 0:
        return Decimal(1) / ratio
    return None


# --------------------------------------------------------------- warning 判定

# 四种「没结果」的码。界面文案（中文）由 app.js 负责映射，这里只出码。
WARNING_REALLY_EMPTY = "really_empty"      # 真的没人在卖
WARNING_RELAXED = "relaxed"                # 关键词太严，已自动放宽后有结果
WARNING_RATE_LIMITED = "rate_limited"      # 被限流 / 要验证码
WARNING_PARSE_BROKEN = "parse_broken"      # 页面看着有货但解析不出来（改版）

SORT_KEYS = ("price", "unit_price", "stock")
_FIELD_BY_KEY = {"price": "price_cny", "unit_price": "unit_price_cny", "stock": "stock"}


def sort_listings(items: list, key: str = "unit_price") -> list:
    """按价格 / 单价 / 库存排序；取不到值的排到最后。返回新列表，不改入参。"""
    field = _FIELD_BY_KEY.get(key, "unit_price_cny")

    def sort_key(item):
        value = getattr(item, field, None)
        return (value is None, value if value is not None else 0)

    return sorted(items, key=sort_key)


def relax_keyword(keyword: str) -> str | None:
    """关键词太严时放宽：用空格/`+` 切词，丢掉最后一段。只剩一段就没得放宽，返回 None。"""
    tokens = [token for token in re.split(r"[\s+]+", (keyword or "").strip()) if token]
    if len(tokens) <= 1:
        return None
    return " ".join(tokens[:-1])


def _total_is_zero(total_text: str | None) -> bool:
    if not total_text:
        return False
    match = re.search(r"(\d+)", total_text)
    return bool(match) and int(match.group(1)) == 0


_AFFIX_PLACEHOLDER = "{v}"


@functools.lru_cache(maxsize=None)
def writing_regex(pattern: str) -> re.Pattern:
    """把一个写法编译成正则。

    规则（都由真实标题逼出来的）：

    * `{v}` → 命名组 `(?P<v>\\d+)`；
    * 其余部分**整体转义** —— 写法里带 `+`、`（`、`）` 这类正则元字符
      （例如 `+{v}恶魔技能`），不转义就会被当成量词；
    * **开头的 `+` 可选** —— 同一词缀在标题里有写 `+1恶魔技能`、也有写 `1恶魔技能` 的，
      把它固定成必选会让一半挂单抽不出数值。
    """
    if pattern.count(_AFFIX_PLACEHOLDER) > 1:
        raise ValueError("写法只支持一个 {v}：%s" % pattern)

    literal = pattern
    optional_plus = literal.startswith("+")
    if optional_plus:
        literal = literal[1:]

    if _AFFIX_PLACEHOLDER in literal:
        head, tail = literal.split(_AFFIX_PLACEHOLDER)
        # 数值与相邻文字之间允许空格：真实标题里既有 `48生命` 也有 `16 生命`
        expression = re.escape(head) + r"\s*(?P<v>\d+)\s*" + re.escape(tail)
    else:
        expression = re.escape(literal)
    if optional_plus:
        expression = r"\+?" + expression
    return re.compile(expression)


def extract_affix_values(title: str,
                         concepts: tuple[AffixConcept, ...]) -> dict[str, AffixValue]:
    """在标题里**定向**抽出词缀数值：只找给定的概念，不做无差别解析。

    这是本设计成立的关键 —— 先锁词条就把问题从「拆解自由文本」降成
    「在标题里找已知的那几条写法」。每个概念只取**第一个**匹配
    （`生命29 生命恢复速度+8` 要取 29 而不是 8）。
    """
    found: dict[str, AffixValue] = {}
    for concept in concepts:
        for writing in concept.writings:
            match = writing_regex(writing.pattern).search(title)
            if match is None:
                continue
            value = (writing.implied_value if writing.implied_value is not None
                     else int(match.group("v")))
            found[concept.id] = AffixValue(concept_id=concept.id, value=value,
                                           matched_text=match.group(0))
            break
    return found


MAX_PLAN_REQUESTS = 40


def enumerate_values(minimum: int, maximum: int) -> tuple[int, ...]:
    """区间 → 要枚举的数值列表（**两端都含**）。

    反向区间直接报错，不静默返回空表 —— 空表会被读成「没货」，这是本项目的头号禁忌。
    """
    if minimum > maximum:
        raise ValueError("区间反向：min=%r > max=%r" % (minimum, maximum))
    return tuple(range(minimum, maximum + 1))


def expand_keywords(concept, value: int) -> tuple[str, ...]:
    """把一个概念的全部写法代入数值，得到要搜的关键词（去重保序）。

    隐含值写法（如 `召唤技能板` = +1）没有 `{v}`，**不产关键词** —— 它靠本地解析认出来，
    不是靠检索认出来。
    """
    keywords: list[str] = []
    for writing in concept.writings:
        if _AFFIX_PLACEHOLDER not in writing.pattern:
            continue
        keyword = writing.pattern.replace(_AFFIX_PLACEHOLDER, str(value))
        if keyword not in keywords:
            keywords.append(keyword)
    return tuple(keywords)


def build_search_plan(selections, pages: int = 1) -> tuple[SearchSpec, ...]:
    """把「词缀 + 区间」变成搜索清单：**每个值 × 每种写法**一条。

    `selections` 每项是 `{"concept": AffixConcept, "minimum": int|None, "maximum": int|None}`。
    没填区间就用概念自带的合法范围（标准层给的）—— 这就是界面上区间默认值的来源。
    """
    specs: list[SearchSpec] = []
    for selection in selections:
        concept = selection["concept"]
        minimum = selection["minimum"]
        maximum = selection["maximum"]
        if minimum is None or maximum is None:
            bounds = concept.range or (None, None)
            minimum = minimum if minimum is not None else bounds[0]
            maximum = maximum if maximum is not None else bounds[1]
            if minimum is None or maximum is None:
                raise ValueError("概念 %s 的区间不完整，且它没有取值范围可补" % concept.id)
        for value in enumerate_values(minimum, maximum):
            for keyword in expand_keywords(concept, value):
                specs.append(SearchSpec(concept_id=concept.id, value=value,
                                        keyword=keyword, pages=pages))
    return tuple(specs)


def plan_cost(specs) -> int:
    """计划请求数 = Σ 每次搜索的页数；超过上限**在发请求之前**就拒绝。"""
    total = sum(spec.pages for spec in specs)
    if total > MAX_PLAN_REQUESTS:
        raise ChannelError(code="plan_too_large", message=(
            "计划 %d 次请求，超过上限 %d —— 把区间收窄，或先只查「我的值」"
            % (total, MAX_PLAN_REQUESTS)))
    return total


def _money(value) -> Decimal:
    """价格一律 Decimal（一期口径）；传进来 float / int 也统一过来。"""
    return value if isinstance(value, Decimal) else Decimal(str(value))


def in_range(value: int, minimum: int | None, maximum: int | None) -> bool:
    """区间判定：**单边区间按单边判**（只填下界就只过滤下界）。

    两边都是 None 表示不做区间过滤。
    """
    if minimum is not None and value < minimum:
        return False
    if maximum is not None and value > maximum:
        return False
    return True


def build_ladder(rows: list[tuple[int, Decimal]],
                 small_sample: int = 5) -> tuple[LadderBucket, ...]:
    """把 `(词缀数值, 价格)` 聚成价格阶梯：每档给条数 / 最低价 / 中位价，按数值升序。

    异常低价**不剔除** —— 剔除就是替用户藏信息；靠中位价钝化它。
    样本量不足的档位标 `small_sample`，由界面提示「样本少，仅供参考」。
    """
    buckets: dict[int, list[Decimal]] = {}
    for value, price in rows:
        buckets.setdefault(value, []).append(_money(price))

    ladder = []
    for value in sorted(buckets):
        prices = sorted(buckets[value])
        ladder.append(LadderBucket(
            value=value,
            count=len(prices),
            min_price=prices[0],
            median_price=statistics.median(prices),
            small_sample=len(prices) < small_sample,
        ))
    return tuple(ladder)


def is_recognised_empty(page_state) -> bool:
    """站点是否**明确**说了「没有结果」。

    未知页面（改版 / 没识别出来的新风控页）不算 —— 那种情况要走 parse_broken 报警，
    而不是当成「没货」安静收场，也不该再补一次请求。
    """
    return bool(page_state.is_empty_text) or _total_is_zero(page_state.total_text)


def decide_warning(*, kind: str, status: int, page_state, items: list,
                   relaxed: bool = False) -> str | None:
    """判断这次查询该给用户什么警告。

    判定顺序就是语义，别改：
      1. 状态码异常 / 命中风控标记 → 被限流
      2. 有结果且是放宽后拿到的 → 已放宽
      3. 有结果 → 没警告
      4. 有商品块却解析不出东西 → 解析失效（**不能报「没货」**）
      5. 命中空结果文案或总条数为 0 → 真的没货
      6. 其他都不认识 → 解析失效（**不能返回 None**，否则界面安静显示空表，
         用户分不清「没货」和「坏了」）
    """
    if status >= 400:
        return WARNING_RATE_LIMITED
    if page_state.looks_like_captcha:
        return WARNING_RATE_LIMITED
    if items and relaxed:
        return WARNING_RELAXED
    if items:
        return None
    if page_state.has_item_blocks:
        return WARNING_PARSE_BROKEN
    if is_recognised_empty(page_state):
        return WARNING_REALLY_EMPTY
    return WARNING_PARSE_BROKEN
