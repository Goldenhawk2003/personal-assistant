"""ActionGuard controls inbox reads. The original live-unread flag remains narrower."""
from __future__ import annotations

import imaplib
import os
import re
import ssl
from email import policy
from email.parser import BytesHeaderParser

from Taurus.action import GetLatestEmailsAction, GetUnreadEmailsAction, SearchEmailsAction
from Taurus.follow_up_resolver import Turn
from Taurus.guarded_conversation import GuardedConversation

_FIELDS = "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])"
_MAX = 10


def _line(header, fallback: str) -> str:
    # Keep remote content on one line and strip terminal controls and bidi marks.
    text = " ".join(str(header or "").split())
    return "".join(c for c in text if c.isprintable())[:160] or fallback


def unread_headers(limit: int) -> str:
    return inbox_read("unread", limit)


def _search_term(text: str) -> str:
    # Only a single ASCII search string can enter the IMAP search argument.
    if not text.isascii() or not text.isprintable() or not text.strip() or len(text) > 128:
        raise ValueError("Use a single ASCII search term.")
    return '"' + text.strip().replace('\\', '\\\\').replace('"', '\\"') + '"'


def inbox_read(mode: str, limit: int, term: str = "",*, memory=None) -> str:
    """Run a fixed search. Only the quoted search value can vary."""
    if mode == "subject":
        criteria = ("SUBJECT", _search_term(term))
    elif mode == "sender":
        criteria = ("FROM", _search_term(term))
    elif mode == "latest":
        criteria = ("ALL",)
    elif mode in {"unread", "count"}:
        criteria = ("UNSEEN",)
    else:
        raise ValueError("Unknown inbox operation.")
    if type(limit) is not int or not 1 <= limit <= _MAX:
        raise ValueError("Invalid inbox limit.")
    address = os.getenv("JARVIS_GMAIL_ADDRESS")
    password = os.getenv("JARVIS_GMAIL_APP_PASSWORD")
    if not address or not password:
        return "Check JARVIS_GMAIL_ADDRESS and JARVIS_GMAIL_APP_PASSWORD."
    parser = BytesHeaderParser(policy=policy.default)
    with imaplib.IMAP4_SSL("imap.gmail.com", ssl_context=ssl.create_default_context(),
                           timeout=15) as mailbox:
        mailbox.login(address, password)
        status, _ = mailbox.select("INBOX", readonly=True)
        if status != "OK":
            return "Could not open the inbox in read-only mode."
        status, data = mailbox.uid("SEARCH", None, *criteria)
        if status != "OK" or not data or not isinstance(data[0], bytes):
            return "Could not search the inbox."
        uids = data[0].split()
        if not uids:
            if mode == "latest":
                return "Your inbox is empty."
            if mode in {"sender", "subject"}:
                return f"No inbox messages matched the {mode} {term!r}."
            return "No unread messages in the inbox."
        if not all(uid.isdigit() for uid in uids):
            return "Could not read the inbox identifiers."
        if mode == "count":
            noun = "message" if len(uids) == 1 else "messages"
            return f"You have {len(uids)} unread {noun} in your inbox."
        selected = sorted(uids, key=int, reverse=True)[:limit]
        rows = []
        refs = []
        validity = (
    mailbox.response("UIDVALIDITY")[1] or [None]
)[0]
        for uid in selected:
            status, parts = mailbox.uid("FETCH", uid, _FIELDS)
            if status != "OK":
                continue
            payload = next((item[1] for item in parts or ()
                            if isinstance(item, tuple) and len(item) >= 2
                            and isinstance(item[1], bytes)), None)
            if payload is None:
                continue
            message = parser.parsebytes(payload)
            sender = _line(message.get("From"), "(unknown sender)")
            subject = _line(message.get("Subject"), "(no subject)")
            refs.append((address,validity,uid))
            rows.append(f"  {len(rows) + 1}. {sender} — {subject}")
        if not rows:
            return "Found mail but couldn't load the headers."
        if memory is not None:
            memory.rows = tuple(rows)
            memory.mail_refs = tuple(refs)
            memory.selected = None
            memory.reply_target = None
            memory.mail_source = None
            memory.facts["shown"] = len(rows)
        shown = len(rows)
        if shown < len(selected):
            rows.append("Some headers could not be retrieved.")
        if mode in {"sender", "subject"}:
            intro = f"Found {len(uids)} matching {term!r} in the {mode} field. Showing {shown}."
        elif mode == "latest":
            intro = f"Here are your latest inbox messages ({shown} shown)."
        else:
            intro = f"Unread in your inbox: {len(uids)}"
        return "\n".join([intro, *rows])


_COUNT = re.compile(
    r"(?:do i have (?:any |some )?|are there (?:any )?|how many |count (?:my )?)"
    r"unread (?:e-?mails?|messages?|mail)(?: do i have| are there)?"
    r"(?: in my inbox)?[.?!]?"
)
_FROM = re.compile(r"\bfrom\s+(.+?)[?.!]*$", re.I)


_SUBJECT = re.compile(
    r"(?:(?:can|could|would) you\s+)?(?:please\s+)?"
    r"(?:look for|search(?: for)?|find|show(?: me)?|list|get)\s+"
    r"(?:(?:my|all|the)\s+)*(?:e-?mails?|mails?|messages?)\s+"
    r"(?:(?:with|containing)\s+(?P<before>.+?)\s+in (?:the |their )?subject(?: line)?"
    r"|(?:with |where )?(?:the )?subject(?: line)?(?:\s*:\s*|\s+(?:(?:contains|containing|is)\s+)?)"
    r"(?P<after>.+?))[?.!]?", re.I,
)
_MAIL = re.compile(r"\b(?:e-?mails?|mails?|inbox|messages?)\b", re.I)


class InboxReads:

    def __init__(self, session, extended=True):
        self.session = session
        self.extended = extended

        session._read_headers = lambda limit: inbox_read(
    "unread",
    limit,
    memory=session.memory,
)

        names = {"get_unread_emails"}

        if extended:
            names.update({
                "get_latest_emails",
                "search_emails",
            })
        from Taurus.mail_followups import read_listed

        session.register_read(
            {"listed_email"},
            lambda action: read_listed(
                session.memory,
                action,
            ),
        )

        session.register_read(
            names,
            self.read,
            match=self.match,
            prepare=self.prepare,
        )

    def match(self, text, words):
        if self.extended and _COUNT.fullmatch(words):
            return GetUnreadEmailsAction(
                action="get_unread_emails",
                limit=1,
            )

        match = (
            _SUBJECT.fullmatch(text)
            if self.extended
            else None
        )

        if match:
            term = (
                match["before"] or match["after"]
            ).strip()

            if (
                len(term) >= 2
                and term[0] == term[-1]
                and term[0] in ("'", '"')
            ):
                term = term[1:-1].strip()

            _search_term(term)

            return SearchEmailsAction(
                action="search_emails",
                query="subject:" + term,
                limit=10,
            )

    def prepare(self, action):
        self._request = self.session.request

        self._count_only = (
            self.extended
            and bool(_COUNT.fullmatch(self.session.words))
        )

        try:
            args, question = self._plan(action)

            return (
                action,
                args,
                question + " Confirm or cancel.",
            )

        finally:
            self._request = ""

    def read(self, action, mode, limit, term):
        if mode == "unread":
            return self.session._read_headers(limit)

        if mode == "count":
            return inbox_read(mode, limit, term)

        return inbox_read(
            mode,
            limit,
            term,
            memory=self.session.memory,
    )


    def _plan(self, action):
        limit = min(action.limit, _MAX)
        if self._count_only:
            return ("count", 1, ""), "Check your unread Gmail count only?"
        if not _MAIL.search(self._request):
            raise ValueError("I couldn't verify an inbox request. No mail was read.")
        if self.extended and _SUBJECT.fullmatch(self._request) and isinstance(action, SearchEmailsAction):
            term = action.query.removeprefix("subject:")
            _search_term(term)
            return ("subject", limit, term), f"Show up to {limit} emails with {term!r} in the subject?"
        if re.search(r"\bsubject\b", self._request, re.I):
            raise ValueError("Try 'Find emails with invoice in the subject'.")
        if re.search(r"\bfrom\b", self._request, re.I) and not self.extended:
            raise ValueError("Use --live-inbox for sender searches.")
        match = _FROM.search(self._request)
        if isinstance(action, SearchEmailsAction):
            if not match or not action.query.casefold().startswith("from:"):
                raise ValueError("Try a sender search such as 'Find emails from LinkedIn'.")
            sender = match[1].strip().strip('"')
            parsed = action.query[5:].strip().strip('"')
            if sender.casefold() != parsed.casefold() or re.search(
                r"\bunread\b", self._request[:match.start()], re.I
            ):
                raise ValueError("I couldn't verify that sender-only search. Try 'Find emails from RBC'.")
            _search_term(sender)
            mode, label = "sender", f"messages matching {sender!r} in the sender field"
        elif match:
            raise ValueError("I couldn't verify that sender filter. Try 'Find emails from RBC'.")
        elif re.search(r"\b(?:about|containing|with|from)\b", self._request, re.I):
            raise ValueError("I couldn't verify that mail filter. No mail was read.")
        elif isinstance(action, GetLatestEmailsAction):
            if re.search(r"\bunread\b", self._request, re.I):
                raise ValueError("I couldn't verify the unread filter. No mail was read.")
            mode, label, sender = "latest", "recent messages, including read mail", ""
        else:
            mode, label, sender = "unread", "unread messages", ""
        return (mode, limit, sender), f"Show sender and subject for up to {limit} {label} in Gmail?"

class UnreadConversation:

    @staticmethod
    def from_taurus(taurus, decisions):
        session = GuardedConversation.from_taurus(
            taurus,
            decisions,
        )

        InboxReads(session, extended=False)

        return session


class InboxConversation:

    @staticmethod
    def from_taurus(taurus, decisions):
        session = GuardedConversation.from_taurus(
            taurus,
            decisions,
        )

        InboxReads(session)

        return session