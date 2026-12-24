from functools import partial

from Taurus.action import PORTFOLIO_READS
from Taurus.action_guard import GuardDecision
from Taurus.calendar_preview import CalendarReads
from Taurus.guarded_conversation import GuardedConversation
from Taurus.unread_preview import InboxReads
from Taurus.portfolio_responses import portfolio_reply


def build_read_session(
    taurus,
    *,
    email: bool = True,
    calendar: bool = True,
    portfolio: bool = True,
):
    session = GuardedConversation.from_taurus(
        taurus,
        GuardDecision,
    )

    if email:
        InboxReads(session)

    if calendar:
        CalendarReads(
            session,
            taurus.calendar,
        )

    if portfolio:
        session.register_read(
            PORTFOLIO_READS,
            partial(
                portfolio_reply,
                taurus.portfolio,
            ),
        )

    return session