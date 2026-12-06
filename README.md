# ربات پارادایس فیلتر — ساخت پست محصول برای پیام‌رسان‌ها

## فایل‌ها
| فایل | کار |
|---|---|
| app.py | وب‌اپ اصلی (Streamlit) + صفحهٔ پرداخت خریدار |
| post_product_v2.py | خواندن صفحهٔ محصول، هشتگ، ارسال به بله/ایتا |
| render.py | ساخت متن برای هر پیام‌رسان (جدول PLATFORMS) |
| pay.py | زرین‌پال، کیف پول بله، توکن امضاشده |
| settings.py | ذخیرهٔ تنظیمات |
| bot_server.py | (اختیاری) ربات بله با زمان‌بندی؛ جدا از وب‌اپ |
| requirements.txt | کتابخانه‌ها |

## اجرا روی کامپیوتر (ویندوز/لینوکس)
```
pip install -r requirements.txt
set APP_PASSWORD=رمز-دلخواه          (لینوکس/مک: export APP_PASSWORD=رمز-دلخواه)
streamlit run app.py
```
بعد آدرس `http://localhost:8501` را باز کنید.

## اجرا روی گوشی (Termux)
```
pkg update -y && pkg install -y python
pip install -r requirements.txt
export APP_PASSWORD=رمز-دلخواه
streamlit run app.py --server.port 8501
```

## اجرا روی Render
1. فایل‌ها را در یک مخزن **Private** گیت‌هاب بگذارید.
2. در Render: New ← **Web Service** ← مخزن را وصل کنید.
3. Build Command: `pip install -r requirements.txt`
4. Start Command: `streamlit run app.py --server.port $PORT --server.address 0.0.0.0`
5. Environment: `APP_PASSWORD` (الزامی). اختیاری برای ماندگاری: `BALE_TOKEN`, `BALE_OWNER_CHAT`,
   `SITE_URL`, `APP_URL`, `CARD_NUMBER`, `CARD_OWNER`, `ZARINPAL_LINK`, `ZARINPAL_MERCHANT`, `WALLET_TOKEN`
6. Deploy؛ آدرس سرویس را در تنظیمات برنامه در خانهٔ «آدرس همین برنامه» بنویسید.

## شروع کار
1. در بله از **BotFather** ربات بسازید، توکن را بردارید. به ربات یک پیام بدهید.
2. برنامه را باز کنید، رمز را بزنید، بخش ⚙️ تنظیمات: توکن را بنویسید، «پیدا کردن آیدی من» را بزنید،
   آیدی را در «آیدی عددی ادمین» بگذارید، سایت/کارت/زرین‌پال را پر کنید، **ذخیره**.
3. لینک محصول ← «استخراج اطلاعات» ← پیام‌رسان‌ها را انتخاب کنید ← «ارسال به ربات بله من».
4. پست را از ربات بله فوروارد یا کپی کنید و دستی منتشر کنید.

## زمان‌بندی (اختیاری، ربات جدا)
```
export BALE_TOKEN=...  ADMIN_IDS=آیدی_عددی
python bot_server.py
```
سپس به ربات بله بنویسید: `لینک بله 18:30` (دستورها: /id /list /cancel N /preview لینک).
توجه: `bot_server.py` و کیف پول بله هر دو از getUpdates استفاده می‌کنند؛ همزمان با یک توکن اجرا نکنید.

## نکته‌ها
- زرین‌پال: ابتدا «حالت آزمایشی (sandbox)» را امتحان کنید. ممکن است از سرور خارج ایران رد شود.
- کیف پول بله: برنامه باید همیشه روشن باشد. توکن تست: `WALLET-TEST-1111111111111111`.
- ایتا از IP خارج ایران ممکن است کار نکند.
- توکن‌ها و مرچنت‌کد را هرگز در گیت‌هاب یا گفتگو منتشر نکنید.
- قالب‌بندی هر پیام‌رسان با تقریب نوشته شده؛ اگر درست نمایش داده نشد جدول `PLATFORMS` در `render.py` را اصلاح کنید.
