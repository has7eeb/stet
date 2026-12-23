# Search in Phase 3: what was tried and what stayed

101 ways to search were compared on 117 open questions. One thing changed: the second model now reads the best 40 passages and not the best 50. It finds one more answer in the first eight, loses none, and has a fifth less to read.

The search is still by words (BM25) and by meaning (bge-small), merged, and put in order by a second model (MiniLM). [bm25.md](bm25.md) explains the first part.

## The rule for keeping a part

It was written before the comparison: a part stays only if, over all practice questions, it puts a right passage in the first eight for at least three more questions than it loses, or if it makes the search clearly cheaper without losing any.

| Part | First eight | First ten | Result |
|---|---|---|---|
| Second sort | +13, -0 | +12, -1 | stays |
| Search by meaning | +11, -1 | +12, -2 | stays |
| Search by words | +3, -0 | +3, -1 | stays |
| 40 passages for the second sort, not 50 | +1, -0 | +0, -0 | stays, it is cheaper and loses none |
| 30 passages, not 40 | +0, -3 | +0, -3 | out |
| arctic-m, not bge-small | +2, -1 | +2, -1 | out |
| arctic-m cut to 256 numbers, not bge-small | +3, -2 | +3, -1 | out |
| arctic-m alone, not words + bge-small | +2, -0 | +4, -0 | out, a close call (see below) |
| gte-small, not bge-small | +0, -0 | +1, -0 | out |
| e5-small, not bge-small | +2, -2 | +2, -2 | out |
| arctic-s, not bge-small | +1, -3 | +2, -3 | out |

"+2, -1" means two questions won and one lost.

## The main ways side by side

The number of questions with a right passage in the first 1, 8 and 10, out of 117. The four sets are practice (36), final (36), everyday words (10) and practice 2 (35). The last two columns ask for a document by its code: 135 times as the title writes it ("ABC 012"), 132 times in another form ("ABC 12").

| Way | 1 | 8 | 10 | First eight, by set | Against Phase 2 | Code as in the title | Other form |
|---|---|---|---|---|---|---|---|
| **Words + bge-small, best 40 (chosen)** | 70 | 102 | 103 | 35 / 31 / 6 / 30 | +1, -0 | 128 | 64 |
| Words + bge-small, best 50 (Phase 2) | 70 | 101 | 103 | 34 / 31 / 6 / 30 |  | 129 | 61 |
| arctic-m alone, best 40 | 71 | 104 | 107 | 36 / 31 / 7 / 30 | +3, -0 | 120 | 79 |
| Words + arctic-m, best 40 | 70 | 103 | 104 | 34 / 31 / 7 / 31 | +2, -0 | 131 | 82 |
| gte-small, both sorts added up | 70 | 104 | 105 | 35 / 32 / 7 / 30 | +6, -3 | not run | not run |
| Words + gte-small, best 40 | 70 | 102 | 104 | 35 / 31 / 6 / 30 | +1, -0 | not run | not run |
| Words + e5-small, best 40 | 70 | 102 | 103 | 34 / 31 / 7 / 30 | +2, -1 | not run | not run |
| Words + arctic-s, best 40 | 70 | 100 | 102 | 34 / 30 / 6 / 30 | +1, -2 | not run | not run |
| bge-small alone, best 40 | 71 | 99 | 101 | 33 / 31 / 6 / 29 | +1, -3 | 98 | 50 |
| Words alone, best 50 | 68 | 93 | 95 | 33 / 29 / 4 / 27 | +1, -9 | 134 | 32 |
| Words + bge-small, no second sort | 60 | 89 | 92 | 28 / 30 / 4 / 27 | +0, -12 | 135 | 49 |
| Words alone, no second sort | 52 | 81 | 85 | 27 / 27 / 3 / 24 | +0, -20 | 135 | 24 |

All 101 are in [phase-3-search-comparison.json](results/phase-3-search-comparison.json). "Final" is the final set of Phase 2, which is open now. The sealed set of Phase 3 was not used.

## Against the targets

The targets count for the sealed set. On the open questions:

| Target | Open questions |
|---|---|
| Right passage in the first ten, at least 85% | 103 of 117 (88%) |
| The same for everyday words, at least 75% | 6 of 10 (60%). **Missed**, and no better than Phase 2 |
| Right version first when the date matters, at least 90% | 21 of 23 (91%) |
| A version that does not apply before the right one, at most 5% | 0 of 23 |

With 10 everyday questions, one more or less moves the figure by 10 points.

## The close call: arctic-m alone

With this larger model and no search by words, 8 of the 10 everyday questions have a right passage in the first ten, and 107 of all 117. It is not in use for three reasons:

- It wins two questions in the first eight against the search that was chosen. The rule asks for three. Against Phase 2 it wins exactly three.
- It finds 120 of 135 documents by their code. The chosen search finds 128.
- Every database needs new vectors with 768 numbers, and the limits in the graph were set with bge-small.

It stays out for now, and it is measured again in the test below.

## Ready to test: the question in formal words

**This is not measured yet.** It needs a paid model, and nothing paid was allowed so far. Stet does not use it.

People ask in everyday words, and the documents use formal ones. In this test the writing model gets the question and nothing else, so it cannot leak a document. It gives up to two other ways to ask it. Stet then searches with the question and with those, and merges the lists as today. The second sort still scores each passage against the question of the person. When the reply is empty or cannot be used, the search is exactly the one of today.

Four ways are compared on the 117 open questions, in the first eight and in the first ten: today's search and arctic-m alone, each without and with the rewording. The 267 questions that name a code are asked too, because a rewording could lose the code.

**The rule** is the one at the top of this page. The rewording stays only if it puts a right passage in the first eight for at least three more questions than it loses. It cannot stay for being cheaper, because it adds a paid call to every question. The codes and the ten everyday questions are reported next to that. The plan has no figure for codes, so a person decides about a loss there.

| Dry run, nothing sent | Calls | Highest cost | Likely cost (a guess) |
|---|---|---|---|
| Open questions | 117 | $0.0683 | $0.0254 |
| Questions that name a code | 267 | $0.1545 | $0.0575 |
| All | 384 | $0.2228 | $0.0828 |

```
uv run python scripts/measure_rewording.py --dry-run
uv run python -u scripts/measure_rewording.py --spend 0.23
```

The highest cost fits in the $0.30 that the database allows in a day, if little else is spent that day. The database also counts one question for every 12 calls, so all of it takes 32 of them, and the normal limit for one visitor is 20 a day. With that limit the run stops after 240 calls, and the same command goes on the next day. Each reply is saved, so nothing is paid for twice.

## Time and memory

On one thread, 23 questions, while other programs used the whole processor. So the times are too high, and only the difference between the rows says something.

| | Best 40 | Best 50 |
|---|---|---|
| Whole search, median | 3.7 s | 4.2 s |
| Second sort, median | 3.6 s | 4.1 s |
| Memory of the process, highest | 599 MB | 641 MB |

Search by words takes about 0.1 s of that and search by meaning about 0.07 s, so making them faster would not be noticed.

## Known limits

- **Codes in another form.** "ABC 12" finds "ABC 012" in 64 of 132 cases.
- **Everyday words.** Four of ten are missed in the first ten. Letting a paid model write the question in formal words is ready to test and not measured yet (see above).
- **Small sets.** The builder knew the open questions. Only the sealed set can tell how good the search is.
