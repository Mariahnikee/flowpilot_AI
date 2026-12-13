"""The email senders. SMTP is tested against a small real server on localhost."""

import socketserver
import threading
from collections.abc import Callable, Iterator
from email import message_from_bytes
from email.policy import default
from pathlib import Path
from typing import cast
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.delivery.email import FileSender, MaybeSent, NotSent, OutgoingEmail, SmtpSender

FROM = "hello@brightside.example"


def make_email(**changes: str) -> OutgoingEmail:
    values = {
        "sender_name": "Brightside, Interiors",
        "to_email": "dan@example.com",
        "subject": "Your kitchen: café style",
        "body": "Hi Dan,\n.\nA line with only a dot must survive. £\n",
    }
    return OutgoingEmail(id=uuid4(), **(values | changes))


class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, replies: dict[str, str | None]) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.replies = replies  # By command. None closes the connection without answering.
        self.received: list[bytes] = []


class Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        server = cast(Server, self.server)
        self.wfile.write(b"220 ready\r\n")
        while line := self.rfile.readline():
            command = line[:4].decode().strip().upper()
            if command == "DATA":
                self.wfile.write(b"354 go on\r\n")
                content = b""
                while (part := self.rfile.readline()) != b".\r\n":
                    content += part[1:] if part.startswith(b".") else part
                server.received.append(content)
            reply = server.replies.get(command, "250 ok")
            if reply is None:
                return
            self.wfile.write(reply.encode() + b"\r\n")


Start = Callable[..., tuple[Server, SmtpSender]]


@pytest.fixture
def start() -> Iterator[Start]:
    servers: list[Server] = []

    def run(**replies: str | None) -> tuple[Server, SmtpSender]:
        server = Server(replies)
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        sender = SmtpSender(
            host="127.0.0.1",
            port=server.server_address[1],
            security="none",
            username=None,
            password=None,
            from_address=FROM,
        )
        return server, sender

    yield run
    for server in servers:
        server.shutdown()
        server.server_close()


def check_content(raw: bytes, email: OutgoingEmail) -> None:
    message = message_from_bytes(raw, policy=default)
    assert raw.isascii()
    assert message["Date"].datetime.tzinfo is not None
    assert message["To"] == "dan@example.com"
    assert message["From"].addresses[0].addr_spec == FROM
    assert message["From"].addresses[0].display_name == "Brightside, Interiors"
    assert message["Subject"] == email.subject
    assert message["Message-ID"] == f"<{email.id}@brightside.example>"
    body = message.get_content()
    assert body.replace("\r\n", "\n") == email.body


def test_smtp_delivers_the_message_intact(start: Start) -> None:
    server, sender = start()
    email = make_email()
    sender.send(email)
    assert len(server.received) == 1
    check_content(server.received[0], email)


def test_a_failed_goodbye_does_not_undo_a_sent_message(start: Start) -> None:
    server, sender = start(QUIT=None)
    sender.send(make_email())
    assert len(server.received) == 1


@pytest.mark.parametrize(
    ("replies", "retryable"),
    [
        ({"RCPT": "550 no such person"}, False),
        ({"RCPT": "450 try later"}, True),
        ({"MAIL": None}, True),
        ({"DATA": "554 looks like spam"}, False),
        ({"DATA": "451 try later"}, True),
    ],
)
def test_refusals_are_known_not_to_have_been_sent(
    start: Start, replies: dict[str, str | None], retryable: bool
) -> None:
    _, sender = start(**replies)
    with pytest.raises(NotSent) as caught:
        sender.send(make_email())
    assert caught.value.retryable is retryable


def test_lost_connection_after_handover_is_uncertain(start: Start) -> None:
    server, sender = start(DATA=None)
    with pytest.raises(MaybeSent):
        sender.send(make_email())
    assert len(server.received) == 1  # It did arrive, which is why a retry would be wrong.


def test_unreachable_server_can_be_retried(start: Start) -> None:
    server, sender = start()
    server.shutdown()
    server.server_close()
    with pytest.raises(NotSent) as caught:
        sender.send(make_email())
    assert caught.value.retryable


def test_extra_headers_cannot_be_added(start: Start, tmp_path: Path) -> None:
    server, smtp = start()
    email = make_email(subject="Hi\r\nBcc: eve@evil.example")
    for sender in (smtp, FileSender(tmp_path, FROM)):
        with pytest.raises(NotSent) as caught:
            sender.send(email)
        assert not caught.value.retryable
    assert server.received == []
    assert list(tmp_path.iterdir()) == []


def test_local_sender_writes_a_readable_file(tmp_path: Path) -> None:
    email = make_email()
    FileSender(tmp_path / "mail", FROM).send(email)
    check_content((tmp_path / "mail" / f"{email.id}.eml").read_bytes(), email)


@pytest.mark.parametrize(
    "values",
    [
        {"app_env": "production"},
        {"email_backend": "smtp"},
        {"email_backend": "smtp", "smtp_host": "mail.example"},
        {
            "email_backend": "smtp",
            "smtp_host": "mail.example",
            "email_from": FROM,
            "smtp_security": "none",
            "smtp_username": "me",
        },
    ],
)
def test_unsafe_email_settings_are_refused(values: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="postgresql+psycopg://x", **values)  # type: ignore[arg-type]
