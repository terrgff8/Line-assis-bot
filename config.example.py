# 設定檔範本
# 使用方式：複製本檔為 config.py，填入你的 LINE Channel 憑證
#   copy config.example.py config.py
# config.py 已列入 .gitignore，不會被提交

import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ── LINE Messaging API 憑證（LINE Developers Console 取得）──
CHANNEL_SECRET = "YOUR_CHANNEL_SECRET"
CHANNEL_ACCESS_TOKEN = "YOUR_CHANNEL_ACCESS_TOKEN"

# ── Flask ──
PORT = 5000

# ── 資料檔路徑（預設放在專案資料夾內）──
EXCEL_PATH = os.path.join(BASE_DIR, "帳本.xlsx")
INVOICE_DB_PATH = os.path.join(BASE_DIR, "invoices.db")
BOOKMARK_XLSX_PATH = os.path.join(BASE_DIR, "待看清單.xlsx")
TODO_XLSX_PATH = os.path.join(BASE_DIR, "待辦清單.xlsx")
SCHEDULE_XLSX_PATH = os.path.join(BASE_DIR, "行程表.xlsx")
IMAGE_SAVE_DIR = os.path.join(BASE_DIR, "LINE圖片")

# ── Log ──
LOG_PATH = os.path.join(BASE_DIR, "bot.log")
PRIZE_LOG_PATH = os.path.join(BASE_DIR, "prize.log")

# ── cloudflared 執行檔路徑（winget install Cloudflare.cloudflared）──
CLOUDFLARED_PATH = r"C:\path\to\cloudflared.exe"

# ── LINE 免費版推播額度監控 ──
PUSH_LIMIT = 200          # 每月主動推播上限
PUSH_WARN_THRESHOLD = 150 # 達此值開始警告
