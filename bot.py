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
    
    # Флаг, в каком блоке мы находимся
    # 1 - Живые, 2 - Известные (Запомни)
    current_block = 0
    current_nick = ""

    for i in range(len(lines)):
        line = lines[i].strip()
        if not line: continue
            
        # Переключаем блоки
        if "Живые игроки:" in line:
            current_block = 1
            continue
        if "Из них:" in line or "Запомни" in line:
            current_block = 2
            continue
            
        # Пропускаем мусор
        if "Команда" in line or "Всего" in line or "Мирные жители" in line or "Одиночные" in line or "HeplerTour" in line:
            continue
        if line.startswith("✅") or "Когда начнется" in line or "Активную" in line or "Твоя задача" in line or "Спаси" in line or "Ничем" in line or "Каждую ночь" in line or "Распорядитель" in line or "Кровожадный" in line or line.startswith("---"):
            continue

        # --- БЛОК 1: ЖИВЫЕ ---
        if current_block == 1:
            # Если это строка с ролью (Ник: Роль) - маловероятно в блоке живых, но на всякий случай
            if ":" in line and "Ты" not in line:
                parts = line.split(":")
                nick = parts[0].replace("*", "").strip()
                role = clean_text(parts[1])
                if role and len(role) < 25:
                    living_players.append({"nick": nick, "role": normalize_role(role)})
                continue
            
            # Если это просто ник из списка (1. 🌚 ♰ | Ник)
            if line[0].isdigit() or "." in line[:4] or "♰" in line or "BR" in line or "🌚" in line or "🌝" in line:
                # Очищаем от цифр в начале
                clean_line = line.replace("*", "").strip()
                if ". " in clean_line[:4]:
                    clean_line = clean_line.split(". ", 1)[1]
                # Сохраняем как живого (роль пока неизвестна)
                living_players.append({"nick": clean_line, "role": "Неизвестно"})
                continue

        # --- БЛОК 2: ИЗВЕСТНЫЕ (ЗАПОМНИ) ---
        elif current_block == 2:
            # Союзники (Ник - Роль)
            if " - " in line or " — " in line:
                if " — " in line: parts = line.split(" — ")
                else: parts = line.split(" - ")
                    
                if len(parts) >= 2:
                    nick = parts[0].strip()
                    role = clean_text(parts[-1])
                    if not role and i + 1 < len(lines): role = clean_text(lines[i+1])
                    if len(role) < 25:
                        allies.append({"nick": nick, "role": normalize_role(role)})
                continue

            # Ручной ввод роли (Ник: Роль)
            if ":" in line and "Ты" not in line and "Твоя роль" not in line:
                parts = line.split(":")
                if len(parts) >= 2:
                    nick = parts[0].replace("*", "").strip()
                    role = clean_text(parts[1])
                    if role and len(role) < 25:
                        allies.append({"nick": nick, "role": normalize_role(role)})
                continue

            # Роль на отдельной строке (Ты — Роль!)
            if "Ты —" in line or "Ты -" in line:
                role = line.replace("Ты —", "").replace("Ты -", "").strip()
                clean_role = clean_text(role)
                if clean_role and current_nick:
                    allies.append({"nick": current_nick, "role": normalize_role(clean_role)})
                current_nick = ""
                continue

            if line:
                current_nick = line.replace(":", "").replace("*", "").strip()

    # --- СБОРКА ОТВЕТА ---
    if mode == "all":
        final_text = ""
        if living_players:
            final_text += "Живые игроки:\n"
            for p in living_players:
                final_text += f"{p['nick']}\n"
            final_text += "\n"
            
        if allies:
            final_text += "Запомни своих союзников:\n"
            for a in allies:
                final_text += f"{a['nick']} — {a['role']}\n"
                
        if final_text.strip():
            await message.answer(final_text.strip())
        else:
            await message.answer("Роли не найдены.")

    elif mode == "unknown":
        # Берем слова из известных ников (союзников) нужного цвета
        known_words = []
        for a in allies:
            if color in a["nick"]:
                words = a["nick"].split()
                if words: known_words.append(clean_text(words[-1]))
                
        unknown = []
        for p in living_players:
            # Берем только живых нужного цвета
            if color not in p["nick"]: continue 
            words = p["nick"].split()
            if not words: continue
            
            # Берем последнее слово из живого
            short_nick = clean_text(words[-1])
            
            is_known = False
            for k in known_words:
                if k in short_nick or short_nick in k:
                    is_known = True
                    break
                    
            if not is_known:
                unknown.append(p["nick"])
                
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
