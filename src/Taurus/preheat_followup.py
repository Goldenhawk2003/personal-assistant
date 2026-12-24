"""Dry-run Taurus preheat conversation. No device or account access.

Copy into src/Taurus/. From the project root, start this preview with
    poetry run python src/Taurus/preheat_followup.py
if src is on PYTHONPATH, or use python -m Taurus.preheat_followup.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from Taurus.conversation import ConversationState
    from Taurus.llm_parser import LLMClient


# Only a complete, direct reply can supply a temperature. Use fullmatch so
# "what happens if I set it to 400?" cannot match the words "set it to 400".
_VALUE = r"(?P<temp>[0-9]{3})(?:\s*(?:°|degrees?)?\s*(?:f|fahrenheit)?)?"
_REPLY = re.compile(
    r"(?:actually,?\s+)?(?:(?:make it|set it to|change it to)\s+)?"
    + _VALUE + r"(?:,? please)?[.!]?"
)
_REQUEST = re.compile(
    r"(?:(?:can|could|would) you )?(?:please )?"
    r"(?:(?:preheat|heat up|warm up) (?:the |my )?oven|get (?:the |my )?oven ready)"
    r"(?: for me)?"
    r"(?: (?:to |at )?" + _VALUE + r")?(?:,? please)?[.!?]?"
)
_CANCEL = {"cancel", "no", "never mind", "nevermind", "forget it", "actually, forget it"}
_CONFIRM = {"yes", "confirm", "yes please"}
_OVEN_CHANGES = {"preheat_oven", "stop_oven", "oven_light"}
_READS = {
    "get_latest_emails", "get_unread_emails", "search_emails",
    "get_calendar_events", "get_position", "get_portfolio_value",
    "get_portfolio_allocation", "get_oven_status",
}


def _propose(client: LLMClient, state: ConversationState, value: str | None) -> str:
    """Build a validated proposal using only a value found in the user's reply."""
    state.clear()  # Invalidate any older confirmation, even on a bad correction.
    temp = int(value) if value is not None else None
    if temp is not None and not 170 <= temp <= 550:
        return "No action. Enter a new preheat request between 170 and 550°F."

    intent = client.adapter.validate_python(
        {"action": "preheat_oven", "temperature_f": temp}
    )
    action = client.resolver.resolve(intent)
    if action.action == "clarification":
        state.set_pending_intent(intent)
        return action.question
    if action.action != "preheat_oven" or temp is None or action.temperature_f != temp:
        return "No action. The resolved temperature did not match your request."

    state.set_pending_action(action)
    return f"Confirm preheating the oven to {temp}°F?"


def preview_turn(client: LLMClient, state: ConversationState, text: str) -> str:
    """Preview one turn. Use a separate ConversationState for each session."""
    words = " ".join(text.casefold().split())
    answer = words.rstrip(".!")
    if state.has_expired():
        state.clear()
        return "Request expired. Please start again."

    pending = state.pending_action or state.pending_intent
    if pending is not None and pending.action != "preheat_oven":
        return "This preview only handles pending preheat requests."

    if answer in _CANCEL:
        state.clear()
        return "Cancelled." if pending is not None else "No action."

    if answer in _CONFIRM:
        if state.pending_action is None:
            return "No action. There is nothing to confirm."
        temp = state.pending_action.temperature_f
        state.clear()
        return f"DRY RUN: Would preheat to {temp}°F."

    request = _REQUEST.fullmatch(words)
    if request:
        return _propose(client, state, request["temp"])

    reply = _REPLY.fullmatch(words)
    if reply:
        if pending is None:
            return "No action. No temperature was requested."
        return _propose(client, state, reply["temp"])

    # A different message retires the previous proposal before any model call.
    # A subsequent "yes" therefore cannot confirm an old temperature.
    state.clear()
    if not words or words.startswith(
        ("what happens if", "what would happen if", "what if")
    ):
        return "No action."

    # Allow Qwen to recognize a change of subject without inheriting oven context.
    # A model guess can never create a heating proposal through this path.
    intent = client.parse_intent(text)
    if intent.action in _OVEN_CHANGES or intent.action == "no_action":
        return "No action."
    if pending is not None and intent.action not in _READS:
        return "No action. Start a new command if you want to switch tasks."
    return f"Preview only: {client.resolver.resolve(intent).action}"


if __name__ == "__main__":
    from Taurus.conversation import ConversationState
    from Taurus.llm_parser import LLMClient

    client = LLMClient()
    state = ConversationState()
    while True:
        try:
            text = input("You: ")
        except (EOFError, KeyboardInterrupt):
            break
        if text.strip().casefold() in {"quit", "exit"}:
            break
        print("Taurus:", preview_turn(client, state, text))
