import imaplib
import os
import re
import ssl

from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser

from Taurus.action import ListedEmailAction, SendEmailAction
from Taurus.follow_up_resolver import Turn
from Taurus.references import MAIL_ACTIONS
from requests.exceptions import RequestException
from Artificial_Intellegence.mail_ai import generate, MAX_SOURCE_LENGTH

ORDINALS = (
    "first second third fourth fifth "
    "sixth seventh eighth ninth tenth"
).split()


def mail_followup(memory, text):
    reply = re.fullmatch(
        r"reply(?: to it)? (?:saying|with) (.+)",
        text,
        re.I,
    )
    text = re.sub(
    r"^(read (?:me )?(?:the )?)(\d{1,2})(?:st|nd|rd|th)\b",
    r"\1\2",
    text,
    flags=re.I,
)

    read = re.fullmatch(
        r"read (?:me )?(?:the )?("
        + "|".join(ORDINALS)
        + r"|\d{1,2}) (?:one|email|message)[?.!]?",
        text,
        re.I,
    )

    if not (
        read
        or reply
        or re.match(r"reply\b", text, re.I)
        or text.lower().rstrip("?.!") in {
            "read it",
            "read it again",
        }
    ):
        return None

    if (
        memory.last.get("action") not in MAIL_ACTIONS
        or not memory.mail_refs
    ):
        return Turn(
            "clarification",
            "Please list your emails first.",
        )

    if read or text.lower().startswith("read "):
        index = memory.selected

        if read:
            word = read[1].lower()

            index = (
                int(word)
                if word.isdigit()
                else ORDINALS.index(word) + 1
            )

        if not index or index > len(memory.mail_refs):
            return Turn(
                "clarification",
                "Which listed email do you mean?",
            )

        return ListedEmailAction(
            action="listed_email",
            index=index,
        )

    draft = memory.reply_target

    if not draft or draft[0] != memory.selected:
        return Turn(
            "clarification",
            "Read the message first so I can verify the recipient.",
        )

    if not reply:
        return Turn(
            "read",
            "Try 'reply saying Thanks for the update'.",
        )

    try:
        return SendEmailAction(
            action="send_email",
            recipient_email=draft[1],
            subject=draft[2],
            body=reply[1].strip(),
        )

    except ValueError:
        return Turn(
            "rejected",
            "Could not validate this reply.",
        )


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"head", "script", "style"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"head", "script", "style"}:
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def read_listed(memory, action):
    memory.mail_source = None
    memory.reply_target = None
    index = action.index

    if (
        memory.last.get("action") not in MAIL_ACTIONS
        or index > len(memory.mail_refs)
    ):
        return "Please list your emails again."

    address, validity, uid = memory.mail_refs[index - 1]

    if address != os.getenv("JARVIS_GMAIL_ADDRESS") or not (
        isinstance(validity, bytes) and validity.isdigit()
    ):
        return "Please refresh your inbox."

    with imaplib.IMAP4_SSL(
        "imap.gmail.com",
        ssl_context=ssl.create_default_context(),
        timeout=15,
    ) as mailbox:

        mailbox.login(
            address,
            os.environ["JARVIS_GMAIL_APP_PASSWORD"],
        )

        if mailbox.select("INBOX", readonly=True)[0] != "OK":
            return "Could not open the inbox."

        if mailbox.response("UIDVALIDITY")[1] != [validity]:
            return "Inbox changed. Please list your emails again."

        status, parts = mailbox.uid(
            "FETCH",
            uid,
            "(BODY.PEEK[]<0.2097153>)",
        )

        raw = next(
            (
                part[1]
                for part in parts or ()
                if isinstance(part, tuple)
            ),
            None,
        )

        if status != "OK" or not raw:
            return "Message unavailable. Please refresh your inbox."

        if len(raw) > 2_097_152:
            return "Message exceeds 2 MiB. Open it in Gmail."

    message = BytesParser(
        policy=policy.default
    ).parsebytes(raw)

    part = message.get_body(
        preferencelist=("plain", "html")
    )

    if not part:
        return "No readable body. Open it in Gmail."

    body = part.get_content()

    if part.get_content_type() == "text/html":
        parser = VisibleText()
        parser.feed(body)
        parser.close()

        body = " ".join(
            " ".join(parser.parts).split()
        )

    body = "".join(
        character
        for character in body
        if character.isprintable() or character == "\n"
    ).strip()

    memory.selected = index

    headers = (
        message.get_all("Reply-To")
        or message.get_all("From", [])
    )

    if (
        len(headers) == 1
        and not headers[0].defects
        and len(headers[0].addresses) == 1
    ):
        recipient = headers[0].addresses[0].addr_spec

        subject = " ".join(
            str(message.get("Subject", "")).split()
        ) or "(no subject)"

        if not subject.lower().startswith("re:"):
            subject = "Re: " + subject

        if subject.isprintable() and recipient.isprintable():
            memory.reply_target = (
                index,
                recipient,
                subject,
            )

    header = memory.rows[index - 1].strip()

    source = f"{header}\n{body}"

    if len(source) <= MAX_SOURCE_LENGTH and body:
        memory.mail_source = (
            memory.mail_refs[index - 1],
            source,
        )

    if not action.summarize:
        return source

    if not memory.mail_source:
        return (
            "This email is empty or too long to summarize. "
            "Try reading it instead."
        )

    try:
        summary = generate(
            task=(
                "Summarize this email in three sentences or fewer. "
                "Include important requests, amounts and deadlines. "
                "Mention whether a response is requested."
            ),
            source=source,
        )

        return f"{header}\nSummary — {summary}"

    except (
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        RequestException,
    ):
        return "I couldn't summarize this email. Try reading it."

def ai_followup(memory, text):
    summary = re.fullmatch(
        r"summari[sz]e(?: (.+))?",
        text.strip().rstrip("?.!"),
        re.I,
    )

    if summary:
        reference = (summary[1] or "it").strip().lower()

        if reference in {
            "this email",
            "that email",
            "this one",
            "that one",
            "this",
            "that",
        }:
            reference = "it"

        action = mail_followup(
            memory,
            "read " + reference,
        )

        if isinstance(action, ListedEmailAction):
            return action.model_copy(
                update={"summarize": True}
            )

        return action

    draft = re.fullmatch(
        r"draft (?:a )?(?:professional )?reply\b(.*)",
        text,
        re.I,
    )

    question = re.fullmatch(
        r"is there anything i need to do|"
        r"what do i need to do|"
        r"when is it due|"
        r"what is the deadline|"
        r"about this email: .+",
        text.rstrip("?.!"),
        re.I,
    )

    if not (draft or question):
        return None

    index = memory.selected

    if (
        memory.last.get("action") not in MAIL_ACTIONS
        or not index
        or index > len(memory.mail_refs)
        or not memory.mail_source
        or memory.mail_source[0]
        != memory.mail_refs[index - 1]
    ):
        return Turn(
            "clarification",
            "Read or summarize the email first.",
        )

    source = memory.mail_source[1]

    if question:
        answer = generate(
            task=(
                "Answer the following question using only "
                "the supplied email. If the information is "
                f"missing, say so. Question: {text}"
            ),
            source=source,
        )

        return Turn(
            "read",
            f"Email answer — {answer}",
        )

    target = memory.reply_target

    if not target or target[0] != index:
        return Turn(
            "read",
            "I couldn't identify a single reply address.",
        )
    if is_no_reply(target[1]):
        return Turn(
            "read",
            "This appears to be an automated email "
            "from an unmonitored address. "
            "A reply may not reach anyone.",
        )

    body = generate(
            task=(
                "Draft a natural, professional email reply "
                "on behalf of the user. "
                "Include a greeting and appropriate closing. "
                "Do not include any email headers. "
                "Do not invent facts, commitments or personal details. "
                "Return a JSON object containing only the body field. "
                f"User instruction: {text}"
            ),
            source=source,
            draft=True,
        )

    return SendEmailAction(
        action="send_email",
        recipient_email=target[1],
        subject=target[2],
        body=body,
    )

def is_no_reply(address: str) -> bool:
    local_part = address.partition("@")[0].lower()

    return bool(
        re.search(
            r"(?:^|[._+-])(?:no[._-]?reply|"
            r"do[._-]?not[._-]?reply)(?:$|[._+-])",
            local_part,
        )
    )