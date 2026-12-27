# -*- coding: utf-8 -*-
"""标题数值解析：连数对齐、同义词识别、镶嵌反推、冲突判定。

本模块是纯计算，不许 import 网络 / 渠道层。

**设计原则（全部由真实挂单逼出来的）**

1. **连数普遍存在**
   实测 67 件装备的挂单有 ≥15% 用「数字连写」（`2-2-43-10-7` / `2322` / `2 2 4 3 2`）。
   卖家把整件装备的变量按顺序一口气写出来，中间不加任何标记。

2. **对齐靠区间，不靠位置**
   不知道第几个数字对应哪个词条时，枚举所有保序对齐方式，
   要求每个值都落在对应词条的区间内，取匹配数最多的那个。
   这比「按位置硬填」可靠得多 —— 后者错了也不知道。

3. **固定词条可能被写进连数首位**
   死亡之网有 `+2 所有技能`，卖家常写成 `2-2-43-10-7`（首 2 是固定的，不属于变量）。
   所以当连数首位等于某固定词条的数值时，同时尝试「含首位」和「跳过首位」，
   取匹配数更多的那个。

4. **一个词条可能有多个来源，冲突就整条废弃**
   卖家可能用文字写一遍（`3恶魔精通`）又在连数里写一遍（`...-2-...`）。
   两处不一致 → 这条挂单自相矛盾，**整条丢弃**，绝不挑一个用。

5. **多组连数只取第一组**
   一个标题里挂多件时会写成 `4-6-1-2，4-7-3-3`，两组数字属于不同装备。
   只取第一组 —— 取多组会把不同装备的数值混在一起记。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import combinations

# 连数：2 个以上数字用分隔符连接，或 3-6 位紧凑数字（2322）。
#
# 分隔符见过这些：`-` `/` `\` 空格 `.` `—`（全角破折号）`、`（顿号）`+`
# —— 卖家拿什么隔就用什么隔，都得认。`19—19` 和 `18、18` 都是真实标题。
#
# 下限是 **2 个数字**：火炬只有两个变量，卖家写的就是 `15-13`、`19/20`。
# 两个变量的装备不少见，要求 3 个会把它们全漏掉。
# 误判风险由「每个值必须落进区间」兜住。
_SEQUENCE = re.compile(
    r"(-?\d{1,3}(?:\s*(?:[-/／\\．.、，,—–]|\s|\+)\s*[-－+]?\d{1,3}){1,})"
    r"|(?<![\d.])(\d{3,6})(?![\d.])"
)

# 职业（火炬的「+3 随机职业技能等级」具体化）。
# 卖家写全称、简称、英文缩写都有；`波蛮` 是野蛮人的俗称。
CLASS_NAMES: dict[str, tuple[str, ...]] = {
    "法师": ("法师", "女巫", "sor", "SOR"),
    "术士": ("术士", " warlock", "Warlock"),
    "刺客": ("刺客", "asn", "ASN"),
    "野蛮人": ("野蛮人", "野人", "波蛮", "bar", "BAR"),
    "德鲁伊": ("德鲁伊", "德鲁依", "dru", "DRU"),
    "圣骑士": ("圣骑士", "圣骑", "骑士", "pal", "PAL"),
    "亚马逊": ("亚马逊", "亚玛逊", "ama", "AMA"),
    "死灵法师": ("死灵法师", "死灵", "男巫", "nec", "NEC"),
}


def detect_class(title: str) -> str:
    """从标题里认出火炬的职业。认不出返回空串（不猜）。

    注意「圣骑士」和「圣骑」「骑士」都要认 —— 卖家三种都写。
    但「骑士」单独出现时容易和别的词撞（比如「黑暗骑士」这种描述），
    所以只有标题里同时出现「火炬」时才把「骑士」当成职业。
    """
    seen: list[str] = []
    for klass, words in CLASS_NAMES.items():
        for word in words:
            if word.strip() and word in title:
                if word == "骑士" and "火炬" not in title:
                    continue
                seen.append(klass)
                break
    # 认出多个职业说明卖家在挂打包，职业不可信
    return seen[0] if len(seen) == 1 else ""

# 「数字 + 中文」的独立描述（`3恶魔精通` / `22全抗` / `-25火抗`）。
#
# 三个边界都得防住：
#   * 前面是「数字+空格」的不算 —— 那是连数 `2 2 4 3 2` 的一部分；
#   * 数字和中文之间**不允许有空格** —— 否则连数尾段 `-10 怨灵步伐`
#     会被当成「-10 + 怨灵步伐」，把连数切碎，导致整段对不齐；
#   * 后面跟的是「极品」「满变」这类形容词时也**不算** ——
#     `5733极品冰蛋白` 里的 5733 是连数，不是「5733 极」。
# 明写“防御”时允许前面有连数，但不能从数字中间起读。
# 例如 -16+15 193防御、1193防御。其他词条仍用原连数边界。
_MARKED = re.compile(
    r"(?:(?<!\d)(?=\d{1,9}防御)|(?<!\d\s)(?!\d{1,3}防御))"
    r"[-－]?(\d{4,9}(?=防御)|\d{1,3})[、，,：:]?([\u4e00-\u9fff]{2,6}?)"
    r"(?=[^\u4e00-\u9fff]|$)"
)

# 互斥组在对齐候选表里占一个虚拟槽位，名字用这个占位符。
MUTEX_SLOT = "\x00mutex"

# 这些词出现时，说明前面那串数字其实是没有分隔符的连数
#
# `毁灭`/`灭绝` 是装备自己的名字，不是属性名 —— `19-13-9毁灭`
# 里的 `9` 属于连数，不能被当成「9 毁灭」。
_ADJECTIVE_WORDS = ("极品", "满变", "全满", "近全满", "近满", "准", "差", "近",
                    "大红头", "大蓝头", "小紫头", "翅膀", "库存", "人在", "秒发",
                    "毁灭", "灭绝", "基德", "财运", "好运", "运气",
                    "图高", "图高属性高抗")

# 词条名关键词 → 卖家实际写法。
# **只收真实标题里出现过的**，不要凭想象加 —— 加错会让别的词条被误认。
SYNONYMS: dict[str, tuple[str, ...]] = {
    "毒素抗性": ("毒抗", "减毒", "毒"),
    "火焰抗性": ("火抗", "火炕", "抗火"),
    "闪电抗性": ("电抗", "抗电"),
    "冰霜抗性": ("冰抗",),
    "所有抗性": ("全抗", "抗性", "RES"),
    "魔法抗性": ("魔抗",),
    "击杀法力恢复": ("EK", "法力", "回蓝", "击杀回蓝"),
    "每次消灭恢复的生命": ("LK", "回血", "击杀回血"),
    "毒素和白骨术": ("毒骨技能", "毒骨", "毒素技能", "毒技能"),
    "恶魔精通": ("精通",),
    "红液沸腾": ("沸腾",),
    "召唤污染魔": ("污染魔",),
    "火焰之环": ("火环",),
    "烈焰波": ("烈焰",),
    "活力": ("体力", "体能"),
    "力量": ("力", "STR"),
    "敏捷": ("敏", "DEX"),
    "能量": ("精力", "ENR"),
    "物理伤害降低": ("物免", "减伤", "DR"),
    "魔法伤害降低": ("MDR",),
    "伤害强化": ("ED", "强化伤害"),
    "准确率加成": ("AR", "命中"),
    "施法速度": ("FCR", "施法"),
    "魔法物品": ("MF", "寻魔"),
}


@dataclass(frozen=True)
class ParsedAffix:
    """解析用的词条（从数据库词条转换而来，只保留解析需要的信息）。"""

    name: str
    minimum: int
    maximum: int
    # 人工标注的写法（`ED` / `MF` / `火抗` …）。
    # 这类写法比词条名本身有效得多 —— 标题里几乎不会出现完整词条名。
    writings: tuple[str, ...] = ()


def _adjacent_value(title: str, start: int, end: int,
                    option: "MutexOption", single: bool) -> int | None:
    """取紧挨着某个词的数值。

    两个坑（都来自真实标题）：

    1. `5733电蛋白` —— 前面的 `3` 是连数 `5733` 的末位，不是「电系 = 3」。
       判据：那串数字比匹配到的更长，说明它属于连写，不能用。
    2. `+5电伤` —— 前面的 `5` 才是电系的值。

    都取不到时，多字别名（`邪术技能`）默认用选项下限；
    单字别名（`火`）必须真的挨着数字才认。
    """
    # —— 前一个数
    before = re.search(r"(\d{1,2})\s*[+＋]?\s*$", title[:start])
    if before:
        # 往前多看一格：如果 `before` 前面还是数字，它属于一串连写
        probe = start - 1
        while probe >= 0 and title[probe] in " \t+＋":
            probe -= 1
        while probe >= 0 and title[probe].isdigit():
            probe -= 1
        run = title[probe + 1:start].strip(" +＋")
        if run.isdigit() and len(run) > len(before.group(1)):
            # 紧贴连数：既不能用这个数，也不能退到「默认下限」——
            # `5733电蛋白` 里的 3 和「电系=3」毫无关系，猜一个就是在编数据。
            return None
    if before and option.minimum <= int(before.group(1)) <= option.maximum:
        return int(before.group(1))

    # —— 后一个数
    after = re.match(r"\s*[+＋]?\s*(\d{1,2})", title[end:])
    if after and option.minimum <= int(after.group(1)) <= option.maximum:
        return int(after.group(1))

    # 词提到了但找不到数值。
    #
    # 这里**不猜下限**：`电蛋白石脉5/8/1/3ek` 里「电蛋白」后面不是数字，
    # 而同一条又写了 `+5电伤` —— 猜个 3 上去会和 5 撞成「卖家自相矛盾」，
    # 把一条本来信息清楚的挂单废掉。留空，让写着数字的那处说了算。
    return None


@dataclass(frozen=True)
class MutexOption:
    """互斥组里的一个选项。"""

    name: str
    minimum: int
    maximum: int
    # 卖家常用的简写。`邪术技能` 在标题里多半只写「邪术」。
    aliases: tuple[str, ...] = ()

    def find_in(self, title: str) -> tuple[int, int]:
        """返回 (选项名或简写在标题里的起始位置, 长度)。找不到返回 (-1, 0)。"""
        for candidate in (self.name, *self.aliases):
            position = title.find(candidate)
            if position >= 0:
                return position, len(candidate)
        return -1, 0

    def matches_text(self, title: str) -> bool:
        """标题里有没有提到这个选项（不看数字）。"""
        return self.find_in(title)[0] >= 0


@dataclass(frozen=True)
class MutexGroup:
    """一组「N 选 1」的词条。

    怨灵步的 `+1 恶魔技能 / 邪术技能 / 混沌技能` 三选一，
    蛋白石脉的六种技能伤害选一。卖家只写其中的一个，其余的不存在。
    """
    options: tuple[MutexOption, ...]

    def match(self, title: str) -> tuple[str, int] | None:
        """找出标题里写了哪一个选项。返回 (选项名, 数值) 或 None。

        选项名出现在标题里才算选中 —— 三个选项全是 `+1`，光看数字分不出来。
        数值取选项名紧邻的数字；没写数字就用选项自身的下限（通常就是 +1）。

        **同一个选项出现多次、数值不一致时返回 None** ——
        卖家自己前后矛盾（`5火伤...5火`），这条的系别不可信。
        """
        for option in self.options:
            values = self._values_of(option, title)
            if not values:
                continue
            unique = set(values)
            if len(unique) > 1:
                return None
            return option.name, values[0]
        return None

    def _values_of(self, option: "MutexOption", title: str) -> list[int]:
        """这个选项在标题里被提到的所有数值。

        单字别名（`火` / `电` / `冰` / `魔` / `毒`）有两个额外约束：

        * **必须紧跟数字** —— 否则「火焰之环」里的「火」也算数；
        * **不能落在更长的别名内部** —— `电蛋白` 里的「电」不算，
          否则同一行会既从 `电蛋白` 取到一个数、又从 `+5电伤` 取到另一个数，
          被误判成「卖家前后矛盾」。

        多字别名（`邪术技能`）不带数字也认 —— 选项本身就是 +1。
        """
        longer = [c for c in (option.name, *option.aliases) if len(c) > 1]
        lowered = title.lower()
        covered: list[tuple[int, int]] = []
        for other in longer:
            needle = other.lower()
            position = lowered.find(needle)
            while position >= 0:
                covered.append((position, position + len(needle)))
                position = lowered.find(needle, position + 1)

        found: list[int] = []
        for candidate in (option.name, *option.aliases):
            # 大小写不敏感：卖家把 ED 写成 ed / Ed 的都有
            for match in re.finditer(re.escape(candidate.lower()), lowered):
                start, end = match.start(), match.end()
                single = len(candidate) == 1

                # 单字别名落在更长的别名里 → 不算（`电蛋白` 的「电」不重复计数）
                if single and any(a <= start and end <= b and (a, b) != (start, end)
                                  for a, b in covered):
                    continue

                picked = _adjacent_value(title, start, end, option, single)
                if picked is not None:
                    found.append(picked)

        # 一处数值都没取到、但词确实提到了 → 用选项下限。
        # 只有这种情况才默认（`邪术怨灵步`：写明了系别但没写数字，选项本身是 +1）；
        # 如果别处给了数值，就听那个明确的，不在这里补。
        if not found and any(option.matches_text(title) for _ in (0,)):
            return [option.minimum]
        return found

    def matches_text(self, title: str) -> bool:
        """标题里有没有提到这个选项（不看数字）。"""
        return any(option.matches_text(title) for option in self.options)

    def as_alignment_candidates(self) -> list["ParsedAffix"]:
        """把互斥组压成**一个**对齐槽位，供连数对齐使用。

        互斥组的几个选项是「或」的关系，不是几个并列的槽位。
        摊成 6 个候选的话，`5733` 里的 5 会占掉第一个槽，
        后面的 7 就得去配「伤害强化（20-40）」—— 整段对不齐，只能退化成 1 个匹配。

        合并成一个槽位后，区间取所有选项的并集（3-40），
        `5733` 就能按「增伤 5 / 全抗 7 / 生命 3 / 法力 3」正确排开。
        """
        low = min(option.minimum for option in self.options)
        high = max(option.maximum for option in self.options)
        return [ParsedAffix(MUTEX_SLOT, low, high)]

    def ambiguous(self, title: str) -> bool:
        """标题里提到了两个及以上选项 —— 卖家自己都说不清是哪一系。

        实测例子：`5713火蛋白 ... +5冰伤 +7全抗 1lk 3ek 火蛋白石脉`
        同一行同时写了「火蛋白」和「冰伤」，这种按哪一系都不能算数。
        """
        return sum(1 for option in self.options if option.matches_text(title)) > 1


@dataclass
class ParseResult:
    """一条标题的解析结果。"""

    values: dict[str, int] = field(default_factory=dict)
    conflicts: dict[str, tuple[int, ...]] = field(default_factory=dict)
    unknown_numbers: tuple[int, ...] = ()
    alternatives: list[dict[str, int]] = field(default_factory=list)
    # 超出区间的值：可能是「镶嵌后总值」，留待 unembed 还原。
    # 不能在这里丢掉 —— 丢了就永远还原不回来了。
    out_of_range: dict[str, int] = field(default_factory=dict)
    # 互斥组选了哪一个选项（如怨灵步的「邪术技能」）。
    # 没写或写不出来时为空 —— 那意味着这件装备的系别未知，不能猜。
    #
    # **是列表不是单值**：破免板一件上有 5 个互斥组（`One bonus from each
    # of the following groups:`），五个组各选一个，互不排斥。
    # 用单值的话后面四组会把前面覆盖掉。
    mutex_choices: list[str] = field(default_factory=list)
    # 互斥组那个选项的数值（如蛋白石脉「电系增伤 5」）。
    # 系别 + 增伤值合起来才是这件装备最关键的信息，缺一个都不完整。
    mutex_value: int | None = None
    # 职业（只对火炬有意义）：卖家写明的那个具体职业。
    # 空串表示没写或认不出 —— 那种情况不猜。
    class_name: str = ""

    @property
    def mutex_choice(self) -> str:
        """第一个互斥组的选项。留作单组装备的便捷读法。

        多组装备（破免板）请用 `mutex_choices` —— 那里才是完整的。
        """
        return self.mutex_choices[0] if self.mutex_choices else ""

    @property
    def trusted(self) -> bool:
        """有冲突就不可信 —— 整条挂单不进比价。

        卖家前文写 `3精通`、连数里写 `2`，说明他自己都没数清。
        这种记录哪怕挑一个「看起来对」的值用，也是在赌。
        """
        return not self.conflicts

    def to_affix_values(self) -> dict[str, int]:
        """可信时返回数值表；不可信时返回空表。"""
        return dict(self.values) if self.trusted else {}


def _in_range(affix: ParsedAffix, value: int) -> bool:
    return affix.minimum <= value <= affix.maximum


def _aligned(numbers: list[int],
             affixes: list[ParsedAffix],
             prefer_tail: bool = False) -> tuple[dict[str, int], int]:
    """保序对齐：从数字里挑出与词条一一对应的子序列，使每个值都落在区间内。

    返回 (对齐结果, 匹配数)。

    匹配数相同时：

    * 默认取**跳过数字最少**的方案 —— 卖家是按顺序写的，跳过中间的数字
      去用后面的，比从头顺排的可能性低得多。
      例：`2 2 4 3 2` 对 4 个技能词条，宁可解成 `2,2,4,3` 也不解成 `2,4,3,2`；
    * `prefer_tail=True` 时反过来取**跳过开头最多**的方案。
      用在「部分词条已被标记词定死」的场合：`15火15电双满，15-15-12` 里
      火和电已经各拿到 15，剩下唯一待填的冰只能取**最后一个** 12，
      不能又拿一遍开头的 15。
    """
    if not affixes or not numbers:
        return {}, 0

    best: dict[str, int] = {}
    best_score = 0
    best_skips = -1 if prefer_tail else len(numbers) + 1
    upper = min(len(affixes), len(numbers))

    for k in range(upper, 0, -1):
        for picked in combinations(range(len(numbers)), k):
            chosen = [numbers[i] for i in picked]
            if not all(_in_range(affixes[j], chosen[j]) for j in range(k)):
                continue
            # 偏尾时比「起始下标越靠后越好」；否则比「跳过越少越好」。
            # 单元素时 _skipped_before 恒为 0，用不了，必须换度量。
            key = picked[-1] if prefer_tail else _skipped_before(picked)
            better = (key > best_skips) if prefer_tail else (key < best_skips)
            if k > best_score or (k == best_score and better):
                best_score = k
                best_skips = key
                best = {affixes[j].name: chosen[j] for j in range(k)}
        if best_score == k:
            break           # 已经满配，更短的不可能更好
    return best, best_score


def _skipped_before(picked: tuple[int, ...]) -> int:
    """对齐时被迫跳过多少个数字（越少越接近卖家的自然写法）。

    `picked` 是被选中的下标。连续性越高，跳过的越少。
    例：(0,1,2,3) → 0； (0,2,3,4) → 1（跳过了下标 1）。
    """
    if not picked:
        return 0
    span = picked[-1] - picked[0] + 1
    return span - len(picked)


def _split_compact(digits: str) -> list[list[int]]:
    """把紧凑数字串切成若干种候选，交给区间去挑。

    `2322` 这种是「每个个位数挨着写」→ `[2,3,2,2]`；
    但 `202010` 是「20、20、10」→ 三个两位数。
    **同一个串两种切法都成立，光看字符串分不出来**，所以全部列出来，
    让 `_aligned` 按词条区间选最合适的那个。

    切法约束：每段 1-3 位，且首段不能是 0 开头（`08` 不是合法属性值）。
    """
    results: list[list[int]] = []

    def walk(pos: int, acc: list[int]) -> None:
        if pos == len(digits):
            results.append(list(acc))
            return
        for width in (1, 2, 3):
            chunk = digits[pos:pos + width]
            if len(chunk) < width:
                break
            # 首段不能以 0 开头；其它段允许（02 这种写错就算了，区间会否掉）
            if width > 1 and chunk[0] == "0":
                continue
            acc.append(int(chunk))
            walk(pos + width, acc)
            acc.pop()

    walk(0, [])
    return results or [[int(char) for char in digits]]


def _match_by_word(word: str, affixes: list[ParsedAffix]) -> int | None:
    """把中文片段对到词条下标。

    优先级：**人工写法 > 词条名 > 内置同义词**。
    写法是人工按真实标题标出来的，比自动规则可靠。
    """
    # 一、人工标注的写法
    for index, affix in enumerate(affixes):
        for writing in affix.writings:
            if writing == word:
                return index
            # 片段里**包含**写法也算命中，但片段不能比写法长太多 ——
            # `图高属性高抗` 里确实有「属性」，可它描述的是一整片属性，
            # 不是「属性 = 917」这种单点。放宽就会把一串数字误吞进来。
            if len(writing) >= 2 and writing.lower() in word.lower() \
                    and len(word) <= len(writing) + 2:
                return index

    # 二、词条名
    for index, affix in enumerate(affixes):
        core = re.sub(r"（[^）]*）", "", affix.name)
        core = re.sub(r"\d+(-\d+)?", "", core).replace("%", "").replace("+", "").strip()
        if len(core) >= 2 and core in word:
            return index

    # 三、内置同义词
    for index, affix in enumerate(affixes):
        for key, aliases in SYNONYMS.items():
            if key not in affix.name:
                continue
            for alias in aliases:
                if alias == word or (len(alias) >= 2 and (alias in word or word in alias)):
                    return index
    return None


# 「数字 + 英文缩写」（`197ED` / `42MF` / `12EK`）。
# 标题里这是最常见的形式，比中文写法还多。
#
# **不能笼统地认「数字 + 任意 1-4 个字母」**：那样 `9 USC`（USC 是装备简称）
# 会被当成一个属性写法，把数字连同后面的空格一起遮掉，
# 紧跟着的连数 `18 14 9` 就被切断了。
# 所以只认词条里**真的配了**的英文写法。
_LATIN_WRITING = re.compile(r"^[A-Za-z]+$")


def _latin_marked_hits(title: str,
                       affixes: list[ParsedAffix]) -> list[tuple[int, int, int, str]]:
    """「数字 + 英文写法」的匹配，只认已知缩写。"""
    words = set()
    for affix in affixes:
        for writing in affix.writings:
            if _LATIN_WRITING.match(writing):
                words.add(writing.lower())
    if not words:
        return []

    alternation = "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))
    pattern = re.compile(r"(\d{1,3})\s*(" + alternation + r")(?![A-Za-z])", re.I)
    return [(m.start(), m.end(), int(m.group(1)), m.group(2))
            for m in pattern.finditer(title)]


def _single_char_hits(title: str,
                      affixes: list[ParsedAffix]) -> list[tuple[int, int]]:
    """「数字 + 单字写法」的匹配位置，例如 `-15火` / `+7冰` / `11属` / `20抗`。

    为什么单独处理：`_MARKED` 要求中文至少两个字，而曼宋的三个元素写法
    就是单字（火 / 电 / 冰），火炬的「属性/抗性」也常省成「属」「抗」。

    为什么不能直接把 `_MARKED` 改成允许单字：那会把「火蛋白」的「火」、
    「电鬼克星」的「电」全当成词条名，误伤面太大。
    这里只认**人工标注过的单字写法**，命中范围天然是可控的。

    **珠宝描述里的数字要排除**：`镶嵌55火珠` 的 55 是珠宝的减抗参数，
    不是「火抗 55」—— 当成火抗会让整条挂单被判成自相矛盾。
    """
    singles = {}
    for index, affix in enumerate(affixes):
        for writing in affix.writings:
            if len(writing) == 1:
                singles[writing] = index
    if not singles:
        return []

    # 珠宝描述的覆盖范围，命中落在里面就跳过
    jewel_spans: list[tuple[int, int]] = []
    for pattern in (_JEWEL_PAIR, _JEWEL_MINUS_FIRST, _JEWEL_PLUS_FIRST):
        for match in pattern.finditer(title):
            jewel_spans.append((match.start(), match.end()))

    hits: list[tuple[int, int, int, str]] = []
    pattern = "[" + re.escape("".join(singles)) + "]"
    for match in re.finditer(r"(\d{1,3})\s*[+＋]?\s*" + pattern, title):
        if any(a <= match.start() and match.end() <= b for a, b in jewel_spans):
            continue
        hits.append((match.start(), match.end(), int(match.group(1)),
                     title[match.end() - 1]))
    return hits


def _mask_marked(affixes: list["ParsedAffix"]):
    """构造 `_MARKED` 的替换函数：只遮住**确实被认成词条**的片段。

    判据是「这段对上了某个词条」，而不是「长得像数字+中文」。

    `20 18圣骑士火炬` —— `18圣骑士` 长得像「数字+中文」，但「圣骑士」是职业
    不是词条，把它吃掉后连数 `20 18` 就断了，只剩一个 `20 1`。

    **形容词（极品/满变/双…）只遮中文，数字留着。**
    `20/19准极品亚马逊火炬` 里的 `准极品` 是形容词没错，但前面的 `20/19`
    是两个真实变量值 —— 连数字一起遮掉，这条就成空的了。
    """
    def _mask(match: re.Match) -> str:
        word = match.group(2)
        number = match.group(1)
        if any(word.startswith(adj) for adj in _ADJECTIVE_WORDS):
            # 形容词：整段原样留着。`1920极品野蛮人` 里 `1920` 是紧凑连数，
            # 只遮中文会把数字拆成 `1` 和 `920` 两截，反而更难认。
            return match.group(0)
        if _match_by_word(word, affixes) is not None:
            return " " * len(match.group(0))
        return match.group(0)
    return _mask


def _record(pool: dict[str, list[int]], name: str, value: int) -> None:
    pool.setdefault(name, []).append(value)


def _assignments(numbers, fields):
    """Each position is consumed once. Bound search on long/noisy titles."""
    if not 2 <= len(numbers) <= len(fields) <= 6:
        return []
    results = {}
    def visit(pos, row):
        if pos == len(numbers):
            results[tuple(sorted(row.items()))] = dict(row)
            return
        for field in fields:
            if field.name not in row and _in_range(field, numbers[pos]):
                row[field.name] = numbers[pos]
                visit(pos + 1, row)
                del row[field.name]
    visit(0, {})
    return list(results.values())


def parse_title(title: str,
                affixes: list[ParsedAffix],
                fixed_values: set[int] | None = None,
                mutex_groups: list[MutexGroup] | None = None) -> ParseResult:
    """解析一条标题里的变量数值。

    `affixes` 是可变词条（顺序即数据库顺序，用于连数对齐）。
    `fixed_values` 是固定词条里出现过的整数（如 `+2 所有技能` → 2），
    用于识别「连数首位是固定值」的情况。
    `mutex_groups` 是互斥组；选中的选项记在 `ParseResult.mutex_choices`。
    """
    # 每个互斥组各选一个，互不覆盖 —— 破免板一件上就有 5 个组。
    mutex_choices: list[str] = []
    for index, group in enumerate(mutex_groups or []):
        if group.ambiguous(title):
            # 这一组里卖家同时提了两个选项 —— 该组不可信，跳过它。
            # 系错了之后数值再准也没有意义，反而会误导比价。
            continue
        hit = group.match(title)
        if hit is not None:
            mutex_choices.append(hit[0])

    # ---- 来源零：互斥值（`+5魔法伤害` / `40ED`）----
    #
    # 这类标题只有系别和增伤值，没有可变词条的数值，也没写成连数。
    # 它们是决定价格的核心信息，不能因为「不是连数」就漏掉。
    mutex_value: int | None = None
    for group in mutex_groups or []:
        for option in group.options:
            values = group._values_of(option, title)
            if values and len(set(values)) == 1:
                mutex_value = values[0]
                break
        if mutex_value is not None:
            break

    # ---- 职业（只对火炬有意义，其它装备标题里不会出现这些词）----
    class_name = detect_class(title)

    if not affixes:
        return ParseResult(mutex_choices=mutex_choices, mutex_value=mutex_value,
                           class_name=class_name)

    fixed = fixed_values or set()
    pool: dict[str, list[int]] = {}
    overflow: dict[str, int] = {}

    def _collect(affix: ParsedAffix, value: int) -> None:
        """记下一个来源给出的值。

        **超区间的值也要进候选池。** 否则 `5恶魔精通 ... 3恶魔精通`
        里那个越界的 5 会被悄悄丢掉，只留下 3，冲突检测形同虚设。        超范围只是说明它可能是镶嵌后总值，不代表它不算「卖家说过的话」。
        """
        _record(pool, affix.name, value)
        if not _in_range(affix, value):
            overflow.setdefault(affix.name, value)

    # ---- 来源一：数字 + 中文（`3恶魔精通`） ----
    for match in _MARKED.finditer(title):
        value, word = int(match.group(1)), match.group(2)
        # `5733极品冰蛋白` 后面跟的是形容词，说明 5733 是连数不是「5733 极」
        if any(word.startswith(adj) for adj in _ADJECTIVE_WORDS):
            continue
        index = _match_by_word(word, affixes)
        if index is None:
            continue
        _collect(affixes[index], value)

    # ---- 来源一之二：数字 + 英文缩写（`197ED` / `42MF`） ----
    for _s, _e, value, word in _latin_marked_hits(title, affixes):
        index = _match_by_word(word, affixes)
        if index is None:
            continue
        _collect(affixes[index], value)

    # ---- 来源一之三：数字 + 单字写法（`-15火` / `+7冰`） ----
    for _start, _end, value, char in _single_char_hits(title, affixes):
        index = _match_by_word(char, affixes)
        if index is None:
            continue
        _collect(affixes[index], value)

    # ---- 来源一之四：`双N`（两个变量都是 N） ----
    # 火炬卖家写「亚马逊火炬，双17」意思是 17属性 / 17抗性。
    # 这种写法在别的装备上也可能出现（「双20」「双15」），所以做成通用规则。
    for match in re.finditer(r"双\s*(\d{1,3})", title):
        value = int(match.group(1))
        candidates = [a for a in affixes if a.minimum <= value <= a.maximum]
        if len(candidates) == len(affixes) and candidates:
            for affix in candidates:
                _collect(affix, value)

    # ---- 来源二：连数（只取第一组） ----
    #
    # 对齐候选的顺序就是卖家写连数的顺序。
    #
    # 蛋白石脉的连数固定写成 `5733` = 增伤 5 + 全抗 7 + 生命 3 + 法力 3，
    # **互斥值排第一位**。所以互斥选项必须排在候选表最前面；
    # 排到可变词条后面的话，保序约束会让开头的 5 无处可去，
    # 结果只对齐出后三个数，把「增伤 5」整个丢掉。
    #
    # 已经由标记词/单字/英文缩写确定的词条要从候选里摘掉 ——
    # `15火15电双满，15-15-12` 里火和电已经各拿到 15，
    # 连数 `15-15-12` 再往里填就会把冰也填成 15，把真正的 12 丢掉。
    settled = set(pool)
    alignment_pool: list[ParsedAffix] = []
    for group in mutex_groups or []:
        if mutex_value is None:
            alignment_pool.extend(group.as_alignment_candidates())
    for affix in affixes:
        if affix.name not in settled:
            alignment_pool.append(affix)

    latin_spans = [(s, e) for s, e, _v, _w in _latin_marked_hits(title, affixes)]

    # 遮蔽的判据是「这段确实被认成了词条」，而不是「长得像数字+中文」。
    #
    # `20 18圣骑士火炬` —— `18圣骑士` 长得像「数字+中文」，但「圣骑士」是职业
    # 不是词条，把它吃掉后连数 `20 18` 就断了，只剩一个 `20 1`。
    # 只有真的对上了某个词条（或确实是形容词），才轮到连数让位。
    masked = _MARKED.sub(_mask_marked(affixes), title)
    masked = "".join(" " if any(a <= i < b for a, b in latin_spans) else ch
                     for i, ch in enumerate(masked))
    alternatives = []
    consumed = set()
    for match in _SEQUENCE.finditer(masked):
        if match.group(1):
            candidates = [[int(x) for x in re.findall(r"\d+", match.group(1))]]
        else:
            # 紧凑串有多种切法（`2322` / `202010`），全试一遍让区间来选
            candidates = _split_compact(match.group(2))
        if not alignment_pool:
            break               # 全部词条都已由标记词确定，连数没东西可填

        best_kept: dict[str, int] = {}
        best_score = 0
        for numbers in candidates:
            # 火炬只有两个变量，卖家写的就是 `15-13`；
            # 下限必须放到 2，否则两变量的装备一条都解不出。
            if len(numbers) < 2:
                continue
            # 只剩一个词条待填时，前面的数字多半已被标记词占用，
            # 连数要优先吃靠后的那个（`15火15电，15-15-12` → 冰取 12）。
            # 多个词条待填时仍按「跳过最少」顺排 —— 偏尾会把 `2-2-4-3-3`
            # 解成 `2,3,3`，把中间的 4 丢掉。
            prefer_tail = len(alignment_pool) == 1
            kept, kept_score = _aligned(numbers, alignment_pool, prefer_tail)
            if numbers[0] in fixed and len(numbers) > 1:
                skipped, skipped_score = _aligned(numbers[1:], alignment_pool,
                                                  prefer_tail)
                if skipped_score > kept_score:
                    kept, kept_score = skipped, skipped_score
            if kept_score > best_score:
                best_kept, best_score = kept, kept_score
        kept = best_kept
        positions = list(re.finditer(r"\d+", match.group()))
        if match.group(1) and not mutex_groups and len(positions) <= 6:
            nums = candidates[0]
            solutions = _assignments(nums, alignment_pool)
            if solutions:
                consumed.update(match.start() + m.start() for m in positions)
                kept = {k: v for k, v in solutions[0].items()
                        if all(r.get(k) == v for r in solutions)}
                if len(solutions) > 1:
                    alternatives = solutions
            else:
                # Even a partial alignment must not offer the same token twice.
                remaining = list(kept.values())
                for token in positions:
                    number = int(token.group())
                    if number in remaining:
                        remaining.remove(number)
                        consumed.add(match.start() + token.start())
        elif kept and match.group(2):
            consumed.add(match.start())

        # 对齐结果里那个互斥虚拟槽位的值，就是增伤；其余进数值池
        for name, value in kept.items():
            if name == MUTEX_SLOT:
                mutex_value = value
            else:
                _record(pool, name, value)
        break               # 多组连数只取第一组

    # ---- 来源三：裸数字按区间唯一归属 ----
    # `雷神之力 192` / `撒卡兰姆使者 178` —— 数字后面什么都不跟。
    # 只有当这个数字**只能**落进一个还没填的词条区间时才收 ——
    # 两个词条都能容纳的（区间重叠）宁可不填，也不猜。
    if pool:
        taken = set(pool)
    else:
        taken = set()
    leftover = _MARKED.sub(_mask_marked(affixes), title)
    leftover = "".join(" " if any(a <= i < b for a, b in latin_spans) else ch
                       for i, ch in enumerate(leftover))
    for match in re.finditer(r"(?<![\d.])(\d{1,3})(?![\d.])", leftover):
        if match.start() in consumed:
            continue
        value = int(match.group(1))
        candidates = [a for a in affixes
                      if a.name not in taken and _in_range(a, value)]
        if len(candidates) == 1:
            _record(pool, candidates[0].name, value)
            taken.add(candidates[0].name)

    result = ParseResult(alternatives=alternatives, out_of_range=overflow, mutex_choices=mutex_choices,
                         mutex_value=mutex_value, class_name=class_name)
    by_name = {affix.name: affix for affix in affixes}
    for name, candidates in pool.items():
        unique = sorted(set(candidates))
        if len(unique) > 1:
            # 两处给的值不一样就整条废弃 —— 不挑「看起来合理」的那个。
            # 卖家写 `5恶魔精通 ... 3恶魔精通` 时，我们没法知道他到底想写几，
            # 猜错一次就会把一件 800 元的装备按 3 变定价。
            result.conflicts[name] = tuple(unique)
            continue
        # 超区间的值不进 values：它是「镶嵌后总值」的候选，等 unembed 还原。
        # 直接放进 values 会让调用方把 25 当成火抗真值。
        affix = by_name.get(name)
        if affix is not None and _in_range(affix, unique[0]):
            result.values[name] = unique[0]
    return result


# ---------------------------------------------------------------- 镶嵌反推

@dataclass(frozen=True)
class Jewel:
    """镶嵌物。「老珠」减抗/加伤各 3~5，「新珠」各 5~10。"""

    reduced: int
    added: int
    is_new: bool

    @property
    def plausible(self) -> bool:
        low, high = (5, 10) if self.is_new else (3, 5)
        return low <= self.reduced <= high and low <= self.added <= high


_JEWEL_PAIR = re.compile(r"(\d)(\d)[^0-9]{0,3}?([火冰电毒])?\s*[珠豬猪]")
_JEWEL_MINUS_FIRST = re.compile(r"[-－](\d{1,2})\s*\+\s*(\d{1,2})[^0-9]{0,6}?[珠豬猪]")
_JEWEL_PLUS_FIRST = re.compile(r"\+(\d{1,2})\s*[-－]\s*(\d{1,2})[^0-9]{0,6}?[珠豬猪]")


def parse_jewel(title: str) -> Jewel | None:
    """从标题里读镶嵌物的「减抗 / 加伤」。

    支持 `55火珠`（拆成 5/5）、`-10+8新火珠`、`+5-4冰珠`（加伤在前）。
    没有可识别的珠宝写法时返回 None。
    """
    match = _JEWEL_MINUS_FIRST.search(title)
    if match:
        reduced, added = int(match.group(1)), int(match.group(2))
        return Jewel(reduced, added, _is_new(title, match.start(), match.end(), reduced))

    match = _JEWEL_PLUS_FIRST.search(title)
    if match:
        added, reduced = int(match.group(1)), int(match.group(2))
        return Jewel(reduced, added, _is_new(title, match.start(), match.end(), reduced))

    match = _JEWEL_PAIR.search(title)
    if match:
        reduced, added = int(match.group(1)), int(match.group(2))
        return Jewel(reduced, added, _is_new(title, match.start(), match.end(), reduced))

    return None


def _is_new(title: str, start: int, end: int, reduced: int) -> bool:
    window = title[max(0, start - 3):end + 3]
    if "新" in window:
        return True
    if "旧" in window or "老" in window:
        return False
    return reduced > 5


def unembed(parsed: ParseResult, jewel: Jewel | None,
            affixes: list[ParsedAffix]) -> ParseResult:
    """把「镶嵌后总值」还原成「镶嵌前」。

    例：`-25火抗` 配 `-10+8新火珠` → 武器本身是 15。
    还原后仍超区间的话保留原值（宁可不对，也不要造一个假数）。
    """
    if jewel is None or not parsed.trusted:
        return parsed

    by_name = {affix.name: affix for affix in affixes}
    restored = dict(parsed.values)
    still_over: dict[str, int] = {}

    # 只有「超出区间」的值才可能是镶嵌后总值
    for name, value in parsed.out_of_range.items():
        affix = by_name.get(name)
        if affix is None:
            continue
        candidate = value - jewel.reduced
        if _in_range(affix, candidate):
            restored[name] = candidate
        else:
            still_over[name] = value

    return ParseResult(values=restored,
                       conflicts=dict(parsed.conflicts),
                       unknown_numbers=parsed.unknown_numbers,
                       out_of_range=still_over,
                       mutex_choices=list(parsed.mutex_choices))
