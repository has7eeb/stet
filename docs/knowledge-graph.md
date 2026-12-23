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

Every row names the sentence that proves it. When a document is deleted or loaded again, its rows go with it. **Build the graph again after each load.** Until then the warnings of that access group are missing (see below).

## Who sees a row

The database decides, with the same access rule as for passages. A link or a finding is about two documents, so a person must be able to read both.

That is not enough on its own. A hidden document could still change what a person sees, for example by being the nearest match of a sentence and pushing another match out. So a row that needs the access groups X and Y is worked out from the documents of X and Y only. Whoever sees the row may read all of them. A test builds the graph with and without a hidden group and checks that everybody else sees exactly the same rows.

The same holds later. A finding rests on all documents of its groups, not only on the two that it shows: which figure is an old one can come from a third. So when a document moves to another group or is deleted, the database removes every finding of the group that it leaves. The next build makes them again without it.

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

When a document gives two different days for the same replacement, the later one counts. Only then is it sure that the old document no longer applies.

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
| same meaning | Both give the same one figure, or the same words | no |
| replaced | One no longer applies, or it repeats a figure that was replaced | yes |
| not in force yet | One is a draft, has not started, or says that it counts from a later day | yes |
| different scope | Each is about its own customer, period or case | yes |
| real conflict | Both apply and they differ | yes, first |
| unclear | The rules cannot tell | no |

A plan with a later year in its title ("Plan 2026") comes after the one with an earlier year, also when it does not say so.

Dates are not stored in the label. They are looked at when a finding is read, so a question about last year gets the label of last year.

"Unclear" stays in the database for a judge: anything that gets two statements and gives back a label with a reason (`Judge` in [`compare.py`](../src/stet/graph/compare.py)). It is asked only about "unclear" and "real conflict". There is no judge yet, only a scripted one in the tests.

A free local model was tried as the judge (`nli-large`, the one that checks answers). It got one sentence with the figure of the other, and was asked whether it follows. Of 1,962 open pairs, 1,698 are two texts of one outside publisher and stay open anyway. Of the rest, those with one clear figure on each side could be asked. It called 15 pairs with different figures the same question, and by hand 4 of them are. When it had to be sure in both directions it called 1, which was wrong. So it is not used.

## How good it is

Measured on 23 December 2026. "By hand" means that the builder read the sentences. Nobody else checked that, so treat these as estimates.

| What | How it was measured | Result |
|---|---|---|
| Links found | 55 links listed by hand before the rules were changed | 44 of 55. Of the 34 that name the document plainly, 32 |
| Links that are right | Random 60, by hand | 57 of 60. The causes of the 3 were then fixed |
| Facts that are right | Random 120, 20 of each kind, by hand | 115 of 120 |
| Planted pairs found | 28 pairs made from the answer key of the example company | 24 of 28 (86%), and 19 of 28 (68%) as a warning |
| Warnings between planted sentences that have the right label | The same key | 20 of 22 (91%) |
| Warnings "replaced" that are right | All 38 that were in no earlier sample, by hand | 29 of 38 (76%) |
| Warnings "different scope" that are right | Random 40 that were in no earlier sample, by hand | 38 of 40 (95%) |
| Warnings "real conflict" that are right | All 4 there are today, by hand | 2 of 4 |
| Warnings "not in force yet" that are right | All 5 there are today, by hand | 4 of 5 |

The samples for "replaced" and "different scope" were read before the last changes. The number of warnings of each kind then stayed nearly the same: the last change touched eight pairs.

The targets were 80% of the warnings right and 70% of the planted ones found.

- **Planted ones:** 86% are found, but only 68% are shown as a warning. One more would be needed, so counted that way the target is **missed**. Before the last changes it was 71%. The one that was lost had the wrong label: both sentences give the same new figure, and the warning said that they were about different customers.
- **Warnings that are right:** 91% between planted sentences. In all documents the target is met only when the easy label "different scope" is counted too. "Replaced" (76%) and "real conflict" (2 of 4) alone **miss it**.

The files are [phase-3-links.json](results/phase-3-links.json) and [phase-3-findings.json](results/phase-3-findings.json).

## The GraphRAG experiment

GraphRAG means that the search also follows a graph: when it finds one document, it looks at the documents that are connected to it. We tested this small and outside the product, in `scripts/graph_experiment.py`. Stet itself does not search this way.

Three ways were compared on 100 documents and 36 questions that need 87 pieces of evidence together. 13 of them need several documents one after the other and 9 ask for an overview, because those are the questions that GraphRAG is made for.

- **Search:** the search by meaning that Stet uses, without the search by words.
- **Typed links:** the search, and then the documents that its best results refer to, replace or repeat.
- **Names:** the search, and then the passages that share rare names with the best results. This is the usual form of GraphRAG, with rules in the place of a model that reads the names.

| Questions with all of their evidence | Search | Typed links | Names |
|---|---|---|---|
| In the first eight | 26 of 36 | 27 of 36 | 27 of 36 |
| In the first twelve | 29 of 36 | 30 of 36 | 29 of 36 |
| In the first eight, after the second sort | 27 of 36 | 28 of 36 | 28 of 36 |
| In the first twelve, after the second sort | 28 of 36 | 29 of 36 | 29 of 36 |

**Result: no graph in the search.** A graph wins one question at most. The rule for keeping a part was written before: at least three questions more in the first eight. It was measured three times, the last time after all corrections to the links, and the result did not change.

**What the links are for.** They tell which document replaced another one and from which day, they carry the warnings about two documents that differ, and the investigator can follow them. That is where they are kept.

**Not tested yet:** names that a model has read from the text, instead of rules. That needs paid calls: 107 calls, at most $0.18. The raw figures are in [phase-3-graph.json](results/phase-3-graph.json).

## Known limits

- **What the rules cannot see.** "The approval limit is £500,000 now" and "A Bid Manager can approve a bid up to £250,000" share one word. The rules say "unclear". This needs a judge that understands both sentences.
- **Who has to do it.** "Managers must give 12 weeks' notice" and "Employees must give 21 days' notice" are called a conflict. The rules do not see that the two are about different people.
- **What the wrong warnings have in common.** Most are pairs of old and new government notes where both sentences tell a piece of history, or where the figure is only part of the sentence. The label "replaced" is true for the notes and says nothing useful about the sentences.
- **"Different scope" is frequent.** There are about 1,150 of them, mostly two tender notices with their own closing dates. They are right and rarely interesting, so a page should show them quietly.
- **Links by meaning only.** A message that describes a document without its title gives no link. 1 of 7 such links is found.
- **Two titles in one.** "The Sourcing Playbook" is not found, because the title is "The Sourcing and Consultancy Playbooks".
- **A figure without its unit** ("a threshold of 55 or fewer") is not a fact.
