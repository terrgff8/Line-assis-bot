"""代辦清單存 Excel。項次 = 列順序 (1..N)，刪除後自動重編。
欄位：項次 | 內容 | 建立時間"""
import os
from datetime import datetime
import openpyxl
from openpyxl.styles import Font

from config import TODO_XLSX_PATH

HEADERS = ["項次", "內容", "建立時間"]


def _load_or_create():
    if os.path.exists(TODO_XLSX_PATH):
        return openpyxl.load_workbook(TODO_XLSX_PATH)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "待辦清單"
    ws.append(HEADERS)
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.column_dimensions["A"].width = 6
    ws.column_dimensions["B"].width = 50
    ws.column_dimensions["C"].width = 18
    wb.save(TODO_XLSX_PATH)
    return wb


def _ws(wb):
    for name in ("待辦清單", "代辦清單"):
        if name in wb.sheetnames:
            return wb[name]
    return wb.active


def _renumber(ws):
    for i, row in enumerate(range(2, ws.max_row + 1), start=1):
        ws.cell(row=row, column=1).value = i


def add_todo(content):
    """新增一筆，回傳 (項次, 總筆數)"""
    wb = _load_or_create()
    ws = _ws(wb)
    next_row = ws.max_row + 1
    number = next_row - 1
    ws.cell(row=next_row, column=1).value = number
    ws.cell(row=next_row, column=2).value = content
    ws.cell(row=next_row, column=3).value = datetime.now().strftime("%Y-%m-%d %H:%M")
    wb.save(TODO_XLSX_PATH)
    return number, ws.max_row - 1


def list_todos():
    """回傳 [(項次, 內容, 建立時間), ...]"""
    if not os.path.exists(TODO_XLSX_PATH):
        return []
    wb = openpyxl.load_workbook(TODO_XLSX_PATH)
    ws = _ws(wb)
    out = []
    for row in range(2, ws.max_row + 1):
        content = ws.cell(row=row, column=2).value
        if content is None:
            continue
        out.append((
            ws.cell(row=row, column=1).value,
            content,
            ws.cell(row=row, column=3).value,
        ))
    return out


def complete_todo(number):
    """刪除第 number 項，重編號。回傳 (已刪內容 or None, 剩餘筆數)"""
    if not os.path.exists(TODO_XLSX_PATH):
        return None, 0
    wb = openpyxl.load_workbook(TODO_XLSX_PATH)
    ws = _ws(wb)
    target_row = number + 1  # 扣表頭
    if target_row < 2 or target_row > ws.max_row:
        return None, ws.max_row - 1
    content = ws.cell(row=target_row, column=2).value
    ws.delete_rows(target_row, 1)
    _renumber(ws)
    wb.save(TODO_XLSX_PATH)
    return content, ws.max_row - 1


def count():
    if not os.path.exists(TODO_XLSX_PATH):
        return 0
    wb = openpyxl.load_workbook(TODO_XLSX_PATH)
    return _ws(wb).max_row - 1


if __name__ == "__main__":
    print(add_todo("測試代辦 A"))
    print(add_todo("測試代辦 B"))
    print(list_todos())
    print(complete_todo(1))
    print(list_todos())
