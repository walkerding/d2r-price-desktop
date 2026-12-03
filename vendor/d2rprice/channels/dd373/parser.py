# -*- coding: utf-8 -*-
"""解析层：HTML 字符串 → 结构体。

**纯函数，不许 import urllib / os / d2rprice.fetch，也不做任何 I/O。**
因此可以用真实 HTML fixture 做单元测试；373 一改版，测试立刻红。

任何字段取不到都置 None，绝不抛异常 —— 页面上少一个字段不该让整次查价炸掉。
"""
from __future__ import annotations

import html as html_module
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from d2rprice import domain
from d2rprice.channels.dd373.urls import build_detail_url
from d2rprice.models import Category, Listing, PageState, RealmOption, SubType

# 列表页每条挂单的分块标记
ITEM_BLOCK = '<div class="goods-list-item">'

# 「真的没货」的标记。**千万不要用「暂无」** —— 实测它在有货和没货的页面上都出现
# （来自「暂无历史筛选记录」），用它会把每一页都判成没货。
EMPTY_MARKERS = (
    '<div class="no-goods">',
    "这里太冷清了，什么都没有！",
)

# 风控 / 验证码标记。故意用具体串，避免把正常页面误判成被限流。
CAPTCHA_MARKERS = (
    'nc_1_wrapper',
    "请完成安全验证",
    "滑动验证",
    "请输入验证码",
    "geetest",
    "您访问页面频次过快",
)

# 「为您找到 N 条记录」，中间可能夹标签
_RE_TOTAL = re.compile(r"为您找到(?:\s|<[^>]+>)*?(\d+)(?:\s|<[^>]+>)*?条记录")

# ---- 筛选抽屉（级联字典的来源）----
_FILTER_BLOCK = '<div class="goods-select-item">'
_RE_FILTER_TITLE = re.compile(r"goods-select-title[^>]*>(.*?)</div>", re.S)
_RE_FILTER_ANCHOR = re.compile(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.S)
_RE_FILTER_ID_ANCHOR = re.compile(r'<a[^>]*id="([^"]+)"[^>]*>(.*?)</a>', re.S)
_RE_FILTER_GROUP_ID = re.compile(
    r'<div[^>]*class="goods-select-value[^"]*"[^>]*id="([^"]+)"',
    re.S,
)
# 到了商品列表区就收手，免得把商品链接当成筛选项
_FILTER_STOP_MARKERS = ('<div class="sell-goods-nav"', '<div class="good-list-box"')

_RE_SHOP_NUMBER = re.compile(r"\b([A-Z]{1,4}\d{6,}-\d+)\b")
# 商品号的**权威来源**是详情链接。实测前缀不止一种（DB=普通，JS=寄售），
# 把前缀或位数写死会让整类目静默解析不出来，所以先看链接、再用宽松正则兜底。
_RE_DETAIL_HREF = re.compile(r'href="/detail-([^"]{3,64})\.html"')
_RE_TITLE = re.compile(r'class="goods-list-title[^"]*"[^>]*>(.*?)</a>', re.S)
_RE_GOODS_PRICE = re.compile(r"￥\s*([\d.]+)")
_RE_STOCK = re.compile(r'font12 colorff5 bold">\s*(\d+)\s*</span>')
_RE_VARIANT = re.compile(r"商品类型：</span>\s*<span[^>]*>(.*?)</span>", re.S)
_RE_REALM = re.compile(r"游戏区服：</span>\s*<span[^>]*>(.*?)</span>", re.S)
_RE_RATIO = re.compile(r'class="font12 colorFF5">\s*([^<]+?)\s*</p>')
_RE_SHIP = re.compile(r"平均<span[^>]*>(.*?)</span>发货", re.S)
_RE_TAGS = re.compile(r"<[^>]+>")


def _clean(fragment: str | None) -> str | None:
    """去掉标签、还原实体、压掉多余空白。"""
    if fragment is None:
        return None
    text = _RE_TAGS.sub(" ", fragment)
    text = html_module.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def _pick(pattern: re.Pattern[str], text: str) -> str | None:
    match = pattern.search(text)
    if not match:
        return None
    return _clean(match.group(1))


def _parse_price(block: str) -> Decimal | None:
    index = block.find("goods-price")
    if index < 0:
        return None
    match = _RE_GOODS_PRICE.search(block[index:])
    if not match:
        return None
    try:
        return Decimal(match.group(1))
    except InvalidOperation:
        return None


def _parse_block(block: str, channel: str) -> Listing | None:
    """单个分块 → Listing。

    商品号、价格、标题**三者缺一不可**，缺了就当这条不可用（返回 None）：
    没有标题的挂单没法比价，如果放它过去，界面会显示一堆空行却不报警 —— 那才是最难查的故障。
    """
    shop_match = _RE_DETAIL_HREF.search(block) or _RE_SHOP_NUMBER.search(block)
    price = _parse_price(block)
    title = _pick(_RE_TITLE, block)
    if not shop_match or price is None or not title:
        return None

    shop_number = shop_match.group(1)
    ratio_text = _pick(_RE_RATIO, block)
    quantity = domain.parse_quantity(title)
    stock_text = _pick(_RE_STOCK, block)

    return Listing(
        channel=channel,
        shop_number=shop_number,
        title=title,
        price_cny=price,
        quantity=quantity,
        unit_price_cny=domain.compute_unit_price(price, quantity, ratio_text),
        variant=_pick(_RE_VARIANT, block) or "",
        realm=_pick(_RE_REALM, block) or "",
        stock=int(stock_text) if stock_text and stock_text.isdigit() else None,
        ratio_text=ratio_text,
        ship_eta=_pick(_RE_SHIP, block),
        url=build_detail_url(shop_number),
        fetched_at=datetime.now(),
    )


def parse_listings(html: str, channel: str = "dd373") -> list[Listing]:
    """把列表页 HTML 解析成挂单列表。

    分块全靠 `ITEM_BLOCK`；单块解析失败只跳过那一块，不影响整页。
    """
    if not html:
        return []
    items: list[Listing] = []
    try:
        blocks = html.split(ITEM_BLOCK)[1:]
    except Exception:            # pragma: no cover - split 不会抛，留个兜底
        return items
    for block in blocks:
        try:
            listing = _parse_block(block, channel)
        except Exception:
            listing = None
        if listing is not None:
            items.append(listing)
    return items


def parse_total_count(html: str) -> int:
    """页面上「为您找到 N 条记录」的 N（解析不出就是 0）。

    逐关键词报告要显示「站内总共多少条」，而组合检索拿不到这个数，所以单独抽出来。
    """
    text = (parse_page_state(html).total_text or "").replace(",", "")
    match = re.match(r"\d+", text)
    return int(match.group(0)) if match else 0


def parse_titles(html: str) -> list[str]:
    """把列表页里所有商品标题抽出来（`tools/harvest_names.py` 用它挖装备名候选）。"""
    if not html:
        return []
    titles = []
    for match in _RE_TITLE.finditer(html):
        title = _clean(match.group(1))
        if title:
            titles.append(title)
    return titles


def parse_page_state(html: str) -> PageState:
    """判断这一页到底是什么状态。

    这是区分「真的没货」和「解析失效（373 改版）」的唯一依据：
    - 没有商品块 + 命中空结果文案  → 真的没货
    - 有商品块 + 却解析出 0 条      → 解析失效（由 domain.decide_warning 判定）
    """
    if not html:
        return PageState(has_item_blocks=False, listing_count=0, is_empty_text=False,
                         looks_like_captcha=False, total_text=None)

    total_match = _RE_TOTAL.search(html)
    return PageState(
        has_item_blocks=ITEM_BLOCK in html,
        listing_count=html.count(ITEM_BLOCK),
        is_empty_text=any(marker in html for marker in EMPTY_MARKERS),
        looks_like_captcha=any(marker in html for marker in CAPTCHA_MARKERS),
        total_text=("%s 条记录" % total_match.group(1)) if total_match else None,
    )


# ---------------------------------------------------------------- 筛选抽屉解析

def _filter_blocks(html: str) -> list[str]:
    """把筛选抽屉切成一块一块（每块一个「xx：」层）。"""
    if not html:
        return []
    parts = html.split(_FILTER_BLOCK)[1:]
    blocks = []
    for part in parts:
        cut = len(part)
        for marker in _FILTER_STOP_MARKERS:
            index = part.find(marker)
            if 0 <= index < cut:
                cut = index
        blocks.append(part[:cut])
    return blocks


def _block_title(block: str) -> str | None:
    match = _RE_FILTER_TITLE.search(block)
    return _clean(match.group(1)) if match else None


def _block_options(block: str) -> list[tuple[str, str]]:
    options = []
    for match in _RE_FILTER_ANCHOR.finditer(block):
        label = _clean(match.group(2))
        if label:
            options.append((label, match.group(1)))
    return options


def parse_attached_filter_options(
    html: str,
    title: str,
) -> tuple[dict[str, str], str]:
    """Parse a server-side filter group such as ``职业：``.

    Returns ``({label: "group_id$option_id"}, group_id)``. DD373 stores these
    two IDs together in the path's attachProperty slot.
    """
    for block in _filter_blocks(html):
        if _block_title(block) != title:
            continue
        group_match = _RE_FILTER_GROUP_ID.search(block)
        if group_match is None:
            return {}, ""
        group_id = group_match.group(1)
        options = {}
        for match in _RE_FILTER_ID_ANCHOR.finditer(block):
            option_id = match.group(1)
            label = _clean(match.group(2))
            if option_id and label:
                options[label] = f"{group_id}${option_id}"
        return options, group_id
    return {}, ""


def parse_filter_href(href: str) -> dict[str, str | None]:
    """从筛选链接里反解出 Id。

    373 的链接有两种形式，**按前段索引取**所以两种都稳：
        简写  /s-<game>-c-<typeId>[-<quId>[-<fuId>]].html
        完整  /s-<game>-<quId>-<fuId>-0-0-0-<typeId>-<subTypeId>-…-1-20-3-1.html
    完整形式还有一种多一位的变体（多出来的是「属性多选列表」，插在 column 之后），
    因为 Id 都在它前面，所以不受影响。

    返回 `{"type_id", "sub_type_id", "qu_id", "fu_id"}`；取不到的为 None，
    `fu_id` 缺省为 `"0"`（该区全部）。
    """
    result: dict[str, str | None] = {
        "type_id": None, "sub_type_id": None, "qu_id": None, "fu_id": "0",
    }
    if not href:
        return result

    path = href.split("?", 1)[0].split("#", 1)[0]
    filename = path.rsplit("/", 1)[-1]
    if filename.endswith(".html"):
        filename = filename[:-5]

    parts = filename.split("-")
    if len(parts) < 2:            # 连 /s-<gameId> 都不完整
        return result
    rest = parts[2:]

    def keep(value: str | None) -> str | None:
        return value if value and value != "0" else None

    if rest and rest[0] == "c":
        rest = rest[1:]
        result["type_id"] = keep(rest[0] if rest else None)
        result["qu_id"] = keep(rest[1] if len(rest) > 1 else None)
        fu = keep(rest[2] if len(rest) > 2 else None)
        result["fu_id"] = fu or "0"
    else:
        result["qu_id"] = keep(rest[0] if rest else None)
        result["fu_id"] = keep(rest[1] if len(rest) > 1 else None) or "0"
        result["type_id"] = keep(rest[5] if len(rest) > 5 else None)
        result["sub_type_id"] = keep(rest[6] if len(rest) > 6 else None)
    return result


def parse_categories(html: str) -> list[Category]:
    """「商品类型：」层 → 25 个类目。`group` 由 catalog 层按表指派，这里一律先给 other。"""
    for block in _filter_blocks(html):
        if _block_title(block) != "商品类型：":
            continue
        categories = []
        for label, href in _block_options(block):
            type_id = parse_filter_href(href)["type_id"]
            if type_id:
                categories.append(Category(type_id=type_id, name=label, group="other"))
        return categories
    return []


def parse_sub_types(html: str) -> list[SubType]:
    """「商品子类型：」层 → 部位 / 符文编号等。落地页没有这一层，返回空列表。"""
    for block in _filter_blocks(html):
        if _block_title(block) != "商品子类型：":
            continue
        sub_types = []
        for label, href in _block_options(block):
            sub_id = parse_filter_href(href)["sub_type_id"]
            if sub_id:
                sub_types.append(SubType(id=sub_id, name=label))
        return sub_types
    return []


def parse_realms(html: str) -> list[RealmOption]:
    """「游戏服：」层 → 区+服组合。

    注意：**不要用「游戏区：」那一层** —— 实测它有一半链接是坏的
    （`新赛季` 指向 `/s-rj8jp0-c-h0gmsc-1.html`，取出来是个 `1`）。
    落地页的服列表是 JS 动态拉的（只有「全部」一项且取不出区 Id），因此返回空列表 ——
    完整区服表由 `urls.REALM_SEEDS` 兜底、类目页负责补充。
    """
    for block in _filter_blocks(html):
        if _block_title(block) != "游戏服：":
            continue
        realms = []
        for label, href in _block_options(block):
            parsed = parse_filter_href(href)
            qu_id = parsed["qu_id"]
            if qu_id:
                realms.append(RealmOption(qu_id=qu_id, fu_id=parsed["fu_id"] or "0",
                                          name=label, is_default=False))
        return realms
    return []
