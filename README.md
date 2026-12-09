# 🎄 Qorbobo sovg'asi — Professional deploy paketi

Telegram bot + Telegram Mini App + aiohttp API bitta Python jarayonida ishlaydi.

## Papka tuzilishi

- `bot.py` — aiogram 3 bot, majburiy obuna, admin va fon vazifalari.
- `api.py` — Telegram `initData` tekshiruvi, archa, test, sovg'a va maktublar API.
- `miniapp/index.html` — Mini App interfeysi.
- `certificate.py` — test natijasi sertifikati.
- `requirements.txt` — mosligi tekshirilgan paket versiyalari.
- `.python-version` — Python 3.12.8.
- `Procfile` — hosting start buyrug'i.

## Render'ga joylashtirish

1. GitHub repository'ga ushbu papkaning ICHIDAGI barcha fayllarini yuklang (`miniapp/index.html` yo'li saqlansin).
2. Render → New → Web Service → GitHub repository.
3. Runtime: Python.
4. Build Command: `python -m pip install --upgrade pip
pip install -r requirements.txt`
5. Start Command: `python bot.py`
6. Environment variables:
   - `BOT_TOKEN` = BotFather tokeni (maxfiy saqlang)
   - `CHANNELS` = `@Quvonch_mumin616`
   - `ADMIN_IDS` = ixtiyoriy admin IDlar, vergul bilan
   - `PYTHON_VERSION` = `3.12.8` (agar Render `.python-version` ni o'qimasa)
   - `DATABASE_PATH` = `qorbobo.db` (doimiy disk ishlatsangiz, masalan `/var/data/qorbobo.db`)
7. Deploy tugagach `https://...onrender.com/health` manzili `ok` qaytarishi kerak.

Render `RENDER_EXTERNAL_URL` ni beradi; bot shu HTTPS manzilni Mini App URL sifatida avtomatik oladi. Shuning uchun `WEBAPP_URL` ni odatda qo'lda kiritish shart emas.

## Muhim: kanal obunasi

Bot `@Quvonch_mumin616` kanalida administrator bo'lishi shart. Aks holda Telegram `getChatMember` orqali a'zolikni tekshirish ishonchli ishlamaydi.

## Ma'lumotlar bazasi

SQLite ishlatiladi. Hosting qayta deploy yoki restart qilinganda ma'lumotlar yo'qolmasligi uchun Render xizmatiga Persistent Disk ulang va `DATABASE_PATH` ni uning mount path ichiga, masalan `/var/data/qorbobo.db`, o'rnating. Persistent disk bo'lmasa, hostingning vaqtinchalik fayl tizimida ma'lumotlar yo'qolishi mumkin.

## Xavfsizlik

- `BOT_TOKEN` ni GitHub'ga, ZIP ichiga yoki chatga joylamang.
- `.env` faylini repository'ga yuklamang (`.gitignore` ichida).
- `BOT_TOKEN` faqat Render Environment bo'limida saqlansin.

## Lokal sinov

Python 3.12 bilan:

```bash
pip install -r requirements.txt
# BOT_TOKEN va CHANNELS environment o'zgaruvchilarini sozlang
python bot.py
```

Server: `http://localhost:8080/` va `http://localhost:8080/health`.
Mini App esa Telegram ichida haqiqiy `initData` bilan ishlaydi.
