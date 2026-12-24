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

1. They are close in meaning, and each is the closest one to the other in its own document. When every subject word of a short sentence, and at least three, stands in the longer one, they may be a little less close.
2. They share at least half of their subject words. Units and words such as "before" do not count.
3. They count the same thing. "14 characters" is not compared with "14 days".
4. A row of a table is compared with the same row only.

Then the rules give one of six labels:

| Label | Meaning | Can be shown as a warning |
|---|---|---|
| same meaning | Both give the same one figure, or the same words | no |
| replaced | One no longer applies, or it repeats a figure that was replaced | yes |
| not in force yet | One is a draft, has not started, or says that it counts from a later day | yes |
| different scope | Each is about its own customer, period or case | only when it is an exception to a general rule, see below |
| real conflict | Both apply and they differ | yes, first |
| unclear | The rules cannot tell | no |

A plan with a later year in its title ("Plan 2026") comes after the one with an earlier year, also when it does not say so.

Three things are never a reason for a warning of two cases or two prices:

- **A name in two notes of one outside publisher.** Its notes are for everybody, so a name in one of them is an example or a law.
- **Another code in front of the same subject.** "ABC 02/23: Steel" is a later note than "ABC 11/16: Steel" and not another case.
- **A price that says something else about VAT.** £1,200 with VAT and £1,000 without a word about VAT cannot be compared.

Dates are not stored in the label. They are looked at when a finding is read, so a question about last year gets the label of last year.

"Unclear" stays in the database for a judge: anything that gets two statements and gives back a label with a reason (`Judge` in [`compare.py`](../src/stet/graph/compare.py)). It is asked only about "unclear" and "real conflict". There is no judge yet, only a scripted one in the tests.

A free local model was tried as the judge (`nli-large`, the one that checks answers). It got one sentence with the figure of the other, and was asked whether it follows. Of 1,962 open pairs, 1,698 are two texts of one outside publisher and stay open anyway. Of the rest, those with one clear figure on each side could be asked. It called 15 pairs with different figures the same question, and by hand 4 of them are. When it had to be sure in both directions it called 1, which was wrong. So it is not used.

## What a reader sees

A warning is useful when it changes what a reader does. In a sample of 40 warnings that somebody read in Phase 3, 9 were. The rest were true and of no use: two tender notices with their own closing dates, or two old notes that both ended years ago. So since Phase 3.1 a finding is shown only when it passes `needed` in [`applies.py`](../src/stet/answer/applies.py):

| The finding | Shown |
|---|---|
| Real conflict on the day of the question | always |
| Different scope | only between two collections, and when both sides can apply. An exception for one customer stands in a contract, and the general rule in a policy. Two papers of one collection are two months or two customers |
| Replaced, or not in force yet | yes, with one exception: neither side applies and something newer has started, because the warning leaves out the rule that counts |
| Two kinds of amount in the same two sentences | one warning and not two |

**The filter stands where a warning is shown, and not where a finding is saved.** What is useful depends on the day of the question, and the findings are saved once after a load. The writing model gets the same short list as the reader.

| | Before | Now |
|---|---|---|
| Warnings in the example company, on 24 December 2026 | 1,211 | 77 |
| Warnings at the ferry company (seen material) | 59 | 25 |
| Useful, random 40 of all | 9 of 40, by a reader | 35 of 40, by the builder. Not independent |
| Planted pairs with the label real conflict, replaced or not in force yet, shown with the right label | 17 of 23 | 16 of 23 |
| The same at the ferry company (seen material) | 19 of 37 | 22 of 37 |
| All planted pairs that are shown | 20 of 28 (71%) | 16 of 28 (57%) |
| Invented pairs that differ and are shown, open and put aside | 12 of 12, 10 of 12 | 11 of 12, 8 of 12 |

**What it costs.** Three planted pairs of "different scope" are hidden, because both papers stand in one collection. One "replaced" pair compares version 1 with version 2 while version 3 applies. The reader is shown version 1 against version 3 there. Among the invented pairs, "the committee set the price at £18" and "raised it from £18 to £21" are hidden, because the rules wrongly call two minutes two cases. So the target of 70% of the planted pairs shown is **no longer met**, and that is on purpose.

**Two new kinds of figure.** A weight ("15 kg") and a price of nothing ("free of charge", "no extra fare") are facts now. They bring the 3 pairs more at the ferry company, and no other warning anywhere. Both were chosen after the missed pairs had been read, so this is no proof.

**One filter was taken out after the review.** It hid two sentences that only differ in days that are over: "for bids from 1 April 2024", "for bids from 1 October 2025". Such a day can still decide a case, so these pairs are shown again. The sample of 40 was drawn with that filter and before the two new kinds of figure.

The files are [phase-3.1-findings.json](results/phase-3.1-findings.json), [phase-3.1-seen-findings-org.json](results/phase-3.1-seen-findings-org.json), [phase-3.1-cases-tuning.json](results/phase-3.1-cases-tuning.json) and [phase-3.1-cases-aside.json](results/phase-3.1-cases-aside.json).

## How good it is

This section is about the findings that are saved, before the filter.

Measured on 23 December 2026. "By hand" means that the builder read the sentences. Nobody else checked that, so treat these as estimates.

| What | How it was measured | Result |
|---|---|---|
| Links found | 55 links listed by hand before the rules were changed | 44 of 55. Of the 34 that name the document plainly, 32 |
| Links that are right | Random 60, by hand | 57 of 60. The causes of the 3 were then fixed |
| Facts that are right | Random 120, 20 of each kind, by hand | 115 of 120 |
| Planted pairs found | 28 pairs made from the answer key of the example company | 24 of 28 (86%), and 20 of 28 (71%) as a warning. Before the last round 19 (68%) |
| Warnings between planted sentences that have the right label | The same key | 20 of 23 (87%). A warning about another amount in the same two sentences does not count since the last review. Before, it was 21 |
| Invented pairs with the right label | 18 pairs that somebody else wrote, open while the rules were changed | 11 of 18 (61%), before 9 (50%) |
| Warnings between these pairs that are right | The same 18 | 10 of 13 (77%), before 9 of 14 (64%). All 12 pairs that differ are shown |
| **Invented pairs that were put aside, run once** | 18 other pairs by the same writer, unseen while the rules were changed | **6 of 18 have the right label (33%), 4 of 11 warnings are right (36%).** 10 of the 12 pairs that differ are shown |
| All warnings that are right | Random 40 of all, by hand, another 40 after the change | 39 of 40, before 36 of 40 |
| Warnings "replaced" that are right | All 38 that were in no earlier sample, by hand | 29 of 38 (76%) |
| Warnings "different scope" that are right | Random 40 that were in no earlier sample, by hand | 38 of 40 (95%) |
| Warnings "real conflict" that are right | All 4 there are today, by hand | 2 of 4 |
| Warnings "not in force yet" that are right | All 5 there are today, by hand | 4 of 5 |

The samples for "replaced" and "different scope" alone were read before the last round. That round took away 64 "different scope" warnings and added 3. The other labels kept their numbers.

The targets were 80% of the warnings right and 70% of the planted ones found.

- **Planted ones:** 86% are found and 71% are shown as a warning, so the target is met, by one pair. Another 21 pairs of quotes in the answer key hold no amount that the rules read, and in about 4 of those both sides do give a figure, such as "average days to pay: 53". Counted with these, 24 of 32 are found (75%) and 20 of 32 are shown (62%). The rule that won this pair is general, but it was made after looking at the pair. The list that is put aside must confirm it.
- **Warnings that are right:** 87% between planted sentences. In all documents the target is met only when the easy label "different scope" is counted too. "Replaced" (76%) and "real conflict" (2 of 4) alone **miss it**.

- **New pairs:** the rules find most disagreements in texts that they have not seen (10 of 12), and often name the wrong kind. The target is **missed** there by far. Treat the label as a hint, and read the two sentences, which always stand next to it.

After that run we read the mistakes and changed three things: two papers of one place ("Wedding barn: booking conditions" and "Wedding barn: guide for the office") are no longer two cases, "will rise in March 2027" is a first day, and working days are not held against calendar days. The same 18 pairs then give 9 right labels and 6 of 10 right warnings. That is no fair test any more. The change cost one label on the pairs that were open before, because it was right there for the wrong reason. The planted pairs did not change.

The files are [phase-3-links.json](results/phase-3-links.json), [phase-3-findings.json](results/phase-3-findings.json) and [phase-3-cases-tuning.json](results/phase-3-cases-tuning.json). The invented pairs are loaded one by one into an empty database of their own by `scripts/measure_cases.py`.

### Why pairs are missed

| Cause | Pairs | What was done |
|---|---|---|
| The rules do not see that both answer one question | 4 planted (limits for accidents, paying, approval, repairs) | The repair times are found now. The other 3 are still "unclear" |
| Both sentences stand in the same version of one document | 2 planted | Nothing. Only different versions are compared |
| The meaning is too far apart (a margin in general, and "for this bid only") | 1 planted | Nothing |
| Both sentences give the figure that is in force today | 2 planted | Nothing. The list expects "replaced", but both say 60 days, or both say £6.2 million. A warning would be wrong |
| "This notice replaces the prices of 2025" did not match the title "Prices 2025" | 1 invented | Fixed |
| The end stands only in the sentence: "Until 30 June 2026" | 1 invented | Fixed |
| VAT was taken for the name of a customer | 1 invented | Fixed |
| "Once the new vans are here", and the day in the next sentence | 1 invented | Nothing. It is called a real conflict |
| "The lift", in a hotel with two lifts | 1 invented | Nothing. It is called a real conflict |

Tried and taken out: letting all pairs be less close (0.74 and not 0.8). It showed one planted pair more, but by hand at most 1 of its 7 new "real conflict" warnings was right.

## Limits in other sections

A passage can say "pay within 30 days" while another section of the same document says who the document is for, or in which cases the rule does not count. In 12 of 40 random passages such a line stood elsewhere: 7 times who the note is for, 5 times an exception. In the 12 passages of the example company there was none.

`limits_elsewhere` in `src/stet/search/limits.py` gives at most three such lines for a passage, word for word. No graph and no model is needed, because everything stands in one document. It takes three kinds:

1. The line says that a rule does not apply, or only applies, to something, and the passage has all words of that rule.
2. The line stands under a heading such as "Exceptions" directly below the heading of the passage.
3. The line says who or what the whole document is for.

It says nothing when it is not sure, because a wrong limit does more harm than none.

| Question | Measured on | Result |
|---|---|---|
| Limits found | 8 open cases with the limit in another section | 5 |
| Lines where none is needed | 31 open cases that are complete | 8 have a line |
| Lines of kind 1 and 2 that are right | Random 40, by hand | 34 (85%) |
| Lines of kind 3 that are right | Random 20, by hand | 20 |
| Time for eight passages | The whole database | 57 ms in the middle, 89 ms at most |

The builder wrote those cases and judged those lines, so these figures are not independent. 3,409 of 5,953 passages of guidance and of the example company have a line, and for most of them it is only kind 3.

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
- **"Different scope" inside one collection is never shown.** About 1,080 of these are two tender notices with their own closing dates. A collection that holds both a rule and its exceptions would hide a useful one.
- **Links by meaning only.** A message that describes a document without its title gives no link. 1 of 7 such links is found.
- **Two titles in one.** "The Sourcing Playbook" is not found, because the title is "The Sourcing and Consultancy Playbooks".
- **A figure without its unit** ("a threshold of 55 or fewer") is not a fact.
