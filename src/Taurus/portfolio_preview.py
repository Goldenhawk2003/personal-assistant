from functools import partial

from Taurus.action import PORTFOLIO_READS
from Taurus.action_guard import GuardDecision
from Taurus.calendar_preview import CalendarReads
from Taurus.guarded_conversation import GuardedConversation
from Taurus.unread_preview import InboxReads
from Taurus.portfolio_responses import portfolio_reply
from Taurus.device_handlers import register_devices
from Taurus.portfolio_import import register_import

def build_read_session(
    taurus,
    *,
    email: bool = False,
    calendar: bool = True,
    portfolio: bool = True,
    tv: bool = False,
    firestick: bool = False,
    portfolio_import: bool = False,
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
                memory=session.memory,
            ),
        )
        register_import(
        session,
        taurus.portfolio,
        live=portfolio_import,
         )

    register_devices(
        session,
        taurus,
        tv=tv,
        firestick=firestick,
    )

    return session