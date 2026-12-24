"""Exercise Taurus.handle_command without constructing any device clients.

Requires the short mind.py edit in TAURUS_FOLLOW_UPS.md. The guard, model
responses and confirmation manager are scripted. No llama.cpp server required.
"""

from datetime import date, timedelta
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock

from pydantic import TypeAdapter
from requests.exceptions import ReadTimeout

from Taurus.action import TaurusAction
from Taurus.conversation import ConversationState
from Taurus.guarded_conversation import GuardedConversation
from Taurus.intent import TaurusIntent
from Taurus.intent_resolver import IntentResolver
from Taurus.mind import GuardDecision, Taurus


def decision(value, reason=""):
    return SimpleNamespace(decision=value, reason=reason)


class GuardedTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.guard = Mock()
        self.guard.evaluate.return_value = decision(GuardDecision.CONFIRM)
        self.manager = Mock()
        self.manager.is_confirmed.side_effect = lambda v: v in {"yes", "approve"}
        self.manager.is_cancelled.side_effect = lambda v: v in {"no", "cancel", "discard"}
        self.manager.describe.return_value = "Review this request. Confirm?"
        self.client = Mock()
        self.client.adapter = TypeAdapter(TaurusIntent)
        self.client.resolver = IntentResolver()
        self.client.parse.side_effect = AssertionError("Legacy .parse() was used")
        self.state = ConversationState()
        self.host = SimpleNamespace(
            llm_client=self.client, action_adapter=TypeAdapter(TaurusAction),
            conversation=self.state, confirmation=self.manager,
            action_guard=self.guard, execute=AsyncMock(),
        )

    async def say(self, text):
        # Call the actual method in mind.py on an isolated stand-in for its self.
        result = await Taurus.handle_command(self.host, text)
        self.assertIsInstance(getattr(self.host, "_command_session", None),
                              GuardedConversation, "Apply the mind.py changes first.")
        self.assertIs(self.host._command_session.state, self.state)
        self.host.execute.assert_not_called()
        return result

    def model(self, **data):
        self.client.parse_intent.return_value = self.client.adapter.validate_python(data)

    async def test_confirmation_rechecks_edited_action_once(self):
        await self.say("Preheat the oven")
        self.guard.evaluate.assert_not_called()
        self.assertIn("425", await self.say("425"))
        self.assertIn("350", await self.say("Actually, make it 350"))
        result = await self.say("approve")
        self.assertIn("DRY RUN: Confirmed", result)
        self.assertIn("350", result)
        self.assertNotIn("425", result)
        self.assertNotIn("DRY RUN", await self.say("yes"))
        self.assertIsNone(self.state.pending_action)
        self.assertEqual([call.args[0].temperature_f
                          for call in self.guard.evaluate.call_args_list], [425, 350, 350])
        self.assertEqual(self.manager.describe.call_count, 2)
        self.client.parse_intent.assert_not_called()

    async def test_allow_is_only_a_preview(self):
        self.model(action="get_unread_emails", limit=5)
        self.guard.evaluate.return_value = decision(GuardDecision.ALLOW)
        message = await self.say("Show the last five unread emails")
        self.assertIn("DRY RUN: Would execute", message)
        self.assertEqual(self.guard.evaluate.call_args.args[0].limit, 5)
        self.assertIsNone(self.state.pending_action)
        self.manager.describe.assert_not_called()

    async def test_denial_on_correction_discards_previous_proposal(self):
        await self.say("Preheat the oven to 350")
        self.guard.evaluate.return_value = decision(GuardDecision.REJECT, "Denied by guard")
        self.assertEqual(await self.say("Make it 425"), "Denied by guard")
        self.assertIsNone(self.state.pending_action)
        self.assertNotIn("DRY RUN", await self.say("yes"))

    async def test_guard_can_revoke_before_confirmation(self):
        await self.say("Preheat the oven to 350")
        self.guard.evaluate.return_value = decision(GuardDecision.REJECT, "Policy changed")
        self.assertEqual(await self.say("yes"), "Policy changed")
        self.assertIsNone(self.state.pending_action)
        self.assertNotIn("DRY RUN", await self.say("approve"))

    async def test_edited_draft_requires_another_review(self):
        await self.say("Preheat the oven to 350")
        changed = self.state.pending_action.model_copy(update={"temperature_f": 400})
        self.state.set_pending_action(changed)
        self.assertIn("changed", await self.say("yes"))
        self.assertIsNone(self.state.pending_action)

    async def test_deny_unrecognized_decision(self):
        self.guard.evaluate.return_value = decision("unknown")
        self.assertIn("rejected", await self.say("Preheat the oven to 350"))
        self.assertIsNone(self.state.pending_action)

    async def test_cancellation_and_timeout(self):
        await self.say("Preheat the oven to 350")
        self.assertIn("cancel", (await self.say("discard")).lower())
        self.assertIsNone(self.state.pending_action)
        await self.say("Preheat the oven to 425")
        self.state.created_at -= timedelta(seconds=61)
        self.assertIn("expired", await self.say("approve"))
        self.assertIsNone(self.state.pending_action)
        self.assertEqual(self.guard.evaluate.call_count, 2)

    async def test_non_actions_never_reach_guard(self):
        await self.say("What happens if I set it to 400?")
        await self.say("Do not preheat the oven")
        self.model(action="stop_oven")
        await self.say("Don't pause the movie")
        await self.say("Hold the film for a moment")
        self.model(action="unsupported")
        await self.say("Order a pizza")
        self.guard.evaluate.assert_not_called()
        self.assertIsNone(self.state.pending_action)

    async def test_pause_overrides_wrong_model_and_clears_old_confirmation(self):
        await self.say("Preheat the oven to 400")
        self.model(action="stop_oven")
        self.guard.evaluate.return_value = decision(GuardDecision.ALLOW)
        result = await self.say("Pause the movie")
        action = self.guard.evaluate.call_args.args[0]
        self.assertEqual((action.action, action.command), ("media_control", "pause"))
        self.assertIn('"command":"pause"', result)
        self.client.parse_intent.assert_not_called()
        self.assertIsNone(self.state.pending_action)
        self.assertNotIn("DRY RUN", await self.say("yes"))

    async def test_pause_respects_guard_denial(self):
        self.guard.evaluate.return_value = decision(GuardDecision.REJECT, "Playback denied")
        self.assertEqual(await self.say("Could you please pause the film?"), "Playback denied")
        self.guard.evaluate.assert_called_once()
        self.client.parse_intent.assert_not_called()

    async def test_tomorrow_is_a_day_not_a_rolling_window(self):
        await self.say("")
        self.host._command_session.today = lambda: date(2026, 12, 22)
        self.model(action="get_calendar_events", calendar_name=None, days=1)
        self.guard.evaluate.return_value = decision(GuardDecision.ALLOW)
        result = await self.say("What's on my calendar tomorrow?")
        action = self.guard.evaluate.call_args.args[0]
        self.assertEqual(action.start_date, date(2026, 12, 23))
        self.assertEqual(action.days, 1)
        self.assertIn('"start_date":"2026-12-23"', result)

    async def test_rolling_calendar_read_stays_rolling(self):
        self.model(action="get_calendar_events", calendar_name=None, days=3)
        self.guard.evaluate.return_value = decision(GuardDecision.ALLOW)
        result = await self.say("Show me my calendar for the next 3 days")
        action = self.guard.evaluate.call_args.args[0]
        self.assertIsNone(action.start_date)
        self.assertEqual(action.days, 3)
        self.assertNotIn("start_date", result)

    async def test_guard_controls_other_actions_too(self):
        self.model(action="turn_off_tv")
        self.assertIn("Confirm?", await self.say("Turn off the TV"))
        self.assertEqual(self.state.pending_action.action, "turn_off_tv")
        self.assertIn("turn_off_tv", await self.say("approve"))

    async def test_email_edits_use_final_draft(self):
        self.model(action="send_email", recipient_email=None, subject=None, body=None,
                   attachment_paths=None)
        await self.say("Send an email")
        await self.say("alex@example.com")
        await self.say("Dinner")
        self.guard.evaluate.assert_not_called()
        await self.say("How about 7?")
        message = await self.say("Change the subject to Dinner plans")
        self.assertIn("Dinner plans", message)
        self.assertIn("How about 7?", message)
        self.assertIn("alex@example.com", message)
        await self.say("yes")
        self.assertEqual(self.guard.evaluate.call_args.args[0].subject, "Dinner plans")
        self.client.parse_intent.assert_called_once()

    async def test_topic_switch_revokes_pending_action(self):
        await self.say("Preheat the oven to 425")
        self.model(action="get_unread_emails", limit=10)
        self.guard.evaluate.return_value = decision(GuardDecision.ALLOW)
        reply = await self.say("Show me my unread emails instead")
        self.assertIn("get_unread_emails", reply)
        self.assertNotIn("DRY RUN", await self.say("yes"))
        self.assertIsNone(self.state.pending_action)

    async def test_model_timeout_clears_previous_draft(self):
        await self.say("Preheat the oven to 425")
        self.client.parse_intent.side_effect = ReadTimeout()
        self.assertIn("cleared", await self.say("Show me my unread emails"))
        self.assertIsNone(self.state.pending_action)
        self.assertNotIn("DRY RUN", await self.say("yes"))

    async def test_calendar_day_survives_between_calls(self):
        self.model(action="create_calendar_event", title=None, calendar_name=None,
                   start=None, end=None, description=None)
        await self.say("Schedule a meeting for tomorrow")
        session = self.host._command_session
        await self.say("my personal")
        await self.say("MS error handling")
        await self.say("from 2pm to 3:30 om")
        self.guard.evaluate.assert_not_called()
        message = await self.say("from 2pm to 3:30pm")
        self.assertIs(session, self.host._command_session)
        self.assertIn("MS error handling", message)
        self.assertIn("15:30", message)
        self.assertIsNotNone(self.state.pending_action)
        self.assertEqual(self.state.pending_action.calendar_name, "Personal")
        self.client.parse_intent.assert_called_once()


if __name__ == "__main__":
    unittest.main()
