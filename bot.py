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

# --- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ---
def clean_nick(nick):
    # Убираем цифры с точкой в начале (например, "1. ")
    nick = nick.replace("*", "").strip()
    if ". " in nick[:4]:
        nick = nick.split(". ", 1)[1]
    return nick.strip()

def normalize_role(role):
    role = role.lower()
    if "мж" in role or "мирн" in role: return "Мирный житель"
    if "док" in role: return "Доктор"
    if "ком" in role: return "Комиссар"
    if "серж" in role: return "Сержант"
    if "маф" in role: return "Мафия"
    if "дон" in role: return "Дон"
    return role.capitalize()

# --- 3. ПАРСИНГ ---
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
    
    is_living_block = False
    is_ally_block = False

    for i in range(len(lines)):
        line = lines[i].strip()
        if not line: continue
            
        if "Живые игроки:" in line:
            is_living_block = True
            is_ally_block = False
            continue
        if "Запомни" in line or "Союзники:" in line:
            is_living_block = False
            is_ally_block = True
            continue
        if "Из них:" in line:
            is_living_block = False
            is_ally_block = False
            continue

        # Пропускаем мусор
        if "Команда" in line or "Всего" in line or "Мирные жители" in line or "Одиночные" in line or "HeplerTour" in line or line.startswith("👥") or line.startswith("---"):
            continue
        if line.startswith("✅") or "Когда начнется" in line or "Активную" in line or "Твоя задача" in line or "Спаси" in line or "Ничем" in line or "Каждую ночь" in line or "Распорядитель" in line or "Кровожадный" in line:
            continue

        # 1. Сбор ЖИВЫХ
        if is_living_block:
            # Если строка начинается с цифры или содержит смайлик, это игрок
            if line[0].isdigit() or "🌚" in line or "🌝" in line or "🔵" in line or "🟠" in line:
                living_players.append(clean_nick(line))
            continue

        # 2. Сбор СОЮЗНИКОВ
        if is_ally_block:
            # Если есть тире (длинное или короткое)
            if " — " in line or " - " in line:
                if " — " in line: parts = line.split(" — ")
                else: parts = line.split(" - ")
                    
                if len(parts) >= 2:
                    nick = parts[0].strip()
                    role = parts[-1].strip()
                    # Очищаем роль от эмодзи и лишних символов
                    clean_role = "".join(c for c in role if c.isalnum() or c == " ").strip()
                    if len(clean_role) < 25:
                        allies.append({"nick": nick, "role": normalize_role(clean_role)})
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
        # Собираем последние слова известных союзников нужного цвета
        known_words = []
        for a in allies:
            if color in a["nick"]:
                words = a["nick"].split()
                if words: 
                    known_words.append("".join(c for c in words[-1] if c.isalnum()))
                
        unknown = []
        for p in living_players:
            if color not in p: continue 
            
            words = p.split()
            if not words: continue
            
            # Берем последнее слово из живого игрока
            short_nick = "".join(c for c in words[-1] if c.isalnum())
            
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
