"""Guarded calendar reads for the Taurus preview console."""
from datetime import date, datetime, time, timedelta, timezone
import os
import re
from zoneinfo import ZoneInfo

from Taurus.action import GetCalendarEventsAction
from Taurus.follow_up_resolver import Turn
from Taurus.guarded_conversation import GuardedConversation
from Taurus.unread_preview import InboxConversation


def local_zone():
    return ZoneInfo(os.getenv("TAURUS_TIMEZONE", "America/Toronto"))


def clean(value):
    return "".join(c for c in " ".join(str(value).split()) if c.isprintable())[:140]


def moment(value, zone):
    if isinstance(value, datetime):
        return value.astimezone(zone) if value.tzinfo else value.replace(tzinfo=zone)
    return datetime.combine(value, time.min, zone)


def read_events(account, action, now):
    zone = now.tzinfo
    start = moment(action.start_date, zone) if action.start_date else now
    end = start + timedelta(days=action.days)
    bounds = (start.astimezone(timezone.utc), end.astimezone(timezone.utc))
    window = (f"{start:%a %b %d, %Y}" if action.start_date and action.days == 1
              else f"{start:%Y-%m-%d %H:%M} to {end:%Y-%m-%d %H:%M}")
    calendars = []
    for cal in account.get_calendars():
        label = str(cal.get_display_name() or "").strip()
        if not action.calendar_name or label.casefold() == action.calendar_name.strip().casefold():
            calendars.append((label, cal))
    if not calendars:
        return "I couldn't find a matching calendar."
    if action.calendar_name and len(calendars) > 1:
        return "Several calendars share that name. I couldn't select one."
    rows = []
    failed = skipped = 0
    for label, cal in calendars:
        try:
            found = list(cal.search(start=bounds[0], end=bounds[1], event=True, expand=True))
        except Exception:
            failed += 1
            continue
        for event in found:
            try:
                getter = getattr(event, "get_icalendar_component", None)
                item = getter() if callable(getter) else event.icalendar_component
                if str(item.get("STATUS", "")).upper() == "CANCELLED":
                    continue
                raw = item["DTSTART"].dt
                when = moment(raw, zone)
                all_day = not isinstance(raw, datetime)
                if "DTEND" in item:
                    until = moment(item["DTEND"].dt, zone)
                elif "DURATION" in item:
                    until = when + item["DURATION"].dt
                else:
                    until = when + timedelta(days=int(all_day))
                a, b = when.astimezone(timezone.utc), until.astimezone(timezone.utc)
                if a >= bounds[1] or (a < bounds[0] and b <= bounds[0]):
                    continue
                title = clean(item.get("SUMMARY") or "(Untitled)")
                stamp = "all day" if all_day else when.strftime("%H:%M")
                if not all_day and b > a:
                    stamp += until.strftime("–%H:%M" if when.date() == until.date()
                                            else "–%b %d %H:%M")
                day = max(when.date(), start.date()) if all_day else when.date()
                rows.append((a, f"{day:%a %b %d} · {stamp} · {title} [{clean(label)}]"))
            except Exception:
                skipped += 1
    if failed == len(calendars):
        return "I couldn't read any calendars. Check your iCloud connection."
    lines = [f"{window} ({zone})"]
    if rows:
        lines.extend(row for _, row in sorted(rows)[:10])
        if len(rows) > 10:
            lines.append(f"Showing the first 10 of {len(rows)} events.")
    elif not failed and not skipped:
        lines.append("No events scheduled.")
    if failed or skipped:
        lines.append(f"Incomplete results. Calendars unavailable: {failed}. Events skipped: {skipped}.")
    return "\n".join(lines)


_WEEKDAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
_DIRECT = re.compile(
    r"(?:(?:can|could|would) you )?(?:please )?"
    r"(?:(?:what(?:'s|s| is) (?:in|on)|show(?: me)?|check|list|read(?: me)?) "
    r"(?:(?:the|my) )?(?:calendar|agenda|events|meetings|appointments|schedule)"
    r"|what (?:events|meetings|appointments) do i have|what do i have scheduled)"
    r" (?:for |on )?(.+?)[.!?]?"
)
_HINT = "Which date should I use? Try 'Show my calendar on YYYY-MM-DD'."


def _day(phrase: str, today: date) -> date | None:
    if phrase in ("today", "tomorrow", "yesterday"):
        return today + timedelta(days={"today": 0, "tomorrow": 1, "yesterday": -1}[phrase])
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", phrase):
        try:
            value = date.fromisoformat(phrase)
            return value if 1 < value.year < 9999 else None
        except ValueError:
            return None
    weekday = phrase.removeprefix("this ").removeprefix("next ")
    if weekday in _WEEKDAYS and phrase in (weekday, "this " + weekday, "next " + weekday):
        delta = (_WEEKDAYS.index(weekday) - today.weekday()) % 7
        if phrase.startswith("next ") and not delta:
            delta = 7
        return today + timedelta(days=delta)
    ordinal = re.fullmatch(r"(?:the )?([1-9]|[12][0-9]|3[01])(st|nd|rd|th)", phrase)
    if ordinal:
        n = int(ordinal[1])
        suffix = "th" if 11 <= n <= 13 else {1:"st", 2:"nd", 3:"rd"}.get(n % 10, "th")
        if ordinal[2] != suffix:
            return None
        # Use the next occurrence, skipping months without that day.
        for offset in range(63):
            candidate = today + timedelta(days=offset)
            if candidate.day == n:
                return candidate
    return None


class CalendarReads:

    def __init__(self, session, account):
        self.session = session
        self.account = account

        zone = local_zone()

        session.clock = lambda: datetime.now(zone)
        session.today = lambda: session.clock().date()

        self.today = session.today

        session.register_read(
            {"get_calendar_events"},
            self.read,
            match=self.match,
            prepare=self.prepare,
        )

    def match(self, text, words):
        if (
            self.session.memory.last.get("action")
            == "get_calendar_events"
        ):
            follow = re.fullmatch(
                r"(?:and|what about|how about) (.+?)[?.!]?",
                words,
            )

            if follow and follow[1] == "next weekend":
                self.session.words = "show my calendar next weekend"

                return GetCalendarEventsAction(
                    action="get_calendar_events",
                    days=2,
                )

            if follow and _day(follow[1], self.today()):
                words = f"show my calendar {follow[1]}"
                self.session.words = words

        match = _DIRECT.fullmatch(words)

        if match:
            day = _day(match[1], self.today())

            if day is not None:
                return GetCalendarEventsAction(
                    action="get_calendar_events",
                    start_date=day,
                    days=1,
                )

        return None

    def read(self, action):
        return read_events(
            self.account,
            action,
            self.session.clock(),
        )

    def prepare(self, action):
        words = self.session.words

        if not re.search(
            r"\b(?:calendars?|events?|agenda|meetings?|"
            r"schedule|appointments?)\b",
            words,
        ):
            return Turn(
                "no_action",
                "I couldn't verify a calendar request.",
            )

        if re.search(
            r"\b(?:delete|cancel|move|create|add|"
            r"reschedule|book)\b",
            words,
        ):
            return Turn(
                "no_action",
                "I couldn't verify a calendar read.",
            )

        if (
            action.calendar_name
            and action.calendar_name.casefold() not in words
        ):
            return Turn(
                "clarification",
                "Please specify the calendar name.",
            )

        named = re.search(
            r"\bmy ([\w-]+) calendar\b",
            words,
        )

        if named and named[1] not in {"my", "upcoming"}:
            if (
                not action.calendar_name
                or named[1] != action.calendar_name.casefold()
            ):
                return Turn(
                    "clarification",
                    "I couldn't verify which calendar to read.",
                )

        direct = _DIRECT.fullmatch(words)

        tail = re.search(
            r"\b(?:calendars?|events?|agenda|meetings?|"
            r"schedule|appointments?)"
            r"(?: (?:for |on )?(.+?))?[.!?]?$",
            words,
        )

        phrase = (
            direct[1]
            if direct
            else ((tail[1] or "") if tail else None)
        )

        if phrase is None:
            return Turn("clarification", _HINT)

        if tail and re.search(
            r"\b(?:today|tomorrow|yesterday|last|next|"
            r"weekend|\w+day|[0-9]\w*)\b",
            words[:tail.start()],
        ):
            return Turn("clarification", _HINT)

        day = _day(phrase, self.today())

        span = re.fullmatch(
            r"(?:the )?next ([0-9]{1,3}) days?",
            phrase,
        )

        if day is not None:
            days = 1

        elif phrase == "next weekend":
            today = self.today()

            day = today + timedelta(days=(5 - today.weekday()) % 7 or 7)

            days = 2

        elif span:
            days = int(span[1])

            if not 1 <= days <= 365 or days != action.days:
                return Turn(
                    "clarification",
                    "I couldn't verify the number of days.",
                )

        elif (
            phrase in ("", "coming up", "look like")
            and action.start_date is None
        ):
            days = 7

        else:
            return Turn("clarification", _HINT)

        action = GetCalendarEventsAction(
            action="get_calendar_events",
            calendar_name=action.calendar_name,
            start_date=day,
            days=days,
        )

        scope = clean(
            action.calendar_name or "all calendars"
        )

        period = (
            str(action.start_date)
            if action.start_date
            else f"the next {action.days} days"
        )

        return (
            action,
            (),
            f"Read {scope} for {period}? Confirm or cancel.",
        )


class CalendarConversation:

    @staticmethod
    def from_taurus(taurus, decisions):
        session = GuardedConversation.from_taurus(
            taurus,
            decisions,
        )

        CalendarReads(session, taurus.calendar)

        return session


class CombinedConversation:

    @staticmethod
    def from_taurus(taurus, decisions):
        session = InboxConversation.from_taurus(
            taurus,
            decisions,
        )

        CalendarReads(session, taurus.calendar)

        return session