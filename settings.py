"""ذخیرهٔ تنظیمات (توکن، آیدی ادمین، آدرس سایت، کارت، زرین‌پال، کیف پول...)
اولویت: فایل settings.json  ←  متغیرهای محیطی  ←  پیش‌فرض.
توجه: روی Render رایگان فایل‌ها با هر راه‌اندازی مجدد پاک می‌شوند (Disk پولی لازم است)؛
برای ماندگاری همان مقادیر را در Environment هم بگذارید."""
import json
import os

FILE = os.environ.get("SETTINGS_FILE", "settings.json")

ENV = {
    "bale_token": "BALE_TOKEN", "admin_id": "BALE_OWNER_CHAT",
    "bale_chat_id": "BALE_CHAT_ID", "eitaa_token": "EITAA_TOKEN",
    "eitaa_chat_id": "EITAA_CHAT_ID", "site_url": "SITE_URL", "app_url": "APP_URL",
    "card": "CARD_NUMBER", "owner": "CARD_OWNER", "zarin_link": "ZARINPAL_LINK",
    "zarin_merchant": "ZARINPAL_MERCHANT", "wallet_token": "WALLET_TOKEN",
}
DEFAULTS = {
    "bale_token": "", "admin_id": "", "bale_chat_id": "", "eitaa_token": "",
    "eitaa_chat_id": "", "site_url": "https://paradisefilter.ir", "app_url": "",
    "card": "", "owner": "", "zarin_link": "", "zarin_merchant": "",
    "zarin_sandbox": False, "wallet_token": "", "platforms": ["بله"],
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
