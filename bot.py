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
    await callback.message.edit_text("Режим: Собрать всех. Скидывай текст с ролями.")
    await callback.answer()

@dp.callback_query(F.data == "mode_unknown")
async def set_unknown(callback: types.CallbackQuery):
    keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="🌝 Светлые", callback_data="unk_light"), types.InlineKeyboardButton(text="🌚 Темные", callback_data="unk_dark")],
        [types.InlineKeyboardButton(text="🔵 Синие", callback_data="unk_blue"), types.InlineKeyboardButton(text="🔴 Красные", callback_data="unk_red")],
        [types.InlineKeyboardButton(text="🟠 Оранжевые", callback_data="unk_orange")]
    ])
    await callback.message.edit_text("Выбери свой цвет (я вычеркну известных):", reply_markup=keyboard)
    await callback.answer()

@dp.callback_query(F.data.startswith("unk_"))
async def set_unk_color(callback: types.CallbackQuery):
    color_map = {"unk_light": "🌝", "unk_dark": "🌚", "unk_blue": "🔵", "unk_red": "🔴", "unk_orange": "🟠"}
    color = color_map[callback.data]
    user_data[callback.from_user.id] = {"mode": "unknown", "color": color}
    await callback.message.edit_text(f"Цвет: {color}. Скидывай текст, и я покажу неизвестных.")
    await callback.answer()

# --- 3. ПАРСИНГ ---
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
            
        if "Запомни" in line or "Команда" in line: continue
        if line.startswith("✅") or "Когда начнется" in line or "Активную" in line or "Ты -" in line or "Ты –" in line or "Твоя задача" in line: continue

        # Роли
        if "Твоя роль в игре:" in line:
            role_part = line.split("Твоя роль в игре:")[1].strip()
            if line.split("Твоя роль в игре:")[0].strip():
                current_nick = line.split("Твоя роль в игре:")[0].replace(":", "").replace("*", "").strip()
            
            clean_role = "".join(c for c in role_part if c.isalnum() or c == " ").strip()
            if len(clean_role) < 25 and current_nick:
                solo_roles.append({"nick": current_nick, "role": clean_role})
            current_nick = ""
            continue

        # Короткие роли
        if ":" in line and "Твоя роль" not in line:
            parts = line.split(":")
            nick = parts[0].replace("*", "").strip()
            role = parts[1].strip()
            clean_role = "".join(c for c in role if c.isalnum() or c == " ").strip()
            if clean_role and len(clean_role) < 25:
                solo_roles.append({"nick": nick, "role": clean_role})
            current_nick = ""
            continue

        # Союзники
        if " - " in line or " — " in line:
            if " — " in line: parts = line.split(" — ")
            else: parts = line.split(" - ")
                
            if len(parts) >= 2:
                nick = parts[0].strip()
                role = parts[-1].strip()
                if not role and i + 1 < len(lines): role = lines[i+1].strip()
                
                if len(role) < 25:
                    allies.append({"nick": nick, "role": role})
            continue

        if line:
            current_nick = line.replace(":", "").replace("*", "").strip()

    # --- СБОРКА ОТВЕТА ---
    if mode == "all":
        # Просто собираем всех и убираем эмодзи
        final_text = ""
        if solo_roles:
            for r in solo_roles:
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
        # Ищем неизвестных нужного цвета
        known_nicks = []
        for a in allies:
            if color in a["nick"]: # Ищем цвет в нике союзника
                # Берем последнее слово для сравнения
                words = a["nick"].split()
                if words: known_nicks.append(words[-1])
                
        unknown = []
        for r in solo_roles:
            if color not in r["nick"]: # Берем только игроков нужного цвета
                continue
                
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
            text_out = f"Неизвестные игроки ({color}):\n" + "\n".join(unknown)
            await message.answer(text_out)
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
