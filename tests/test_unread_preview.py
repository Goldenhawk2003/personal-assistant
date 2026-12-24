"""Offline tests. No credentials, Qwen server or device connections required."""
from datetime import timedelta
import imaplib
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from pydantic import TypeAdapter

from Taurus.action import TaurusAction
from Taurus.conversation import ConversationState
from Taurus.guarded_conversation import GuardedConversation
from Taurus.intent import TaurusIntent
from Taurus.intent_resolver import IntentResolver
from Taurus.mind import GuardDecision
from Taurus.unread_preview import UnreadConversation, unread_headers


class SessionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.reader = Mock(return_value="Example sender")
        self.guard = Mock()
        self.guard.evaluate.return_value = SimpleNamespace(decision=GuardDecision.ALLOW)
        self.client = Mock()
        self.client.adapter = TypeAdapter(TaurusIntent)
        self.client.resolver = IntentResolver()
        self.model("get_unread_emails", limit=3)
        self.host = SimpleNamespace(
            llm_client=self.client, conversation=ConversationState(),
            action_adapter=TypeAdapter(TaurusAction), action_guard=self.guard,
            confirmation=SimpleNamespace(is_cancelled=lambda t: t == "cancel",
                is_confirmed=lambda t: t == "yes", describe=lambda a: "Confirm?"),
            execute=Mock(side_effect=AssertionError("General execution reached")),
        )
        self.session = UnreadConversation.from_taurus(self.host, GuardDecision)
        self.session._read_headers = self.reader
        self.say = self.session.handle_command

    def tearDown(self):
        self.host.execute.assert_not_called()

    def model(self, name, **kwargs):
        self.client.parse_intent.return_value = self.client.adapter.validate_python(
            {"action": name, **kwargs})

    async def test_explicit_confirmation_once(self):
        self.guard.evaluate.return_value = SimpleNamespace(decision=GuardDecision.CONFIRM)
        self.assertIn("up to 3", await self.say("Show my last three unread emails"))
        self.reader.assert_not_called()
        self.assertEqual(await self.say("yes"), "Example sender")
        self.assertIn("nothing", await self.say("yes"))
        self.reader.assert_called_once_with(3)
        self.assertEqual(self.guard.evaluate.call_count, 2)
        self.client.parse_intent.assert_called_once()

    async def test_allowed_read_needs_no_yes(self):
        self.assertEqual(await self.say("Show unread emails"), "Example sender")
        self.assertIsNone(self.host.conversation.pending_action)
        self.assertIn("nothing", await self.say("yes"))
        self.reader.assert_called_once_with(3)
        self.guard.evaluate.assert_called_once()

    async def test_dry_run_is_still_default_session(self):
        base = GuardedConversation.from_taurus(self.host, GuardDecision)
        self.assertIn("DRY RUN", await base.handle_command("Show unread emails"))
        self.assertIsNone(self.host.conversation.pending_action)
        self.reader.assert_not_called()

    async def test_cancel_and_expiry(self):
        self.guard.evaluate.return_value = SimpleNamespace(decision=GuardDecision.CONFIRM)
        await self.say("Unread emails")
        await self.say("cancel")
        await self.say("yes")
        await self.say("Unread emails")
        self.host.conversation.created_at -= timedelta(seconds=65)
        self.assertIn("expired", await self.say("yes"))
        self.reader.assert_not_called()

    async def test_guard_denial_on_confirmation_or_first_turn(self):
        self.guard.evaluate.return_value = SimpleNamespace(decision=GuardDecision.CONFIRM)
        await self.say("Show unread emails")
        self.guard.evaluate.return_value = SimpleNamespace(
            decision=GuardDecision.REJECT, reason="Blocked")
        self.assertEqual(await self.say("yes"), "Blocked")
        self.assertEqual(await self.say("Unread emails"), "Blocked")
        self.assertIsNone(self.host.conversation.pending_action)
        self.reader.assert_not_called()

    async def test_confirm_guard_and_limit(self):
        self.guard.evaluate.return_value = SimpleNamespace(decision=GuardDecision.CONFIRM)
        self.model("get_unread_emails", limit=20)
        self.assertIn("up to 10", await self.say("Show 20 unread emails"))
        self.reader.assert_not_called()
        self.assertEqual(await self.say("yes"), "Example sender")
        self.reader.assert_called_once_with(10)

    async def test_switch_and_other_confirmed_actions_stay_dry(self):
        self.guard.evaluate.return_value = SimpleNamespace(decision=GuardDecision.CONFIRM)
        await self.say("Show unread emails")
        self.guard.evaluate.return_value = SimpleNamespace(decision=GuardDecision.ALLOW)
        self.model("turn_off_tv")
        self.assertIn("DRY RUN", await self.say("Turn off the TV"))
        self.assertIn("nothing", await self.say("yes"))
        self.guard.evaluate.return_value = SimpleNamespace(decision=GuardDecision.CONFIRM)
        await self.say("Preheat the oven to 400")
        self.assertIn("DRY RUN", await self.say("yes"))
        self.reader.assert_not_called()

    async def test_tampered_draft(self):
        self.guard.evaluate.return_value = SimpleNamespace(decision=GuardDecision.CONFIRM)
        await self.say("Show unread emails")
        pending = self.host.conversation.pending_action
        self.host.conversation.set_pending_action(pending.model_copy(update={"limit": 5}))
        self.assertIn("changed", await self.say("yes"))
        self.reader.assert_not_called()

    async def test_error_consumes_confirmation(self):
        self.guard.evaluate.return_value = SimpleNamespace(decision=GuardDecision.CONFIRM)
        self.reader.side_effect = imaplib.IMAP4.error("private data")
        await self.say("Show unread emails")
        result = await self.say("yes")
        self.assertIn("failed", result)
        self.assertNotIn("private data", result)
        self.assertIn("nothing", await self.say("yes"))
        self.reader.assert_called_once()


class HeaderTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict("os.environ", {"JARVIS_GMAIL_ADDRESS":"local@example.org",
                                        "JARVIS_GMAIL_APP_PASSWORD":"mock"})
        env.start()
        self.addCleanup(env.stop)
        imap = patch("Taurus.unread_preview.imaplib.IMAP4_SSL")
        self.connect = imap.start()
        self.addCleanup(imap.stop)
        self.box = self.connect.return_value.__enter__.return_value
        self.box.select.return_value = ("OK", [b"9"])

    def test_only_unread_headers_newest_first(self):
        self.box.uid.side_effect = [
            ("OK", [b"3 15 6"]),
            ("OK", [(b"header", b"From: First\r\nSubject: =?utf-8?b?Q2Fmw6k=?=\r\n\r\n")]),
            ("OK", [(b"header", b"From: Second\r\nSubject: Next\x1b[0m\r\n\r\n")]),
        ]
        output = unread_headers(2)
        self.assertIn("First — Café", output)
        self.assertLess(output.index("First"), output.index("Second"))
        self.assertNotIn("\x1b", output)
        self.box.select.assert_called_once_with("INBOX", readonly=True)
        self.assertEqual(self.box.uid.call_args_list[0].args, ("SEARCH", None, "UNSEEN"))
        self.assertEqual([call.args for call in self.box.uid.call_args_list[1:]], [
            ("FETCH", uid, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])")
            for uid in (b"15", b"6")])
        self.connect.return_value.__exit__.assert_called_once()

    def test_empty_no_fetch(self):
        self.box.uid.return_value = ("OK", [b""])
        self.assertIn("No unread", unread_headers(3))
        self.box.uid.assert_called_once()

    def test_mailbox_unavailable(self):
        self.box.select.return_value = ("NO", [])
        self.assertIn("Could not open", unread_headers(3))
        self.box.uid.assert_not_called()

    def test_invalid_limits_do_not_connect(self):
        for limit in (0, -1, 11, True):
            with self.assertRaises(ValueError):
                unread_headers(limit)
        self.connect.assert_not_called()

    def test_no_credentials(self):
        with patch.dict("os.environ", {"JARVIS_GMAIL_APP_PASSWORD":""}):
            self.assertIn("JARVIS_GMAIL", unread_headers(3))
        self.connect.assert_not_called()
