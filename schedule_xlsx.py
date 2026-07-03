"""行程存 Excel + 解析輸入。
輸入格式：[YYYY/]M/D [HHMM | HH:MM] 事項
  9/24 1800 吃飯
  9/24 吃飯
  2027/1/5 0900 開會
欄位：日期 | 時間 | 事項 | 建立時間 | 已提醒
"""
import os
import re
from datetime import datetime, date
import openpyxl
from openpyxl.styles import Font

from config import SCHEDULE_XLSX_PATH

HEADERS = ["日期", "時間", "事項", "建立時間", "已提醒"]

# [年/]月/日  [時間]  事項
SCHEDULE_RE = re.compile(
    r"^(?:(\d{4})/)?(\d{1,2})/(\d{1,2})"      # [年/]月/日
    r"(?:\s+(\d{1,2}:\d{2}|\d{3,4}))?"          # 可選時間
    r"\s+(.+)$"                                  # 事項
)


def parse_schedule(text, today=None):
    """解析輸入，回傳 dict 或 None
    {date: 'YYYY-MM-DD', time: 'HH:MM' or '', content: str}"""
    today = today or date.today()
    m = SCHEDULE_RE.match(text.strip())
    if not m:
        return None
    year_s, mon_s, day_s, time_s, content = m.groups()

    mon = int(mon_s)
    day = int(day_s)
    if mon < 1 or mon > 12 or day < 1 or day > 31:
        return None

    if year_s:
        year = int(year_s)
    else:
        year = today.year

    try:
        d = date(year, mon, day)
    except ValueError:
        return None

    # 無年份且日期已過 → 推算明年
    if not year_s and d < today:
        try:
            d = date(year + 1, mon, day)
        except ValueError:
            return None

    time_str = ""
    if time_s:
        if ":" in time_s:
            hh, mm = time_s.split(":")
            hh, mm = int(hh), int(mm)
        elif len(time_s) == 4:
            hh, mm = int(time_s[:2]), int(time_s[2:])
        else:  # len 3, e.g. 900 -> 9:00
            hh, mm = int(time_s[:1]), int(time_s[1:])
        if hh > 23 or mm > 59:
            return None
        time_str = f"{hh:02d}:{mm:02d}"

    return {"date": d.isoformat(), "time": time_str, "content": content.strip()}


def _load_or_create():
    if os.path.exists(SCHEDULE_XLSX_PATH):
        return openpyxl.load_workbook(SCHEDULE_XLSX_PATH)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "行程表"
    ws.append(HEADERS)
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.column_dimensions["A"].width = 12
    ws.column_dimensions["B"].width = 8
    ws.column_dimensions["C"].width = 40
    ws.column_dimensions["D"].width = 18
    ws.column_dimensions["E"].width = 8
    wb.save(SCHEDULE_XLSX_PATH)
    return wb


def _ws(wb):
    return wb["行程表"] if "行程表" in wb.sheetnames else wb.active


def add_event(date_iso, time_str, content):
    wb = _load_or_create()
    ws = _ws(wb)
    next_row = ws.max_row + 1
    ws.cell(row=next_row, column=1).value = date_iso
    ws.cell(row=next_row, column=2).value = time_str
    ws.cell(row=next_row, column=3).value = content
    ws.cell(row=next_row, column=4).value = datetime.now().strftime("%Y-%m-%d %H:%M")
    ws.cell(row=next_row, column=5).value = "否"
    wb.save(SCHEDULE_XLSX_PATH)
    return ws.max_row - 1


def todays_events(today_iso=None):
    """回傳今天且未提醒的 [(row, time, content), ...]"""
    today_iso = today_iso or date.today().isoformat()
    if not os.path.exists(SCHEDULE_XLSX_PATH):
        return []
    wb = openpyxl.load_workbook(SCHEDULE_XLSX_PATH)
    ws = _ws(wb)
    out = []
    for row in range(2, ws.max_row + 1):
        d = ws.cell(row=row, column=1).value
        reminded = ws.cell(row=row, column=5).value
        if d == today_iso and reminded != "是":
            out.append((row, ws.cell(row=row, column=2).value or "",
                        ws.cell(row=row, column=3).value or ""))
    return out


def mark_reminded(rows):
    if not rows:
        return
    wb = openpyxl.load_workbook(SCHEDULE_XLSX_PATH)
    ws = _ws(wb)
    for r in rows:
        ws.cell(row=r, column=5).value = "是"
    wb.save(SCHEDULE_XLSX_PATH)


def upcoming(limit=15, from_iso=None):
    """回傳未來（含今天）行程 [(date, time, content), ...] 依日期時間排序"""
    from_iso = from_iso or date.today().isoformat()
    if not os.path.exists(SCHEDULE_XLSX_PATH):
        return []
    wb = openpyxl.load_workbook(SCHEDULE_XLSX_PATH)
    ws = _ws(wb)
    items = []
    for row in range(2, ws.max_row + 1):
        d = ws.cell(row=row, column=1).value
        if not d or d < from_iso:
            continue
        items.append((d, ws.cell(row=row, column=2).value or "",
                      ws.cell(row=row, column=3).value or ""))
    items.sort(key=lambda x: (x[0], x[1] or "99:99"))
    return items[:limit]


if __name__ == "__main__":
    for t in ["9/24 1800 吃飯", "9/24 吃飯", "2027/1/5 0900 開會", "1/1 900 跨年後"]:
        print(t, "->", parse_schedule(t))
