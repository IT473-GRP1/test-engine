"""Delivery windows: one hour long, Monday-Saturday, 09:00-19:00 local time (America/New_York),
starting at least 2 hours from now and at most 14 days out."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.config import get_settings
from app.errors import bad_request

SUNDAY = 6


def local_tz() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


def local_now(now: datetime | None = None) -> datetime:
    return (now or datetime.now(UTC)).astimezone(local_tz())


def local_today(now: datetime | None = None) -> date:
    return local_now(now).date()


def window_end(start: time) -> time:
    return time(start.hour + 1, start.minute)


def format_time(t: time) -> str:
    hour = t.hour % 12 or 12
    return f"{hour}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"


def window_label(start: time, end: time) -> str:
    return f"{format_time(start)} - {format_time(end)}"


def _earliest_start(now: datetime | None) -> datetime:
    return local_now(now) + timedelta(hours=get_settings().delivery_lead_hours)


def available_windows(now: datetime | None = None) -> list[tuple[date, list[time]]]:
    """Every bookable (date, [window starts]) from today through the last allowed day."""
    s = get_settings()
    tz = local_tz()
    today = local_today(now)
    earliest = _earliest_start(now)
    days = []
    for offset in range(s.delivery_days_ahead + 1):
        day = today + timedelta(days=offset)
        if day.weekday() == SUNDAY:
            continue
        starts = [
            time(hour)
            for hour in range(s.delivery_day_start_hour, s.delivery_day_end_hour)
            if datetime.combine(day, time(hour), tzinfo=tz) >= earliest
        ]
        if starts:
            days.append((day, starts))
    return days


def validate_window(day: date, start: time, now: datetime | None = None) -> tuple[time, time]:
    """Return (start, end) for a requested window, or raise a 400 saying what's wrong."""
    s = get_settings()
    first, last = s.delivery_day_start_hour, s.delivery_day_end_hour
    if day.weekday() == SUNDAY:
        raise bad_request("We deliver Monday through Saturday. Please choose another day.")
    if start.minute or start.second or not first <= start.hour < last:
        raise bad_request(
            f"Delivery windows start on the hour between {format_time(time(first))}"
            f" and {format_time(time(last - 1))}."
        )
    today = local_today(now)
    if day > today + timedelta(days=s.delivery_days_ahead):
        raise bad_request(f"Please choose a delivery date within the next {s.delivery_days_ahead} days.")
    if datetime.combine(day, start, tzinfo=local_tz()) < _earliest_start(now):
        raise bad_request(
            f"That delivery window is too soon. Please choose one that starts at least "
            f"{s.delivery_lead_hours} hours from now."
        )
    return start, window_end(start)
