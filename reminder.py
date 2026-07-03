"""每天 00:00 由 Task Scheduler 執行：
撈今天行程 → LINE push 提醒 → 標記已提醒。
Task: ScheduleReminder (daily 00:00)
"""
import sys
import logging
from logging.handlers import RotatingFileHandler
from datetime import date

from config import PRIZE_LOG_PATH
import schedule_xlsx
import invoices_db


logger = logging.getLogger("reminder")
logger.setLevel(logging.INFO)
_fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
_fh = RotatingFileHandler(PRIZE_LOG_PATH, maxBytes=2*1024*1024, backupCount=2, encoding="utf-8")
_fh.setFormatter(_fmt)
logger.addHandler(_fh)
logger.addHandler(logging.StreamHandler(sys.stdout))


def push_line(user_id, text):
    import push_monitor
    ok = push_monitor.send_push(user_id, text)
    if not ok:
        logger.error(f"push 失敗 {user_id}")
    return ok


def run():
    logger.info("=" * 40)
    today = date.today().isoformat()
    logger.info(f"行程提醒檢查 {today}")

    events = schedule_xlsx.todays_events(today)
    if not events:
        logger.info("今天無行程")
        return

    lines = [f"⏰ 今日行程提醒（{today}）"]
    for _, time_str, content in sorted(events, key=lambda x: x[1] or "99:99"):
        if time_str:
            lines.append(f"• {time_str}  {content}")
        else:
            lines.append(f"• {content}")
    msg = "\n".join(lines)

    user_ids = invoices_db.all_user_ids()
    sent = False
    for uid in user_ids:
        if uid and push_line(uid, msg):
            sent = True

    if sent:
        schedule_xlsx.mark_reminded([e[0] for e in events])
        logger.info(f"已提醒 {len(events)} 筆")
    else:
        logger.error("推播失敗，不標記，下次重試")


if __name__ == "__main__":
    run()
