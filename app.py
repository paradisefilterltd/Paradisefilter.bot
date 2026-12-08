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

INVOICE_KINDS = (("wallet", "wallet_token", "پرداخت با کیف پول بله"),
                 ("digital", "digital_token", "پرداخت با ریال دیجیتال (بله)"),
                 ("iran", "iran_token", "پرداخت با کیف پول ایران (بله)"))

if cfg["bale_token"] and cfg["admin_id"] and any(cfg[f"on_{k}"] and cfg[t] for k, t, _ in INVOICE_KINDS):
    @st.cache_resource
    def _listener(tok, admin):
        P.start_listener(tok, admin)
        return True
    _listener(cfg["bale_token"], cfg["admin_id"])


def save_cfg(**kw):
    cfg.update(kw)
    S.save(cfg)
    st.success("ذخیره شد ✅")


def method_box(title, on_key, fields, note=""):
    """یک روش پرداخت: کلید روشن/خاموش + (در صورت روشن بودن) فیلدها و دکمهٔ ذخیره."""
    on = st.toggle(title, value=bool(cfg[on_key]), key=f"t_{on_key}")
    if on != bool(cfg[on_key]):
        cfg[on_key] = on
        S.save(cfg)
    if on:
        with st.container(border=True):
            vals = {}
            for key, label, kind in fields:
                if kind == "bool":
                    vals[key] = st.checkbox(label, value=bool(cfg[key]), key=f"f_{key}")
                else:
                    vals[key] = st.text_input(label, value=cfg[key], key=f"f_{key}",
                                              type="password" if kind == "secret" else "default")
            if note:
                st.caption(note)
            if st.button("💾 ذخیره", key=f"s_{on_key}"):
                save_cfg(**{k: (v.strip() if isinstance(v, str) else v) for k, v in vals.items()})


# =================== تنظیمات ===================
st.title("🛍 ساخت پست محصول")
with st.expander("⚙️ تنظیمات", expanded=not (cfg["bale_token"] and cfg["admin_id"])):
    st.markdown("### 🤖 ربات بله (خروجی پست‌ها)")
    with st.form("bale_form"):
        t_in = st.text_input("توکن ربات بله", value=cfg["bale_token"], type="password")
        a_in = st.text_input("آیدی عددی ادمین", value=cfg["admin_id"])
        if st.form_submit_button("💾 ذخیره ربات"):
            save_cfg(bale_token=t_in.strip(), admin_id=a_in.strip())
    if st.button("🆔 پیدا کردن آیدی عددی من (اول به ربات یک پیام بدهید)"):
        try:
            r = requests.get(f"https://tapi.bale.ai/bot{cfg['bale_token']}/getUpdates",
                             params={"timeout": 0}, timeout=30).json()
            ids = {(u.get("message") or {}).get("from", {}).get("id") for u in r.get("result", [])}
            ids.discard(None)
            st.write("آیدی‌های پیدا شده:", ", ".join(map(str, ids)) or "چیزی پیدا نشد")
        except Exception as e:
            st.error(e)

    st.markdown("### 🌐 سایت")
    with st.form("site_form"):
        site_in = st.text_input("آدرس سایت", value=cfg["site_url"])
        app_in = st.text_input("آدرس همین برنامه (برای بازگشت از درگاه)", value=cfg["app_url"],
                               placeholder="https://xxxx.onrender.com")
        if st.form_submit_button("💾 ذخیره سایت"):
            save_cfg(site_url=site_in.strip(), app_url=app_in.strip())

    st.markdown("### 📱 پیام‌رسان‌ها")
    rem = st.toggle("انتخاب قبلی به‌خاطر سپرده شود (اگر خاموش باشد هر بار می‌پرسد)",
                    value=bool(cfg["remember_platforms"]), key="t_remember")
    if rem != bool(cfg["remember_platforms"]):
        cfg["remember_platforms"] = rem
        S.save(cfg)
    with st.expander("لینک درگاه/کیف پول خودِ هر پیام‌رسان (اختیاری)"):
        with st.form("native_form"):
            nl = {}
            for plat, pc in PLATFORMS.items():
                if pc["pay"]:
                    nl[plat] = st.text_input(plat, value=cfg["native_links"].get(plat, ""), key=f"nl_{plat}")
            if st.form_submit_button("💾 ذخیره"):
                save_cfg(native_links={k: v.strip() for k, v in nl.items()})

    st.markdown("### 💳 روش‌های پرداخت (هر کدام قابل روشن/خاموش)")
    method_box("💳 کارت به کارت", "on_card", [("card", "شماره کارت", "text")])
    method_box("🟡 درگاه زرین‌پال (با تأیید خودکار)", "on_zgw",
               [("zarin_merchant", "مرچنت‌کد زرین‌پال", "secret"),
                ("zarin_sandbox", "حالت آزمایشی (sandbox)", "bool")],
               note="آدرس همین برنامه را در بخش «سایت» ذخیره کنید.")
    method_box("🔗 لینک ثابت زرین‌پال (زرین‌لینک)", "on_zlink", [("zarin_link", "لینک", "text")])
    method_box("🟣 آپ", "on_aap", [("aap_link", "لینک پرداخت آپ", "text")],
               note="اتصال خودکار درگاه آپ نیاز به مستندات و مشخصات پذیرنده دارد؛ فعلاً با لینک پرداخت.")
    method_box("👛 کیف پول بله", "on_wallet", [("wallet_token", "provider_token (از BotFather بله)", "secret")],
               note="برای تست: WALLET-TEST-1111111111111111")
    method_box("🪙 ریال دیجیتال (بله)", "on_digital", [("digital_token", "provider_token این روش", "secret")],
               note="اگر بله توکن جدا برای این روش داده، اینجا بگذارید؛ در غیر این صورت از پشتیبانی بله بپرسید.")
    method_box("🏦 کیف پول ایران (بله)", "on_iran", [("iran_token", "provider_token این روش", "secret")],
               note="اگر بله توکن جدا برای این روش داده، اینجا بگذارید؛ در غیر این صورت از پشتیبانی بله بپرسید.")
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
plats = []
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

    st.markdown("### 📱 این پست برای انتشار در کجاست؟")
    default_plats = [x for x in cfg["platforms"] if x in PLATFORMS] if cfg["remember_platforms"] else []
    plats = st.multiselect("پیام‌رسان‌ها", list(PLATFORMS), default=default_plats,
                           placeholder="یک یا چند پیام‌رسان را انتخاب کنید",
                           label_visibility="collapsed")
    if cfg["remember_platforms"] and plats != cfg["platforms"]:
        cfg["platforms"] = plats
        S.save(cfg)
    if not plats:
        st.info("برای ساخت پست، اول پیام‌رسان مقصد را انتخاب کنید.")

if p and plats:
    amount = P.to_toman(p["price"])
    hidden = st.checkbox("لینک پنهان پشت متن (قابل لمس)", value=True)
    st.caption("روش‌های پرداخت فعال از ⚙️ تنظیمات خوانده می‌شود.")
    if not amount:
        st.caption("قیمت از صفحه خوانده نشد؛ پرداخت آنلاین (درگاه و کیف پول) غیرفعال است.")

    card = cfg["card"] if cfg["on_card"] else ""
    aap = cfg["aap_link"] if cfg["on_aap"] else ""
    zarin = cfg["zarin_link"] if cfg["on_zlink"] else ""
    if cfg["on_zgw"] and cfg["zarin_merchant"] and cfg["app_url"] and amount:
        tok = P.make_token(PASSWORD, p["url"], p["title"], amount)
        zarin = f"{cfg['app_url'].rstrip('/')}/?pay={tok}"

    wallet, extra = "", []
    if cfg["bale_token"] and amount:
        for kind, tkey, label in INVOICE_KINDS:
            if not (cfg[f"on_{kind}"] and cfg[tkey]):
                continue
            ck = f"inv_{kind}_{p['url']}"
            if ck not in st.session_state:
                payload = "p-" + hashlib.md5(p["url"].encode()).hexdigest()[:10] + kind[0]
                P.kv_set("products.json", payload, {"title": p["title"], "url": p["url"]})
                link, err = P.bale_invoice_link(cfg["bale_token"], cfg[tkey], p["title"],
                                                f"خرید {p['title']}", amount * 10, payload)
                if link:
                    st.session_state[ck] = link
                else:
                    st.error(f"ساخت لینک «{label}» ناموفق: {err}")
            link = st.session_state.get(ck, "")
            if link and kind == "wallet":
                wallet = link
            elif link:
                extra.append((label, link))

    texts = {}
    for plat in plats:
        rendered = render(p, plat, card, "", zarin, hidden, wallet, aap,
                          cfg["native_links"].get(plat, ""), extra)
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
        st.download_button("⬇️ دانلود عکس‌ها (زیپ)", st.session_state.zip, "images.zip")
