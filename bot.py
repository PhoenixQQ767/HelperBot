import asyncio
import os
import logging
from aiohttp import web
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command

# Токен берется из настроек Render
BOT_TOKEN = os.environ.get("BOT_TOKEN")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Хранилище в памяти (сбрасывается при перезапуске, но для бесплатного хостинга сойдет)
user_data = {}

# --- 1. МЕНЮ ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="Комбат (🌝/🌚)", callback_data="combat")],
        [types.InlineKeyboardButton(text="Баку (🔵/🔴)", callback_data="baku")],
        [types.InlineKeyboardButton(text="Осо (🟠/🔵)", callback_data="oso")],
        [types.InlineKeyboardButton(text="Тру (по приставке)", callback_data="tru")]
    ])
    await message.answer("Выбери игру, в которую играешь:", reply_markup=keyboard)

# --- 2. ОБРАБОТКА КНОПОК ---
@dp.callback_query(F.data == "combat")
async def set_combat(callback: types.CallbackQuery):
    keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="Светлые 🌝", callback_data="combat_light"), types.InlineKeyboardButton(text="Темные 🌚", callback_data="combat_dark")]
    ])
    await callback.message.edit_text("Выбери свой цвет в Комбате:", reply_markup=keyboard)
    await callback.answer()

@dp.callback_query(F.data == "baku")
async def set_baku(callback: types.CallbackQuery):
    keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="Синие 🔵", callback_data="baku_blue"), types.InlineKeyboardButton(text="Красные 🔴", callback_data="baku_red")]
    ])
    await callback.message.edit_text("Выбери свой цвет в Баку:", reply_markup=keyboard)
    await callback.answer()

@dp.callback_query(F.data == "oso")
async def set_oso(callback: types.CallbackQuery):
    keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="Оранжевые 🟠", callback_data="oso_orange"), types.InlineKeyboardButton(text="Синие 🔵", callback_data="oso_blue")]
    ])
    await callback.message.edit_text("Выбери свой цвет в Осо:", reply_markup=keyboard)
    await callback.answer()

@dp.callback_query(F.data.startswith("combat_") | F.data.startswith("baku_") | F.data.startswith("oso_"))
async def save_color(callback: types.CallbackQuery):
    mode, color = callback.data.split('_')
    emoji = ""
    if color == "light": emoji = "🌝"
    elif color == "dark": emoji = "🌚"
    elif color == "blue": emoji = "🔵"
    elif color == "red": emoji = "🔴"
    elif color == "orange": emoji = "🟠"
    
    user_data[callback.from_user.id] = {"color": emoji, "mode": mode}
    await callback.message.edit_text(f"Отлично! Твой цвет: {emoji}. Теперь скидывай текст с ролями.")
    await callback.answer()

@dp.callback_query(F.data == "tru")
async def set_tru(callback: types.CallbackQuery):
    user_data[callback.from_user.id] = {"color": "prefix", "mode": "tru"}
    await callback.message.edit_text("Режим Тру включен. Я буду искать союзников по приставкам. Скидывай текст.")
    await callback.answer()

# --- 3. ПАРСИНГ ---
@dp.message(F.text)
async def parse_roles(message: types.Message):
    text = message.text
    if text.startswith('/'): return
        
    data = user_data.get(message.from_user.id, {"color": "🌝", "mode": "combat"})
    user_color = data["color"]
    game_mode = data["mode"]
    
    lines = text.split("\n")
    solo_roles = []
    allies = []
    current_nick = ""

    for i in range(len(lines)):
        line = lines[i].strip()
        if not line: continue
            
        if "Запомни" in line or "Команда" in line:
            continue
            
        if line.startswith("✅") or "Когда начнется" in line or "Активную" in line or "Ты -" in line or "Ты –" in line or "Твоя задача" in line:
            continue

        # Роли
        if "Твоя роль в игре:" in line:
            role_part = line.split("Твоя роль в игре:")[1].strip()
            if line.split("Твоя роль в игре:")[0].strip():
                current_nick = line.split("Твоя роль в игре:")[0].replace(":", "").replace("*", "").strip()
            clean_role = "".join(c for c in role_part if c.isalnum() or c == " ").strip()
            if len(clean_role) < 25 and current_nick:
                solo_roles.append(current_nick + ": " + clean_role)
            current_nick = ""
            continue

        if ":" in line and "Твоя роль" not in line:
            parts = line.split(":")
            nick = parts[0].replace("*", "").strip()
            role = parts[1].strip()
            clean_role = "".join(c for c in role if c.isalnum() or c == " ").strip()
            if clean_role and len(clean_role) < 25:
                solo_roles.append(nick + ": " + clean_role)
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
                
                is_match = False
                if game_mode == "tru":
                    if "♰" in line or "🥀" in line or "℘" in line: is_match = True
                else:
                    if user_color in line: is_match = True
                        
                if len(role) < 25 and is_match:
                    allies.append(nick + " — " + role)
            continue

        if line and "🌝" not in line and "🌚" not in line:
            current_nick = line.replace(":", "").replace("*", "").strip()

    final_text = ""
    if solo_roles:
        for item in solo_roles: final_text += item + "\n"
        final_text += "\n"

    if allies:
        final_text += "Запомни своих союзников:\n"
        for item in allies: final_text += item + "\n"

    if final_text.strip():
        await message.answer(final_text.strip())
    else:
        await message.answer("Не удалось найти роли или союзников. Проверь текст.")

# --- 4. ВЕБ-СЕРВЕР ДЛЯ RENDER ---
async def handle(request):
    return web.Response(text="Bot is running!")

async def main():
    # Запускаем веб-сервер
    app = web.Application()
    app.router.add_get("/", handle)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    
    print(f"Веб-сервер запущен на порту {port}")
    # Запускаем бота
    await dp.start_polling(bot)

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
