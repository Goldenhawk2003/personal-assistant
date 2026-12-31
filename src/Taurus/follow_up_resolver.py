"""One session per user. Only produces text previews. Never executes an action."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
import re
from typing import TYPE_CHECKING

from pydantic import ValidationError
import os
from Taurus.action import SendEmailAction
from Taurus.action import GetCalendarEventsAction, MediaControlAction
from Taurus.conversation import ConversationState
from Taurus.follow_up_fields import (
    HEAT_REPLY, HEAT_REQUEST, QUESTIONS, STOP_REQUEST,
    event_day, event_range, missing_field, named_edit, parse_field,
)
from Artificial_Intellegence.mail_ai import generate
from difflib import get_close_matches
if TYPE_CHECKING:
    from Taurus.llm_parser import LLMClient


@dataclass(frozen=True)
class Turn:
    kind: str
    message: str
    operation: str | None = None


_CANCEL = {"cancel", "no", "never mind", "nevermind", "forget it", "actually, forget it"}
_CONFIRM = {"yes", "confirm", "yes please", "yes, please"}
_REVIEW = {"send_email", "create_calendar_event", "preheat_oven", "stop_oven"}
_QUESTION = re.compile(
    r"^(?:what (?:would happen|happens) if|what if|would it|how (?:do|would) i|"
    r"what (?:is|are|does) [0-9]+|would [0-9]+|suppose|imagine)\b"
)
_SWITCH = re.compile(
    r"^(?:(?:actually|instead),? )?(?:(?:can|could|would) you |please )?"
    r"(?:show|find|check|read|open|launch|send (?:an? )?email|schedule|create|"
    r"turn|switch|pause|play|stop|preheat|heat up|warm up|"
    r"what(?:'s| is| does)|do i have|how much|when is)\b"
)
_NEGATED = re.compile(r"^(?:do not|don't|dont|never|i already|i didn't|i did not)\b")
_PAUSE_MEDIA = re.compile(
    r"(?:(?:can|could|would) you )?(?:please )?pause (?:the |my |this )?"
    r"(?:movie|film|show|video|playback|episode)(?:,? please)?[.!?]?"
)
_READ_DATE = re.compile(r"\b(?:today|tomorrow|[0-9]{4}-[0-9]{2}-[0-9]{2})\b")
_READ_RANGE = re.compile(
    r"\b(?:days|weeks?|months?|hours?|starting|between|through|until|before|"
    r"after|except|since|from|yesterday|or|not|morning|afternoon|evening)\b"
)


def _summary(action) -> str:
    if action.action == "preheat_oven":
        return f"preheat the oven to {action.temperature_f}°F"
    if action.action == "stop_oven":
        return "stop the oven"
    if action.action == "send_email":
        return (
            f"send email to {action.recipient_email}\n"
            f"Subject: {action.subject!r}\nBody: {action.body!r}"
        )
    if action.action == "create_calendar_event":
        return (
            f"create {action.title!r} on {action.calendar_name!r}\n"
            f"From {action.start:%Y-%m-%d %H:%M} to {action.end:%Y-%m-%d %H:%M} (local)"
        )
    return action.action


class FollowUpResolver:
    """Reuse LLMClient and its Pydantic adapter. No dependency on Taurus.execute."""

    def __init__(self, client: LLMClient, state=None, *, today=date.today):
        self.client = client
        self.state = state if state is not None else ConversationState()
        self.today = today
        # A calendar day is part of the draft, not a fabricated midnight start.
        self._event_date: date | None = None

    def handle(self, text: str) -> Turn:
        """Handle a single turn. Never leave an old approval armed on failure."""
        try:
            return self._handle(text.strip())
        except (ValidationError, ValueError) as error:
            self.state.clear()
            if isinstance(error, ValidationError):
                return Turn("invalid", "I couldn't validate that request. Please start again.")
            return Turn("invalid", str(error))
        except Exception:
            self.state.clear()
            raise
        finally:
            pending = self.state.pending_intent or self.state.pending_action
            if pending is None or pending.action != "create_calendar_event":
                self._event_date = None

    def _is_cancelled(self, answer: str) -> bool:
        return answer in _CANCEL

    def _is_confirmed(self, answer: str) -> bool:
        return answer in _CONFIRM

    def _handle(self, text: str) -> Turn:
        state = self.state
        words = " ".join(text.casefold().replace("’", "'").split())
        answer = words.rstrip(".!")
        if state.has_expired():
            state.clear()
            return Turn("expired", "That request expired. Please start again.")

        previous = state.pending_action or state.pending_intent
        if self._is_cancelled(answer):
            state.clear()
            if previous is not None:
                return Turn("cancelled", "Cancelled.")
            return Turn("no_action", "Nothing is pending.")
        send = answer in {
            "send",
            "send it",
            "send it now",
            "send the email",
            "send the email now",
            "yes send it",
            "yeah send that",
        }

        if send and not isinstance(
            state.pending_action,
            SendEmailAction,
        ):
            return Turn(
                "no_action",
                "No complete email is ready to send.",
            )

        if send or self._is_confirmed(answer):

            if state.review_required:
                return Turn(
                    "clarification",
                    "Please say 'read it back' before confirming.",
                )

            if state.pending_action is None:
                return Turn(
                    "no_action",
                    "There is nothing to confirm.",
                )

            action = state.pending_action.model_copy(
                deep=True
            )

            state.clear()

            return self._review_action(
                action,
                confirmed=True,
            )

        # Consume the old state before processing an edit or topic switch.
        # The only way back to confirmation is through _resolve().
        state.clear()
        if not text:
            return Turn("no_action", "No request made.")

        if previous is not None:
            name = previous.action
            if (
                name == "send_email"
                and (
                    isinstance(previous, SendEmailAction)
                    or not previous.recipient_email
                )
                and re.fullmatch(
                    r"(?:actually,? )?"
                    r"(?:(?:send|sned) (?:it|this|the email) to |"
                    r"change (?:the )?recipient to |to )?"
                    r"(?:me|myself|my (?:own |personal )?"
                    r"(?:e-?mail|mail)(?: address)?)"
                    r"(?:,? (?:actually|insteads?))?",
                    answer,
                )
            ):
                if (
                    isinstance(previous, SendEmailAction)
                    and previous != getattr(self, "_reviewed", None)
                ):
                    return Turn(
                        "rejected",
                        "Draft changed. Please start again.",
                    )

                address = os.getenv(
                    "TAURUS_PERSONAL_EMAIL",
                    "",
                ).strip()

                return self._edit(
                    previous,
                    "recipient_email",
                    address,
                )
            if (isinstance(previous, SendEmailAction) and hasattr(self, "_reviewed")):
                if previous != self._reviewed:
                    return Turn(
                        "rejected",
                        "Draft changed. Please start again.",
                    )

                # Read back the current draft.
                if answer in {
                    "read it back",
                    "read it back to me",
                    "show the draft",
                    "show me the draft",
                    "read the email back to me",
                }:
                    return self._review_action(
                        previous,
                        confirmed=False,
                    )

                # Change the recipient.
                recipient = re.fullmatch(
                    r"(?:actually,?\s+)?"
                    r"(?:send (?:it|this|the email) to|"
                    r"change (?:the )?recipient to)"
                    r"\s+(.+?)(?:\s+instead)?[.!]?",
                    text,
                    re.I,
                )

                if recipient:
                    address = resolve_recipient_alias(recipient[1])

                    if address.casefold() in {
                        "",
                        "someone else",
                        "another address",
                    }:
                        address = ""

                    return self._edit(
                        previous,
                        "recipient_email",
                        address,
                    )

            if name == "send_email" and words.rstrip(".!") in {
                "make it shorter",
                "make it more formal",
                "make it friendlier",
                "make it more professional",
                "make it more concise",
                "make it less formal",
            }:
                from Artificial_Intellegence.mail_ai import generate
                from requests.exceptions import RequestException

                if previous != getattr(self, "_reviewed", None):
                    return Turn(
                        "rejected",
                        "Please start a new draft.",
                    )

                try:
                   body = generate(
                        task=(
                                "You are editing an existing outgoing email. "
                                "The supplied text was written by the user. "
                                "Rewrite it according to the user's instruction. "
                                "Preserve the original meaning, intent and perspective. "
                                "Keep questions as questions and requests as requests. "
                                "Expand informal abbreviations where the meaning is clear. "
                                "Never invent people, restaurants, locations, events, "
                                "offers, dates or commitments. "
                                "Do not respond to the supplied email. "
                                "Do not introduce new information. "
                                "If a phrase is ambiguous, preserve its wording. "
                                "Return a JSON object containing only the body field. "
                                f"Editing instruction: {text}"
                        ),
                        source=previous.body,
                        draft=True,
                    )

                except (
                ValueError,
                KeyError,
                IndexError,
                TypeError,
                RequestException,
            ) as exc:

                    print(f"Rewrite error: {type(exc).__name__}")

                    if type(exc) is ValueError:
                        print(f"Reason: {exc}")

                    state.set_pending_action(previous)
                    state.review_required = True

                    return Turn(
                        "clarification",
                        "I couldn't rewrite the email. "
                        "I've preserved your original draft. "
                        "Say 'read it back' to review it.",
                    )

                revised = previous.model_copy(
                    update={"body": body}
                )

                return self._review_action(
                    revised,
                    confirmed=False,
                )
            if name == "send_email":
                correction = re.fullmatch(
                    r"(?:actually,?\s+)?"
                    r"(?:change|set)\s+"
                    r"(?:the\s+)?"
                    r"([a-z]+)\s+to\s+(.+)",
                    text,
                    re.I,
                )

                if correction:
                    field_name = correction[1].casefold()
                    value = correction[2].strip()

                    fields = {
                        "subject": "subject",
                        "recipient": "recipient_email",
                        "body": "body",
                        "message": "body",
                    }
            edit = named_edit(text, name)
            if edit:
                return self._edit(previous, *edit)

        # Explicit prefixes let users escape a free-text prompt or enter literal
        # email content such as "body: Cancel" without cancelling the session.
        if text.lower().startswith("new request:"):
            return self._handle(text.partition(":")[2].strip())
        if _QUESTION.match(words):
            return Turn("question", "That sounds like a question. I haven't taken any action.")
        if _NEGATED.match(words):
            return Turn("no_action", "No action taken.")

        if _PAUSE_MEDIA.fullmatch(words):
            # A play/pause toggle could restart a movie that is already paused.
            try:
                pause = MediaControlAction(action="media_control", command="pause")
            except ValidationError:
                return Turn("invalid", "Add 'pause' to MediaControlAction.command first.")
            return self._review_action(pause, confirmed=False)

        request = HEAT_REQUEST.fullmatch(words)
        if request:
            data = {"action": "preheat_oven", "temperature_f": None}
            if request["temp"]:
                data["temperature_f"] = parse_field(
                    "temperature_f", request["temp"], data, self.today()
                )
            return self._resolve(data)
        if STOP_REQUEST.fullmatch(words):
            return self._resolve({"action": "stop_oven"})

        temp = HEAT_REPLY.fullmatch(words)
        if previous is not None and previous.action == "preheat_oven" and temp:
            return self._edit(previous, "temperature_f", text)

        if previous is not None and previous.action == "create_calendar_event":
            today = self.today()
            times = event_range(words, today, event_date=self._event_date)
            if times:
                return self._resolve({**previous.model_dump(), **times})
            # A date alone can arrive after the calendar name or title.
            if previous.start is None:
                day = event_day(words, today)
                if day is not None:
                    self._event_date = day
                    return self._resolve(previous.model_dump())

        if previous is not None and not _SWITCH.match(words):
            field = missing_field(previous.action, previous.model_dump())
            if field and field != "temperature_f":
                return self._edit(previous, field, text)
            if temp or re.match(r"^(?:actually,? )?(?:make it|set it to|[0-9])", words):
                return Turn("invalid", "I couldn't verify that change. Please start again.")

        if temp or re.fullmatch(r"[0-9]+(?:[.,][0-9]+)?", words):
            return Turn("no_action", "I wasn't waiting for a number.")

        # A fresh request never inherits the previous action's fields. In
        # particular a wrong model label can never create an oven proposal.
        return self._fresh(text, words)

    def _fresh(self, text: str, words: str) -> Turn:
        self._event_date = None
        today = self.today()

        memory = getattr(self, "memory", None)

        history = (
            memory.get_context()
            if memory is not None
            else []
        )

        if history:
            intent = self.client.parse_intent(
                text,
                history=history,
            )
        else:
            intent = self.client.parse_intent(text)
        name = intent.action
        if name == "reference":
            from Taurus.references import resolve_structured

            result = resolve_structured(
                memory,
                intent,
            )

            if isinstance(result, Turn):
                return result

            return self._review_action(
                result,
                confirmed=False,
            )
        if name in {"no_action", "unsupported"}:
                message = "No action taken." if name == "no_action" else "Unsupported request."
                return Turn(name, message)
        if name in {"preheat_oven", "stop_oven", "oven_light"}:
                return Turn("no_action", "I couldn't verify an oven command. No action taken.")

        if name == "get_calendar_events" and _READ_DATE.search(words):
            # Resolve named days against the local clock. A duration alone
            # cannot express the difference between today and tomorrow.
            day = event_day(words, today, initial=True)
            if day is None or _READ_RANGE.search(words):
                return Turn(
                    "clarification",
                    "Please ask for one day, for example 'Show my calendar tomorrow'.",
                )
            if "start_date" not in GetCalendarEventsAction.model_fields:
                return Turn("invalid", "Add start_date to GetCalendarEventsAction first.")
            calendar = getattr(intent, "calendar_name", None)
            if calendar and calendar.casefold() not in words:
                return Turn("clarification", "Please specify which calendar to read.")
            read = GetCalendarEventsAction(
                action=name, calendar_name=calendar, days=1, start_date=day
            )
            return self._review_action(read, confirmed=False)

        data = intent.model_dump()
        if name in {"send_email", "create_calendar_event"}:
            # Retain only literal, user-supplied text. Ask separately for event
            # times instead of trusting a model-generated date, zone or duration.
            for key in QUESTIONS[name]:
                data[key] = None
            for key in QUESTIONS[name]:
                value = getattr(intent, key, None)
                if key in {"start", "end"} or not isinstance(value, str):
                    continue
                if value.strip() and value in text:
                    data[key] = parse_field(key, value, data, self.today())
            if name == "create_calendar_event":
                self._event_date = event_day(words, today, initial=True)
                data.update(event_range(words, today, initial=True))
            if getattr(intent, "attachment_paths", None) or getattr(intent, "description", None):
                return Turn("unsupported", "This preview skips attachments and event descriptions.")
        return self._resolve(data)

    def _edit(self, previous, field: str, text: str) -> Turn:
        data = previous.model_dump()
        name = previous.action
        if name == "send_email" and field == "recipient_email":
            text = resolve_recipient_alias(text)
        try:
            if isinstance(data.get("start"), str):
                data["start"] = datetime.fromisoformat(data["start"])
            data[field] = parse_field(
                field, text, data, self.today(), event_date=self._event_date
            )
        except ValueError as error:
            if name == "preheat_oven":
                return Turn("invalid", str(error))
            # Invalidate the old field even when correcting a complete draft.
            data[field] = None
            if field == "start":
                data["end"] = None
            hint = str(error)
            if field == "start" and self._event_date is not None:
                hint = "I couldn't read the time."
            return self._resolve(data, hint=hint)
        if field == "start":
            # Do not silently infer a new duration after a start-time correction.
            data["end"] = None
        return self._resolve(data)

    def _resolve(self, data: dict, hint: str = "") -> Turn:
        name = data["action"]
        # Revalidate the whole merged object. model_copy(update=...) alone
        # would not check that a user's new value is valid for this intent.
        for key in ("start", "end"):
            if isinstance(data.get(key), datetime):
                data[key] = data[key].isoformat()
        intent = self.client.adapter.validate_python(data)
        if name == "create_calendar_event" and data.get("start"):
            self._event_date = datetime.fromisoformat(data["start"]).date()
        field = missing_field(name, intent.model_dump())
        if field:
            self.state.set_pending_intent(intent)
            question = QUESTIONS[name][field]
            if field == "start" and self._event_date is not None:
                question = (
                    f"What time on {self._event_date.isoformat()}? "
                    "For example, 'from 2 pm to 3:30 pm'."
                )
            return Turn("clarification", (hint + " " + question).strip(), name)

        action = self.client.resolver.resolve(intent)
        if action.action == "clarification":
            return Turn("clarification", action.question, name)
        if action.action != name:
            return Turn("invalid", "The resolved operation changed. Please start again.")
        if name == "preheat_oven" and action.temperature_f != data.get("temperature_f"):
            return Turn("invalid", "The temperature changed during validation.")
        if name == "create_calendar_event" and action.end <= action.start:
            return Turn("invalid", "The event must end after it starts.")
        if name == "send_email" and getattr(action, "attachment_paths", None):
            return Turn("unsupported", "Attachments aren't supported in this preview.")
        return self._review_action(action, confirmed=False)

    def _review_action(self, action, *, confirmed: bool) -> Turn:
        """Standalone preview policy. GuardedConversation replaces this entire hook."""
        name = action.action
        if confirmed:
            return Turn("confirmed", "DRY RUN: Would " + _summary(action), name)
        if name in _REVIEW:
            self.state.set_pending_action(action)
            return Turn("confirm", f"Please review: {_summary(action)}\nConfirm or cancel?", name)
        return Turn("preview", "DRY RUN: " + action.model_dump_json(exclude_none=True), name)


def resolve_recipient_alias(value: str) -> str:
    normalized = " ".join(
        value.casefold().strip().rstrip(".!").split()
    )

    normalized = re.sub(
        r"^(?:actually,?\s+)?(?:send it to|send this to|to)\s+",
        "",
        normalized,
    )

    normalized = re.sub(
        r"\s+instead$",
        "",
        normalized,
    )

    if re.fullmatch(
        r"(?:me|myself|my (?:own |personal )?"
        r"(?:email|e-mail|mail)(?: address)?)",
        normalized,
    ):
        return os.getenv(
            "TAURUS_PERSONAL_EMAIL",
            "",
        ).strip()

    return value.strip()