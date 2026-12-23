from stet.ingest.model import Block
from stet.ingest.passages import make_passages


def words(n, start="word"):
    return " ".join(f"{start}{i}" for i in range(n))


def test_short_blocks_under_one_heading_are_joined():
    out = make_passages([Block(heading="A", text="One."), Block(heading="A", text="Two.")])
    assert [(p.heading, p.body) for p in out] == [("A", "One.\nTwo.")]


def test_a_new_heading_starts_a_new_passage():
    assert len(make_passages([Block(heading="A", text="One."), Block(heading="B", text="Two.")])) == 2


def test_passages_stop_at_the_target_size():
    blocks = [Block(heading="A", text=words(80, f"b{i}-")) for i in range(5)]
    sizes = [len(p.body.split()) for p in make_passages(blocks, target=160, limit=240)]
    assert sizes == [160, 160, 80]


def test_a_very_long_block_is_cut_at_sentence_ends():
    text = " ".join(f"{words(29, f's{i}-')} end." for i in range(20))
    out = make_passages([Block(heading="A", text=text)], target=160, limit=240)
    assert all(len(p.body.split()) <= 240 for p in out)
    assert all(p.body.endswith("end.") for p in out)


def test_no_word_is_lost_or_changed():
    blocks = [
        Block(heading="A", text=words(500)),
        Block(heading="A", text="£5 million, 10% (or “equivalent”)."),
    ]
    assert " ".join(p.body for p in make_passages(blocks)).split() == " ".join(b.text for b in blocks).split()


def test_the_first_page_number_is_kept():
    assert (
        make_passages([Block(heading="A", text="x", page=3), Block(heading="A", text="y", page=4)])[0].page
        == 3
    )


def test_a_passage_never_covers_two_pages():
    """The page number is shown beside the quote, so it must be right for every word of the passage."""
    made = make_passages([Block(text="End of page one.", page=1), Block(text="Start of page two.", page=2)])
    assert [(p.page, p.body) for p in made] == [(1, "End of page one."), (2, "Start of page two.")]
