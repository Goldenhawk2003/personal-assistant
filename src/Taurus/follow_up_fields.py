"""Small, explicit field parsers for Taurus's dry-run conversations."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import re

# Order is the order Taurus asks questions. Optional fields stay optional.
QUESTIONS = {
    "preheat_oven": {"temperature_f": "What temperature in Fahrenheit?"},
    "send_email": {
        "recipient_email": "Who should I send it to? Give me their email address.",
        "subject": "What should the subject be?",
        "body": "What should the email say?",
    },
    "create_calendar_event": {
        "calendar_name": "Which calendar should I use?",
        "title": "What should I call the event?",
        "start": "When does it start? Try 'tomorrow at 2 pm'.",
        "end": "When does it end? A time alone uses the start date.",
    },
    "open_app": {"app_name": "Which app should I open?"},
    "search_emails": {"query": "What should I search your emails for?"},
    "get_position": {"ticker": "Which ticker do you want to look up?"},
}

# A whole utterance must match. Never infer heating from a number embedded
# in a question or from an unverified model prediction.
_TEMP = r"(?P<temp>[0-9]{3})\s*(?:°|degrees?)?\s*(?:f|fahrenheit)?"
HEAT_REQUEST = re.compile(
    r"(?:(?:can|could|would) you )?(?:please )?"
    r"(?:(?:preheat|heat up|warm up) (?:the |my )?oven|get (?:the |my )?oven ready)"
    r"(?: for me)?(?: (?:to |at )?" + _TEMP + r")?(?:,? please)?[.!?]?"
)
HEAT_REPLY = re.compile(
    r"(?:actually,?\s+)?(?:(?:make it|set it to|change it to)\s+)?"
    + _TEMP + r"(?:,? please)?[.!]?"
)
STOP_REQUEST = re.compile(
    r"(?:(?:can|could|would) you )?(?:please )?"
    r"(?:stop (?:heating )?(?:the |my )?oven|turn (?:the |my )?oven off|"
    r"turn off (?:the |my )?oven)(?:,? please)?[.!?]?"
)
ADDRESS = re.compile(r"[^\s@,;<>]+@[^\s@,;<>]+\.[^\s@,;<>]+")
_LABELS = {
    "recipient": "recipient_email", "to": "recipient_email",
    "calendar": "calendar_name", "message": "body",
    "app": "app_name", "temperature": "temperature_f",
}
_EDIT = re.compile(
    r"(?:actually,?\s+)?(?:(?:change|set) (?:the )?)?"
    r"([a-z_]+)(?:\s*:\s*|\s+(?:to|is)\s+)(.+)",
    re.IGNORECASE | re.DOTALL,
)


def named_edit(text: str, name: str) -> tuple[str, str] | None:
    """An explicit field label wins over interpreting its value as a command."""
    match = _EDIT.fullmatch(text)
    if match:
        key = match[1].casefold()
        field = _LABELS.get(key, key)
        if field in QUESTIONS.get(name, {}):
            return field, match[2].strip()
    return None


def missing_field(name: str, data: dict) -> str | None:
    for field in QUESTIONS.get(name, {}):
        value = data.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            return field
    return None


_DAY = r"(?:today|tomorrow|[0-9]{4}-[0-9]{2}-[0-9]{2})"


def _as_date(day: str, today: date) -> date:
    if day in ("today", "tomorrow"):
        return today + timedelta(days=int(day == "tomorrow"))
    return date.fromisoformat(day)


def event_day(words: str, today: date, *, initial: bool = False) -> date | None:
    """Capture a date without making up a start time. Input is normalized."""
    if initial:
        # Skip ambiguous alternatives and relative phrases we don't support.
        if len(re.findall(rf"\b{_DAY}\b", words)) != 1:
            return None
        if re.search(r"\b(?:after|before|except|not|until) (?:today|tomorrow)\b", words):
            return None
        match = re.search(rf"\b({_DAY})[.!?]?$", words)
    else:
        match = re.fullmatch(rf"(?:(?:on|for) )?({_DAY})[.!]?", words)
    return _as_date(match[1], today) if match else None


def local_datetime(text: str, today: date, default_day: date | None = None) -> datetime:
    """Only use a time-only reply when the user already provided a day."""
    value = " ".join(text.lower().split())
    match = re.fullmatch(
        r"(?:(today|tomorrow|[0-9]{4}-[0-9]{2}-[0-9]{2})(?: at | |t))?"
        r"([0-9]{1,2})(?::([0-9]{2})(?::00)?)?\s*(am|pm)?",
        value,
    )
    if not match:
        raise ValueError("Use a local date and time, e.g. tomorrow at 2 pm.")
    day, hour, minute, suffix = match.groups()
    when = _as_date(day, today) if day else default_day
    if when is None:
        raise ValueError("Include the start date, e.g. tomorrow at 2 pm.")
    h = int(hour)
    if suffix:
        if not 1 <= h <= 12:
            raise ValueError("Use an hour between 1 and 12 with am/pm.")
        h = h % 12 + (12 if suffix == "pm" else 0)
    elif minute is None:
        raise ValueError("Specify am/pm or use a 24-hour time like 14:00.")
    return datetime(when.year, when.month, when.day, h, int(minute or 0))


def parse_field(
    field: str, text: str, data: dict, today: date, *, event_date: date | None = None
):
    value = text.strip()
    if not value:
        raise ValueError("Please provide a value.")
    if field == "temperature_f":
        match = HEAT_REPLY.fullmatch(" ".join(value.casefold().split()))
        if not match or not 170 <= int(match["temp"]) <= 550:
            raise ValueError("Use a temperature from 170 to 550°F.")
        return int(match["temp"])
    if field == "calendar_name" and value.casefold() in {"my personal", "my personal calendar"}:
        return "Personal"
    if field == "recipient_email":
        value = re.sub(r"^(?:send it to|to)\s+", "", value, flags=re.IGNORECASE)
        if not ADDRESS.fullmatch(value) or value.endswith("."):
            raise ValueError("Please give one email address.")
        # The project's EmailStr applies its complete validation before confirmation.
    if field in ("start", "end"):
        start = data.get("start") if field == "end" else None
        default_day = start.date() if start is not None else event_date
        if default_day is not None:
            value = re.sub(r"^at +", "", value, flags=re.IGNORECASE)
        result = local_datetime(value, today, default_day)
        if start is not None and result <= start:
            raise ValueError("The end must be after the start.")
        return result
    if field == "ticker":
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9.\-]{0,14}", value):
            raise ValueError("Please enter one ticker.")
        return value.upper()
    return value


# Explicit ranges can fill two fields at once. Do not guess the missing am/pm
# in "from 2 to 3 pm". Ask for the time instead.
_CLOCK = r"(?:[0-9]{1,2}(?::[0-9]{2})?\s*(?:am|pm)|[0-9]{1,2}:[0-9]{2})"
_RANGE = re.compile(
    rf"\b({_DAY}) (?:from|at) ({_CLOCK}) (?:to|until) ({_CLOCK})[.!]?"
)
_TIME_ONLY_RANGE = re.compile(
    rf"(?:(?:from|at) )?({_CLOCK}) (?:to|until) ({_CLOCK})[.!]?"
)


def event_range(
    words: str, today: date, *, initial: bool = False, event_date: date | None = None
) -> dict:
    """An explicit date on the current turn overrides the stored day."""
    match = _RANGE.search(words) if initial else _RANGE.fullmatch(words)
    if match and match.end() == len(words):
        event_date = _as_date(match[1], today)
        first, last = match[2], match[3]
    else:
        if initial or event_date is None:
            return {}
        match = _TIME_ONLY_RANGE.fullmatch(words)
        if not match:
            return {}
        first, last = match.groups()
    try:
        start = local_datetime(first, today, event_date)
        end = local_datetime(last, today, event_date)
    except ValueError:
        return {}
    return {"start": start, "end": end if end > start else None}
