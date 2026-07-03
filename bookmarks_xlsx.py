"""待看網址存 Excel。檔案不存在則自動建立。
欄位：日期時間 | 網址 | 標題 | 備註 | 已看"""
import os
from datetime import datetime
import openpyxl
from openpyxl.styles import Font

from config import BOOKMARK_XLSX_PATH

HEADERS = ["日期時間", "網址", "標題", "備註", "已看"]


def _load_or_create():
    if os.path.exists(BOOKMARK_XLSX_PATH):
        return openpyxl.load_workbook(BOOKMARK_XLSX_PATH)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "待看清單"
    ws.append(HEADERS)
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["B"].width = 50
    ws.column_dimensions["C"].width = 45
    ws.column_dimensions["D"].width = 25
    ws.column_dimensions["E"].width = 6
    wb.save(BOOKMARK_XLSX_PATH)
    return wb


def save_bookmark(url, title="", note=""):
    """寫入一筆，回傳目前總筆數"""
    wb = _load_or_create()
    ws = wb["待看清單"] if "待看清單" in wb.sheetnames else wb.active

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    next_row = ws.max_row + 1
    ws.cell(row=next_row, column=1).value = now
    ws.cell(row=next_row, column=2).value = url
    ws.cell(row=next_row, column=2).hyperlink = url
    ws.cell(row=next_row, column=2).style = "Hyperlink"
    ws.cell(row=next_row, column=3).value = title
    ws.cell(row=next_row, column=4).value = note if note else None

    wb.save(BOOKMARK_XLSX_PATH)
    return ws.max_row - 1  # 扣表頭


def list_bookmarks():
    """回傳全部 [(日期時間, 網址, 標題, 備註), ...]"""
    if not os.path.exists(BOOKMARK_XLSX_PATH):
        return []
    wb = openpyxl.load_workbook(BOOKMARK_XLSX_PATH)
    ws = wb["待看清單"] if "待看清單" in wb.sheetnames else wb.active
    out = []
    for row in range(2, ws.max_row + 1):
        url = ws.cell(row=row, column=2).value
        if not url:
            continue
        out.append((
            ws.cell(row=row, column=1).value,
            url,
            ws.cell(row=row, column=3).value or "",
            ws.cell(row=row, column=4).value or "",
        ))
    return out


if __name__ == "__main__":
    n = save_bookmark("https://example.com", "Example", "測試")
    print(f"已存，共 {n} 筆 -> {BOOKMARK_XLSX_PATH}")
