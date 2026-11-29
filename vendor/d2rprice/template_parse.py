# -*- coding: utf-8 -*-
"""模板解析：把一条挂单标题填进「模板字段」。

以狮鹫之眼为例，模板是这样：
    -X% 敌人闪电抗性  → 数值 或 unknown
    +X% 闪电技能伤害   → 数值 或 unknown
    X 防御            → 数值 或 unknown
    有型 / 无形        → 二选一 或 unknown
    打孔              → 已打 / 未打 或 unknown
    镶嵌              → 已镶 / 未镶 或 unknown
    镶嵌物             → 如「55电珠」或 unknown
    售价              → 数字

字段分三类，来源不同：
    · 数值类：来自 affix_parse（连数对齐 / 标记词 / 珠宝反推）
    · 状态类：来自关键词匹配（无形 / 打孔 / 镶嵌）
    · 价格：来自挂单本身
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from d2rprice.affix_parse import parse_jewel

UNKNOWN = None

# 否定写法必须先于普通关键词判断，否则「非无形」会被当成「无形」。
_NEGATED_ETHEREAL = re.compile(
    r"(?:非|不是|并非)\s*(?:无形|ETH(?![A-Za-z0-9]))",
    re.I,
)
_NEGATED_FORMED = re.compile(
    r"(?:非|不是|并非)\s*(?:有型|有形)",
    re.I,
)
_ETHEREAL = re.compile(r"无形|ETH(?![A-Za-z0-9])", re.I)
_FORMED = re.compile(r"有型|有形(?!态)")


def has_form_mention(title: str) -> bool:
    return bool(_ETHEREAL.search(title) or _FORMED.search(title))


# 打孔：3孔 / 已打孔 / 打孔 / 开孔 / 1孔未镶嵌
_SOCKET = re.compile(r"(\d)\s*孔|打孔|开孔|已孔|未打孔|已打孔|孔未镶|孔已镶")
_NO_SOCKET = re.compile(r"未打孔|无孔|不打孔|没孔")

# 镶嵌：已镶嵌 / 镶了 / 镶珠 / 已镶
_INLAID = re.compile(r"镶嵌|已镶|镶了|镶珠|镶好|镶有|镶[-+\d]")
_NOT_INLAID = re.compile(r"未镶嵌|未镶|没镶|不带珠|不带珠|空孔|孔空")


@dataclass
class TemplateRow:
    """一条挂单填进模板后的结果。"""

    title: str
    price: str
    url: str
    values: dict[str, int] = field(default_factory=dict)      # 数值词条
    derived: dict[str, object] = field(default_factory=dict)  # 有型/打孔/镶嵌等
    jewel: object = None                                       # 镶嵌物
    mutex: list[str] = field(default_factory=list)             # 互斥选择
    overflow: dict[str, int] = field(default_factory=dict)     # 超区间的值

    def as_dict(self) -> dict:
        return {
            "title": self.title,
            "price": self.price,
            "url": self.url,
            "values": self.values,
            "derived": self.derived,
            "mutex": self.mutex,
            "overflow": self.overflow,
        }


def detect_ethereal(title: str) -> str | None:
    """有型 / 无形。判断不出返回 None（unknown）。"""
    if _NEGATED_ETHEREAL.search(title):
        return "有型"
    if _NEGATED_FORMED.search(title):
        return "无形"
    ethereal = _ETHEREAL.search(title)
    formed = _FORMED.search(title)
    if ethereal and formed:
        return None
    if ethereal:
        return "无形"
    if formed:
        return "有型"
    return None


def detect_socket(title: str) -> str | None:
    """打孔状态。

    返回：
        "3孔"   —— 明确写了孔数
        "已打孔" —— 只说打了孔但没说数
        "未打孔" —— 明确说没打
        None    —— unknown（没提）
    """
    if _NO_SOCKET.search(title):
        return "未打孔"
    match = re.search(r"(\d)\s*孔", title)
    if match:
        return "%s孔" % match.group(1)
    if re.search(r"已打孔|已孔|开孔|打孔", title):
        return "已打孔"
    return None


def detect_inlaid(title: str) -> str | None:
    """镶嵌状态。"""
    if _NOT_INLAID.search(title):
        return "未镶嵌"
    if _INLAID.search(title):
        return "已镶嵌"
    return None


def jewel_text(title: str) -> str | None:
    """抓出镶嵌物的原文片段，如「55电珠」「-10+8新火珠」「10/10/5三满电珠」。

    卖家的写法很杂，按宽松到严格依次试：
        +3-3电珠 / 55电珠 / 10/10/5三满电珠 / 新火珠 / 电珠
    """
    patterns = (
        # 双数字 + 可选中缀 + 元素 + 珠：+3-3电珠、-10+8新火珠
        r"([+\-－]?\d{1,2}\s*[+\-－]\s*\d{1,2}\s*[新老]?\s*[火冰电毒]?\s*[珠豬猪])",
        # 斜杠连数 + 中缀 + 元素 + 珠：10/10/5三满电珠
        r"(\d{1,2}\s*/\s*\d{1,2}\s*/\s*\d{1,2}[^\s，,。]{0,4}[火冰电毒]\s*[珠豬猪])",
        # 两位数 + 可选前缀 + 元素 + 珠：55电珠、34冰珠
        r"(\d{1,2}\s*[新老]?\s*[火冰电毒]\s*[珠豬猪])",
        # 只说元素珠：电珠、新火珠
        r"([新老]?\s*[火冰电毒]\s*[珠豬猪])",
    )
    for pattern in patterns:
        m = re.search(pattern, title)
        if m:
            return m.group(1).strip()
    return None


def fill_template(title: str, price, url: str, config, parse_fn) -> TemplateRow:
    """把标题填进模板。

    `config` 是 EquipmentConfig（含 affixes / fixed / mutex_groups），
    `parse_fn(title, config)` 返回已有的 ParsedListing（含 values / mutex）。
    """
    parsed = parse_fn(title, config)

    row = TemplateRow(title=title, price=str(price), url=url)
    row.values = dict(parsed.values)
    row.mutex = list(parsed.mutex)
    row.overflow = dict(getattr(parsed, "overflow", {}) or {})

    row.derived = {
        "形态": detect_ethereal(title),
        "打孔": detect_socket(title),
        "镶嵌": detect_inlaid(title),
    }

    jewel = parse_jewel(title)
    if jewel is not None:
        row.jewel = jewel
        row.derived["镶嵌物"] = jewel_text(title)
        row.derived["珠减抗"] = jewel.reduced
        row.derived["珠加伤"] = jewel.added
    else:
        row.derived["镶嵌物"] = None

    return row
