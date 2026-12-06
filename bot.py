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
    await message.answer("Выбери режим:", reply_markup=keyboard)

@dp.callback_query(F.data == "mode_all")
async def set_all(callback: types.CallbackQuery):
    user_data[callback.from_user.id] = {"mode": "all"}
    await callback.message.edit_text("Скидывай текст.")
    await callback.answer()

@dp.callback_query(F.data == "mode_unknown")
async def set_unknown(callback: types.CallbackQuery):
    keyboard = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="🌝 Светлые", callback_data="unk_light"), types.InlineKeyboardButton(text="🌚 Темные", callback_data="unk_dark")],
        [types.InlineKeyboardButton(text="🔵 Синие", callback_data="unk_blue"), types.InlineKeyboardButton(text="🔴 Красные", callback_data="unk_red")],
        [types.InlineKeyboardButton(text="🟠 Оранжевые", callback_data="unk_orange")]
    ])
    await callback.message.edit_text("Выбери цвет:", reply_markup=keyboard)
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
    
    living = []
    allies = []
    is_living = False
    is_ally = False

    for line in text.split("\n"):
        line = line.strip()
        if not line: continue
        
        if "Живые игроки:" in line:
            is_living, is_ally = True, False
            continue
        if "Запомни" in line or "Союзники:" in line:
            is_living, is_ally = False, True
            continue
        if "Из них:" in line:
            is_living, is_ally = False, False
            continue

        if "Команда" in line or "Всего" in line or "Мирные" in line or "Одиночные" in line or "HeplerTour" in line or line.startswith("👥") or line.startswith("---") or line.startswith("✅"):
            continue

        if is_living:
            # Берем всю строку как есть
            if line[0].isdigit() or "🌚" in line or "🌝" in line or "🔵" in line or "🟠" in line:
                clean = line.replace("*", "").strip()
                if ". " in clean[:4]: clean = clean.split(". ", 1)[1]
                living.append(clean)
                
        if is_ally:
            if " — " in line or " - " in line:
                if " — " in line: parts = line.split(" — ")
                else: parts = line.split(" - ")
                if len(parts) >= 2:
                    nick = parts[0].strip()
                    role = "".join(c for c in parts[-1] if c.isalnum() or c == " ").strip()
                    if len(role) < 25:
                        allies.append(f"{nick} — {role}")

    if mode == "all":
        res = ""
        if living: res += "Живые:\n" + "\n".join(living) + "\n\n"
        if allies: res += "Союзники:\n" + "\n".join(allies)
        if res: await message.answer(res)
        else: await message.answer("Ничего не найдено.")

    elif mode == "unknown":
        known = []
        for a in allies:
            if color in a:
                words = a.split(" — ")[0].split()
                if words: known.append("".join(c for c in words[-1] if c.isalnum()))
                
        unknown = []
        for p in living:
            if color not in p: continue
            words = p.split()
            if not words: continue
            short = "".join(c for c in words[-1] if c.isalnum())
            
            found = False
            for k in known:
                if k in short or short in k:
                    found = True
                    break
            if not found:
                unknown.append(p)
                
        if unknown: await message.answer(f"Неизвестные ({color}):\n" + "\n".join(unknown))
        else: await message.answer(f"Все {color} известны!")

async def handle(request):
    return web.Response(text="OK")

async def main():
    app = web.Application()
    app.router.add_get("/", handle)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.environ.get("PORT", 8080))).start()
    await dp.start_polling(bot)

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
