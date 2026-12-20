from email.mime import message
import json
import os
import asyncio
from datetime import datetime, timedelta
from subprocess import call
from zoneinfo import ZoneInfo


from dotenv import load_dotenv
load_dotenv()


from aiogram import Bot, Dispatcher, Router, F
from aiogram.filters import Command, CommandStart, CommandObject, StateFilter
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

import TimeUtils

import OmsuAPI
from OmsuAPI import OmsuGroupCache
from Database import *

import PolzaRequests
from PolzaRequests import GenerativeModel, Models, get_assistant_message, get_primitive_message_history, get_simple_message_history, get_system_message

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
    await message.answer("Привет! Используй /set_group для указания группы или просто напиши в чат, пусть тебе всё иишник объяснит.\nПо умолчанию он будет комментировать всё расписание, но это можно выключить с помощью /disable_ai_comment или включить назад /enable_ai_comment\nДля дополнительной информации /help")

@dp.message(Command("help"))
async def start(message: Message):
    await message.answer("""
/set_group - Указать группу
/reset_group - Сбросить группу
/today - Расписание на сегодня
/tomorrow - Расписание на завтра
/week - Расписание на текущую неделю
/enable_ai_comment - Включить комментарии ИИ
/disable_ai_comment - Выключить комментарии ИИ
/ai [ТЕКСТ] (или любой текст без команды) - Запрос к ИИ (умеет вызывать все команды)
""")

@dp.message(Command("set_group"))
async def set_group_command(message: Message, state : FSMContext):
    await state.set_state(OmsuGroupForm.waiting_for_group)
    await message.answer("Введите код группы в формате ''МИБ-601-О-02'' (без кавычек)")

@dp.message(Command("reset_group"))
async def set_group_command(message: Message):
    db.reset_group(message.chat.id)
    await message.answer("Группа успешно сброшена")


@dp.message(Command("enable_ai_comment"))
async def set_group_command(message: Message):
    db.set_auto_comment(message.chat.id, True)
    await message.answer("ИИ будет комментировать каждую команду")

@dp.message(Command("disable_ai_comment"))
async def set_group_command(message: Message):
    db.set_auto_comment(message.chat.id, False)
    await message.answer("ИИ будет только вызывать команду")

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
        answer = "Такой группы нет."


        if len(group_code.split('-')) >= 2:
            segment0 = group_code.split('-')[0]
            segment1 = group_code.split('-')[1]
            similiar = omsu_group_cache.get_similiar_groups2(segment0, segment1)

            if len(similiar) > 0:
                answer += "Группы с похожим названием:\n"

            i = 0
            for group in similiar:
                if i == 25:
                    answer += f"(Совпадений слишком много, выведены первые 25)"
                    break
                answer += f"{group}\n"
                i += 1


        elif len(group_code.split('-')) >= 1:
            segment0 = group_code.split('-')[0]
            similiar = omsu_group_cache.get_similiar_groups(segment0)
            if len(similiar) > 0:
                answer += "Группы с похожим названием:\n"

            i = 0
            for group in similiar:
                if i == 25:
                    answer += f"(Совпадений слишком много, выведены первые 25)"
                    break
                answer += f"{group}\n"
                i += 1
        await message.answer(answer)
        return
    

    db.set_group(message.chat.id, group_code, omsu_group_cache.get_group_id(group_code))
    await state.clear()
    await message.answer(f"Запомнил: {group_code}")

@router.message(OmsuGroupForm.waiting_for_group)
async def reject_input(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Такой группы нет")



def get_lessons_for_day(date: str, group_id) -> str:
    """DD.MM.YYYY"""
    dt = TimeUtils.get_dt_from_text(date)

    answer_text = f"🗓️ Расписание на <b>{date}</b> ({TimeUtils.days[dt.weekday()]}):\n\n"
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
                answer_text = f"На <b>{date}</b> ({TimeUtils.days[dt.weekday()]}) пар нет! 🎉🎉🎉"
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
        answer_text = f"На <b>{date}</b> ({TimeUtils.days[dt.weekday()]}) пар нет! 🎉🎉🎉\n"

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
    if answer_text is None:
        await message.answer("Что-то пошло не так. Попробуйте позже.")
        return
    await message.answer(answer_text, parse_mode=ParseMode.HTML, reply_markup=keyboard)

@dp.message(Command("today"))
async def today_command(message: Message):
    if not (db.has_group(message.chat.id)):
        await message.answer("Группа не указана! /set_group")
        return

    date_text = TimeUtils.get_now_text()

    await day_command(message, date_text)

@dp.message(Command("tomorrow"))
async def tomorrow_command(message: Message):
    if not (db.has_group(message.chat.id)):
        await message.answer("Группа не указана! /set_group")
        return

    date_text = TimeUtils.get_tomorrow_text()

    await day_command(message, date_text)

def get_lessons_for_week(date_text : str, group_id) -> str:
    now = TimeUtils.get_dt_from_text(date_text)
    montag = now - timedelta(days=now.weekday())
    answer_text = "Расписание на неделю\n\n"
    for d in range(7):
        tomorrow = montag + timedelta(days=d)
        date_text2 = TimeUtils.get_text_from_dt(tomorrow)

        answer_text += get_lessons_for_day(date_text2, group_id)
        answer_text += "\n"
    return answer_text
    

@dp.message(Command("week"))
async def week_command(message: Message):
    if not (db.has_group(message.chat.id)):
        await message.answer("Группа не указана! /set_group")
        return


    answer_text = get_lessons_for_week(TimeUtils.get_now_text(), db.get_group(message.chat.id))
    if answer_text is None:
        await message.answer("Что-то пошло не так. Попробуйте позже.")
        return

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Пред. неделя", callback_data=f"prev_week:{TimeUtils.get_now_text()}"),
            InlineKeyboardButton(text="След. неделя", callback_data=f"next_week:{TimeUtils.get_now_text()}")] 
        ]
    )
    await message.answer(answer_text, parse_mode=ParseMode.HTML, reply_markup=keyboard)



@dp.callback_query(F.data.startswith("next_day:"))
async def button_next_day_pressed(callback: CallbackQuery):
    user_id = callback.message.chat.id
    day_text = callback.data.split(":")[1]
    dt = TimeUtils.get_dt_from_text(day_text)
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
    dt = TimeUtils.get_dt_from_text(day_text)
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
    dt = TimeUtils.get_dt_from_text(day_text)
    next_week = dt + timedelta(days=7)
    day = next_week.strftime("%d.%m.%Y")
    answer_text = get_lessons_for_week(day, db.get_group(user_id))
    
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
    dt = TimeUtils.get_dt_from_text(day_text)
    prev_week = dt - timedelta(days=7)
    day = prev_week.strftime("%d.%m.%Y")
    answer_text = get_lessons_for_week(day, db.get_group(user_id))
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Пред. неделя", callback_data=f"prev_week:{day}"),
             InlineKeyboardButton(text="След. неделя", callback_data=f"next_week:{day}")]
        ]
    )
    await callback.answer()
    await callback.message.edit_text(answer_text, parse_mode=ParseMode.HTML, reply_markup=keyboard)

tools = [
    {
        "type": "function",
        "function": {
            "name": "ask_for_comment",
            "description": "Использовать, чтобы показать комментарий к вызовам других функций. Обязательна к вызову, если нужен комментарий",
            "parameters": {}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_schedule_for_current_week_offset",
            "description": "Получить расписание на неделю с указанным смещением (например, -1 для прошлой недели, 1 для следующей)",
            "parameters": {
                "type": "object",
                "properties": {
                "offset": {"type": "integer", "description": "Смещение в днях относительно сегодняшнего дня (например, -1 для вчера, 1 для завтра)"}
                },
                "required": ["offset"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_schedule_for_specific_week",
            "description": "Получить расписание на конкретную неделю (Указать можно любой день, но выведется начиная с предыдущего понедельника)",
            "parameters": {
                "type": "object",
                "properties": {
                "day": {"type": "integer", "description": "День от 1 до 31"},
                "month": {"type": "integer", "description": "Месяц от 1 до 12"},
                "year": {"type": "integer", "description": "Год, например, 2026"}
                },
                "required": ["day", "month", "year"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_schedule_for_today_offset",
            "description": "Получить расписание на день с указанным смещением (например, -1 для вчера, 1 для завтра)",
            "parameters": {
                "type": "object",
                "properties": {
                "offset": {"type": "integer", "description": "Смещение в днях относительно сегодняшнего дня (например, -1 для вчера, 1 для завтра)"}
                },
                "required": ["offset"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_schedule_for_specific_day",
            "description": "Получить расписание на конкретный день",
            "parameters": {
                "type": "object",
                "properties": {
                "day": {"type": "integer", "description": "День от 1 до 31"},
                "month": {"type": "integer", "description": "Месяц от 1 до 12"},
                "year": {"type": "integer", "description": "Год, например, 2026"}
                },
                "required": ["day", "month", "year"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "try_set_group",
            "description": "Установить группу для пользователя",
            "parameters": {
                "type": "object",
                "properties": {
                    "group_name": {"type": "string", "description": "Название группы"}
                },
                "required": ["group_name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "reset_group",
            "description": "Сбросить группу для пользователя",
            "parameters": {}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "enable_ai_auto_comment",
            "description": "Включить автоматический ИИ комментарий для каждого вызова функции",
            "parameters": {}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "disable_ai_auto_comment",
            "description": "Выключить автоматический ИИ комментарий для каждого вызова функции",
            "parameters": {}
        }
    }

]

with open("system_prompt.txt", "r", encoding="utf-8") as f:
    system_promt = f.read()


async def generate_and_process_ai_response(tg_message : Message, messages : list[dict[str, str]], recursion_depth = 0,  can_call_tools = True):
    if recursion_depth > 3:
        await tg_message.answer("Превышен лимит рекурсивных вызовов")
        return
    placeholder = await tg_message.answer("Обрабатываю запрос... Это может занять некоторое время.")

    response = None
    if can_call_tools:
        response = llm.generate_text_or_tool_call(messages, tools)
    else:
        response = ("text", llm.generate_text(messages))

    message_history = messages.copy()

    if response is None:
        await placeholder.edit_text("Что-то пошло не так. Попробуйте позже.")
        return

    await placeholder.delete()
    if response[0] == "text":
        message_history.append(get_assistant_message(response[1]))
        await tg_message.answer(response[1])
    elif response[0] == "tool_calls":
        model_wants_to_continue_conversation = False
        error_occured_during_call = False
        for call in response[1]:
            args_text = call['function']['arguments'] #"{\"city\":\"Токио\"}"
            args = json.loads(args_text) if args_text else {}

            answer_text = ""
            keyboard = None
            if call['function']['name'] == "ask_for_comment":
                model_wants_to_continue_conversation = True
                
                answer_text = "Была вызвана функция ask_for_comment. Следующим сообщением желательно не вызывать функции, а вернуть простой ответ. Не повторяй то, что уже вернул system, это уже видит пользователь"
                message_history.append(get_system_message(answer_text))
                continue
            elif call['function']['name'] == "get_schedule_for_today":
                if not (db.has_group(tg_message.chat.id)):
                    answer_text = "Группа не указана! /set_group"
                    message_history.append(get_system_message(answer_text))
                    error_occured_during_call = True
                    continue
                
                date_text = TimeUtils.get_now_text()
                answer_text = get_lessons_for_day(date_text, db.get_group(tg_message.chat.id))
                
            elif call['function']['name'] == "get_schedule_for_tomorrow":
                if not (db.has_group(tg_message.chat.id)):
                    answer_text = "Группа не указана! /set_group"
                    message_history.append(get_system_message(answer_text))
                    error_occured_during_call = True
                    continue

                date_text = TimeUtils.get_tomorrow_text()
                answer_text = get_lessons_for_day(date_text, db.get_group(tg_message.chat.id))

            elif call['function']['name'] == "get_schedule_for_current_week_offset":
                if not (db.has_group(tg_message.chat.id)):
                    answer_text = "Группа не указана! /set_group"
                    message_history.append(get_system_message(answer_text))
                    error_occured_during_call = True
                    continue

                offset = args.get('offset', 0)
                date = TimeUtils.get_now_dt()
                week = date + timedelta(days=7 * offset)
                date_text = TimeUtils.get_text_from_dt(week)
                answer_text = get_lessons_for_week(date_text, db.get_group(tg_message.chat.id))
                keyboard = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [InlineKeyboardButton(text="Пред. неделя", callback_data=f"prev_week:{date_text}"),
                        InlineKeyboardButton(text="След. неделя", callback_data=f"next_week:{date_text}")] 
                    ]
                )
            elif call['function']['name'] == "get_schedule_for_specific_week":
                if not (db.has_group(tg_message.chat.id)):
                    answer_text = "Группа не указана! /set_group"
                    message_history.append(get_system_message(answer_text))
                    error_occured_during_call = True
                    continue

                day = args.get('day')
                month = args.get('month')
                year = args.get('year')

                if not all([day, month, year]):
                    answer_text = "Указаны не все данные (день, месяц, год)"
                    message_history.append(get_system_message(answer_text))
                    error_occured_during_call = True
                    continue

                date_text = TimeUtils.get_text_from_parts(day, month, year)
                answer_text = get_lessons_for_week(date_text, db.get_group(tg_message.chat.id))
                keyboard = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [InlineKeyboardButton(text="Пред. неделя", callback_data=f"prev_week:{date_text}"),
                        InlineKeyboardButton(text="След. неделя", callback_data=f"next_week:{date_text}")] 
                    ]
                )
            elif call['function']['name'] == "get_schedule_for_today_offset":
                if not (db.has_group(tg_message.chat.id)):
                    answer_text = "Группа не указана! /set_group"
                    message_history.append(get_system_message(answer_text))
                    error_occured_during_call = True
                    continue

                offset = args.get('offset', 0)
                now = TimeUtils.get_now_dt()
                target_date = now + timedelta(days=offset)
                date_text = TimeUtils.get_text_from_dt(target_date)
                answer_text = get_lessons_for_day(date_text, db.get_group(tg_message.chat.id))
                keyboard = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [InlineKeyboardButton(text="Пред. день", callback_data=f"prev_day:{date_text}"),
                        InlineKeyboardButton(text="След. день", callback_data=f"next_day:{date_text}")]
                    ]
                )

            elif call['function']['name'] == "get_schedule_for_specific_day":
                if not (db.has_group(tg_message.chat.id)):
                    answer_text = "Группа не указана! /set_group"
                    message_history.append(get_system_message(answer_text))
                    error_occured_during_call = True
                    continue

                day = args.get('day')
                month = args.get('month')
                year = args.get('year')

                if not all([day, month, year]):
                    answer_text = "Указаны не все данные (день, месяц, год)"
                    message_history.append(get_system_message(answer_text))
                    error_occured_during_call = True
                    continue

                date_text = TimeUtils.get_text_from_parts(day, month, year)
                answer_text = get_lessons_for_day(date_text, db.get_group(tg_message.chat.id))
                keyboard = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [InlineKeyboardButton(text="Пред. день", callback_data=f"prev_day:{date_text}"),
                        InlineKeyboardButton(text="След. день", callback_data=f"next_day:{date_text}")]
                    ]
                )
            elif call['function']['name'] == "try_set_group":
                group_name = args.get('group_name')
                if not group_name:
                    answer_text = "Имя группы оказалось пустым"
                    message_history.append(get_system_message(answer_text))
                    error_occured_during_call = True
                    continue


                if not omsu_group_cache.is_group_exist(group_name):
                    answer_text = f"ГРУППЫ С НАЗВАНИЕМ {group_name} НЕ СУЩЕСТВУЕТ. НЕ ПЫТАЙТЕСЬ АКТИВИРОВАТЬ ЕЁ СНОВА"
                    if len(group_name.split('-')) >= 2:
                        segment0 = group_name.split('-')[0]
                        segment1 = group_name.split('-')[1]
                        similiar = omsu_group_cache.get_similiar_groups2(segment0, segment1)
                
                        if len(similiar) > 0:
                            answer_text += " Группы с похожим названием (Попробуйте использовать их):\n"
                        
                        i = 0
                        for group in similiar:
                            if i == 25:
                                answer_text += f"(Совпадений слишком много, выведены первые 25)"
                                break
                            answer_text += f"{group}\n"
                            i += 1

                    elif len(group_name.split('-')) >= 1:
                        segment0 = group_name.split('-')[0]
                        similiar = omsu_group_cache.get_similiar_groups(segment0)
                        if len(similiar) > 0:
                            answer_text += " Группы с похожим названием:  (Попробуйте использовать их)\n"
                        
                        i = 0
                        for group in similiar:
                            if i == 25:
                                answer_text += f"(Совпадений слишком много, выведены первые 25)"
                                break
                            answer_text += f"{group}\n"
                            i += 1
                        
                    message_history.append(get_system_message(answer_text))
                    error_occured_during_call = True
                    continue

                db.set_group(tg_message.chat.id, group_name, omsu_group_cache.get_group_id(group_name))
                message_history.append(get_system_message(f"ГРУППА {group_name} УСПЕШНО АКТИВИРОВАНА"))
                answer_text = f"Запомнил: {group_name}"
            elif call['function']['name'] == "reset_group":
                db.reset_group(tg_message.chat.id)
                answer_text = f"Группа успешно сброшена"
            elif call['function']['name'] == "enable_ai_auto_comment":
                db.set_auto_comment(tg_message.chat.id, True)
                answer_text = f"ИИ будет комментировать каждую команду"
            elif call['function']['name'] == "disable_ai_auto_comment":
                db.set_auto_comment(tg_message.chat.id, False)
                answer_text = f"ИИ будет только вызывать команду"
            
            else:
               answer_text = f"Вызвана неизвестная функция: {call['function']['name']}"
               message_history.append(get_system_message(answer_text))
               error_occured_during_call = True

            if answer_text != "":
                if keyboard != None:
                    await tg_message.answer(answer_text, parse_mode=ParseMode.HTML, reply_markup=keyboard)
                else:
                    await tg_message.answer(answer_text, parse_mode=ParseMode.HTML)
                message_history.append(get_system_message(answer_text))

        
        if error_occured_during_call:
            message_history.append(get_system_message("ПРОИЗОШЛА ОШИБКА ПРИ ВЫЗОВЕ ФУНКИИ."))
            await generate_and_process_ai_response(tg_message, message_history, recursion_depth + 1, can_call_tools=True)
        elif model_wants_to_continue_conversation:
            await generate_and_process_ai_response(tg_message, message_history, recursion_depth + 1, can_call_tools=False)
        elif (db.get_auto_comment(tg_message.chat.id) == True):
            answer_text = "Прокомментируй ситуацию. Не повторяй то, что уже вернул system, это уже видит пользователь"
            message_history.append(get_system_message(answer_text))
            placeholder = await tg_message.answer("Модель генерирует комментарий...")
            
            response = llm.generate_text(message_history)
        
            if response is None:
                await placeholder.edit_text("Что-то пошло не так.")
                return
            await placeholder.delete()
            await tg_message.answer(response, parse_mode=ParseMode.HTML)

    

async def ask_ai(message: Message, user_input : str):
    messages = get_simple_message_history(system_promt, user_input)
    messages.append(get_system_message(f"Информация о пользователе: \nИМЯ: {message.from_user.first_name} {message.from_user.last_name if message.from_user.last_name else ''}\nUSERNAME: @{message.from_user.username if message.from_user.username else 'не указан'}\nID: {message.from_user.id}"))
    messages.append(get_system_message("Информация о группе пользователя: " + (db.get_group_name(message.chat.id) if db.has_group(message.chat.id) else "Группа не указана")))
    messages.append(get_system_message("Текущая дата в формате dd.mm.yyyy: " + TimeUtils.get_now_text() + " (" + TimeUtils.days[TimeUtils.get_now_dt().weekday()] + ")"))
    await generate_and_process_ai_response(message, messages)

@dp.message(Command("ai"))
async def ai_command(message: Message, command: CommandObject):
    user_input = command.args

    if not user_input:
        await message.answer("Укажите запрос, например: /ai Какой сегодня день?")
        return
    await ask_ai(message, user_input)
    


@dp.message(StateFilter(None), F.text & ~F.text.startswith("/"))
async def handle_plain_text(message: Message, state: FSMContext):
    await ask_ai(message, message.text)


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())