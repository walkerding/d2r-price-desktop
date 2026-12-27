"""Post-variable socket and inlay normalization for unique and set items."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

import base_info
import item_variables
import item_capabilities as caps
import ocr_alias_resolver


SOCKET_COUNT = re.compile(
    r"(?:镶孔|孔数|凹槽|sockets?)\s*[:：]?\s*[（(]?\s*(\d+)\s*[)）]?",
    re.I,
)
BARE_SOCKET_COUNT = re.compile(r"(?<!\d)(\d+)\s*(?:孔|S)(?!\w)", re.I)
SOCKETABLE_TYPES = frozenset({
    "helm", "phlm", "pelt", "circ",
    "tors", "body",
    "shie", "ashd", "head", "grim", "book", "scro",
    "axe", "taxe", "swor", "mace", "hamm", "club", "pole",
    "bow", "abow", "jave", "ajav", "spea", "aspe", "knif",
    "tkni", "wand", "staf", "scep", "orb", "h2h", "h2h2", "xbow",
})
SOCKETABLE_SLOT_HINTS = ("武器", "副手", "头盔", "胸甲", "衣服")
INLAY_NAMES = (
    "完美宝石", "无瑕宝石", "宝石", "钻石", "红宝石", "蓝宝石",
    "黄玉", "绿宝石", "紫水晶", "骷髅", "头骨", "珠宝",
    "宝石碎片", "符文", "Jewel", "Rune",
    "艾尔", "艾德", "特尔", "那夫", "爱斯", "伊司", "塔尔",
    "拉尔", "欧特", "书尔", "安姆", "索尔", "夏", "多尔",
    "海尔", "埃欧", "卢姆", "科", "法尔", "雷姆", "普尔",
    "乌姆", "马尔", "伊斯特", "古尔", "伐克斯", "欧姆", "罗",
    "瑟", "贝", "乔", "查姆", "萨德",
)


@dataclass(frozen=True)
class ItemStateField:
    key: str
    label: str
    value: str
    status: str
    line: str = ""
    line_index: int | None = None


@dataclass(frozen=True)
class ItemStateExtraction:
    item_key: str
    item_name: str
    category: str
    fields: tuple[ItemStateField, ...]
    unmatched_lines: tuple[str, ...] = ()


def _socket_from_ocr(
    lines: tuple[str, ...],
    start_line: int,
) -> tuple[int | None, str, int | None]:
    for index in range(max(0, start_line), len(lines)):
        line = lines[index]
        match = SOCKET_COUNT.search(line)
        if not match:
            match = BARE_SOCKET_COUNT.search(line)
        if match:
            return int(match.group(1)), line, index
    return None, "", None


def _socket_from_variables(
    extraction: item_variables.VariableExtraction | None,
) -> tuple[int | None, str, int | None]:
    if extraction is None:
        return None, "", None
    for match in extraction.matches:
        if match.definition.label != "孔数":
            continue
        if match.status == "matched" and match.value is not None:
            return int(match.value), match.line, match.line_index
    return None, "", None


def _has_socket_definition(
    extraction: item_variables.VariableExtraction | None,
) -> bool:
    return bool(
        extraction
        and any(
            definition.label == "孔数"
            for definition in extraction.definitions
        )
    )


def _base_row(base_name: str) -> dict | None:
    return base_info.BASE_BY_ALIAS.get(
        ocr_alias_resolver.normalize(base_name)
    )


def _slot_socketable(
    base_name: str,
    profile: dict,
) -> bool:
    row = _base_row(base_name)
    if row is not None:
        if caps.socket_cap(row.get("code","")) == 0: return False
        return row.get("item_type") in SOCKETABLE_TYPES
    slot = str(profile.get("slot") or "")
    return any(hint in slot for hint in SOCKETABLE_SLOT_HINTS)


def _inlay_names(
    lines: tuple[str, ...],
    start_line: int,
    used_line_indices: set[int],
) -> tuple[str, ...]:
    names = []
    for index in range(max(0, start_line), len(lines)):
        if index in used_line_indices:
            continue
        line = unicodedata.normalize("NFKC", lines[index])
        if any(name.casefold() in line.casefold() for name in INLAY_NAMES):
            names.append(line.strip())
    return tuple(dict.fromkeys(names))


def extract_item_state(
    item_key: str,
    item_name: str,
    category: str,
    base_name: str,
    lines: tuple[str, ...] | list[str],
    *,
    base_line: int | None = None,
    variables: item_variables.VariableExtraction | None = None,
) -> ItemStateExtraction:
    if category not in {"暗金", "套装"}:
        return ItemStateExtraction(
            item_key,
            item_name,
            category,
            (),
        )

    clean_lines = tuple(
        line.strip()
        for line in lines
        if isinstance(line, str) and line.strip()
    )
    start_line = max(0, (base_line or 0) + 1)
    profile = item_variables.PROFILES.get((item_key, category), {})
    socket_definition = _has_socket_definition(variables)
    current_sockets, socket_line, socket_line_index = (
        _socket_from_variables(variables)
    )
    if current_sockets is None:
        current_sockets, socket_line, socket_line_index = _socket_from_ocr(
            clean_lines,
            start_line,
        )

    fields = []
    if not socket_definition:
        socketable = _slot_socketable(base_name, profile)
        if current_sockets is None or current_sockets == 0:
            fields.append(ItemStateField(
                key="drilled",
                label="打孔状态",
                value="不可打孔" if not socketable else "未打孔",
                status="已识别" if not socketable else "默认判断",
            ))
        elif not socketable:
            fields.append(ItemStateField(
                key="drilled",
                label="打孔状态",
                value="数据冲突：该部位不可打孔",
                status="需人工确认",
                line=socket_line,
                line_index=socket_line_index,
            ))
        elif current_sockets == 1:
            fields.append(ItemStateField(
                key="drilled",
                label="打孔状态",
                value="已打孔",
                status="已识别",
                line=socket_line,
                line_index=socket_line_index,
            ))
        else:
            fields.append(ItemStateField(
                key="drilled",
                label="打孔状态",
                value="数据冲突：暗金/套装额外打孔最多 1 孔",
                status="需人工确认",
                line=socket_line,
                line_index=socket_line_index,
            ))

    if current_sockets and current_sockets > 0:
        used_lines = {
            match.line_index
            for match in (variables.matches if variables else ())
            if match.line_index is not None
        }
        if socket_line_index is not None:
            used_lines.add(socket_line_index)
        contents = _inlay_names(clean_lines, start_line, used_lines)
        fields.append(ItemStateField(
            key="inlaid",
            label="镶嵌状态",
            value="已镶嵌" if contents else "待确认",
            status="已识别" if contents else "需人工确认",
        ))
        if contents:
            fields.append(ItemStateField(
                key="inlay_contents",
                label="镶嵌物",
                value="、".join(contents),
                status="已识别",
            ))

    return ItemStateExtraction(
        item_key=item_key,
        item_name=item_name,
        category=category,
        fields=tuple(fields),
    )
