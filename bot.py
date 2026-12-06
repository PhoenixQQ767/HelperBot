import asyncio
import os
import logging
from aiohttp import web
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command

BOT_TOKEN = os.environ.get("BOT_TOKEN")
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
user_data = {}

# --- 1. ГЛАВНОЕ МЕНЮ ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="📋 Собрать всех (список)", callback_data="mode_all")],
        [types.InlineKeyboardButton(text="🕵️ Найти неизвестных", callback_data="mode_unknown")]
    ])
    await message.answer("Выбери, что нужно сделать:", reply_markup=keyboard)

# --- 2. ВЫБОР РЕЖИМА ---
@dp.callback_query(F.data == "mode_all")
async def set_all(callback: types.CallbackQuery):
    user_data[callback.from_user.id] = {"mode": "all"}
    await callback.message.edit_text("Режим: Собрать всех. Скидывай текст.")
    await callback.answer()

@dp.callback_query(F.data == "mode_unknown")
async def set_unknown(callback: types.CallbackQuery):
    keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="🌝 Светлые", callback_data="unk_light"), types.InlineKeyboardButton(text="🌚 Темные", callback_data="unk_dark")],
        [types.InlineKeyboardButton(text="🔵 Синие", callback_data="unk_blue"), types.InlineKeyboardButton(text="🔴 Красные", callback_data="unk_red")],
        [types.InlineKeyboardButton(text="🟠 Оранжевые", callback_data="unk_orange")]
    ])
    await callback.message.edit_text("Выбери свой цвет:", reply_markup=keyboard)
    await callback.answer()

@dp.callback_query(F.data.startswith("unk_"))
async def set_unk_color(callback: types.CallbackQuery):
    color_map = {"unk_light": "🌝", "unk_dark": "🌚", "unk_blue": "🔵", "unk_red": "🔴", "unk_orange": "🟠"}
    color = color_map[callback.data]
    user_data[callback.from_user.id] = {"mode": "unknown", "color": color}
    await callback.message.edit_text(f"Цвет: {color}. Скидывай текст.")
    await callback.answer()

# --- 3. УНИВЕРСАЛЬНЫЙ ПАРСИНГ ---
def clean_text(text):
    # Оставляем только буквы, цифры и пробелы (убираем эмодзи и знаки препинания)
    return "".join(c for c in text if c.isalnum() or c == " ").strip()

@dp.message(F.text)
async def parse_roles(message: types.Message):
    text = message.text
    if text.startswith('/'): return
        
    data = user_data.get(message.from_user.id, {"mode": "all"})
    mode = data["mode"]
    color = data.get("color", "")
    
    lines = text.split("\n")
    solo_roles = []
    allies = []
    current_nick = ""

    for i in range(len(lines)):
        line = lines[i].strip()
        if not line: continue
            
        # Пропускаем мусор и длинные описания
        if "Запомни" in line or "Команда" in line: continue
        if line.startswith("✅") or "Когда начнется" in line or "Активную" in line or "Твоя задача" in line or "Выбранный" in line or "Вы можете" in line or "Хладнокровный" in line:
            continue

        # 1. Ищем роль в любом из 4 форматов
        role_raw = None
        if "Твоя роль в игре:" in line:
            role_raw = line.split("Твоя роль в игре:")[1]
        elif "Твоя роль -" in line:
            role_raw = line.split("Твоя роль -")[1]
        elif "Ты —" in line:
            role_raw = line.split("Ты —")[1]
        elif "Ты -" in line:
            role_raw = line.split("Ты -")[1]

        if role_raw:
            # Очищаем роль от смайликов, точек и восклицательных знаков
            clean_role = clean_text(role_raw)
            if clean_role and current_nick:
                solo_roles.append({"nick": current_nick, "role": clean_role})
            current_nick = ""
            continue

        # 2. Союзники (ищем дефис или длинное тире)
        if " - " in line or " — " in line:
            if " — " in line: parts = line.split(" — ")
            else: parts = line.split(" - ")
                
            if len(parts) >= 2:
                nick = parts[0].strip()
                role = clean_text(parts[-1])
                if not role and i + 1 < len(lines): 
                    role = clean_text(lines[i+1])
                
                if len(role) < 25:
                    allies.append({"nick": nick, "role": role})
            continue

        # 3. Если это ник (заканчивается на двоеточие или просто текст)
        if line:
            # Если ник написан слитно с ролью через двоеточие
            if ":" in line and len(line.split(":")) == 2 and "Ты" not in line and "Твоя роль" not in line:
                 parts = line.split(":")
                 n = parts[0].replace("*", "").strip()
                 r = clean_text(parts[1])
                 if r and len(r) < 25:
                     solo_roles.append({"nick": n, "role": r})
                     current_nick = ""
                     continue
            # Иначе запоминаем как ник
            current_nick = line.replace(":", "").replace("*", "").strip()

    # --- СБОРКА ОТВЕТА ---
    if mode == "all":
        final_text = ""
        if solo_roles:
            for r in solo_roles:
                # Убираем цвета из ников
                clean_nick = r["nick"].replace("🌝", "").replace("🌚", "").replace("🔵", "").replace("🔴", "").replace("🟠", "").strip()
                final_text += f"{clean_nick}: {r['role']}\n"
            final_text += "\n"
            
        if allies:
            final_text += "Запомни своих союзников:\n"
            for a in allies:
                clean_nick = a["nick"].replace("🌝", "").replace("🌚", "").replace("🔵", "").replace("🔴", "").replace("🟠", "").strip()
                final_text += f"{clean_nick} — {a['role']}\n"
                
        if final_text.strip():
            await message.answer(final_text.strip())
        else:
            await message.answer("Роли не найдены.")

    elif mode == "unknown":
        # Ищем известных союзников нужного цвета
        known_nicks = []
        for a in allies:
            if color in a["nick"]:
                words = a["nick"].split()
                if words: known_nicks.append(words[-1]) # Берем последнее слово из ника
                
        unknown = []
        for r in solo_roles:
            if color not in r["nick"]: continue # Берем только живых нужного цвета
            
            words = r["nick"].split()
            if not words: continue
            short_nick = words[-1]
            
            is_known = False
            for k in known_nicks:
                if k in short_nick or short_nick in k:
                    is_known = True
                    break
                    
            if not is_known:
                unknown.append(r["nick"])
                
        if unknown:
            await message.answer(f"Неизвестные игроки ({color}):\n" + "\n".join(unknown))
        else:
            await message.answer(f"Все игроки цвета {color} уже известны!")

async def handle(request):
    return web.Response(text="Bot is running!")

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
