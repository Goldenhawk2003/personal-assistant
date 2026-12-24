"""Dry-run bridge between FollowUpResolver and Taurus's existing policies."""

from __future__ import annotations

import asyncio
from threading import Lock

from requests.exceptions import RequestException

from Taurus.follow_up_resolver import FollowUpResolver, Turn


def _review_text(action, prompt: str) -> str:
    """Keep the manager's question, adding any missing details for a write."""
    if action.action == "send_email":
        fields = {
            "To": action.recipient_email, "Subject": action.subject, "Body": action.body
        }
    elif action.action == "create_calendar_event":
        fields = {
            "Calendar": action.calendar_name,
            "Event": action.title,
            "Start": action.start.strftime("%Y-%m-%d %H:%M"),
            "End": action.end.strftime("%Y-%m-%d %H:%M"),
        }
    elif action.action == "preheat_oven":
        fields = {"Temperature": f"{action.temperature_f}°F"}
    else:
        return prompt
    missing = [f"{label}: {value!r}" for label, value in fields.items()
               if str(value) not in prompt]
    return "\n".join([*missing, prompt])


class GuardedConversation(FollowUpResolver):
    """Keep one instance per Taurus conversation. No reference to an executor."""

    def __init__(self, *, client, state, adapter, guard, confirmation, decisions):
        super().__init__(client, state)
        self._adapter = adapter
        self._guard = guard
        self._confirmation = confirmation
        self._decisions = decisions
        self._reviewed = None
        self._lock = Lock()
        self._read_handlers = {}
        self._matches = []
        self._pending_args = ()
        self.request = ""
        self.words = ""

    @classmethod
    def from_taurus(cls, taurus, decisions):
        # Only capture the five collaborators already used in handle_command.
        return cls(
            client=taurus.llm_client,
            state=taurus.conversation,
            adapter=taurus.action_adapter,
            guard=taurus.action_guard,
            confirmation=taurus.confirmation,
            decisions=decisions,
        )

    async def handle_command(self, command: str) -> str:
        if not command.strip():
            return "No command provided."
        try:
            # requests.post in LLMClient is synchronous.
            turn = await asyncio.to_thread(self.handle, command)
        except RequestException:
            return "I couldn't reach the local model. The draft was cleared."
        return turn.message

    def handle(self, text: str) -> Turn:
        # Keep the lock in the worker so a cancelled await cannot interleave
        # its still-running HTTP request with another state transition.
        with self._lock:
            try:
                return super().handle(text)
            finally:
                if self.state.pending_action is None:
                    self._reviewed = None
                    self._pending_args = ()

    def _is_cancelled(self, answer: str) -> bool:
        return self._confirmation.is_cancelled(answer) or super()._is_cancelled(answer)

    def _is_confirmed(self, answer: str) -> bool:
        return self._confirmation.is_confirmed(answer)

    def _review_action(
    self,
    action,
    *,
    confirmed: bool,
) -> Turn:

        candidate = self._adapter.validate_python(
            action.model_dump(mode="python")
        )

        name = candidate.action

        if confirmed and (
            self._reviewed is None
            or candidate != self._reviewed
        ):
            return Turn(
                "rejected",
                "That draft changed. Please start again.",
                name,
            )

        handler, prepare = self._read_handlers.get(
            name,
            (None, None),
        )

        args = self._pending_args if confirmed else ()
        question = None

        # Prepare integration-specific arguments.
        if prepare and not confirmed:
            plan = prepare(candidate)

            if isinstance(plan, Turn):
                return plan

            normalized, args, question = plan

            candidate = self._adapter.validate_python(
                normalized.model_dump()
            )

            if candidate.action != name:
                return Turn(
                    "rejected",
                    "Unexpected action change.",
                    name,
                )

        # Authorization.
        result = self._guard.evaluate(
            candidate.model_copy(deep=True)
        )

        if result.decision == self._decisions.REJECT:
            return Turn(
                "rejected",
                result.reason or "Action rejected.",
                name,
            )

        if result.decision not in (
            self._decisions.ALLOW,
            self._decisions.CONFIRM,
        ):
            return Turn(
                "rejected",
                "Unrecognized guard decision. Action rejected.",
                name,
            )

        # Confirmation.
        if (
            not confirmed
            and result.decision == self._decisions.CONFIRM
        ):
            self._pending_args = args

            prompt = question or self._confirmation.describe(
                candidate.model_copy(deep=True)
            )

            if not isinstance(prompt, str) or not prompt.strip():
                return Turn(
                    "rejected",
                    "I couldn't build a confirmation prompt.",
                    name,
                )

            prompt = _review_text(candidate, prompt)

            self._reviewed = candidate.model_copy(deep=True)
            self.state.set_pending_action(candidate)

            return Turn("confirm", prompt, name)

        # Registered live reads.
        if handler is not None:
            try:
                return Turn(
                    "read",
                    handler(candidate, *args),
                    name,
                )

            except Exception as exc:
                return Turn(
                    "error",
                    f"{name} failed ({type(exc).__name__}).",
                    name,
                )

        # Everything else remains dry run.
        summary = candidate.model_dump_json(
            exclude_none=True
        )

        if confirmed:
            return Turn(
                "confirmed",
                f"DRY RUN: Confirmed {summary}",
                name,
            )

        return Turn(
            "preview",
            f"DRY RUN: Would execute {summary}",
            name,
        )
    def register_read(
    self,
    names,
    handler,
    *,
    match=None,
    prepare=None,
):
        names = frozenset(names)

        overlap = names.intersection(self._read_handlers)

        if overlap:
            raise ValueError(
                f"Already registered: {sorted(overlap)}"
            )

        self._read_handlers.update(
            dict.fromkeys(names, (handler, prepare))
        )

        if match:
            self._matches.append(match)
    def _fresh(self, text, words):
        self.request = text
        self.words = words

        try:
            for match in self._matches:
                action = match(text, words)

                if action is not None:
                    return self._review_action(
                        action,
                        confirmed=False,
                    )

            return super()._fresh(text, words)

        finally:
            self.request = ""
            self.words = ""
