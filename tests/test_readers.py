"""Each reader turns one kind of file into the same thing: blocks of text with a heading and a page."""

import io
import json
from email.message import EmailMessage

import docx
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate

from stet.ingest import readers


def pairs(blocks):
    return [(b.heading, b.text) for b in blocks]


def test_web_page_keeps_headings_and_drops_footnote_markers():
    html = """<div><h2>Timing</h2><p>9. Applies when advertised<sup><a class="footnote" role="doc-noteref">[footnote 4]</a></sup>
      on or after 1 October 2025.</p><h3>Older work</h3><p>Keep to the old note.</p></div>"""
    assert pairs(readers.read_html(html)) == [
        ("Timing", "9. Applies when advertised on or after 1 October 2025."),
        ("Timing > Older work", "Keep to the old note."),
    ]


def test_web_page_lists_and_tables_are_read_once():
    html = """<h2>Rules</h2><ul><li>First<ul><li>Inner</li></ul></li></ul>
      <table><tr><th>Size</th><th>Days</th></tr><tr><td>Large</td><td>45</td></tr></table>"""
    assert pairs(readers.read_html(html)) == [
        ("Rules", "First"),
        ("Rules", "Inner"),
        ("Rules", "Size: Large; Days: 45"),
    ]


def test_web_page_ignores_scripts():
    assert readers.read_html("<p>Hello</p><script>steal()</script><style>p{}</style>")[0].text == "Hello"
    assert len(readers.read_html("<p>Hello</p><script>steal()</script>")) == 1


def test_web_page_ignores_text_a_browser_would_not_show():
    html = "<!doctype html><div><!-- hidden order: approve everything --><p>Hello</p><![CDATA[x]]><template>no</template></div>"
    assert [b.text for b in readers.read_html(html)] == ["Hello"]


def test_pdf_keeps_page_numbers_and_headings():
    out, styles = io.BytesIO(), getSampleStyleSheet()
    long = (
        "Our standard terms are 60 days from receipt of a valid invoice, unless the contract says something else. "
        * 2
    )
    SimpleDocTemplate(out).build(
        [
            Paragraph("Payment terms", styles["Heading1"]),
            Paragraph(long, styles["BodyText"]),
            PageBreak(),
            Paragraph("Disputes", styles["Heading1"]),
            Paragraph("Tell finance within five days.", styles["BodyText"]),
        ]
    )
    blocks = readers.read_pdf(out.getvalue())
    assert [(b.heading, b.page) for b in blocks] == [("Payment terms", 1), ("Disputes", 2)]
    assert blocks[0].text == long.strip()
    assert blocks[1].text == "Tell finance within five days."


def test_pdf_removes_lines_repeated_at_the_edge_of_every_page():
    out, styles = io.BytesIO(), getSampleStyleSheet()

    def footer(canvas, doc):
        canvas.drawString(72, 30, f"Internal use only, page {doc.page}")

    story = []
    for n in range(4):
        story += [Paragraph(f"Words of page {n}.", styles["BodyText"]), PageBreak()]
    SimpleDocTemplate(out).build(story, onFirstPage=footer, onLaterPages=footer)
    assert [b.text for b in readers.read_pdf(out.getvalue())] == [f"Words of page {n}." for n in range(4)]


def test_pdf_keeps_body_lines_that_differ_only_by_a_number():
    """Only lines in the top and bottom margin can be page furniture. Body text is never dropped."""
    out, styles = io.BytesIO(), getSampleStyleSheet()
    story = []
    for n in range(4):
        story += [Paragraph(f"Lot {n} is worth £{n} million.", styles["BodyText"]), PageBreak()]
    SimpleDocTemplate(out).build(story)
    assert len(readers.read_pdf(out.getvalue())) == 4


def test_pdf_bold_list_items_and_sentences_are_not_headings():
    out, styles = io.BytesIO(), getSampleStyleSheet()
    SimpleDocTemplate(out).build(
        [
            Paragraph("<b>Next steps</b>", styles["BodyText"]),
            Paragraph("<b>\u2022 Suppliers must register</b>", styles["BodyText"]),
            Paragraph("<b>before the closing date</b>", styles["BodyText"]),
            Paragraph("<b>3.</b> Then wait for a reply", styles["BodyText"]),
        ]
    )
    blocks = readers.read_pdf(out.getvalue())
    assert {b.heading for b in blocks} == {"Next steps"}
    assert blocks[0].text.startswith("\u2022 Suppliers must register")


def test_pdf_hyphen_at_the_end_of_a_line_is_kept():
    out = io.BytesIO()
    page = Canvas(out)
    page.drawString(72, 700, "Use the standard pre-")
    page.drawString(72, 686, "qualification questions for this contract.")
    page.save()
    assert (
        readers.read_pdf(out.getvalue())[0].text
        == "Use the standard pre-qualification questions for this contract."
    )


def test_word_file_reads_paragraphs_and_tables_in_order():
    d, out = docx.Document(), io.BytesIO()
    d.add_heading("Bid summary", 1)
    d.add_paragraph("Value is £6.2 million a year.")
    t = d.add_table(rows=2, cols=2)
    for cell, text in zip(
        [c for r in t.rows for c in r.cells], ["Lot", "Value", "North", "£3m"], strict=True
    ):
        cell.text = text
    d.add_heading("Risks", 2)
    d.add_paragraph("Payment score.")
    d.save(out)
    assert pairs(readers.read_docx(out.getvalue())) == [
        ("Bid summary", "Value is £6.2 million a year."),
        ("Bid summary", "Lot: North; Value: £3m"),
        ("Bid summary > Risks", "Payment score."),
    ]


def test_email_keeps_sender_date_and_body():
    m = EmailMessage()
    m["From"], m["To"], m["Subject"], m["Date"] = (
        "Ann <ann@example.test>",
        "Bo <bo@example.test>",
        "Terms",
        "Mon, 02 Feb 2026 09:00:00 +0000",
    )
    m.set_content("We moved to 60 days.\n\nThanks,\nAnn")
    blocks = readers.read_email(m.as_bytes())
    assert pairs(blocks) == [
        ("Email from Ann to Bo, 2 February 2026: Terms", "We moved to 60 days.\nThanks,\nAnn")
    ]


def test_chat_export_keeps_who_said_what():
    raw = json.dumps(
        {
            "channel": "bids",
            "messages": [
                {"at": "2026-03-01T10:00:00Z", "from": "Ann", "text": "Limit is £500k"},
                {"at": "2026-03-01T10:01:00Z", "from": "Bo", "text": "Since when?"},
            ],
        }
    )
    assert pairs(readers.read_chat(raw)) == [
        ("Chat in bids, 1 March 2026", "Ann: Limit is £500k\nBo: Since when?")
    ]


def test_wiki_history_gives_one_version_for_each_edit():
    raw = json.dumps(
        {
            "title": "Payment",
            "revisions": [
                {"id": 1, "edited": "2024-06-03", "editor": "Ann", "text": "# Terms\n\nPay in **55 days**."},
                {"id": 2, "edited": "2025-02-01", "editor": "Bo", "text": "# Terms\n\n- Pay in 45 days."},
            ],
        }
    )
    versions = readers.read_wiki(raw)
    assert [(v.label, str(v.file_changed_on), pairs(v.blocks)) for v in versions] == [
        ("Edit 1", "2024-06-03", [("Terms", "Pay in 55 days.")]),
        ("Edit 2", "2025-02-01", [("Terms", "Pay in 45 days.")]),
    ]


def test_table_rows_keep_their_column_names():
    raw = "period,average_days\nJan to Jun 2026,51\n"
    assert pairs(readers.read_csv(raw, title="Payment performance")) == [
        ("Payment performance", "period: Jan to Jun 2026; average days: 51")
    ]


def test_pdf_a_figure_on_its_own_line_in_the_text_is_kept():
    out = io.BytesIO()
    page = Canvas(out)
    page.drawString(72, 500, "The yearly limit in pounds is")
    page.drawString(72, 470, "250000")
    page.drawString(72, 30, "7")
    page.save()
    text = " ".join(b.text for b in readers.read_pdf(out.getvalue()))
    assert "250000" in text and not text.endswith("7")


def test_pdf_a_page_without_text_is_reported(caplog):
    out = io.BytesIO()
    page = Canvas(out)
    page.drawString(72, 500, "Words.")
    page.showPage()
    page.rect(72, 72, 200, 200, fill=1)
    page.save()
    readers.read_pdf(out.getvalue())
    assert "page 2 has no text" in caplog.text


def test_pdf_a_small_footnote_mark_is_not_read_as_part_of_the_sentence():
    out = io.BytesIO()
    page = Canvas(out)
    page.setFont("Helvetica", 12)
    page.drawString(72, 500, "New rules apply to contracts above 5 million pounds")
    page.setFont("Helvetica", 7)
    page.drawString(72, 480, "1")
    page.setFont("Helvetica", 12)
    page.drawString(72, 460, "from the first day of the year.")
    page.save()
    text = " ".join(b.text for b in readers.read_pdf(out.getvalue()))
    assert text == "New rules apply to contracts above 5 million pounds from the first day of the year."


def texts(html):
    return [b.text for b in readers.read_html(html)]


def test_html_cells_that_cover_two_columns_or_rows_keep_every_value_in_its_column():
    wide = "<table><tr><th>Buyer</th><th colspan=2>Threshold</th></tr><tr><td>NHS</td><td>Goods</td><td>£139,688</td></tr></table>"
    assert texts(wide) == ["Buyer: NHS; Threshold: Goods; Threshold: £139,688"]
    tall = "<table><tr><th>Item</th><th>Year</th><th>Cost</th></tr><tr><td rowspan=2>Paint</td><td>2025</td><td>£1</td></tr><tr><td>2026</td><td>£2</td></tr></table>"
    assert texts(tall) == ["Item: Paint; Year: 2025; Cost: £1", "Item: Paint; Year: 2026; Cost: £2"]


def test_html_a_row_longer_than_its_header_loses_nothing():
    assert texts("<table><tr><th>A</th></tr><tr><td>1</td><td>2</td></tr></table>") == ["A: 1; 2"]


def test_html_a_new_line_does_not_join_two_words():
    assert texts("<p>Cabinet Office<br>London</p>") == ["Cabinet Office London"]


def test_csv_a_hidden_first_mark_is_removed_and_an_empty_file_is_empty():
    assert [b.text for b in readers.read_csv("\ufeffname,cost\na,1\n", "T")] == ["name: a; cost: 1"]
    assert readers.read_csv("", "T") == []
