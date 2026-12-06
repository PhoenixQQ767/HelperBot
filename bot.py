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

# База данных для приставок
db = sqlite3.connect('prefixes.db')
cursor = db.cursor()
cursor.execute('''CREATE TABLE IF NOT EXISTS prefixes (prefix TEXT PRIMARY KEY)''')
db.commit()

def add_prefix(prefix):
    cursor.execute("INSERT OR IGNORE INTO prefixes (prefix) VALUES (?)", (prefix,))
    db.commit()

def del_prefix(prefix):
    cursor.execute("DELETE FROM prefixes WHERE prefix = ?", (prefix,))
    db.commit()

def get_prefixes():
    cursor.execute("SELECT prefix FROM prefixes")
    return [row[0] for row in cursor.fetchall()]

@dp.message(Command("addp"))
async def cmd_addp(message: types.Message, command: CommandObject):
    if not command.args:
        await message.answer("Напиши приставку после команды, например: /addp ♰")
        return
    add_prefix(command.args.strip())
    await message.answer(f"Приставка '{command.args.strip()}' добавлена!")

@dp.message(Command("delp"))
async def cmd_delp(message: types.Message, command: CommandObject):
    if not command.args:
        await message.answer("Напиши приставку для удаления, например: /delp ♰")
        return
    del_prefix(command.args.strip())
    await message.answer(f"Приставка '{command.args.strip()}' удалена!")

@dp.message(Command("listp"))
async def cmd_listp(message: types.Message):
    prefixes = get_prefixes()
    if prefixes:
        await message.answer("Сохраненные приставки:\n" + "\n".join(prefixes))
    else:
        await message.answer("Список приставок пуст. Добавь через /addp")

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
    color_map = {
        "unk_light": "🌝", "unk_dark": "🌚", 
        "unk_blue": "🔵", "unk_red": "🔴", 
        "unk_orange": "🟠", "unk_tru": "tru"
    }
    color = color_map[callback.data]
    user_data[callback.from_user.id] = {"mode": "unknown", "color": color}
    
    if color == "tru":
        await callback.message.edit_text("Режим Тру. Я буду искать по сохраненным приставкам. Скидывай текст.")
    else:
        await callback.message.edit_text(f"Цвет: {color}. Скидывай текст.")
    await callback.answer()

def clean_nick(nick):
    clean = "".join(c for c in nick if c.isalnum() or c == " ")
    return clean.strip()

def clean_role_text(role):
    res = "".join(c for c in role if c.isalnum() or c == " ").strip()
    return res.replace("!", "").replace(".", "").strip()

def normalize_role(role):
    role_lower = role.lower()
    if "мж" in role_lower or "мирн" in role_lower: return "Мирный житель"
    if "док" in role_lower: return "Доктор"
    if "ком" in role_lower: return "Комиссар"
    if "серж" in role_lower: return "Сержант"
    return role

@dp.message(F.text)
async def parse_roles(message: types.Message):
    text = message.text
    if text.startswith('/'): return
        
    data = user_data.get(message.from_user.id, {"mode": "all"})
    mode = data["mode"]
    color = data.get("color", "")
    
    lines = text.split("\n")
    
    living_players = []
    main_roles = []
    ally_blocks = []
    current_ally_block = []
    
    current_nick = ""
    is_living_block = False
    is_ally_block = False
    has_ally_block = any("Запомни" in l or "Команда" in l for l in lines)

    for i in range(len(lines)):
        line = lines[i].strip()
        if not line: continue
            
        if "Живые игроки:" in line:
            is_living_block, is_ally_block = True, False
            continue
        if "Команда" in line or "Запомни своих союзников" in line:
            if current_ally_block:
                ally_blocks.append(current_ally_block)
                current_ally_block = []
            is_living_block, is_ally_block = False, True
            continue
        if "Из них:" in line:
            is_living_block, is_ally_block = False, False
            continue
            
        if "Всего" in line or "Мирные" in line or "Одиночные" in line or line.startswith("👥") or line.startswith("---"):
            continue
        if line.startswith("✅") or "Когда начнется" in line or "Активную" in line or "Ты -" in line or "Ты –" in line:
            continue

        # Сбор ЖИВЫХ
        if is_living_block or (not has_ally_block and (line[0].isdigit() or "🌚" in line or "🌝" in line)):
            if line[0].isdigit() or "🌚" in line or "🌝" in line or "🔵" in line or "🟠" in line:
                clean = line.replace("*", "").strip()
                if ". " in clean[:4]: 
                    clean = clean.split(". ", 1)[1]
                living_players.append(clean)
            continue
            
        # Запоминаем ник, если строка заканчивается на ":"
        if line.endswith(":"):
            current_nick = line[:-1].replace("*", "").strip()
            continue
            
        # РОЛИ (если есть двоеточие, но нет слова "Ты")
        if ":" in line and "Ты" not in line and "Твоя роль" not in line:
            parts = line.split(":")
            nick_part = parts[0].replace("*", "").strip()
            nick = nick_part if nick_part else current_nick
            role_part = parts[1].strip()
            clean_role = clean_role_text(role_part)
            
            if clean_role and len(clean_role) < 25 and nick:
                main_roles.append(f"{nick}: {normalize_role(clean_role)}")
            current_nick = ""
            continue
            
        # РОЛИ (формат "Ты — ...")
        role_raw = None
        if "Твоя роль в игре:" in line: role_raw = line.split("Твоя роль в игре:")[1]
        elif "Твоя роль -" in line: role_raw = line.split("Твоя роль -")[1]
        elif "Ты —" in line: role_raw = line.split("Ты —")[1]
        elif "Ты -" in line: role_raw = line.split("Ты -")[1]

        if role_raw:
            clean_role = clean_role_text(role_raw)
            if clean_role:
                display_nick = current_nick if current_nick else "Неизвестный"
                main_roles.append(f"{display_nick}: {normalize_role(clean_role)}")
            current_nick = ""
            continue
            
        # СОЮЗНИКИ
        if is_ally_block and (" - " in line or " — " in line):
            if " — " in line: parts = line.split(" — ")
            else: parts = line.split(" - ")
                
            if len(parts) >= 2:
                nick = parts[0].strip()
                role = parts[-1].strip()
                current_ally_block.append(f"{nick} - {role}")
            continue

    if current_ally_block:
        ally_blocks.append(current_ally_block)

    if mode == "all":
        final_text = ""
        if main_roles:
            final_text += "Роли:\n"
            for r in main_roles: final_text += r + "\n"
            final_text += "\n"
            
        for block in ally_blocks:
            final_text += "Запомни своих союзников:\n"
            for a in block: final_text += a + "\n"
            final_text += "\n"

        if final_text.strip(): await message.answer(final_text.strip())
        else: await message.answer("Роли не найдены.")

    elif mode == "unknown":
        if not living_players:
            await message.answer("Я не нашел список живых игроков.")
            return

        known_clean_nicks = []
        for block in ally_blocks:
            for a in block:
                if color == "tru":
                    known_clean_nicks.append(clean_nick(a.split(" - ")[0].split(" — ")[0]))
                elif color in a:
                    nick = a.split(" - ")[0].split(" — ")[0]
                    known_clean_nicks.append(clean_nick(nick))
                
        unknown = []
        for p in living_players:
            if color == "tru":
                saved_prefixes = get_prefixes()
                if not any(prefix in p for prefix in saved_prefixes):
                    continue
            else:
                if color not in p: continue
            
            clean_p = clean_nick(p)
            is_known = False
            for k in known_clean_nicks:
                if k and (k in clean_p or clean_p in k):
                    is_known = True
                    break
                    
            if not is_known:
                unknown.append(p)
                
        if unknown:
            title = "Неизвестные (Тру)" if color == "tru" else f"Неизвестные ({color})"
            await message.answer(f"{title}:\n" + "\n".join(unknown))
        else:
            title = "Все известны (Тру)" if color == "tru" else f"Все {color} известны!"
            await message.answer(title)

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
