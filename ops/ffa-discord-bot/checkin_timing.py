"""Public check-in schedule. Unix times are seconds, not milliseconds."""
from datetime import datetime
from zoneinfo import ZoneInfo

CHECKIN_LEAD_SECONDS = 60 * 60
CHECKIN_OPEN_HOUR = 9
EVENT_TIMEZONE = ZoneInfo("Europe/Belgrade")


def planned_checkin(starts):
    if type(starts) is not int:
        return None
    try:
        event_time = datetime.fromtimestamp(starts, EVENT_TIMEZONE)
    except (OverflowError, ValueError, OSError):
        return None
    opens = int(event_time.replace(hour=CHECKIN_OPEN_HOUR, minute=0, second=0, microsecond=0).timestamp())
    until = starts - CHECKIN_LEAD_SECONDS
    return (opens, until) if opens < until else None


def morning_checkin_window(starts, now):
    window = planned_checkin(starts)
    return window is not None and window[0] <= now < window[1]


def stage_checkin_times(state, *, scheduled=True):
    """Return the planned window before launch; actual timestamps after launch."""
    phase = state.get("phase")
    if phase == "registration" and scheduled:
        return planned_checkin(state.get("event_starts"))
    if phase == "checkin":
        until = state.get("checkin_until")
        if type(until) is int:
            opens = state.get("checkin_opens")
            return (opens if type(opens) is int and opens < until else None, until)
    return None
