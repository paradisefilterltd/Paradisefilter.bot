"""
وب‌اپ ساخت پست محصول برای پیام‌رسان‌ها (انتشار دستی؛ خروجی در ربات بله شما)
اجرا:  streamlit run app.py
الزامی: متغیر محیطی APP_PASSWORD. بقیهٔ تنظیمات از داخل خود برنامه (بخش ⚙️) ذخیره می‌شود.
"""
import hashlib
import hmac
import io
import os
import zipfile
from urllib.parse import urljoin

import requests
import streamlit as st

import pay as P
import post_product_v2 as pp
import settings as S
from render import PLATFORMS, render

METHODS = {"card": "کارت به کارت", "zarin_gw": "زرین‌پال (درگاه خودکار)",
           "zarin_link": "زرین‌پال (لینک ثابت)", "aap": "آپ / لینک پرداخت دیگر",
           "wallet": "کیف پول بله"}
DEFAULT_METHODS = ["card", "zarin_gw", "zarin_link", "aap"]

st.set_page_config(page_title="ربات پارادایس فیلتر", page_icon="🛍")
st.markdown(
    "<style>html, body, [class*='css'] {direction: rtl; text-align: right;}"
    "textarea, input {direction: rtl;}</style>",
    unsafe_allow_html=True,
)

PASSWORD = os.environ.get("APP_PASSWORD", "")
if not PASSWORD:
    st.error("APP_PASSWORD در تنظیمات (Environment) تعریف نشده است.")
    st.stop()

cfg = S.load()
pp.BALE_TOKEN = cfg["bale_token"] or pp.BALE_TOKEN
pp.BALE_CHAT_ID = cfg["bale_chat_id"] or pp.BALE_CHAT_ID
pp.EITAA_TOKEN = cfg["eitaa_token"] or pp.EITAA_TOKEN
pp.EITAA_CHAT_ID = cfg["eitaa_chat_id"] or pp.EITAA_CHAT_ID
qp = st.query_params


def notify_admin(text):
    if cfg["bale_token"] and cfg["admin_id"]:
        pp.bale_call("sendMessage", {"chat_id": cfg["admin_id"], "text": text})


# =================== صفحات عمومی پرداخت (بدون رمز؛ برای خریدار) ===================
if "Authority" in qp and "t" in qp:  # بازگشت از درگاه زرین‌پال
    st.title("🧾 نتیجهٔ پرداخت")
    d = P.read_token(PASSWORD, qp["t"])
    if not d:
        st.error("لینک نامعتبر است.")
    elif qp.get("Status") != "OK":
        st.error("پرداخت انجام نشد یا لغو شد.")
    else:
        ok, ref, code, err = P.zarin_verify(cfg["zarin_merchant"], d["a"] * 10, qp["Authority"],
                                            cfg["zarin_sandbox"])
        if ok:
            st.success(f"✅ پرداخت موفق بود. کد پیگیری: {ref}")
            if code == 100:  # اولین تأیید؛ تکرار صفحه دوباره پیام نمی‌دهد
                buyer = P.kv_get("pending.json", qp["Authority"], {}) or {}
                notify_admin("✅ پرداخت موفق (زرین‌پال)\n"
                             f"محصول: {d['t']}\nمبلغ: {d['a']:,} تومان\nکد پیگیری: {ref}\n"
                             f"خریدار: {buyer.get('name', '-')} | {buyer.get('mobile', '-')}\n"
                             f"لینک: {d['u']}")
        else:
            st.error(f"تأیید پرداخت ناموفق بود. {err}")
    st.stop()

if "pay" in qp:  # صفحهٔ پرداخت برای خریدار
    st.title("🧾 پرداخت")
    d = P.read_token(PASSWORD, qp["pay"])
    if not d:
        st.error("لینک پرداخت نامعتبر است.")
        st.stop()
    st.subheader(d["t"])
    st.write(f"💰 مبلغ: {d['a']:,} تومان")
    name = st.text_input("نام و نام خانوادگی")
    mobile = st.text_input("شماره موبایل")
    if st.button("ادامه و پرداخت", type="primary"):
        if not (cfg["zarin_merchant"] and cfg["app_url"]):
            st.error("درگاه هنوز تنظیم نشده است.")
        else:
            cb = f"{cfg['app_url'].rstrip('/')}/?t={qp['pay']}"
            auth, err = P.zarin_request(cfg["zarin_merchant"], d["a"] * 10, cb,
                                        f"خرید {d['t']}", cfg["zarin_sandbox"], mobile)
            if auth:
                P.kv_set("pending.json", auth, {"name": name, "mobile": mobile})
                st.session_state.go = P.zarin_startpay(auth, cfg["zarin_sandbox"])
            else:
                st.error(err)
    if st.session_state.get("go"):
        st.link_button("🔗 رفتن به درگاه پرداخت", st.session_state.go)
    st.stop()

# =================== ورود مدیر ===================
if not st.session_state.get("auth"):
    st.title("🔒 ورود")
    pw = st.text_input("رمز ورود", type="password")
    if st.button("ورود"):
        if hmac.compare_digest(pw, PASSWORD):
            st.session_state.auth = True
            st.rerun()
        else:
            st.error("رمز اشتباه است.")
    st.stop()

if cfg["wallet_token"] and cfg["bale_token"] and cfg["admin_id"]:
    @st.cache_resource
    def _listener(tok, admin):
        P.start_listener(tok, admin)
        return True
    _listener(cfg["bale_token"], cfg["admin_id"])

# =================== تنظیمات ذخیره‌شونده ===================
st.title("🛍 ساخت پست محصول")
with st.expander("⚙️ تنظیمات (یک بار ذخیره کنید)", expanded=not (cfg["bale_token"] and cfg["admin_id"])):
    with st.form("settings"):
        st.markdown("**ربات بله (محل خروجی پست‌ها)**")
        bale_token = st.text_input("توکن ربات بله", value=cfg["bale_token"], type="password")
        admin_id = st.text_input("آیدی عددی ادمین (خودتان)", value=cfg["admin_id"])
        st.markdown("**سایت**")
        site_url = st.text_input("آدرس سایت", value=cfg["site_url"])
        app_url = st.text_input("آدرس همین برنامه (برای بازگشت از درگاه)", value=cfg["app_url"],
                                placeholder="https://xxxx.onrender.com")
        st.markdown("**📱 پست کجا منتشر شود؟ (پیش‌فرض)**")
        platforms = st.multiselect("پیام‌رسان‌ها", list(PLATFORMS), key="set_plats",
                                   default=[x for x in cfg["platforms"] if x in PLATFORMS])
        st.markdown("**💳 اطلاعات پرداخت (برای همه)**")
        card = st.text_input("شماره کارت (کارت به کارت)", value=cfg["card"])
        owner = st.text_input("نام صاحب کارت", value=cfg["owner"])
        zarin_link = st.text_input("لینک ثابت زرین‌پال/زرین‌لینک (اختیاری)", value=cfg["zarin_link"])
        zarin_merchant = st.text_input("مرچنت‌کد زرین‌پال (درگاه با تأیید خودکار)",
                                       value=cfg["zarin_merchant"], type="password")
        zarin_sandbox = st.checkbox("حالت آزمایشی زرین‌پال (sandbox)", value=cfg["zarin_sandbox"])
        aap_link = st.text_input("لینک پرداخت آپ (یا هر درگاه/لینک دیگر)", value=cfg["aap_link"])
        wallet_token = st.text_input("توکن کیف پول بله (provider_token)", value=cfg["wallet_token"],
                                     type="password", help="از BotFather بله؛ برای تست: WALLET-TEST-1111111111111111")
        st.markdown("**روش‌های پرداخت هر پیام‌رسان**")
        pay_methods, native_links = {}, {}
        for plat, pc in PLATFORMS.items():
            if not pc["pay"]:
                continue
            with st.expander(plat):
                saved = cfg["pay_methods"].get(plat, DEFAULT_METHODS)
                pay_methods[plat] = st.multiselect(
                    "روش‌ها", list(METHODS), default=[k for k in saved if k in METHODS],
                    format_func=METHODS.get, key=f"pm_{plat}")
                native_links[plat] = st.text_input(
                    f"لینک درگاه/کیف پول خودِ {plat} (اختیاری)",
                    value=cfg["native_links"].get(plat, ""), key=f"nl_{plat}")
        if st.form_submit_button("💾 ذخیره"):
            cfg.update(bale_token=bale_token.strip(), admin_id=admin_id.strip(),
                       site_url=site_url.strip(), app_url=app_url.strip(), card=card.strip(),
                       owner=owner.strip(), zarin_link=zarin_link.strip(),
                       zarin_merchant=zarin_merchant.strip(), zarin_sandbox=zarin_sandbox,
                       wallet_token=wallet_token.strip(), aap_link=aap_link.strip(),
                       platforms=platforms, pay_methods=pay_methods,
                       native_links={k: v.strip() for k, v in native_links.items()})
            S.save(cfg)
            st.success("ذخیره شد ✅")
            st.rerun()
    if st.button("🆔 پیدا کردن آیدی عددی من (اول به ربات یک پیام بدهید)"):
        try:
            r = requests.get(f"https://tapi.bale.ai/bot{cfg['bale_token']}/getUpdates",
                             params={"timeout": 0}, timeout=30).json()
            ids = {(u.get("message") or {}).get("from", {}).get("id") for u in r.get("result", [])}
            ids.discard(None)
            st.write("آیدی‌های پیدا شده:", ", ".join(map(str, ids)) or "چیزی پیدا نشد")
        except Exception as e:
            st.error(e)
    st.caption("روی Render رایگان فایل ذخیره‌شده با هر راه‌اندازی مجدد پاک می‌شود؛ "
               "برای ماندگاری، مقدارها را در Environment هم بگذارید یا Disk اضافه کنید.")

# =================== ساخت پست ===================
c1, c2 = st.columns([3, 1])
raw = c1.text_input("🔗 لینک یا مسیر محصول", placeholder="https://paradisefilter.ir/product/...")
c2.write("")
c2.link_button("🌐 سایت", cfg["site_url"])

def to_url(r):
    r = r.strip()
    return r if r.startswith("http") else urljoin(cfg["site_url"].rstrip("/") + "/", r.lstrip("/"))


html_paste = st.text_area("اگر خواندن مستقیم از سایت جواب نداد: کد HTML صفحه را اینجا بچسبانید (اختیاری)",
                          height=100)
b1, b2 = st.columns(2)
if b1.button("استخراج اطلاعات") and raw.strip():
    with st.spinner("در حال خواندن صفحه..."):
        try:
            st.session_state.p = pp.parse_product(to_url(raw), html_paste.strip() or None)
            st.session_state.pop("wallet", None)
        except Exception as e:
            st.error(f"خطا در خواندن صفحه: {e}")

if b2.button("🔍 بررسی اتصال به سایت") and raw.strip():
    try:
        rr = requests.get(to_url(raw), headers=pp.HEADERS, timeout=30)
        sp = pp.BeautifulSoup(rr.content, "html.parser")
        h1 = sp.find("h1")
        st.write(f"وضعیت: {rr.status_code} | حجم صفحه: {len(rr.content)} بایت")
        st.write(f"h1: {h1.get_text(' ', strip=True)[:80] if h1 else 'ندارد'}")
        st.write(f"تعداد تصویر: {len(sp.find_all('img'))} | og:image: {'دارد' if pp.meta(sp, 'og:image') else 'ندارد'} "
                 f"| JSON-LD محصول: {'دارد' if pp.get_jsonld_product(sp) else 'ندارد'}")
        st.write(f"قیمت پیدا شده: {pp.find_price(sp) or 'پیدا نشد'}")
        st.code(rr.text[:700])
    except Exception as e:
        st.error(f"اتصال به سایت ناموفق: {e}")

p = st.session_state.get("p")
if p:
    st.subheader(p["title"] or "(عنوان پیدا نشد)")
    if not (p["title"] and p["price"] and p["images"]):
        st.warning(f"نتیجهٔ ناقص: عنوان {'✅' if p['title'] else '❌'} | قیمت {'✅' if p['price'] else '❌'} "
                   f"| عکس {len(p['images'])} | خودرو {len(p['cars'])} | کد {len(p['alts'])}")
    chosen = st.multiselect("🖼 عکس‌ها", p["images"], default=p["images"])
    for u in chosen:
        st.image(u, width=120)
    uploads = st.file_uploader("عکس دلخواه (اختیاری)", type=["jpg", "jpeg", "png", "webp"],
                               accept_multiple_files=True)

    st.markdown("**📱 برای کدام پیام‌رسان‌ها ساخته شود؟**")
    plats = st.multiselect("پیام‌رسان‌ها", list(PLATFORMS),
                           default=[x for x in cfg["platforms"] if x in PLATFORMS],
                           label_visibility="collapsed")
    if plats != cfg["platforms"]:
        cfg["platforms"] = plats
        S.save(cfg)

    amount = P.to_toman(p["price"])
    hidden = st.checkbox("لینک پنهان پشت متن (قابل لمس)", value=True)
    st.caption("روش‌های پرداخت هر پیام‌رسان از ⚙️ تنظیمات خوانده می‌شود.")
    all_m = {m for plat in plats for m in cfg["pay_methods"].get(plat, DEFAULT_METHODS)}
    if not amount:
        st.caption("قیمت از صفحه خوانده نشد؛ پرداخت آنلاین (درگاه/کیف پول) غیرفعال است.")

    gw = ""
    if "zarin_gw" in all_m and cfg["zarin_merchant"] and cfg["app_url"] and amount:
        tok = P.make_token(PASSWORD, p["url"], p["title"], amount)
        gw = f"{cfg['app_url'].rstrip('/')}/?pay={tok}"

    wallet = ""
    if "wallet" in all_m and cfg["wallet_token"] and cfg["bale_token"] and amount:
        wk = f"wallet_{p['url']}"
        if wk not in st.session_state:
            payload = "p-" + hashlib.md5(p["url"].encode()).hexdigest()[:10]
            P.kv_set("products.json", payload, {"title": p["title"], "url": p["url"]})
            link, err = P.bale_invoice_link(cfg["bale_token"], cfg["wallet_token"], p["title"],
                                            f"خرید {p['title']}", amount * 10, payload)
            if link:
                st.session_state[wk] = link
            else:
                st.error(f"ساخت لینک کیف پول ناموفق: {err}")
        wallet = st.session_state.get(wk, "")

    texts = {}
    for plat in plats:
        m = cfg["pay_methods"].get(plat, DEFAULT_METHODS)
        zarin = gw if ("zarin_gw" in m and gw) else (cfg["zarin_link"] if "zarin_link" in m else "")
        rendered = render(p, plat,
                          cfg["card"] if "card" in m else "", cfg["owner"], zarin, hidden,
                          wallet if "wallet" in m else "",
                          cfg["aap_link"] if "aap" in m else "",
                          cfg["native_links"].get(plat, ""))
        key = hashlib.md5(f"{p['url']}{plat}{rendered}".encode()).hexdigest()
        with st.expander(f"📝 {plat}", expanded=len(plats) == 1):
            texts[plat] = st.text_area("متن (قابل ویرایش)", value=rendered, key=key, height=380,
                                       label_visibility="collapsed")
            if len(texts[plat]) > PLATFORMS[plat]["limit"]:
                st.warning(f"طول متن {len(texts[plat])} است؛ حد {plat} حدود {PLATFORMS[plat]['limit']}.")

    def get_images():
        return pp.download(chosen) + [f.getvalue() for f in uploads]

    if st.button("📨 ارسال به ربات بله من", type="primary"):
        if not (cfg["bale_token"] and cfg["admin_id"]):
            st.error("توکن ربات و آیدی ادمین را در تنظیمات ذخیره کنید.")
        elif not texts:
            st.error("حداقل یک پیام‌رسان انتخاب کنید.")
        else:
            with st.spinner("در حال ارسال..."):
                pp.send_bale_album(p, get_images(), chat_id=cfg["admin_id"])
                for plat, t in texts.items():
                    pp.bale_call("sendMessage", {"chat_id": cfg["admin_id"],
                                                 "text": f"📱 خروجی برای {plat}:"})
                    # بله: متن قالب‌دار (قابل فوروارد). بقیه: داخل کادر کد تا با علامت‌ها کپی شود
                    body = t if plat == "بله" else f"```\n{t}\n```"
                    res = pp.bale_call("sendMessage", {"chat_id": cfg["admin_id"], "text": body[:4090]})
                    if not res.get("ok"):
                        st.error(f"{plat}: {str(res)[:150]}")
            st.success("به ربات بله ارسال شد ✅")

    if st.button("📦 آماده‌سازی دانلود عکس‌ها"):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for i, b in enumerate(get_images(), 1):
                z.writestr(f"{i}.jpg", b)
        st.session_state.zip = buf.getvalue()
    if st.session_state.get("zip"):
        st.download_button("⬇️ دانلود عکس‌ها (zip)", st.session_state.zip, "images.zip")
