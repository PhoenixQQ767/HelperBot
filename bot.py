import asyncio
import os
import logging
import sqlite3
from aiohttp import web
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandObject

BOT_TOKEN = os.environ.get("BOT_TOKEN")
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
user_data = {}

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

@dp.message(Command("addp"))
async def cmd_addp(message: types.Message, command: CommandObject):
    if not command.args: return
    add_prefix(command.args.strip())
    await message.answer(f"Приставка '{command.args.strip()}' добавлена!")

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="📋 Собрать роли", callback_data="mode_all")],
        [types.InlineKeyboardButton(text="🕵️ Найти неизвестных", callback_data="mode_unknown")]
    ])
    await message.answer("Выбери, что сделать:", reply_markup=keyboard)

@dp.callback_query(F.data == "mode_all")
async def set_all(callback: types.CallbackQuery):
    user_data[callback.from_user.id] = {"mode": "all"}
    await callback.message.edit_text("Жду текст...")
    await callback.answer()

@dp.callback_query(F.data == "mode_unknown")
async def set_unknown(callback: types.CallbackQuery):
    keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="🌝 Светлые", callback_data="unk_light"), types.InlineKeyboardButton(text="🌚 Темные", callback_data="unk_dark")],
        [types.InlineKeyboardButton(text="🔵 Синие", callback_data="unk_blue"), types.InlineKeyboardButton(text="🔴 Красные", callback_data="unk_red")],
        [types.InlineKeyboardButton(text="🟠 Оранжевые", callback_data="unk_orange")],
        [types.InlineKeyboardButton(text="Тру (по приставке)", callback_data="unk_tru")]
    ])
    await callback.message.edit_text("Выбери цвет или режим:", reply_markup=keyboard)
    await callback.answer()

@dp.callback_query(F.data.startswith("unk_"))
async def set_unk_color(callback: types.CallbackQuery):
    color_map = {"unk_light": "🌝", "unk_dark": "🌚", "unk_blue": "🔵", "unk_red": "🔴", "unk_orange": "🟠", "unk_tru": "tru"}
    color = color_map[callback.data]
    user_data[callback.from_user.id] = {"mode": "unknown", "color": color}
    await callback.message.edit_text(f"Выбрано: {color}. Скидывай текст.")
    await callback.answer()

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

@dp.message(F.text)
async def parse_roles(message: types.Message):
    text = message.text
    if text.startswith('/'): return
        
    data = user_data.get(message.from_user.id, {"mode": "all"})
    mode = data["mode"]
    color = data.get("color", "")
    
    lines = text.split("\n")
    
    # --- РЕЖИМ "СОБРАТЬ РОЛИ" ---
    if mode == "all":
        final_text = ""
        current_roles = []
        current_allies = []
        in_ally_block = False
        current_nick = ""

        for line in lines:
            line = line.strip()
            if not line: continue
            
            # Пропускаем мусор
            if len(line) > 60 or line.startswith("✅") or line.startswith("---") or "Когда начнется" in line or "Активную" in line or "Всего" in line or "Из них" in line:
                continue
                
            if "Запомни" in line or "Команда" in line:
                in_ally_block = True
                continue
                
            if line.endswith(":"):
                current_nick = line[:-1].replace("*", "").strip()
                continue
                
            # Парсим Ник: Роль
            if ":" in line and "Ты" not in line and "Твоя роль" not in line:
                parts = line.split(":", 1)
                nick = parts[0].replace("*", "").strip()
                if not nick: nick = current_nick
                role = parts[1].strip()
                clean_role = clean_role_text(role)
                
                if clean_role and nick and len(clean_role) < 25:
                    record = f"{nick}: {normalize_role(clean_role)}"
                    if in_ally_block: current_allies.append(record.replace(":", " —"))
                    else: current_roles.append(record)
                current_nick = ""
                continue
                
            # Парсим Ты — Роль
            role_raw = None
            if "Твоя роль в игре:" in line: role_raw = line.split("Твоя роль в игре:")[1]
            elif "Твоя роль -" in line: role_raw = line.split("Твоя роль -")[1]
            elif "Ты —" in line: role_raw = line.split("Ты —")[1]
            elif "Ты -" in line: role_raw = line.split("Ты -")[1]

            if role_raw:
                clean_role = clean_role_text(role_raw)
                if clean_role and len(clean_role) < 25:
                    nick = current_nick if current_nick else "Неизвестный"
                    record = f"{nick}: {normalize_role(clean_role)}"
                    if in_ally_block: current_allies.append(record.replace(":", " —"))
                    else: current_roles.append(record)
                current_nick = ""
                continue
                
            # Парсим союзников с тире
            if in_ally_block and (" — " in line or " - " in line):
                if " — " in line: parts = line.split(" — ", 1)
                else: parts = line.split(" - ", 1)
                    
                nick = parts[0].strip()
                role = "".join(c for c in parts[1] if c.isalnum() or c == " ").strip()
                
                if role and len(role) < 25:
                    current_allies.append(f"{nick} — {normalize_role(role)}")
                continue

        if current_roles:
            final_text += "Роли:\n" + "\n".join(current_roles) + "\n\n"
        if current_allies:
            final_text += "Запомни своих союзников:\n" + "\n".join(current_allies)
            
        if final_text.strip(): await message.answer(final_text.strip())
        else: await message.answer("Ничего не найдено.")

    # --- РЕЖИМ "НЕИЗВЕСТНЫЕ" (как было) ---
    elif mode == "unknown":
        all_players = []
        allies = []
        current_nick = ""
        is_ally_block = False

        for line in lines:
            line = line.strip()
            if not line: continue
            
            if len(line) > 50: continue
            if line.startswith("✅") or line.startswith("---") or "Когда начнется" in line or "Активную" in line or "Всего" in line or "Из них" in line:
                continue
                
            if "Запомни" in line or "Команда" in line:
                is_ally_block = True
                continue
                
            if line.endswith(":"):
                current_nick = line[:-1].replace("*", "").strip()
                continue
                
            if ":" in line and "Ты" not in line and "Твоя роль" not in line:
                parts = line.split(":", 1)
                nick = parts[0].replace("*", "").strip()
                if not nick: nick = current_nick
                role = parts[1].strip()
                clean_role = clean_role_text(role)
                
                if clean_role and nick:
                    player = {"nick": nick, "role": normalize_role(clean_role)}
                    all_players.append(player)
                    if is_ally_block:
                        allies.append(player)
                current_nick = ""
                continue
                
            role_raw = None
            if "Твоя роль в игре:" in line: role_raw = line.split("Твоя роль в игре:")[1]
            elif "Твоя роль -" in line: role_raw = line.split("Твоя роль -")[1]
            elif "Ты —" in line: role_raw = line.split("Ты —")[1]
            elif "Ты -" in line: role_raw = line.split("Ты -")[1]

            if role_raw:
                clean_role = clean_role_text(role_raw)
                if clean_role:
                    nick = current_nick if current_nick else "Неизвестный"
                    player = {"nick": nick, "role": normalize_role(clean_role)}
                    all_players.append(player)
                    if is_ally_block:
                        allies.append(player)
                current_nick = ""
                continue
                
            if is_ally_block and (" — " in line or " - " in line):
                if " — " in line: parts = line.split(" — ", 1)
                else: parts = line.split(" - ", 1)
                    
                nick = parts[0].strip()
                role = "".join(c for c in parts[1] if c.isalnum() or c == " ").strip()
                
                if role:
                    player = {"nick": nick, "role": normalize_role(role)}
                    all_players.append(player)
                    allies.append(player)
                continue

        known_clean = [clean_nick(a["nick"]) for a in allies]
        
        unknown = []
        for p in all_players:
            clean_p = clean_nick(p["nick"])
            is_known = any(k in clean_p or clean_p in k for k in known_clean if k)
            
            if not is_known:
                if color == "tru":
                    prefixes = get_prefixes()
                    if not any(pref in p["nick"] for pref in prefixes):
                        continue
                else:
                    if color not in p["nick"]: continue
                    
                unknown.append(f"{p['nick']}: {p['role']}")
                
        if unknown:
            title = "Неизвестные (Тру)" if color == "tru" else f"Неизвестные ({color})"
            await message.answer(f"{title}:\n" + "\n".join(unknown))
        else:
            await message.answer("Все известны!")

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
