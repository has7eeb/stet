# Search in Phase 3: what was tried and what stayed

**Phase 3.1 changed the search once more:** the search by words now runs only for a question that holds a code. See [the next section](#phase-31-is-a-simpler-search-good-enough). The sections after it tell what Phase 3 did, and "now" in them means the end of Phase 3.

In Phase 3 the search was compared in two rounds, on questions that were open while Stet was built. The sealed set of Phase 3 was not used.

1. **First round:** 101 ways on 117 questions. One thing changed: the second model reads the best 40 passages and not the best 50.
2. **Second round:** 129 ways on 137 questions, among them 20 new ones in everyday words. Two things changed: a larger model for the search by meaning (arctic-m), and closeness in meaning now counts in the final order.

After Phase 3 the search worked by words (BM25) and by meaning (arctic-m). The two lists were merged, and a second model (MiniLM) put the best 40 in order, together with closeness. [bm25.md](bm25.md) explains the first part.

## Phase 3.1: is a simpler search good enough?

The rule stood in the plan before the comparison. The simplest way becomes the standard one if it loses at most two more questions than it wins in the first eight, and loses no document that is asked for by its code. [Decision 15](decisions/0015-search-by-meaning-first-and-by-words-for-exact-things.md) tells what was chosen and why.

A right passage in the first eight. "W" is the search by words. The last two rows of questions were sealed in Phase 3 and are used by now, so they count as seen.

| Questions | Before | Meaning | Meaning, 2nd model | Meaning, W for a code | **Meaning, 2nd model, W for a code** |
|---|---|---|---|---|---|
| Practice, 36 | 34 | 30 | 34 | 30 | **34** |
| Practice 2, 35 | 31 | 28 | 30 | 28 | **30** |
| Final of Phase 2, 36 | 31 | 32 | 31 | 31 | **31** |
| Questions for the graph, 22 | 20 | 19 | 20 | 19 | **20** |
| Everyday words, 50 | 32 | 35 | 34 | 35 | **34** |
| Seen: the example company, 36 | 34 | 35 | 35 | 35 | **35** |
| Seen: the ferry company, 36 | 36 | 36 | 36 | 36 | **36** |
| **All, 251** | 218 | 215 | 220 | 214 | **220** |
| In first place, 251 | 162 | 154 | 163 | 154 | **163** |
| Code as in the title, 135 | 132 | 118 | 123 | 135 | **132** |
| Code in another form, 132 | 87 | 85 | 82 | 76 | **87** |
| A rare name, 39 | 39 | 39 | 39 | 39 | **39** |
| **An exact phrase of five words, 96** | 72 | 32 | 40 | 32 | **40** |

**Question by question.** The chosen way loses Q05 of practice 2, "Where should I send them a query and how far ahead". It wins G10 and H13 in everyday words and H01 of the seen set. Only 4 of the 251 questions hold a code, so the questions alone say little about codes. That is why the documents are asked for by their code as well.

**Exact phrases got worse in all four new ways**, from 72 to 40 of 96 in the chosen one. The questions were made by a script: *Where does it say "..."?* with five words in a row that stand in one document. The rule did not cover them. So the condition was changed after the comparison: a question with **any number or with words in quotation marks** is searched by words too, as before Phase 3.1. The places of the two ways give the result without a new run: the 72 phrases come back, the codes stay at 132 and 87, and the 251 questions stay at 220. 49 of them hold a number. "Any number" is also simpler than looking for a code, and it finds a code in small letters. A person who wants exact words and does not use quotation marks still gets the weaker result.

**The time.** Middle and slowest twentieth for 382 questions without a code, on two threads while other programs ran:

| Part | Middle | 95 of 100 are faster than |
|---|---|---|
| Vector of the question | 15 ms | 34 ms |
| Search by meaning | 24 ms | 71 ms |
| Search by words, saved now | 45 ms | 242 ms |
| Reading the passages | 26 ms | 83 ms |
| Second model | 1,340 ms | 3,078 ms |

The place of each question in each way is in [phase-3.1-search.json](results/phase-3.1-search.json). The script that made it is not kept. The open questions of Phase 3 and the codes can be asked again with `scripts/compare_search.py`, which gives the same counts for the ways with a second model.

## Phase 3.1: the day of a question

A question can name a time in words. The version that applied then has to come first, so Stet turns the words into one day. These were wrong and are repaired in [`applies.py`](../src/stet/answer/applies.py):

| The question says | Before | Now |
|---|---|---|
| "at the end of September 2026" | 15 September | 30 September |
| "at the start of March 2026", "late in March 2026" | 15 March | 1 March, 31 March |
| "last month", "last year" | no day | the 15th of the month before, 1 July of last year |
| "from July to December 2025", "since March 2025" | a day in the period | no day, because the question asks about a time and not about one day |

Of 330 questions that were open or used, 9 got another day. With no day the answer is about today, and the page does not say that the question named a period.

**A report is no rule.** "Site record, October 2026", published on 3 November, was called "not in force yet" for a question about October. A paper whose title names a time that was over when it was published is now a record of that time. That changes 50 of 358 dated versions in the example company and 8 of 46 at the ferry company. A paper that starts on a day, or that replaced an older one, is still a rule.

**The order of the versions did not change**, because these errors were in the day and in the label. The right version stands first in:

| Questions about a version or a day | Phase 3 | Phase 3.1 |
|---|---|---|
| Open, 23 | 21 | 21. The other two (F02, Q26) are not found at all |
| Seen: the example company, 10 | 10 | 10 |
| Seen: the ferry company, 9 | 9 | 9 |

All other questions with an answer were checked too, 251 in all. In one of them another version stands before the right one: P28 asks what "the 2018 note" said, and the newer note comes first because the old one no longer applies.

**Left as it is:** a month counts as its 15th day, and a year as 1 July. When a rule changed inside that time, the answer gives one of the two versions, and only the dates of the sources show the change.

The open questions are in [phase-3.1-dates.json](results/phase-3.1-dates.json).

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

## The question in formal words

**Measured on 24 December 2026, and not used.** People ask in everyday words, and the documents use formal ones. In this test the writing model got the question and nothing else, so it could not leak a document. It gave up to two other ways to ask it. Stet then searched with the question and with those, and merged the lists as today. The second sort still scored each passage against the question of the person.

| 137 open questions | Today | With the rewording | Won, lost |
|---|---|---|---|
| Right passage in the first eight | 116 | 118 | +3, -1 |
| In the first ten | 119 | 124 | +6, -1 |
| Everyday words in the first ten, of 30 | 21 (70%) | 24 (80%) | |
| Document found by its code, as in the title, of 135 | 132 | 131 | |
| The same with the code in another form, of 132 | 87 | 85 | |

The rule at the top of this page asks for three more in the first eight than it loses, and this is two. The rule was written before, so the rewording is out. It is a close call. In the first ten it wins five, and there the everyday words would pass their target on open questions. It costs $0.00007 and about a second for each question, and a paid model would then read every question before the search. With new questions it is worth a second look, together with gte-small.

The test cost 3 cents for 404 calls. The figures are in [phase-3-rewording.json](results/phase-3-rewording.json).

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
- **Everyday words.** 9 of 30 are missed in the first ten. In 3 of them the right passage is not among the best 40. Letting a paid model write the question in formal words helps a little, and not enough for the rule (see above).
- **Another processor.** arctic-m is compressed to 8 bits, and such a model can give slightly other numbers on another kind of processor. The passages get their vectors on the computer that loads, and the questions on the server. This is not measured yet.
- **Small sets.** The builder knew the open questions. Only the sealed set can tell how good the search is.
