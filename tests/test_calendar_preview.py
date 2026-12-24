"""Offline calendar tests. No iCloud, Gmail, device or model connection."""
import unittest
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

from pydantic import TypeAdapter
from Taurus.action import TaurusAction
from Taurus.calendar_preview import CalendarConversation, CombinedConversation
from Taurus.conversation import ConversationState
from Taurus.intent import TaurusIntent
from Taurus.intent_resolver import IntentResolver
from Taurus.mind import GuardDecision


def event(start, title, end=None, **kw):
    fields = dict(DTSTART=NS(dt=start), SUMMARY=title, **kw)
    if end:
        fields["DTEND"] = NS(dt=end)
    return NS(get_icalendar_component=lambda: fields)


class CalendarTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.cal = Mock()
        self.cal.get_display_name.return_value = "Personal"
        self.cal.search.return_value = []
        self.account = Mock()
        self.account.get_calendars.return_value = [self.cal]
        client = Mock(adapter=TypeAdapter(TaurusIntent), resolver=IntentResolver())
        self.host = NS(llm_client=client, calendar=self.account, conversation=ConversationState(),
                       action_adapter=TypeAdapter(TaurusAction), action_guard=Mock(),
                       confirmation=NS(is_cancelled=lambda x:x=="cancel",
                                       is_confirmed=lambda x:x=="yes", describe=lambda x:"Confirm?"),
                       execute=Mock())
        self.guard = self.host.action_guard.evaluate
        self.guard.return_value = NS(decision=GuardDecision.ALLOW)
        with patch.dict("os.environ", {"TAURUS_TIMEZONE":"America/Toronto"}):
            self.session = CombinedConversation.from_taurus(self.host, GuardDecision)
        self.now = datetime(2026,12,23,22,25,tzinfo=ZoneInfo("America/Toronto"))
        self.session.clock = lambda: self.now
        self.say = self.session.handle_command
        self.model()

    def model(self, days=1, calendar_name=None):
        c = self.host.llm_client
        c.parse_intent.return_value = c.adapter.validate_python(
            dict(action="get_calendar_events", days=days, calendar_name=calendar_name))

    def tearDown(self):
        self.host.execute.assert_not_called()
        self.cal.save_event.assert_not_called()

    async def test_tomorrow(self):
        msg = await self.say("What's on my calendar tomorrow?")
        self.assertIn("No events", msg)
        self.cal.search.assert_called_once_with(
            start=datetime(2026,12,24,5,tzinfo=timezone.utc),
            end=datetime(2026,12,25,5,tzinfo=timezone.utc),event=True,expand=True)
        self.assertIn("nothing", await self.say("yes"))
        self.guard.assert_called_once()

    async def test_dst(self):
        for day, hours in (("2027-03-14",23),("2027-11-07",25)):
            await self.say("Show my calendar on " + day)
            kw = self.cal.search.call_args.kwargs
            self.assertEqual(kw["end"]-kw["start"],timedelta(hours=hours))

    async def test_rolling(self):
        self.model(3)
        await self.say("Show my calendar for the next 3 days")
        kw = self.cal.search.call_args.kwargs
        self.assertEqual(kw["start"], self.now)
        self.assertEqual(kw["end"], self.now+timedelta(days=3))

    async def test_render(self):
        self.cal.search.return_value = [
            event(datetime(2026,12,24,20,tzinfo=timezone.utc),"Afternoon"),
            event(date(2026,12,24),"Holiday"),
            event(datetime(2026,12,24,10),"Morning",datetime(2026,12,24,11)),
            event(date(2026,12,25),"Too late"),event(date(2026,12,23),"Too early"),
            event(date(2026,12,24),"Removed",STATUS="CANCELLED")]
        msg = await self.say("What's on my calendar tomorrow?")
        self.assertIn("all day · Holiday",msg)
        self.assertIn("10:00–11:00",msg)
        self.assertIn("15:00",msg)
        self.assertLess(msg.index("Morning"),msg.index("Afternoon"))
        self.assertNotIn("Too",msg)
        self.assertNotIn("Removed",msg)

    async def test_guard_reject(self):
        self.guard.return_value = NS(decision=GuardDecision.REJECT,reason="Denied")
        self.assertEqual(await self.say("Show my calendar today"),"Denied")
        self.account.get_calendars.assert_not_called()

    async def test_confirmation(self):
        self.guard.return_value = NS(decision=GuardDecision.CONFIRM)
        self.assertIn("Confirm",await self.say("Show my calendar today"))
        self.account.get_calendars.assert_not_called()
        await self.say("yes")
        await self.say("yes")
        self.cal.search.assert_called_once()
        self.assertEqual(self.guard.call_count,2)

    async def test_wrong_calendar(self):
        await self.say("Show my Work calendar tomorrow")
        self.account.get_calendars.assert_not_called()
        self.model(calendar_name="Work")
        self.assertIn("matching",await self.say("Show my Work calendar tomorrow"))
        self.cal.search.assert_not_called()

    async def test_unavailable(self):
        self.cal.search.side_effect = RuntimeError("secret")
        msg = await self.say("Show my calendar today")
        self.assertNotIn("secret",msg)
        self.assertIn("couldn't read",msg)

    async def test_partial(self):
        other = Mock()
        other.get_display_name.return_value = "Work"
        other.search.side_effect = RuntimeError()
        self.account.get_calendars.return_value = [self.cal,other]
        msg = await self.say("Show my calendar tomorrow")
        self.assertIn("Incomplete",msg)
        self.assertNotIn("No events",msg)

    async def test_misclassified(self):
        for text in ("What's the weather?", "Cancel my meetings", "Show my calendar next week",
                     "Show my calendar for the next 3 days"):
            await self.say(text)
        self.account.get_calendars.assert_not_called()

    async def test_no_writes(self):
        c = self.host.llm_client
        c.parse_intent.return_value = c.adapter.validate_python(dict(action="create_calendar_event",
            calendar_name=None, title=None, start=None, end=None, description=None))
        await self.say("Schedule a meeting")
        await self.say("Personal")
        await self.say("Dinner")
        self.guard.return_value = NS(decision=GuardDecision.CONFIRM)
        await self.say("Tomorrow from 6 pm to 7 pm")
        self.assertIn("DRY RUN",await self.say("yes"))
        self.account.get_calendars.assert_not_called()

    async def test_combined(self):
        with patch("Taurus.unread_preview.inbox_read", return_value="Mock count") as read:
            self.assertEqual(await self.say("Do I have any unread emails?"),"Mock count")
            read.assert_called_once_with("count",1,"")
            await self.say("Show my calendar tomorrow")
            self.cal.search.assert_called_once()

    async def test_mail_disabled_calendar_only(self):
        c = self.host.llm_client
        c.parse_intent.return_value = c.adapter.validate_python(dict(action="get_unread_emails",limit=3))
        session = CalendarConversation.from_taurus(self.host, GuardDecision)
        self.assertIn("DRY RUN", await session.handle_command("Show my unread emails"))

    async def test_exact_reproduction_both_requests(self):
        self.host.llm_client.parse_intent.side_effect = AssertionError("Model should be skipped")
        for text in ("whats in my calendar for saturday", "whats in my calendar for the 26th"):
            with self.subTest(text=text):
                reply = await self.say(text)
                self.assertIn("Sat Dec 26, 2026", reply)
                self.assertEqual(self.guard.call_args.args[0].start_date, date(2026,12,26))
                self.assertEqual(self.guard.call_args.args[0].days, 1)
                kw = self.cal.search.call_args.kwargs
                self.assertEqual(kw["start"], datetime(2026,12,26,5,tzinfo=timezone.utc))
                self.assertEqual(kw["end"], datetime(2026,12,27,5,tzinfo=timezone.utc))

    async def test_calendar_rollovers(self):
        for today, word, expected in [
            ("2026-12-26", "Saturday", "2026-12-26"),
            ("2026-12-26", "next Saturday", "2027-01-02"),
            ("2026-12-27", "the 26th", "2027-01-26"),
            ("2027-02-01", "the 31st", "2027-03-31"),
            ("2028-02-20", "the 29th", "2028-02-29"),
            ("2026-12-31", "the 1st", "2027-01-01"),
        ]:
            with self.subTest(today=today, word=word):
                self.now = datetime.fromisoformat(today).replace(tzinfo=self.now.tzinfo)
                await self.say("What's on my calendar for " + word + "?")
                self.assertEqual(self.guard.call_args.args[0].start_date.isoformat(), expected)

    async def test_false_date_with_no_user_date(self):
        for bad in (date(6000,1,6),date(2601,2,26)):
            with patch.object(self.host.llm_client.resolver, "resolve", return_value=
                    TypeAdapter(TaurusAction).validate_python(dict(
                        action="get_calendar_events", start_date=bad, days=7))):
                await self.say("Show my calendar")
        self.guard.assert_not_called()
        self.account.get_calendars.assert_not_called()

    async def test_false_model_date_overridden_before_guard(self):
        self.model(calendar_name="Personal")
        with patch.object(self.host.llm_client.resolver, "resolve", return_value=
                TypeAdapter(TaurusAction).validate_python(dict(
                    action="get_calendar_events", calendar_name="Personal",
                    start_date=date(6000,1,6), days=7))):
            await self.say("Show my Personal calendar for Saturday")
        candidate = self.guard.call_args.args[0]
        self.assertEqual((candidate.start_date,candidate.days),(date(2026,12,26),1))

    async def test_ambiguous_or_invalid_day(self):
        for word in ("Saturday or Sunday","the 32nd","the 11st","Saturday morning",
                     "the 26th or the 27th","2026-02-30","the day after Saturday"):
            await self.say("Show my calendar for " + word)
        self.guard.assert_not_called()
        self.account.get_calendars.assert_not_called()

    async def test_confirmation_keeps_original_saturday(self):
        self.guard.return_value = NS(decision=GuardDecision.CONFIRM)
        self.assertIn("2026-12-26", await self.say("Show my calendar Saturday"))
        self.account.get_calendars.assert_not_called()
        self.now += timedelta(days=4)
        self.assertIn("Sat Dec 26, 2026", await self.say("yes"))
