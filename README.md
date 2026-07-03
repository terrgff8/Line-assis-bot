# Line-assis-bot — LINE 生活助理 Bot

一個跑在自己 Windows 電腦上的 LINE Bot，不需要雲端伺服器、不需要固定 IP。
把訊息傳給 Bot，就能記帳、收集電子發票並自動對獎、存待看網址、管理待辦清單、排行程提醒。
所有資料都存在本機（Excel + SQLite），完全掌握自己的資料。

## 功能

| 你傳什麼 | Bot 做什麼 |
|---|---|
| `午餐 105`、`午餐 105 跟同事吃` | 記一筆支出到 Excel 帳本（自動分月工作表） |
| `收入 5000 獎金` | 記一筆收入 |
| 電子發票照片（含 QR Code） | 解析發票號碼/日期/金額存入 SQLite，每月自動對獎，中獎主動推播通知 |
| 一般照片 | 存到本機圖片資料夾 |
| 任何網址（可多個＋備註） | 抓網頁標題，存入「待看清單」Excel（含超連結） |
| `9/24 1800 吃飯`（日期開頭） | 排行程，當天 00:00 自動 LINE 提醒 |
| 其他無法辨識的文字 | 自動歸為待辦事項，`完成 2` 即可銷項 |
| `月報` / `待辦` / `待看` / `行程` / `用量` | 查詢月度收支、各清單、本月推播額度 |

另有推播用量監控：LINE 免費方案每月主動推播上限 200 則，Bot 會自動統計並在接近上限時警告。

## 使用工具與技術

### 語言與框架
- **Python 3.13** — 主要開發語言
- **Flask** — 輕量 Web 框架，承接 LINE Webhook（`/callback`）與健康檢查（`/health`）

### 核心套件
- **[line-bot-sdk](https://github.com/line/line-bot-sdk-python)（v3 API）** — LINE Messaging API 官方 SDK：Webhook 簽章驗證、回覆/推播訊息、下載圖片
- **[openpyxl](https://openpyxl.readthedocs.io/)** — 讀寫 Excel（.xlsx）：帳本、待看清單、待辦清單、行程表，含公式與超連結樣式
- **[zxing-cpp](https://github.com/zxing-cpp/zxing-cpp)** — QR Code 解碼（C++ 核心的 Python binding，速度快、辨識率高）
- **[Pillow](https://pillow.readthedocs.io/)** — 圖片解碼與格式轉換，配合 zxing-cpp 解析發票照片
- **[requests](https://requests.readthedocs.io/)** — 呼叫 LINE API（更新 webhook、推播）、抓網頁標題、爬財政部開獎號碼

### 資料儲存
- **SQLite**（Python 內建 `sqlite3`）— 發票資料庫：發票號碼、日期、金額、買賣方統編、對獎狀態、LINE user ID
- **Excel（.xlsx）** — 帳本（分月工作表＋月度報表公式）、待看/待辦/行程清單，人可直接開檔閱讀編輯

### 基礎設施
- **[Cloudflare Tunnel（cloudflared）](https://github.com/cloudflare/cloudflared)** — 免費將本機 Flask 暴露成 HTTPS 公網網址（`*.trycloudflare.com`），不需固定 IP、不需開防火牆port。啟動器會自動解析 tunnel 網址、健康檢查通過後自動更新 LINE Webhook endpoint，斷線自動重連
- **Windows 工作排程器（Task Scheduler）** — 開機自動啟動 Bot、每日行程提醒、每月自動對獎、每月自動建帳本工作表
- **政府開放資料** — 財政部電子發票平台（invoice.etax.nat.gov.tw）抓取統一發票開獎號碼；QR Code 解析依「財政部電子發票 QR Code 應用規範」

### 架構

```
LINE 用戶
   │ 訊息
   ▼
LINE Platform ──Webhook──▶ Cloudflare Tunnel ──▶ Flask (本機:5000)
                                                    │
                          ┌─────────────────────────┼──────────────┐
                          ▼                         ▼              ▼
                     Excel 帳本/清單          SQLite 發票庫     本機圖片資料夾
                     (openpyxl)              (sqlite3)
```

## 檔案說明

| 檔案 | 用途 |
|---|---|
| `launcher.py` | 啟動器：Flask（執行緒）＋ cloudflared（子行程）＋ 自動更新 LINE Webhook |
| `line_bot.py` | Bot 主程式：文字/圖片訊息路由與所有指令處理 |
| `config.example.py` | 設定檔範本（複製為 `config.py` 後填入憑證） |
| `qr_parser.py` | 電子發票 QR Code 解析（財政部規範） |
| `invoices_db.py` | SQLite 發票資料庫操作 |
| `prize_checker.py` | 爬開獎號碼＋對獎＋中獎推播 |
| `bookmarks_xlsx.py` | 待看清單 Excel 操作 |
| `todos_xlsx.py` | 待辦清單 Excel 操作 |
| `schedule_xlsx.py` | 行程表 Excel 操作＋日期解析 |
| `monthly_sheet.py` | 每月自動建立帳本新工作表 |
| `reminder.py` | 每日行程提醒（Task Scheduler 觸發） |
| `push_monitor.py` | LINE 推播額度統計與警告 |
| `url_fetcher.py` | 網址偵測＋網頁標題抓取 |
| `start_bot.bat` / `stop_bot.bat` | 手動啟動/停止 |

## 安裝與設定

### 1. 前置需求
- Windows 10/11、Python 3.10+
- [LINE Developers](https://developers.line.biz/) 建立 Messaging API Channel，取得 **Channel Secret** 與 **Channel Access Token**
- 安裝 cloudflared：`winget install Cloudflare.cloudflared`

### 2. 安裝

```powershell
git clone https://github.com/terrgff8/Line-assis-bot.git
cd Line-assis-bot
pip install -r requirements.txt
```

### 3. 設定

```powershell
copy config.example.py config.py
```

編輯 `config.py`：
- 填入 `CHANNEL_SECRET`、`CHANNEL_ACCESS_TOKEN`
- 把 `CLOUDFLARED_PATH` 改成 cloudflared.exe 實際路徑（`(Get-Command cloudflared).Source` 可查）

建立空白帳本：

```powershell
python -c "import openpyxl; openpyxl.Workbook().save('帳本.xlsx')"
```

### 4. 啟動

```powershell
pythonw launcher.py   # 背景無視窗執行
# 或
python launcher.py    # 前景執行，看得到輸出
```

啟動器會自動：開 Flask → 開 cloudflared tunnel → 等網址可達 → 更新 LINE Webhook。
之後用 LINE 傳訊息給你的 Bot 即可使用。

### 5.（可選）Windows 工作排程器自動化

| 工作名稱 | 觸發 | 執行 |
|---|---|---|
| `LineBookkeepingBot` | 開機/登入 | `pythonw launcher.py` |
| `ScheduleReminder` | 每天 00:00 | `python reminder.py` |
| `InvoicePrizeChecker` | 每月 26 日 09:00 | `python prize_checker.py` |
| `MonthlySheetCreator` | 每月 1 日 00:01 | `python monthly_sheet.py` |

範例（PowerShell，系統管理員）：

```powershell
Register-ScheduledTask -TaskName "LineBookkeepingBot" `
  -Action (New-ScheduledTaskAction -Execute "pythonw.exe" -Argument "C:\path\to\Line-assis-bot\launcher.py") `
  -Trigger (New-ScheduledTaskTrigger -AtLogOn)
```

## 安全注意事項

- `config.py`（含 LINE 憑證）、所有 `.xlsx`、`.db`、`.log` 都已列入 `.gitignore`，**請勿提交**
- Channel Access Token 若外洩，請立即到 LINE Developers Console 重新發行（Reissue）

## 授權

本專案採用 [GNU General Public License v3.0](LICENSE) 授權。
你可以自由使用、修改、散布本程式，但衍生作品必須以相同授權開源。
