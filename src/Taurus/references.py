import re

from Taurus.action import GetPositionAction
from Taurus.follow_up_resolver import Turn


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
}


def resolve_reference(memory, words):
    last = memory.last
    words = words.rstrip("?.!")

    match = re.fullmatch(
        r"(what about|how about|how much do i own of) "
        r"(?:the )?("
        + "|".join(ORDINALS)
        + r") one",
        words,
    )

    if match:
        index = ORDINALS.index(match[2])

        if (
            last.get("action") in MAIL_ACTIONS
            and match[1] != "how much do i own of"
        ):
            if index < len(memory.rows):
                return Turn(
                    "read",
                    memory.rows[index].strip(),
                )

        else:
            tickers = last.get("tickers", [])

            if index < len(tickers):
                memory.facts["tickers"] = tickers

                return GetPositionAction(
                    action="get_position",
                    ticker=tickers[index],
                )

        return Turn(
            "clarification",
            "Which list item do you mean? "
            "Please show the list again.",
        )

    if re.fullmatch(
        r"what(?:'s| is) its (?:portfolio )?weight",
        words,
    ):
        field = "weight"

    elif re.fullmatch(
        r"how much (?:am i (?:up|down)|"
        r"have i (?:lost|made)) on it",
        words,
    ):
        field = "pnl"

    else:
        return None

    if not last.get("ticker"):
        return Turn(
            "clarification",
            "Which investment do you mean?",
        )

    memory.facts["field"] = field

    if last.get("tickers"):
        memory.facts["tickers"] = last["tickers"]

    return GetPositionAction(
        action="get_position",
        ticker=last["ticker"],
    )