"""
對獎流程:
1. 抓 https://invoice.etax.nat.gov.tw/lastNumber.html 解析當期中獎號碼
2. 比對 SQLite 中該期間內未對獎的發票
3. 中獎發票用 LINE push 通知，並標記 notified

獎金結構 (一般獎)：
  特別獎: 1000 萬 (8 碼全中)
  特獎:   200 萬 (8 碼全中)
  頭獎:   20 萬 (8 碼全中, 共 3 組)
  二獎:   4 萬   (末 7 碼)
  三獎:   1 萬   (末 6 碼)
  四獎:   4000   (末 5 碼)
  五獎:   1000   (末 4 碼)
  六獎:   200    (末 3 碼)
增開六獎: 200    (3 碼)
"""
import re
import logging
import sys
from logging.handlers import RotatingFileHandler
from datetime import datetime
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

from config import CHANNEL_ACCESS_TOKEN, PRIZE_LOG_PATH
import invoices_db


logger = logging.getLogger("prize")
logger.setLevel(logging.INFO)
_fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
_fh = RotatingFileHandler(PRIZE_LOG_PATH, maxBytes=2*1024*1024, backupCount=2, encoding="utf-8")
_fh.setFormatter(_fmt)
logger.addHandler(_fh)
logger.addHandler(logging.StreamHandler(sys.stdout))


INDEX_URL = "https://invoice.etax.nat.gov.tw/index.html"
LAST_NUMBER_URL = "https://invoice.etax.nat.gov.tw/lastNumber.html"

PRIZE_AMOUNTS = {
    "特別獎": 10_000_000,
    "特獎":   2_000_000,
    "頭獎":   200_000,
    "二獎":   40_000,
    "三獎":   10_000,
    "四獎":   4_000,
    "五獎":   1_000,
    "六獎":   200,
    "增開六獎": 200,
}


def _extract_section(html, keyword):
    """從 HTML 中抓出某獎別 td 內容"""
    pattern = rf"{keyword}</td>\s*<td[^>]*>(.*?)</td>"
    m = re.search(pattern, html, re.DOTALL)
    return m.group(1) if m else ""


def fetch_winning_numbers():
    """爬當期中獎號碼"""
    r = requests.get(INDEX_URL, timeout=15, verify=False,
                     headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    r.encoding = "utf-8"
    html = r.text

    # 期數: 115年03-04月
    m = re.search(r"(\d{2,3})年(\d{1,2})[-－~至]+(\d{1,2})月.*?中獎號碼", html)
    if not m:
        raise ValueError("無法解析期數")
    yyy = int(m.group(1))
    start_m = int(m.group(2))
    end_m = int(m.group(3))
    greg = yyy + 1911

    import calendar
    last_day = calendar.monthrange(greg, end_m)[1]
    period = f"{yyy:03d}{start_m:02d}"
    period_start = f"{greg:04d}-{start_m:02d}-01"
    period_end = f"{greg:04d}-{end_m:02d}-{last_day:02d}"

    def _eight_digit(section):
        """抓單個 8 位數（無論是否被 span 拆開）"""
        digits = re.sub(r"<[^>]+>|\s", "", section)
        m = re.search(r"\d{8}", digits)
        return m.group(0) if m else None

    def _three_digit(section):
        digits = re.sub(r"<[^>]+>|\s", "", section)
        m = re.search(r"\d{3}", digits)
        return m.group(0) if m else None

    special = _eight_digit(_extract_section(html, "特別獎"))
    grand = _eight_digit(_extract_section(html, "特獎"))

    # 頭獎: section 中有多個 <p>...</p>，每個 <p> 是一組 8 位
    head_section = _extract_section(html, "頭獎")
    p_blocks = re.findall(r"<p[^>]*>(.*?)</p>", head_section, re.DOTALL)
    first_list = []
    for p in p_blocks:
        n = _eight_digit(p)
        if n and len(n) == 8 and n not in first_list:
            first_list.append(n)
    first_list = first_list[:3]

    # 增開六獎（可能沒有）
    extra_section = _extract_section(html, "增開六獎")
    extra_three = []
    if extra_section:
        for p in re.findall(r"<p[^>]*>(.*?)</p>", extra_section, re.DOTALL):
            n = _three_digit(p)
            if n and n not in extra_three:
                extra_three.append(n)

    if not (special and grand and len(first_list) >= 1):
        raise ValueError(f"中獎號碼解析不全 special={special} grand={grand} first={first_list}")

    return {
        "period": period,
        "period_label": f"{yyy}年{start_m:02d}-{end_m:02d}月",
        "period_start": period_start,
        "period_end": period_end,
        "special": special,
        "grand": grand,
        "first": first_list,
        "extra_six": extra_three,
    }


def check_prize(invoice_no_full, winning):
    """比對單張發票，回傳 (獎別, 獎金) 或 (None, 0)"""
    inv_8 = invoice_no_full[-8:]
    inv_3 = invoice_no_full[-3:]

    if inv_8 == winning["special"]:
        return "特別獎", PRIZE_AMOUNTS["特別獎"]
    if inv_8 == winning["grand"]:
        return "特獎", PRIZE_AMOUNTS["特獎"]
    for f in winning["first"]:
        if inv_8 == f:
            return "頭獎", PRIZE_AMOUNTS["頭獎"]
        if inv_8[-7:] == f[-7:]:
            return "二獎", PRIZE_AMOUNTS["二獎"]
        if inv_8[-6:] == f[-6:]:
            return "三獎", PRIZE_AMOUNTS["三獎"]
        if inv_8[-5:] == f[-5:]:
            return "四獎", PRIZE_AMOUNTS["四獎"]
        if inv_8[-4:] == f[-4:]:
            return "五獎", PRIZE_AMOUNTS["五獎"]
        if inv_8[-3:] == f[-3:]:
            return "六獎", PRIZE_AMOUNTS["六獎"]
    for e in winning["extra_six"]:
        if inv_3 == e:
            return "增開六獎", PRIZE_AMOUNTS["增開六獎"]
    return None, 0


def push_line(user_id, text):
    import push_monitor
    ok = push_monitor.send_push(user_id, text)
    if not ok:
        logger.error(f"push 失敗 {user_id}")
    return ok


def run():
    logger.info("=" * 50)
    logger.info("開獎對獎開始")
    invoices_db.init_db()

    try:
        winning = fetch_winning_numbers()
    except Exception as e:
        logger.exception(f"抓中獎號碼失敗: {e}")
        return

    logger.info(f"期數: {winning['period_label']}  特別: {winning['special']}  特: {winning['grand']}  頭: {winning['first']}")

    pending = invoices_db.pending_invoices(winning["period_start"], winning["period_end"])
    logger.info(f"待對獎: {len(pending)} 張")

    user_winnings = {}  # user_id -> list of (inv_no, tier, amount)
    total_won = 0

    for inv in pending:
        tier, amount = check_prize(inv["invoice_no"], winning)
        invoices_db.mark_checked(inv["invoice_no"], winning["period"], amount, tier or "")
        if amount > 0:
            uid = inv["line_user_id"]
            user_winnings.setdefault(uid, []).append((inv["invoice_no"], tier, amount, inv["total_amount"]))
            total_won += amount
            logger.info(f"中獎: {inv['invoice_no']} {tier} {amount}")

    if not user_winnings:
        # 對給每個 user 一句通知
        for uid in invoices_db.all_user_ids():
            if uid:
                push_line(uid, f"📊 {winning['period_label']} 對獎完成\n本期共 {len(pending)} 張發票，無中獎 😢")
    else:
        for uid, wins in user_winnings.items():
            if not uid:
                continue
            lines = [f"🎉 {winning['period_label']} 中獎通知"]
            lines.append(f"共 {len(wins)} 張中獎，總獎金 {sum(w[2] for w in wins):,} 元")
            lines.append("")
            for inv_no, tier, amount, total in wins:
                lines.append(f"• {inv_no}  {tier}  {amount:,} 元 (消費 {total} 元)")
            push_line(uid, "\n".join(lines))

    logger.info(f"完成，總獎金 {total_won}")


if __name__ == "__main__":
    run()
