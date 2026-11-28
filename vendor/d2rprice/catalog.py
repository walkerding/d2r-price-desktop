# -*- coding: utf-8 -*-
"""目录装配与存取：商品类型 / 商品子类型 / 区服 三层 → `CatalogBundle`。

**分层例外**（spec §4 明确允许）：只有本模块与 `channels/` 允许出现渠道字面量 ——
这里要用 dd373 的解析器与常量表。领域层与 Web 层不许出现。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from d2rprice.channels.dd373 import parser
from d2rprice.channels.dd373.urls import (
    CATEGORY_GROUPS,
    CURRENCY_CARDS,
    DEFAULT_REALM_COMBO,
    EQUIPMENT_TYPES,
    REALM_COMBOS,
)
from d2rprice.models import (
    AffixConcept,
    AffixWriting,
    Card,
    CardChip,
    CatalogBundle,
    Category,
    ChannelError,
    EquipmentType,
    RealmOption,
    SubType,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CATALOG_PATH = PROJECT_ROOT / "data" / "dd373_catalog.json"
UNIQUES_PATH = PROJECT_ROOT / "data" / "dictionaries" / "uniques.json"
UNIQUE_ZH_PATH = PROJECT_ROOT / "data" / "dictionaries" / "unique_zh.jsonl"

# 一期支持的四个装备品质 → 商品类型 Id（白色 / 暗金 / 套装 / 符文之语）
QUALITY_TO_TYPE_ID: dict[str, str] = {
    "white": "tk989m",
    "unique": "h0gmsc",
    "set": "acusrc",
    "runeword": "2r7qfe",
}


def assemble_catalog(landing_html: str,
                     category_pages: dict[str, str] | None = None,
                     extra_realm_pages=(),
                     channel: str = "dd373") -> CatalogBundle:
    """装配目录。

    - `landing_html` 提供 25 个「商品类型」
    - `category_pages`：`type_id → 该类目页 HTML`，用来挂「商品子类型」（部位 / 符文编号…）
    - `extra_realm_pages`：额外的类目页，只用来**发现更多区服**（非赛季的服只能从
      「区=非赛季」的类目页里看到，所以刷新时要多抓一个）
    - 区服 = `REALM_SEEDS` 常量种子 + 从上述页面解析出的服，按 `(qu_id, fu_id)` 去重
    """
    pages = dict(category_pages or {})

    categories = []
    for category in parser.parse_categories(landing_html):
        page = pages.get(category.type_id)
        sub_types = tuple(parser.parse_sub_types(page)) if page else ()
        categories.append(Category(type_id=category.type_id,
                                   name=category.name,
                                   group=CATEGORY_GROUPS.get(category.type_id, "other"),
                                   sub_types=sub_types))

    realms: list[RealmOption] = _realm_options()
    known = {(realm.qu_id, realm.fu_id) for realm in realms}

    # 站点上新出现、但还没归入三维的服：**报出来，绝不塞进下拉**
    # 塞进去会变成没有轴标签的无意义选项；不报又会静默忽略新服（spec §13 U2 的初衷）。
    unclassified: list[RealmOption] = []
    for page in list(pages.values()) + list(extra_realm_pages):
        for found in parser.parse_realms(page):
            if found.fu_id in ("", "0"):        # 区级「全部服」不是具体服
                continue
            key = (found.qu_id, found.fu_id)
            if key in known:
                continue
            known.add(key)
            unclassified.append(RealmOption(qu_id=found.qu_id, fu_id=found.fu_id,
                                            name=found.name))

    return CatalogBundle(channel=channel, categories=tuple(categories),
                         realms=tuple(realms),
                         unclassified_realms=tuple(unclassified))


def _realm_options() -> list[RealmOption]:
    """把 `REALM_COMBOS` 表变成带三维标签的选项（顺序即下拉里的顺序）。"""
    options = []
    for combo in REALM_COMBOS:
        is_default = all(combo[axis] == DEFAULT_REALM_COMBO[axis]
                         for axis in ("season", "mode", "version"))
        options.append(RealmOption(
            qu_id=combo["qu_id"], fu_id=combo["fu_id"],
            name="%s · %s · %s" % (combo["season"], combo["mode"], combo["version"]),
            is_default=is_default,
            season=combo["season"], mode=combo["mode"], version=combo["version"]))
    return options


def _realm_payload(realm: RealmOption) -> dict:
    return {"qu_id": realm.qu_id, "fu_id": realm.fu_id, "name": realm.name,
            "is_default": realm.is_default, "season": realm.season,
            "mode": realm.mode, "version": realm.version}


AFFIXES_PATH = PROJECT_ROOT / "data" / "dictionaries" / "affixes.json"
STANDARD_AFFIXES_PATH = PROJECT_ROOT / "data" / "dictionaries" / "tr_affixes.json"


def _writing_from(item: dict, concept_id: str) -> AffixWriting:
    """造一条写法，并守住硬规矩：**没有真实出处的写法不许进库**。"""
    pattern = item["pattern"]
    evidence = tuple(item.get("evidence", ()))
    if not evidence:
        raise ValueError("%s/%s 缺少真实出处：没有出处的写法不许进库" % (concept_id, pattern))
    for entry in evidence:
        if not entry.get("page") or not str(entry.get("title", "")).strip():
            raise ValueError("%s/%s 的出处不完整（page 与 title 都要有）" % (concept_id, pattern))
    return AffixWriting(pattern=pattern, evidence=evidence,
                        implied_value=item.get("implied_value"))


def load_standard_affixes(path: Path = STANDARD_AFFIXES_PATH) -> tuple[AffixConcept, ...]:
    """载入**标准词缀层**（导入产物）：只有概念 / 名称 / 适用范围 / 取值范围，**没有写法**。

    这一层回答「游戏里有哪些词缀、叫什么、能出现在哪、取值范围多少」；
    写法（卖家怎么写）是 373 的事实，在写法层里，两者按 `concept_id` 合并。
    """
    if not path.exists():
        raise ChannelError(code="standard_affixes_missing",
                           message="标准词缀库不存在：%s（计划 B1 负责导入）" % path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    concepts = []
    seen = set()
    for item in payload.get("concepts", []):
        concept_id = item["id"]
        if concept_id in seen:
            raise ValueError("标准层出现重复概念 id：%s" % concept_id)
        seen.add(concept_id)
        name_en = (item.get("name_en") or "").strip()
        name_zh = (item.get("name_zh") or "").strip()
        if not name_en and not name_zh:
            raise ValueError("概念 %s 既没有英文名也没有中文名（界面会变成看不见的空选项）"
                             % concept_id)
        bounds = item.get("range")
        if bounds and bounds[0] > bounds[1]:
            raise ValueError("概念 %s 的取值范围反向：%r" % (concept_id, bounds))
        slot_ranges = []
        for slot, pair in (item.get("ranges") or {}).items():
            if not pair or len(pair) != 2:
                raise ValueError("概念 %s 的部位区间格式不对：%r" % (concept_id, pair))
            if pair[0] > pair[1]:
                raise ValueError("概念 %s 在 %s 上的区间反向：%r" % (concept_id, slot, pair))
            slot_ranges.append((slot, pair[0], pair[1]))
        concepts.append(AffixConcept(
            id=concept_id,
            name=name_zh or name_en,             # 界面主用中文名，没有才退回英文名
            name_en=name_en,
            aliases=tuple(item.get("aliases", ())),
            applies_to=tuple(item.get("applies_to", ())),
            unit=item.get("unit", ""),
            range=tuple(bounds) if bounds else None,
            ranges=tuple(slot_ranges),
            writings=(),
        ))
    return tuple(concepts)


def range_for(concept: AffixConcept, slot_name: str) -> tuple[int, int] | None:
    """取某概念在**指定部位**上的合法区间；没有部位维度就退回单值 `range`。

    界面上区间的默认值就走这里 —— 所以「生命」在 GC 上默认 5~50，在其它部位是另一套。
    """
    for slot, low, high in concept.ranges:
        if slot == slot_name:
            return (low, high)
    return concept.range


def _merge_writings(payload: dict,
                    standard: tuple[AffixConcept, ...]) -> tuple[AffixConcept, ...]:
    """把写法层按 `concept_id` 合并进标准层；指向不存在的概念**必须报错**（打字错会静默少写法）。"""
    by_concept: dict[str, list[AffixWriting]] = {}
    for entry in payload.get("writings", []):
        concept_id = entry["concept_id"]
        for item in entry.get("patterns", []):
            by_concept.setdefault(concept_id, []).append(_writing_from(item, concept_id))

    known = {concept.id for concept in standard}
    unknown = sorted(set(by_concept) - known)
    if unknown:
        raise ValueError("写法层指向了标准层里不存在的概念：%s" % "、".join(unknown))

    return tuple(AffixConcept(id=concept.id, name=concept.name, name_en=concept.name_en,
                              aliases=concept.aliases, applies_to=concept.applies_to,
                              unit=concept.unit, range=concept.range,
                              ranges=concept.ranges,
                              writings=tuple(by_concept.get(concept.id, ())))
                 for concept in standard)


def _load_legacy_concepts(payload: dict) -> tuple[AffixConcept, ...]:
    """旧 schema：`concepts` 里直接嵌 `writings`（B3 迁移完成后可删）。"""
    concepts = []
    for item in payload.get("concepts", []):
        writings = tuple(_writing_from(writing, item["id"])
                         for writing in item.get("writings", []))
        concepts.append(AffixConcept(
            id=item["id"],
            name=item["name"],
            aliases=tuple(item.get("aliases", ())),
            applies_to=tuple(item.get("applies_to", ())),
            unit=item.get("unit", ""),
            range=tuple(item["range"]) if item.get("range") else None,
            writings=writings,
            name_en=item.get("name_en", ""),
        ))
    return tuple(concepts)


def load_affixes(path: Path = AFFIXES_PATH,
                 standard_path: Path = STANDARD_AFFIXES_PATH) -> tuple[AffixConcept, ...]:
    """载入「标准层 + 写法层」合并后的词缀表。

    两种 schema 都支持（迁移期）：
      * 新：`{"writings": [{"concept_id", "patterns": [...]}]}` → 合并进标准层；
      * 旧：`{"concepts": [{"id", ..., "writings": [...]}]}` → 直接当词缀表用（B3 迁移后删）。
    **返回值类型不变**，所以检索 / 解析 / 阶梯 / 界面都不受这一层换源影响。
    """
    if not path.exists():
        raise ChannelError(code="affixes_missing",
                           message="写法字典不存在：%s（先跑 tools/harvest_affixes.py）" % path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    if "writings" in payload:
        return _merge_writings(payload, load_standard_affixes(standard_path))
    return _load_legacy_concepts(payload)


def affixes_for(concepts: tuple[AffixConcept, ...],
                sub_type_name: str) -> tuple[AffixConcept, ...]:
    """按适用分类过滤可选概念：GC 板子只列 `applies_to` 含它的概念。"""
    return tuple(concept for concept in concepts if sub_type_name in concept.applies_to)


def concept_by_id(concepts: tuple[AffixConcept, ...],
                  concept_id: str) -> AffixConcept | None:
    """按 id 找概念（web 层解析请求里的 concepts 时用）。"""
    return next((concept for concept in concepts if concept.id == concept_id), None)


def categories_in_group(bundle: CatalogBundle, group: str) -> list[Category]:
    return [category for category in bundle.categories if category.group == group]


def build_cards(bundle: CatalogBundle) -> tuple[Card, ...]:
    """按 `CURRENCY_CARDS` 布局表把类目组装成界面上的卡片。

    **没出现在布局表里的通货类目不会显示** —— 转化材料就是这样被去掉的。
    卡片可以横跨多个类目，也可以把某个类目拆成关键词 chip（精华分幕就是这么来的）。
    """
    by_type = {category.type_id: category for category in bundle.categories}
    cards = []
    for spec in CURRENCY_CARDS:
        chips: list[CardChip] = []
        for index, type_id in enumerate(spec["type_ids"]):
            category = by_type.get(type_id)
            if category is None:            # 站点少了这个类目就跳过，不让整张卡崩掉
                continue
            is_primary = (index == 0)
            keyword_chips = spec.get("keyword_chips", {}).get(type_id, ())
            # 卡片里**主类目不再生成「全部」chip**：用户实测那个按钮就是「不做区分地全抓一遍」，
            # 与下面的具体品种重复、没有意义。
            # 两个例外要保留：
            #   1) 并列进来的第二个类目（一套碎片 / 一套雕像 / 赦免之证）本来就没有子类型，
            #      那个 chip 是它唯一的入口；
            #   2) 主类目既没有子类型也没有关键词 chip 时（否则这个类目会彻底进不去）。
            if not is_primary or not (category.sub_types or keyword_chips):
                chips.append(CardChip(
                    label=spec.get("chip_labels", {}).get(type_id, category.name),
                    kind="category", type_id=type_id))
            for label, keyword in keyword_chips:
                chips.append(CardChip(label=label, kind="keyword", type_id=type_id,
                                      keyword=keyword))
            sub_labels = spec.get("sub_type_labels", {})
            for sub in category.sub_types:
                chips.append(CardChip(label=sub_labels.get(sub.id, sub.name),
                                      kind="category", type_id=type_id,
                                      sub_type_id=sub.id))
        if chips:
            cards.append(Card(name=spec["name"], chips=tuple(chips)))
    return tuple(cards)


def build_equipment_types(bundle: CatalogBundle) -> tuple[EquipmentType, ...]:
    """装备面板「类型」下拉的选项（子类型 = 部位，来自目录字典）。"""
    by_type = {category.type_id: category for category in bundle.categories}
    items = []
    for spec in EQUIPMENT_TYPES:
        category = by_type.get(spec["type_id"])
        if category is None:
            continue
        items.append(EquipmentType(type_id=category.type_id, name=spec["name"],
                                   quality=spec["quality"], phase=spec["phase"],
                                   sub_types=category.sub_types))
    return tuple(items)


def load_uniques(path: Path = UNIQUES_PATH) -> list[dict]:
    """读装备名词典（`data/dictionaries/uniques.json`），形状见 spec §12。

    这份词典**故意允许残缺**：373 没有「具体装备名」这一层的结构化字典，
    所以词典不全时靠前端的自由输入兜底（见 spec §13 U3）。
    """
    path = Path(path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ChannelError(code="uniques_missing",
                           message="读不到装备名词典 %s：%s" % (path, exc)) from exc
    if isinstance(payload, list):
        return list(payload)
    return list(payload.get("items", []))


def filter_uniques(items: list[dict], quality: str | None = None,
                   slot: str | None = None, q: str = "") -> list[dict]:
    """按品质 / 部位 / 关键词（匹配名称与别名，大小写不敏感）筛候选装备名。"""
    needle = (q or "").strip().lower()
    result = []
    for item in items:
        if quality and item.get("quality") != quality:
            continue
        if slot and slot not in (item.get("slots") or []):
            continue
        if needle:
            haystack = [item.get("name", "")] + list(item.get("aliases") or [])
            if not any(needle in str(text).lower() for text in haystack):
                continue
        result.append(item)
    return result


def save_catalog(bundle: CatalogBundle, path: Path) -> None:
    payload = {
        "channel": bundle.channel,
        "categories": [
            {
                "type_id": category.type_id,
                "name": category.name,
                # group 是**派生数据**（来自代码里的 CATEGORY_GROUPS），不落盘 ——
                # 存了它、读回又照搬的话，代码改了分组也不会生效（这坑真踩过）
                "sub_types": [{"id": sub.id, "name": sub.name} for sub in category.sub_types],
            }
            for category in bundle.categories
        ],
        "realms": [_realm_payload(realm) for realm in bundle.realms],
        "unclassified_realms": [_realm_payload(realm)
                                for realm in bundle.unclassified_realms],
    }
    path = Path(path)
    # mkdir 不传 mode：传了会重写 DACL、丢掉继承来的沙盒授权项（本机实测踩过）
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def load_catalog(path: Path) -> CatalogBundle:
    path = Path(path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ChannelError(
            code="catalog_missing",
            message="读不到目录字典 %s —— 先跑 python tools/refresh_dictionary.py（%s）"
                    % (path, exc),
        ) from exc

    categories = tuple(
        Category(type_id=item["type_id"], name=item["name"],
                 # group 以代码里的表为准：字典文件可能是改动前生成的，存的 group 会过时
                 group=CATEGORY_GROUPS.get(item["type_id"], "other"),
                 sub_types=tuple(SubType(id=sub["id"], name=sub["name"])
                                 for sub in item.get("sub_types", [])))
        for item in payload.get("categories", [])
    )
    realms = _realm_options_from_payload(payload.get("realms", []))
    unclassified = _realm_options_from_payload(payload.get("unclassified_realms", []))
    return CatalogBundle(channel=payload.get("channel", ""), categories=categories,
                         realms=realms, unclassified_realms=unclassified)


def _realm_options_from_payload(items) -> tuple[RealmOption, ...]:
    return tuple(
        RealmOption(qu_id=item["qu_id"], fu_id=item["fu_id"], name=item["name"],
                    is_default=bool(item.get("is_default")),
                    season=item.get("season", ""), mode=item.get("mode", ""),
                    version=item.get("version", ""))
        for item in items
    )


# ---------------------------------------------------------------- 暗金解析配置

def load_unique_zh(path: Path = UNIQUE_ZH_PATH) -> dict[str, dict]:
    """读暗金词条库（`unique_zh.jsonl`），按 slug 索引。

    每行一件装备，含 `词条`（固定/可变/互斥）与人工标注的 `写法`、`数字匹配`。
    文件缺失时抛 `ChannelError` —— 静默返回空字典会让比价退化成「没有词条」，
    那是比报错更坏的结果。
    """
    path = Path(path)
    items: dict[str, dict] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ChannelError(code="unique_zh_missing",
                           message="读不到暗金词条库 %s：%s" % (path, exc)) from exc
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except ValueError as exc:
            raise ChannelError(code="unique_zh_broken",
                               message="暗金词条库有坏行：%s" % exc) from exc
        slug = record.get("slug")
        if slug:
            items[slug] = record
    return items


def _mutex_aliases(name: str) -> list[str]:
    """互斥选项在标题里的常见简写。

    蛋白石脉卖家有一套自己的黑话，同一件事有四五种写法：

        `毒蛋白` `毒` `毒素+5`   → 毒素技能伤害
        `冰蛋白` `冰伤` `+5冰霜`  → 冰霜技能伤害
        `电蛋白` `电伤` `雷电`    → 闪电技能伤害
        `火蛋白` `火伤` `【火】`  → 火焰技能伤害
        `魔蛋白` `魔法5` `+5魔伤` → 魔法技能伤害
        `物理蛋白` `物理系` `40ED` → 伤害强化

    **少一个别名就漏一条系别**，而系别错了数值再准也没意义，
    所以这里宁可多列。

    **但「XX技能伤害」才是蛋白石脉的六选一**。`魔法伤害降低`、
    `火焰抗性` 这类词条也以元素名开头，若一视同仁地挂上 `魔`、`火`，
    破免板的五个互斥组会互相串味 —— 所以只认「技能伤害 / 伤害强化」结尾的。
    """
    aliases: list[str] = []

    short = name.replace("技能", "")
    if short and short != name:
        aliases.append(short)

    is_elemental_skill = name.endswith("技能伤害")
    if is_elemental_skill:
        gems = {"火焰": ("火", ["火伤", "火伤害"]),
                "冰霜": ("冰", ["冰伤", "冰伤害"]),
                "闪电": ("电", ["电伤", "电伤害", "雷电"]),
                "毒素": ("毒", ["毒伤", "毒伤害"]),
                "魔法": ("魔", ["魔伤", "魔伤害"])}
        for element, (one_char, extras) in gems.items():
            if name.startswith(element):
                aliases.append(one_char + "蛋白")
                aliases.extend(extras)
                aliases.append(one_char)
                break

    if name.startswith("伤害强化"):
        # 物理系蛋白石脉卖的是「物理蛋白」+ 具体 ED 值。
        # `40ed` 这种只写缩写的很常见，不认 ED 这一条就整段读不到。
        aliases.extend(["物理蛋白", "物理系", "物理", "ED"])

    # 破免板（焕新/潜在/本体）的五个组，卖家一律用短词：
    #   `新破电板14打击13电伤14法力9魔减24mf`
    # 组 2 写 `MF`/`金币`，组 3 写 `生命`/`法力`，组 4 写 `打击`/`跑速`，
    # 组 5 写 `魔减`/`减伤`。选项名里的「所有」「额外几率获得」从不出现在标题里。
    COMMON = {
        "额外几率获得魔法物品": ["MF", "mf", "打宝"],
        "怪物额外掉落金币": ["EG", "eg", "金币", "打钱"],
        "更快速跑步/步行": ["高跑", "跑速", "FRW", "更快跑步", "跑步"],
        "打击恢复": ["打击", "FHR", "快速打击"],
        "所有属性": ["全属性", "属性"],
        "魔法伤害降低": ["魔减", "MDR", "魔伤降低", "魔法伤害降低"],
        "伤害降低": ["减伤", "DR"],
        "敌人的魔法抗性": ["破魔抗", "减魔抗"],
    }
    aliases.extend(COMMON.get(name, []))

    return list(dict.fromkeys(aliases))


def build_parse_plan(record: dict) -> dict:
    """把一件装备的词条记录转成解析器要的东西。

    返回 `{"affixes": [...], "fixed_values": {...}, "mutex_groups": [...]}`，
    直接喂给 `affix_parse.parse_title`。

    **只有标了 `数字匹配` 的变量才参与解析** —— 没勾的说明人工判断过
    「这个变量不影响价格」，把它也算进去只会制造噪音。

    **互斥组永远参与** —— 它决定的是「选哪一系」，跟价格强相关，
    哪怕没标注也一样要识别。
    """
    affixes: list[dict] = []
    fixed_values: set[int] = set()
    mutex_groups: list[list[dict]] = []

    for entry in record.get("词条") or []:
        kind = entry.get("类型")
        text = entry.get("中文") or ""

        if kind == "固定":
            for match in re.finditer(r"\+(\d+)", text):
                fixed_values.add(int(match.group(1)))
            continue

        if kind == "可变":
            if not entry.get("数字匹配"):
                continue
            span = entry.get("区间") or {}
            low, high = span.get("最小"), span.get("最大")
            if not (isinstance(low, int) and isinstance(high, int)):
                continue
            # 人工标注的写法是命中最准的一条路 —— `197ED` 这种标题里
            # 词条名「强化防御」一个字节都不会出现，只有 ED 能对上。
            writings = tuple(w for w in (entry.get("写法") or []) if w)
            affixes.append({"name": text, "minimum": low, "maximum": high,
                            "writings": writings})
            continue

        if kind == "互斥":
            options = []
            for option in entry.get("选项") or []:
                name = option.get("中文") or ""
                # 数据库里末位选项常带「（6 选 1）」这种尾巴，是整组的注记
                # 串到最后一个选项上了，不是选项名的一部分。
                name = re.sub(r"[（(]\s*\d+\s*选\s*\d+\s*[)）]", "", name).strip()
                if not name:
                    continue
                aliases = _mutex_aliases(name)
                options.append({
                    "name": name,
                    "minimum": option.get("最小", 1),
                    "maximum": option.get("最大", 1),
                    "aliases": aliases,
                })
            if options:
                mutex_groups.append(options)

    return {"affixes": affixes, "fixed_values": fixed_values,
            "mutex_groups": mutex_groups}
