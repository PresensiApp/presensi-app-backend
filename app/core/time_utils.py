from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.core.config import settings


_timezone = ZoneInfo(settings.TIMEZONE)


def now_wib() -> datetime:
    return datetime.now(_timezone)


def today_wib() -> date:
    return now_wib().date()
