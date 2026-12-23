# The knowledge graph: facts, links and findings

After the documents of a workspace are loaded, one job reads all of them and writes three kinds of rows:

| Row | What it says | Example |
|---|---|---|
| Fact | A sentence gives an amount, a date or a duty | "Our standard terms are 60 days" gives 60 days |
| Link | One document names another | "This note replaces note 15 from 1 October 2025" |
| Finding | Two sentences answer the same question, and how they relate | Six years in one policy, seven years in another |

```
uv run python -m stet.graph.build bids hr
```

It takes 10 to 30 seconds for 9,511 passages. The first run takes about three minutes, because each statement needs a vector. The rules are plain code. No paid model is used.

Every row names the sentence that proves it. When a document is deleted or loaded again, its rows go with it.

## Who sees a row

The database decides, with the same access rule as for passages. A link or a finding is about two documents, so a person must be able to read both.

That is not enough on its own. A hidden document could still change what a person sees, for example by being the nearest match of a sentence and pushing another match out. So a row that needs the access groups X and Y is worked out from the documents of X and Y only. Whoever sees the row may read all of them. A test builds the graph with and without a hidden group and checks that everybody else sees exactly the same rows.

## Facts

There are six kinds: money, percentage, duration, date, number and duty. A number is kept only when it counts something, such as "14 characters". Before that rule there were 9,330 number facts, mostly paragraph and page numbers. Now there are about 620.

A duty is an order or a ban ("must", "must not"). "May" is kept as something allowed or possible.

## Links

| Kind | When |
|---|---|
| replaces | The document says that it replaces another one |
| applies to | The document says that it applies to a named one |
| refers to | It names the other document in any other way |
| repeats | Both give the same figure for the same question |

Anyone can write "this replaces the policy" in a chat message. So a replacement changes dates only when it is **confirmed**: it is said by one of the two documents, outside a draft, and the source of the newer document is at least as strong as the source of the older one. Any other claim is shown as a claim. The rule is in one place, the view `stet.replacements`.

A page from an outside publisher is never linked to a paper of the organisation. It cannot know that paper, and ordinary words such as "a statement of health and safety policy" only look like its title.

## Findings

Two sentences are compared when four things are true:

1. They are close in meaning, and each is the closest one to the other in its own document.
2. They share at least half of their subject words. Units and words such as "before" do not count.
3. They count the same thing. "14 characters" is not compared with "14 days".
4. A row of a table is compared with the same row only.

Then the rules give one of six labels:

| Label | Meaning | Shown as a warning |
|---|---|---|
| same meaning | Both give the same figure | no |
| replaced | One no longer applies, or it repeats a figure that was replaced | yes |
| not in force yet | One is a draft or has not started | yes |
| different scope | Each is about its own customer, period or case | yes |
| real conflict | Both apply and they differ | yes, first |
| unclear | The rules cannot tell | no |

Dates are not stored in the label. They are looked at when a finding is read, so a question about last year gets the label of last year.

"Unclear" stays in the database for a judge: anything that gets two statements and gives back a label with a reason (`Judge` in [`compare.py`](../src/stet/graph/compare.py)). It is asked only about "unclear" and "real conflict". There is no judge yet, only a scripted one in the tests.

## How good it is

Measured on 23 December 2026. "By hand" means that the builder read the sentences. Nobody else checked that, so treat these as estimates.

| What | How it was measured | Result |
|---|---|---|
| Links found | 55 links listed by hand before the rules were changed | 44 of 55. Of the 34 that name the document plainly, 32 |
| Links that are right | Random 60, by hand | 57 of 60. The causes of the 3 were then fixed |
| Facts that are right | Random 120, 20 of each kind, by hand | 115 of 120 |
| Planted pairs found | 28 pairs made from the answer key of the example company | 24 of 28 (86%), and 20 of 28 (71%) as a warning |
| Warnings between planted sentences that have the right label | The same key | 18 of 23 (78%) |
| Warnings "replaced" that are right | All 38 that were in no earlier sample, by hand | 29 of 38 (76%) |
| Warnings "different scope" that are right | Random 40 that were in no earlier sample, by hand | 38 of 40 (95%) |
| Warnings "real conflict" that are right | All 4 there are today, by hand | 3 of 4 |

The targets were 80% of the warnings right and 70% of the planted ones found. The second is met. The first is met only when the easy label "different scope" is counted too. For "replaced" and "real conflict" alone it is **missed by a few points**.

The files are [phase-3-links.json](results/phase-3-links.json) and [phase-3-findings.json](results/phase-3-findings.json).

## Known limits

- **What the rules cannot see.** "The approval limit is £500,000 now" and "A Bid Manager can approve a bid up to £250,000" share one word. The rules say "unclear". This needs a judge that understands both sentences.
- **What the wrong warnings have in common.** Most are pairs of old and new government notes where both sentences tell a piece of history, or where the figure is only part of the sentence. The label "replaced" is true for the notes and says nothing useful about the sentences.
- **"Different scope" is frequent.** There are about 1,150 of them, mostly two tender notices with their own closing dates. They are right and rarely interesting, so a page should show them quietly.
- **Links by meaning only.** A message that describes a document without its title gives no link. 1 of 7 such links is found.
- **Two titles in one.** "The Sourcing Playbook" is not found, because the title is "The Sourcing and Consultancy Playbooks".
- **A figure without its unit** ("a threshold of 55 or fewer") is not a fact.
