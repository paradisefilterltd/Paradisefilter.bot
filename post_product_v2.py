"""
ارسال خودکار پست محصول از روی لینک صفحه سایت به بله و ایتا
نصب:   pip install requests beautifulsoup4
تست:   python post_product_v2.py "https://paradisefilter.ir/...لینک محصول" --preview
ارسال: python post_product_v2.py "https://paradisefilter.ir/...لینک محصول"
گزینه‌ها: --only bale | --only eitaa   ،   --force (ارسال دوباره)
"""
import argparse
import json
import os
import re
import sys

import requests
from bs4 import BeautifulSoup

# ===================== تنظیمات =====================
BALE_TOKEN = os.environ.get("BALE_TOKEN", "توکن_ربات_بله")
BALE_CHAT_ID = os.environ.get("BALE_CHAT_ID", "@آیدی_کانال_بله")      # ربات باید ادمین کانال باشد

EITAA_TOKEN = os.environ.get("EITAA_TOKEN", "توکن_ایتایار")          # از پنل eitaayar.ir
EITAA_CHAT_ID = os.environ.get("EITAA_CHAT_ID", "آیدی_کانال_ایتا")      # بدون @

MAX_IMAGES = 6                          # حداکثر عکس برای بله
EITAA_MAX_IMAGES = 3                    # حداکثر عکس برای ایتا
DEFAULT_TAGS = ["#پارادایس_فیلتر", "#فیلتر_خودرو", "#لوازم_یدکی"]
LOG_FILE = "posted.json"                # برای جلوگیری از ارسال تکراری
# ===================================================

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
           "Accept-Language": "fa-IR,fa;q=0.9,en;q=0.8"}
HEAD_TAGS = ["h2", "h3", "h4", "h5", "h6"]

CAR_KEYS = ["خودروهای سازگار", "خودروهای مناسب", "خودرو سازگار", "سازگاری",
            "مناسب خودروهای", "مدل خودرو", "مناسب برای", "سازگار با"]
ALT_KEYS = ["کد جایگزین", "کدهای جایگزین", "کد معادل", "کدهای معادل",
            "شماره فنی", "کد فنی", "OEM", "جایگزین"]
IMG_BAD = ["logo", "icon", "banner", "avatar", "sprite", "placeholder",
           "loading", "blank", ".svg", ".gif", "favicon", "badge", "namad"]


# ---------------------- استخراج اطلاعات ----------------------
def fetch(url, html=None):
    if html is None:
        r = requests.get(url, headers=HEADERS, timeout=30)
        r.raise_for_status()
        html = r.content
    return BeautifulSoup(html, "html.parser")


def get_jsonld_product(soup):
    for s in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(s.string or "")
        except Exception:
            continue
        items = data if isinstance(data, list) else [data]
        for it in items:
            if isinstance(it, dict) and "@graph" in it:
                items += it["@graph"]
        for it in items:
            if isinstance(it, dict) and "Product" in str(it.get("@type", "")):
                return it
    return {}


def meta(soup, key):
    t = soup.find("meta", attrs={"property": key}) or soup.find("meta", attrs={"name": key})
    return (t.get("content") or "").strip() if t else ""


def section_text(soup, keys):
    """متن زیر یک تیتر/برچسب که کلمهٔ کلیدی دارد (یا مقدار کنار th/dt)."""
    for tag in soup.find_all(HEAD_TAGS + ["strong", "b", "th", "dt", "label", "span"]):
        t = tag.get_text(" ", strip=True)
        if not t or len(t) > 50 or not any(k in t for k in keys):
            continue
        if tag.name in ("th", "dt"):
            sib = tag.find_next_sibling(["td", "dd"])
            if sib and sib.get_text(strip=True):
                return sib.get_text("\n", strip=True)
        parts = []
        node = tag if tag.name in HEAD_TAGS else (tag.parent or tag)
        for sib in node.next_siblings:
            if getattr(sib, "name", None) in HEAD_TAGS + ["table", "form", "hr"]:
                break
            txt = sib.get_text("\n", strip=True) if hasattr(sib, "get_text") else str(sib).strip()
            if txt:
                parts.append(txt)
            if sum(len(p) for p in parts) > 600 or len(parts) >= 6:
                break
        if parts:
            return "\n".join(parts)
    return ""


def split_items(text, limit=20):
    out = []
    for p in re.split(r"[\n,،؛;•·|/]+|\s-\s", text):
        p = p.strip(" :-–•▪️")
        if 2 <= len(p) <= 60 and p not in out:
            out.append(p)
    return out[:limit]


def get_specs(soup, skip_keys):
    specs = []
    for tr in soup.find_all("tr"):
        cells = tr.find_all(["th", "td"])
        if len(cells) == 2:
            k, v = (c.get_text(" ", strip=True) for c in cells)
            if k and v and len(k) < 40 and len(v) < 120 \
                    and not any(s in k for s in skip_keys):
                specs.append((k, v))
    for dt in soup.find_all("dt"):
        dd = dt.find_next_sibling("dd")
        if dd:
            k, v = dt.get_text(" ", strip=True), dd.get_text(" ", strip=True)
            if k and v and len(k) < 40 and len(v) < 120 \
                    and not any(s in k for s in skip_keys):
                specs.append((k, v))
    seen, out = set(), []
    for k, v in specs:
        if k not in seen:
            seen.add(k)
            out.append((k, v))
    return out[:12]


def get_images(soup, url, ld):
    from urllib.parse import urljoin
    cands = []
    img = ld.get("image")
    if isinstance(img, str):
        cands.append(img)
    elif isinstance(img, list):
        cands += [i for i in img if isinstance(i, str)]
    og = meta(soup, "og:image")
    if og:
        cands.append(og)
    for t in soup.find_all(attrs={"itemprop": "image"}):
        v = t.get("content") or t.get("src") or t.get("href")
        if v:
            cands.append(v)
    for t in soup.find_all("img"):
        try:
            if int(re.sub(r"\D", "", t.get("width", "") or "0") or 0) in range(1, 200):
                continue
        except Exception:
            pass
        for attr in ("data-zoom-image", "data-large", "data-full", "data-lazy-src",
                     "data-lazy", "data-src", "data-original", "src"):
            if t.get(attr) and not t[attr].startswith("data:"):
                cands.append(t[attr])
                break
        else:
            ss = (t.get("srcset") or t.get("data-srcset") or "").split(",")[0].strip().split(" ")[0]
            if ss:
                cands.append(ss)
    out, seen = [], set()
    for c in cands:
        full = urljoin(url, c.strip())
        low = full.lower()
        if not full.startswith("http") or any(b in low for b in IMG_BAD):
            continue
        key = full.split("?")[0].rsplit("/", 1)[-1]
        if key in seen:
            continue
        seen.add(key)
        out.append(full)
    return out[:MAX_IMAGES]


def find_price(soup):
    unit = "ریال" if "IRR" in (meta(soup, "product:price:currency") or meta(soup, "og:price:currency")) else "تومان"
    for key in ("product:price:amount", "og:price:amount"):
        v = meta(soup, key)
        if re.sub(r"\D", "", v):
            return f"{int(re.sub(r'\D', '', v)):,} {unit}"
    t = soup.find(attrs={"itemprop": "price"})
    if t:
        v = t.get("content") or t.get_text(strip=True)
        if re.sub(r"\D", "", v or ""):
            return f"{int(re.sub(r'\D', '', v)):,} {unit}"
    for t in soup.find_all(class_=re.compile(r"price|قیمت", re.I)):
        cp = BeautifulSoup(str(t), "html.parser")
        for old in cp.find_all(["del", "s", "strike"]):  # قیمت خط‌خورده (قبل از تخفیف) نادیده گرفته شود
            old.decompose()
        txt = cp.get_text(" ", strip=True)
        m = re.search(r"([\d,٬،۰-۹]{4,})", txt)
        if m:
            return f"{m.group(1)} {'ریال' if 'ریال' in txt else 'تومان'}"
    m = re.search(r"([\d,٬،۰-۹]{4,})\s*(تومان|ریال)", soup.get_text(" "))
    return f"{m.group(1)} {m.group(2)}" if m else ""


def parse_product(url, html=None):
    soup = fetch(url, html)
    ld = get_jsonld_product(soup)
    h1 = soup.find("h1")
    title = (h1.get_text(" ", strip=True) if h1 else "") or ld.get("name") or meta(soup, "og:title")
    price = ""
    offers = ld.get("offers")
    if isinstance(offers, list) and offers:
        offers = offers[0]
    if isinstance(offers, dict) and offers.get("price"):
        price = f"{int(float(offers['price'])):,} تومان" if str(offers["price"]).replace(".", "").isdigit() else str(offers["price"])
    if not price:
        price = find_price(soup)
    cars = split_items(section_text(soup, CAR_KEYS))
    alts = split_items(section_text(soup, ALT_KEYS), limit=15)
    specs = get_specs(soup, CAR_KEYS + ALT_KEYS)
    return {
        "url": url, "title": title.strip(), "price": price,
        "cars": cars, "alts": alts, "specs": specs,
        "images": get_images(soup, url, ld),
    }


# ---------------------- ساخت متن ----------------------
def tagify(s):
    s = re.sub(r"[^\w\s]", " ", s)
    words = s.split()
    return "#" + "_".join(words) if words else ""


def make_hashtags(p):
    tags = []
    if p["title"] and len(p["title"].split()) <= 6:
        tags.append(tagify(p["title"]))
    for car in p["cars"][:6]:
        tags.append(tagify(car))
    for code in p["alts"][:4]:
        tags.append(tagify(code))
    tags += DEFAULT_TAGS
    out = []
    for t in tags:
        if t and t not in out:
            out.append(t)
    return " ".join(out[:12])


def short_caption(p):
    s = f"🛍 {p['title']}"
    if p["price"]:
        s += f"\n💰 قیمت: {p['price']}"
    return s


def full_text(p, with_link=True):
    if p.get("_text"):  # متن ویرایش‌شده توسط کاربر
        return p["_text"][:3900]
    lines = [f"🛍 {p['title']}", ""]
    if p["cars"]:
        lines.append("🚗 خودروهای سازگار:")
        lines += [f"▫️ {c}" for c in p["cars"]]
        lines.append("")
    if p["alts"]:
        lines.append("🔁 کدهای جایگزین:")
        lines += [f"▫️ {c}" for c in p["alts"]]
        lines.append("")
    if p["specs"]:
        lines.append("⚙️ اطلاعات فنی:")
        lines += [f"▫️ {k}: {v}" for k, v in p["specs"]]
        lines.append("")
    if p["price"]:
        lines.append(f"💰 قیمت: {p['price']}")
    if with_link:
        lines.append(f"🛒 خرید از سایت: {p['url']}")
    lines += ["", make_hashtags(p)]
    return "\n".join(lines)[:3900]


# ---------------------- ارسال ----------------------
def download(urls):
    files = []
    for u in urls:
        try:
            r = requests.get(u, headers=HEADERS, timeout=30)
            if r.ok and r.headers.get("content-type", "").startswith("image"):
                files.append(r.content)
        except Exception as e:
            print("  دانلود عکس ناموفق:", u, e)
    return files


def bale_call(method, data=None, files=None):
    r = requests.post(f"https://tapi.bale.ai/bot{BALE_TOKEN}/{method}",
                      data=data, files=files, timeout=90)
    try:
        return r.json()
    except Exception:
        return {"ok": False, "raw": r.text[:200]}


def send_bale_album(p, imgs, chat_id):
    """فقط آلبوم عکس‌ها (بدون متن کامل)."""
    if not imgs:
        return
    media = [{"type": "photo", "media": f"attach://p{i}",
              **({"caption": short_caption(p)} if i == 0 else {})}
             for i in range(len(imgs))]
    res = bale_call("sendMediaGroup",
                    {"chat_id": chat_id, "media": json.dumps(media)},
                    {f"p{i}": (f"p{i}.jpg", b) for i, b in enumerate(imgs)})
    if not res.get("ok"):
        for i, b in enumerate(imgs):
            bale_call("sendPhoto",
                      {"chat_id": chat_id,
                       **({"caption": short_caption(p)} if i == 0 else {})},
                      {"photo": ("p.jpg", b)})


def send_bale(p, imgs, chat_id=None):
    chat = chat_id or BALE_CHAT_ID
    if imgs:
        media = [{"type": "photo", "media": f"attach://p{i}",
                  **({"caption": short_caption(p)} if i == 0 else {})}
                 for i in range(len(imgs))]
        res = bale_call("sendMediaGroup",
                        {"chat_id": chat, "media": json.dumps(media)},
                        {f"p{i}": (f"p{i}.jpg", b) for i, b in enumerate(imgs)})
        if not res.get("ok"):  # اگر آلبوم پشتیبانی نشد، تکی بفرست
            print("  آلبوم بله ناموفق، ارسال تکی...", res)
            for i, b in enumerate(imgs):
                bale_call("sendPhoto",
                          {"chat_id": chat,
                           **({"caption": short_caption(p)} if i == 0 else {})},
                          {"photo": ("p.jpg", b)})
    kb = {"inline_keyboard": [[{"text": "🛒 خرید از سایت", "url": p["url"]}]]}
    res = bale_call("sendMessage", {"chat_id": chat, "text": full_text(p),
                                    "reply_markup": json.dumps(kb)})
    return res.get("ok", False), res


def eitaa_call(method, data, files=None):
    r = requests.post(f"https://eitaayar.ir/api/{EITAA_TOKEN}/{method}",
                      data=data, files=files, timeout=90)
    try:
        return r.json()
    except Exception:
        return {"ok": False, "raw": r.text[:200]}


def send_eitaa(p, imgs, chat_id=None):
    chat = chat_id or EITAA_CHAT_ID
    for i, b in enumerate(imgs[:EITAA_MAX_IMAGES]):
        eitaa_call("sendFile",
                   {"chat_id": chat,
                    "title": short_caption(p) if i == 0 else p["title"]},
                   {"file": (f"p{i}.jpg", b)})
    res = eitaa_call("sendMessage", {"chat_id": chat, "text": full_text(p)})
    return bool(res.get("ok", True)), res


# ---------------------- اجرا ----------------------
def load_log():
    try:
        return json.load(open(LOG_FILE, encoding="utf-8"))
    except Exception:
        return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("urls", nargs="+")
    ap.add_argument("--preview", action="store_true", help="فقط نمایش، بدون ارسال")
    ap.add_argument("--only", choices=["bale", "eitaa"])
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    log = load_log()
    for url in a.urls:
        if url in log and not a.force and not a.preview:
            print("قبلاً ارسال شده (برای ارسال دوباره --force):", url)
            continue
        print("خواندن:", url)
        p = parse_product(url)
        if not p["title"]:
            print("  عنوان پیدا نشد؛ صفحه را بررسی کنید.")
            continue
        if a.preview:
            print("-" * 40)
            print(full_text(p))
            print("-" * 40)
            print("عکس‌ها:", *p["images"], sep="\n  ")
            continue
        imgs = download(p["images"])
        if a.only != "eitaa":
            print("  بله:", send_bale(p, imgs))
        if a.only != "bale":
            print("  ایتا:", send_eitaa(p, imgs))
        log.append(url)
        json.dump(log, open(LOG_FILE, "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    main()
