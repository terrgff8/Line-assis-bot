"""
Background launcher:
1. 開啟 Flask (執行緒)
2. 開啟 cloudflared (subprocess)
3. 解析 cloudflared stdout 取得 trycloudflare URL
4. 自動呼叫 LINE API 更新 webhook endpoint
5. 整個過程無視窗 (用 pythonw.exe 跑)
"""
import subprocess
import threading
import time
import re
import sys
import os
import requests
import logging
from logging.handlers import RotatingFileHandler

from config import CHANNEL_ACCESS_TOKEN, PORT, LOG_PATH, CLOUDFLARED_PATH
from line_bot import app

logger = logging.getLogger("launcher")
logger.setLevel(logging.INFO)
fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
fh = RotatingFileHandler(LOG_PATH, maxBytes=2*1024*1024, backupCount=2, encoding="utf-8")
fh.setFormatter(fmt)
logger.addHandler(fh)

URL_PATTERN = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def run_flask():
    logger.info(f"Flask 啟動 port {PORT}")
    try:
        app.run(host="0.0.0.0", port=PORT, threaded=True, use_reloader=False)
    except Exception as e:
        logger.exception(f"Flask 死了: {e}")


def wait_for_url_alive(url, max_wait=60):
    """等 cloudflared URL 真正可達 (LINE 會驗 URL 才接受 update)"""
    health = f"{url}/health"
    start = time.time()
    while time.time() - start < max_wait:
        try:
            r = requests.get(health, timeout=5)
            if r.status_code == 200:
                logger.info(f"URL 已可達: {health}")
                return True
        except Exception:
            pass
        time.sleep(3)
    logger.error(f"URL 等待逾時 ({max_wait}s)")
    return False


def update_line_webhook(url, retries=3):
    endpoint = f"{url}/callback"
    for attempt in range(1, retries + 1):
        try:
            r = requests.put(
                "https://api.line.me/v2/bot/channel/webhook/endpoint",
                headers={
                    "Authorization": f"Bearer {CHANNEL_ACCESS_TOKEN}",
                    "Content-Type": "application/json",
                },
                json={"endpoint": endpoint},
                timeout=10,
            )
            if r.status_code == 200:
                logger.info(f"LINE webhook 已更新: {endpoint}")
                return True
            logger.warning(f"更新失敗 (嘗試 {attempt}/{retries}): {r.status_code} {r.text}")
        except Exception as e:
            logger.warning(f"更新例外 (嘗試 {attempt}/{retries}): {e}")
        time.sleep(5)
    logger.error(f"更新 webhook 終止失敗: {endpoint}")
    return False


def verify_webhook():
    try:
        r = requests.post(
            "https://api.line.me/v2/bot/channel/webhook/test",
            headers={
                "Authorization": f"Bearer {CHANNEL_ACCESS_TOKEN}",
                "Content-Type": "application/json",
            },
            timeout=15,
        )
        logger.info(f"Webhook 驗證: {r.status_code} {r.text[:200]}")
    except Exception as e:
        logger.warning(f"驗證失敗: {e}")


def run_cloudflared():
    CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
    while True:
        logger.info("啟動 cloudflared...")
        try:
            proc = subprocess.Popen(
                [CLOUDFLARED_PATH, "tunnel", "--url", f"http://127.0.0.1:{PORT}",
                 "--protocol", "http2"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                creationflags=CREATE_NO_WINDOW,
            )
        except FileNotFoundError:
            logger.error("找不到 cloudflared.exe — 請確認已安裝且在 PATH 中")
            time.sleep(30)
            continue

        url_found = False
        for line in proc.stdout:
            line = line.rstrip()
            if not url_found:
                m = URL_PATTERN.search(line)
                if m:
                    url = m.group(0)
                    logger.info(f"取得 URL: {url}")
                    url_found = True
                    if wait_for_url_alive(url):
                        if update_line_webhook(url):
                            time.sleep(2)
                            verify_webhook()
            if "ERR" in line or "error" in line.lower():
                logger.warning(f"cloudflared: {line}")

        logger.error(f"cloudflared 退出 code={proc.wait()}，10 秒後重啟")
        time.sleep(10)


def main():
    logger.info("=" * 50)
    logger.info("Launcher 啟動")

    try:
        from monthly_sheet import ensure_current_month_sheet
        created, name = ensure_current_month_sheet()
        if created:
            logger.info(f"已補建當月工作表: {name}")
    except Exception as e:
        logger.exception(f"建立月表失敗: {e}")

    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()

    time.sleep(3)

    run_cloudflared()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        logger.exception(f"主程式崩潰: {e}")
        sys.exit(1)
