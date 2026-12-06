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
        [types.InlineKeyboardButton(text="📋 Собрать всех", callback_data="mode_all")],
        [types.InlineKeyboardButton(text="🕵️ Найти неизвестных", callback_data="mode_unknown")]
    ])
    await message.answer("Выбери, что нужно сделать:", reply_markup=keyboard)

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

def clean_text(text):
    return "".join(c for c in text if c.isalnum() or c == " ").strip()

def normalize_role(role):
    role = role.lower()
    if "мж" in role or "мирн" in role: return "Мирный житель"
    if "док" in role: return "Доктор"
    if "ком" in role: return "Комиссар"
    if "серж" in role: return "Сержант"
    if "маф" in role: return "Мафия"
    if "дон" in role: return "Дон"
    return role.capitalize()

@dp.message(F.text)
async def parse_roles(message: types.Message):
    text = message.text
    if text.startswith('/'): return
        
    data = user_data.get(message.from_user.id, {"mode": "all"})
    mode = data["mode"]
    color = data.get("color", "")
    
    lines = text.split("\n")
    living_players = []
    allies = []
    
    # 1 - Живые, 2 - Союзники
    current_block = 0

    for i in range(len(lines)):
        line = lines[i].strip()
        if not line: continue
            
        if "Живые игроки:" in line:
            current_block = 1
            continue
        if "Запомни" in line:
            current_block = 2
            continue

        # Пропускаем мусор
        if "Команда" in line or "Всего" in line or "Мирные жители" in line or "Одиночные" in line or "HeplerTour" in line or "Из них" in line:
            continue
        if line.startswith("✅") or "Когда начнется" in line or "Активную" in line or "Твоя задача" in line or "Спаси" in line or "Ничем" in line or "Каждую ночь" in line or "Распорядитель" in line or "Кровожадный" in line or line.startswith("---") or line.startswith("👥"):
            continue

        # --- БЛОК 1: ЖИВЫЕ ---
        if current_block == 1:
            # Очищаем от цифр в начале (например, "1. ")
            clean_line = line.replace("*", "").strip()
            if ". " in clean_line[:4]:
                clean_line = clean_line.split(". ", 1)[1]
            
            if clean_line:
                living_players.append(clean_line)
            continue

        # --- БЛОК 2: СОЮЗНИКИ ---
        elif current_block == 2:
            # Ищем длинное тире (—) или дефис (-)
            if " — " in line or " - " in line:
                if " — " in line: parts = line.split(" — ")
                else: parts = line.split(" - ")
                    
                if len(parts) >= 2:
                    nick = parts[0].strip()
                    role = clean_text(parts[-1])
                    if len(role) < 25:
                        allies.append({"nick": nick, "role": normalize_role(role)})
                continue

    # --- СБОРКА ОТВЕТА ---
    if mode == "all":
        final_text = ""
        if living_players:
            final_text += "Живые игроки:\n"
            for p in living_players:
                final_text += f"{p}\n"
            final_text += "\n"
            
        if allies:
            final_text += "Союзники:\n"
            for a in allies:
                final_text += f"{a['nick']} — {a['role']}\n"
                
        if final_text.strip():
            await message.answer(final_text.strip())
        else:
            await message.answer("Роли не найдены.")

    elif mode == "unknown":
        # Ищем известных нужного цвета
        known_words = []
        for a in allies:
            if color in a["nick"]:
                words = a["nick"].split()
                if words: known_words.append(clean_text(words[-1]))
                
        unknown = []
        for p in living_players:
            if color not in p: continue 
            words = p.split()
            if not words: continue
            
            short_nick = clean_text(words[-1])
            
            is_known = False
            for k in known_words:
                if k in short_nick or short_nick in k:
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
