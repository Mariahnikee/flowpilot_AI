import pytest
from pydantic import ValidationError

from app.models import ProposalKind
from app.schemas.proposal import PAYLOAD_TYPES, EmailPayload


def test_every_kind_of_proposal_has_a_payload() -> None:
    assert set(PAYLOAD_TYPES) == set(ProposalKind)


@pytest.mark.parametrize(
    "body",
    [
        "Kind regards,\n[Your Name]",
        "Dear {{first_name}},",
        "We can come on <insert date>.",
        "Hello [customer name], thanks.",
    ],
)
def test_unfinished_messages_are_rejected(body: str) -> None:
    with pytest.raises(ValidationError, match="unfilled placeholder"):
        EmailPayload(to_email="a@example.com", subject="Hi", body=body)


@pytest.mark.parametrize(
    "body", ["See section [2] below.", "The gap is < 5 mm and > 2 mm.", "Your name is on the list."]
)
def test_ordinary_text_is_not_mistaken_for_a_placeholder(body: str) -> None:
    assert EmailPayload(to_email="a@example.com", subject="Hi", body=body).body == body


@pytest.mark.parametrize(
    ("written", "saved"),
    [
        (r"Hi Dan,\n\nThank you.\r\nBrightside", "Hi Dan,\n\nThank you.\nBrightside"),
        ("Type \\n\nfor a new line.", "Type \\n\nfor a new line."),
    ],
)
def test_line_breaks_spelled_out_by_a_model_become_real(written: str, saved: str) -> None:
    assert EmailPayload(to_email="a@example.com", subject="Hi", body=written).body == saved
