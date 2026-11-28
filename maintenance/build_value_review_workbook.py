# -*- coding: utf-8 -*-
"""Build the 402-item unique-value review workbook."""
from __future__ import annotations

import json
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo

SOURCE = Path(r"D:\Codex Project\.codex-temp\value-review.json")
OUTPUT = Path(
    r"D:\Codex Project\outputs\d2r-value-review\D2R暗金装备价值初筛.xlsx"
)

HEADERS = (
    "序号", "中文名", "英文名", "部位", "子类/类型", "品质",
    "建议档位", "判定理由", "历史样本数", "历史结构化数",
    "联机已测", "联机候选数", "联机匹配数", "3.4调整",
    "你的判定", "备注",
)
KEYS = (
    "slug", "name", "name_en", "slot", "subtype", "grade",
    "suggested_tier", "reason", "sample_count", "structured_count",
    "live_checked", "live_pool", "live_matched", "patch_revision",
    "user_tier", "notes",
)


def main() -> int:
    rows = json.loads(SOURCE.read_text(encoding="utf-8"))
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "初筛清单"
    sheet.sheet_view.showGridLines = False
    sheet.freeze_panes = "D7"

    dark_red = "7B2F20"
    parchment = "F4F1E9"
    muted = "6D675C"
    header_fill = PatternFill("solid", fgColor=dark_red)
    input_fill = PatternFill("solid", fgColor="FFF2CC")
    thin = Side(style="thin", color="D9D2C5")

    sheet.merge_cells("A1:P1")
    sheet["A1"] = "D2R 暗金装备价值初筛"
    sheet["A1"].font = Font(name="Microsoft YaHei", size=16, bold=True, color=dark_red)
    sheet["A1"].alignment = Alignment(vertical="center")
    sheet.row_dimensions[1].height = 30

    sheet.merge_cells("A2:P2")
    sheet["A2"] = (
        "先确认“重点候选”和“常用候选”；在“你的判定”列选择最终档位。"
        "建议档位只用于减少初筛工作量，不代表最终结论。"
    )
    sheet["A2"].font = Font(name="Microsoft YaHei", size=10, color=muted)
    sheet["A2"].alignment = Alignment(vertical="center")

    sheet.merge_cells("A3:P3")
    sheet["A3"] = (
        "数据来源：本地暗金库、D2core 3.4.0、历史样本及截至 2026-11-25 的联机抽查。"
    )
    sheet["A3"].font = Font(name="Microsoft YaHei", size=9, italic=True, color=muted)
    sheet["A3"].alignment = Alignment(vertical="center")

    summary = (
        ("A5", "总物品", "B5", "=COUNTA(B7:B408)"),
        ("C5", "重点候选", "D5", '=COUNTIF(G7:G408,"重点候选")'),
        ("E5", "常用候选", "F5", '=COUNTIF(G7:G408,"常用候选")'),
        ("G5", "已完成判定", "H5", '=COUNTA(O7:O408)'),
        ("I5", "尚未判定", "J5", "=B5-H5"),
    )
    for label_cell, label, value_cell, formula in summary:
        sheet[label_cell] = label
        sheet[label_cell].font = Font(name="Microsoft YaHei", size=10, color=muted)
        sheet[value_cell] = formula
        sheet[value_cell].font = Font(name="Microsoft YaHei", size=12, bold=True)
        sheet[value_cell].alignment = Alignment(horizontal="right")

    header_row = 6
    for column, header in enumerate(HEADERS, start=1):
        cell = sheet.cell(header_row, column, header)
        cell.fill = header_fill
        cell.font = Font(name="Microsoft YaHei", size=10, bold=True, color="FFFFFF")
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = Border(bottom=Side(style="thin", color="FFFFFF"))

    for data_index, row in enumerate(rows, start=1):
        excel_row = header_row + data_index
        for column, key in enumerate(KEYS, start=1):
            value = data_index if key == "slug" else row.get(key, "")
            if key in {
                "sample_count", "structured_count", "live_pool", "live_matched",
                "search_terms",
            }:
                try:
                    value = int(value) if value not in ("", None) else None
                except (TypeError, ValueError):
                    value = None
            cell = sheet.cell(excel_row, column, value)
            cell.font = Font(name="Microsoft YaHei", size=9)
            cell.alignment = Alignment(
                vertical="center",
                horizontal="right" if column in (9, 10, 12, 13) else "left",
                wrap_text=column in (8, 16),
            )
            cell.border = Border(bottom=thin)
        sheet.cell(excel_row, 15).fill = input_fill
        sheet.cell(excel_row, 16).fill = input_fill
        sheet.row_dimensions[excel_row].height = 22

    table = Table(displayName="UniqueValueReview", ref=f"A6:P{header_row + len(rows)}")
    table.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )
    sheet.add_table(table)

    widths = {
        "A": 6, "B": 24, "C": 30, "D": 19, "E": 18, "F": 9,
        "G": 14, "H": 38, "I": 11, "J": 13, "K": 10, "L": 11,
        "M": 11, "N": 10, "O": 16, "P": 32,
    }
    for column, width in widths.items():
        sheet.column_dimensions[column].width = width

    decision = DataValidation(
        type="list",
        formula1='"高价值,常用/日用,有价值,低价值,其他/无价值,暂不确定"',
        allow_blank=True,
    )
    decision.promptTitle = "价值判定"
    decision.prompt = "请选择该装备最终所属的价值档位"
    decision.error = "请从下拉列表中选择"
    decision.errorStyle = "warning"
    sheet.add_data_validation(decision)
    decision.add(f"O7:O{header_row + len(rows)}")

    tier_range = f"G7:G{header_row + len(rows)}"
    for value, color in (
        ("重点候选", "FCE4D6"),
        ("常用候选", "DDEBF7"),
        ("常规复核", "F2F2F2"),
        ("低优先复核", "E7E6E6"),
    ):
        sheet.conditional_formatting.add(
            tier_range,
            CellIsRule(
                operator="equal",
                formula=[f'"{value}"'],
                fill=PatternFill("solid", fgColor=color),
            ),
        )

    decision_range = f"O7:O{header_row + len(rows)}"
    for value, color in (
        ("高价值", "F8CBAD"),
        ("常用/日用", "BDD7EE"),
        ("有价值", "C6E0B4"),
        ("低价值", "E7E6E6"),
        ("其他/无价值", "D9E1F2"),
        ("暂不确定", "FFF2CC"),
    ):
        sheet.conditional_formatting.add(
            decision_range,
            CellIsRule(
                operator="equal",
                formula=[f'"{value}"'],
                fill=PatternFill("solid", fgColor=color),
            ),
        )

    sheet.auto_filter.ref = f"A6:P{header_row + len(rows)}"
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.print_title_rows = "1:6"

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(OUTPUT)

    check = load_workbook(OUTPUT, read_only=False, data_only=False)
    check_sheet = check["初筛清单"]
    if check_sheet.max_row != 408:
        raise RuntimeError(f"unexpected row count: {check_sheet.max_row}")
    if check_sheet["B7"].value != rows[0]["name"]:
        raise RuntimeError("first review row mismatch")
    if "你的判定" not in [cell.value for cell in check_sheet[6]]:
        raise RuntimeError("decision column missing")
    check.close()
    print(f"output={OUTPUT}")
    print(f"rows={len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
