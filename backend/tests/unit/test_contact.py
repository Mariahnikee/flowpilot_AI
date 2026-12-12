import pytest

from app.core.contact import normalise_phone


@pytest.mark.parametrize(
    ("written", "stored"),
    [
        ("+44 (20) 7946-0101", "+442079460101"),
        ("0044 20 7946 0101", "+442079460101"),
        ("020 7946 0101", "02079460101"),
    ],
)
def test_phone_formats_are_made_comparable(written: str, stored: str) -> None:
    assert normalise_phone(written) == stored
