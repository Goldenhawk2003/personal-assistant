"""Simulated Gmail and local model. No real requests."""
import unittest
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pydantic import TypeAdapter
from Taurus.action import TaurusAction
from Taurus.conversation import ConversationState
from Taurus.intent import TaurusIntent
from Taurus.intent_resolver import IntentResolver
from Taurus.mind import GuardDecision
from Taurus.unread_preview import InboxConversation, UnreadConversation, inbox_read


class InboxTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.client = Mock()
        self.client.adapter = TypeAdapter(TaurusIntent)
        self.client.resolver = IntentResolver()
        self.guard = Mock()
        self.guard.evaluate.return_value = SimpleNamespace(decision=GuardDecision.ALLOW)
        self.host = SimpleNamespace(
            llm_client=self.client, conversation=ConversationState(),
            action_adapter=TypeAdapter(TaurusAction), action_guard=self.guard,
            confirmation=SimpleNamespace(is_cancelled=lambda s:s=="cancel",
                is_confirmed=lambda s:s=="yes", describe=lambda a:"Confirm?"),
            execute=Mock(side_effect=AssertionError("No execution expected")),
        )
        self.say = InboxConversation.from_taurus(self.host, GuardDecision).handle_command
        for mocker in (patch.dict("os.environ", {"JARVIS_GMAIL_ADDRESS":"local@example.org",
                                                "JARVIS_GMAIL_APP_PASSWORD":"mock"}),
                       patch("Taurus.unread_preview.imaplib.IMAP4_SSL")):
            self.connect = mocker.start()
            self.addCleanup(mocker.stop)
        self.box = self.connect.return_value.__enter__.return_value
        self.box.select.return_value = ("OK", [b"5"])
        self.box.uid.return_value = ("OK", [b"3 8 12"])

    def tearDown(self):
        self.host.execute.assert_not_called()

    def model(self, name, **fields):
        self.client.parse_intent.return_value = self.client.adapter.validate_python(
            dict(action=name, **fields))

    async def test_count_never_fetches_headers(self):
        for prompt in ("Do I have any unread emails?", "How many unread messages do I have?"):
            self.assertIn("3 unread messages", await self.say(prompt))
            self.box.uid.assert_called_once_with("SEARCH", None, "UNSEEN")
            self.assertIn("nothing", await self.say("yes"))
            self.connect.reset_mock()
        self.client.parse_intent.assert_not_called()

    async def test_no_unread_or_one_unread(self):
        self.box.uid.return_value = ("OK", [b""])
        self.assertIn("No unread", inbox_read("count", 1))
        self.box.uid.return_value = ("OK", [b"100"])
        self.assertIn("1 unread message in", inbox_read("count", 1))

    async def test_recent_headers(self):
        self.model("get_latest_emails", limit=1)
        self.box.uid.side_effect = [("OK", [b"1 15 3"]), ("OK", [(b"x", b"Subject: Sample\r\n")])]
        self.assertIn("Sample", await self.say("Show my last email"))
        self.box.select.assert_called_once_with("INBOX", readonly=True)
        self.assertEqual(self.box.uid.call_args_list[0].args, ("SEARCH", None, "ALL"))
        self.assertEqual(self.box.uid.call_args_list[1].args,
                         ("FETCH", b"15", "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])"))
        self.assertEqual(self.box.uid.call_count, 2)
        self.client.parse_intent.assert_called_once()

    async def test_sender_uses_only_from(self):
        self.model("search_emails", query="from:linkedin", limit=3)
        self.box.uid.return_value = ("OK", [b""])
        self.assertIn("No inbox messages", await self.say("Find emails from LinkedIn"))
        self.assertIn("nothing", await self.say("yes"))
        self.box.uid.assert_called_once_with("SEARCH", None, "FROM", '"LinkedIn"')

    async def test_mismatched_sender_never_broadens(self):
        for name, fields in (("search_emails", {"query":"from:Somebody"}),
                             ("search_emails", {"query":"subject:LinkedIn"}),
                             ("get_latest_emails", {}), ("get_unread_emails", {})):
            self.model(name, limit=5, **fields)
            await self.say("Find emails from LinkedIn")
            self.assertIsNone(self.host.conversation.pending_action)
            self.assertIn("nothing", await self.say("yes"))
        self.connect.assert_not_called()

    async def test_quoted_sender(self):
        self.model("search_emails", query='from:"Canada Life"', limit=5)
        self.box.uid.return_value = ("OK", [b""])
        await self.say("Find emails from Canada Life")
        self.box.uid.assert_called_once_with("SEARCH", None, "FROM", '"Canada Life"')

    async def test_unsupported_search_and_control_characters(self):
        self.model("search_emails", query="subject:invoice", limit=5)
        self.assertIn("sender", await self.say("Find emails about invoices"))
        with self.assertRaises(ValueError):
            inbox_read("sender", 1, "a\r\nb")
        self.connect.assert_not_called()

    async def test_existing_unread_mode_stays_narrow(self):
        old = UnreadConversation.from_taurus(self.host, GuardDecision)
        self.model("get_latest_emails", limit=3)
        self.assertIn("DRY RUN", await old.handle_command("Show my last 3 emails"))
        self.model("search_emails", query="from:RBC", limit=3)
        self.assertIn("DRY RUN", await old.handle_command("Find emails from RBC"))
        self.connect.assert_not_called()

    async def test_switch_cancel_expire_and_revoke(self):
        self.guard.evaluate.return_value = SimpleNamespace(decision=GuardDecision.CONFIRM)
        self.model("get_latest_emails", limit=2)
        await self.say("Do I have any unread emails?")
        await self.say("Show my latest two emails")
        await self.say("cancel")
        await self.say("yes")
        await self.say("Show my latest two emails")
        self.host.conversation.created_at -= timedelta(seconds=80)
        self.assertIn("expired", await self.say("yes"))
        await self.say("Do I have any unread emails?")
        self.guard.evaluate.return_value = SimpleNamespace(decision=GuardDecision.REJECT,
                                                          reason="Access revoked")
        self.assertEqual(await self.say("yes"), "Access revoked")
        self.connect.assert_not_called()

    async def test_new_request_replaces_count(self):
        self.guard.evaluate.return_value = SimpleNamespace(decision=GuardDecision.CONFIRM)
        self.model("search_emails", query="from:RBC", limit=2)
        await self.say("Do I have any unread emails?")
        await self.say("Find emails from RBC")
        self.box.uid.return_value = ("OK", [b""])
        await self.say("yes")
        self.box.uid.assert_called_once_with("SEARCH", None, "FROM", '"RBC"')

    async def test_other_actions_stay_dry(self):
        self.guard.evaluate.return_value = SimpleNamespace(decision=GuardDecision.CONFIRM)
        await self.say("Do I have any unread emails?")
        await self.say("Preheat the oven to 350")
        self.assertIn("DRY RUN", await self.say("yes"))
        self.connect.assert_not_called()

    async def test_direct_subject_search(self):
        self.box.uid.return_value = ("OK", [b""])
        for phrase in ('Look for mails with Dinner plans in the subject',
                       'Find emails with "Dinner plans" in the subject line.',
                       'Show me emails where the subject contains Dinner plans',
                       'Search emails with subject: Dinner plans'):
            with self.subTest(phrase=phrase):
                self.box.reset_mock()
                result = await self.say(phrase)
                self.assertIn("No inbox messages", result)
                self.box.uid.assert_called_once_with("SEARCH", None, "SUBJECT", '"Dinner plans"')
                self.assertEqual(self.guard.evaluate.call_args.args[0].query, "subject:Dinner plans")
                self.assertIsNone(self.host.conversation.pending_action)
        self.client.parse_intent.assert_not_called()

    async def test_filter_not_broadened(self):
        self.model("get_latest_emails", limit=3)
        for text in ("Show me my unread emails", "Find emails about invoices",
                     "Show me messages without a subject", "What time is it?"):
            await self.say(text)
        self.connect.assert_not_called()

    async def test_confirm_subject_once(self):
        self.guard.evaluate.return_value = SimpleNamespace(decision=GuardDecision.CONFIRM)
        self.box.uid.return_value = ("OK", [b""])
        self.assertIn("invoice", await self.say("Find emails with invoice in the subject"))
        self.connect.assert_not_called()
        self.assertIn("No inbox messages", await self.say("yes"))
        self.assertIn("nothing", await self.say("yes"))
        self.box.uid.assert_called_once_with("SEARCH", None, "SUBJECT", '"invoice"')
        self.assertEqual(self.guard.evaluate.call_count, 2)

    async def test_denied_subject_and_unknown_decision(self):
        for decision in (GuardDecision.REJECT, "unknown"):
            self.guard.evaluate.return_value = SimpleNamespace(decision=decision, reason="Denied")
            await self.say("Find emails with invoice in the subject")
            self.assertIsNone(self.host.conversation.pending_action)
        self.connect.assert_not_called()

    async def test_immediate_read_consumes_old_oven_draft(self):
        self.guard.evaluate.return_value = SimpleNamespace(decision=GuardDecision.CONFIRM)
        await self.say("Preheat the oven to 400")
        self.assertIsNotNone(self.host.conversation.pending_action)
        self.guard.evaluate.return_value = SimpleNamespace(decision=GuardDecision.ALLOW)
        self.assertIn("3 unread messages", await self.say("Do I have any unread emails?"))
        self.assertIsNone(self.host.conversation.pending_action)
        self.assertIn("nothing", await self.say("yes"))
        self.box.uid.assert_called_once_with("SEARCH", None, "UNSEEN")

    async def test_subject_negation_and_invalid_search(self):
        await self.say("Don't look for mails with invoice in the subject")
        await self.say("Find emails with " + "X" * 129 + " in the subject")
        self.connect.assert_not_called()

    async def test_failed_immediate_read_has_no_pending_retry(self):
        self.connect.side_effect = TimeoutError()
        self.assertIn("failed", await self.say("Do I have any unread emails?"))
        self.assertIn("nothing", await self.say("yes"))
        self.connect.assert_called_once()
