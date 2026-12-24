# Search in Phase 3: what was tried and what stayed

The search was compared in two rounds, on questions that were open while Stet was built. The sealed set of Phase 3 was not used.

1. **First round:** 101 ways on 117 questions. One thing changed: the second model reads the best 40 passages and not the best 50.
2. **Second round:** 129 ways on 137 questions, among them 20 new ones in everyday words. Two things changed: a larger model for the search by meaning (arctic-m), and closeness in meaning now counts in the final order.

The search works by words (BM25) and by meaning (arctic-m). The two lists are merged, and a second model (MiniLM) puts the best 40 in order, together with closeness. [bm25.md](bm25.md) explains the first part.

## The rule for keeping a part

It was written before the comparisons: a part stays only if, over all practice questions, it puts a right passage in the first eight for at least three more questions than it loses, or if it makes the search clearly cheaper without losing any.

## Second round: questions in everyday words

**Why they are missed.** 13 of the 30 open questions in everyday words had no right passage in the first eight.

- **10 of 13:** the right passage was not among the best 40, so the second model never saw it.
- **3 of 13:** the second model saw it and put it too low. It gives nearly every passage the same score, about -11, when the question shares no words with it.
- No answer key was too narrow among the 10 that were read in full.

So more words for each passage, or a list of words that say the same thing, was not the first thing to try. The list from which the second model chooses had to get better.

| Right passage among the best 40 | All 137 | Everyday words, 30 |
|---|---|---|
| Words + bge-small (first round) | 122 | 20 |
| **Words + arctic-m** | 130 | 27 |
| arctic-m alone | 131 | 28 |

**What the change does.** Before is the search of the first round.

| | Before | Now | Won, lost |
|---|---|---|---|
| Right passage in the first eight, of 137 | 113 | 116 | +6, -3 |
| In the first ten | 115 | 119 | +6, -2 |
| In first place | 78 | 88 | |
| Everyday words in the first eight, of 30 | 17 | 20 | +4, -1 |
| Everyday words in the first ten, of 30 | 18 (60%) | 21 (70%) | |
| Document found by its code, as in the title, of 135 | 128 | 132 | |
| The same with the code in another form, of 132 | 64 | 87 | |

**How sure this is: not very.** The rule asks for three more, and the change wins exactly three: 6 fixed and 3 broken. It only just meets the rule. If the change did nothing, 6 or more of 9 would still go its way about one time in four. The weight of 10 was also chosen on these same questions, after many ways were tried, so the figures are too kind. Two things speak for it. Every weight from 5 to 20 gives the same 116, and the right passage reaches the second model more often (130 and not 122), also for codes. The questions that were put aside had to confirm it.

**They do.** 20 more questions in everyday words were put aside before the work began, and both ways were run on them once, after everything was chosen:

| 20 questions put aside | Before | Now | Won, lost |
|---|---|---|---|
| Right passage in first place | 6 | 8 | |
| In the first eight | 8 | 12 | +4, -0 |
| In the first ten | 8 (40%) | 13 (65%) | +5, -0 |

So the gain is real, and the target of 75% is still missed. On all 50 questions in everyday words it is 34 (68%). The figures are in [phase-3-search-aside.json](results/phase-3-search-aside.json).

**The target for everyday words is still missed** on open questions: 70%, and 75% is asked.

**What was tried and is not used:**

| Tried | First eight, of 137 | Why it is out |
|---|---|---|
| Closeness with bge-small | 114 | One more only, and 4 codes fewer |
| arctic-m without closeness | 114 | One more only |
| arctic-m and closeness without the search by words | 116 | The same, and 9 codes fewer |
| The second model reads the passage without title and heading | 110 | Worse |
| It reads only the last heading | 110 | Worse |
| It reads each heading once, without repeats | 115 | One more than the same way with repeats, so the rule is not met |
| Another second model (Jina Turbo) | 113, with closeness 119 | It takes 1.6 to 2 times as long, and the second sort is already most of the time |
| The closest single sentence as one more list | not run | Only 124 right passages among the best 40, and arctic-m gives 130 |

The rows about what the second model reads, about Jina Turbo and about sentences come from scripts that are not kept, and from arctic-m vectors that were made in groups. They are a rough guide.

### Seen too late: gte-small with much more closeness

gte-small is as small as bge-small, and the first round found it no better. With closeness it is another picture. This was seen after the decision, in a script that is not kept.

| Words and this model, best 40 sorted again | First eight, of 137 | Won, lost | Everyday words in the first ten, of 30 | Code as in the title, other form |
|---|---|---|---|---|
| bge-small (first round) | 113 | | 18 | 128, 64 |
| **arctic-m, 10 x closeness (in use)** | 116 | +6, -3 | 21 | 132, 87 |
| gte-small, 40 x closeness | 118 | +8, -3 | 22 | 122, 62 |
| gte-small, 80 x closeness | 122 | +10, -1 | 24 | 116, 59 |
| gte-small, 80 x closeness, but none when the question names a code | 122 | +10, -1 | 24 | 129, 62 |

It is not in use. The last row is the best of about 200 ways on the same questions, so part of it is luck. It also finds fewer documents by a code in another form than arctic-m. But it wins clearly more, it would meet the target for everyday words (80%), and it needs no larger vectors. **It is the first thing to try next**, with the same rule and with questions that nobody has used yet.

**Not built:** extra words for each passage from a small language model, and a list of words that say the same thing. Both add words to the search by words. With arctic-m that search adds no right passage to the best 40 any more (130 with it, 131 without it), so better words for it work in the wrong place. It stays because it finds documents by their code.

**One text at a time.** arctic-m is compressed to 8 bits. Its vector for a passage changes with the other texts in the same group: the closeness of the two vectors was 0.977 at worst. So Stet makes each vector alone. Otherwise two loads would differ, and a hidden passage could move a visible one a little.

The figures are in [phase-3-search-comparison-2.json](results/phase-3-search-comparison-2.json).

## First round: the parts

This is how the parts did on the first 117 questions, with bge-small. In that round arctic-m was "out".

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

### The main ways side by side

The number of questions with a right passage in the first 1, 8 and 10, out of 117. The four sets are practice (36), final (36), everyday words (10) and practice 2 (35). The last two columns ask for a document by its code: 135 times as the title writes it ("ABC 012"), 132 times in another form ("ABC 12").

| Way | 1 | 8 | 10 | First eight, by set | Against Phase 2 | Code as in the title | Other form |
|---|---|---|---|---|---|---|---|
| **Words + bge-small, best 40 (chosen in this round)** | 70 | 102 | 103 | 35 / 31 / 6 / 30 | +1, -0 | 128 | 64 |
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

| Target | First round, 117 questions | Now, 137 questions |
|---|---|---|
| Right passage in the first ten, at least 85% | 103 (88%) | 119 (87%). Of the same 117: 106 (91%) |
| The same for everyday words, at least 75% | 6 of 10 (60%) | 21 of 30 (70%). **Missed** |
| Right version first when the date matters, at least 90% | 21 of 23 (91%) | 21 of 23 (91%) |
| A version that does not apply before the right one, at most 5% | 0 of 23 | 0 of 23 |

With 30 everyday questions, one more or less moves the figure by 3 points.

## Ready to test: the question in formal words

**This is not measured yet.** It needs a paid model, and nothing paid was allowed so far. Stet does not use it.

People ask in everyday words, and the documents use formal ones. In this test the writing model gets the question and nothing else, so it cannot leak a document. It gives up to two other ways to ask it. Stet then searches with the question and with those, and merges the lists as today. The second sort still scores each passage against the question of the person. When the reply is empty or cannot be used, the search is exactly the one of today.

Four ways are compared on the 137 open questions, in the first eight and in the first ten: today's search and the search by meaning alone, each without and with the rewording. The 267 questions that name a code are asked too, because a rewording could lose the code.

**The rule** is the one at the top of this page. The rewording stays only if it puts a right passage in the first eight for at least three more questions than it loses. It cannot stay for being cheaper, because it adds a paid call to every question. The codes and the everyday questions are reported next to that. The plan has no figure for codes, so a person decides about a loss there.

| Dry run, nothing sent | Calls | Highest cost | Likely cost (a guess) |
|---|---|---|---|
| Open questions | 137 | $0.0799 | $0.0297 |
| Questions that name a code | 267 | $0.1545 | $0.0575 |
| All | 404 | $0.2344 | $0.0872 |

```
uv run python scripts/measure_rewording.py --dry-run
uv run python -u scripts/measure_rewording.py --spend 0.24
```

The highest cost fits in the $0.30 that the database allows in a day, if little else is spent that day. The database also counts one question for every 12 calls, so all of it takes 34 of them, and the normal limit for one visitor is 20 a day. With that limit the run stops after 240 calls, and the same command goes on the next day. Each reply is saved, so nothing is paid for twice.

## Time and memory

On one thread, 23 questions, while other programs used the whole processor. So the times are too high, and only the difference between the rows says something.

| | Best 40 | Best 50 |
|---|---|---|
| Whole search, median | 3.7 s | 4.2 s |
| Second sort, median | 3.6 s | 4.1 s |
| Memory of the process, highest | 599 MB | 641 MB |

Search by words takes about 0.1 s of that and search by meaning about 0.07 s, so making them faster would not be noticed.

That was the first round. The larger model of the second round adds 7 ms to a question (28 ms and not 21 ms on one thread) and needs less memory than bge-small, because it is compressed. The whole server was measured with both: [hosting.md](hosting.md#what-the-server-needs).

## Known limits

- **Codes in another form.** "ABC 12" finds "ABC 012" in 87 of 132 cases.
- **Everyday words.** 9 of 30 are missed in the first ten. In 3 of them the right passage is not among the best 40. Letting a paid model write the question in formal words is ready to test and not measured yet (see above).
- **Another processor.** arctic-m is compressed to 8 bits, and such a model can give slightly other numbers on another kind of processor. The passages get their vectors on the computer that loads, and the questions on the server. This is not measured yet.
- **Small sets.** The builder knew the open questions. Only the sealed set can tell how good the search is.
