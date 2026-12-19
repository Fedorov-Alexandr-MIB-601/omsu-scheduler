import os
import asyncio
from datetime import date


from dotenv import load_dotenv
load_dotenv()


from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode


import OmsuAPI

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN",
                               default=DefaultBotProperties(parse_mode=ParseMode.HTML))
if TELEGRAM_BOT_TOKEN is None:
    raise ValueError("TELEGRAM_BOT_TOKEN is not set in the environment variables.")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher()


@dp.message(CommandStart())
async def start(message: Message):
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Нажми меня", callback_data="press")]
        ]
    )
    await message.answer("Привет! Я бот.", reply_markup=keyboard)


@dp.message(Command("today"))
async def today_command(message: Message):
    today = date.today().strftime("%d.%m.%Y")

    answer_text = f"🗓️ Расписание на <b>{str(today)}</b>:\n\n"
    schedule = OmsuAPI.fetch_schedule_for_group(18742)
    
    for day in schedule['data']:
        if day['day'] == str(today):
            lessons_count = len(day['lessons'])
            if lessons_count == 0:
                answer_text = f"На <b>{today}</b> пар нет! 🎉🎉🎉"
                break
            for lesson_number in range(1, lessons_count + 1):
                found = False
                for lesson in day['lessons']:
                    if lesson['time'] == lesson_number:
                        found = True
                        answer_text += f"<b>{lesson['time']} пара</b>\n"
                        answer_text += f"📚 {lesson['lesson']}\n"
                        answer_text += f"👥 {lesson['teacher']}\n"
                        if 'subgroupName' in lesson:
                            answer_text += f"🏷️ <i>{lesson['subgroupName']}</i>\n"
                        else:
                            answer_text += f"🏷️ <i>{lesson['group']}</i>\n"
                        
                        answer_text += f"📍 Аудитория {lesson['auditCorps']}\n\n"
                        break

                if not found:
                    answer_text += f"<b>{lesson['time']} пара</b> - Пары нет 🎉\n\n"

                
    await message.answer(answer_text, parse_mode=ParseMode.HTML)



@dp.callback_query(F.data == "press")
async def button_pressed(callback: CallbackQuery):
    await callback.answer()  # закрывает индикатор ожидания на кнопке
    await callback.message.answer("Кнопка нажата!")


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())