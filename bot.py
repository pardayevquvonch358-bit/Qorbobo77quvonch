"""
🎅 Qorbobo sovg'asi — Telegram bot
  • «Do'sting seni qanchalik biladi?» testi (tayyor + o'zingiz yozgan savollar)
  • 🖼 Natija sertifikati (rasm)
  • 🎅 Yashirin Qorbobo — guruhda sovg'a qur'asi
  • ⏳ Yangi yilgacha hisoblagich + kunlik eslatma
  • 📢 Majburiy obuna

Ishga tushirish:
    pip install -r requirements.txt
    export BOT_TOKEN="123456:ABC..."          (Windows: set BOT_TOKEN=...)
    python bot.py
"""
import asyncio
import csv
import html
import io
import json
import logging
import os
import random
import sqlite3
import time
from datetime import datetime, timedelta
from urllib.parse import quote
from zoneinfo import ZoneInfo

from aiogram import BaseMiddleware, Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatType, ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (BotCommand, BufferedInputFile, CallbackQuery, InlineKeyboardMarkup, MenuButtonWebApp,
                           Message, WebAppInfo)
from aiogram.utils.keyboard import InlineKeyboardBuilder

try:
    from certificate import make_certificate
    CERT_OK = True
except Exception:  # Pillow o'rnatilmagan bo'lsa ham bot ishlaydi
    CERT_OK = False

# ───────────────────────── SOZLAMALAR ─────────────────────────
def _load_env(path: str = ".env") -> None:
    """.env faylidan KEY=VALUE o'qiydi (token kodga yozilmaydi)."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env()
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
# Mini App manzili (HTTPS), masalan https://sizning-nom.github.io/qorbobo/  — bo'sh bo'lsa o'chiq
WEBAPP_URL = (os.getenv("WEBAPP_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").strip()
# Admin Telegram ID lari (vergul bilan). ID ni bilmasangiz, botga /id yozing.
ADMIN_IDS = {int(x) for x in (os.getenv("ADMIN_IDS") or "").replace(" ", "").split(",") if x.lstrip("-").isdigit()}
PORT = int(os.getenv("PORT", "8080"))
START_TIME = time.time()
CHANNEL_URL = "https://t.me/Quvonch_mumin616"
CHANNEL_TAG = "t.me/Quvonch_mumin616"
# Majburiy obuna kanallari (vergul bilan). Bot kanalda ADMIN bo'lishi shart. Bo'sh qoldirsangiz — o'chiq.
CHANNELS = [c.strip() for c in (os.getenv("CHANNELS") or "@Quvonch_mumin616").split(",") if c.strip()]
BROKEN: set[str] = set()  # bot tekshira olmagan kanallar (bot admin emas / nom xato)
TZ = ZoneInfo("Asia/Tashkent")
MAX_CUSTOM = 5          # egasi qo'sha oladigan o'z savollari soni
MAX_PLAYERS = 60        # Yashirin Qorbobo: eng ko'p ishtirokchi
BOT_USERNAME = ""

# ───────────────────────── SAVOLLAR ─────────────────────────
# (egasi uchun savol, do'st uchun savol, variantlar)
QUESTIONS = [
    ("Sevimli rangingiz qaysi?", "{n}ning sevimli rangi qaysi?",
     ["❤️ Qizil", "💙 Ko'k", "💚 Yashil", "🖤 Qora"]),
    ("Eng yoqtiradigan taomingiz?", "{n}ning eng yoqtiradigan taomi qaysi?",
     ["🍚 Osh", "🍜 Lag'mon", "🍕 Pitsa", "🍰 Shirinlik"]),
    ("Yilning eng yaxshi fasli?", "{n} uchun yilning eng yaxshi fasli qaysi?",
     ["❄️ Qish", "🌸 Bahor", "☀️ Yoz", "🍂 Kuz"]),
    ("Dam olish kunini qanday o'tkazasiz?", "{n} dam olish kunini qanday o'tkazadi?",
     ["😴 Uxlab", "👫 Do'stlar bilan", "🎮 Telefon/o'yin", "🚶 Sayr qilib"]),
    ("Eng katta orzuyingiz?", "{n}ning eng katta orzusi qaysi?",
     ["✈️ Sayohat", "💰 Katta boylik", "⭐ Mashhur bo'lish", "👨‍👩‍👧 Baxtli oila"]),
    ("Qaysi sovg'ani ko'proq xohlaysiz?", "{n} qaysi sovg'adan ko'proq xursand bo'ladi?",
     ["📱 Gadjet", "👕 Kiyim", "📚 Kitob", "🍬 Shirinliklar"]),
    ("Siz kimsiz?", "{n} kim?",
     ["🐓 Ertalabki qush", "🦉 Tungi boyo'g'li"]),
    ("Eng qo'rqadigan narsangiz?", "{n} eng ko'p nimadan qo'rqadi?",
     ["🏔 Balandlik", "🌑 Qorong'ilik", "🕷 Hasharot", "🚪 Yolg'izlik"]),
    ("Yangi yil kechasini qanday o'tkazasiz?", "{n} Yangi yil kechasini qanday o'tkazadi?",
     ["🏠 Oilam bilan", "🎉 Do'stlar bilan", "🛌 Uxlab", "🧳 Sayohatda"]),
    ("Sevimli ichimligingiz?", "{n}ning sevimli ichimligi qaysi?",
     ["🍵 Choy", "☕ Kofe", "🧃 Sharbat", "🥤 Kola"]),
]
N = len(QUESTIONS)

# ───────────────────────── SOVG'ALAR ─────────────────────────
def gift(score: int, total: int) -> tuple[str, str, str, str]:
    """-> (daraja, emoji sarlavha, oddiy sarlavha, izoh)"""
    r = score / total if total else 0
    if r >= 0.9:
        return "gold", "🏆 Oltin sovg'a", "Oltin sovg'a", "Siz Qorbobo'ning eng yaqin do'stisiz! Bu do'stlik haqiqiy."
    if r >= 0.7:
        return "box", "🎁 Katta sovg'a qutisi", "Katta sovg'a qutisi", "Juda yaxshi bilasiz! Qorbobo sizdan mamnun."
    if r >= 0.5:
        return "mandarin", "🍊 Mandarin va konfet", "Mandarin va konfet", "Yomon emas! Yana ko'proq suhbatlashing."
    if r >= 0.3:
        return "nuts", "🧦 Paypoq to'la yong'oq", "Paypoq to'la yong'oq", "Biroz bilasiz. Yangi yilgacha yaqinroq tanishib oling!"
    return "coal", "🪨 Bir bo'lak ko'mir", "Bir bo'lak ko'mir", "Voy! Qorbobo ko'mir qoldirdi. Do'stingiz bilan gaplashib ko'ring."


# ───────────────────────── KUNLIK TOPSHIRIQLAR ─────────────────────────
DAILY_TASKS = [
    "Bugun bir do'stingizga «Rahmat» deb yozing.",
    "Xonangizga Yangi yil bezagini osing.",
    "Eski suratlaringizdan birini topib, kimgadir yuboring.",
    "Bugun 3 ta yaxshi ish qiling.",
    "Oilangiz bilan issiq choy ustida suhbatlashing.",
    "Do'stingiz uchun kichik sovg'a g'oyasi o'ylab toping.",
    "Telefondan 10 daqiqa uzoqroq turing.",
    "Yangi yil uchun 3 ta maqsad yozing.",
    "Qo'shningizga tabassum bilan salom bering.",
    "Yangi yil dasturxoni uchun taomlar ro'yxatini tuzing.",
    "Kimningdir kunini yaxshi qiladigan xabar yuboring.",
    "Bugun yangi bir narsa o'rganing.",
    "Kiyimlaringizdan muhtojlarga ajrating.",
    "Do'stingizga Qorbobo testi havolasini yuboring.",
    "Kitobdan 10 bet o'qing.",
    "Bu yilning eng yaxshi 3 ta xotirasini yozing.",
    "Ko'p gaplashmagan yaqiningizga qo'ng'iroq qiling.",
    "Uyingizdagi bitta burchakni tartibga keltiring.",
    "Yangi yil tabrigini o'z qo'lingiz bilan yozing.",
    "Bugun 5000 qadam yuring.",
    "Kichkintoylarga ertak aytib bering.",
    "Sovg'alaringizni chiroyli o'rab qo'ying.",
    "Bugun hech kimni tanqid qilmang.",
    "Yaqinlaringizga sevimli taomini tayyorlab bering.",
    "Do'stlaringiz bilan «Yashirin Qorbobo» o'yinini boshlang.",
    "Yangi yil kechasi uchun dastur tuzing.",
    "Bu yil uchun kimgadir minnatdorchilik bildiring.",
    "Qorbobo uchun xat yozing: nimani xohlaysiz?",
    "Bugun erta uxlang, ertaga kuch to'plang.",
    "Eng yaxshi tabrik so'zlaringizni tayyorlang.",
    "Yangi yil arafasi! Hammaga yaxshi tilaklar yuboring 🎄",
]

# ───────────────────────── BAZA ─────────────────────────
# Render persistent disk yoki lokal fayl uchun bazaning manzili environment orqali beriladi.
DB_PATH = os.getenv("DATABASE_PATH", "qorbobo.db").strip() or "qorbobo.db"
_db_parent = os.path.dirname(os.path.abspath(DB_PATH))
os.makedirs(_db_parent, exist_ok=True)
db = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
db.execute("PRAGMA busy_timeout=30000")
db.execute("PRAGMA journal_mode=WAL")
db.executescript("""
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT, joined TEXT, blocked INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS banned(user INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS pending(user INTEGER PRIMARY KEY, arg TEXT);
CREATE TABLE IF NOT EXISTS answers(owner INTEGER, q INTEGER, a INTEGER, PRIMARY KEY(owner, q));
CREATE TABLE IF NOT EXISTS custom_q(owner INTEGER, idx INTEGER, text TEXT, opts TEXT, PRIMARY KEY(owner, idx));
CREATE TABLE IF NOT EXISTS progress(friend INTEGER, owner INTEGER, q INTEGER, score INTEGER,
                                    PRIMARY KEY(friend, owner));
CREATE TABLE IF NOT EXISTS attempts(owner INTEGER, friend INTEGER, name TEXT, score INTEGER, total INTEGER DEFAULT 10,
                                    PRIMARY KEY(owner, friend));
CREATE TABLE IF NOT EXISTS subs(user INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS games(id INTEGER PRIMARY KEY AUTOINCREMENT, chat INTEGER, organizer INTEGER,
                                 note TEXT, status TEXT, msg_id INTEGER);
CREATE TABLE IF NOT EXISTS players(game INTEGER, user INTEGER, name TEXT, username TEXT, PRIMARY KEY(game, user));
CREATE TABLE IF NOT EXISTS pairs(game INTEGER, giver INTEGER, receiver INTEGER, PRIMARY KEY(game, giver));
""")
for _alter in ("ALTER TABLE attempts ADD COLUMN total INTEGER DEFAULT 10",
               "ALTER TABLE users ADD COLUMN joined TEXT",
               "ALTER TABLE users ADD COLUMN blocked INTEGER DEFAULT 0"):
    try:  # eski bazadan o'tish
        db.execute(_alter)
        db.commit()
    except sqlite3.OperationalError:
        pass


def register_user(uid: int, name: str) -> None:
    today = datetime.now(TZ).strftime("%Y-%m-%d")
    db.execute(
        "INSERT INTO users(id, name, joined, blocked) VALUES(?,?,?,0) "
        "ON CONFLICT(id) DO UPDATE SET name=excluded.name, blocked=0, joined=COALESCE(users.joined, excluded.joined)",
        (uid, name or "Do'st", today),
    )
    db.commit()


def is_admin(uid: int) -> bool:
    return uid in ADMIN_IDS


def q(sql: str, args: tuple = ()):
    cur = db.execute(sql, args)
    db.commit()
    return cur.fetchall()


def insert(sql: str, args: tuple = ()) -> int:
    cur = db.execute(sql, args)
    db.commit()
    return cur.lastrowid


def esc(s) -> str:
    return html.escape(s or "", quote=False)


async def safe_edit(msg: Message, text: str, kb: InlineKeyboardMarkup | None = None):
    try:
        await msg.edit_text(text, reply_markup=kb)
    except TelegramBadRequest:
        pass  # "message is not modified" kabi xatolar


def owner_ready(owner: int) -> bool:
    return q("SELECT COUNT(*) FROM answers WHERE owner=? AND q<?", (owner, N))[0][0] == N


def custom_count(owner: int) -> int:
    return q("SELECT COUNT(*) FROM custom_q WHERE owner=?", (owner,))[0][0]


def total_questions(owner: int) -> int:
    return N + custom_count(owner)


def friend_question(owner: int, name: str, idx: int):
    """-> (matn, variantlar) yoki None"""
    if idx < N:
        _, other, opts = QUESTIONS[idx]
        return other.format(n=esc(name)), opts
    row = q("SELECT text, opts FROM custom_q WHERE owner=? AND idx=?", (owner, idx))
    if not row:
        return None
    return f"✍️ <b>{esc(name)}</b>ning o'z savoli:\n{esc(row[0][0])}", json.loads(row[0][1])


def link_for(owner: int) -> str:
    return f"https://t.me/{BOT_USERNAME}?start=q{owner}"


def share_url(link: str, text: str) -> str:
    return f"https://t.me/share/url?url={quote(link)}&text={quote(text)}"


# ───────────────────────── KLAVIATURALAR ─────────────────────────
def webapp_url() -> str:
    return f"{WEBAPP_URL}{'&' if '?' in WEBAPP_URL else '?'}bot={BOT_USERNAME}"


def main_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if WEBAPP_URL:
        kb.button(text="🎄 Archamni ochish", web_app=WebAppInfo(url=webapp_url()))
    kb.button(text="🎄 Test yaratish", callback_data="o_start")
    kb.button(text="🔗 Mening havolam", callback_data="my_link")
    kb.button(text="📊 Natijalar", callback_data="results")
    kb.button(text="🎅 Yashirin Qorbobo", callback_data="santa_info")
    kb.button(text="⏳ Yangi yilgacha", callback_data="countdown")
    kb.button(text="📢 Kanalimiz", url=CHANNEL_URL)
    kb.button(text="ℹ️ Yordam", callback_data="how")
    kb.adjust(*([1] if WEBAPP_URL else []), 1, 2, 2, 2)
    return kb.as_markup()


def owner_panel_kb(owner: int) -> InlineKeyboardMarkup:
    text = "🎅 Qorbobo sovg'asi: meni qanchalik bilasan? Testni yech!"
    kb = InlineKeyboardBuilder()
    kb.button(text="📤 Do'stlarga yuborish", url=share_url(link_for(owner), text))
    kb.button(text=f"✍️ O'z savolim ({custom_count(owner)}/{MAX_CUSTOM})", callback_data="add_q")
    kb.button(text="📊 Natijalar", callback_data="results")
    kb.button(text="🏠 Menyu", callback_data="menu")
    kb.adjust(1, 1, 2)
    return kb.as_markup()


def options_kb(prefix: str, idx: int, options: list[str]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for i, opt in enumerate(options):
        kb.button(text=opt, callback_data=f"{prefix}:{idx}:{i}")
    kb.adjust(1 if any(len(o) > 18 for o in options) else 2)
    return kb.as_markup()


# ───────────────────────── MATNLAR ─────────────────────────
WELCOME = (
    "🎅 <b>Qorbobo sovg'asi</b>ga xush kelibsiz!\n\n"
    "Qorbobo bir narsani bilmoqchi: <b>do'stlaringiz sizni qanchalik yaxshi taniydi?</b>\n\n"
    "1️⃣ O'zingiz haqingizda savollarga javob berasiz\n"
    "2️⃣ Havolani do'stlaringizga yuborasiz\n"
    "3️⃣ Ular sizni topishga harakat qiladi\n"
    "4️⃣ Natijaga qarab Qorbobo sertifikat va sovg'a (yoki ko'mir) beradi 🎁\n\n"
    "Bundan tashqari: 🎅 guruhda <b>Yashirin Qorbobo</b> qur'asi va ⏳ Yangi yilgacha hisoblagich."
)

HOW = (
    "ℹ️ <b>Qanday ishlaydi?</b>\n\n"
    "🎄 <b>Test.</b> 10 ta savolga o'zingiz haqingizda javob bering, so'ng "
    f"o'zingizning {MAX_CUSTOM} tagacha savolingizni qo'shing. Havolani do'stlarga yuboring.\n\n"
    "🖼 <b>Sertifikat.</b> Do'st testni tugatgach, ball va sovg'a yozilgan chiroyli sertifikat oladi.\n\n"
    "🎅 <b>Yashirin Qorbobo.</b> Botni guruhga qo'shing va guruhda /qorbobo yozing.\n\n"
    "⏳ <b>Hisoblagich.</b> /kun — Yangi yilgacha qancha qoldi. Kunlik eslatmani yoqishingiz mumkin.\n\n"
    "Buyruqlar: /menu, /kun, /qorbobo, /cancel"
)

router = Router()


# ───────────────────────── MAJBURIY OBUNA ─────────────────────────
async def missing_channels(bot: Bot, uid: int) -> list[str]:
    missing = []
    for ch in CHANNELS:
        try:
            mem = await bot.get_chat_member(ch, uid)
        except Exception as e:  # bot admin emas / kanal nomi xato: majburiy obuna uchun "obuna emas" deb hisoblaymiz
            logging.error("❌ %s kanalida obunani tekshirib bo'lmadi (bot ADMIN emasmi?): %s", ch, e)
            BROKEN.add(ch)
            missing.append(ch)
            continue
        BROKEN.discard(ch)
        ok = mem.status in ("creator", "administrator", "member") or (
            mem.status == "restricted" and getattr(mem, "is_member", False)
        )
        if not ok:
            missing.append(ch)
    return missing


def sub_kb(missing: list[str]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for ch in missing:
        kb.button(text=f"📢 {ch}", url=f"https://t.me/{ch.lstrip('@')}")
    kb.button(text="✅ Obunani tekshirish", callback_data="check_sub")
    kb.adjust(1)
    return kb.as_markup()


SUB_TEXT = (
    "🎅 Qorbobo o'yinida qatnashish uchun avval kanalimizga obuna bo'ling, "
    "keyin «✅ Obunani tekshirish» tugmasini bosing 👇"
)


class SubMiddleware(BaseMiddleware):
    """Faqat handler topilgan hodisalarda ishlaydi (inner middleware)."""

    async def __call__(self, handler, event, data):
        user = event.from_user
        if user and not user.is_bot:
            register_user(user.id, user.first_name)
            if q("SELECT 1 FROM banned WHERE user=?", (user.id,)) and not is_admin(user.id):
                if isinstance(event, Message):
                    return await event.answer("🚫 Siz botdan foydalanishdan chetlatilgansiz.")
                return await event.answer("🚫 Siz chetlatilgansiz.", show_alert=True)
            if is_admin(user.id):
                return await handler(event, data)
        if not CHANNELS or (isinstance(event, CallbackQuery) and event.data == "check_sub"):
            return await handler(event, data)

        in_private = (event.chat.type if isinstance(event, Message) else event.message.chat.type) == ChatType.PRIVATE
        if isinstance(event, Message) and not in_private:
            return await handler(event, data)  # guruhdagi buyruqlarni to'smaymiz

        missing = await missing_channels(data["bot"], user.id)
        if not missing:
            return await handler(event, data)

        if isinstance(event, Message):
            parts = (event.text or "").split(maxsplit=1)
            if parts and parts[0].startswith("/start") and len(parts) == 2:
                q("INSERT OR REPLACE INTO pending VALUES(?,?)", (user.id, parts[1]))
            await event.answer(SUB_TEXT, reply_markup=sub_kb(missing))
        elif in_private:
            await event.answer("Avval kanalga obuna bo'ling 📢", show_alert=True)
            await event.message.answer(SUB_TEXT, reply_markup=sub_kb(missing))
        else:  # guruhdagi tugma: faqat ogohlantirish
            await event.answer(f"Avval {', '.join(missing)} kanaliga obuna bo'ling 📢", show_alert=True)


router.message.middleware(SubMiddleware())
router.callback_query.middleware(SubMiddleware())


@router.callback_query(F.data == "check_sub")
async def cb_check_sub(c: CallbackQuery, bot: Bot):
    missing = await missing_channels(bot, c.from_user.id)
    if missing:
        if any(ch in BROKEN for ch in missing):
            return await c.answer(
                "⚠️ Bot kanalda admin emas, shuning uchun obunani tekshira olmayapti. "
                "Kanal egasi botni admin qilsin.", show_alert=True)
        return await c.answer("❌ Siz hali hamma kanallarga obuna bo'lmagansiz", show_alert=True)
    await c.answer("✅ Rahmat!")
    try:
        await c.message.delete()
    except Exception:
        pass
    row = q("SELECT arg FROM pending WHERE user=?", (c.from_user.id,))
    q("DELETE FROM pending WHERE user=?", (c.from_user.id,))
    arg = row[0][0] if row else ""
    if arg.startswith("q") and arg[1:].isdigit():
        return await friend_intro(c.message, int(arg[1:]), c.from_user.id)
    await c.message.answer(WELCOME, reply_markup=main_menu())


# ───────────────────────── /start, menyu ─────────────────────────
@router.message(CommandStart())
async def cmd_start(m: Message, command: CommandObject, state: FSMContext):
    await state.clear()
    arg = command.args or ""
    if arg.startswith("q") and arg[1:].isdigit():
        return await friend_intro(m, int(arg[1:]), m.from_user.id)
    if arg == "santa":
        return await m.answer("✅ Bot tayyor! Guruhga qaytib, «🙋 Qatnashaman» tugmasini bosing.")
    if arg.startswith("a") and arg[1:].isdigit():
        return await open_archa(m, int(arg[1:]))
    if arg == "create":
        return await start_owner_quiz(m, m.from_user.id)
    if arg == "kun":
        return await m.answer(countdown_text(), reply_markup=countdown_kb(m.from_user.id))
    await m.answer(WELCOME, reply_markup=main_menu())


async def open_archa(m: Message, owner: int):
    """Do'st havolasi: t.me/BOT?start=a<ID> — archa egasining Mini App'ini ochish tugmasi."""
    if not WEBAPP_URL:
        return await m.answer("Mini App hali sozlanmagan.")
    row = q("SELECT name FROM users WHERE id=?", (owner,))
    if not row:
        return await m.answer("😕 Bu archa topilmadi.", reply_markup=main_menu())
    kb = InlineKeyboardBuilder()
    kb.button(text=f"🎄 {row[0][0]}ning archasini ochish", web_app=WebAppInfo(url=f"{webapp_url()}&owner={owner}"))
    kb.button(text="🎄 Mening archam", web_app=WebAppInfo(url=webapp_url()))
    kb.adjust(1)
    await m.answer(
        f"🎅 <b>{esc(row[0][0])}</b> sizni archasiga taklif qildi!\n\n"
        "💌 Yangi yil maktubi yozing — u <b>1-yanvar 00:00</b> gacha hech kimga ochilmaydi.\n"
        "🧠 Uni qanchalik bilishingizni sinab ko'ring.\n🎁 Archaga sovg'a osing.",
        reply_markup=kb.as_markup(),
    )


@router.message(Command("app"))
async def cmd_app(m: Message):
    if not WEBAPP_URL:
        return await m.answer("Mini App hali sozlanmagan.")
    if m.chat.type != ChatType.PRIVATE:
        return await m.answer(f"🎮 Mini App'ni botning shaxsiy chatida oching: @{BOT_USERNAME}")
    kb = InlineKeyboardBuilder()
    kb.button(text="🎄 Archamni ochish", web_app=WebAppInfo(url=webapp_url()))
    await m.answer("🎄 Sizning archangiz: maktublar, test va sovg'alar 👇", reply_markup=kb.as_markup())


@router.message(Command("menu"))
async def cmd_menu(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("🎅 Asosiy menyu:", reply_markup=main_menu())


@router.message(Command("help"))
async def cmd_help(m: Message):
    await m.answer(HOW, reply_markup=main_menu())


@router.message(Command("cancel"))
async def cmd_cancel(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("Bekor qilindi.", reply_markup=main_menu())


@router.callback_query(F.data == "cancel")
async def cb_cancel(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.answer("Bekor qilindi.", reply_markup=main_menu())
    await c.answer()


@router.callback_query(F.data == "menu")
async def cb_menu(c: CallbackQuery):
    await c.message.answer("🎅 Asosiy menyu:", reply_markup=main_menu())
    await c.answer()


@router.callback_query(F.data == "how")
async def cb_how(c: CallbackQuery):
    await c.message.answer(HOW, reply_markup=main_menu())
    await c.answer()


# ───────────────────────── EGASI: tayyor savollar ─────────────────────────
async def start_owner_quiz(msg: Message, uid: int):
    for t in ("answers", "custom_q", "attempts", "progress"):
        q(f"DELETE FROM {t} WHERE owner=?", (uid,))
    await msg.answer("🎄 Boshladik! O'zingiz haqingizda halol javob bering.")
    await ask_owner(msg, 0)


@router.callback_query(F.data == "o_start")
async def cb_owner_start(c: CallbackQuery):
    await start_owner_quiz(c.message, c.from_user.id)
    await c.answer()


async def ask_owner(msg: Message, idx: int, edit: bool = False):
    self_q, _, opts = QUESTIONS[idx]
    text = f"❓ <b>{idx + 1}/{N}</b>\n{self_q}"
    kb = options_kb("o", idx, opts)
    if edit:
        await safe_edit(msg, text, kb)
    else:
        await msg.answer(text, reply_markup=kb)


@router.callback_query(F.data.regexp(r"^o:\d+:\d+$"))
async def cb_owner_answer(c: CallbackQuery):
    _, idx, a = c.data.split(":")
    idx, a = int(idx), int(a)
    uid = c.from_user.id
    done = q("SELECT COUNT(*) FROM answers WHERE owner=? AND q<?", (uid, N))[0][0]
    if idx != done or idx >= N:  # ikki marta bosilgan yoki eski tugma
        return await c.answer()
    q("INSERT OR REPLACE INTO answers VALUES(?,?,?)", (uid, idx, a))
    if idx + 1 < N:
        await ask_owner(c.message, idx + 1, edit=True)
    else:
        await safe_edit(
            c.message,
            "✅ <b>Tayyor!</b> Qorbobo savollaringizni qabul qildi.\n\n"
            f"🔗 Sizning havolangiz:\n{link_for(uid)}\n\n"
            f"✍️ Xohlasangiz, o'zingizning {MAX_CUSTOM} tagacha savolingizni qo'shing — "
            "do'stlaringiz uchun qiziqroq bo'ladi.",
            owner_panel_kb(uid),
        )
    await c.answer()


@router.callback_query(F.data == "my_link")
async def cb_my_link(c: CallbackQuery):
    uid = c.from_user.id
    if not owner_ready(uid):
        await c.message.answer("Avval savollarga javob bering 👇", reply_markup=main_menu())
    else:
        await c.message.answer(f"🔗 Havolangiz:\n{link_for(uid)}", reply_markup=owner_panel_kb(uid))
    await c.answer()


# ───────────────────────── EGASI: o'z savolini yozishi ─────────────────────────
class AddQ(StatesGroup):
    text = State()
    options = State()
    correct = State()


def cancel_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="❌ Bekor qilish", callback_data="cancel")
    return kb.as_markup()


@router.callback_query(F.data == "add_q")
async def cb_add_q(c: CallbackQuery, state: FSMContext):
    uid = c.from_user.id
    if not owner_ready(uid):
        await c.message.answer("Avval 10 ta asosiy savolga javob bering 👇", reply_markup=main_menu())
        return await c.answer()
    if custom_count(uid) >= MAX_CUSTOM:
        kb = InlineKeyboardBuilder()
        kb.button(text="🗑 Mening savollarimni o'chirish", callback_data="clear_custom")
        kb.button(text="🏠 Menyu", callback_data="menu")
        kb.adjust(1)
        await c.message.answer(f"Siz {MAX_CUSTOM} ta savol qo'shib bo'ldingiz.", reply_markup=kb.as_markup())
        return await c.answer()
    await state.set_state(AddQ.text)
    await c.message.answer(
        f"✍️ <b>Savol {custom_count(uid) + 1}/{MAX_CUSTOM}</b>\n\n"
        "O'zingiz haqingizda savol yozing. Masalan:\n"
        "<i>Mening sevimli qo'shig'im qaysi?</i>",
        reply_markup=cancel_kb(),
    )
    await c.answer()


@router.message(AddQ.text, F.text, ~F.text.startswith("/"))
async def add_q_text(m: Message, state: FSMContext):
    text = m.text.strip()
    if not 5 <= len(text) <= 120:
        return await m.answer("Savol 5 dan 120 gacha belgidan iborat bo'lsin. Qayta yozing:")
    await state.update_data(text=text)
    await state.set_state(AddQ.options)
    await m.answer(
        "Endi <b>variantlarni</b> yozing: har birini yangi qatordan, 2 tadan 4 tagacha.\n\n"
        "<i>Masalan:\nYolg'iz\nKo'k tuxum\nQo'shiq\nOq kema</i>",
        reply_markup=cancel_kb(),
    )


@router.message(AddQ.options, F.text, ~F.text.startswith("/"))
async def add_q_options(m: Message, state: FSMContext):
    opts = [o.strip() for o in m.text.split("\n") if o.strip()]
    if not 2 <= len(opts) <= 4 or any(len(o) > 40 for o in opts) or len(set(opts)) != len(opts):
        return await m.answer(
            "2 tadan 4 tagacha <b>turli</b> variant kerak, har biri 40 belgigacha. Qayta yozing:"
        )
    await state.update_data(opts=opts)
    await state.set_state(AddQ.correct)
    kb = InlineKeyboardBuilder()
    for i, o in enumerate(opts):
        kb.button(text=o, callback_data=f"cq:{i}")
    kb.button(text="❌ Bekor qilish", callback_data="cancel")
    kb.adjust(1)
    await m.answer("Endi <b>sizning</b> javobingiz qaysi? (to'g'ri javob)", reply_markup=kb.as_markup())


@router.callback_query(AddQ.correct, F.data.regexp(r"^cq:\d$"))
async def add_q_correct(c: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    uid, a = c.from_user.id, int(c.data.split(":")[1])
    if custom_count(uid) >= MAX_CUSTOM or a >= len(data.get("opts", [])):
        await state.clear()
        return await c.answer()
    idx = N + custom_count(uid)
    q("INSERT INTO custom_q VALUES(?,?,?,?)", (uid, idx, data["text"], json.dumps(data["opts"], ensure_ascii=False)))
    q("INSERT OR REPLACE INTO answers VALUES(?,?,?)", (uid, idx, a))
    await state.clear()
    await safe_edit(
        c.message,
        f"✅ Savol qo'shildi! Hozir testingizda <b>{total_questions(uid)}</b> ta savol bor.",
        owner_panel_kb(uid),
    )
    await c.answer()


@router.callback_query(F.data == "clear_custom")
async def cb_clear_custom(c: CallbackQuery):
    uid = c.from_user.id
    q("DELETE FROM custom_q WHERE owner=?", (uid,))
    q("DELETE FROM answers WHERE owner=? AND q>=?", (uid, N))
    await c.message.answer("🗑 O'z savollaringiz o'chirildi.", reply_markup=owner_panel_kb(uid))
    await c.answer()


# ───────────────────────── DO'ST: testni yechish ─────────────────────────
async def friend_intro(m: Message, owner: int, uid: int):
    if owner == uid:
        return await m.answer(
            "😄 Bu sizning o'z havolangiz! Uni do'stlaringizga yuboring.",
            reply_markup=owner_panel_kb(uid) if owner_ready(uid) else main_menu(),
        )
    row = q("SELECT name FROM users WHERE id=?", (owner,))
    if not row or not owner_ready(owner):
        return await m.answer("😕 Bu test topilmadi yoki hali tayyor emas.", reply_markup=main_menu())
    name, total = row[0][0], total_questions(owner)
    q("INSERT OR REPLACE INTO progress VALUES(?,?,?,?)", (uid, owner, 0, 0))
    await m.answer(
        f"🎅 <b>{esc(name)}</b> sizni Qorbobo testiga taklif qildi!\n\n"
        f"Siz {esc(name)}ni qanchalik yaxshi bilasiz? {total} ta savol, har bir to'g'ri javob — 1 ball. "
        "Omad! 🍀"
    )
    await ask_friend(m, owner, name, 0)


async def ask_friend(msg: Message, owner: int, name: str, idx: int, edit: bool = False):
    fq = friend_question(owner, name, idx)
    if not fq:
        return
    text, opts = fq
    text = f"❓ <b>{idx + 1}/{total_questions(owner)}</b>\n{text}"
    kb = options_kb(f"f{owner}", idx, opts)
    if edit:
        await safe_edit(msg, text, kb)
    else:
        await msg.answer(text, reply_markup=kb)


@router.callback_query(F.data.regexp(r"^f\d+:\d+:\d+$"))
async def cb_friend_answer(c: CallbackQuery, bot: Bot):
    head, idx, a = c.data.split(":")
    owner, idx, a = int(head[1:]), int(idx), int(a)
    uid = c.from_user.id
    row = q("SELECT q, score FROM progress WHERE friend=? AND owner=?", (uid, owner))
    if not row or row[0][0] != idx:
        return await c.answer("Bu savolga allaqachon javob berilgan")
    ans = q("SELECT a FROM answers WHERE owner=? AND q=?", (owner, idx))
    if not ans:  # egasi testni yangilagan
        q("DELETE FROM progress WHERE friend=? AND owner=?", (uid, owner))
        await c.answer("Bu test yangilangan. Havolani qayta oching.", show_alert=True)
        return
    hit = a == ans[0][0]
    score = row[0][1] + int(hit)
    q("UPDATE progress SET q=?, score=? WHERE friend=? AND owner=?", (idx + 1, score, uid, owner))
    await c.answer("✅ To'g'ri!" if hit else "❌ Xato")
    name = q("SELECT name FROM users WHERE id=?", (owner,))[0][0]
    total = total_questions(owner)

    if idx + 1 < total:
        return await ask_friend(c.message, owner, name, idx + 1, edit=True)

    # ── test tugadi ──
    fname = c.from_user.first_name or "Do'st"
    q("INSERT OR REPLACE INTO attempts VALUES(?,?,?,?,?)", (owner, uid, fname, score, total))
    tier, title, plain, comment = gift(score, total)
    caption = (
        f"🎅 <b>Natija: {score}/{total}</b>\n\n"
        f"Qorbobo sizga beradi:\n<b>{title}</b>\n<i>{comment}</i>\n\n"
        f"📢 {CHANNEL_TAG}"
    )
    kb = InlineKeyboardBuilder()
    kb.button(
        text="📤 Natijani ulashish",
        url=share_url(f"https://t.me/{BOT_USERNAME}", f"🎅 Men {name}ni {score}/{total} bilaman! Sen meni qanchalik bilasan?"),
    )
    kb.button(text="🎄 Men ham o'z testimni yarataman", callback_data="o_start")
    kb.adjust(1)

    sent = False
    if CERT_OK:
        try:
            img = await asyncio.to_thread(
                make_certificate, fname, name, score, total, tier, plain, comment, CHANNEL_TAG, BOT_USERNAME
            )
            await c.message.answer_photo(
                BufferedInputFile(img, "qorbobo_sertifikat.png"), caption=caption, reply_markup=kb.as_markup()
            )
            try:
                await c.message.delete()
            except Exception:
                pass
            sent = True
        except Exception as e:
            logging.error("Sertifikat xatosi: %s", e)
    if not sent:
        await safe_edit(c.message, caption, kb.as_markup())

    try:
        await bot.send_message(
            owner,
            f"🔔 <b>{esc(fname)}</b> sizning testingizni yechdi!\nNatija: <b>{score}/{total}</b> — {title}",
            reply_markup=owner_panel_kb(owner),
        )
    except Exception:
        pass


# ───────────────────────── NATIJALAR ─────────────────────────
@router.callback_query(F.data == "results")
async def cb_results(c: CallbackQuery):
    uid = c.from_user.id
    rows = q(
        "SELECT name, score, total FROM attempts WHERE owner=? ORDER BY CAST(score AS REAL)/total DESC, rowid LIMIT 15",
        (uid,),
    )
    if not rows:
        text = "📊 Hozircha hech kim testni yechmadi. Havolani do'stlarga yuboring!"
    else:
        medals = ["🥇", "🥈", "🥉"]
        lines = []
        for i, (name, score, total) in enumerate(rows):
            mark = medals[i] if i < 3 else f"{i + 1}."
            lines.append(f"{mark} {esc(name)} — <b>{score}/{total}</b> {gift(score, total)[1].split()[0]}")
        avg = round(sum(s / t for _, s, t in rows) / len(rows) * 100)
        text = "📊 <b>Sizni kim yaxshi biladi?</b>\n\n" + "\n".join(lines) + f"\n\nO'rtacha aniqlik: <b>{avg}%</b>"
    await c.message.answer(text, reply_markup=owner_panel_kb(uid) if owner_ready(uid) else main_menu())
    await c.answer()


# ───────────────────────── ⏳ YANGI YILGACHA HISOBLAGICH ─────────────────────────
def countdown_text() -> str:
    now = datetime.now(TZ)
    if now.month == 1 and now.day == 1:
        return "🎉🎄 <b>YANGI YIL MUBORAK!</b> 🎄🎉\n\nQorbobo sizga baxt, sog'liq va ko'p sovg'alar tilaydi! 🎁"
    target = datetime(now.year + 1, 1, 1, tzinfo=TZ)
    delta = target - now
    days, hours, mins = delta.days, delta.seconds // 3600, (delta.seconds % 3600) // 60
    start = datetime(now.year, 12, 1, tzinfo=TZ)
    frac = max(0.0, min(1.0, (now - start) / (target - start))) if now >= start else 0.0
    filled = round(frac * 10)
    bar = "🟩" * filled + "⬜" * (10 - filled)
    idx = (now.day - 1) if now.month == 12 else now.timetuple().tm_yday
    task = DAILY_TASKS[idx % len(DAILY_TASKS)]
    return (
        f"⏳ <b>Yangi yilgacha</b>\n\n"
        f"🎄 <b>{days}</b> kun  <b>{hours}</b> soat  <b>{mins}</b> daqiqa\n"
        f"{bar}\n\n"
        f"🎅 <b>Qorbobo topshirig'i:</b>\n{task}"
    )


def countdown_kb(uid: int) -> InlineKeyboardMarkup:
    on = bool(q("SELECT 1 FROM subs WHERE user=?", (uid,)))
    kb = InlineKeyboardBuilder()
    kb.button(text="🔕 Eslatmani o'chirish" if on else "🔔 Har kuni eslatib tur (09:00)", callback_data="toggle_sub")
    kb.button(text="🔄 Yangilash", callback_data="countdown_refresh")
    kb.adjust(1)
    return kb.as_markup()


@router.message(Command("kun"))
async def cmd_kun(m: Message):
    await m.answer(countdown_text(), reply_markup=countdown_kb(m.from_user.id))


@router.callback_query(F.data == "countdown")
async def cb_countdown(c: CallbackQuery):
    await c.message.answer(countdown_text(), reply_markup=countdown_kb(c.from_user.id))
    await c.answer()


@router.callback_query(F.data == "countdown_refresh")
async def cb_countdown_refresh(c: CallbackQuery):
    await safe_edit(c.message, countdown_text(), countdown_kb(c.from_user.id))
    await c.answer("Yangilandi")


@router.callback_query(F.data == "toggle_sub")
async def cb_toggle_sub(c: CallbackQuery):
    uid = c.from_user.id
    if q("SELECT 1 FROM subs WHERE user=?", (uid,)):
        q("DELETE FROM subs WHERE user=?", (uid,))
        await c.answer("🔕 Eslatma o'chirildi")
    else:
        q("INSERT OR IGNORE INTO subs VALUES(?)", (uid,))
        await c.answer("🔔 Har kuni soat 09:00 da eslatib turaman!", show_alert=True)
    await safe_edit(c.message, countdown_text(), countdown_kb(uid))


async def daily_loop(bot: Bot):
    """Har kuni Toshkent vaqti bilan 09:00 da obunachilarga yuboradi."""
    while True:
        now = datetime.now(TZ)
        nxt = now.replace(hour=9, minute=0, second=0, microsecond=0)
        if nxt <= now:
            nxt += timedelta(days=1)
        await asyncio.sleep((nxt - now).total_seconds())
        for (uid,) in q("SELECT user FROM subs"):
            try:
                await bot.send_message(uid, countdown_text(), reply_markup=countdown_kb(uid))
            except TelegramForbiddenError:
                q("DELETE FROM subs WHERE user=?", (uid,))
            except Exception as e:
                logging.warning("Eslatma yuborilmadi (%s): %s", uid, e)
            await asyncio.sleep(0.05)


# ───────────────────────── 🎅 YASHIRIN QORBOBO (guruh) ─────────────────────────
SANTA_INFO = (
    "🎅 <b>Yashirin Qorbobo</b>\n\n"
    "Guruhdagi do'stlar bir-birlariga <b>sirli sovg'a</b> beradi: kim kimga sovg'a berishini bot tasodifiy "
    "tanlaydi va har kimga <b>shaxsiy xabar</b> bilan yuboradi.\n\n"
    "1️⃣ Botni guruhga qo'shing (pastdagi tugma)\n"
    "2️⃣ Guruhda yozing: <code>/qorbobo</code>\n"
    "   Shart qo'shsangiz bo'ladi: <code>/qorbobo Byudjet 50 000 so'm, 25-dekabr</code>\n"
    "3️⃣ Hamma «🙋 Qatnashaman» ni bosadi (avval botga /start bosgan bo'lishi kerak)\n"
    "4️⃣ Tashkilotchi «🎲 Qur'a tashlash» ni bosadi — kamida 3 kishi kerak"
)


def santa_info_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Botni guruhga qo'shish", url=f"https://t.me/{BOT_USERNAME}?startgroup=true")
    kb.button(text="🏠 Menyu", callback_data="menu")
    kb.adjust(1)
    return kb.as_markup()


@router.callback_query(F.data == "santa_info")
async def cb_santa_info(c: CallbackQuery):
    await c.message.answer(SANTA_INFO, reply_markup=santa_info_kb())
    await c.answer()


def santa_text(gid: int) -> str:
    g = q("SELECT organizer, note, status FROM games WHERE id=?", (gid,))[0]
    org = q("SELECT name FROM users WHERE id=?", (g[0],))
    players = q("SELECT name FROM players WHERE game=? ORDER BY rowid", (gid,))
    lines = [f"🎅 <b>YASHIRIN QORBOBO</b>", f"Tashkilotchi: <b>{esc(org[0][0] if org else '—')}</b>"]
    if g[1]:
        lines.append(f"📝 Shart: <b>{esc(g[1])}</b>")
    lines.append("")
    if g[2] == "cancelled":
        lines.append("🚫 O'yin bekor qilindi.")
        return "\n".join(lines)
    lines.append(f"👥 Ishtirokchilar: <b>{len(players)}</b>")
    lines += [f"{i}. {esc(p[0])}" for i, p in enumerate(players, 1)]
    if g[2] == "done":
        lines += ["", "🎲 <b>Qur'a tashlandi!</b> Har kimga shaxsiy xabar yuborildi.",
                  "Xabar kelmagan bo'lsa, pastdagi tugmani bosing 👇"]
    else:
        lines += ["", "Qatnashish uchun «🙋 Qatnashaman» ni bosing.",
                  "⚠️ Avval botni oching va /start bosing, aks holda sovg'a manzilini yubora olmayman."]
    return "\n".join(lines)


def santa_kb(gid: int, status: str = "open") -> InlineKeyboardMarkup | None:
    kb = InlineKeyboardBuilder()
    if status == "open":
        kb.button(text="🙋 Qatnashaman", callback_data=f"sj:{gid}")
        kb.button(text="🚪 Chiqish", callback_data=f"sl:{gid}")
        kb.button(text="🎲 Qur'a tashlash", callback_data=f"sd:{gid}")
        kb.button(text="🗑 Bekor qilish", callback_data=f"sc:{gid}")
        kb.button(text="🤖 Botni ochish", url=f"https://t.me/{BOT_USERNAME}?start=santa")
        kb.adjust(2, 2, 1)
    elif status == "done":
        kb.button(text="📩 Qismatimni ko'rish", callback_data=f"sr:{gid}")
    else:
        return None
    return kb.as_markup()


async def santa_refresh(msg: Message, gid: int):
    status = q("SELECT status FROM games WHERE id=?", (gid,))[0][0]
    await safe_edit(msg, santa_text(gid), santa_kb(gid, status))


@router.message(Command("qorbobo", "santa"))
async def cmd_santa(m: Message, command: CommandObject):
    if m.chat.type == ChatType.PRIVATE:
        return await m.answer(SANTA_INFO, reply_markup=santa_info_kb())
    note = (command.args or "").strip()[:200]
    gid = insert(
        "INSERT INTO games(chat, organizer, note, status) VALUES(?,?,?,'open')",
        (m.chat.id, m.from_user.id, note),
    )
    msg = await m.answer(santa_text(gid), reply_markup=santa_kb(gid))
    q("UPDATE games SET msg_id=? WHERE id=?", (msg.message_id, gid))


def get_game(gid: int):
    r = q("SELECT organizer, status FROM games WHERE id=?", (gid,))
    return r[0] if r else None


@router.callback_query(F.data.regexp(r"^sj:\d+$"))
async def cb_santa_join(c: CallbackQuery, bot: Bot):
    gid = int(c.data[3:])
    g = get_game(gid)
    if not g or g[1] != "open":
        return await c.answer("Bu o'yin yopilgan.", show_alert=True)
    u = c.from_user
    if q("SELECT 1 FROM players WHERE game=? AND user=?", (gid, u.id)):
        return await c.answer("Siz allaqachon ro'yxatdasiz ✅")
    if q("SELECT COUNT(*) FROM players WHERE game=?", (gid,))[0][0] >= MAX_PLAYERS:
        return await c.answer(f"Eng ko'pi bilan {MAX_PLAYERS} kishi.", show_alert=True)
    try:  # shaxsiy xabar yuborib bo'lishini oldindan tekshiramiz
        await bot.send_message(
            u.id,
            "🎅 Siz <b>Yashirin Qorbobo</b> o'yiniga qo'shildingiz! Qur'a tashlanganda kimga sovg'a "
            "berishingiz shu yerga keladi. 🤫",
        )
    except (TelegramForbiddenError, TelegramBadRequest):
        return await c.answer(
            f"Avval botni oching: @{BOT_USERNAME} → Start bosing, keyin qayta «Qatnashaman» ni bosing.",
            show_alert=True,
        )
    q("INSERT INTO players VALUES(?,?,?,?)", (gid, u.id, u.first_name or "Do'st", u.username or ""))
    await c.answer("✅ Siz qo'shildingiz!")
    await santa_refresh(c.message, gid)


@router.callback_query(F.data.regexp(r"^sl:\d+$"))
async def cb_santa_leave(c: CallbackQuery):
    gid = int(c.data[3:])
    g = get_game(gid)
    if not g or g[1] != "open":
        return await c.answer("Bu o'yin yopilgan.", show_alert=True)
    q("DELETE FROM players WHERE game=? AND user=?", (gid, c.from_user.id))
    await c.answer("Ro'yxatdan chiqdingiz")
    await santa_refresh(c.message, gid)


@router.callback_query(F.data.regexp(r"^sc:\d+$"))
async def cb_santa_cancel(c: CallbackQuery):
    gid = int(c.data[3:])
    g = get_game(gid)
    if not g or g[1] != "open":
        return await c.answer("Bu o'yin yopilgan.", show_alert=True)
    if c.from_user.id != g[0]:
        return await c.answer("Faqat tashkilotchi bekor qila oladi.", show_alert=True)
    q("UPDATE games SET status='cancelled' WHERE id=?", (gid,))
    await c.answer("Bekor qilindi")
    await santa_refresh(c.message, gid)


@router.callback_query(F.data.regexp(r"^sd:\d+$"))
async def cb_santa_draw(c: CallbackQuery, bot: Bot):
    gid = int(c.data[3:])
    g = get_game(gid)
    if not g or g[1] != "open":
        return await c.answer("Bu o'yin yopilgan.", show_alert=True)
    if c.from_user.id != g[0]:
        return await c.answer("Faqat tashkilotchi qur'a tashlay oladi.", show_alert=True)
    players = q("SELECT user, name, username FROM players WHERE game=? ORDER BY rowid", (gid,))
    if len(players) < 3:
        return await c.answer("Kamida 3 kishi kerak.", show_alert=True)

    # bitta katta halqa: hech kim o'ziga tushmaydi, hamma bir marta beradi va oladi
    order = players[:]
    random.SystemRandom().shuffle(order)
    for i, giver in enumerate(order):
        q("INSERT OR REPLACE INTO pairs VALUES(?,?,?)", (gid, giver[0], order[(i + 1) % len(order)][0]))
    q("UPDATE games SET status='done' WHERE id=?", (gid,))
    await c.answer("🎲 Qur'a tashlandi!")

    note = q("SELECT note FROM games WHERE id=?", (gid,))[0][0]
    group = esc(c.message.chat.title or "guruh")
    failed = []
    for i, giver in enumerate(order):
        rec = order[(i + 1) % len(order)]
        who = f"<b>{esc(rec[1])}</b>" + (f" (@{esc(rec[2])})" if rec[2] else "")
        text = (
            f"🎅 <b>Yashirin Qorbobo</b> — {group}\n\n"
            f"Siz sovg'a tayyorlaysiz:\n🎁 {who}\n"
            + (f"\n📝 Shart: {esc(note)}\n" if note else "")
            + "\n🤫 Sirni hech kimga aytmang!"
        )
        try:
            await bot.send_message(giver[0], text)
        except Exception:
            failed.append(giver[1])
        await asyncio.sleep(0.05)

    await santa_refresh(c.message, gid)
    if failed:
        await c.message.answer(
            "⚠️ Shaxsiy xabar yetib bormadi: <b>" + esc(", ".join(failed)) + "</b>\n"
            f"Botni oching (@{BOT_USERNAME}) va «📩 Qismatimni ko'rish» tugmasini bosing."
        )


@router.callback_query(F.data.regexp(r"^sr:\d+$"))
async def cb_santa_reveal(c: CallbackQuery):
    gid = int(c.data[3:])
    row = q(
        "SELECT p.name, p.username FROM pairs r JOIN players p ON p.game=r.game AND p.user=r.receiver "
        "WHERE r.game=? AND r.giver=?",
        (gid, c.from_user.id),
    )
    if not row:
        return await c.answer("Siz bu o'yin ro'yxatida yo'qsiz.", show_alert=True)
    name, uname = row[0]
    await c.answer(f"🎁 Siz {name}{' (@' + uname + ')' if uname else ''} ga sovg'a berasiz. Sirni saqlang! 🤫",
                   show_alert=True)


# ───────────────────────── 🛠 ADMIN PANEL ─────────────────────────
class AdminSt(StatesGroup):
    broadcast = State()
    confirm = State()
    ban = State()


def admin_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="📊 Statistika", callback_data="ad:stats")
    kb.button(text="📣 Xabar yuborish", callback_data="ad:bc")
    kb.button(text="🏆 Top foydalanuvchilar", callback_data="ad:top")
    kb.button(text="📥 Foydalanuvchilar (CSV)", callback_data="ad:csv")
    kb.button(text="🚫 Ban / Unban", callback_data="ad:ban")
    kb.button(text="🔧 Tizim holati", callback_data="ad:sys")
    kb.adjust(1, 1, 2, 1, 1)
    return kb.as_markup()


def one(sql: str, args: tuple = ()):
    return q(sql, args)[0][0] or 0


def stats_text() -> str:
    now = datetime.now(TZ)
    today, week = now.strftime("%Y-%m-%d"), (now - timedelta(days=7)).strftime("%Y-%m-%d")
    avg = q("SELECT AVG(CAST(score AS REAL)/total) FROM attempts WHERE total>0")[0][0]
    owners = one("SELECT COUNT(*) FROM (SELECT owner FROM answers WHERE q<? GROUP BY owner HAVING COUNT(*)=?)", (N, N))
    done_games = one("SELECT COUNT(*) FROM games WHERE status=?", ("done",))
    return (
        "🛠 <b>ADMIN PANEL</b>\n\n"
        f"👥 Foydalanuvchilar: <b>{one('SELECT COUNT(*) FROM users')}</b>\n"
        f"   • bugun: <b>{one('SELECT COUNT(*) FROM users WHERE joined=?', (today,))}</b>, "
        f"7 kunda: <b>{one('SELECT COUNT(*) FROM users WHERE joined>=?', (week,))}</b>\n"
        f"   • botni bloklagan: <b>{one('SELECT COUNT(*) FROM users WHERE blocked=1')}</b>, "
        f"ban: <b>{one('SELECT COUNT(*) FROM banned')}</b>\n\n"
        "🎄 <b>Bot testi</b>\n"
        f"   • test yaratganlar: <b>{owners}</b>\n"
        f"   • yechilgan testlar: <b>{one('SELECT COUNT(*) FROM attempts')}</b> "
        f"(o'rtacha {round((avg or 0) * 100)}%)\n"
        f"   • o'z savollari: <b>{one('SELECT COUNT(*) FROM custom_q')}</b>\n\n"
        "🎅 <b>Archa Mini App</b>\n"
        f"   • maktublar: <b>{one('SELECT COUNT(*) FROM ar_letters')}</b>\n"
        f"   • bezaklar: <b>{one('SELECT COUNT(*) FROM ar_orn')}</b>\n"
        f"   • archa testlari: <b>{one('SELECT COUNT(*) FROM ar_att')}</b>\n\n"
        "🎁 <b>Yashirin Qorbobo</b>\n"
        f"   • o'yinlar: <b>{one('SELECT COUNT(*) FROM games')}</b> "
        f"(qur'a tashlangan: {done_games})\n"
        f"   • ishtirokchilar: <b>{one('SELECT COUNT(*) FROM players')}</b>\n"
        f"🔔 Kunlik eslatma obunachilari: <b>{one('SELECT COUNT(*) FROM subs')}</b>"
    )


async def admin_only(c: CallbackQuery) -> bool:
    if not is_admin(c.from_user.id):
        await c.answer("🚫 Faqat adminlar uchun", show_alert=True)
        return False
    return True


@router.message(Command("id"))
async def cmd_id(m: Message):
    await m.answer(f"🆔 Sizning Telegram ID: <code>{m.from_user.id}</code>")


@router.message(Command("admin"))
async def cmd_admin(m: Message, state: FSMContext):
    await state.clear()
    if m.chat.type != ChatType.PRIVATE:
        return
    if not ADMIN_IDS:
        return await m.answer(
            "⚙️ Admin hali sozlanmagan.\n"
            f"Sizning ID: <code>{m.from_user.id}</code>\n"
            f"<code>.env</code> fayliga yozing: <code>ADMIN_IDS={m.from_user.id}</code> va botni qayta ishga tushiring."
        )
    if not is_admin(m.from_user.id):
        return await m.answer("🚫 Bu bo'lim faqat adminlar uchun.")
    await m.answer(stats_text(), reply_markup=admin_kb())


# --- xabar yuborish (reklama / e'lon) ---
@router.callback_query(F.data == "ad:bc")
async def ad_bc(c: CallbackQuery, state: FSMContext):
    if not await admin_only(c):
        return
    await state.set_state(AdminSt.broadcast)
    await c.message.answer(
        "📣 Hammaga yuboriladigan xabarni yuboring (matn, rasm, video — istalgani).\nBekor qilish: /cancel"
    )
    await c.answer()


@router.message(AdminSt.broadcast)
async def ad_bc_msg(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    if m.text and m.text.startswith("/"):
        return await m.answer("Xabarni yuboring yoki /cancel bosing.")
    await state.update_data(chat=m.chat.id, mid=m.message_id)
    await state.set_state(AdminSt.confirm)
    total = one("SELECT COUNT(*) FROM users WHERE blocked=0 AND id NOT IN (SELECT user FROM banned)")
    await m.copy_to(m.chat.id)  # ko'rib chiqish
    kb = InlineKeyboardBuilder()
    kb.button(text=f"✅ {total} kishiga yuborish", callback_data="ad:go")
    kb.button(text="❌ Bekor qilish", callback_data="ad:no")
    kb.adjust(1)
    await m.answer("👆 Shunday ko'rinadi. Yuboraymi?", reply_markup=kb.as_markup())


@router.callback_query(AdminSt.confirm, F.data == "ad:no")
async def ad_no(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.answer("Bekor qilindi.", reply_markup=admin_kb())
    await c.answer()


@router.callback_query(AdminSt.confirm, F.data == "ad:go")
async def ad_go(c: CallbackQuery, state: FSMContext, bot: Bot):
    if not await admin_only(c):
        return
    data = await state.get_data()
    await state.clear()
    ids = [r[0] for r in q("SELECT id FROM users WHERE blocked=0 AND id NOT IN (SELECT user FROM banned)")]
    status = await c.message.answer(f"📤 Yuborilmoqda… 0/{len(ids)}")
    await c.answer()
    asyncio.create_task(run_broadcast(bot, status, data["chat"], data["mid"], ids))


async def run_broadcast(bot: Bot, status: Message, src_chat: int, src_mid: int, ids: list[int]):
    sent = failed = 0
    t0 = time.time()
    for i, uid in enumerate(ids, 1):
        try:
            await bot.copy_message(uid, src_chat, src_mid)
            sent += 1
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after + 1)
            try:
                await bot.copy_message(uid, src_chat, src_mid)
                sent += 1
            except Exception:
                failed += 1
        except (TelegramForbiddenError, TelegramBadRequest):
            q("UPDATE users SET blocked=1 WHERE id=?", (uid,))
            failed += 1
        except Exception:
            failed += 1
        if i % 50 == 0:
            await safe_edit(status, f"📤 Yuborilmoqda… {i}/{len(ids)}")
        await asyncio.sleep(0.05)  # Telegram limiti: ~30 xabar/soniya
    await safe_edit(
        status,
        f"✅ <b>Tugadi!</b>\nYuborildi: <b>{sent}</b>\nYetmadi: <b>{failed}</b>\nVaqt: {int(time.time() - t0)} soniya",
        admin_kb(),
    )


# --- boshqa bo'limlar ---
@router.callback_query(F.data == "ad:stats")
async def ad_stats(c: CallbackQuery):
    if await admin_only(c):
        await safe_edit(c.message, stats_text(), admin_kb())
        await c.answer("Yangilandi")


@router.callback_query(F.data == "ad:top")
async def ad_top(c: CallbackQuery):
    if not await admin_only(c):
        return
    rows = q(
        "SELECT u.name, COUNT(a.friend), AVG(CAST(a.score AS REAL)/a.total) FROM attempts a "
        "JOIN users u ON u.id=a.owner WHERE a.total>0 GROUP BY a.owner ORDER BY COUNT(a.friend) DESC LIMIT 10"
    )
    arch = q(
        "SELECT u.name, COUNT(*) FROM ar_letters l JOIN users u ON u.id=l.owner GROUP BY l.owner "
        "ORDER BY COUNT(*) DESC LIMIT 5"
    )
    text = "🏆 <b>Eng faol test egalari</b>\n\n" + (
        "\n".join(f"{i}. {esc(n)} — {cnt} ta natija, o'rtacha {round((avg or 0) * 100)}%" for i, (n, cnt, avg) in enumerate(rows, 1))
        or "Hali yo'q"
    )
    text += "\n\n💌 <b>Eng ko'p maktub olgan archalar</b>\n\n" + (
        "\n".join(f"{i}. {esc(n)} — {cnt} ta maktub" for i, (n, cnt) in enumerate(arch, 1)) or "Hali yo'q"
    )
    await safe_edit(c.message, text, admin_kb())
    await c.answer()


@router.callback_query(F.data == "ad:csv")
async def ad_csv(c: CallbackQuery):
    if not await admin_only(c):
        return
    owners = {r[0] for r in q("SELECT owner FROM answers GROUP BY owner HAVING COUNT(*)>=?", (N,))}
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "ism", "qo'shilgan", "bloklagan", "test_yaratgan", "ban"])
    banned = {r[0] for r in q("SELECT user FROM banned")}
    for uid, name, joined, blocked in q("SELECT id, name, joined, blocked FROM users ORDER BY rowid"):
        w.writerow([uid, name, joined or "", blocked, int(uid in owners), int(uid in banned)])
    data = ("\ufeff" + buf.getvalue()).encode("utf-8")
    await c.message.answer_document(BufferedInputFile(data, "foydalanuvchilar.csv"), caption="📥 Foydalanuvchilar ro'yxati")
    await c.answer()


@router.callback_query(F.data == "ad:ban")
async def ad_ban(c: CallbackQuery, state: FSMContext):
    if not await admin_only(c):
        return
    await state.set_state(AdminSt.ban)
    banned = [str(r[0]) for r in q("SELECT user FROM banned ORDER BY rowid DESC LIMIT 20")]
    await c.message.answer(
        "🚫 Ban qilinadigan (yoki bandan chiqariladigan) foydalanuvchining <b>Telegram ID</b> sini yuboring.\n"
        f"Hozir ban: {', '.join(banned) if banned else 'yo‘q'}\nBekor qilish: /cancel"
    )
    await c.answer()


@router.message(AdminSt.ban)
async def ad_ban_msg(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    txt = (m.text or "").strip()
    if not txt.isdigit():
        return await m.answer("Faqat raqamli ID yuboring yoki /cancel bosing.")
    uid = int(txt)
    await state.clear()
    if is_admin(uid):
        return await m.answer("Adminni ban qilib bo'lmaydi.", reply_markup=admin_kb())
    if q("SELECT 1 FROM banned WHERE user=?", (uid,)):
        q("DELETE FROM banned WHERE user=?", (uid,))
        await m.answer(f"✅ <code>{uid}</code> bandan chiqarildi.", reply_markup=admin_kb())
    else:
        q("INSERT OR IGNORE INTO banned VALUES(?)", (uid,))
        await m.answer(f"🚫 <code>{uid}</code> ban qilindi.", reply_markup=admin_kb())


@router.callback_query(F.data == "ad:sys")
async def ad_sys(c: CallbackQuery, bot: Bot):
    if not await admin_only(c):
        return
    me = await bot.get_me()
    lines = []
    for ch in CHANNELS:
        try:
            mem = await bot.get_chat_member(ch, me.id)
            lines.append(f"{'✅' if mem.status in ('administrator', 'creator') else '❌ admin emas'} {ch}")
        except Exception:
            lines.append(f"❌ {ch} (kirib bo'lmadi)")
    up = int(time.time() - START_TIME)
    size = os.path.getsize("qorbobo.db") / 1024 if os.path.exists("qorbobo.db") else 0
    await safe_edit(
        c.message,
        "🔧 <b>Tizim holati</b>\n\n"
        f"🤖 @{me.username}\n⏱ Ishlash vaqti: {up // 3600} soat {up % 3600 // 60} daqiqa\n"
        f"🗄 Baza: {size:.0f} KB\n🖼 Sertifikat: {'✅' if CERT_OK else '❌ (Pillow yo‘q)'}\n"
        f"🎄 Mini App: {WEBAPP_URL or '❌ sozlanmagan (WEBAPP_URL)'}\n"
        f"👮 Adminlar: {len(ADMIN_IDS)}\n\n📢 <b>Majburiy kanallar</b>\n" + ("\n".join(lines) or "o'chiq"),
        admin_kb(),
    )
    await c.answer()


# ───────────────────────── 🎉 YANGI YIL: maktublar ochilganda xabar ─────────────────────────
async def newyear_loop(bot: Bot):
    """Har daqiqa tekshiradi: ochilish vaqti kelgan maktublari bor archa egalariga xabar yuboradi."""
    while True:
        await asyncio.sleep(60)
        try:
            now = int(time.time())
            for (owner,) in q("SELECT DISTINCT owner FROM ar_letters WHERE unlock<=? AND notified=0", (now,)):
                cnt = one("SELECT COUNT(*) FROM ar_letters WHERE owner=? AND unlock<=? AND notified=0", (owner, now))
                kb = InlineKeyboardBuilder()
                if WEBAPP_URL:
                    kb.button(text="💌 Maktublarni o'qish", web_app=WebAppInfo(url=webapp_url()))
                try:
                    await bot.send_message(
                        owner,
                        f"🎉🎄 <b>Yangi yil muborak!</b>\n\nArchangizdagi <b>{cnt} ta maktub</b> ochildi! "
                        "Ularni hoziroq o'qing 💌",
                        reply_markup=kb.as_markup() if WEBAPP_URL else None,
                    )
                except TelegramForbiddenError:
                    pass
                except Exception as e:
                    logging.warning("Yangi yil xabari yuborilmadi (%s): %s", owner, e)
                q("UPDATE ar_letters SET notified=1 WHERE owner=? AND unlock<=?", (owner, now))
                await asyncio.sleep(0.05)
        except Exception as e:
            logging.error("newyear_loop: %s", e)


# ───────────────────────── ISHGA TUSHIRISH ─────────────────────────
async def main():
    global BOT_USERNAME
    if not BOT_TOKEN or ":" not in BOT_TOKEN:
        raise SystemExit("BOT_TOKEN topilmadi. .env faylga BOT_TOKEN=... yozing (.env.example ga qarang).")
    logging.basicConfig(level=logging.INFO)
    if not CERT_OK:
        logging.warning("Pillow topilmadi: sertifikat o'chiq. `pip install pillow`")
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    me = await bot.get_me()
    BOT_USERNAME = me.username
    for ch in CHANNELS:  # ishga tushishda tekshiramiz
        try:
            mem = await bot.get_chat_member(ch, me.id)
            if mem.status not in ("administrator", "creator"):
                logging.error("❌ Bot %s kanalida ADMIN emas! Majburiy obuna ishlamaydi.", ch)
            else:
                logging.info("✅ Majburiy obuna kanali tayyor: %s", ch)
        except Exception as e:
            logging.error("❌ %s kanaliga kirib bo'lmadi: %s (nomi to'g'rimi? bot admin qilinganmi?)", ch, e)
    dp = Dispatcher()
    dp.include_router(router)
    await bot.delete_webhook(drop_pending_updates=True)
    await bot.set_my_commands([
        BotCommand(command="start", description="🎅 Boshlash"),
        BotCommand(command="app", description="🎄 Mening archam"),
        BotCommand(command="menu", description="🏠 Asosiy menyu"),
        BotCommand(command="kun", description="⏳ Yangi yilgacha"),
        BotCommand(command="qorbobo", description="🎁 Yashirin Qorbobo (guruhda)"),
        BotCommand(command="help", description="ℹ️ Yordam"),
    ])
    if WEBAPP_URL:
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(text="🎄 Archa", web_app=WebAppInfo(url=webapp_url()))
        )
    # Archa Mini App: API + sahifa shu jarayonda ishlaydi
    from aiohttp import web
    import api as archa_api
    web_app = archa_api.create_web_app(
        bot, db, BOT_TOKEN, CHANNELS, ADMIN_IDS,
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "miniapp", "index.html"),
        missing_channels, register_user, dev=False,
    )
    runner = web.AppRunner(web_app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    logging.info("🌐 Mini App serveri: port %s%s", PORT, f" ({WEBAPP_URL})" if WEBAPP_URL else " (WEBAPP_URL sozlanmagan)")
    asyncio.create_task(newyear_loop(bot))
    asyncio.create_task(daily_loop(bot))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
