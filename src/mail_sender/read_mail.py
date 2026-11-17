import email
from email import message
import imaplib
from email.header import decode_header
from bs4 import BeautifulSoup

class MailReader:
    def __init__(self, email_address: str, app_password: str):
        self.email_address = email_address
        self.app_password = app_password
        self.client = None

    def connect(self):
        self.client = imaplib.IMAP4_SSL("imap.gmail.com")
        self.client.login(
            self.email_address,
            self.app_password,
        )

    def disconnect(self):
        if self.client:
            self.client.logout()
            self.client = None

    def get_latest_emails(self, limit: int = 10):
        return self._search("ALL", limit)

    def get_unread_emails(self, limit: int = 10):
        return self._search("UNSEEN", limit)

    def search_emails(self, query: str, limit: int = 10):
        if self.client is None:
            raise RuntimeError("MailReader is not connected.")

        self.client.select("INBOX")

        escaped_query = query.replace('"', r'\"')

        status, messages = self.client.search(
            None,
            "X-GM-RAW",
            f'"{escaped_query}"',
        )

        if status != "OK":
            raise RuntimeError(
                f"Email search failed: {query}"
            )

        email_ids = messages[0].split()
        latest_ids = email_ids[-limit:]

        results = []

        for email_id in reversed(latest_ids):
            message = self._fetch_email(email_id)

            if message:
                results.append(message)

        return results

        print("SEARCH STATUS:", status)
        print("MATCHED IDS:", messages[0].split())

        if status != "OK":
            raise RuntimeError(
                f"Email search failed: {query}"
            )

        email_ids = messages[0].split()
        latest_ids = email_ids[-limit:]

        results = []

        for email_id in reversed(latest_ids):
            message = self._fetch_email(email_id)

            if message:
                results.append(message)

        return results

    def _search(self, criteria: str, limit: int):
        if self.client is None:
            raise RuntimeError("MailReader is not connected.")

        self.client.select("INBOX")

        status, messages = self.client.search(
            None,
            criteria,
        )

        if status != "OK":
            raise RuntimeError(
                f"Email search failed: {criteria}"
            )

        email_ids = messages[0].split()
        latest_ids = email_ids[-limit:]

        results = []

        for email_id in reversed(latest_ids):
            message = self._fetch_email(email_id)

            if message:
                results.append(message)

        return results
    def _gmail_search(self, query: str, limit: int):
        if self.client is None:
            raise RuntimeError("MailReader is not connected.")

        self.client.select("INBOX")

        status, messages = self.client.search(
            None,
            "X-GM-RAW",
            f'"{query}"',
        )

        if status != "OK":
            raise RuntimeError(
                f"Email search failed: {query}"
            )

        email_ids = messages[0].split()
        latest_ids = email_ids[-limit:]

        results = []

        for email_id in reversed(latest_ids):
            message = self._fetch_email(email_id)

            if message:
                results.append(message)

        return results

    def _fetch_email(self, email_id: bytes):
        status, msg_data = self.client.fetch(
            email_id,
            "(BODY.PEEK[])",
        )

        if status != "OK":
            return None

        raw_email = msg_data[0][1]
        message = email.message_from_bytes(raw_email)

        return {
            "id": email_id.decode(),
            "sender": self._decode_header(
                message.get("From")
            ),
            "subject": self._decode_header(
                message.get("Subject")
            ),
            "body": self._get_body(message),
        }

    def _decode_header(self, value):
        if not value:
            return ""

        parts = decode_header(value)

        decoded_parts = []

        for part, encoding in parts:
            if isinstance(part, bytes):
                decoded_parts.append(
                    part.decode(
                        encoding or "utf-8",
                        errors="replace",
                    )
                )
            else:
                decoded_parts.append(part)

        return "".join(decoded_parts)

    def _get_body(self, message):
        plain_text = None
        html_text = None

        if message.is_multipart():
            for part in message.walk():
                content_type = part.get_content_type()
                disposition = str(
                    part.get("Content-Disposition", "")
                ).lower()

                if "attachment" in disposition:
                    continue

                payload = part.get_payload(decode=True)

                if not payload:
                    continue

                charset = (
                    part.get_content_charset()
                    or "utf-8"
                )

                decoded = payload.decode(
                    charset,
                    errors="replace",
                )

                if content_type == "text/plain":
                    plain_text = decoded

                elif content_type == "text/html":
                    html_text = decoded

        else:
            payload = message.get_payload(decode=True)

            if payload:
                charset = (
                    message.get_content_charset()
                    or "utf-8"
                )

                decoded = payload.decode(
                    charset,
                    errors="replace",
                )

                if message.get_content_type() == "text/html":
                    html_text = decoded
                else:
                    plain_text = decoded

        if plain_text:
            return self._clean_text(plain_text)

        if html_text:
            return self._html_to_text(html_text)

        return ""
    def _html_to_text(self, html_content: str):
        soup = BeautifulSoup(
            html_content,
            "html.parser",
        )

        # Remove things Taurus doesn't need to read
        for element in soup(
            ["script", "style", "head", "meta"]
        ):
            element.decompose()

        text = soup.get_text(
            separator="\n"
        )

        return self._clean_text(text)

    def _clean_text(self, text: str):
        lines = []

        for line in text.splitlines():
            line = line.strip()

            if line:
                lines.append(line)

        return "\n".join(lines)