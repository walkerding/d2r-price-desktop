# -*- coding: utf-8 -*-
"""渠道无关的数据模型。

层级约定：本模块被所有层依赖，自己不许 import 任何本项目模块，也不许 import
网络相关的东西（urllib / socket / http）。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class Listing:
    """一条挂单。渠道无关：解析层负责把各个平台的 HTML 映射成它。"""

    channel: str
    shop_number: str
    title: str
    price_cny: Decimal
    quantity: int | None          # 通货："202个=2.00元" → 202；装备 → None
    unit_price_cny: Decimal | None  # 元/个；两条推算路径都失败时为 None
    variant: str                  # 平台「商品类型」列的值（品种 / 部位）
    realm: str                    # 平台「游戏区服」列的值
    stock: int | None
    ratio_text: str | None
    ship_eta: str | None
    url: str
    fetched_at: datetime | None


@dataclass
class Realm:
    """游戏区服：赛季 × 版本 × 模式 的三维精确组合。

    **没有「全部」这一档。** 站点的「区级·全部服」（fuId=0）会把专家服和
    另一个版本的数据混进来 —— 专家区和普通区的物价差得很远，混在一起
    算出来的中位价对用户是误导，不是帮助。

    用户的三个二选一：
        赛季：新赛季 / 非赛季
        版本：术士君临 / 毁灭之王
        模式：普通 / 专家
    """

    season: str                   # 新赛季 | 非赛季
    version: str                  # 术士君临 | 毁灭之王
    mode: str                     # 普通 | 专家
    qu_id: str                    # URL 第 2 槽（区）
    fu_id: str                    # URL 第 3 槽（服）

    def label(self) -> str:
        return "%s·%s·%s" % (self.season, self.version, self.mode)


@dataclass
class Query:
    """一次查价意图。注意：里面没有任何账号/登录态概念。

    373 的「区」「服」是 URL 里的两个不同槽位，缺一不可：
        区 Id = quId（第 2 槽，如 jrvkvk 新赛季 / hbq9n0 非赛季）
        服 Id = fuId（第 3 槽，如 vhd0gs 新赛季·术士君临·普通）

    `realm` 必须是一个具体的 `Realm` —— 默认值就是「新赛季·术士君临·普通」，
    **没有「全部服」的表示法**。想换区服就换一个 `Realm` 实例。
    """

    kind: str                     # "category" | "keyword"
    type_id: str
    sub_type_id: str | None = None
    attach_property: str | None = None
    realm: Realm | None = None    # None 时用默认组合，见 urls.default_realm()
    keyword: str | None = None
    order: str = "price"          # price | newest | ship_fastest | composite | ratio
    page: int = 1


@dataclass
class QueryResult:
    listings: list[Listing]
    page: int
    has_more: bool                # 定义：页面给的**商品块数** == 每页固定条数（不是解析成功的条数）
    request_url: str              # 实际请求的 URL，界面上要显示出来
    elapsed_ms: int
    from_cache: bool
    warning: str | None = None    # 见 domain 的 WARNING_* 常量
    total_count: int = 0          # 站点显示的“为您找到 N 条记录”


@dataclass(frozen=True)
class SubType:
    """商品子类型：符文 → 1号…33号；装备 → 部位。"""

    id: str
    name: str


@dataclass(frozen=True)
class Category:
    type_id: str
    name: str
    group: str                    # "currency" | "equipment" | "service" | "other"
    sub_types: tuple[SubType, ...] = ()


@dataclass(frozen=True)
class RealmOption:
    """一个「区 + 服」组合，并带三个正交维度的标签。

    站点用名字把三个维度揉在了一起（`新赛季专家(术士君临)`），界面上必须拆成三个下拉，
    否则很容易勾错：区（赛季/非赛）× 模式（普通/专家）× 版本（术士君临/毁灭之王）。
    """

    qu_id: str                    # 「游戏区」Id（quId），如 jrvkvk / hbq9n0
    fu_id: str                    # 「游戏服」Id（fuId）
    name: str                     # 展示名：新赛季 · 普通 · 术士君临
    is_default: bool = False
    season: str = ""              # 区：新赛季 / 非赛季
    mode: str = ""                # 模式：普通 / 专家
    version: str = ""             # 版本：术士君临（有 DLC） / 毁灭之王（无 DLC）


@dataclass(frozen=True)
class PageState:
    """解析出来的「这一页是什么状态」，用于区分「真的没货」和「解析失效」。"""

    has_item_blocks: bool
    listing_count: int
    is_empty_text: bool
    looks_like_captcha: bool
    total_text: str | None = None


@dataclass(frozen=True)
class CardChip:
    """一张卡片上的一个按钮 = 一次查询意图（类目查询或关键词查询）。"""

    label: str
    kind: str                     # "category" | "keyword"
    type_id: str
    sub_type_id: str | None = None
    keyword: str | None = None


@dataclass(frozen=True)
class Card:
    """通货面板上的一张卡片。

    一张卡可以横跨多个类目（例如「世界之石碎片」+「一套世界之石碎片」长在同一张卡上），
    也可以把某个类目拆成关键词 chip（精华的 A1/A2、A3、A4、A5 就是这么来的）。
    """

    name: str
    chips: tuple[CardChip, ...]


@dataclass(frozen=True)
class EquipmentType:
    """装备面板「类型」下拉里的一项。"""

    type_id: str
    name: str                     # 界面用名，如 白色底材 / 咒符（护身符）
    quality: str                  # white/unique/set/runeword；咒符·珠宝为空
    phase: int                    # 1 = 一期可用；2 = 二期（界面上 disabled）
    sub_types: tuple[SubType, ...] = ()


@dataclass(frozen=True)
class AffixWriting:
    """一个词缀概念在 373 上的一种真实写法。

    `pattern` 里用 `{v}` 占数值；纯字面量写法（例如「战吼技能板」）不写数值，
    改用 `implied_value` 表达它隐含的数值。
    `evidence` 是这条写法在真实标题里的出处 —— **没有出处的写法不许进库**，
    因为 spike 已证明：靠常识或规则归并写法会编造（把「吸血」并进「生命」）。
    """

    pattern: str
    evidence: tuple[dict, ...]
    implied_value: int | None = None


@dataclass(frozen=True)
class AffixConcept:
    """一个词缀概念（例如「生命值」「陷阱系技能」）。

    技能树**按树分概念**：每个树一个 concept，而不是「一个大概念 + 一堆写法」。
    它们在 373 上是不同的检索词、在游戏里也是不同的词缀。
    """

    id: str
    name: str
    aliases: tuple[str, ...]
    applies_to: tuple[str, ...]          # 适用分类（子类型名），如 "GC超大符咒"
    unit: str                            # "" 或 "%"
    range: tuple[int, int] | None
    writings: tuple[AffixWriting, ...]
    name_en: str = ""                    # 标准层的英文名（组合框用它做首字母定位）
    # 部位维度：同一个属性在不同部位区间不同（`hp` 在 GC 是 5~50，在衣服上是另一套）。
    # 每项是 (分类名, 最小值, 最大值)；`range` 保留作兜底（没有部位维度时用）。
    ranges: tuple[tuple[str, int, int], ...] = ()


@dataclass(frozen=True)
class AffixValue:
    """从一条真实标题里**定向**抽出来的一个词缀数值。"""

    concept_id: str
    value: int
    matched_text: str


@dataclass(frozen=True)
class LadderBucket:
    """价格阶梯的一档：某个词缀数值对应的价格分布。

    `small_sample` 为真表示这一档样本太少（默认 < 5 条），界面要提示「仅供参考」。
    """

    value: int
    count: int
    min_price: Decimal
    median_price: Decimal
    small_sample: bool


@dataclass(frozen=True)
class HarvestResult:
    """多页抓出来的候选池。

    单页失败**不许整体失败**：成功的页照常合并，失败的记进 `errors` 由界面提示。
    `truncated` 为真表示是因为到达页上限才停的 —— 池子可能还有更多，界面要提示「可抓更多」。
    """

    listings: tuple[Listing, ...]
    pages_fetched: int
    truncated: bool
    errors: tuple[ChannelError, ...]
    request_url: str = ""          # 第一页的 URL；由渠道层填（只有它知道 URL 形状）


@dataclass(frozen=True)
class SearchSpec:
    """一次要执行的搜索：某个词缀、某个数值、某个写法展开出来的关键词。"""

    concept_id: str
    value: int
    keyword: str
    pages: int = 1


@dataclass(frozen=True)
class SearchReport:
    """一次关键词搜索的结果（逐关键词报告，用于界面上展示「本次用了什么、各命中多少」）。"""

    spec: SearchSpec
    total: int
    pages: int
    listings: tuple[Listing, ...]
    url: str = ""                  # 该关键词第一页的 URL（只有渠道层知道 URL 形状）


@dataclass(frozen=True)
class ValueSearchResult:
    """值枚举检索的合并结果：所有关键词的并集（按商品号去重）+ 逐关键词报告。

    单次搜索失败**不许整体失败**：成功的照常合并，失败的记进 `errors`。
    """

    listings: tuple[Listing, ...]
    reports: tuple[SearchReport, ...]
    errors: tuple[ChannelError, ...]


@dataclass(frozen=True)
class CatalogBundle:
    """目录出口：/api/catalog 的载荷。"""

    channel: str
    categories: tuple[Category, ...]
    realms: tuple[RealmOption, ...]
    # 站点上新出现、但还没归入三维的服：**报出来但绝不塞进下拉**
    # （塞进去会变成没有轴标签的无意义选项；不报又会静默忽略新服）
    unclassified_realms: tuple[RealmOption, ...] = ()


class ChannelError(Exception):
    """渠道层对外的统一错误，带足够信息让界面把「真打的 URL」显示出来。"""

    def __init__(self, code: str, message: str, request_url: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.request_url = request_url

    def __str__(self) -> str:
        if self.request_url:
            return "%s: %s (%s)" % (self.code, self.message, self.request_url)
        return "%s: %s" % (self.code, self.message)
