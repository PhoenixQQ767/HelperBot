import asyncio
import os
import logging
import sqlite3
from aiohttp import web
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandObject
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext

BOT_TOKEN = os.environ.get("BOT_TOKEN")
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

db = sqlite3.connect('prefixes.db')
cursor = db.cursor()
cursor.execute('''CREATE TABLE IF NOT EXISTS prefixes (prefix TEXT PRIMARY KEY)''')
db.commit()

def add_prefix(prefix):
    cursor.execute("INSERT OR IGNORE INTO prefixes (prefix) VALUES (?)", (prefix,))
    db.commit()

def get_prefixes():
    cursor.execute("SELECT prefix FROM prefixes")
    return [row[0] for row in cursor.fetchall()]

class UserStates(StatesGroup):
    waiting_nn = State()
    waiting_list = State()

@dp.message(Command("addp"))
async def cmd_addp(message: types.Message, command: CommandObject):
    if not command.args: return
    add_prefix(command.args.strip())
    await message.answer(f"Приставка '{command.args.strip()}' добавлена!")

def clean_nick(nick):
    return "".join(c for c in nick if c.isalnum() or c == " ").strip()

def clean_role_text(role):
    res = "".join(c for c in role if c.isalnum() or c == " ").strip()
    return res.replace("!", "").replace(".", "").strip()

def normalize_role(role):
    role_lower = role.lower()
    if "мж" in role_lower or "мирн" in role_lower: return "Мирный житель"
    if "док" in role_lower: return "Доктор"
    if "ком" in role_lower: return "Комиссар"
    if "серж" in role_lower: return "Сержант"
    if "маф" in role_lower: return "Мафия"
    if "дон" in role_lower: return "Дон"
    return role.capitalize()

# --- ОБЩАЯ ФУНКЦИЯ ПАРСИНГА ---
def extract_players(text):
    lines = text.split("\n")
    living = []
    allies = []
    current_nick = ""
    in_ally = False

    for line in lines:
        line = line.strip()
        if not line: continue
        
        # Игнорируем мусор
        if len(line) > 50 or line.startswith("✅") or "Когда начнется" in line or "Активную" in line or "Всего" in line or "Из них" in line:
            continue
            
        if "Запомни" in line or "Команда" in line:
            in_ally = True
            continue
            
        if line.endswith(":"):
            current_nick = line[:-1].replace("*", "").strip()
            continue
            
        role_raw = None
        nick = ""
        
        if ":" in line and "Ты" not in line:
            parts = line.split(":", 1)
            nick = parts[0].replace("*", "").strip()
            role_raw = parts[1]
        elif "Ты —" in line:
            role_raw = line.split("Ты —")[1]
            nick = current_nick
        elif "Ты -" in line:
            role_raw = line.split("Ты -")[1]
            nick = current_nick
        elif "Твоя роль в игре:" in line:
            role_raw = line.split("Твоя роль в игре:")[1]
            nick = current_nick
        elif in_ally and (" — " in line or " - " in line):
            if " — " in line: parts = line.split(" — ", 1)
            else: parts = line.split(" - ", 1)
            nick = parts[0].strip()
            role_raw = parts[1]

        if role_raw:
            clean_role = clean_role_text(role_raw)
            if clean_role and len(clean_role) < 25:
                if not nick: nick = current_nick if current_nick else "Неизвестный"
                player = {"nick": nick, "role": normalize_role(clean_role)}
                if in_ally:
                    allies.append(player)
                else:
                    living.append(player)
            current_nick = ""
            
        elif not in_ally and (line[0].isdigit() or "🌝" in line or "🌚" in line or "🔵" in line or "🟠" in line):
            clean = line.replace("*", "").strip()
            if ". " in clean[:4]: 
                clean = clean.split(". ", 1)[1]
            living.append({"nick": clean, "role": "Неизвестно"})

    return living, allies

# --- КОМАНДА /start ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="📋 Собрать список", callback_data="mode_list")],
        [types.InlineKeyboardButton(text="🌝 Светлые", callback_data="unk_light"), types.InlineKeyboardButton(text="🌚 Темные", callback_data="unk_dark")],
        [types.InlineKeyboardButton(text="🔵 Синие", callback_data="unk_blue"), types.InlineKeyboardButton(text="🔴 Красные", callback_data="unk_red")],
        [types.InlineKeyboardButton(text="🟠 Оранжевые", callback_data="unk_orange")],
        [types.InlineKeyboardButton(text="Тру (по приставке)", callback_data="unk_tru")]
    ])
    await message.answer("Выбери действие:", reply_markup=keyboard)

# --- КНОПКА СПИСКА ---
@dp.callback_query(F.data == "mode_list")
async def set_list(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(UserStates.waiting_list)
    await callback.message.edit_text("Скидывай текст, я соберу список ролей и союзников.")
    await callback.answer()

@dp.message(UserStates.waiting_list, F.text)
async def process_list(message: types.Message, state: FSMContext):
    living, allies = extract_players(message.text)
    
    final_text = ""
    # Выводим только тех, у кого есть роль (чтобы не писать "Неизвестно")
    roles_text = ""
    for p in living:
        if p["role"] != "Неизвестно":
            roles_text += f"{p['nick']}: {p['role']}\n"
            
    if roles_text:
        final_text += "Роли:\n" + roles_text + "\n"
        
    if allies:
        final_text += "Запомни своих союзников:\n"
        for p in allies:
            final_text += f"{p['nick']} — {p['role']}\n"
            
    if final_text.strip():
        await message.answer(final_text.strip())
    else:
        await message.answer("Ничего не найдено.")
    await state.clear()

# --- НЕИЗВЕСТНЫЕ (НЕ ТРОГАЕМ) ---
@dp.callback_query(F.data.startswith("unk_"))
async def set_unk_color(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(UserStates.waiting_nn)
    color_map = {"unk_light": "🌝", "unk_dark": "🌚", "unk_blue": "🔵", "unk_red": "🔴", "unk_orange": "🟠", "unk_tru": "tru"}
    color = color_map[callback.data]
    await state.update_data(color=color)
    await callback.message.edit_text(f"Выбрано: {color}. Скидывай текст.")
    await callback.answer()

@dp.message(UserStates.waiting_nn, F.text)
async def process_nn(message: types.Message, state: FSMContext):
    data = await state.get_data()
    color = data.get("color", "🟠")
    
    living, allies = extract_players(message.text)
    
    known_clean = []
    for a in allies:
        if color == "tru":
            known_clean.append(clean_nick(a["nick"]))
        elif color in a["nick"]:
            known_clean.append(clean_nick(a["nick"]))
            
    unknown = []
    for p in living:
        if color == "tru":
            prefixes = get_prefixes()
            if not any(pref in p["nick"] for pref in prefixes): continue
        else:
            if color not in p["nick"]: continue
            
        words = clean_nick(p["nick"]).split()
        if not words: continue
        short_nick = words[-1]
        
        is_known = False
        for k in known_clean:
            if not k: continue
            if short_nick in k or k in short_nick:
                is_known = True
                break
                
        if not is_known:
            unknown.append(p["nick"])
            
    if unknown:
        title = "Неизвестные (Тру)" if color == "tru" else f"Неизвестные ({color})"
        await message.answer(f"{title}:\n" + "\n".join(unknown))
    else:
        await message.answer("Все известны!")
        
    await state.clear()

async def handle(request):
    return web.Response(text="OK")

async def main():
    app = web.Application()
    app.router.add_get("/", handle)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    await dp.start_polling(bot)

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
