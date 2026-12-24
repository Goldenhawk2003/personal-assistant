"""Dry-run conversation tests. Use the project schemas with a scripted LLM."""

from datetime import date, datetime, timedelta
import unittest
from unittest.mock import Mock

from pydantic import TypeAdapter

from Taurus.conversation import ConversationState
from Taurus.follow_up_resolver import FollowUpResolver
from Taurus.intent import TaurusIntent
from Taurus.intent_resolver import IntentResolver


class ConversationTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.client.adapter = TypeAdapter(TaurusIntent)
        self.client.resolver = IntentResolver()
        self.state = ConversationState()
        self.session = FollowUpResolver(
            self.client, self.state, today=lambda: date(2030, 5, 1)
        )

    def model(self, action, **kwargs):
        self.client.parse_intent.return_value = self.client.adapter.validate_python(
            {"action": action, **kwargs}
        )

    def turn(self, text, expected):
        result = self.session.handle(text)
        self.assertEqual(result.kind, expected, (text, result))
        self.assertFalse(self.state.pending_action and self.state.pending_intent)
        return result

    def idle(self):
        self.assertIsNone(self.state.pending_action)
        self.assertIsNone(self.state.pending_intent)
        self.assertIsNone(self.state.created_at)

    def start_mail(self):
        self.model("send_email", recipient_email=None, subject=None,
                   body=None, attachment_paths=None)
        self.turn("Send an email", "clarification")

    def start_event(self):
        self.model("create_calendar_event", calendar_name=None, title=None,
                   start=None, end=None, description=None)
        self.turn("Schedule a meeting", "clarification")
        self.turn("Personal", "clarification")
        self.turn("Project review", "clarification")

    def test_correction_and_one_time_confirmation(self):
        self.turn("Please preheat the oven", "clarification")
        self.turn("425", "confirm")
        self.turn("Actually, make it 350 degrees", "confirm")
        self.assertEqual(self.state.pending_action.temperature_f, 350)
        self.assertIn("350°F", self.turn("yes", "confirmed").message)
        self.idle()
        self.turn("yes", "no_action")
        self.client.parse_intent.assert_not_called()

    def test_hypothetical_clears_proposal(self):
        self.turn("Preheat oven to 425", "confirm")
        self.turn("What happens if I set it to 400?", "question")
        self.idle()
        self.turn("yes", "no_action")
        self.client.parse_intent.assert_not_called()

    def test_hypothetical_does_not_fill_a_temperature(self):
        self.turn("Warm up the oven for me", "clarification")
        self.turn("Would 400 be too hot?", "question")
        self.idle()

    def test_false_model_preheat(self):
        self.model("preheat_oven", temperature_f=400)
        self.turn("Explain cooking temperatures", "no_action")
        self.idle()

    def test_pause_is_never_oven_stop(self):
        self.model("stop_oven")
        response = self.turn("Pause the movie", "preview")
        self.assertEqual(response.operation, "media_control")
        self.assertIn('"command":"pause"', response.message)
        self.client.parse_intent.assert_not_called()
        self.idle()
        self.turn("Stop heating the oven", "confirm")
        self.turn("cancel", "cancelled")
        self.idle()

    def test_pause_requires_a_direct_request(self):
        self.model("stop_oven")
        for text in ("Don't pause the movie", "I already paused the movie",
                     "Pause the movie and preheat the oven", "Hold the film for a moment"):
            with self.subTest(text=text):
                self.turn(text, "no_action")
                self.idle()
        self.turn("What if I pause the movie?", "question")
        self.idle()

    def test_calendar_single_day_with_named_calendar(self):
        self.model("get_calendar_events", calendar_name="Personal", days=7)
        for label, expected in (("today", "2030-05-01"), ("tomorrow", "2030-05-02"),
                                ("2030-12-31", "2030-12-31")):
            with self.subTest(label=label):
                result = self.turn(f"Show my personal calendar for {label}", "preview")
                self.assertIn('"calendar_name":"Personal"', result.message)
                self.assertIn(f'"start_date":"{expected}"', result.message)
                self.assertIn('"days":1', result.message)

    def test_calendar_read_does_not_guess_ambiguous_days(self):
        self.model("get_calendar_events", days=1)
        for phrase in ("today or tomorrow", "the day after tomorrow",
                       "the next three days starting tomorrow", "tomorrow morning"):
            with self.subTest(phrase=phrase):
                self.turn("Show my calendar for " + phrase, "clarification")
                self.idle()

    def test_bare_numbers_without_context(self):
        for text in ("425", "Make it 350", "425°F", "7"):
            self.turn(text, "no_action")
            self.idle()
        self.client.parse_intent.assert_not_called()

    def test_bad_correction_invalidates_old_temperature(self):
        for text in ("169", "551", "200°C", "425?", "350 for 10 minutes"):
            with self.subTest(text=text):
                self.turn("Get the oven ready at 375 degrees", "confirm")
                self.turn(text, "invalid")
                self.idle()
                self.turn("yes", "no_action")

    def test_confirmation_cannot_supply_missing_temperature(self):
        self.turn("Preheat the oven", "clarification")
        self.turn("yes", "no_action")
        self.assertIsNone(self.state.pending_action)
        self.assertIsNone(self.state.pending_intent.temperature_f)

    def test_topic_switch_from_confirmation(self):
        self.turn("Preheat the oven to 425°F", "confirm")
        self.model("get_unread_emails", limit=5)
        result = self.turn("Show me my last five unread emails instead", "preview")
        self.assertEqual(result.operation, "get_unread_emails")
        self.idle()
        self.turn("confirm", "no_action")

    def test_timeout_clears_both_states(self):
        for command, response in (("preheat oven", "425"), ("preheat oven to 425", "yes")):
            self.session.handle(command)
            self.state.created_at -= timedelta(seconds=61)
            self.turn(response, "expired")
            self.idle()

    def test_mail_progress_and_subject_edit(self):
        self.start_mail()
        self.turn("alex@example.com", "clarification")
        self.turn("Dinner", "clarification")
        self.turn("How about 7?", "confirm")
        result = self.turn("Change the subject to Dinner tomorrow", "confirm")
        draft = self.state.pending_action
        self.assertEqual(draft.recipient_email, "alex@example.com")
        self.assertEqual(draft.subject, "Dinner tomorrow")
        self.assertEqual(draft.body, "How about 7?")
        self.assertIn("Dinner tomorrow", result.message)
        self.turn("yes", "confirmed")
        self.idle()
        self.client.parse_intent.assert_called_once_with("Send an email")

    def test_bad_recipient_and_cancellation(self):
        self.start_mail()
        self.turn("not an address", "clarification")
        self.assertIsNone(self.state.pending_intent.recipient_email)
        self.turn("Actually, forget it", "cancelled")
        self.idle()

    def test_labeled_literal_text(self):
        self.start_mail()
        self.turn("alex@example.com", "clarification")
        self.turn("subject: Cancel", "clarification")
        self.turn("body: Preheat the oven to 425", "confirm")
        self.assertEqual(self.state.pending_action.action, "send_email")
        self.assertEqual(self.state.pending_action.subject, "Cancel")
        self.assertEqual(self.state.pending_action.body, "Preheat the oven to 425")

    def test_dont_inherit_invented_fields(self):
        self.model("send_email", recipient_email="fake@example.com",
                   subject="Test", body="Generated", attachment_paths=None)
        self.turn("Send an email", "clarification")
        draft = self.state.pending_intent
        self.assertIsNone(draft.recipient_email)
        self.assertIsNone(draft.subject)
        self.assertIsNone(draft.body)

    def test_preserve_supplied_recipient(self):
        self.model("send_email", recipient_email="alex@example.com",
                   subject=None, body=None, attachment_paths=None)
        result = self.turn("Send an email to alex@example.com", "clarification")
        self.assertIn("subject", result.message)

    def test_invalid_recipient_edit_revokes_old_confirmation(self):
        self.start_mail()
        self.turn("alex@example.com", "clarification")
        self.turn("Notes", "clarification")
        self.turn("See you Friday!", "confirm")
        self.turn("recipient: oops", "clarification")
        self.turn("yes", "no_action")
        self.assertIsNone(self.state.pending_action)
        self.assertEqual(self.state.pending_intent.body, "See you Friday!")

    def test_switch_while_collecting_subject(self):
        self.start_mail()
        self.turn("alex@example.com", "clarification")
        self.model("get_calendar_events", days=7, calendar_name=None)
        self.turn("What does my calendar look like?", "preview")
        self.idle()

    def test_calendar_uses_local_dates_and_no_invented_duration(self):
        self.start_event()
        self.turn("tomorrow at 2 pm", "clarification")
        self.turn("1 pm", "clarification")
        self.assertIsNone(self.state.pending_action)
        self.turn("3 pm", "confirm")
        event = self.state.pending_action
        self.assertEqual(event.start, datetime(2030, 5, 2, 14))
        self.assertEqual(event.end, datetime(2030, 5, 2, 15))
        self.assertEqual(event.title, "Project review")
        self.assertEqual(event.calendar_name, "Personal")
        self.turn("title: Budget review", "confirm")
        self.assertEqual(self.state.pending_action.end, event.end)
        self.turn("start: tomorrow at 4 pm", "clarification")
        self.assertIsNone(self.state.pending_action)
        self.turn("5 pm", "confirm")
        self.assertEqual(self.state.pending_action.end.hour, 17)
        self.turn("confirm", "confirmed")
        self.idle()

    def test_calendar_refuses_ambiguous_or_invalid_start(self):
        self.start_event()
        for text in ("May", "2 pm", "2030-02-30 14:30", "tomorrow at 2"):
            self.turn(text, "clarification")
            self.assertIsNone(self.state.pending_intent.start)
        self.turn("2030-05-04 22:00", "clarification")
        self.turn("2030-05-05 01:00", "confirm")
        self.assertEqual(self.state.pending_action.end.day, 5)

    def test_explicit_switch_overrides_free_text(self):
        self.start_mail()
        self.turn("alex@example.com", "clarification")
        self.model("turn_off_tv")
        self.turn("new request: turn off the TV", "preview")
        self.idle()

    def dated_draft(self, request="swchedule a meeting for tomorrow"):
        # Reproduce the user's model output: the operation is known, but the
        # calendar name, title and exact datetimes are still missing.
        self.model("create_calendar_event", calendar_name=None, title=None,
                   start=None, end=None, description=None)
        self.turn(request, "clarification")
        self.turn("my personal", "clarification")
        return self.turn("MS error handling", "clarification")

    def test_date_survives_bad_time_and_retry(self):
        prompt = self.dated_draft()
        self.assertIn("2030-05-02", prompt.message)
        retry = self.turn("from 2pm to 3:30 om", "clarification")
        self.assertIn("2030-05-02", retry.message)
        self.assertIsNone(self.state.pending_action)
        self.turn("from 2pm to 3:30pm", "confirm")
        event = self.state.pending_action
        self.assertEqual(event.title, "MS error handling")
        self.assertEqual(event.calendar_name, "Personal")
        self.assertEqual(event.start, datetime(2030, 5, 2, 14))
        self.assertEqual(event.end, datetime(2030, 5, 2, 15, 30))
        self.client.parse_intent.assert_called_once_with("swchedule a meeting for tomorrow")

    def test_spaced_and_unspaced_times_use_the_earlier_date(self):
        for value in ("from 2 pm to 3:30 pm", "from 2pm to 3:30pm",
                      "2 PM to 3:30 PM", "14:00 until 15:30"):
            with self.subTest(value=value):
                self.dated_draft()
                self.turn(value, "confirm")
                event = self.state.pending_action
                self.assertEqual(event.start, datetime(2030, 5, 2, 14))
                self.assertEqual(event.end, datetime(2030, 5, 2, 15, 30))
                self.turn("cancel", "cancelled")

    def test_date_then_separate_start_and_end_times(self):
        self.dated_draft("Schedule a meeting for 2030-05-09")
        self.turn("at 2 pm", "clarification")
        self.turn("3:30pm", "confirm")
        self.assertEqual(self.state.pending_action.start, datetime(2030, 5, 9, 14))
        self.assertEqual(self.state.pending_action.end, datetime(2030, 5, 9, 15, 30))

    def test_date_can_arrive_after_the_title(self):
        self.start_event()
        prompt = self.turn("tomorrow", "clarification")
        self.assertIn("2030-05-02", prompt.message)
        self.turn("from 2pm to 3:30pm", "confirm")
        self.assertEqual(self.state.pending_action.start, datetime(2030, 5, 2, 14))

    def test_date_is_fixed_even_if_midnight_passes(self):
        self.dated_draft()
        self.session.today = lambda: date(2030, 5, 2)
        self.turn("from 2pm to 3:30pm", "confirm")
        self.assertEqual(self.state.pending_action.start, datetime(2030, 5, 2, 14))

    def test_explicit_day_overrides_earlier_day(self):
        self.dated_draft()
        self.turn("today from 2pm to 3:30pm", "confirm")
        self.assertEqual(self.state.pending_action.start, datetime(2030, 5, 1, 14))
        self.turn("from 4pm to 5pm", "confirm")
        self.assertEqual(self.state.pending_action.start, datetime(2030, 5, 1, 16))

    def test_new_draft_cannot_reuse_previous_calendar_date(self):
        for interruption in ("cancel", "expiry", "different command", "new event", "yes"):
            with self.subTest(interruption=interruption):
                self.dated_draft()
                if interruption == "expiry":
                    self.state.created_at -= timedelta(seconds=61)
                    self.turn("from 2pm to 3:30pm", "expired")
                elif interruption == "different command":
                    self.model("get_unread_emails", limit=5)
                    self.turn("Show me my unread emails instead", "preview")
                elif interruption == "yes":
                    self.turn("from 2pm to 3:30pm", "confirm")
                    self.turn("yes", "confirmed")
                elif interruption == "cancel":
                    self.turn("cancel", "cancelled")
                # "new event" deliberately starts with an existing draft.
                self.start_event()
                self.turn("from 2pm to 3:30pm", "clarification")
                self.assertIsNone(self.state.pending_action)
                self.assertIsNone(self.state.pending_intent.start)
                self.turn("cancel", "cancelled")

    def test_unresolved_day_does_not_default_to_today(self):
        self.dated_draft("Schedule a meeting today or tomorrow")
        self.turn("from 2pm to 3:30pm", "clarification")
        self.assertIsNone(self.state.pending_intent.start)

    def test_date_does_not_leak_to_another_session(self):
        self.dated_draft()
        second = FollowUpResolver(self.client, today=lambda: date(2030, 5, 1))
        for line in ("Schedule a meeting", "Work", "Review", "from 2pm to 3:30pm"):
            self.assertEqual(second.handle(line).kind, "clarification")
        self.assertIsNone(second.state.pending_action)
        self.turn("from 2pm to 3:30pm", "confirm")
        self.assertEqual(self.state.pending_action.start, datetime(2030, 5, 2, 14))

    def test_event_range_fills_both_fields(self):
        self.start_event()
        self.turn("Tomorrow from 2 pm to 3:30 pm", "confirm")
        self.assertEqual(self.state.pending_action.start, datetime(2030, 5, 2, 14))
        self.assertEqual(self.state.pending_action.end, datetime(2030, 5, 2, 15, 30))
        self.turn("Today from 15:00 until 16:30", "confirm")
        self.assertEqual(self.state.pending_action.start, datetime(2030, 5, 1, 15))

    def test_calendar_rejects_invented_dates(self):
        self.model("create_calendar_event", calendar_name="Personal", title="Meeting",
                   start="2023-11-12T13:00:00", end="2023-11-12T15:00:00", description=None)
        self.turn("Schedule a meeting", "clarification")
        draft = self.state.pending_intent
        self.assertIsNone(draft.title)
        self.assertIsNone(draft.start)
        self.assertIsNone(draft.end)

    def test_range_in_first_message_preserved(self):
        self.model("create_calendar_event", calendar_name=None, title=None,
                   start=None, end=None, description=None)
        self.turn("Schedule a meeting tomorrow from 2 pm to 3 pm", "clarification")
        self.turn("Work", "clarification")
        self.turn("Design review", "confirm")
        self.assertEqual(self.state.pending_action.end, datetime(2030, 5, 2, 15))

    def test_does_not_guess_am_or_pm_in_range(self):
        self.start_event()
        self.turn("tomorrow from 2 to 3 pm", "clarification")
        self.assertIsNone(self.state.pending_action)

    def test_no_action_and_unsupported_are_not_confirmable(self):
        for name in ("no_action", "unsupported"):
            self.model(name)
            self.turn("Order pizza", name)
            self.idle()

    def test_new_email_does_not_reuse_last_recipient(self):
        self.start_mail()
        self.turn("alex@example.com", "clarification")
        self.turn("Dinner", "clarification")
        self.turn("How about 7?", "confirm")
        self.turn("new request: send an email", "clarification")
        self.assertIsNone(self.state.pending_intent.recipient_email)
        self.assertIsNone(self.state.pending_intent.subject)
        self.assertIsNone(self.state.pending_intent.body)
        self.turn("yes", "no_action")

    def test_sessions_are_independent(self):
        self.turn("preheat oven to 425", "confirm")
        other = FollowUpResolver(self.client)
        self.assertEqual(other.handle("yes").kind, "no_action")
        self.assertIsNotNone(self.state.pending_action)

    def test_failed_topic_switch_cannot_leave_stale_approval(self):
        self.turn("Preheat the oven to 425", "confirm")
        self.client.parse_intent.side_effect = TimeoutError("offline")
        with self.assertRaises(TimeoutError):
            self.session.handle("Show my calendar")
        self.idle()
        self.turn("yes", "no_action")


if __name__ == "__main__":
    unittest.main()
