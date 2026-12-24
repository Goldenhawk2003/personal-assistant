"""Isolated console. The existing Taurus.handle_command remains in dry run."""
import argparse
import asyncio

from Taurus.guarded_conversation import GuardedConversation
from Taurus.unread_preview import InboxConversation, UnreadConversation


async def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check-policy", action="store_true",
                       help="Print guard decisions for sample reads without fetching mail")
    group.add_argument("--live-inbox", action="store_true",
                       help="Enable guarded unread counts and inbox header reads")
    group.add_argument("--live-unread", action="store_true",
                        help="Enable guarded Gmail sender and subject reads only")
    parser.add_argument("--live-calendar", action="store_true", help="Enable guarded Apple Calendar reads")
    args = parser.parse_args()
    if args.live_calendar and (args.live_unread or args.check_policy):
        parser.error("Use --live-calendar alone or with --live-inbox.")
    from Taurus.helper import build_taurus
    from Taurus.mind import GuardDecision

    host = build_taurus()
    if args.check_policy:
        samples = [
            {"action": "get_unread_emails", "limit": 1},
            {"action": "get_unread_emails", "limit": 10},
            {"action": "get_latest_emails", "limit": 3},
            {"action": "search_emails", "query": "from:LinkedIn", "limit": 10},
            {"action": "search_emails", "query": "subject:invoice", "limit": 10},
        ]
        samples.append({"action": "get_calendar_events", "days": 1})
        for sample in samples:
            action = host.action_adapter.validate_python(sample)
            decision = host.action_guard.evaluate(action).decision
            print(f"{action} -> {getattr(decision, 'name', decision)}")
        return
    session_class = UnreadConversation if args.live_unread else GuardedConversation
    if args.live_inbox:
        session_class = InboxConversation
    if args.live_calendar:
        from zoneinfo import ZoneInfoNotFoundError
        from Taurus.calendar_preview import CalendarConversation, CombinedConversation
        session_class = CombinedConversation if args.live_inbox else CalendarConversation
        try:
            session = session_class.from_taurus(host, GuardDecision)
        except ZoneInfoNotFoundError:
            parser.error("Check TAURUS_TIMEZONE and run poetry add tzdata if needed.")
        print("Live calendar reads" + (" and inbox reads" if args.live_inbox else "")
              + " under ActionGuard. Writes and devices stay in dry run.")
    else:
        session = session_class.from_taurus(host, GuardDecision)
    if not args.live_calendar and args.live_inbox:
        print("Live Gmail counts and headers follow ActionGuard. Allowed reads run immediately. Other actions stay dry.")
    elif args.live_unread:
        print("Live Gmail headers follow ActionGuard. Allowed reads run immediately. All other actions are dry runs.")
    elif not args.live_calendar:
        print("Dry run only. No inbox reads.")
    print("Enter 'exit' to leave.")
    while True:
        try:
            text = await asyncio.to_thread(input, "\nYou: ")
        except (EOFError, KeyboardInterrupt):
            break
        if text.strip().casefold() in {"exit", "quit"}:
            break
        print("Taurus:", await session.handle_command(text))


if __name__ == "__main__":
    asyncio.run(main())
