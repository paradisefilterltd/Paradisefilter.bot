"""
ساخت متن پست برای هر پیام‌رسان (قالب‌بندی مخصوص هر برنامه)
توجه: علامت‌های قالب‌بندی هر برنامه (مثل ** برای ضخیم) را با بهترین اطلاع نوشته‌ام؛
اگر در برنامه‌ای درست نمایش داده نشد، همین جدول PLATFORMS را اصلاح کنید.
  style: md = **ضخیم** و [متن](لینک)   |   wa = *ضخیم*   |   plain = بدون قالب
  hidden: پشتیبانی از لینک پنهان پشت متن   |   pay: بلوک پرداخت در پیام‌رسان
"""
import post_product_v2 as pp

PLATFORMS = {
    "بله":        {"style": "md",    "limit": 4000, "hidden": True,  "pay": True},
    "ایتا":       {"style": "md",    "limit": 4000, "hidden": True,  "pay": True},
    "روبیکا":     {"style": "md",    "limit": 4000, "hidden": True,  "pay": True},
    "سروش":       {"style": "plain", "limit": 4000, "hidden": False, "pay": True},
    "گپ":         {"style": "plain", "limit": 4000, "hidden": False, "pay": True},
    "آی‌گپ":      {"style": "plain", "limit": 4000, "hidden": False, "pay": True},
    "واتس‌اپ":    {"style": "wa",    "limit": 4000, "hidden": False, "pay": False},
    "اینستاگرام": {"style": "plain", "limit": 2200, "hidden": False, "pay": False, "insta": True},
}


def _bold(s, style):
    return {"md": f"**{s}**", "wa": f"*{s}*"}.get(style, s)


def _link(label, url, use_hidden):
    return f"[{label}]({url})" if use_hidden else f"{label}: {url}"


def render(p, name, card="", owner="", zarin="", hidden=True, wallet="", aap="", native="", extra=None):
    extra = extra or []
    cfg = PLATFORMS[name]
    st = cfg["style"]
    use_hidden = hidden and cfg["hidden"]
    # اگر طولانی شد، لیست‌ها را کوتاه‌تر می‌کند
    for n_cars, n_specs, n_alts in [(20, 12, 15), (10, 6, 8), (6, 4, 5), (3, 2, 3)]:
        L = [_bold("🛍 " + p["title"], st), ""]
        if p["cars"]:
            L += [_bold("🚗 خودروهای سازگار:", st)] + [f"▫️ {c}" for c in p["cars"][:n_cars]] + [""]
        if p["alts"]:
            L += [_bold("🔁 کدهای جایگزین:", st)] + [f"▫️ {c}" for c in p["alts"][:n_alts]] + [""]
        if p["specs"]:
            L += [_bold("⚙️ اطلاعات فنی:", st)] + [f"▫️ {k}: {v}" for k, v in p["specs"][:n_specs]] + [""]
        if p["price"]:
            L.append(f"💰 قیمت: {p['price']}")
        if cfg.get("insta"):
            L += ["🛒 برای خرید به لینک بایو مراجعه کنید یا دایرکت بدهید.", p["url"]]
        else:
            L.append(_link("🛒 خرید از سایت", p["url"], use_hidden))
        if cfg["pay"] and (card or zarin or wallet or aap or native or extra):
            L += ["", _bold("💳 پرداخت در پیام‌رسان:", st)]
            if card:
                L.append(f"▫️ کارت به کارت: {card}")
                L.append("   (پس از واریز، رسید را همین‌جا برای ما بفرستید)")
            if zarin:
                L.append("▫️ " + _link("پرداخت آنلاین (زرین‌پال)", zarin, use_hidden))
            if wallet:
                L.append("▫️ " + _link("پرداخت با کیف پول بله", wallet, use_hidden))
            for label, link in extra:
                L.append("▫️ " + _link(label, link, use_hidden))
            if aap:
                L.append("▫️ " + _link("پرداخت با آپ", aap, use_hidden))
            if native:
                L.append("▫️ " + _link(f"پرداخت با درگاه {name}", native, use_hidden))
        L += ["", pp.make_hashtags(p)]
        text = "\n".join(L)
        if len(text) <= cfg["limit"]:
            break
    return text
