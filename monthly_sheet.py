"""
每月建立新工作表。
- 若當月工作表已存在 → 不動
- 否則建立新表 + 表頭 + 月度報表公式
排程：每月 1 日 00:01 自動跑（Task Scheduler: MonthlySheetCreator）
啟動 Bot 時也會自動檢查補建。
"""
import sys
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime
import openpyxl

from config import EXCEL_PATH, LOG_PATH


logger = logging.getLogger("monthly_sheet")
logger.setLevel(logging.INFO)
_fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
_fh = RotatingFileHandler(LOG_PATH, maxBytes=2*1024*1024, backupCount=2, encoding="utf-8")
_fh.setFormatter(_fmt)
logger.addHandler(_fh)
logger.addHandler(logging.StreamHandler(sys.stdout))


def ensure_current_month_sheet():
    """確保當月工作表存在；不存在則建立。回傳 (created: bool, sheet_name: str)"""
    now = datetime.now()
    sheet_name = now.strftime("%Y-%m")

    try:
        wb = openpyxl.load_workbook(EXCEL_PATH)
    except FileNotFoundError:
        logger.error(f"帳本不存在: {EXCEL_PATH}")
        return False, sheet_name

    if sheet_name in wb.sheetnames:
        logger.info(f"工作表已存在: {sheet_name}")
        return False, sheet_name

    ws = wb.create_sheet(sheet_name)
    ws.append(["日期", "品項", "金額(TWD)", "備註"])
    ws["F1"] = f"{sheet_name} 月度報表"
    ws["F6"] = "本月淨額(支出-收入)"
    ws["G6"] = "=SUM(C2:C1001)"
    wb.save(EXCEL_PATH)
    logger.info(f"已建立工作表: {sheet_name}")
    return True, sheet_name


if __name__ == "__main__":
    created, name = ensure_current_month_sheet()
    print(f"{'建立' if created else '已存在'}: {name}")
