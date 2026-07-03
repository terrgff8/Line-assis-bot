import sqlite3
from contextlib import contextmanager
from datetime import datetime
from config import INVOICE_DB_PATH


@contextmanager
def conn():
    c = sqlite3.connect(INVOICE_DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init_db():
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS invoices (
            invoice_no TEXT PRIMARY KEY,
            invoice_date TEXT NOT NULL,
            random_code TEXT NOT NULL,
            total_amount INTEGER NOT NULL,
            seller_id TEXT,
            buyer_id TEXT,
            raw_left TEXT,
            line_user_id TEXT,
            created_at TEXT NOT NULL,
            checked_period TEXT,
            prize_amount INTEGER DEFAULT 0,
            prize_tier TEXT,
            notified INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS line_users (
            user_id TEXT PRIMARY KEY,
            first_seen TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_period ON invoices(invoice_date);
        CREATE INDEX IF NOT EXISTS idx_notified ON invoices(notified);

        CREATE TABLE IF NOT EXISTS push_usage (
            month TEXT PRIMARY KEY,
            count INTEGER DEFAULT 0,
            warned INTEGER DEFAULT 0
        );
        """)


def get_push_count(month):
    with conn() as c:
        row = c.execute("SELECT count FROM push_usage WHERE month = ?", (month,)).fetchone()
        return row["count"] if row else 0


def increment_push(month):
    with conn() as c:
        c.execute("""
            INSERT INTO push_usage (month, count) VALUES (?, 1)
            ON CONFLICT(month) DO UPDATE SET count = count + 1
        """, (month,))


def is_push_warned(month):
    with conn() as c:
        row = c.execute("SELECT warned FROM push_usage WHERE month = ?", (month,)).fetchone()
        return bool(row["warned"]) if row else False


def mark_push_warned(month):
    with conn() as c:
        c.execute("""
            INSERT INTO push_usage (month, count, warned) VALUES (?, 0, 1)
            ON CONFLICT(month) DO UPDATE SET warned = 1
        """, (month,))


def save_invoice(invoice_no, invoice_date, random_code, total_amount,
                 seller_id="", buyer_id="", raw_left="", line_user_id=""):
    with conn() as c:
        try:
            c.execute("""
                INSERT INTO invoices
                (invoice_no, invoice_date, random_code, total_amount,
                 seller_id, buyer_id, raw_left, line_user_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (invoice_no, invoice_date, random_code, total_amount,
                  seller_id, buyer_id, raw_left, line_user_id,
                  datetime.now().isoformat(timespec="seconds")))
            return True
        except sqlite3.IntegrityError:
            return False


def save_user(user_id):
    with conn() as c:
        c.execute("""
            INSERT OR IGNORE INTO line_users (user_id, first_seen)
            VALUES (?, ?)
        """, (user_id, datetime.now().isoformat(timespec="seconds")))


def all_user_ids():
    with conn() as c:
        rows = c.execute("SELECT user_id FROM line_users").fetchall()
        return [r["user_id"] for r in rows]


def pending_invoices(period_start, period_end):
    """撈期數內未對獎發票"""
    with conn() as c:
        rows = c.execute("""
            SELECT * FROM invoices
            WHERE invoice_date >= ? AND invoice_date <= ?
              AND notified = 0
        """, (period_start, period_end)).fetchall()
        return [dict(r) for r in rows]


def mark_checked(invoice_no, period, prize_amount, prize_tier):
    with conn() as c:
        c.execute("""
            UPDATE invoices
            SET checked_period = ?, prize_amount = ?, prize_tier = ?, notified = 1
            WHERE invoice_no = ?
        """, (period, prize_amount, prize_tier, invoice_no))


def stats():
    with conn() as c:
        total = c.execute("SELECT COUNT(*) AS n FROM invoices").fetchone()["n"]
        won = c.execute("SELECT COUNT(*) AS n, COALESCE(SUM(prize_amount),0) AS s "
                        "FROM invoices WHERE prize_amount > 0").fetchone()
        return {"total": total, "won_count": won["n"], "won_total": won["s"]}


if __name__ == "__main__":
    init_db()
    print(f"DB 初始化完成: {INVOICE_DB_PATH}")
    print(stats())
