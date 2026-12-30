from enum import Enum
from dataclasses import dataclass

from Taurus.action import TaurusAction, PORTFOLIO_READS


class GuardDecision(Enum):
    ALLOW = "allow"
    CONFIRM = "confirm"
    REJECT = "reject"


@dataclass(frozen=True)
class GuardResult:
    decision: GuardDecision
    reason: str = ""


class ActionGuard:

    CONFIRMATION_REQUIRED = frozenset({
        "preheat_oven",
        "stop_oven",
        "send_email",
        "create_calendar_event",
        "import_portfolio",
    })

    ALLOWED_ACTIONS = frozenset({
        "turn_on_tv",
        "turn_off_tv",
        "mute_tv",
        "change_tv_volume",
        "open_app",
        "firestick_navigation",
        "media_control",
        "oven_light",
        "get_oven_status",
        "get_calendar_events",
        "get_latest_emails",
        "get_unread_emails",
        "search_emails",
        "listed_email",
    }) | PORTFOLIO_READS

    def evaluate(self, action: TaurusAction) -> GuardResult:

        if action.action in self.CONFIRMATION_REQUIRED:
            return GuardResult(
                decision=GuardDecision.CONFIRM,
                reason="Explicit confirmation required.",
            )

        if action.action in self.ALLOWED_ACTIONS:
            return GuardResult(
                decision=GuardDecision.ALLOW,
            )

        return GuardResult(
            decision=GuardDecision.REJECT,
            reason="No executable operation authorized.",
        )