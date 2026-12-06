"""
ربات مدیریت در بله: لینک محصول را به ربات بفرستید، خودش پست می‌کند.
باید کنار post_product_v2.py اجرا شود (روی سرور/هاست).

نمونه پیام‌ها به ربات (نام محل انتشار را در پیام بنویسید):
  لینک                  ← پست آماده را در همین چت برایتان می‌فرستد
  لینک بله              ← در کانال بله منتشر می‌شود
  لینک ایتا             ← در کانال ایتا منتشر می‌شود
  لینک بله ایتا         ← در هر دو منتشر می‌شود
  لینک بله ایتا 18:30   ← ساعت ۱۸:۳۰ در هر دو
  (پایین‌تر نمونه‌های زمان:)
  https://paradisefilter.ir/...              ← همین الان
  https://paradisefilter.ir/... +30          ← ۳۰ دقیقه بعد
  https://paradisefilter.ir/... 18:30        ← امروز (یا فردا اگر گذشته) ساعت ۱۸:۳۰
  https://paradisefilter.ir/... فردا 10:00   ← فردا ساعت ۱۰
  https://paradisefilter.ir/... 2026-12-10 09:00
دستورها: /id  /list  /cancel 3  /preview لینک
"""
import datetime as dt
import json
import os
import re
import threading
import time

import requests

import post_product_v2 as pp

ADMIN_IDS = [int(x) for x in os.environ.get("ADMIN_IDS", "").split(",") if x.strip()]          # آیدی عددی خودتان؛ با دستور /id در ربات می‌گیرید
QUEUE_FILE = "queue.json"

# محل‌های انتشار: نام (همان که در پیام می‌نویسید) ← (پیام‌رسان، آیدی کانال)
# هر کانال دیگری را هم می‌توانید اینجا اضافه کنید.
DESTINATIONS = {
    "بله": ("bale", pp.BALE_CHAT_ID),
    "ایتا": ("eitaa", pp.EITAA_CHAT_ID),
    # "گروه": ("bale", "@آیدی_گروه"),
}

try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("Asia/Tehran")
except Exception:
    TZ = dt.timezone(dt.timedelta(hours=3, minutes=30))

lock = threading.Lock()
FA = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def now():
    return dt.datetime.now(TZ)


def load_q():
    try:
        return json.load(open(QUEUE_FILE, encoding="utf-8"))
    except Exception:
        return []


def save_q(q):
    json.dump(q, open(QUEUE_FILE, "w", encoding="utf-8"), ensure_ascii=False)


def say(chat_id, text):
    pp.bale_call("sendMessage", {"chat_id": chat_id, "text": text[:3900]})


def parse_when(rest):
    rest = rest.translate(FA)
    m = re.search(r"\+\s*(\d+)\s*(h|س)?", rest)
    if m:
        n = int(m.group(1))
        return now() + (dt.timedelta(hours=n) if m.group(2) else dt.timedelta(minutes=n))
    t = re.search(r"(\d{1,2}):(\d{2})", rest)
    if not t:
        return now()
    d = re.search(r"(\d{4})-(\d{2})-(\d{2})", rest)
    base = now().replace(hour=int(t.group(1)), minute=int(t.group(2)), second=0, microsecond=0)
    if d:
        base = base.replace(year=int(d.group(1)), month=int(d.group(2)), day=int(d.group(3)))
    elif "فردا" in rest:
        base += dt.timedelta(days=1)
    elif base < now():
        base += dt.timedelta(days=1)
    return base


def publish(url, dest, chat):
    p = pp.parse_product(url)
    if not p["title"]:
        return "عنوان محصول پیدا نشد."
    imgs = pp.download(p["images"])
    if not dest:  # محل انتشار نگفته‌اید: پست آماده را همین‌جا برای خودتان می‌فرستد
        pp.send_bale(p, imgs, chat_id=chat)
        return f"«{p['title']}»\nپست آماده برایتان فرستاده شد (فوروارد کنید)."
    out = [f"«{p['title']}»"]
    for name in dest:
        kind, cid = DESTINATIONS[name]
        ok, _ = (pp.send_bale if kind == "bale" else pp.send_eitaa)(p, imgs, chat_id=cid)
        out.append(f"{name}: {'✅' if ok else '❌'}")
    return "\n".join(out)


def process_due():
    with lock:
        q = load_q()
        due = [i for i in q if not i["done"] and i["when"] <= now().timestamp()]
        for i in due:
            i["done"] = True
        save_q(q)
    for i in due:
        try:
            res = publish(i["url"], i.get("dest", []), i["chat"])
        except Exception as e:
            res = f"خطا: {e}"
        say(i["chat"], f"#{i['id']} ارسال شد:\n{res}")


def worker():
    while True:
        try:
            process_due()
        except Exception as e:
            print("worker error:", e)
        time.sleep(20)


def handle(msg):
    chat = msg["chat"]["id"]
    uid = msg.get("from", {}).get("id")
    text = (msg.get("text") or "").strip()
    if text.startswith("/id"):
        return say(chat, f"آیدی عددی شما: {uid}")
    if uid not in ADMIN_IDS:
        return say(chat, "دسترسی ندارید.")
    if text.startswith("/list"):
        q = [i for i in load_q() if not i["done"]]
        if not q:
            return say(chat, "صف خالی است.")
        return say(chat, "\n".join(
            f"#{i['id']} {dt.datetime.fromtimestamp(i['when'], TZ):%Y-%m-%d %H:%M} {i['url']}" for i in q))
    if text.startswith("/cancel"):
        n = re.search(r"\d+", text.translate(FA))
        with lock:
            q = load_q()
            for i in q:
                if n and i["id"] == int(n.group()):
                    i["done"] = True
            save_q(q)
        return say(chat, "لغو شد.")
    u = re.search(r"https?://\S+", text)
    if not u:
        return say(chat, "لینک محصول را بفرستید (می‌توانید زمان هم بنویسید، مثلاً 18:30 یا +30).")
    url = u.group()
    if text.startswith("/preview"):
        return say(chat, pp.full_text(pp.parse_product(url)))
    rest = text.replace(url, "")
    dest = [n for n in DESTINATIONS if n in rest]
    when = parse_when(rest)
    with lock:
        q = load_q()
        nid = max([i["id"] for i in q] + [0]) + 1
        q.append({"id": nid, "url": url, "when": when.timestamp(), "chat": chat, "dest": dest, "done": False})
        save_q(q)
    where = "، ".join(dest) if dest else "همین چت (پست آماده)"
    say(chat, f"✅ #{nid} در صف قرار گرفت\nمحل انتشار: {where}\nزمان: {when:%Y-%m-%d %H:%M}")


def run_once():
    """برای GitHub Actions: یک بار پیام‌های جدید را بخوان، صف را اجرا کن و خارج شو."""
    r = requests.get(f"https://tapi.bale.ai/bot{pp.BALE_TOKEN}/getUpdates",
                     params={"timeout": 0}, timeout=40).json()
    last = 0
    for u in r.get("result", []):
        last = u["update_id"]
        if "message" in u:
            try:
                handle(u["message"])
            except Exception as e:
                say(u["message"]["chat"]["id"], f"خطا: {e}")
    if last:  # تأیید دریافت تا دوباره خوانده نشوند
        requests.get(f"https://tapi.bale.ai/bot{pp.BALE_TOKEN}/getUpdates",
                     params={"offset": last + 1, "timeout": 0}, timeout=40)
    process_due()


def main():
    import sys
    if "--once" in sys.argv:
        return run_once()
    threading.Thread(target=worker, daemon=True).start()
    offset = 0
    print("ربات روشن شد.")
    while True:
        try:
            r = requests.get(
                f"https://tapi.bale.ai/bot{pp.BALE_TOKEN}/getUpdates",
                params={"offset": offset, "timeout": 25}, timeout=40).json()
            for u in r.get("result", []):
                offset = u["update_id"] + 1
                if "message" in u:
                    try:
                        handle(u["message"])
                    except Exception as e:
                        say(u["message"]["chat"]["id"], f"خطا: {e}")
        except Exception as e:
            print("poll error:", e)
            time.sleep(5)


if __name__ == "__main__":
    main()
