"""
🎄 Archa Mini App backend (aiohttp). Bot bilan BIR jarayonda ishlaydi va Mini App faylini ham tarqatadi.

Mantiq `Api.route()` ichida (sinash oson), aiohttp qatlami esa faqat:
  • Telegram initData'ni tekshiradi (HMAC)  • majburiy obunani tekshiradi
  • bildirishnomalarni botdan yuboradi      • miniapp/index.html ni beradi
"""
import asyncio
import hashlib
import hmac
import json
import logging
import random
import time
from datetime import datetime
from urllib.parse import parse_qsl
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Tashkent")
SET_N = 8            # egasi javob beradigan savollar soni
MAX_LETTERS = 3      # bitta do'st bitta archaga yozadigan maktublar
MAX_LEN = 300        # maktub uzunligi
ORN_MAX = 30         # archada ko'rinadigan bezaklar soni

# (savol, variantlar) — egasi o'zi haqida javob beradi, do'st "u haqida" taxmin qiladi
BANK = [
    ("Sevimli rangi qaysi?", ["Qizil", "Ko'k", "Yashil", "Qora"]),
    ("Eng yoqtirgan taomi?", ["Osh", "Lag'mon", "Pitsa", "Shirinlik"]),
    ("Yilning eng yaxshi fasli?", ["Qish", "Bahor", "Yoz", "Kuz"]),
    ("Dam olish kunini qanday o'tkazadi?", ["Uxlab", "Do'stlar bilan", "Telefonda", "Sayr qilib"]),
    ("Eng katta orzusi?", ["Sayohat", "Katta boylik", "Mashhur bo'lish", "Baxtli oila"]),
    ("Eng ko'p nimadan qo'rqadi?", ["Balandlik", "Qorong'ilik", "Hasharot", "Yolg'izlik"]),
    ("U kim?", ["Ertalabki qush", "Tungi boyo'g'li"]),
    ("Sevimli ichimligi?", ["Choy", "Kofe", "Sharbat", "Kola"]),
    ("Yangi yil kechasini qanday o'tkazadi?", ["Oila bilan", "Do'stlar bilan", "Uxlab", "Sayohatda"]),
    ("Qaysi sovg'adan ko'proq xursand bo'ladi?", ["Gadjet", "Kiyim", "Kitob", "Shirinliklar"]),
    ("Sevimli hayvoni?", ["Mushuk", "It", "Ot", "Qush"]),
    ("Qanday musiqani yoqtiradi?", ["Pop", "Rep", "Milliy", "Sokin/klassik"]),
    ("Eng yaxshi ko'rgan kunlari?", ["Ish kunlari", "Shanba", "Yakshanba", "Bayram kunlari"]),
    ("Kayfiyati yomon bo'lsa nima qiladi?", ["Uxlaydi", "Musiqa tinglaydi", "Yeb oladi", "Do'stiga yozadi"]),
    ("Sevimli shirinligi?", ["Tort", "Muzqaymoq", "Shokolad", "Mevalar"]),
    ("Uyg'onib birinchi nima qiladi?", ["Telefonga qaraydi", "Choy ichadi", "Yuvinadi", "Yana uxlaydi"]),
    ("Eng yoqtirgan o'yin turi?", ["Telefon o'yinlari", "Stol o'yinlari", "Sport", "O'yin yoqmaydi"]),
    ("Qaysi yurtga borishni xohlaydi?", ["Turkiya", "Dubay", "Yaponiya", "Yevropa"]),
    ("Do'stlari uni qanday biladi?", ["Hazilkash", "Jiddiy", "Sokin", "Gapchi"]),
    ("Pulni eng ko'p nimaga sarflaydi?", ["Kiyim", "Ovqat", "Gadjetlar", "Sayohat"]),
    ("Qishda nimani yoqtiradi?", ["Qor o'ynashni", "Uyda isinishni", "Issiq ichimlikni", "Konki/chang'ini"]),
    ("Eng yoqtirgan Yangi yil bezagi?", ["Archa", "Gulchambar", "Chiroqlar", "Sovg'alar"]),
    ("Kitob o'qiydimi?", ["Har kuni", "Ba'zan", "Kamdan-kam", "Deyarli yo'q"]),
    ("Eng kuchli tomoni?", ["Sabr", "Mehr", "Aql", "Hazil"]),
]
GIFT_KINDS = ["❤️", "🎁", "🔔", "🍭", "🍊", "❄️", "🎀", "🧸", "🍪", "🌟"]


def tier(score: int, total: int):
    r = score / total if total else 0
    if r >= 0.9:
        return "gold", "🏆 Oltin do'st", "Siz uni juda yaxshi bilasiz!"
    if r >= 0.7:
        return "box", "🎁 Yaqin do'st", "Juda yaxshi bilasiz!"
    if r >= 0.5:
        return "mandarin", "🍊 Yaxshi tanish", "Yomon emas, yana suhbatlashing."
    if r >= 0.3:
        return "nuts", "🧦 Tanishuv bosqichi", "Biroz bilasiz, yaqinroq tanishing!"
    return "coal", "🪨 Begona", "Voy! Qorbobo ko'mir qoldirdi 😄"


def next_newyear(ts: int) -> int:
    dt = datetime.fromtimestamp(ts, TZ)
    return int(datetime(dt.year + 1, 1, 1, tzinfo=TZ).timestamp())


def validate_init_data(init_data: str, token: str, max_age: int = 3 * 86400):
    """Telegram Mini App initData tekshiruvi. -> {'id','name'} yoki None"""
    try:
        parsed = dict(parse_qsl(init_data, keep_blank_values=True))
        got = parsed.pop("hash", None)
        if not got:
            return None
        check = "\n".join(f"{k}={parsed[k]}" for k in sorted(parsed))
        secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
        calc = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calc, got):
            return None
        if time.time() - int(parsed.get("auth_date", "0")) > max_age:
            return None
        u = json.loads(parsed["user"])
        return {"id": int(u["id"]), "name": u.get("first_name") or "Do'st"}
    except Exception:
        return None


def init_tables(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS ar_orn(id INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER, sender INTEGER,
                                      src TEXT, kind TEXT, name TEXT, ts INTEGER);
    CREATE TABLE IF NOT EXISTS ar_letters(id INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER, sender INTEGER,
                                          name TEXT, text TEXT, anon INTEGER, ts INTEGER, unlock INTEGER,
                                          notified INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS ar_set(owner INTEGER PRIMARY KEY, qids TEXT);
    CREATE TABLE IF NOT EXISTS ar_ans(owner INTEGER, pos INTEGER, a INTEGER, PRIMARY KEY(owner, pos));
    CREATE TABLE IF NOT EXISTS ar_att(owner INTEGER, friend INTEGER, name TEXT, score INTEGER, total INTEGER,
                                      ts INTEGER, PRIMARY KEY(owner, friend));
    """)
    db.commit()


class Api:
    def __init__(self, db):
        self.db = db
        init_tables(db)

    def q(self, sql, args=()):
        cur = self.db.execute(sql, args)
        self.db.commit()
        return cur.fetchall()

    # ---------- yordamchilar ----------
    def user_name(self, uid):
        r = self.q("SELECT name FROM users WHERE id=?", (uid,))
        return r[0][0] if r else None

    def get_set(self, owner, create=True):
        r = self.q("SELECT qids FROM ar_set WHERE owner=?", (owner,))
        if r:
            return json.loads(r[0][0])
        if not create:
            return None
        ids = random.sample(range(len(BANK)), SET_N)
        self.q("INSERT OR REPLACE INTO ar_set VALUES(?,?)", (owner, json.dumps(ids)))
        return ids

    def questions(self, ids):
        return [{"t": BANK[i][0], "o": BANK[i][1]} for i in ids]

    def answers(self, owner):
        rows = dict(self.q("SELECT pos, a FROM ar_ans WHERE owner=?", (owner,)))
        return [rows.get(i, -1) for i in range(SET_N)]

    def quiz_ready(self, owner):
        return self.q("SELECT COUNT(*) FROM ar_ans WHERE owner=?", (owner,))[0][0] == SET_N

    def add_orn(self, owner, sender, src, kind, name, replace=False):
        if replace:
            self.q("DELETE FROM ar_orn WHERE owner=? AND sender=? AND src=?", (owner, sender, src))
        self.q("INSERT INTO ar_orn(owner,sender,src,kind,name,ts) VALUES(?,?,?,?,?,?)",
               (owner, sender, src, kind, name, int(time.time())))

    # ---------- marshrutlar ----------
    def route(self, method, path, uid, name, body):
        """-> (status, payload, notes[(uid, text)])"""
        parts = path.strip("/").split("/")[1:]  # 'api' ni tashlaymiz
        notes = []
        body = body or {}
        now = int(time.time())
        try:
            head = parts[0] if parts else ""
            arg = parts[1] if len(parts) > 1 else ""

            if head == "tree" and method == "GET":
                owner = uid if arg in ("me", "") else int(arg)
                oname = self.user_name(owner)
                if oname is None:
                    return 404, {"error": "Archa topilmadi"}, notes
                items = self.q("SELECT src, kind, name FROM ar_orn WHERE owner=? ORDER BY id DESC LIMIT ?",
                               (owner, ORN_MAX))[::-1]
                unlocks = [r[0] for r in self.q("SELECT unlock FROM ar_letters WHERE owner=? AND unlock>?", (owner, now))]
                mine = self.q("SELECT COUNT(*) FROM ar_letters WHERE owner=? AND sender=?", (owner, uid))[0][0]
                gift = self.q("SELECT kind FROM ar_orn WHERE owner=? AND sender=? AND src='gift'", (owner, uid))
                att = self.q("SELECT score,total FROM ar_att WHERE owner=? AND friend=?", (owner, uid))
                return 200, {
                    "owner": {"id": owner, "name": oname}, "me": {"id": uid, "name": name}, "self": owner == uid,
                    "items": [{"s": s, "k": k, "n": (n if s != "letter" else "")} for s, k, n in items],
                    "letters": self.q("SELECT COUNT(*) FROM ar_letters WHERE owner=?", (owner,))[0][0],
                    "unlock": min(unlocks) if unlocks else next_newyear(now), "now": now,
                    "quiz_ready": self.quiz_ready(owner), "setup_done": self.quiz_ready(uid),
                    "letters_sent": mine, "letters_left": MAX_LETTERS - mine,
                    "gift": gift[0][0] if gift else None, "taken": att[0] if att else None,
                    "gifts": GIFT_KINDS,
                }, notes

            if head == "setup":
                if method == "GET":
                    ids = self.get_set(uid)
                    att = self.q("SELECT name, score, total FROM ar_att WHERE owner=? "
                                 "ORDER BY CAST(score AS REAL)/total DESC, ts", (uid,))
                    return 200, {"questions": self.questions(ids), "answers": self.answers(uid),
                                 "done": self.quiz_ready(uid), "n": SET_N,
                                 "attempts": [{"name": a, "score": s, "total": t} for a, s, t in att]}, notes
                if arg == "answers" and method == "POST":
                    ids = self.get_set(uid)
                    ans = body.get("answers")
                    if not isinstance(ans, list) or len(ans) != SET_N:
                        return 400, {"error": "Barcha savollarga javob bering"}, notes
                    for pos, a in enumerate(ans):
                        if not isinstance(a, int) or not 0 <= a < len(BANK[ids[pos]][1]):
                            return 400, {"error": "Noto'g'ri javob"}, notes
                    for pos, a in enumerate(ans):
                        self.q("INSERT OR REPLACE INTO ar_ans VALUES(?,?,?)", (uid, pos, a))
                    return 200, {"ok": True, "done": True}, notes
                if arg == "reroll" and method == "POST":
                    old = self.get_set(uid, create=False) or []
                    pool = [i for i in range(len(BANK)) if i not in old] or list(range(len(BANK)))
                    ids = random.sample(pool, SET_N) if len(pool) >= SET_N else random.sample(range(len(BANK)), SET_N)
                    self.q("INSERT OR REPLACE INTO ar_set VALUES(?,?)", (uid, json.dumps(ids)))
                    self.q("DELETE FROM ar_ans WHERE owner=?", (uid,))
                    self.q("DELETE FROM ar_att WHERE owner=?", (uid,))
                    self.q("DELETE FROM ar_orn WHERE owner=? AND src='quiz'", (uid,))
                    return 200, {"questions": self.questions(ids), "answers": [-1] * SET_N, "done": False,
                                 "n": SET_N, "attempts": []}, notes

            if head == "quiz":
                owner = int(arg)
                if owner == uid:
                    return 400, {"error": "Bu sizning o'z archangiz"}, notes
                if not self.quiz_ready(owner):
                    return 404, {"error": "Savollar hali tayyor emas"}, notes
                ids = self.get_set(owner, create=False)
                oname = self.user_name(owner) or "Do'st"
                if method == "GET":
                    return 200, {"owner": oname, "questions": self.questions(ids)}, notes
                if method == "POST":
                    ans = body.get("answers")
                    if not isinstance(ans, list) or len(ans) != SET_N:
                        return 400, {"error": "Barcha savollarga javob bering"}, notes
                    right = self.answers(owner)
                    score = sum(1 for a, r in zip(ans, right) if a == r)
                    self.q("INSERT OR REPLACE INTO ar_att VALUES(?,?,?,?,?,?)", (owner, uid, name, score, SET_N, now))
                    self.add_orn(owner, uid, "quiz", "⭐", name, replace=True)
                    key, title, comment = tier(score, SET_N)
                    notes.append((owner, f"🧠 <b>{_esc(name)}</b> archangizdagi testni yechdi: <b>{score}/{SET_N}</b>"))
                    return 200, {"score": score, "total": SET_N, "tier": key, "title": title, "comment": comment}, notes

            if head == "letter" and method == "POST":
                owner = int(arg)
                if owner == uid:
                    return 400, {"error": "O'zingizga maktub yozib bo'lmaydi 🙂"}, notes
                if self.user_name(owner) is None:
                    return 404, {"error": "Archa topilmadi"}, notes
                text = str(body.get("text", "")).strip()
                if not 2 <= len(text) <= MAX_LEN:
                    return 400, {"error": f"Maktub 2 dan {MAX_LEN} gacha belgi bo'lsin"}, notes
                sent = self.q("SELECT COUNT(*) FROM ar_letters WHERE owner=? AND sender=?", (owner, uid))[0][0]
                if sent >= MAX_LETTERS:
                    return 429, {"error": f"Bu archaga eng ko'pi bilan {MAX_LETTERS} ta maktub yozish mumkin"}, notes
                anon = 1 if body.get("anon") else 0
                self.q("INSERT INTO ar_letters(owner,sender,name,text,anon,ts,unlock) VALUES(?,?,?,?,?,?,?)",
                       (owner, uid, name, text, anon, now, next_newyear(now)))
                self.add_orn(owner, uid, "letter", "💌", "")
                notes.append((owner, "💌 Kimdir archangizga <b>Yangi yil maktubi</b> yozdi!\n"
                                     "🔒 Uni 1-yanvar 00:00 gacha hech kim, hatto siz ham o'qiy olmaysiz."))
                return 200, {"ok": True, "left": MAX_LETTERS - sent - 1}, notes

            if head == "gift" and method == "POST":
                owner = int(arg)
                kind = body.get("kind")
                if owner == uid or kind not in GIFT_KINDS or self.user_name(owner) is None:
                    return 400, {"error": "Noto'g'ri so'rov"}, notes
                self.add_orn(owner, uid, "gift", kind, name, replace=True)
                return 200, {"ok": True}, notes

            if head == "mailbox" and method == "GET":
                rows = self.q("SELECT name, text, anon, ts, unlock FROM ar_letters WHERE owner=? ORDER BY id DESC", (uid,))
                open_ = [{"from": ("Anonim do'st" if an else n), "text": t, "ts": ts}
                         for n, t, an, ts, un in rows if un <= now]
                locked = [un for *_, un in rows if un > now]
                return 200, {"letters": open_, "locked": len(locked),
                             "unlock": min(locked) if locked else next_newyear(now), "now": now}, notes

            if head == "me":
                return 200, {"id": uid, "name": name, "now": now}, notes

            return 404, {"error": "Topilmadi"}, notes
        except (ValueError, IndexError):
            return 400, {"error": "Noto'g'ri so'rov"}, notes


def _esc(s: str) -> str:
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ───────────────────────── aiohttp qatlami ─────────────────────────
def create_web_app(bot, db, token, channels, admin_ids, index_path, missing_fn, register_fn, dev=False):
    from aiohttp import web

    api = Api(db)
    hits: dict[int, list[float]] = {}

    @web.middleware
    async def cors(request, handler):
        if request.method == "OPTIONS":
            resp = web.Response(status=204)
        else:
            resp = await handler(request)
        resp.headers["Access-Control-Allow-Origin"] = "*"
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Init-Data, X-Dev-User"
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        return resp

    async def notify(uid, text):
        try:
            await bot.send_message(uid, text)
        except Exception as e:
            logging.info("Bildirishnoma yuborilmadi (%s): %s", uid, e)

    async def handler(request):
        user = validate_init_data(request.headers.get("X-Init-Data", ""), token)
        if not user and dev and request.headers.get("X-Dev-User"):
            i, _, n = request.headers["X-Dev-User"].partition("|")
            user = {"id": int(i), "name": n or "Dev"}
        if not user:
            return web.json_response({"error": "auth"}, status=401)
        uid, name = user["id"], user["name"]

        t = time.time()
        recent = [x for x in hits.get(uid, []) if t - x < 60]
        if len(recent) >= 90:
            return web.json_response({"error": "Juda tez. Biroz kuting."}, status=429)
        hits[uid] = recent + [t]

        register_fn(uid, name)
        if channels and uid not in admin_ids:
            missing = await missing_fn(bot, uid)
            if missing:
                return web.json_response({"error": "subscribe", "channels": missing}, status=403)

        body = None
        if request.method == "POST":
            try:
                body = await request.json()
            except Exception:
                body = {}
        status, payload, notes = api.route(request.method, request.path, uid, name, body)
        for target, text in notes:
            asyncio.create_task(notify(target, text))
        return web.json_response(payload, status=status)

    async def index(request):
        return web.FileResponse(index_path, headers={"Cache-Control": "no-cache"})

    async def health(request):
        return web.Response(text="ok")

    app = web.Application(middlewares=[cors])
    app.router.add_route("*", "/api/{tail:.*}", handler)
    app.router.add_get("/", index)
    app.router.add_get("/health", health)
    return app
