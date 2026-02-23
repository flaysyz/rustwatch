import asyncio
import aiosqlite
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import CommandStart

from config import load_config
from bm_api import BattleMetrics

cfg = load_config()
bot = Bot(cfg.bot_token)
dp = Dispatcher()
bm = BattleMetrics(cfg.bm_token)

state = {}
user_server = {}
pages = {}

async def init_db():
    async with aiosqlite.connect("db.sqlite") as db:
        await db.execute("""
        CREATE TABLE IF NOT EXISTS tracked(
            user_id INTEGER,
            player_id TEXT,
            online INTEGER DEFAULT 0,
            player_name TEXT DEFAULT '',
            UNIQUE(user_id, player_id)
        )""")

        await db.execute("""
        CREATE TABLE IF NOT EXISTS fav_servers(
            user_id INTEGER,
            server_id TEXT,
            server_name TEXT,
            UNIQUE(user_id, server_id)
        )""")
        await db.commit()


def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔎 Найти сервер", callback_data="find")],
        [InlineKeyboardButton(text="⭐ Избранные сервера", callback_data="fav")],
        [InlineKeyboardButton(text="👁 Отслеживаемые", callback_data="tracked")]
    ])

@dp.message(CommandStart())
async def start(m: Message):
    await m.answer("🤖 RustWatch", reply_markup=main_menu())

@dp.callback_query(F.data == "menu")
async def menu(c: CallbackQuery):
    await c.answer()
    state.pop(c.from_user.id, None)
    await c.message.edit_text("🏠 Главное меню", reply_markup=main_menu())

@dp.callback_query(F.data == "find")
async def find(c: CallbackQuery):
    await c.answer()
    state[c.from_user.id] = "server"
    await c.message.edit_text("Введите название сервера", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️", callback_data="menu")]]))

@dp.message()
async def text_router(m: Message):
    mode = state.get(m.from_user.id)

    if mode == "server":
        data = await bm.search_servers(m.text)
        pages[m.from_user.id] = data.get("links", {})
        state[m.from_user.id] = "server_list"

        kb = [[InlineKeyboardButton(text=s['attributes']['name'][:40], callback_data=f"srv_{s['id']}")] for s in data.get('data', [])]

        nav = []
        if data.get("links", {}).get("prev"): nav.append(InlineKeyboardButton(text="⬅️", callback_data="prev"))
        if data.get("links", {}).get("next"): nav.append(InlineKeyboardButton(text="➡️", callback_data="next"))
        if nav: kb.append(nav)

        kb.append([InlineKeyboardButton(text="🏠 В меню", callback_data="menu")])
        await m.answer("🖥 Сервера:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

    elif mode == "player":
        sid = user_server.get(m.from_user.id)
        data = await bm.search_players(m.text, sid)
        kb = [[InlineKeyboardButton(text=p['attributes']['name'], callback_data=f"pl_{p['id']}")] for p in data.get('data', [])]
        kb.append([InlineKeyboardButton(text="⬅️", callback_data=f"srv_{sid}")])
        await m.answer("👤 Игроки:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "next")
async def next_page(c: CallbackQuery):
    await c.answer()
    link = pages.get(c.from_user.id, {}).get("next")
    if link:
        data = await bm._get(link)
        pages[c.from_user.id] = data.get("links", {})

        kb = [[InlineKeyboardButton(text=s['attributes']['name'][:40], callback_data=f"srv_{s['id']}")] for s in data.get('data', [])]
        nav = []
        if data.get("links", {}).get("prev"): nav.append(InlineKeyboardButton(text="⬅️", callback_data="prev"))
        if data.get("links", {}).get("next"): nav.append(InlineKeyboardButton(text="➡️", callback_data="next"))
        if nav: kb.append(nav)
        kb.append([InlineKeyboardButton(text="🏠 В меню", callback_data="menu")])
        await c.message.edit_text("🖥 Сервера:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "prev")
async def prev_page(c: CallbackQuery):
    await c.answer()
    link = pages.get(c.from_user.id, {}).get("prev")
    if link:
        data = await bm._get(link)
        pages[c.from_user.id] = data.get("links", {})

        kb = [[InlineKeyboardButton(text=s['attributes']['name'][:40], callback_data=f"srv_{s['id']}")] for s in data.get('data', [])]
        nav = []
        if data.get("links", {}).get("prev"): nav.append(InlineKeyboardButton(text="⬅️", callback_data="prev"))
        if data.get("links", {}).get("next"): nav.append(InlineKeyboardButton(text="➡️", callback_data="next"))
        if nav: kb.append(nav)
        kb.append([InlineKeyboardButton(text="🏠 В меню", callback_data="menu")])
        await c.message.edit_text("🖥 Сервера:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith("srv_"))
async def server_menu(c: CallbackQuery):
    await c.answer()
    sid = c.data.split("_")[1]
    user_server[c.from_user.id] = sid

    data = await bm._get(f"https://api.battlemetrics.com/servers/{sid}")
    attr = data.get("data", {}).get("attributes", {})

    name = attr.get("name", "Unknown")
    players = attr.get("players", 0)
    maxp = attr.get("maxPlayers", 0)

    async with aiosqlite.connect("db.sqlite") as db:
        async with db.execute("SELECT 1 FROM fav_servers WHERE user_id=? AND server_id=?", (c.from_user.id, sid)) as cur:
            in_fav = await cur.fetchone() is not None

    fav_btn = "❌ Удалить из избранных" if in_fav else "⭐ В избранное"
    fav_cb = f"favdel_{sid}" if in_fav else f"favadd_{sid}"

    text = f"🖥 {name}\n👥 Онлайн: {players}/{maxp}"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=fav_btn, callback_data=fav_cb)],
        [InlineKeyboardButton(text="🔎 Найти игрока", callback_data=f"findp_{sid}")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu")]
    ])

    await c.message.edit_text(text, reply_markup=kb)

@dp.callback_query(F.data.startswith("favadd_"))
async def add_fav(c: CallbackQuery):
    await c.answer("Добавлено")
    sid = c.data.split("_")[1]
    data = await bm._get(f"https://api.battlemetrics.com/servers/{sid}")
    name = data.get("data", {}).get("attributes", {}).get("name", sid)
    async with aiosqlite.connect("db.sqlite") as db:
        await db.execute("INSERT OR IGNORE INTO fav_servers VALUES(?,?,?)", (c.from_user.id, sid, name))
        await db.commit()
    await server_menu(c)

@dp.callback_query(F.data.startswith("favdel_"))
async def del_fav(c: CallbackQuery):
    await c.answer("Удалено")
    sid = c.data.split("_")[1]
    async with aiosqlite.connect("db.sqlite") as db:
        await db.execute("DELETE FROM fav_servers WHERE user_id=? AND server_id=?", (c.from_user.id, sid))
        await db.commit()
    await server_menu(c)

@dp.callback_query(F.data == "fav")
async def fav_list(c: CallbackQuery):
    await c.answer()
    async with aiosqlite.connect("db.sqlite") as db:
        async with db.execute("SELECT server_id,server_name FROM fav_servers WHERE user_id=?", (c.from_user.id,)) as cur:
            rows = await cur.fetchall()
    if not rows:
        await c.message.edit_text("Нет избранных серверов", reply_markup=main_menu())
        return
    kb = [[InlineKeyboardButton(text=name, callback_data=f"srv_{sid}")] for sid,name in rows]
    kb.append([InlineKeyboardButton(text="🏠", callback_data="menu")])
    await c.message.edit_text("⭐ Избранные сервера:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith("findp_"))
async def find_player(c: CallbackQuery):
    await c.answer()
    sid = c.data.split("_")[1]
    user_server[c.from_user.id] = sid
    state[c.from_user.id] = "player"
    await c.message.edit_text("Введите ник игрока", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️", callback_data=f"srv_{sid}")]]))

@dp.callback_query(F.data.startswith("pl_"))
async def player_menu(c: CallbackQuery):
    await c.answer()
    pid = c.data.split("_")[1]
    online, server, last = await bm.player_status(pid)

    if online:
        text = f"🟢 Игрок онлайн\nСервер: {server}"
    else:
        last_txt = f"{last} мин назад" if last is not None else "давно"
        text = f"🔴 Игрок оффлайн\nПоследний сервер: {server}\nБыл {last_txt}"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👁 Отслеживать", callback_data=f"add_{pid}")],
        [InlineKeyboardButton(text="🏠 В меню", callback_data="menu")]
    ])
    await c.message.edit_text(text, reply_markup=kb)

@dp.callback_query(F.data.startswith("add_"))
async def add_track(c: CallbackQuery):
    await c.answer("Добавлено")
    pid = c.data.split("_")[1]
    online, _, _ = await bm.player_status(pid)
    data = await bm._get(f"https://api.battlemetrics.com/players/{pid}")
    name = data.get("data", {}).get("attributes", {}).get("name", pid)
    async with aiosqlite.connect("db.sqlite") as db:
        await db.execute("INSERT OR IGNORE INTO tracked(user_id,player_id,online,player_name) VALUES(?,?,?,?)",
                         (c.from_user.id, pid, int(online), name))
        await db.commit()
    await c.message.edit_text("Игрок добавлен", reply_markup=main_menu())

@dp.callback_query(F.data == "tracked")
async def tracked_list(c: CallbackQuery):
    await c.answer()
    async with aiosqlite.connect("db.sqlite") as db:
        async with db.execute("SELECT player_id,player_name FROM tracked WHERE user_id=?", (c.from_user.id,)) as cur:
            rows = await cur.fetchall()

    if not rows:
        await c.message.edit_text("📭 Список отслеживаемых пуст", reply_markup=main_menu())
        return

    kb = []
    for pid,name in rows:
        data = await bm._get(f"https://api.battlemetrics.com/players/{pid}")
        new_name = data.get("data", {}).get("attributes", {}).get("name", name)
        if new_name != name:
            async with aiosqlite.connect("db.sqlite") as db:
                await db.execute("UPDATE tracked SET player_name=? WHERE user_id=? AND player_id=?", (new_name, c.from_user.id, pid))
                await db.commit()
            name = new_name
        online,_,_ = await bm.player_status(pid)
        emoji = "🟢" if online else "🔴"
        kb.append([InlineKeyboardButton(text=f"{emoji} {name}", callback_data=f"t_{pid}")])

    kb.append([InlineKeyboardButton(text="🏠", callback_data="menu")])
    await c.message.edit_text("👁 Отслеживаемые игроки:", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith("t_"))
async def tracked_player(c: CallbackQuery):
    await c.answer()
    pid = c.data.split("_")[1]
    online, server, last = await bm.player_status(pid)
    if online:
        text = f"🟢 Игрок онлайн\nСервер: {server}"
    else:
        text = f"🔴 Игрок оффлайн\nПоследний сервер: {server}"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Прекратить отслеживание", callback_data=f"del_{pid}")],
        [InlineKeyboardButton(text="⬅️", callback_data="tracked")]
    ])
    await c.message.edit_text(text, reply_markup=kb)

@dp.callback_query(F.data.startswith("del_"))
async def del_track(c: CallbackQuery):
    await c.answer()
    pid = c.data.split("_")[1]
    async with aiosqlite.connect("db.sqlite") as db:
        await db.execute("DELETE FROM tracked WHERE user_id=? AND player_id=?", (c.from_user.id,pid))
        await db.commit()
    await tracked_list(c)

async def watcher():
    while True:
        async with aiosqlite.connect("db.sqlite") as db:
            async with db.execute("SELECT rowid,user_id,player_id,player_name,online FROM tracked") as cur:
                rows = await cur.fetchall()

            for rowid, uid, pid, name, st in rows:
                online, server, _ = await bm.player_status(pid)
                if int(online) != st:
                    msg = f"{name} 🟢 онлайн на {server}" if online else f"{name} 🔴 вышел с сервера"
                    await bot.send_message(uid, msg)
                    await db.execute("UPDATE tracked SET online=? WHERE rowid=?", (int(online), rowid))
            await db.commit()

        await asyncio.sleep(60)

async def main():
    await init_db()
    asyncio.create_task(watcher())
    await dp.start_polling(bot)

if __name__ == '__main__':
    asyncio.run(main())
