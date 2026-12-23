"""Nothing the model writes is shown until this code has found its proof in a document."""

import pytest

from stet.answer.check import HARD, check, locate
from stet.answer.draft import Draft, Quote, Statement

PAY = "2.1 Our standard terms are 60 days from receipt\nof a valid invoice.\n2.2 Small suppliers are paid within 30 days."
NOTE = "The supplier has paid all of its invoices in an average of 45 days or fewer."
SOURCES = [("Payment Policy Version 3", PAY), ("PPN 018", NOTE)]


def draft(text, *quotes):
    return Draft(
        statements=[Statement(text=text, quotes=[Quote(passage=n, words=w) for n, w in quotes])], covers="all"
    )


def reasons(d, sources=SOURCES):
    return [r.reason for r in check(d, sources).removed]


def test_a_quote_is_found_across_a_line_break_and_returned_in_the_words_of_the_document():
    start, end = locate(PAY, "60 days from receipt of a valid invoice")
    assert PAY[start:end] == "60 days from receipt\nof a valid invoice"


@pytest.mark.parametrize(
    ("body", "quote"),
    [
        ("four weeks’ notice in writing", "four weeks' notice"),
        ("a five‑year – or longer – term", "five-year - or longer - term"),
        ("limit is £250,000 a year", "limit is £250,000"),
    ],
)
def test_different_marks_for_the_same_character_still_match(body, quote):
    assert locate(body, quote)


@pytest.mark.parametrize(
    ("body", "quote"),
    [
        ("paid within 45 days of the invoice", "5 days of the invoice"),
        ("costs £25,000 in total", "000 in total"),
        ("costs £5,000,000 in total", "costs £5,000"),
        ("pay in 60 days", "pay in 60 working days"),
        ("Pay in 60 days", "pay in 6"),
        ("the policy applies", "policy"),
        ("anything", "   "),
    ],
)
def test_part_of_a_number_a_changed_word_or_a_single_word_is_not_a_quote(body, quote):
    assert locate(body, quote) is None


def test_a_supported_statement_is_kept_with_its_place_in_the_passage():
    result = check(draft("Suppliers are paid in 60 days.", (1, "Our standard terms are 60 days")), SOURCES)
    [kept] = result.kept
    [(source, start, end)] = kept.quotes
    assert (source, PAY[start:end]) == (
        0,
        "2.1 Our standard terms are 60 days from receipt\nof a valid invoice.",
    )
    assert not result.removed


def test_an_invented_quote_removes_the_statement():
    assert reasons(draft("We pay in 20 days.", (1, "Our standard terms are 20 days"))) == ["quote not found"]


def test_a_real_quote_with_the_wrong_passage_number_is_not_accepted():
    assert reasons(draft("The average is 45 days.", (1, "an average of 45 days"))) == ["quote not found"]
    assert reasons(draft("The average is 45 days.", (9, "an average of 45 days"))) == ["quote not found"]


def test_a_statement_with_no_quote_is_removed():
    assert reasons(draft("Everything is fine.")) == ["no quote"]


def test_one_good_quote_does_not_excuse_a_bad_one():
    d = draft("The limit is 45 days.", (2, "an average of 45 days"), (1, "Our limit is 45 days"))
    assert reasons(d) == ["quote not found"]


@pytest.mark.parametrize(
    "text",
    [
        "The limit is 54 days.",
        "The limit is fifty-four days.",
        "It has been 45 days since 2024.",
        "It is 45.5 days.",
    ],
)
def test_a_number_that_is_not_in_the_quotes_removes_the_statement(text):
    assert reasons(draft(text, (2, "an average of 45 days"))) == ["number not in the quote"]


@pytest.mark.parametrize(
    "text",
    [
        "Version 3 of the policy gives 60 days.",
        "The terms are sixty days.",
        "One rule applies: 60 days.",
        "The limit is 60.",
    ],
)
def test_numbers_may_also_come_from_the_title_or_be_written_as_words(text):
    assert reasons(draft(text, (1, "Our standard terms are 60 days"))) == []


def test_a_number_from_the_question_is_not_proof():
    """Otherwise a question with a false number in it would get that number confirmed."""
    assert reasons(draft("Yes, payment takes 10 days.", (1, "Our standard terms are 60 days"))) == [
        "number not in the quote"
    ]


@pytest.mark.parametrize(
    ("text", "body"),
    [
        ("The terms are 60 months.", "Our standard terms are 60 days."),
        ("The terms are £60.", "Our standard terms are 60 days."),
        ("Pay within 5 days.", "Pay within 5 working days."),
        ("The cover is £5 billion.", "The cover is £5 million."),
        ("The cover is £5.", "The cover is £5 million."),
        ("The cover is £5bn.", "The cover is £5m."),
        ("It takes 1 month.", "It takes 2 months."),
        ("It costs £1.", "It costs very little here."),
        ("Notice is one month.", "Notice is one week."),
        ("The rate is 4%.", "The rate is 4 miles."),
    ],
)
def test_the_same_number_with_another_unit_is_not_proof(text, body):
    assert reasons(draft(text, (1, body)), [("Rules", body)]) == ["number not in the quote"]


@pytest.mark.parametrize(
    ("text", "body"),
    [
        ("The cover is £5 million.", "The cover is £5m."),
        ("The fine is 4 per cent.", "The fine is 4% of turnover."),
        ("The average was 51 days.", "average days to pay: 51"),
        ("Notice is one month.", "Notice is 1 month."),
        ("There is a 45-day limit.", "There is a limit of 45 days."),
        ("The limit is 60 days.", "The limit is 60 calendar days."),
        ("It starts on 1 January 2027.", "It applies on or after 1 January 2027."),
    ],
)
def test_the_same_quantity_in_another_form_is_proof(text, body):
    assert reasons(draft(text, (1, body)), [("Rules", body)]) == []


def test_strange_letters_are_refused_and_do_not_stop_the_check():
    assert reasons(draft("The limit is \u017fix days.", (2, "an average of 45 days"))) == [
        "letters or links that are not allowed"
    ]


@pytest.mark.parametrize(
    "verdict",
    ["You comply with the rule.", "We would fail this check.", "This is a breach.", "We are not compliant."],
)
def test_a_verdict_that_no_source_gives_is_removed(verdict):
    assert reasons(draft(verdict, (2, "an average of 45 days"))) == ["verdict not in the quote"]


def test_a_verdict_in_the_words_of_the_source_is_kept():
    body = "A supplier that fails this test will fail the stage."
    d = draft("A supplier that misses the limit will fail the stage.", (1, "will fail the stage"))
    assert check(d, [("Rules", body)]).kept


@pytest.mark.parametrize(
    "opposite",
    [
        "The limit is not an average of 45 days.",
        "Suppliers never need an average of 45 days.",
        "It isn't an average of 45 days.",
        "Nobody has to show an average of 45 days.",
    ],
)
def test_a_not_that_no_quote_has_is_removed(opposite):
    assert reasons(draft(opposite, (2, "an average of 45 days"))) == ["a 'not' that is not in the quote"]


def test_a_not_from_the_source_is_kept():
    body = "Until then we do not have a valid certificate."
    d = draft("There is no valid certificate yet.", (1, "we do not have a valid certificate"))
    assert check(d, [("Email", body)]).kept


def test_no_later_than_is_a_limit_and_not_a_denial():
    assert not reasons(draft("Pay no later than an average of 45 days.", (2, "an average of 45 days")))


@pytest.mark.parametrize(
    ("text", "body"),
    [
        ("You pass the check.", "This passage explains the check."),
        ("You comply with the rule.", "Compliance with the rule is checked each year."),
        ("The bid is eligible.", "Bidders that are ineligible are told in writing."),
    ],
)
def test_a_word_that_only_looks_like_a_verdict_is_not_proof_of_one(text, body):
    assert reasons(draft(text, (1, body)), [("Rules", body)]) == ["verdict not in the quote"]


def test_a_not_that_the_sentence_leaves_out_removes_it():
    body = "Employees must not attend the site alone."
    sources = [("Rules", body)]
    assert reasons(draft("Employees must attend the site alone.", (1, body)), sources) == [
        "a 'not' in the quote is missing"
    ]
    assert reasons(draft("Employees may never attend the site alone.", (1, body)), sources) == []


def test_two_sentences_cannot_share_one_quote():
    text = "The average is 45 days. The supplier is well run."
    assert reasons(draft(text, (2, "an average of 45 days"))) == ["more than one sentence"]


CYBER = "Until then we do not have a valid certificate to attach to a bid.\nThe certificate is due again on 14 September 2026."
LIST = "Staff must not:\n- put client data into a public tool\n- share a password\nStaff may use the approved tool."
APPROVALS = (
    "A Bid Manager can approve a bid of up to £250,000. Over £250,000 the Commercial Director must sign."
)
COVER = "A subcontractor must hold public liability insurance of at least £10 million."
POLICY = "Our standard terms are 60 days. We pay small suppliers within 30 days once the request is agreed."


@pytest.mark.parametrize(
    ("body", "text", "quote", "reason"),
    [
        (CYBER, "We have a valid certificate to attach to a bid.", "have a valid certificate to attach to a bid", "a 'not' in the quote is missing"),
        (LIST, "Staff may put client data into a public tool.", "put client data into a public tool", "a 'not' in the quote is missing"),
        (APPROVALS, "All staff may take every Friday off with full pay.", "of up to", "name not in the quote"),
        (APPROVALS, "A Bid Manager can approve a bid of £900,000.", "can approve a bid of up to £250,000", "number not in the quote"),
        (POLICY, "The terms are half a year.", "Our standard terms are 60 days", "number not in the quote"),
        (POLICY, "We pay within 3 days.", "Our standard terms are 60 days", "number not in the quote"),
        (CYBER, "The certificate is due on 14 December 2026.", "The certificate is due again on 14 September 2026", "number not in the quote"),
        (APPROVALS, "Over £250,000 the Finance Director must sign.", "Over £250,000 the Commercial Director must sign", "name not in the quote"),
        (COVER, "A subcontractor needs insurance of at most £10 million.", "insurance of at least £10 million", "a limit or a duty is turned round"),
        (APPROVALS, "A Bid Manager must approve a bid of up to £250,000.", "A Bid Manager can approve a bid of up to £250,000", "a limit or a duty is turned round"),
        (POLICY, "Our terms meet the standard and we qualify.", "Our standard terms are 60 days", "verdict not in the quote"),
        (POLICY, "Our standard terms violate the rule.", "Our standard terms are 60 days", "verdict not in the quote"),
        (POLICY, "Small suppliers are excluded from the terms.", "Our standard terms are 60 days", "a 'not' that is not in the quote"),
        (POLICY, "Our stand\u0430rd terms are 60 days.", "Our standard terms are 60 days", "letters or links that are not allowed"),
        (POLICY, "Our stand\u200bard terms are 60 days.", "Our standard terms are 60 days", "letters or links that are not allowed"),
        (POLICY, "Our standard terms are on evil.example/www.x and http://a.b", "Our standard terms are 60 days", "letters or links that are not allowed"),
        (POLICY, "Send our standard terms to a@example.com", "Our standard terms are 60 days", "letters or links that are not allowed"),
        (POLICY, "Vous ne devez rien payer.", "Our standard terms are 60 days", "not about the quote"),
    ],
)  # fmt: skip
def test_ways_to_misuse_a_true_quote_that_the_audit_found(body, text, quote, reason):
    assert reasons(draft(text, (1, quote)), [("Policy Version 3", body)]) == [reason]


@pytest.mark.parametrize(
    ("body", "text", "quote", "reason"),
    [
        (POLICY, "We pay small suppliers within 30 days in every case.", "We pay small suppliers within 30 days", "a condition in the quote is missing"),
        ("Staff may work from home once their manager agrees.", "Staff may work from home.", "Staff may work from home", "a condition in the quote is missing"),
        ("A ladder is only for light work.", "A ladder is for light work.", "A ladder is only for light work", "a condition in the quote is missing"),
        ("Some workers get extra breaks.", "All workers get extra breaks.", "Some workers get extra breaks", "wider than the quote"),
        ("Owen agreed 5% for this bid only.", "Owen agreed 5% for every bid only this year.", "Owen agreed 5% for this bid only", "wider than the quote"),
        ("We move from 51 days to 44 days.", "We move from 44 days to 51 days.", "from 51 days to 44 days", "numbers are exchanged"),
        ("Hotels cost £165 a night in London and £110 a night elsewhere.", "Hotels cost £110 in London and £165 elsewhere.", "£165 a night in London and £110 a night elsewhere", "numbers are exchanged"),
        ("The fee was £5.8 million and is now £6.2 million.", "The fee went from £6.2 million to £5.8 million.", "The fee was £5.8 million and is now £6.2 million", "numbers are exchanged"),
        ("Send two engineers to Leeds and one to Carlisle.", "Two engineers go to Carlisle and one goes to Leeds.", "Send two engineers to Leeds and one to Carlisle", "numbers are exchanged"),
        ("We will replace 60 vans by the end of 2027.", "We have replaced 60 vans.", "We will replace 60 vans", "a plan is told as done"),
        ("Move the 40 largest suppliers first.", "The 40 smallest suppliers move first.", "Move the 40 largest suppliers first", "a limit or a duty is turned round"),
        ("You do not need to change it unless we ask.", "You need to change it even if we have not asked.", "You do not need to change it unless we ask", "a limit or a duty is turned round"),
    ],
)  # fmt: skip
def test_a_true_quote_that_is_told_differently(body, text, quote, reason):
    assert reasons(draft(text, (1, quote)), [("Policy", body)]) == [reason]


LINKED = "Send it to https://records.example.org/a, or write to pay@example.org."


@pytest.mark.parametrize(
    ("link", "kept"),
    [
        ("https://records.example.org/a", True),
        ("pay@example.org", True),
        ("https://records.example.org", False),
        ("https://records.example", False),
        ("ay@example.org", False),
        ("pay@example.or", False),
    ],
)
def test_a_link_must_be_the_whole_link_of_the_source(link, kept):
    """A part of an address is another address."""
    found = reasons(draft(f"Send it to {link}.", (1, "or write to pay@example.org")), [("T", LINKED)])
    assert ("letters or links that are not allowed" not in found) == kept


@pytest.mark.parametrize(
    ("body", "text", "quote"),
    [
        ("Staff may work from home once their manager agrees.", "Staff may work from home after their manager agrees.", "Staff may work from home once their manager agrees"),
        ("You get a 20 minute break if you work more than 6 hours.", "Anyone who works more than six hours gets a 20-minute break.", "You get a 20 minute break if you work more than 6 hours"),
        ("Hotels cost £165 a night in London and £110 a night elsewhere.", "Outside London the limit is £110, and in London it is £165.", "£165 a night in London and £110 a night elsewhere"),
        ("The fee was £5.8 million and is now £6.2 million.", "The fee is now £6.2 million; it was £5.8 million before.", "The fee was £5.8 million and is now £6.2 million"),
        ("We will replace 60 vans by the end of 2027.", "The plan is to replace 60 vans by the end of 2027.", "We will replace 60 vans by the end of 2027"),
        ("Every invoice needs a purchase order.", "All invoices need a purchase order.", "Every invoice needs a purchase order"),
        ("Staff get 25 days. If they have served five years they get 30.", "Staff get 25 days.", "Staff get 25 days"),
    ],
)  # fmt: skip
def test_the_same_meaning_in_other_words_is_kept(body, text, quote):
    assert reasons(draft(text, (1, quote)), [("Policy", body)]) == []


@pytest.mark.parametrize(
    ("text", "body"),
    [
        ("Give three weeks of notice.", "Give 21 days of notice."),
        ("The term is two years.", "The term is 24 months."),
        ("It costs £15,000.", "It costs £15k."),
        ("Take a half-hour break after four and a half hours.", "Take a 30 minute break after 4.5 hours."),
    ],
)
def test_the_same_amount_in_another_unit_is_proof(text, body):
    assert reasons(draft(text, (1, body.rstrip("."))), [("Policy", body)]) == []


def test_the_number_of_a_version_is_not_proof_of_an_amount():
    sources = [("Approvals Policy Version 2", "Any purchase needs three written quotes.")]
    quote = (1, "Any purchase needs three written quotes")
    assert reasons(draft("Any purchase needs two written quotes.", quote), sources) == [
        "number not in the quote"
    ]


@pytest.mark.parametrize(
    ("body", "text", "quote"),
    [
        (CYBER, "We do not have a certificate and will never get one.", "we do not have a valid certificate"),
        ("Anyone who fails this test is left out.", "Halvenstow fails this test.", "fails this test"),
        (POLICY, "The standard terms of 60 days ended last month.", "Our standard terms are 60 days"),
        ("We do not sell it and do not lend it.", "We do sell it and do not lend it.", "We do not sell it and do not lend it"),
    ],
)  # fmt: skip
@pytest.mark.xfail(strict=True, reason="Known gap: rules cannot see that the sentence means something else")
def test_misuse_that_rules_do_not_catch(body, text, quote):
    """Listed here so that nobody forgets them. The second model that compares meaning is for these."""
    assert reasons(draft(text, (1, quote)), [("Policy", body)])


def test_the_whole_sentence_around_a_quote_is_shown():
    """A cut quote could leave out a condition, so the reader always gets the full sentence."""
    text = "Small suppliers are paid within 30 days once the request is agreed."
    d = draft(text, (1, "small suppliers within 30 days"))
    [kept] = check(d, [("Policy", POLICY)]).kept
    [(_, start, end)] = kept.quotes
    assert POLICY[start:end] == "We pay small suppliers within 30 days once the request is agreed."


@pytest.mark.parametrize("number", [0, -1, 3])
def test_a_passage_number_outside_the_list_is_not_accepted(number):
    assert reasons(draft("The average is 45 days.", (number, "an average of 45 days"))) == ["quote not found"]


@pytest.mark.parametrize(
    "word", ["eligible", "ineligible", "lawful", "illegal", "in breach", "non-compliant"]
)
def test_every_kind_of_verdict_needs_the_same_word_in_the_quote(word):
    assert reasons(draft(f"The average is {word}.", (2, "an average of 45 days"))) == [
        "verdict not in the quote"
    ]


@pytest.mark.parametrize(
    "word", ["cannot", "none", "without", "never", "nobody", "isn't", "refuses", "prohibited"]
)
def test_every_kind_of_not_needs_one_in_the_quote(word):
    assert reasons(draft(f"The average {word} matters.", (2, "an average of 45 days"))) == [
        "a 'not' that is not in the quote"
    ]


@pytest.mark.parametrize(
    ("body", "quotes", "text"),
    [
        ("The rate is 25 percent.", ["The rate is 25"], "The rate is £25."),
        ("The balance is −£50.", ["The balance is −£50"], "The balance is £50."),
        ("The policy allows refunds.", ["The policy allows refunds"], "Version 2 allows 2 refunds."),
        ("The budget is £50.", ["The budget is £50"], "The penalty is £50."),
        ("Staff may apply without a receipt.", ["Staff may apply without a receipt"], "Staff must apply without a receipt."),
        ("Teams may export records. Teams must retain invoices.", ["Teams may export records", "Teams must retain invoices"], "Teams must export records."),
        ("If the invoice is approved, the invoice must be paid.", ["the invoice must be paid"], "The invoice must be paid."),
        ("If licensed, drivers may park.", ["If licensed, drivers may park"], "Unless licensed, drivers may park."),
        ("Standard delivery costs £10 and express delivery costs £20.", ["Standard delivery costs £10 and express delivery costs £20"], "Standard delivery costs £20."),
        ("The deadline is 2025-03-04.", ["The deadline is 2025-03-04"], "The deadline is 2025-04-03."),
        ("You must not:\n\n- share records.", ["share records"], "You must share records."),
        ("Some workers receive £5 per day.", ["Some workers receive £5 per day"], "All workers receive £5 per day."),
        ("Acme pays suppliers.", ["Acme pays suppliers"], "Beta pays suppliers."),
        ("The charge is £10.", ["The charge is £10"], "The charge is £９９."),
        ("Payments are due.", ["Payments are due"], "Payments are due. refunds are guaranteed."),
    ],
)  # fmt: skip
def test_false_sentences_that_the_second_review_got_through(body, quotes, text):
    assert reasons(draft(text, *((1, q) for q in quotes)), [("Policy Version 2", body)])


@pytest.mark.parametrize(
    ("body", "text", "reason"),
    [
        ("Pilots check the rudder twice.", "Passengers check the rudder twice.", "a word in the quote is exchanged"),
        ("The fee covers the locker.", "The fee covers a towel.", "a word in the quote is exchanged"),
        ("The refund takes 9 days.", "The refund takes 9 weeks.", "number not in the quote"),
        ("Rinse the filter for 20 seconds.", "Rinse the filter for 20 minutes.", "a word in the quote is exchanged"),
        ("Lamb sells better than beef.", "Beef sells better than lamb.", "two things are exchanged"),
        ("The owner, not the tenant, pays the bill.", "The tenant, not the owner, pays the bill.", "two things are exchanged"),
        ("The date moved from March to May.", "The date moved from May to March.", "two things are exchanged"),
        ("Tea is served on Tuesday and soup on Friday.", "Tea is served on Friday.", "numbers are exchanged"),
        ("We wash red shirts, but the client irons blue ones.", "We wash blue shirts, but the client irons red ones.", "two things are exchanged"),
        ("Four of the nine lamps work.", "Every lamp works.", "wider than the quote"),
        ("Diesel vans need a permit.", "All vans need a permit.", "wider than the quote"),
        ("Dogs are banned from May to July.", "Dogs are banned.", "a condition in the quote is missing"),
        ("Guests who booked online can check in early.", "Guests can check in early.", "a condition in the quote is missing"),
        ("Orders cost 30% more at night.", "Orders cost 30% less at night.", "a limit or a duty is turned round"),
        ("Everyone finished in under four hours.", "Everyone finished in over four hours.", "a limit or a duty is turned round"),
        ("Clean the tank before you fill it.", "Clean the tank after you fill it.", "a limit or a duty is turned round"),
        ("Drivers may take a guest, but they do not get a room.", "Drivers must take a guest, but they do not get a room.", "a limit or a duty is turned round"),
        ("The crew is painting the hull.", "The crew has painted the hull.", "a plan is told as done"),
        ("The parts are due in June.", "The parts arrived in June.", "a plan is told as done"),
        ("Fares may change after June.", "Fares will go up after June.", "a possibility is told as certain"),
        ("Two gates did not open.", "The hall failed the drill because two gates did not open.", "verdict not in the quote"),
        ("Our price was the lowest of the five bids.", "We won the contract on price.", "a conclusion that is not in the quote"),
        ("Two gates did not open.", "The visit ended early because two gates did not open.", "a conclusion that is not in the quote"),
        ("We do not wash rugs that you repaired unless you ask.", "We wash rugs that you repaired even if you do not ask.", "a limit or a duty is turned round"),
    ],
)  # fmt: skip
def test_each_way_to_twist_a_quote_has_its_own_reason(body, text, reason):
    assert reasons(draft(text, (1, body.rstrip("."))), [("Notes", body)]) == [reason]


@pytest.mark.parametrize(
    ("body", "text"),
    [
        ("Lamb sells better than beef.", "Beef sells worse than lamb."),
        ("The owner, not the tenant, pays the bill.", "The bill is paid by the owner and not by the tenant."),
        ("The date moved from March to May.", "The date moved to May from March."),
        ("Tea is served on Tuesday and soup on Friday.", "On Friday there is soup."),
        ("Diesel vans need a permit.", "Every diesel van needs a permit."),
        ("Guests who booked online can check in early.", "Guests can check in early if they booked online."),
        ("The shop closes at 5pm.", "The shop shuts at 5pm."),
        ("The crew is painting the hull.", "The hull is being painted by the crew."),
        ("The temperature fell to -4 degrees.", "It was minus 4 degrees at the lowest point of the temperature."),
        ("The deadline is 2025-03-04.", "The deadline is 4 March 2025."),
        ("Everyone finished in under four hours.", "It took everyone less than four hours to finish."),
    ],
)  # fmt: skip
def test_a_right_rewording_passes_the_new_rules(body, text):
    assert reasons(draft(text, (1, body.rstrip("."))), [("Notes", body)]) == []


def test_two_large_numbers_that_differ_only_at_the_end_are_different():
    """Found by review: both were rounded to 28 digits before they were compared."""
    body = "The code is £123456789012345678901234567890."
    d = draft(
        "The code is £123456789012345678901234567891.", (1, "The code is £123456789012345678901234567890")
    )
    assert reasons(d, [("Notes", body)]) == ["number not in the quote"]


def test_with_only_the_hard_rules_a_soft_reason_no_longer_hides_a_hard_one():
    body = "Our standard terms are 60 days from receipt of a valid invoice."
    quotes = [Quote(passage=1, words=body)]
    soft = Statement(text="All of our terms are 60 days.", quotes=quotes)
    both = Statement(text="All of our terms in Ripon are 60 days.", quotes=quotes)
    draft, source = Draft(covers="all", statements=[soft, both]), [("Payment", body)]
    assert [r.reason for r in check(draft, source).removed] == ["wider than the quote"] * 2
    result = check(draft, source, only=HARD)
    assert [k.text for k in result.kept] == [soft.text]
    assert [r.reason for r in result.removed] == ["name not in the quote"]


@pytest.mark.parametrize(
    ("body", "text", "reason"),
    [
        ("Parking is not free.", "Parking is free.", "a 'not' in the quote is missing"),
        ("The site is not closed on Sundays.", "The site is closed on Sundays.", "a 'not' in the quote is missing"),
        ("Drivers must stop if wet.", "Drivers must stop.", "a condition in the quote is missing"),
        ("Wear gloves unless dry.", "Wear gloves.", "a condition in the quote is missing"),
        ("It was agreed on 1 March 1926.", "It was agreed on 1 March 2026.", "number not in the quote"),
    ],
)  # fmt: skip
def test_what_the_second_review_found(body, text, reason):
    draft = Draft(covers="all", statements=[Statement(text=text, quotes=[Quote(passage=1, words=body)])])
    assert [r.reason for r in check(draft, [("Site rules", body)]).removed] == [reason]


def test_short_years_and_a_condition_in_another_place_are_still_fine():
    for body, text in (
        ("It was agreed on 1/3/26.", "It was agreed on 1 March 2026."),
        ("Drivers must stop if wet.", "When it is wet, drivers must stop."),
    ):
        draft = Draft(covers="all", statements=[Statement(text=text, quotes=[Quote(passage=1, words=body)])])
        assert [r.reason for r in check(draft, [("Site rules", body)]).removed] == [], text


def test_a_condition_in_another_part_of_a_long_sentence_is_not_missing():
    body = "The permit should only be used in an emergency; the reduction must be based on an urgent need."
    said = {
        "the reduction must be based on an urgent need": ("The reduction has to rest on an urgent need.", []),
        "The permit should only be used in an emergency": (
            "You should use the permit.",
            ["a condition in the quote is missing"],
        ),
    }
    for words, (text, reasons) in said.items():
        draft = Draft(covers="all", statements=[Statement(text=text, quotes=[Quote(passage=1, words=words)])])
        assert [r.reason for r in check(draft, [("Site rules", body)]).removed] == reasons


@pytest.mark.parametrize(
    ("body", "words"),
    [
        ("You can leave early; but only if the shop is empty.", "You can leave early"),
        ("Only if the shop is empty: you can take a break; you can leave early.", "you can leave early"),
    ],
)
def test_a_condition_behind_a_semicolon_or_in_front_of_a_list_still_counts(body, words):
    draft = Draft(
        covers="all",
        statements=[Statement(text="You can leave early.", quotes=[Quote(passage=1, words=words)])],
    )
    assert [r.reason for r in check(draft, [("Shop", body)]).removed] == [
        "a condition in the quote is missing"
    ]
    # With a second check that reads the meaning it is a doubt, and that check decides
    [kept] = check(draft, [("Shop", body)], only=HARD).kept
    assert kept.doubt and "nly if the shop is empty" in kept.rests_on


def test_a_sentence_that_tells_the_condition_gives_no_doubt():
    body = "If it rains, the match is moved."
    quotes = [Quote(passage=1, words=body)]
    draft = Draft(covers="all", statements=[Statement(text="The match is moved if it rains.", quotes=quotes)])
    assert [k.doubt for k in check(draft, [("Club", body)], only=HARD).kept] == [False]


@pytest.mark.parametrize(
    ("body", "text", "reasons"),
    [
        ("I advise offering £85,000.", "Legal advised offering £85,000.", []),
        ("We sued the supplier.", "We took legal action.", []),
        ("The qualifying period is 26 weeks.", "You qualify in 26 weeks.", ["verdict not in the quote"]),
        ("We still use this clause.", "This clause remains legal.", ["verdict not in the quote"]),
        ("The new law covers this.", "The new law makes this legal.", ["verdict not in the quote"]),
        ("The clause is in every contract.", "The clause is legal.", ["verdict not in the quote"]),
        ("We may use this clause.", "It is legal to use this clause.", ["verdict not in the quote"]),
        ("We sent the form.", "We qualify for the form.", ["verdict not in the quote"]),
        (
            "The legal owner of the clause is the buyer.",
            "The clause is lawful.",
            ["verdict not in the quote"],
        ),
        ("The legal owner is the buyer.", "The legal owner is the buyer.", []),
        ("The clause is in every contract.", "The clause is Legal.", ["verdict not in the quote"]),
        ("The clause is in every contract.", "It is a legal clause.", ["verdict not in the quote"]),
        ("The clause is lawful.", "The clause is legal.", []),
        ("You worked here for 26 weeks.", "You are a qualifying employee.", ["verdict not in the quote"]),
        ("The qualifying period is 26 weeks.", "The qualifying period is 26 weeks.", []),
        (
            "Employees who are paid less still qualify for it.",
            "Low pay does not stop you qualifying for it.",
            [],
        ),
    ],
)
def test_the_name_of_a_department_is_no_verdict(body, text, reasons):
    draft = Draft(covers="all", statements=[Statement(text=text, quotes=[Quote(passage=1, words=body)])])
    assert [r.reason for r in check(draft, [("Note from Legal", body)], only=HARD).removed] == reasons


@pytest.mark.parametrize(
    ("quotes", "text", "kept"),
    [
        # The condition stands in a sentence that says nothing more about this than the other one
        (["You can take one week every year.", "You can only take leave in one week."], "You can take one week every year.", True),
        (["A permit lasts for one shift. Someone must watch the area after the work ends."], "Someone must watch the area after the work finishes.", True),
        (["The buyer may, if it chooses to, shorten the period to ten days."], "The buyer may shorten the period to ten days.", True),
        (["You can only take leave in one week.", "Leave is paid."], "You can take leave in one week.", False),
        (["The buyer may, if it is urgent, shorten the period to ten days."], "The buyer may shorten the period to ten days.", False),
        (["Tell the desk if you want to cancel."], "Tell the desk.", False),
        (["You can take unpaid leave. This only counts after one year."], "You can take unpaid leave.", False),
        (["You can take unpaid leave.", "However, you need a year of service if you are new."], "You can take unpaid leave.", False),
    ],
)  # fmt: skip
def test_a_condition_counts_only_where_the_sentence_comes_from(quotes, text, kept):
    sources = [("Rules", q) for q in quotes]
    draft = Draft(covers="all", statements=[Statement(text=text, quotes=[Quote(passage=n, words=q) for n, q in enumerate(quotes, 1)])])  # fmt: skip
    assert bool(check(draft, sources).kept) == kept


def test_the_word_may_after_a_number_is_no_date():
    body = "If you are under 18, you cannot work more than 8 hours a day."
    text = "Someone under 18 may not work more than 8 hours a day."
    statement = Statement(text=text, quotes=[Quote(passage=1, words=body)])
    assert not check(Draft(covers="all", statements=[statement]), [("Hours", body)], only=HARD).removed


@pytest.mark.parametrize(
    ("body", "text", "quote", "kept"),
    [
        # Found by review: the 25 of 2025 proved an amount
        ("On 4 June 2025 the board approved applications.", "On 4 June 2025 the board approved 25 applications.", "the board approved applications", False),
        ("On 4 June 2025 the board met.", "The board met on 4 June 2025.", "the board met", True),
        # Found by review: "dollars" was no unit, so 25 of them proved £25
        ("The fee is 25 dollars.", "The fee is £25.", "The fee is 25 dollars", False),
        ("The fee is 25 dollars.", "The fee is $25.", "The fee is 25 dollars", True),
        ("The value is 1,500,000 GBP in total.", "The value is £1.5 million.", "The value is 1,500,000 GBP", True),
    ],
)  # fmt: skip
def test_a_number_from_a_date_or_in_another_currency_proves_nothing(body, text, quote, kept):
    assert (reasons(draft(text, (1, quote)), [("Notes", body)]) == []) == kept


def test_the_line_above_a_list_with_stars_belongs_to_its_items():
    body = "You must not:\n* Share passwords.\n* Prop doors open."
    assert "a 'not' in the quote is missing" in reasons(
        draft("Share passwords.", (1, "Share passwords")), [("Rules", body)]
    )
