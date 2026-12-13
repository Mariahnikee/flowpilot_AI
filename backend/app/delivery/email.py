"""Sends one email. This is the only module that contacts a customer.

`FileSender` is the local alternative: it writes the message to a folder. `SmtpSender` works
with any provider that offers SMTP. To use a provider's own API, add another `EmailSender`.
"""

import contextlib
import smtplib
import ssl
from collections.abc import Callable
from dataclasses import dataclass
from email.headerregistry import Address
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import localtime
from pathlib import Path
from typing import Protocol
from uuid import UUID

from app.core.config import Settings

TIMEOUT_SECONDS = 30
# Encodes accents and symbols as plain ASCII, which every mail server passes on unchanged.
_POLICY = SMTP.clone(cte_type="7bit")


@dataclass(frozen=True)
class OutgoingEmail:
    id: UUID
    sender_name: str
    to_email: str
    subject: str
    body: str


class NotSent(Exception):
    """The message definitely did not go out. The text is shown to users."""

    def __init__(self, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.retryable = retryable


class MaybeSent(Exception):
    """The connection broke after the message was handed over, so nobody can tell."""


class EmailSender(Protocol):
    name: str

    def send(self, email: OutgoingEmail) -> None:
        """Returns only if the message was accepted. Otherwise raises one of the above."""


def build_message(email: OutgoingEmail, from_address: str) -> EmailMessage:
    message = EmailMessage(policy=_POLICY)
    message["From"] = Address(display_name=email.sender_name, addr_spec=from_address)
    message["To"] = Address(addr_spec=email.to_email)
    message["Subject"] = email.subject
    message["Date"] = localtime()
    # The same on every attempt, so mail systems can recognise a repeat.
    message["Message-ID"] = f"<{email.id}@{from_address.rpartition('@')[2]}>"
    message.set_content(email.body)
    return message


class FileSender:
    """Writes .eml files instead of sending. They open in any mail program."""

    name = "file"

    def __init__(self, folder: Path, from_address: str) -> None:
        self._folder = folder
        self._from_address = from_address

    def send(self, email: OutgoingEmail) -> None:
        try:
            content = bytes(build_message(email, self._from_address))
            self._folder.mkdir(parents=True, exist_ok=True)
            (self._folder / f"{email.id}.eml").write_bytes(content)
        except ValueError as exc:
            raise NotSent("The message or address is not valid.", retryable=False) from exc
        except OSError as exc:
            raise NotSent("The mail folder is not writable.", retryable=True) from exc


class SmtpSender:
    name = "smtp"

    def __init__(
        self,
        *,
        host: str,
        port: int,
        security: str,
        username: str | None,
        password: str | None,
        from_address: str,
    ) -> None:
        self._host = host
        self._port = port
        self._security = security
        self._username = username
        self._password = password
        self._from_address = from_address

    def send(self, email: OutgoingEmail) -> None:
        # Until the message itself is handed over, any problem means it was not sent.
        smtp: smtplib.SMTP | None = None
        try:
            content = bytes(build_message(email, self._from_address))
            smtp = self._connect()
            _expect_accepted(smtp.mail(self._from_address))
            _expect_accepted(smtp.rcpt(email.to_email))
        except Exception as exc:
            _close(smtp)
            raise _not_sent(exc) from exc

        try:
            _expect_accepted(smtp.data(content))
        except smtplib.SMTPResponseException as exc:
            raise _not_sent(exc) from exc  # The server answered, and the answer was no.
        except (smtplib.SMTPException, OSError) as exc:
            raise MaybeSent from exc
        finally:
            _close(smtp)

    def _connect(self) -> smtplib.SMTP:
        context = ssl.create_default_context()
        if self._security == "tls":
            smtp: smtplib.SMTP = smtplib.SMTP_SSL(
                self._host, self._port, timeout=TIMEOUT_SECONDS, context=context
            )
        else:
            smtp = smtplib.SMTP(self._host, self._port, timeout=TIMEOUT_SECONDS)
        try:
            if self._security == "starttls":
                smtp.starttls(context=context)
            smtp.ehlo_or_helo_if_needed()
            if self._username and self._password:
                smtp.login(self._username, self._password)
        except Exception:
            _close(smtp)
            raise
        return smtp


def _expect_accepted(reply: tuple[int, bytes]) -> None:
    code, text = reply
    if not 200 <= code < 300:
        raise smtplib.SMTPResponseException(code, text)


def _not_sent(exc: Exception) -> NotSent:
    match exc:
        case smtplib.SMTPAuthenticationError():
            return NotSent("The mail server did not accept the login.", retryable=False)
        case ssl.SSLCertVerificationError():
            return NotSent("The mail server's certificate is not valid.", retryable=False)
        case smtplib.SMTPResponseException(smtp_code=code):
            # 4xx replies mean "try again later". 5xx replies are final.
            return NotSent(f"The mail server refused it (code {code}).", retryable=code < 500)
        case ValueError():
            return NotSent("The message or address is not valid.", retryable=False)
        case smtplib.SMTPNotSupportedError():
            return NotSent("The mail server lacks a required feature.", retryable=False)
        case smtplib.SMTPException() | OSError():
            return NotSent("The mail server could not be reached.", retryable=True)
    return NotSent("The message could not be prepared.", retryable=False)


def _close(smtp: smtplib.SMTP | None) -> None:
    if smtp is not None:
        # The outcome is already known, so a failed goodbye changes nothing.
        with contextlib.suppress(smtplib.SMTPException, OSError):
            smtp.quit()
        smtp.close()


def _smtp_sender(settings: Settings) -> EmailSender:
    password = settings.smtp_password
    return SmtpSender(
        host=settings.smtp_host,
        port=settings.smtp_port,
        security=settings.smtp_security,
        username=settings.smtp_username,
        password=password.get_secret_value() if password else None,
        from_address=settings.email_from,
    )


_SENDERS: dict[str, Callable[[Settings], EmailSender]] = {
    "file": lambda settings: FileSender(settings.email_folder, settings.email_from),
    "smtp": _smtp_sender,
}


def make_sender(settings: Settings) -> EmailSender:
    return _SENDERS[settings.email_backend](settings)
