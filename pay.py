"""پرداخت: زرین‌پال (درگاه با تأیید خودکار) و کیف پول بله (فاکتور)"""
import base64
import hashlib
import hmac
import json
import re
import threading
import time

import requests

FA = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


# ---------- قیمت و توکن امضاشده (جلوگیری از دستکاری مبلغ) ----------
def to_toman(price_text):
    s = (price_text or "").translate(FA)
    digits = re.sub(r"\D", "", (re.search(r"[\d,٬،]+", s) or [""])[0] if re.search(r"[\d,٬،]+", s) else "")
    if not digits:
        return 0
    n = int(digits)
    return n // 10 if "ریال" in s else n


def make_token(secret, url, title, toman):
    raw = json.dumps({"u": url, "t": title[:60], "a": int(toman)}, ensure_ascii=False,
                     separators=(",", ":"))
    b = base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")
    sig = hmac.new(secret.encode(), b.encode(), hashlib.sha256).hexdigest()[:20]
    return f"{b}.{sig}"


def read_token(secret, token):
    try:
        b, sig = token.rsplit(".", 1)
        good = hmac.new(secret.encode(), b.encode(), hashlib.sha256).hexdigest()[:20]
        if not hmac.compare_digest(sig, good):
            return None
        return json.loads(base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)).decode())
    except Exception:
        return None


# ---------- ذخیرهٔ ساده ----------
_lock = threading.Lock()


def kv_get(file, key, default=None):
    try:
        return json.load(open(file, encoding="utf-8")).get(key, default)
    except Exception:
        return default


def kv_set(file, key, val):
    with _lock:
        try:
            d = json.load(open(file, encoding="utf-8"))
        except Exception:
            d = {}
        d[key] = val
        json.dump(d, open(file, "w", encoding="utf-8"), ensure_ascii=False)


# ---------- زرین‌پال ----------
def _zbase(sandbox):
    return ("https://sandbox.zarinpal.com" if sandbox else "https://payment.zarinpal.com")


def zarin_request(merchant, rial, callback, desc, sandbox=False, mobile=""):
    body = {"merchant_id": merchant, "amount": int(rial), "callback_url": callback,
            "description": desc}
    if mobile:
        body["metadata"] = {"mobile": mobile}
    try:
        j = requests.post(_zbase(sandbox) + "/pg/v4/payment/request.json", json=body,
                          headers={"accept": "application/json"}, timeout=30).json()
    except Exception as e:
        return None, f"خطای ارتباط با زرین‌پال: {e}"
    data = j.get("data")
    if isinstance(data, dict) and data.get("code") == 100:
        return data["authority"], ""
    return None, f"زرین‌پال: {j.get('errors')}"


def zarin_startpay(authority, sandbox=False):
    return f"{_zbase(sandbox)}/pg/StartPay/{authority}"


def zarin_verify(merchant, rial, authority, sandbox=False):
    try:
        j = requests.post(_zbase(sandbox) + "/pg/v4/payment/verify.json",
                          json={"merchant_id": merchant, "amount": int(rial), "authority": authority},
                          headers={"accept": "application/json"}, timeout=30).json()
    except Exception as e:
        return False, "", 0, str(e)
    data = j.get("data")
    if isinstance(data, dict) and data.get("code") in (100, 101):
        return True, data.get("ref_id", ""), data["code"], ""
    return False, "", 0, str(j.get("errors"))


# ---------- کیف پول بله ----------
def bale_invoice_link(bot_token, provider_token, title, desc, rial, payload):
    try:
        r = requests.post(
            f"https://tapi.bale.ai/bot{bot_token}/createInvoiceLink",
            data={"title": title[:60], "description": desc[:250], "payload": payload,
                  "provider_token": provider_token,
                  "prices": json.dumps([{"label": title[:30], "amount": int(rial)}])},
            timeout=30).json()
    except Exception as e:
        return "", str(e)
    if r.get("ok") and isinstance(r.get("result"), str):
        return r["result"], ""
    return "", str(r)[:200]


def start_listener(bot_token, admin_id, products_file="products.json"):
    """پاسخ به pre_checkout_query (ظرف ۱۰ ثانیه) و اطلاع به ادمین از پرداخت موفق.
    فقط تا وقتی برنامه روشن است کار می‌کند."""
    api = f"https://tapi.bale.ai/bot{bot_token}"

    def notify(text):
        try:
            requests.post(api + "/sendMessage", data={"chat_id": admin_id, "text": text}, timeout=30)
        except Exception:
            pass

    def run():
        offset = 0
        while True:
            try:
                r = requests.get(api + "/getUpdates", params={"offset": offset, "timeout": 25},
                                 timeout=40).json()
                for u in r.get("result", []):
                    offset = u["update_id"] + 1
                    q = u.get("pre_checkout_query")
                    if q:
                        requests.post(api + "/answerPreCheckoutQuery",
                                      data={"pre_checkout_query_id": q["id"], "ok": "true"}, timeout=30)
                    sp = (u.get("message") or {}).get("successful_payment")
                    if sp:
                        pr = kv_get(products_file, sp.get("invoice_payload", ""), {}) or {}
                        who = (u["message"].get("from") or {})
                        notify("✅ پرداخت موفق با کیف پول بله\n"
                               f"محصول: {pr.get('title', sp.get('invoice_payload'))}\n"
                               f"مبلغ (ریال): {sp.get('total_amount')}\n"
                               f"خریدار: {who.get('first_name', '')} (آیدی {who.get('id')})")
            except Exception:
                time.sleep(5)

    threading.Thread(target=run, daemon=True).start()
