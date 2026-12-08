"""ذخیرهٔ تنظیمات (توکن ربات، آیدی ادمین، آدرس سایت، روش‌های پرداخت...)
اولویت: فایل settings.json  ←  متغیرهای محیطی  ←  پیش‌فرض.
توجه: روی Render رایگان فایل‌ها با هر راه‌اندازی مجدد پاک می‌شوند (Disk پولی لازم است)؛
برای ماندگاری، مقادیر مهم را در Environment هم بگذارید."""
import json
import os

FILE = os.environ.get("SETTINGS_FILE", "settings.json")

ENV = {
    "bale_token": "BALE_TOKEN", "admin_id": "BALE_OWNER_CHAT",
    "bale_chat_id": "BALE_CHAT_ID", "eitaa_token": "EITAA_TOKEN",
    "eitaa_chat_id": "EITAA_CHAT_ID", "site_url": "SITE_URL", "app_url": "APP_URL",
    "card": "CARD_NUMBER", "zarin_link": "ZARINPAL_LINK",
    "zarin_merchant": "ZARINPAL_MERCHANT", "wallet_token": "WALLET_TOKEN",
    "digital_token": "DIGITAL_RIAL_TOKEN", "iran_token": "IRAN_WALLET_TOKEN",
    "aap_link": "AAP_LINK",
}
DEFAULTS = {
    "bale_token": "", "admin_id": "", "bale_chat_id": "", "eitaa_token": "",
    "eitaa_chat_id": "", "site_url": "https://paradisefilter.ir", "app_url": "",
    # اطلاعات روش‌های پرداخت
    "card": "", "zarin_link": "", "zarin_merchant": "", "zarin_sandbox": False,
    "aap_link": "", "wallet_token": "", "digital_token": "", "iran_token": "",
    # روشن/خاموش بودن هر روش
    "on_card": False, "on_zgw": False, "on_zlink": False, "on_aap": False,
    "on_wallet": False, "on_digital": False, "on_iran": False,
    # پیام‌رسان‌ها
    "platforms": [], "remember_platforms": False, "native_links": {},
}


def load():
    d = dict(DEFAULTS)
    for k, env in ENV.items():
        if os.environ.get(env):
            d[k] = os.environ[env]
    try:
        d.update(json.load(open(FILE, encoding="utf-8")))
    except Exception:
        pass
    return d


def save(d):
    with open(FILE, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    try:
        os.chmod(FILE, 0o600)
    except Exception:
        pass
