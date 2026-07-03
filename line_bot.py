import os
import re
from datetime import datetime
from flask import Flask, request, abort
from linebot.v3 import WebhookHandler
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.messaging import (
    Configuration, ApiClient, MessagingApi, MessagingApiBlob,
    ReplyMessageRequest, TextMessage
)
from linebot.v3.webhooks import MessageEvent, TextMessageContent, ImageMessageContent
import openpyxl

from config import CHANNEL_SECRET, CHANNEL_ACCESS_TOKEN, EXCEL_PATH, IMAGE_SAVE_DIR
import invoices_db
import qr_parser
import url_fetcher
import bookmarks_xlsx
import todos_xlsx
import schedule_xlsx
import push_monitor

app = Flask(__name__)
handler = WebhookHandler(CHANNEL_SECRET)
configuration = Configuration(access_token=CHANNEL_ACCESS_TOKEN)

invoices_db.init_db()


def parse_message(text):
    text = text.strip()
    m = re.match(r'^(.+?)\s+(\d+(?:\.\d+)?)\s*(.*)$', text)
    if not m:
        return None
    item = m.group(1).strip()
    amount = float(m.group(2))
    note = m.group(3).strip()
    return item, amount, note


def write_to_excel(item, amount, note):
    wb = openpyxl.load_workbook(EXCEL_PATH)
    now = datetime.now()
    sheet_name = now.strftime("%Y-%m")

    if sheet_name not in wb.sheetnames:
        ws = wb.create_sheet(sheet_name)
        ws.append(["日期", "品項", "金額(TWD)", "備註"])
        ws["F1"] = f"{sheet_name} 月度報表"
        ws["F6"] = "本月淨額(支出-收入)"
        ws["G6"] = "=SUM(C2:C1001)"
    else:
        ws = wb[sheet_name]

    next_row = 2
    while ws.cell(row=next_row, column=1).value is not None:
        next_row += 1

    ws.cell(row=next_row, column=1).value = now.replace(hour=0, minute=0, second=0, microsecond=0)
    ws.cell(row=next_row, column=2).value = item
    ws.cell(row=next_row, column=3).value = amount
    ws.cell(row=next_row, column=4).value = note if note else None
    ws.cell(row=next_row, column=1).number_format = "YYYY/MM/DD"

    wb.save(EXCEL_PATH)
    return now.strftime("%Y/%m/%d")


@app.route("/callback", methods=["POST"])
def callback():
    signature = request.headers.get("X-Line-Signature", "")
    body = request.get_data(as_text=True)
    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        abort(400)
    return "OK"


@app.route("/health", methods=["GET"])
def health():
    return "OK"


def _guess_ext(data):
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return ".jpg"


def _save_image_to_desktop(image_bytes, message_id):
    os.makedirs(IMAGE_SAVE_DIR, exist_ok=True)
    ext = _guess_ext(image_bytes)
    fname = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{message_id}{ext}"
    path = os.path.join(IMAGE_SAVE_DIR, fname)
    with open(path, "wb") as f:
        f.write(image_bytes)
    return fname


def _reply(reply_token, text):
    with ApiClient(configuration) as api_client:
        MessagingApi(api_client).reply_message(
            ReplyMessageRequest(
                reply_token=reply_token,
                messages=[TextMessage(text=text)]
            )
        )


def _handle_urls(text, urls):
    """每個網址抓 title 存 Excel；URL 以外的文字當備註"""
    note = text
    for u in urls:
        note = note.replace(u, "")
    note = note.strip()

    saved = []
    for u in urls:
        title = url_fetcher.fetch_title(u)
        total = bookmarks_xlsx.save_bookmark(u, title, note)
        saved.append((u, title, total))

    if len(saved) == 1:
        u, title, total = saved[0]
        lines = ["🔖 已存待看清單"]
        if title:
            lines.append(f"標題：{title}")
        if note:
            lines.append(f"備註：{note}")
        lines.append(f"目前共 {total} 筆")
        return "\n".join(lines)

    lines = [f"🔖 已存 {len(saved)} 筆待看清單"]
    for u, title, _ in saved:
        lines.append(f"• {title or u}")
    return "\n".join(lines)


LIST_TODO_KEYWORDS = {"代辦", "待辦", "代辦事項", "待辦事項", "todo", "TODO"}
LIST_SCHEDULE_KEYWORDS = {"行程", "行事曆", "schedule", "行程表"}
LIST_BOOKMARK_KEYWORDS = {"待看", "待看清單", "書籤", "bookmark"}
MONTHLY_REPORT_KEYWORDS = {"月報", "月結", "本月", "本月支出"}
USAGE_KEYWORDS = {"用量", "額度", "推播用量", "usage"}


def _format_bookmark_list():
    items = bookmarks_xlsx.list_bookmarks()
    if not items:
        return "🔖 待看清單空的"
    lines = [f"🔖 待看清單（{len(items)} 筆）"]
    for i, (dt, url, title, note) in enumerate(items, start=1):
        lines.append(f"{i}. {title or url}")
        if title:
            lines.append(f"   {url}")
        if note:
            lines.append(f"   📝 {note}")
    return "\n".join(lines)


def _monthly_report():
    now = datetime.now()
    sheet = now.strftime("%Y-%m")
    try:
        wb = openpyxl.load_workbook(EXCEL_PATH)
    except FileNotFoundError:
        return "❌ 找不到帳本檔"
    if sheet not in wb.sheetnames:
        return f"📅 {sheet} 本月尚無記帳"
    ws = wb[sheet]
    expense = 0
    income = 0
    exp_count = 0
    inc_count = 0
    for row in range(2, ws.max_row + 1):
        amt = ws.cell(row=row, column=3).value
        if not isinstance(amt, (int, float)):
            continue
        if amt < 0:          # 收入以負值存於 C 欄
            income += -amt
            inc_count += 1
        else:
            expense += amt
            exp_count += 1
    net = expense - income

    def _fmt(n):
        return str(int(n)) if n == int(n) else str(n)

    net_line = (f"淨支出：{_fmt(net)} 元" if net >= 0
                else f"結餘：{_fmt(-net)} 元")
    return (f"📅 {sheet} 月報\n"
            f"支出：{_fmt(expense)} 元（{exp_count} 筆）\n"
            f"收入：{_fmt(income)} 元（{inc_count} 筆）\n"
            f"{net_line}")
COMPLETE_RE = re.compile(r"^(?:完成|done)\s*(\d+)?$", re.IGNORECASE)
INCOME_RE = re.compile(r"^收入\s*(\d+(?:\.\d+)?)\s*(.*)$")


def _format_schedule_list():
    items = schedule_xlsx.upcoming()
    if not items:
        return "🗓 沒有未來行程"
    lines = [f"🗓 未來行程（{len(items)} 筆）"]
    cur_date = None
    for d, t, content in items:
        if d != cur_date:
            lines.append(f"\n【{d}】")
            cur_date = d
        lines.append(f"  {t + '  ' if t else ''}{content}")
    return "\n".join(lines)


def _format_todo_list():
    todos = todos_xlsx.list_todos()
    if not todos:
        return "📋 待辦清單空的"
    lines = [f"📋 待辦清單（{len(todos)} 項）"]
    for num, content, _ in todos:
        lines.append(f"{num}. {content}")
    lines.append("\n完成請打「完成 項次」")
    return "\n".join(lines)


def _handle_complete(num_str):
    todos = todos_xlsx.list_todos()
    if not todos:
        return "📋 待辦清單空的，沒東西可完成"

    if num_str is None:
        if len(todos) == 1:
            content, remaining = todos_xlsx.complete_todo(todos[0][0])
            return f"✅ 已完成：{content}\n待辦清單清空"
        return "請指定項次，例如「完成 2」\n\n" + _format_todo_list()

    num = int(num_str)
    content, remaining = todos_xlsx.complete_todo(num)
    if content is None:
        return f"找不到第 {num} 項\n\n" + _format_todo_list()
    tail = f"\n剩 {remaining} 項" if remaining else "\n待辦清單清空"
    return f"✅ 已完成：{content}{tail}"


@handler.add(MessageEvent, message=TextMessageContent)
def handle_message(event):
    text = event.message.text
    user_id = getattr(event.source, "user_id", "") or ""
    if user_id:
        invoices_db.save_user(user_id)

    stripped = text.strip()

    # 含網址 → 存待看清單
    urls = url_fetcher.extract_urls(text)
    if urls:
        _reply(event.reply_token, _handle_urls(text, urls))
        return

    # 列代辦清單
    if stripped in LIST_TODO_KEYWORDS:
        _reply(event.reply_token, _format_todo_list())
        return

    # 列待看清單
    if stripped in LIST_BOOKMARK_KEYWORDS:
        _reply(event.reply_token, _format_bookmark_list())
        return

    # 月報
    if stripped in MONTHLY_REPORT_KEYWORDS:
        _reply(event.reply_token, _monthly_report())
        return

    # 列行程
    if stripped in LIST_SCHEDULE_KEYWORDS:
        _reply(event.reply_token, _format_schedule_list())
        return

    # 推播用量查詢
    if stripped in USAGE_KEYWORDS:
        used, limit = push_monitor.current_usage()
        _reply(event.reply_token,
               f"📊 本月主動推播：{used}/{limit} 則\n"
               f"（行程提醒、中獎通知計入；回覆不計入）")
        return

    # 完成代辦
    m_done = COMPLETE_RE.match(stripped)
    if m_done:
        _reply(event.reply_token, _handle_complete(m_done.group(1)))
        return

    # 收入登記（「收入」開頭）→ 金額以負值存 C 欄
    m_income = INCOME_RE.match(stripped)
    if m_income:
        amount = float(m_income.group(1))
        note = m_income.group(2).strip()
        try:
            date_str = write_to_excel("收入", -amount, note)
            amt_str = str(int(amount)) if amount == int(amount) else str(amount)
            reply = f"✓ {date_str} 收入 {amt_str} 元已記錄"
            if note:
                reply += f"\n備註：{note}"
        except Exception as e:
            reply = f"寫入失敗：{str(e)}"
        _reply(event.reply_token, reply)
        return

    # 行程登記（日期開頭）
    sch = schedule_xlsx.parse_schedule(stripped)
    if sch:
        total = schedule_xlsx.add_event(sch["date"], sch["time"], sch["content"])
        when = sch["date"] + (f" {sch['time']}" if sch["time"] else "")
        reply = (f"🗓 已排行程\n{when}\n{sch['content']}\n"
                 f"當天 00:00 會 LINE 提醒")
        _reply(event.reply_token, reply)
        return

    result = parse_message(text)
    if result is None:
        # 無法辨識意圖 → 歸納為待辦事項
        number, total = todos_xlsx.add_todo(stripped)
        reply = (f"📝 已記為待辦 #{number}\n{stripped}\n"
                 f"目前共 {total} 項\n（完成請打「完成 {number}」）")
    else:
        item, amount, note = result
        try:
            date_str = write_to_excel(item, amount, note)
            amt_str = str(int(amount)) if amount == int(amount) else str(amount)
            if note:
                reply = f"✓ {date_str} {item} {amt_str} 元已記錄\n備註：{note}"
            else:
                reply = f"✓ {date_str} {item} {amt_str} 元已記錄"
        except Exception as e:
            reply = f"寫入失敗：{str(e)}"

    _reply(event.reply_token, reply)


@handler.add(MessageEvent, message=ImageMessageContent)
def handle_image(event):
    user_id = getattr(event.source, "user_id", "") or ""
    if user_id:
        invoices_db.save_user(user_id)

    message_id = event.message.id
    try:
        with ApiClient(configuration) as api_client:
            blob_api = MessagingApiBlob(api_client)
            image_bytes = blob_api.get_message_content(message_id=message_id)
    except Exception as e:
        _reply(event.reply_token, f"下載圖片失敗：{e}")
        return

    parsed_list = qr_parser.parse_invoices(image_bytes)
    if not parsed_list:
        # 非發票圖片 → 存桌面資料夾
        try:
            saved_name = _save_image_to_desktop(image_bytes, message_id)
            _reply(event.reply_token, f"🖼 已存圖片到桌面「LINE圖片」\n檔名：{saved_name}")
        except Exception as e:
            _reply(event.reply_token, f"圖片儲存失敗：{e}")
        return

    new_count = 0
    dup_count = 0
    total_amount = 0
    detail_lines = []

    for parsed in parsed_list:
        saved = invoices_db.save_invoice(
            invoice_no=parsed["invoice_no"],
            invoice_date=parsed["invoice_date"],
            random_code=parsed["random_code"],
            total_amount=parsed["total_amount"],
            seller_id=parsed["seller_id"],
            buyer_id=parsed["buyer_id"],
            raw_left=parsed["raw_left"],
            line_user_id=user_id,
        )
        if saved:
            new_count += 1
            total_amount += parsed["total_amount"]
            detail_lines.append(f"✓ {parsed['invoice_no']}  {parsed['invoice_date']}  {parsed['total_amount']} 元")
        else:
            dup_count += 1
            detail_lines.append(f"⚠ {parsed['invoice_no']}  已收過")

    if len(parsed_list) == 1:
        if new_count == 1:
            p = parsed_list[0]
            reply = (f"📄 發票已存\n"
                     f"號碼：{p['invoice_no']}\n"
                     f"日期：{p['invoice_date']}\n"
                     f"金額：{p['total_amount']} 元\n"
                     f"開獎日會自動通知中獎結果")
        else:
            p = parsed_list[0]
            reply = f"⚠ 發票 {p['invoice_no']} 之前已收過\n金額 {p['total_amount']} 元 / 日期 {p['invoice_date']}"
    else:
        header = f"📄 偵測到 {len(parsed_list)} 張發票"
        if new_count:
            header += f"\n新增 {new_count} 張，共 {total_amount} 元"
        if dup_count:
            header += f"\n重複 {dup_count} 張（已略過）"
        reply = header + "\n\n" + "\n".join(detail_lines)

    _reply(event.reply_token, reply)


if __name__ == "__main__":
    from config import PORT
    print(f"LINE 記帳 Bot 啟動中，port {PORT}...")
    app.run(host="0.0.0.0", port=PORT, threaded=True)
