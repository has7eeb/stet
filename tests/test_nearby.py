"""The lines of a passage that limit a sentence about it."""

import pytest

from stet.answer.nearby import nearby

HOLIDAY = "1.1 Full-time staff get 25 days of leave a year.\n1.2 After five years of service you get 28 days a year."
SCOPE = (
    "This applies to contracts over £5 million a year. Send two reports. Say who wrote them. Attach a plan."
)


def found(text, body, quoted):
    start = body.index(quoted)
    return [body[a:b] for a, b in nearby(text, body, [(start, start + len(quoted))])]


@pytest.mark.parametrize(
    ("text", "body", "quoted", "limit"),
    [
        ("Staff get 25 days.", HOLIDAY, "1.1 Full-time staff get 25 days of leave a year.", "1.2 After five"),
        ("The guide asks for a plan.", SCOPE, "Attach a plan.", "This applies to"),
        (
            "An employer cannot refuse the leave.",
            "Employers cannot refuse the leave. They can only do this in an emergency.",
            "Employers cannot refuse the leave.",
            "They can only",
        ),
        (
            "Every firm needs cover of £10 million.",
            "A firm must have cover of £10 million. For office cleaning £5 million is enough.",
            "A firm must have cover of £10 million.",
            "For office",
        ),
    ],
)
def test_a_line_with_another_rule_for_some_cases_is_found(text, body, quoted, limit):
    [line] = found(text, body, quoted)
    assert line.startswith(limit)


def test_a_limit_that_the_sentence_tells_is_not_repeated():
    text = "For contracts over £5 million a year, this applies: attach a plan."
    assert found(text, SCOPE, "Attach a plan.") == []


def test_a_line_about_something_else_is_no_limit():
    body = "Lock the door at six. If the lift is stuck, ring the desk. For example, the door is locked on Monday."
    assert found("The door is locked at six.", body, "Lock the door at six.") == []


def test_at_most_two_lines_are_given_in_the_order_of_the_document():
    lines = [f"If the guest is {n}, the guest pays a fee of £{n}." for n in range(3, 9)]
    body = " ".join(["A guest pays a fee of £2.", *lines])
    assert found("A guest pays a fee of £2.", body, "A guest pays a fee of £2.") == lines[:2]
