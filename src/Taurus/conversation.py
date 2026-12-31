from dataclasses import dataclass
from datetime import datetime, timezone

from Taurus.action import TaurusAction
from Taurus.intent import TaurusIntent


@dataclass
class ConversationState:
    pending_action: TaurusAction | None = None
    pending_intent: TaurusIntent | None = None
    created_at: datetime | None = None
    review_required: bool = False

    def clear(self) -> None:
        self.pending_action = None
        self.pending_intent = None
        self.created_at = None
        self.review_required = False

    def set_pending_action(self, action: TaurusAction) -> None:
        self.clear()
        self.pending_action = action.model_copy(deep=True)
        self.created_at = datetime.now(timezone.utc)

    def set_pending_intent(self, intent: TaurusIntent) -> None:
        self.clear()
        self.pending_intent = intent.model_copy(deep=True)
        self.created_at = datetime.now(timezone.utc)

    def has_expired(self, timeout: int = 60) -> bool:
        if self.created_at is None:
            return False

        elapsed = (
            datetime.now(timezone.utc) - self.created_at
        ).total_seconds()

        return elapsed > timeout