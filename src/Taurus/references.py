import re

from Taurus.action import GetPositionAction
from Taurus.follow_up_resolver import Turn
from Taurus.intent import ReferenceIntent


ORDINALS = [
    "first",
    "second",
    "third",
    "fourth",
    "fifth",
    "sixth",
    "seventh",
    "eighth",
    "ninth",
    "tenth",
]

MAIL_ACTIONS = {
    "get_unread_emails",
    "get_latest_emails",
    "search_emails",
    "listed_email",
}


def resolve_structured(memory, ref: ReferenceIntent):
    last = memory.last if memory else {}

    index = ref.index

    # Email references
    if last.get("action") in MAIL_ACTIONS:

        if (
            ref.target == "position"
            or ref.metric != "summary"
        ):
            return Turn(
                "clarification",
                "Which investment do you mean?",
            )

        index = index or memory.selected

        if not index or index > len(memory.rows):
            return Turn(
                "clarification",
                "Which listed email do you mean?",
            )

        memory.selected = index

        return Turn(
            "read",
            memory.rows[index - 1].strip(),
        )

    if ref.target == "email":
        return Turn(
            "clarification",
            "Please list your emails first.",
        )

    # Portfolio references
    tickers = last.get("tickers", [])
    ticker = last.get("ticker")

    if index is not None:

        if index > len(tickers):
            return Turn(
                "clarification",
                "Which list item do you mean?",
            )

        ticker = tickers[index - 1]

    elif not ticker and len(tickers) == 1:
        ticker = tickers[0]

    if not ticker:
        return Turn(
            "clarification",
            "Which investment do you mean?",
        )

    # Preserve the original list across follow-ups.
    if tickers:
        memory.facts["tickers"] = tickers

    if ref.metric != "summary":
        memory.facts["field"] = ref.metric

    return GetPositionAction(
        action="get_position",
        ticker=ticker,
    )


def resolve_reference(memory, words):
    """
    Fast path for common references.
    Other phrasing goes through Qwen.
    """

    words = words.rstrip("?.!")

    match = re.fullmatch(
        r"(what about|how about|how much do i own of) "
        r"(?:the )?("
        + "|".join(ORDINALS)
        + r") one",
        words,
    )

    index = None
    target = "position"
    metric = "summary"

    if match:
        index = ORDINALS.index(match[2]) + 1

        if match[1] != "how much do i own of":
            target = "auto"

    elif re.fullmatch(
        r"what(?:'s| is) its (?:portfolio )?weight",
        words,
    ):
        metric = "weight"

    elif re.fullmatch(
        r"how much (?:am i (?:up|down)|"
        r"have i (?:lost|made)) on it",
        words,
    ):
        metric = "pnl"

    else:
        return None

    return resolve_structured(
        memory,
        ReferenceIntent(
            action="reference",
            target=target,
            index=index,
            metric=metric,
        ),
    )