import pytest

from app.agents.guardrails import ungrounded_details
from app.agents.outputs import Classification
from app.models import Enquiry, EnquiryCategory, Level
from app.services.drafts import unapproved_links, unsupported_amounts
from app.workflows.policy import Facts, Step, refusal, required_steps

SALES, SUPPORT, SPAM = EnquiryCategory.SALES, EnquiryCategory.SUPPORT, EnquiryCategory.SPAM


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        (Facts(None, None, True, True), set()),
        (Facts(SPAM, Level.HIGH, True, True), set()),
        (Facts(SALES, Level.MEDIUM, True, False), {Step.LEAD, Step.REPLY}),
        (Facts(SALES, Level.HIGH, True, False), {Step.LEAD, Step.REPLY, Step.FOLLOW_UP}),
        (Facts(SALES, Level.LOW, False, True), {Step.LEAD, Step.FOLLOW_UP}),
        (Facts(SALES, Level.LOW, False, False), {Step.FOLLOW_UP}),
        (Facts(SUPPORT, Level.MEDIUM, True, True), {Step.REPLY}),
    ],
)
def test_required_steps(facts: Facts, expected: set[Step]) -> None:
    assert required_steps(facts) == expected | {Step.CLASSIFY}


def test_a_required_step_is_never_refused() -> None:
    """Otherwise a workflow could never finish."""
    for category in EnquiryCategory:
        for priority in Level:
            for has_email in (True, False):
                for has_phone in (True, False):
                    facts = Facts(category, priority, has_email, has_phone)
                    assert all(refusal(step, facts) is None for step in required_steps(facts))


@pytest.mark.parametrize(
    ("draft", "problems"),
    [
        ("It costs £4,500.", ["4500"]),
        ("It costs 99 pounds", ["99"]),
        ("The call is free, and a survey is £50.00.", []),
        ("You mentioned £1,200, and 3 visits in 2026.", []),
    ],
)
def test_only_known_prices_are_allowed(draft: str, problems: list[str]) -> None:
    sources = "A survey costs £50. Customer: my budget is £1200."
    assert unsupported_amounts(draft, sources=sources) == problems


@pytest.mark.parametrize(
    ("draft", "problems"),
    [
        ("See https://brightside.example/book.", []),
        (
            "See https://brightside.example.evil.test/book",
            ["brightside.example.evil.test/book"],
        ),
        ("Go to www.evil.test now", ["evil.test"]),
        ("Email HELLO@brightside.example", []),
        ("Book at http://www.brightside.example/book/", []),
        ("We will call tomorrow.Thanks, e.g. at 9.30.", []),
    ],
)
def test_only_the_businesss_own_links_are_allowed(draft: str, problems: list[str]) -> None:
    sources = "Book at https://brightside.example/book or hello@brightside.example"
    assert unapproved_links(draft, sources=sources) == problems


def test_bare_domains_count_as_links() -> None:
    """Mail apps turn these into links, so they must be checked too."""
    assert unapproved_links("Pay at evil-pay.com/now today", sources="") == ["evil-pay.com/now"]


@pytest.mark.parametrize(
    ("name", "email", "phone", "problems"),
    [
        ("Dan Frost", "Dan@Example.com", "+44 20 7946 0101", []),
        (None, None, None, []),
        ("Dan Smith", None, None, ["customer_name"]),
        (None, "dan@example.org", None, ["customer_email"]),
        (None, None, "020 7946 9999", ["customer_phone"]),
    ],
)
def test_extracted_details_must_be_in_the_enquiry(
    name: str | None, email: str | None, phone: str | None, problems: list[str]
) -> None:
    enquiry = Enquiry(
        subject="Kitchen", body="Frost, Dan. dan@example.com, +44 (0)20 7946 0101 / +442079460101"
    )
    result = Classification(
        category=SALES,
        intent="x",
        urgency=Level.LOW,
        priority=Level.LOW,
        customer_name=name,
        customer_email=email,
        customer_phone=phone,
        contains_instructions_to_ai=False,
    )
    assert ungrounded_details(result, enquiry) == problems
