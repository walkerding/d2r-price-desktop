"""Normalize white-base OCR lines into price-query compatible fields."""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import item_affixes


ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
BASE_INDEX_PATH = ROOT / "data" / "d2core_base_names_v1.json"
NOISE = re.compile(r"[\s·・,，。:：;；()（）\[\]【】<>《》'\"`★☆]+")


@dataclass(frozen=True)
class BaseInfoField:
    key: str
    label: str
    value: str
    status: str
    line: str = ""
    line_index: int | None = None


@dataclass(frozen=True)
class BaseInfoExtraction:
    base_name: str
    fields: tuple[BaseInfoField, ...]
    unmatched_lines: tuple[str, ...]
    fixed_lines: tuple[str, ...] = ()

    @property
    def normalized(self) -> dict[str, str]:
        return {
            field.key: field.value
            for field in self.fields
            if field.value
        }


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _normalize(text: str) -> str:
    value = unicodedata.normalize("NFKC", text or "")
    return NOISE.sub("", value).casefold()


BASE_ROWS = tuple(
    _load_json(BASE_INDEX_PATH).get("items", ())
)
BASE_BY_ALIAS = {
    _normalize(alias): row
    for row in BASE_ROWS
    for alias in (row.get("name"), *(row.get("names") or ()))
    if alias
}


def _base_row(base_name: str) -> dict | None:
    return BASE_BY_ALIAS.get(_normalize(base_name))


def base_row(base_name: str) -> dict | None:
    """Look up a normal/exceptional/elite base row by any known name."""
    return _base_row(base_name)


def _percent_value(
    lines: tuple[str, ...],
    labels: tuple[str, ...],
) -> tuple[str, str, int | None]:
    for index, line in enumerate(lines):
        normalized = unicodedata.normalize("NFKC", line)
        for label in labels:
            escaped = re.escape(label)
            patterns = (
                rf"([+-]?\d+(?:\.\d+)?)\s*%?\s*(?:{escaped})",
                rf"(?:{escaped})\s*[:：+]?\s*([+-]?\d+(?:\.\d+)?)",
            )
            for pattern in patterns:
                match = re.search(pattern, normalized, re.I)
                if match:
                    number = float(match.group(1))
                    value = (
                        str(int(number))
                        if number.is_integer()
                        else f"{number:g}"
                    )
                    if value.startswith("+"):
                        value = value[1:]
                    return value, line, index
    return "", "", None


def _labelled_number(
    lines: tuple[str, ...],
    labels: tuple[str, ...],
) -> tuple[str, str, int | None]:
    for index, line in enumerate(lines):
        normalized = unicodedata.normalize("NFKC", line)
        labels_pattern = "|".join(re.escape(label) for label in labels)
        match = re.search(
            rf"(?:{labels_pattern})"
            rf"(?:\s*[（(][^）)]*[）)])?\s*[:：]?\s*"
            rf"([0-9]+(?:\s*[-~～—–]\s*[0-9]+)?"
            rf"(?:\s*[/／]\s*[0-9]+)?)",
            normalized,
            re.I,
        )
        if match:
            value = re.sub(r"\s*[/／]\s*", "/", match.group(1))
            return value, line, index
    return "", "", None


def _socket_value(lines: tuple[str, ...]) -> tuple[str, str, int | None]:
    for index, line in enumerate(lines):
        normalized = unicodedata.normalize("NFKC", line)
        match = re.search(
            r"(?:镶孔|鑲孔|孔数|凹槽|sockets?)\s*[:：]?\s*\(?(\d+)\)?",
            normalized,
            re.I,
        )
        if not match:
            match = re.search(r"(?<!\d)(\d+)\s*(?:孔|S)(?!\w)", normalized, re.I)
        if match:
            return match.group(1), line, index
    return "", "", None


def _form_value(lines: tuple[str, ...]) -> tuple[str, str, int | None]:
    for index, line in enumerate(lines):
        if re.search(r"无形|非有形|ETH(?!\w)", line, re.I):
            return "无形", line, index
    return "", "", None


def _field(
    key: str,
    label: str,
    found: tuple[str, str, int | None],
    *,
    offset: int,
    default: str = "",
) -> BaseInfoField:
    value, line, relative_index = found
    if not value and default:
        value = default
        status = "默认判断"
    elif value:
        status = "已识别"
    else:
        status = "未找到"
    return BaseInfoField(
        key=key,
        label=label,
        value=value,
        status=status,
        line=line,
        line_index=(
            relative_index + offset
            if relative_index is not None
            else None
        ),
    )


def extract_base_info(
    base_name: str,
    lines: tuple[str, ...] | list[str],
    *,
    base_line: int | None = None,
) -> BaseInfoExtraction:
    clean_lines = tuple(
        line.strip()
        for line in lines
        if isinstance(line, str) and line.strip()
    )
    offset = max(0, (base_line or 0) + 1)
    body = clean_lines[offset:]
    row = _base_row(base_name) or {}
    category = row.get("category") or ""
    item_type = row.get("item_type") or ""
    is_weapon = category == "weapons"
    is_armor = category == "armor" or any(
        row.get(key)
        for key in (
            "minimum_defense",
            "maximum_defense",
            "minimum_damage",
            "maximum_damage",
        )
    )

    fields = [
        _field(
            "form",
            "形态",
            _form_value(body),
            offset=offset,
            default="有形",
        ),
    ]

    if is_weapon:
        two_hand = row.get("maximum_two_hand_damage") or 0
        one_hand = row.get("maximum_damage") or 0
        if two_hand:
            fields.append(_field(
                "damage",
                "双手伤害",
                _labelled_number(body, (
                    "双手伤害", "雙手傷害", "双手损伤",
                )),
                offset=offset,
            ))
        elif one_hand:
            fields.append(_field(
                "damage",
                "伤害",
                _labelled_number(body, (
                    "单手伤害", "單手傷害", "伤害",
                )),
                offset=offset,
            ))
        fields.append(_field(
            "enhanced_damage",
            "强化伤害 ED",
            _percent_value(
                body,
                ("增强伤害", "强化伤害", "伤害强化", "增伤", "ED"),
            ),
            offset=offset,
        ))
        fields.append(_field(
            "attack_rating",
            "增加命中率 AR",
            _percent_value(
                body,
                (
                    "攻击准确率", "准确率", "命中率",
                    "增加准确", "准确", "AR", "Attack Rating",
                ),
            ),
            offset=offset,
        ))
    elif is_armor:
        fields.append(_field(
            "defense",
            "防御",
            _labelled_number(body, ("防御", "护甲", "Defense")),
            offset=offset,
        ))
        fields.append(_field(
            "enhanced_defense",
            "强化防御 ED",
            _percent_value(
                body,
                ("增强防御", "强化防御", "防御强化", "EDef", "ED"),
            ),
            offset=offset,
        ))
        if item_type in {"ashd", "shie"}:
            fields.append(_field(
                "all_resistance",
                "所有抗性",
                _percent_value(
                    body,
                    (
                        "所有抗性", "全抗", "四抗",
                        "All Resistances", "All Resistance",
                    ),
                ),
                offset=offset,
            ))

    if row.get("durability") or any(
        re.search(r"耐久度?|durability", line, re.I)
        for line in body
    ):
        fields.append(_field(
            "durability",
            "耐久度",
            _labelled_number(body, ("耐久度", "耐久", "Durability")),
            offset=offset,
        ))
        fields.append(_field(
            "enhanced_durability",
            "增强耐久",
            _percent_value(
                body,
                (
                    "增强耐久", "强化耐久", "耐久增强",
                    "增加耐久", "提高耐久", "耐久度提高",
                    "最大耐久度", "最大耐久", "耐久度最大值",
                    "增加最大耐久度", "提高最大耐久度",
                    "Increased Durability",
                    "Maximum Durability",
                ),
            ),
            offset=offset,
        ))

    if row.get("max_sockets") or item_type in {
        "tors", "shie", "ashd", "head", "grim", "helm", "phlm",
    }:
        socket_field = _field(
            "sockets",
            "孔数",
            _socket_value(body),
            offset=offset,
        )
        fields.append(socket_field)
        if not socket_field.value and row.get("max_sockets"):
            fields.append(BaseInfoField(
                key="task_sockets",
                label="任务打孔",
                value=str(row["max_sockets"]),
                status="按底材计算",
            ))

    base_skills = item_affixes.extract_base_skills(
        base_name,
        clean_lines,
        base_line=base_line,
    )
    matches_by_key = {
        match.definition.key: match
        for match in base_skills.matches
    }
    if len(base_skills.definitions) <= 4:
        for definition in base_skills.definitions:
            match = matches_by_key.get(definition.key)
            status = "未找到"
            value = ""
            line = ""
            line_index = None
            if match is not None:
                value = match.value_text
                line = match.line
                line_index = match.line_index
                status = {
                    "matched": "已识别",
                    "outside": "数值超出范围",
                    "value_missing": "有词条但缺数值",
                }.get(match.status, "需人工确认")
            fields.append(BaseInfoField(
                key=f"base_skill:{definition.key}",
                label=f"底材技能 · {definition.label}",
                value=value,
                status=status,
                line=line,
                line_index=line_index,
            ))
    elif base_skills.matches:
        for match in base_skills.matches:
            fields.append(BaseInfoField(
                key=f"base_skill:{match.definition.key}",
                label=f"底材技能 · {match.definition.label}",
                value=match.value_text,
                status={
                    "matched": "已识别",
                    "outside": "数值超出范围",
                    "value_missing": "有词条但缺数值",
                }.get(match.status, "需人工确认"),
                line=match.line,
                line_index=match.line_index,
            ))
    elif base_skills.definitions:
        fields.append(BaseInfoField(
            key="base_skill",
            label="底材技能",
            value="",
            status="未找到",
        ))

    recognized_lines = {
        field.line_index
        for field in fields
        if field.line_index is not None
    }
    fixed_lines = tuple(
        line
        for line in body
        if "不死" in line
        and ("伤害" in line or "傷害" in line)
    )
    unmatched = tuple(
        line
        for index, line in enumerate(clean_lines[offset:], start=offset)
        if index not in recognized_lines
        and line not in fixed_lines
        and not re.search(
            r"需要\s*(?:等级|力量|敏捷)|物品等级|角色等级",
            line,
        )
    )
    return BaseInfoExtraction(
        base_name=base_name,
        fields=tuple(fields),
        unmatched_lines=unmatched,
        fixed_lines=fixed_lines,
    )
