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
    await callback.message.edit_text("Жду текст для сбора ролей...")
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

    for i in range(len(lines)):
        line = lines[i].strip()
        if not line: continue
            
        # Переключение блоков
        if "Живые игроки:" in line:
            is_living_block, is_ally_block = True, False
            continue
        if "Запомни своих союзников" in line:
            if current_ally_block:
                ally_blocks.append(current_ally_block)
                current_ally_block = []
            is_living_block, is_ally_block = False, True
            continue
        if "Из них:" in line:
            is_living_block, is_ally_block = False, False
            continue
            
        # Пропускаем мусор
        if "Команда" in line or "Всего" in line or "Мирные" in line or "Одиночные" in line or line.startswith("👥") or line.startswith("---"):
            continue
        if line.startswith("✅") or "Когда начнется" in line or "Активную" in line or "Ты -" in line or "Ты –" in line:
            continue

        # 1. Сбор ЖИВЫХ
        if is_living_block:
            if line[0].isdigit() or "🌚" in line or "🌝" in line or "🔵" in line or "🟠" in line:
                clean = line.replace("*", "").strip()
                if ". " in clean[:4]: 
                    clean = clean.split(". ", 1)[1]
                living_players.append(clean)
            continue
            
        # 2. Сбор ролей и союзников
        if line.endswith(":"):
            current_nick = line[:-1].replace("*", "").strip()
            continue
            
        if "Твоя роль в игре:" in line:
            role_part = line.split("Твоя роль в игре:")[1].strip()
            clean_role = ""
            for char in role_part:
                if char.isalnum() or char == " ":
                    clean_role += char
                elif clean_role != "":
                    break
            clean_role = clean_role.strip()
            
            if current_nick and clean_role:
                main_roles.append(f"{current_nick}: {clean_role}")
            current_nick = ""
            continue
            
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

    # --- СБОРКА ОТВЕТА ---
    if mode == "all":
        final_text = ""
        if main_roles:
            final_text += "Твоя роль в игре:\n"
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
            await message.answer("Я не нашел блок 'Живые игроки:' в твоем тексте. Скинь полный текст.")
            return

        # Собираем известных союзников нужного цвета
        known_words = []
        for block in ally_blocks:
            for a in block:
                if color in a:
                    nick = a.split(" - ")[0].split(" — ")[0]
                    words = nick.split()
                    if words: known_words.append("".join(c for c in words[-1] if c.isalnum()))
                
        unknown = []
        for p in living_players:
            if color not in p: continue
            
            words = p.split()
            if not words: continue
            short_nick = "".join(c for c in words[-1] if c.isalnum())
            
            is_known = False
            for k in known_words:
                if k and (k in short_nick or short_nick in k):
                    is_known = True
                    break
                    
            if not is_known:
                unknown.append(p)
                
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
