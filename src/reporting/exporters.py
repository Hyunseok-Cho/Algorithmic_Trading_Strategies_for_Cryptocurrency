"""Deterministic CSV/JSON and human-readable Excel report writers."""

import csv
import json
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.chart import LineChart, Reference
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet
from pydantic import BaseModel


def json_default(value: object) -> object:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    raise TypeError(f"Unsupported JSON type: {type(value).__name__}")


def export_json(path: Path, payload: object) -> None:
    path.write_text(
        json.dumps(payload, default=json_default, ensure_ascii=False, allow_nan=False, indent=2)
        + "\n",
        encoding="utf-8",
    )


def _text(value: object) -> str:
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, default=json_default, ensure_ascii=False, allow_nan=False)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def csv_cell(value: object) -> str:
    if value is None:
        return ""
    text = _text(value)
    # Text values are escaped; negative Decimal numbers remain exact numeric text.
    if isinstance(value, str) and text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def export_csv(path: Path, headers: Sequence[str], rows: Sequence[Mapping[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(headers)
        writer.writerows([csv_cell(row.get(key)) for key in headers] for row in rows)


def export_excel(
    path: Path, sheets: Mapping[str, tuple[Sequence[str], Sequence[Mapping[str, object]]]]
) -> None:
    workbook = Workbook()
    active = workbook.active
    if active is not None:
        workbook.remove(active)
    worksheets: dict[str, Worksheet] = {}
    for name, (headers, rows) in sheets.items():
        if len(rows) + 1 > 1_048_576:
            raise ValueError(f"{name} exceeds Excel's row limit")
        sheet = workbook.create_sheet(name)
        worksheets[name] = sheet
        sheet.append(list(headers))
        for row in rows:
            values: list[Any] = []
            for key in headers:
                value = row.get(key)
                values.append(
                    "N/A"
                    if value is None
                    else float(value)
                    if isinstance(value, Decimal)
                    else value
                    if isinstance(value, (bool, int, float))
                    else _text(value)
                )
            sheet.append(values)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="17365D")
            sheet.column_dimensions[cell.column_letter].width = min(
                60, max(20, len(str(cell.value)) + 2)
            )
        for row in sheet.iter_rows(min_row=2):
            for index, cell in enumerate(row):
                if isinstance(cell.value, str):
                    if len(cell.value) > 32767:
                        raise ValueError("Report text exceeds Excel's cell length limit")
                    cell.data_type = "s"  # Never interpret user-controlled text as a formula.
                elif isinstance(cell.value, (int, float)) and not isinstance(cell.value, bool):
                    key = str(row[0].value) if headers == ["parameter", "value"] else headers[index]
                    cell.number_format = '0.0000"%"' if key.endswith("_pct") else "#,##0.000000"
    equity = worksheets["EquityCurve"]
    if equity.max_row > 1:
        for column, title, target, anchor in (
            (2, "Equity (UTC)", "Summary", "D2"),
            (
                list(sheets["EquityCurve"][0]).index("drawdown_pct") + 1,
                "Drawdown (%)",
                "RiskAnalysis",
                "D2",
            ),
        ):
            chart = LineChart()
            chart.title, chart.y_axis.title, chart.x_axis.title = (
                title,
                "USDT" if column == 2 else "%",
                "UTC",
            )
            chart.add_data(
                Reference(equity, min_col=column, min_row=1, max_row=equity.max_row),
                titles_from_data=True,
            )
            chart.set_categories(Reference(equity, min_col=1, min_row=2, max_row=equity.max_row))
            target_sheet = worksheets[target]
            if not isinstance(target_sheet, Worksheet):
                raise TypeError("Expected an Excel worksheet")
            target_sheet.add_chart(chart, anchor)
    workbook.save(path)
