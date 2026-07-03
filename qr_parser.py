"""
解析電子發票 QR Code
規格參考: 財政部「電子發票 QR Code 應用規範」
左 QR Code (前綴無):
  [0:10]  發票字軌 (AB12345678)
  [10:17] 民國年月日 (YYYMMDD)
  [17:21] 隨機碼 (4 位)
  [21:29] 銷售額 hex (8 位, 不含稅)
  [29:37] 總計金額 hex (8 位)
  [37:45] 買方統編 (8 位, 不足補 0)
  [45:53] 賣方統編 (8 位)
  [53:77] 加密驗證 (24 位)
  [77]    保留字元 (:)
  之後:   品項數量, 總品項數, 編碼, 品項...
右 QR Code: 前綴 "**" + 品項描述 (本程式不解析)
"""
import io
import re
import zxingcpp
from PIL import Image


INVOICE_NO_RE = re.compile(r"^[A-Z]{2}\d{8}$")


def decode_qr(image_bytes):
    """解圖片所有 QR Code，回傳 list[str]"""
    img = Image.open(io.BytesIO(image_bytes))
    if img.mode != "RGB":
        img = img.convert("RGB")
    results = zxingcpp.read_barcodes(img)
    return [r.text for r in results if r.text]


def parse_left_qr(text):
    """解左 QR，回傳 dict 或 None"""
    if len(text) < 77:
        return None
    invoice_no = text[0:10]
    if not INVOICE_NO_RE.match(invoice_no):
        return None
    try:
        roc_date = text[10:17]
        random_code = text[17:21]
        sales_amount_hex = text[21:29]
        total_amount_hex = text[29:37]
        buyer_id = text[37:45].lstrip("0")
        seller_id = text[45:53].lstrip("0")
    except IndexError:
        return None

    if not re.match(r"^\d{7}$", roc_date):
        return None
    if not re.match(r"^[0-9A-Fa-f]{8}$", total_amount_hex):
        return None
    if not re.match(r"^\d{4}$", random_code):
        return None

    try:
        total = int(total_amount_hex, 16)
    except ValueError:
        return None

    yyy = int(roc_date[0:3])
    mm = int(roc_date[3:5])
    dd = int(roc_date[5:7])
    gregorian_year = yyy + 1911
    if mm < 1 or mm > 12 or dd < 1 or dd > 31:
        return None
    invoice_date = f"{gregorian_year:04d}-{mm:02d}-{dd:02d}"

    return {
        "invoice_no": invoice_no,
        "invoice_date": invoice_date,
        "random_code": random_code,
        "total_amount": total,
        "buyer_id": buyer_id,
        "seller_id": seller_id,
        "raw_left": text,
    }


def parse_invoices(image_bytes):
    """解一張圖片中所有發票，回傳 list[dict]。
    自動忽略右 QR (以 ** 開頭) 和非發票 QR，並去重複"""
    texts = decode_qr(image_bytes)
    seen = set()
    results = []
    for t in texts:
        if t.startswith("**"):
            continue
        parsed = parse_left_qr(t)
        if parsed and parsed["invoice_no"] not in seen:
            seen.add(parsed["invoice_no"])
            results.append(parsed)
    return results


def parse_invoice(image_bytes):
    """單張版相容介面"""
    results = parse_invoices(image_bytes)
    return results[0] if results else None


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python qr_parser.py <image>")
        sys.exit(1)
    with open(sys.argv[1], "rb") as f:
        data = f.read()
    print("解碼結果:", decode_qr(data))
    print("發票:", parse_invoice(data))
