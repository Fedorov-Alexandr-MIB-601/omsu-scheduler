from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

days = ("Понедельник", "Вторник", "Среда", "Четверг",
        "Пятница", "Суббота", "Воскресенье")

def get_now_dt() -> datetime:
    """Возвращает текущую дату и время в часовом поясе Asia/Omsk"""
    tz = ZoneInfo("Asia/Omsk")
    now = datetime.now(tz)
    return now

def get_now_text() -> str:
    """Возвращает текущую дату в формате dd.mm.yyyy"""
    now = get_now_dt()
    return now.strftime("%d.%m.%Y")

def get_montag_dt() -> datetime:
    """Возвращает дату понедельника текущей недели в часовом поясе Asia/Omsk"""
    tz = ZoneInfo("Asia/Omsk")
    now = datetime.now(tz)
    montag = now - timedelta(days=now.weekday())
    return montag

def get_montag_text() -> str:
    """Возвращает дату понедельника текущей недели в формате dd.mm.yyyy"""
    montag = get_montag_dt()
    return montag.strftime("%d.%m.%Y")

def get_dt_from_text(date_text: str) -> datetime:
    """Преобразует дату в формате dd.mm.yyyy в объект datetime"""
    dt = datetime.strptime(date_text, "%d.%m.%Y")
    return dt

def get_text_from_dt(dt: datetime) -> str:
    """Преобразует объект datetime в дату в формате dd.mm.yyyy"""
    return dt.strftime("%d.%m.%Y")

def get_tomorrow_dt() -> datetime:
    """Возвращает дату завтрашнего дня в часовом поясе Asia/Omsk"""
    tz = ZoneInfo("Asia/Omsk")
    now = datetime.now(tz)
    tomorrow = now + timedelta(days=1)
    return tomorrow

def get_tomorrow_text() -> str:
    """Возвращает дату завтрашнего дня в формате dd.mm.yyyy"""
    tomorrow = get_tomorrow_dt()
    return tomorrow.strftime("%d.%m.%Y")

def get_dt_from_parts(day: int, month: int, year: int) -> datetime:
    """Преобразует день, месяц и год в объект datetime"""
    dt = datetime(year, month, day)
    return dt

def get_text_from_parts(day: int, month: int, year: int) -> str:
    """Преобразует день, месяц и год в дату в формате dd.mm.yyyy"""
    dt = get_dt_from_parts(day, month, year)
    return dt.strftime("%d.%m.%Y")