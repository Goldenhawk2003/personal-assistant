"""Offline regression tests. Run from the project root with src on PYTHONPATH:
    poetry run python -m unittest discover -s tests -p test_preheat_followup.py -v

These tests use the project's Pydantic schemas and resolver. They never contact
llama.cpp, any appliances or email accounts.
"""
from datetime import timedelta
import unittest
from unittest.mock import Mock

from pydantic import TypeAdapter

from Taurus.conversation import ConversationState
from Taurus.intent import TaurusIntent
from Taurus.intent_resolver import IntentResolver
from Taurus.preheat_followup import preview_turn


class PreheatFollowupTests(unittest.TestCase):
    def setUp(self):
        self.state = ConversationState()
        self.client = Mock()
        self.client.adapter = TypeAdapter(TaurusIntent)
        self.client.resolver = IntentResolver()
        # Deliberately simulate the observed false positive for any fallback.
        self.client.parse_intent.return_value = self.client.adapter.validate_python(
            {"action": "preheat_oven", "temperature_f": 400}
        )

    def turn(self, text):
        return preview_turn(self.client, self.state, text)

    def assert_idle(self):
        self.assertIsNone(self.state.pending_intent)
        self.assertIsNone(self.state.pending_action)
        self.assertIsNone(self.state.created_at)

    def test_reply_and_correction_need_new_confirmation(self):
        self.turn("Preheat the oven")
        self.assertIsNone(self.state.pending_intent.temperature_f)
        self.assertIsNone(self.state.pending_action)
        self.assertIn("425°F", self.turn("425"))
        self.assertIsNone(self.state.pending_intent)
        self.assertEqual(self.state.pending_action.temperature_f, 425)
        self.assertIn("350°F", self.turn("Actually, make it 350 degrees"))
        self.assertEqual(self.state.pending_action.temperature_f, 350)
        self.assertEqual(self.turn("yes"), "DRY RUN: Would preheat to 350°F.")
        self.assert_idle()
        self.assertNotIn("DRY RUN", self.turn("yes"))
        self.client.parse_intent.assert_not_called()

    def test_hypothetical_while_waiting_for_number(self):
        self.turn("Preheat the oven")
        self.assertEqual(self.turn("What happens if I set it to 400?"), "No action.")
        self.assert_idle()
        self.client.parse_intent.assert_not_called()

    def test_misclassified_question_cannot_authorize_oven(self):
        self.turn("Preheat the oven")
        self.assertEqual(self.turn("Would 400 be too hot?"), "No action.")
        self.client.parse_intent.assert_called_once_with("Would 400 be too hot?")
        self.assert_idle()

    def test_question_invalidates_old_confirmation(self):
        self.turn("Preheat the oven to 425")
        self.turn("What if I set it to 400?")
        self.assert_idle()
        self.assertNotIn("DRY RUN", self.turn("yes"))

    def test_new_read_request_clears_context(self):
        self.turn("Preheat the oven")
        self.client.parse_intent.return_value = self.client.adapter.validate_python(
            {"action": "get_unread_emails", "limit": 10}
        )
        reply = self.turn("Show me my unread emails instead")
        self.assertIn("get_unread_emails", reply)
        self.assert_idle()
        self.assertNotIn("DRY RUN", self.turn("yes"))

    def test_cancel_before_or_after_supply(self):
        for command in ("preheat the oven", "preheat the oven to 425"):
            self.turn(command)
            self.assertEqual(self.turn("Actually, forget it"), "Cancelled.")
            self.assert_idle()

    def test_temperature_without_context(self):
        self.turn("425")
        self.assert_idle()
        self.turn("Make it 350 degrees")
        self.assert_idle()
        self.client.parse_intent.assert_not_called()

    def test_expired_question_and_confirmation(self):
        for command, reply in (("preheat the oven", "425"), ("preheat oven to 425", "yes")):
            self.turn(command)
            self.state.created_at -= timedelta(seconds=61)
            self.assertIn("expired", self.turn(reply))
            self.assert_idle()

    def test_bad_corrections_clear_pending_confirmation(self):
        for text in ("169", "551", "200°C", "400 for 20 minutes", "not 425", "425?"):
            with self.subTest(text=text):
                self.turn("preheat the oven to 425")
                self.turn(text)
                self.assert_idle()
                self.assertNotIn("DRY RUN", self.turn("confirm"))

    def test_yes_cannot_supply_a_temperature(self):
        self.turn("preheat oven")
        self.assertNotIn("DRY RUN", self.turn("yes"))
        self.assertIsNone(self.state.pending_action)
        self.assertIsNotNone(self.state.pending_intent)

    def test_initial_hypothetical_does_not_create_request(self):
        self.assertEqual(self.turn("What happens if I preheat the oven to 400?"), "No action.")
        self.assert_idle()

    def test_oven_synonyms(self):
        self.turn("Warm up the oven for me")
        self.assertIsNone(self.state.pending_intent.temperature_f)
        self.assertIn("375°F", self.turn("Get the oven ready at 375 degrees"))
        self.assertEqual(self.state.pending_action.temperature_f, 375)

    def test_movie_misclassified_as_stop_oven(self):
        self.client.parse_intent.return_value = self.client.adapter.validate_python(
            {"action": "stop_oven"}
        )
        self.assertEqual(self.turn("Pause the movie"), "No action.")
        self.assert_idle()

    def test_direct_request_and_units(self):
        for command, temp in (("Can you preheat the oven to 425°F?", 425),
                              ("heat up the oven to 170 F", 170),
                              ("Preheat my oven to 550 degrees Fahrenheit.", 550)):
            with self.subTest(command=command):
                self.assertIn("Confirm", self.turn(command))
                self.assertEqual(self.state.pending_action.temperature_f, temp)
                self.turn("cancel")


if __name__ == "__main__":
    unittest.main()
