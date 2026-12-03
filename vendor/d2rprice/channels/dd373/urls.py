# -*- coding: utf-8 -*-
"""DD373 的 URL 组装与常量表。

**本文件是唯一允许出现渠道字面量（dd373 / rj8jp0 / TypeId / 服 Id）的地方。**

URL 模板（实测可用，14 段）：
    /s-{gameId}-{quId}-{fuId}-{zyId}-{operatorId}-{osId}-{typeId}-{subTypeId}
      -{dealType}-{column}-{attachProperty}-{page}-{pageSize}-{order}-{issearch}.html
      ?KeyWord=…

注意 quId（游戏区）与 fuId（游戏服）是**两个不同槽位**：
    /s-rj8jp0-jrvkvk-nfkh7v-0-0-0-h0gmsc-…  → 区=新赛季，服=S16赛季普通(术士君临)
    页面里偶尔出现的 15 段链接多出来的一位是「属性多选列表」，插在 column 之后，我们不用它。
"""
from __future__ import annotations

import urllib.parse

from d2rprice.domain import PAGE_SIZE
from d2rprice.models import ChannelError, Query, Realm

BASE = "https://www.dd373.com"
GAME_ID = "rj8jp0"

# 商品类型（TypeId）—— 25 项，与站点筛选抽屉一一对应
TYPE_IDS: dict[str, str] = {
    "游戏币": "1t7cqx",
    "游戏账号": "arsmt1",
    "符文": "xffs2m",
    "符文之语": "2r7qfe",
    "魔法装备&饰品": "w7rwe3",
    "橙色手工饰品": "txkbm9",
    "白色底材装备": "tk989m",
    "亮金装备&饰品": "rm8068",
    "暗金装备&饰品": "h0gmsc",
    "转化材料": "8rshah",
    "钥匙": "cxmtsc",
    "先祖雕像": "hxdw7t",
    "一套先祖雕像(A1.A2.A3.A4.A5)": "bv7fw0",
    "世界之石碎片": "eeeak3",
    "一套世界之石碎片": "6k47q2",
    "完美宝石": "ajcqm1",
    "套装": "acusrc",
    "咒符（护身符）": "9gg8qa",
    "珠宝": "hpehn7",
    "精华": "t9rg81",
    "其他": "9fww12",
    "打孔任务": "3dr2we",
    "商家代练": "upb4jk",
    "赦免之证": "kk4d7h",
    "带过任务": "ev8x8j",
}

# 排序：名 → URL 里的数字
ORDER_CODES: dict[str, str] = {
    "composite": "1",
    "newest": "2",
    "price": "3",
    "ratio": "5",
    "ship_fastest": "9",
}
DEFAULT_ORDER = "3"

# 区服三维：区（赛季/非赛）× 模式（普通/专家）× 版本（术士君临/毁灭之王）
#
# 实测依据（2026-10-10）：新赛季那 4 个具名服的在售总数之和 = 957，与该区「全部服」的 957
# **完全相等** → 这 4 个服构成该区的完整划分（非赛季 758 vs 757，差 1 是抓取瞬间的上下架）。
# 所以站点给的 10 个服里，8 个是这三个维度的完整 2×2×2，另 2 个是「区级·全部服」（fuId=0），
# 三维模型里没有它的位置，不进 UI。
REALM_COMBOS: tuple[dict[str, str], ...] = (
    {"season": "新赛季", "mode": "普通", "version": "术士君临",
     "qu_id": "jrvkvk", "fu_id": "nfkh7v"},
    {"season": "新赛季", "mode": "专家", "version": "术士君临",
     "qu_id": "jrvkvk", "fu_id": "stuxsu"},
    {"season": "新赛季", "mode": "普通", "version": "毁灭之王",
     "qu_id": "jrvkvk", "fu_id": "mxhwtr"},
    {"season": "新赛季", "mode": "专家", "version": "毁灭之王",
     "qu_id": "jrvkvk", "fu_id": "15uaw3"},
    {"season": "非赛季", "mode": "普通", "version": "术士君临",
     "qu_id": "hbq9n0", "fu_id": "f3cjxb"},
    {"season": "非赛季", "mode": "专家", "version": "术士君临",
     "qu_id": "hbq9n0", "fu_id": "xkbr7c"},
    {"season": "非赛季", "mode": "普通", "version": "毁灭之王",
     "qu_id": "hbq9n0", "fu_id": "tdm17b"},
    {"season": "非赛季", "mode": "专家", "version": "毁灭之王",
     "qu_id": "hbq9n0", "fu_id": "s1fhxm"},
)
DEFAULT_REALM_COMBO: dict[str, str] = {
    "season": "新赛季", "mode": "普通", "version": "术士君临",
}

# 三个维度的可选值（界面上就是三个二选一）
SEASONS = ("新赛季", "非赛季")
VERSIONS = ("术士君临", "毁灭之王")
MODES = ("普通", "专家")


def all_realms() -> tuple[Realm, ...]:
    """8 种精确组合。**不含「全部服」** —— 见 Realm 的说明。"""
    return tuple(
        Realm(season=combo["season"], version=combo["version"],
              mode=combo["mode"], qu_id=combo["qu_id"], fu_id=combo["fu_id"])
        for combo in REALM_COMBOS
    )


def default_realm() -> Realm:
    """默认区服：新赛季 · 术士君临 · 普通。

    这是绝大多数玩家的默认选择；专家区物价差得远，不能默认混进来。
    """
    combo = DEFAULT_REALM_COMBO
    for item in all_realms():
        if (item.season == combo["season"] and item.version == combo["version"]
                and item.mode == combo["mode"]):
            return item
    raise ChannelError(code="realm_missing",
                       message="默认区服组合在 REALM_COMBOS 里找不到")


def realm_for(season: str, version: str, mode: str) -> Realm:
    """按三个维度取具体区服。组合不存在就报错，不静默退回默认值。

    静默退回会让用户以为自己查的是专家区，实际看到的是普通区的价格 ——
    比直接报错危险得多。
    """
    for item in all_realms():
        if (item.season == season and item.version == version
                and item.mode == mode):
            return item
    raise ChannelError(
        code="realm_invalid",
        message="没有这个区服组合：%s·%s·%s" % (season, version, mode))

# 类目分组。注意：**界面不靠这个分组渲染**（通货面板用 CURRENCY_CARDS 布局表，
# 装备面板用 EQUIPMENT_TYPES），它只用来表达「这个类目性质上属于哪一类」。
_CURRENCY = ("xffs2m", "ajcqm1", "hxdw7t", "bv7fw0", "eeeak3", "6k47q2",
             "cxmtsc", "t9rg81", "kk4d7h")
# 咒符 / 珠宝带词条（GC/LC/SC、暗金/亮金/蓝色品质），性质偏装备
_EQUIPMENT = ("tk989m", "w7rwe3", "rm8068", "acusrc", "h0gmsc", "2r7qfe", "txkbm9",
              "9gg8qa", "hpehn7")
_SERVICE = ("3dr2we", "upb4jk", "ev8x8j")
# 转化材料（8rshah）：卖家侧旧口径，与「世界之石碎片」类目重复，全站仅 1 条在售
# → 不算通货，落进 other

CATEGORY_GROUPS: dict[str, str] = {}
for _type_id in TYPE_IDS.values():
    CATEGORY_GROUPS[_type_id] = "other"
for _type_id in _CURRENCY:
    CATEGORY_GROUPS[_type_id] = "currency"
for _type_id in _EQUIPMENT:
    CATEGORY_GROUPS[_type_id] = "equipment"
for _type_id in _SERVICE:
    CATEGORY_GROUPS[_type_id] = "service"

# ---------------------------------------------------------------- 界面布局（我们的口径）

# 通货卡片布局。**没出现在这里的通货类目不会显示**（转化材料就是这样被去掉的）。
# 字段说明：
#   type_ids        这张卡横跨哪些类目（>1 个就是合并，如碎片 + 一套碎片）
#   chip_labels     把某个类目本身那个「全部」chip 改名
#   sub_type_labels 把某个子类型 chip 改名
#   keyword_chips   把某个类目拆成关键词 chip（精分幕就是这么做的）
CURRENCY_CARDS: tuple[dict, ...] = (
    {"name": "符文", "type_ids": ("xffs2m",)},
    {"name": "完美宝石", "type_ids": ("ajcqm1",)},
    {"name": "先祖雕像", "type_ids": ("hxdw7t", "bv7fw0"),
     "chip_labels": {"bv7fw0": "一套(A1~A5)"}},
    {"name": "世界之石碎片", "type_ids": ("eeeak3", "6k47q2"),
     # 站点用的是方位名（西方/东方/南方/深层/北方），玩家按幕记（A1~A5）。
     # 对应按地理推并已与用户确认：西方=A1、东方=A2（鲁高因在东）、南方=A3（库拉斯特）、
     # 深层=A4（地狱熔炉）、北方=A5（亚瑞特山）。
     "sub_type_labels": {
         "b84763": "世界之石碎片(A1)", "3dutbn": "世界之石碎片(A2)",
         "0vngc3": "世界之石碎片(A3)", "rj85u5": "世界之石碎片(A4)",
         "2u083u": "世界之石碎片(A5)"},
     "chip_labels": {"6k47q2": "一套(A1~A5)"}},
    {"name": "钥匙", "type_ids": ("cxmtsc",)},
    {"name": "精华 / 赦免之证", "type_ids": ("t9rg81", "kk4d7h"),
     # 精华类目站点**没有**子类型筛选，但卖家标题里写了幕数。实测关键词可用：
     # A1→7 条、A2→2 条、A3→4 条、A4→6 条、A5→15 条（大小写不敏感；安姐/劳模/大菠萝→0）。
     # 已知漏：标题没写幕数的（39 条里约 5 条）只在「精华」整卡里能看到。
     # A1/A2 合一个 chip，因为第 1、2 幕的 boss 掉的是同一种精华。
     "keyword_chips": {"t9rg81": (("A1/A2", "A1"), ("A3", "A3"),
                                  ("A4", "A4"), ("A5", "A5"))},
     # 赦免之证 = 四种精华合成的成品，玩家俗称「洗点水」→ 与精华同一张卡
     "chip_labels": {"kk4d7h": "赦免之证（洗点水）"}},
)

# 装备侧「类型」下拉。一期 4 个品质 + 咒符/珠宝；蓝/黄/橙需要词缀字典，标二期（界面 disabled）。
EQUIPMENT_TYPES: tuple[dict, ...] = (
    {"type_id": "tk989m", "name": "白色底材", "quality": "white", "phase": 1},
    {"type_id": "h0gmsc", "name": "暗金", "quality": "unique", "phase": 1},
    {"type_id": "acusrc", "name": "套装", "quality": "set", "phase": 1},
    {"type_id": "2r7qfe", "name": "符文之语", "quality": "runeword", "phase": 1},
    {"type_id": "9gg8qa", "name": "咒符（护身符）", "quality": "", "phase": 1},
    {"type_id": "hpehn7", "name": "珠宝", "quality": "", "phase": 1},
    {"type_id": "w7rwe3", "name": "魔法装备（蓝）", "quality": "", "phase": 2},
    {"type_id": "rm8068", "name": "亮金装备（黄）", "quality": "", "phase": 2},
    {"type_id": "txkbm9", "name": "橙色手工（橙）", "quality": "", "phase": 2},
)


def build_detail_url(shop_number: str) -> str:
    """商品详情页。`shop_number` 形如 DB20261010102326-93371。"""
    return "%s/detail-%s.html" % (BASE, shop_number)


def build_list_url(query: Query) -> str:
    """把一次查价意图拼成列表页 URL。

    槽位顺序（14 段）：quId, fuId, zyId, operatorId, osId, typeId, subTypeId,
    dealType, column, attachProperty, page, pageSize, order, issearch
    """
    realm = query.realm or default_realm()
    common = (
        realm.qu_id,
        realm.fu_id,
        "0",                                    # zyId
        "0",                                    # operatorId
        "0",                                    # osId
        query.type_id,
        query.sub_type_id or "0",
        "0",                                    # dealType
        "0",                                    # column
    )
    if query.attach_property:
        slots = common + (
            urllib.parse.quote(query.attach_property, safe=""),
            "0",                                # multi-select property list
            str(query.page),
            str(PAGE_SIZE),
            ORDER_CODES.get(query.order, DEFAULT_ORDER),
            "0",
        )
    else:
        slots = common + (
            "0",                                # attachProperty
            str(query.page),
            str(PAGE_SIZE),
            ORDER_CODES.get(query.order, DEFAULT_ORDER),
            "1",                                # issearch
        )
    url = "%s/s-%s-%s.html" % (BASE, GAME_ID, "-".join(slots))
    keyword = (query.keyword or "").strip()
    if keyword:
        url += "?KeyWord=" + urllib.parse.quote_plus(keyword)
    return url
