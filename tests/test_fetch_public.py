import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from fetch_public import without_contacts


@pytest.mark.parametrize(
    "contact",
    [
        "0345 410 2222",
        "+44 (0)20 7946 0018",
        "0044 20 7946 0018",
        "020-7946-0018",
        "(020) 7946 0018",
        "07700.900123",
        "+33 1 23 45 67 89",
        "+1 (212) 555-0123",
        "jane.doe@example.gov.uk",
        "info@example.gov.uk",
        "j-d+x@mail.example.org",
    ],
)
def test_contact_details_are_removed(contact):
    assert without_contacts(f"Call {contact} today.") in (
        "Call [phone removed] today.",
        "Call [email removed] today.",
    )


@pytest.mark.parametrize(
    "text",
    ["£10,000,000 in 2026", "PPN 10/23 from 2026-10-01", "Reference 2014/24/EU", "0.5% of 1,234,567,890"],
)
def test_figures_and_references_stay(text):
    assert without_contacts(text) == text
