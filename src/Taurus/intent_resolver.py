from pydantic import TypeAdapter, ValidationError

from Taurus.action import (
    TaurusAction,
    ClarificationAction,
    NoAction,
    UnsupportedAction,
)

from Taurus.intent import TaurusIntent
from Taurus.follow_up_fields import QUESTIONS, missing_field


class IntentResolver:
    def __init__(self):
        self.action_adapter = TypeAdapter(TaurusAction)

    def resolve(self, intent: TaurusIntent) -> TaurusAction:

        if intent.action == "no_action":
            return NoAction(
                action="no_action",
                reason="No operation requested.",
            )

        if intent.action == "unsupported":
            return UnsupportedAction(
                action="unsupported",
                reason="I don't support that operation yet.",
            )

        data = intent.model_dump(exclude_none=True)

        field = missing_field(intent.action, data)

        if field:
            return ClarificationAction(
                action="clarification",
                question=QUESTIONS[intent.action][field],
            )

        try:
            return self.action_adapter.validate_python(data)

        except ValidationError:
            return ClarificationAction(
                action="clarification",
                question="Could you clarify the information provided?",
            )