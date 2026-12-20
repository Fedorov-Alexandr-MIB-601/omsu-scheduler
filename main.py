import os
import asyncio
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


from dotenv import load_dotenv
load_dotenv()


from aiogram import Bot, Dispatcher, Router, F
from aiogram.filters import Command, CommandStart, CommandObject
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

import OmsuAPI
from OmsuAPI import OmsuGroupCache
from Database import *

import PolzaRequests
from PolzaRequests import GenerativeModel, Models, get_primitive_message_history

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
if TELEGRAM_BOT_TOKEN is None:
    raise ValueError("TELEGRAM_BOT_TOKEN is not set in the environment variables.")

POLZA_AI_API_KEY = os.getenv("POLZA_AI_API_KEY")
if POLZA_AI_API_KEY is None:
    raise ValueError("POLZA_AI_API_KEY is not set in the environment variables.")

llm = GenerativeModel(api_key=POLZA_AI_API_KEY, model_id=Models.GPT_6_1_Terra.value)

bot = Bot(token=TELEGRAM_BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
router = Router()
dp.include_router(router)

db = DataBase("app.db")

omsu_group_cache = OmsuGroupCache(OmsuAPI.fetch_groups())

class OmsuGroupForm(StatesGroup):
    waiting_for_group = State()

@dp.message(CommandStart())
async def start(message: Message):
    if not db.is_user_exist(message.chat.id):
        db.add_user(message.chat.id)
    await message.answer("Привет! Используй /set_group для указания группы")

@dp.message(Command("set_group"))
async def set_group_command(message: Message, state : FSMContext):
    await state.set_state(OmsuGroupForm.waiting_for_group)
    await message.answer("Введите код группы в формате ''МИБ-601-О-02'' (без кавычек)")

@router.message(OmsuGroupForm.waiting_for_group, F.text)
async def receive_group(message: Message, state: FSMContext):
    if not db.is_user_exist(message.chat.id):
        db.add_user(message.chat.id)
    group_code = message.text.strip()

    if not group_code:
        await state.clear()
        await message.answer(f"Такой группы нет")
        return

    if not omsu_group_cache.is_group_exist(group_code):
        await state.clear()
        await message.answer(f"Такой группы нет")
        return
    

    db.set_group(message.chat.id, group_code, omsu_group_cache.get_group_id(group_code))
    await state.clear()
    await message.answer(f"Запомнил: {group_code}")

@router.message(OmsuGroupForm.waiting_for_group)
async def reject_input(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Такой группы нет")

days = ("Понедельник", "Вторник", "Среда", "Четверг",
        "Пятница", "Суббота", "Воскресенье")

def get_lessons_for_day(date: str, group_id) -> str:
    """DD.MM.YYYY"""
    dt = datetime.strptime(date, "%d.%m.%Y")
    
    answer_text = f"🗓️ Расписание на <b>{date}</b> ({days[dt.weekday()]}):\n\n"
    schedule = OmsuAPI.fetch_schedule_for_group(group_id)
    if (schedule is None):
        return f"Что-то пошло не так. Попробуйте позже.\n"

    if (schedule['success'] is False):
        return f"Что-то пошло не так. Попробуйте позже.\n"

    day_was_found = False
    for day in schedule['data']:
        if day['day'] == date:
            lessons_map = {}
            lessons_count = 0
            for lesson in day['lessons']:
                if lesson['time'] not in lessons_map:
                    lessons_map[lesson['time']] = True
                    lessons_count += 1

            max_lesson_number = max(lessons_map.keys()) if lessons_map else 0

            if lessons_count == 0:
                answer_text = f"На <b>{date}</b> ({days[dt.weekday()]}) пар нет! 🎉🎉🎉"
                break
            for lesson_number in range(1, max_lesson_number + 1):
                time_counter = 0
                for lesson in day['lessons']:
                    if lesson['time'] == lesson_number:
                        time_counter += 1

                for lesson in day['lessons']:
                    if time_counter == 0:
                        answer_text += f"<b>{lesson_number} пара</b> - Пары нет 🎉\n\n"
                        break
                    
                    if lesson['time'] != lesson_number:
                        continue

                    

                    if time_counter == 1:
                        answer_text += f"<b>{lesson_number} пара</b>\n"
                        answer_text += f"📚 {lesson['lesson']}\n"
                        answer_text += f"👥 {lesson['teacher']}\n"
                        if 'subgroupName' in lesson:
                            answer_text += f"🏷️ <i>{lesson['subgroupName']}</i>\n"
                        else:
                            answer_text += f"🏷️ <i>{lesson['group']}</i>\n"
                        
                        answer_text += f"📍 Аудитория {lesson['auditCorps']}\n\n"
                        break

                    answer_text += f"<b>{lesson_number} пара</b>\n"
                    answer_text += f"📚 {lesson['lesson']}\n"
                    answer_text += f"👥 Преподаватели / 📍 Аудитории:\n"
                    for lesson2 in day['lessons']:
                        if lesson2['time'] != lesson_number:
                            continue
                        answer_text += f"• {lesson2['teacher']} ({lesson2['auditCorps']} )"
                        if 'subgroupName' in lesson2:
                            answer_text += f" <i>{lesson2['subgroupName']}</i>\n"
                        else:
                            answer_text += f" <i>{lesson2['group']}</i>\n"
                    answer_text += f"\n"
                    break
                

                
            day_was_found = True
            break
    if not day_was_found:
        answer_text = f"На <b>{date}</b> ({days[dt.weekday()]}) пар нет! 🎉🎉🎉\n"

    return answer_text


async def day_command(message: Message, day: str):
    if not (db.has_group(message.chat.id)):
        await message.answer("Группа не указана! /set_group")
        return

    answer_text = get_lessons_for_day(day, db.get_group(message.chat.id))


    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Пред. день", callback_data=f"prev_day:{day}"),
            InlineKeyboardButton(text="След. день", callback_data=f"next_day:{day}")]
        ]
    )
    await message.answer(answer_text, parse_mode=ParseMode.HTML, reply_markup=keyboard)

@dp.message(Command("today"))
async def today_command(message: Message):
    if not (db.has_group(message.chat.id)):
        await message.answer("Группа не указана! /set_group")
        return

    tz = ZoneInfo("Asia/Omsk")
    now = datetime.now(tz)
    date_text = now.strftime("%d.%m.%Y")

    await day_command(message, date_text)

@dp.message(Command("tomorrow"))
async def tomorrow_command(message: Message):
    if not (db.has_group(message.chat.id)):
        await message.answer("Группа не указана! /set_group")
        return

    tz = ZoneInfo("Asia/Omsk")
    now = datetime.now(tz)
    tomorrow = now + timedelta(days=1)
    date_text = tomorrow.strftime("%d.%m.%Y")

    await day_command(message, date_text)


@dp.message(Command("week"))
async def week_command(message: Message):
    if not (db.has_group(message.chat.id)):
        await message.answer("Группа не указана! /set_group")
        return

    tz = ZoneInfo("Asia/Omsk")
    now = datetime.now(tz)
    montag = now - timedelta(days=now.weekday())

    answer_text = "Расписание на неделю\n\n"

    for d in range(7):
        tomorrow = montag + timedelta(days=d)
        date_text = tomorrow.strftime("%d.%m.%Y")

        answer_text += get_lessons_for_day(date_text, db.get_group(message.chat.id))
        answer_text += "\n"

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Пред. неделя", callback_data=f"prev_week:{montag.strftime('%d.%m.%Y')}"),
            InlineKeyboardButton(text="След. неделя", callback_data=f"next_week:{montag.strftime('%d.%m.%Y')}")] 
        ]
    )
    await message.answer(answer_text, parse_mode=ParseMode.HTML, reply_markup=keyboard)



@dp.callback_query(F.data.startswith("next_day:"))
async def button_next_day_pressed(callback: CallbackQuery):
    user_id = callback.message.chat.id
    day_text = callback.data.split(":")[1]
    dt = datetime.strptime(day_text, "%d.%m.%Y")
    next_day = dt + timedelta(days=1)
    day = next_day.strftime("%d.%m.%Y")
    answer_text = get_lessons_for_day(day, db.get_group(user_id))
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Пред. день", callback_data=f"prev_day:{day}"),
            InlineKeyboardButton(text="След. день", callback_data=f"next_day:{day}")] 
        ]
    )
    await callback.answer()
    await callback.message.edit_text(answer_text, parse_mode=ParseMode.HTML, reply_markup=keyboard)


@dp.callback_query(F.data.startswith("prev_day:"))
async def button_prev_day_pressed(callback: CallbackQuery):
    user_id = callback.message.chat.id
    day_text = callback.data.split(":")[1]
    dt = datetime.strptime(day_text, "%d.%m.%Y")
    prev_day = dt - timedelta(days=1)
    day = prev_day.strftime("%d.%m.%Y")
    answer_text = get_lessons_for_day(day, db.get_group(user_id))
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Пред. день", callback_data=f"prev_day:{day}"),
             InlineKeyboardButton(text="След. день", callback_data=f"next_day:{day}")]
        ]
    )
    await callback.answer()
    await callback.message.edit_text(answer_text, parse_mode=ParseMode.HTML, reply_markup=keyboard)




@dp.callback_query(F.data.startswith("next_week:"))
async def button_next_week_pressed(callback: CallbackQuery):
    user_id = callback.message.chat.id
    day_text = callback.data.split(":")[1]
    dt = datetime.strptime(day_text, "%d.%m.%Y")
    next_week = dt + timedelta(days=7)
    day = next_week.strftime("%d.%m.%Y")
    answer_text = "Расписание на неделю\n\n"
    
    for d in range(7):
        tomorrow = next_week + timedelta(days=d)
        date_text = tomorrow.strftime("%d.%m.%Y")

        answer_text += get_lessons_for_day(date_text, db.get_group(user_id))
        answer_text += "\n"
    
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Пред. неделя", callback_data=f"prev_week:{day}"),
             InlineKeyboardButton(text="След. неделя", callback_data=f"next_week:{day}")]
        ]
    )
    await callback.answer()
    await callback.message.edit_text(answer_text, parse_mode=ParseMode.HTML, reply_markup=keyboard)


@dp.callback_query(F.data.startswith("prev_week:"))
async def button_prev_week_pressed(callback: CallbackQuery):
    user_id = callback.message.chat.id
    day_text = callback.data.split(":")[1]
    dt = datetime.strptime(day_text, "%d.%m.%Y")
    prev_week = dt - timedelta(days=7)
    day = prev_week.strftime("%d.%m.%Y")
    answer_text = "Расписание на неделю\n\n"
    
    for d in range(7):
        tomorrow = prev_week + timedelta(days=d)
        date_text = tomorrow.strftime("%d.%m.%Y")

        answer_text += get_lessons_for_day(date_text, db.get_group(user_id))
        answer_text += "\n"
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Пред. неделя", callback_data=f"prev_week:{day}"),
             InlineKeyboardButton(text="След. неделя", callback_data=f"next_week:{day}")]
        ]
    )
    await callback.answer()
    await callback.message.edit_text(answer_text, parse_mode=ParseMode.HTML, reply_markup=keyboard)

tools = [{
    "type": "function",
    "function": {
        "name": "get_schedule_for_today",
        "description": "Получить расписание на сегодня",
        "parameters": {}
    }
}]

@dp.message(Command("ai"))
async def ai_command(message: Message, command: CommandObject):
    user_input = command.args

    if not user_input:
        await message.answer("Укажите запрос, например: /ai Какой сегодня день?")
        return

    answer = await message.answer("Обрабатываю запрос... Это может занять некоторое время.")
    response = llm.generate_text_or_tool_call(get_primitive_message_history(user_input), tools=tools)
    if response is None:
        await answer.edit_text("Что-то пошло не так. Попробуйте позже.")
        return

    if response[0] == "text":
        await answer.edit_text(response[1])
    elif response[0] == "tool_calls":
        for call in response[1]:
            if call['function']['name'] == "get_schedule_for_today":
                if not (db.has_group(message.chat.id)):
                    await answer.edit_text("Группа не указана! /set_group")
                    return

                tz = ZoneInfo("Asia/Omsk")
                now = datetime.now(tz)
                date_text = now.strftime("%d.%m.%Y")

                answer_text = get_lessons_for_day(date_text, db.get_group(message.chat.id))
                await answer.edit_text(answer_text, parse_mode=ParseMode.HTML)
            else:
                await answer.edit_text(f"Вызвана неизвестная функция: {call['function']['name']}")
        

async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())