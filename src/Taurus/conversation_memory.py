from collections import deque
from time import monotonic

import re


class ConversationMemory:

    def __init__(
        self,
        timeout: int = 120,
        max_turns: int = 5,
        clock=monotonic,
    ):
        self.timeout = timeout
        self.max_turns = max_turns
        self.clock = clock

        self.clear()

    def clear(self):
        self.history = deque(maxlen=self.max_turns)

        self.active = False
        self.until = 0

        self.facts = {}

        self.rows = []
        self.selected = None

        self.mail_refs = ()
        self.reply_target = None

        self.mail_source = None
    def begin(self):
        if self.clock() >= self.until:
            self.clear()

        self.facts = {}
        self.until = self.clock() + self.timeout

    @property
    def last(self):
        if self.active and self.history:
            return self.history[-1]

        return {}

    def record(self, action, kind):
        name = action.action

        arguments = action.model_dump(
            mode="json",
            exclude_none=True,
            include={
                "action",
                "direction",
                "amount",
                "days",
                "start_date",
                "limit",
                "metric",
                "index",
                "command",
                "state",
                "sender_only",
                "app_name",
            },
        )

        if name != "listed_email" and not self.facts.get("shown"):
            self.rows = []
            self.selected = None
            self.mail_refs = ()
            self.reply_target = None
            self.mail_source = None

        self.history.append({
            **arguments,
            **self.facts,
            "kind": kind,
        })

        self.until = self.clock() + self.timeout

    def get_context(self) -> list[dict]:
        if self.clock() >= self.until:
            self.clear()

        return list(self.history)
    def volume(self, words: str):
        if self.last.get("action") != "change_tv_volume":
            return None

        if words == "a little more":
            return self.last["direction"], 1

        match = re.fullmatch(
            r"(?:actually,? )?"
            r"(?:bring|turn) it "
            r"(?:back )?"
            r"(up|down) by ([0-9]{1,3})",
            words,
        )

        if match:
            return match[1], int(match[2])

        return None