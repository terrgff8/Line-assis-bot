"""集中所有 LINE 主動推播 (push)，計數 + 接近上限警告。
LINE 免費版每月 push 上限 200 則。reply 不計入。
"""
from datetime import datetime
import requests

from config import CHANNEL_ACCESS_TOKEN, PUSH_LIMIT, PUSH_WARN_THRESHOLD
import invoices_db

invoices_db.init_db()


def _month():
    return datetime.now().strftime("%Y-%m")


def current_usage():
    """回傳 (本月已用, 上限)"""
    return invoices_db.get_push_count(_month()), PUSH_LIMIT


def send_push(user_id, text):
    """送出 push 並計數。接近上限時自動在訊息尾附警告。
    回傳 True/False"""
    month = _month()
    count = invoices_db.get_push_count(month)
    predicted = count + 1

    warn_needed = predicted >= PUSH_WARN_THRESHOLD and not invoices_db.is_push_warned(month)
    if warn_needed:
        text = text + (f"\n\n⚠️ 本月推播將達 {predicted}/{PUSH_LIMIT} 則"
                       f"\n接近 LINE 免費上限，超過會停止主動提醒")

    try:
        r = requests.post(
            "https://api.line.me/v2/bot/message/push",
            headers={
                "Authorization": f"Bearer {CHANNEL_ACCESS_TOKEN}",
                "Content-Type": "application/json",
            },
            json={"to": user_id, "messages": [{"type": "text", "text": text}]},
            timeout=10,
        )
        ok = r.status_code == 200
    except Exception:
        ok = False

    if ok:
        invoices_db.increment_push(month)
        if warn_needed:
            invoices_db.mark_push_warned(month)
    return ok


if __name__ == "__main__":
    used, limit = current_usage()
    print(f"本月 push: {used}/{limit}")
