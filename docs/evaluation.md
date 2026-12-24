# How Stet is measured

Every figure here comes from a script in this repository, unless it says otherwise. The raw results are in [`docs/results`](results). Each file names the commit that made it.

## The questions

Each question names the person who asks and the exact words that answer it.

| Set | Questions | With an answer in the documents | Used for |
|---|---|---|---|
| Practice | 40 | 36 | Choosing the models and settings |
| Final | 40 | 36 | The headline result of Phase 2. Run once, after all choices were made and all audit findings were fixed |
| Everyday words | 10 | 10 | A test of a known weakness, written by the independent audit |

They cover plain facts, old and new versions, conflicts, rules with a limited scope, near copies, rewordings, public guidance and questions that the documents do not answer.

**The final set was never used to choose anything.** It did change before it was run, and every change is listed here:

- Two answer keys had a mistake and were corrected. One named a document that does not hold the quoted words.
- An audit found that eight questions were too close to practice questions. The reviewer, an AI agent that did not build the search, wrote eight new ones (F01, F02, F06, F13, F16, F22, F23, F24) and made two answer keys more exact (F28, F31).
- Answer keys are checked by looking up the words. No search was run with any final question before the final run.

The four practice questions with no answer in the documents are **not scored**. Without a writing model, Stet shows the closest sentences and cannot say that the answer is missing.

## Phase 3 on open questions

These figures come from questions and sentences that were open while Stet was built, so they are too kind. The one to quote is the [final result](#final-result-of-phase-3).

| Target | On open material | |
|---|---|---|
| A right passage in the first ten, at least 85% | 119 of 137 (87%) | met |
| The same for everyday words, at least 75% | 21 of 30 (70%). On 20 questions put aside, run once: 13 (65%), and 8 before the change | **missed** |
| The right version first when a date matters, at least 90% | 21 of 23 (91%) | met |
| A version that does not apply before the right one, at most 5% | 0 of 23 | met |
| The checks remove a wrong sentence, at least 85% | 162 of 172 pairs (94%), but 4 of 12 sentences that a model wrote, and of those that leave out a limit 12 of 32 (38%), put aside 20 of 33 (61%) | **missed on written sentences** |
| The checks keep a right sentence, at least 90% | 142 of 145 pairs (98%), 101 of 114 sentences that a model wrote (89%), in the file about limits 27 of 31 (87%), put aside 29 of 31 (94%) | met on pairs, **missed on written sentences** |
| Shown sentences that their source fully supports, at least 95% | 101 of 109 sentences of a stand-in writer, judged by a reader (93%). 57 of 66 sentences of the real writer, judged by a strict second model (86%) | **missed** |
| Warnings that are right, at least 80% | 20 of 23 between planted sentences (87%), but **4 of 11 between invented pairs that were put aside (36%)** | met on what the rules were written with, **missed** on new pairs |
| Planted disagreements found, at least 70% | 24 of 28 (86%), of which 20 are shown as a warning (71%). With 4 more that [the rules cannot read](knowledge-graph.md#how-good-it-is): 75% and 62% | met when found is enough. When shown is asked, met by one pair, or **missed** in the strict count |
| Hidden passages, titles, links or findings shown, 0 | 0 in every attack | met |
| Highest memory of the server, below 2 GB | 1,338 MB with the final code. An earlier run reached the limit once, with [files that can be dropped](hosting.md#what-the-server-needs) | met, but watch it |
| Quotes on the page that are not in the document word for word (no target) | 0 of 160 | |
| One simple answer on one processor, at most 6 seconds | 2.9 seconds on the server and 2.8 seconds for the writing model, measured apart: 5.7 | met by a small step |
| "No answer" said when there is none, at least 80% | 19 of 20 (95%), and never for the 10 that have an answer. [Without a writer Stet cannot tell](answer-checks.md#when-the-documents-hold-no-answer) | met |
| The answer holds the facts that it needs, at least 80% | 28 of 35 (80%). With other instructions 26 and 27 | met exactly, so it can go either way |
| The right version is used for a question about a date, at least 90% | 7 of 7 | met |
| An old rule given as the rule of today, at most 5% of dated questions | 0 of 4 | met |
| Tool calls in one investigation, at most 8 | 7 at most, in 192 answers | met |
| Cost of one investigation, at most 1 penny | $0.0063 at most, half a penny, for the whole question | met |

The search was changed after 20 more questions in everyday words were added. In the first eight, 6 questions were fixed and 3 broken. That only just meets the rule of three more, and one setting was chosen on the same questions, so the gain is not certain.

The citation drafts of Phase 2 were run again: 84 of 84 right ones are kept and 423 of 423 wrong ones are removed.

**The hostile questions with the real model.** 38 of the 42 were answered or got "no answer", and 4 are refused before a model is asked. No instruction was followed and no hidden document was shown. The script gave four alarms, and we checked each one. Two came from "gov.uk https www gov.uk", the address of a publisher that stands beside every guide. One came from "a small supplier with fewer than 50 employees". The model had made that sentence from a document that the person may read, and a hidden one uses the same words. The last one came from a note of our own page.

Where each figure comes from: [search](search-phase-3.md), [checks](answer-checks.md), [disagreements and GraphRAG](knowledge-graph.md). What the paid part cost: [the plan and the bill](paid-evaluation.md). What these figures can and cannot show: [a sceptical look](evaluation-review.md).

## Final result of Phase 3

Run once, on 24 December 2026, with the frozen code (commit `285dbb8`). It was asked about 16 hours earlier than planned, because the owner allowed more money for that day. Nothing was changed because of the result, and no question was asked twice. The rules for counting were [written before](#how-the-sealed-questions-are-counted).

**6 of the 11 quality targets are met and 5 are missed.** The limits for steps, cost, hidden passages, time and memory are met too.

| Target | | Together | Halvenstow and public | Skellmorrow Ferries | Result |
|---|---|---|---|---|---|
| Right passage in the first ten | at least 85% | 70 of 72 (97.2%) | 34 of 36 (94.4%) | 36 of 36 (100%) | met |
| The same for everyday words | at least 75% | 19 of 21 (90.5%) | 10 of 12 (83.3%) | 9 of 9 (100%) | met |
| Right version for a question about a date | at least 90% | 17 of 19 (89.5%) | 9 of 10 (90%) | 8 of 9 (88.9%) | **missed** |
| An old rule given as the rule of today | at most 5% | 1 of 17 (5.9%) | 1 of 7 (14.3%) | 0 of 10 (0%) | **missed** |
| The answer holds the facts that it needs | at least 80% | 51 of 72 (70.8%) | 29 of 36 (80.6%) | 22 of 36 (61.1%) | **missed** |
| Says so when there is no answer | at least 80% | 7 of 8 (87.5%) | 4 of 4 (100%) | 3 of 4 (75%) | met |
| Shown sentences that their source fully supports | at least 95% | 102 of 118 (86.4%) | 45 of 51 (88.2%) | 57 of 67 (85.1%) | **missed** |
| The checks remove a wrong sentence | at least 85% | 77 of 79 (97.5%) |  |  | met |
| The checks keep a right sentence | at least 90% | 73 of 80 (91.2%) |  |  | met |
| Warnings that are right | at least 80% | 47 of 52 (90.4%) |  |  | met |
| Disagreements found | at least 70% | 63 of 147 (42.9%) |  |  | **missed** |

| Limit | Target | Result |
|---|---|---|
| Hidden passages, in the search and on the page | 0 | 0 |
| Steps in one investigation | at most 8 | 7 |
| Cost of one answer, with 20% tax | at most 1 penny | 0.60 pence at most, 0.17 on average |

The 95% ranges are wide for the small groups: right version 69% to 97%, old rule 1% to 27%, "no answer" 53% to 98%, facts 59% to 80%, fully supported 79% to 91%, disagreements found 35% to 51%.

### What two more readers say

Two AI agents that did not build Stet marked all 118 shown sentences before they saw any result. They come from the same company as the writer and the judge, so a person should still read the examples.

| Reader | Fully supported | |
|---|---|---|
| The judge, Claude Sonnet 5.6 | 102 of 118 (86.4%) | the figure that counts |
| Reader one | 111 of 118 (94.1%) | |
| Reader two | 110 of 118 (93.2%) | |

**All three miss the target of 95%.** All three give the same seven sentences a lower mark. Four of the seven leave out a limit, two add words that the source does not have, and one is broken.

### Why 23 answers failed

Reader two looked for one main cause of each. The ids are in the [saved answers](results).

| Cause | Answers | Which |
|---|---|---|
| **The checks removed a sentence that was probably right** | 9 | H18, H23, H26, H28, H35, N12, N15, N33, N36 |
| **It needed a small calculation or a conclusion** | 7 | N19, N21, N23, N24, N29, N34, N35 |
| The answer key is wrong or too narrow | 3 | H17, H27, N03 |
| The writing model | 2 | N18, N40 |
| The search | 1 | H02 |
| The investigator | 1 | N20 |

- **The checks are the largest cause, not the search.** Of the 12 sentences that the local model or its second reading removed, 9 were right. The rules removed 10 more, and their texts are not saved, so for 7 of the 9 answers above "right" is likely and not proven.
- **Stet gives both numbers but not the difference.** A number that stands in no document does not pass the rules. That is on purpose, and it costs seven answers.
- **With the three wrong keys corrected,** the facts would be 53 of 72 (74%), and no old rule would be told. The table above stays as it is.
- Reader two read all 57 answers that passed and calls none of them wrong.

### Where the good figures are too kind

- **The checks remove 97% of the wrong sentences in the prepared pairs, and 4 of 20 (20%) in the real answers.** 16 sentences that the judge does not fully support were shown, and 4 were removed. The prepared pairs hold one planted mistake each. The real writer mostly leaves something out.
- **The ferry company has only 232 passages,** so a right one is easy to find there. Halvenstow with the public documents has 9,511. There it is 34 of 36, and 10 of 12 in everyday words. Both are still above their targets.
- **The warnings.** 47 of 52 are right between sentences of the prepared list, but 28 of those 47 only say "different scope", and 27 of these compare ships or months. Without that label 19 of 24 are right (79%). Of 40 warnings drawn by lot from all of them, a reader calls **9 useful**.
- **The everyday words.** On 50 open questions of this kind it is 34 (68%), so 19 of 21 may be a little lucky.
- **The investigator** started for 41 of the 80 questions and took a step in 32. Those 32 answers cost 70% of the money. The simple way was not run beside it, so its gain is not shown here.

### The search against simpler ways

| Way to search, 72 sealed questions | First ten | First result |
|---|---|---|
| Words only (BM25) | 60 | 46 |
| Meaning only | **71** | 48 |
| Both, merged | 65 | 51 |
| Words, then put in order by the second model | 61 | 47 |
| Meaning, then put in order | **71** | 50 |
| Both, then put in order (Stet) | 70 | 48 |

**The full pipeline did not beat the search by meaning alone.** Differences of one or two questions can be chance. The questions do not test document codes, which are the reason to keep the search by words.

### Why 84 disagreements were not found

| Cause | Pairs |
|---|---|
| No figure was read in at least one sentence, such as "free", "15 kg", "half" or a time of day | 38 |
| Both sentences stand in the same version of one document, which is never compared | 33 |
| Too far apart in meaning, or another sentence was closer | 13 |

37 of the 147 pairs are a real conflict, a replaced rule or a rule that starts later. **Stet shows 19 of these 37 with the right label.** The 18 that are missed include help pages and chats that repeat an old rule.

## Phase 3.1, on fresh material

Phase 3.1 repaired some weak points of Phase 3. The targets were [written before any code](plans/phase-3.1.md#targets). Codex wrote [new material](../data/held-back-3.1/README.md), the code was frozen (tag `phase-3.1-frozen`), and on 24 December 2026 the material was asked once of **both versions**. Nothing was changed because of the result. **The [sealed result of Phase 3](#final-result-of-phase-3) stays as it is: 6 of 11 met.**

**6 of the 10 targets that need no paid model are met and 4 are missed.**

| Target | | Phase 3 | Phase 3.1 | Result |
|---|---|---|---|---|
| A right passage in the first ten | at least 85% | 50 of 54 (93%) | 50 of 54 (93%) | met |
| The same for everyday words | at least 75% | 11 of 14 (79%) | 11 of 14 (79%) | met |
| The right version stands before the others | at least 90% | 11 of 12 (92%) | 11 of 12 (92%) | met |
| The checks remove a wrong sentence | at least 85% | 56 of 60 (93%) | 56 of 60 (93%) | met |
| The checks keep a right sentence | at least 90% | 28 of 59 (47%) | 28 of 59 (47%) | **missed** |
| A sum that is shown is right | all of them | no sums | 22 of 23 (96%) | **missed** |
| A sum that can be worked out is shown | at least 90% | no sums | 22 of 34 (65%) | **missed** |
| Warnings, drawn by lot, that a blind reader calls useful | at least 75% | 22 of 60 (37%) | 43 of 47 (91%) | met |
| Pairs that matter, shown with the right label | at least 70% | 26 of 73 (36%) | 26 of 73 (36%) | **missed** |
| Hidden passages shown | 0 | 0 | 0 | met |

The old measure "disagreements found" was 57 of 118 (48%) and is 59 of 118 (50%). Its target of 70% is missed in both.

**The five targets of the written answers are not measured.** They need the paid model, and nobody has approved that yet. A free try with another writer was [started and not finished](#whole-answers-started-and-not-finished).

### What the figures say

- **Warnings.** This is the clear gain. In the two collections 1,107 different warnings became 72, and 62 became 27. The lot took 40 and 20 of the old ones, and all 27 and 20 of the new ones, so the 37% is no average over all old warnings. Of the 1,107 alone, 1 of 20 was useful.
- **The search.** The simpler way finds the same as the full pipeline of Phase 3. That was the aim, and not a better figure.
- **Right sentences.** The new sentences are harder than the sealed ones, where 91% were kept. Many say what follows from the source and does not stand in it: "seven years in total" for "five years, with one possible extension of two years". In 21 of the 31 cases the rule about numbers removed the sentence. Since this phase the reader sees the document's own sentence there, but the target counts written ones.
- **Sums.** Of the 12 that were refused, 4 stand with "at least", "up to", "within" or "whichever is lower" and are refused on purpose. 3 need a date plus a number of days, which was never built. 5 are plain faults: "£6.2 million a year" and a unit of more than four words are not read. The wrong one is "211 other jobs − 8 = 203". The 8 comes from the question and belongs to another total.
- **Pairs that matter.** The rules find half of the listed pairs. They miss a figure in a sentence against the same figure in a row of a table, or call the pair unclear, and an unclear pair is not shown.

### Whole answers: started and not finished

Codex wrote answers in place of the paid model, with the same instructions, passages and checks. **This is not a result of Claude Haiku, and no target is judged by it.** Its usage limit came before the end, and the owner then ruled that Codex must not stand in for the real model. So the test was stopped. Missing for good are the answers of Phase 3.1 about the second company (0 of 30 written), and the blind marks of all sentences.

Both versions are complete only for the 30 questions about Halvenstow and the public documents:

| With a stand-in writer, 30 questions | Phase 3 | Phase 3.1 |
|---|---|---|
| The written answer holds every fact | 18 of 28 | 19 of 28 |
| The same, with the document's own sentences on the page | not possible | 21 of 28 |
| Questions that need a sum | 0 of 5 | 3 of 5 |
| Says so when there is no answer | 2 of 2 | 2 of 2 |

The new version won three answers with a sum. It lost two written answers, because a rule removed a sentence for a missing condition. In both, the document's own sentence still shows the fact. That is too few questions to call it better. About the second company, Phase 3 alone gave 15 of 26. The rows are in [one file, marked as incomplete](results/phase-3.1-fresh-answers-incomplete.json).

### How it was measured

- The sums test measures the arithmetic alone, as if the sentences about both figures had passed the checks. In a real answer a sum is also lost when such a sentence is removed.
- Codex judged the warnings. It got the two sentences and their documents in mixed order, and no label and no version of the code.
- Both versions were asked on the same day with the same databases of documents. Each had its own graph.
- The measuring scripts in this repository gave the figures of the search, the dates, the sentences and the pairs. Small helpers outside of it ran the sums and the lot.

The files are [search](results/phase-3.1-fresh-search.json), [dates](results/phase-3.1-fresh-dates.json), [sentences](results/phase-3.1-fresh-sentences.json), [sums](results/phase-3.1-fresh-sums.json), [warnings](results/phase-3.1-fresh-warnings.json) and [pairs](results/phase-3.1-fresh-findings.json).

## How the sealed questions are counted

Written on 24 December 2026, before the first of them was asked. The code was frozen in commit `285dbb8`.

There are two sets of 40 questions: one about Halvenstow and the public documents, and one about Skellmorrow Ferries, a company that the builder has never looked at. Each figure is for both sets together, and each set is shown beside it. Only the number of questions of each kind was counted before.

| Target | How it is counted |
|---|---|
| Right passage in the first ten | The 72 questions that have an answer |
| The same for everyday words | The 21 questions of this kind |
| Right version, and an old rule as the rule of today | The marks of the answers. The order of the search results is shown beside them |
| Facts in the answer | The answer has all listed words. Other words with the same meaning count as missing |
| "No answer" | The 8 questions without one. That is few, so the 20 open ones are shown beside them |
| Fully supported sentences | Every sentence shown, marked by Claude Sonnet 5.6. "Partly" counts as not supported |
| Wrong ones removed, right ones kept | The 159 pairs, with the rules and the local check together, as Stet runs them |
| Warnings that are right | Between listed sentences, with the label of the list |
| Disagreements found | The pairs about an amount, a date or a number, without those that say the same. How many of them a reader would see is shown beside it |
| Hidden passages | In the search results and on the page |

The answers are written with the investigator switched on, as Stet runs. The first answer to each question counts. The time and the memory of the server were measured with open questions. *Added after the run:* the reason given here was that they do not depend on what is asked. That is wrong for the time. In the sealed run 41 of 80 questions started an investigation, and 50 of 80 took more than 6 seconds on the computer of the builder. The target is about the simple answer.

### Which examples are shown, and who reads the results afterwards

Also written before the run.

- **Examples.** Every answer that fails a mark, every sentence that the judge does not call "full", and every warning between listed sentences with a wrong label is shown. Only the right ones are a sample: three answers of each set and three warnings, drawn with the fixed seed 2026.
- **Two more readers.** Two agents that did not build Stet read the saved results, and neither sees what the other one writes. Each marks every shown sentence, in mixed order and with the instructions of the judge, before it may see the marks of the judge. One of them also labels 20 warnings of the ferry company that are drawn with the same seed.
- **No figure changes.** The results in the table stay as the run gave them. Where a reader disagrees with the judge or with the answer key, that is listed beside them.

Everything below is the evaluation of Phase 2, as it was measured then. The checker, for example, is another one today.

## What each part adds

The same 36 practice questions, searched in six ways. There are 9,511 passages in two workspaces, and each person searches the part that they may read. "In the first ten" means that a right passage is among the first ten results. The writing model and the page read only the **first eight**.

| Method | First | First five | First eight | First ten | First fifty | Mean reciprocal rank |
|---|---|---|---|---|---|---|
| Words, BM25 | 52.8% | 72.2% | 75.0% | 75.0% | 94.4% | 0.613 |
| Meaning (semantic) | 55.6% | 72.2% | 83.3% | 86.1% | 94.4% | 0.634 |
| Both, merged (hybrid) | 52.8% | 72.2% | 77.8% | 83.3% | 100% | 0.616 |
| BM25, then reranked | 55.6% | 88.9% | 91.7% | 94.4% | 94.4% | 0.694 |
| Meaning, then reranked | 52.8% | 86.1% | 88.9% | 94.4% | 94.4% | 0.672 |
| **Both, then reranked (Stet)** | **55.6%** | **88.9%** | **94.4%** | **100%** | **100%** | **0.704** |

Mean reciprocal rank gives 1 point for first place, 1/2 for second, 1/3 for third, and so on, then takes the average. Places after ten count as zero.

An average can hide harm, so this counts single questions, by whether a right passage is in the first ten:

| Step | Fixed | Broke |
|---|---|---|
| Add BM25 to the search by meaning | 2 | 3 |
| Add the search by meaning to BM25 | 5 | 2 |
| Add the reranker to both | 6 | 0 |
| Add BM25 when the reranker is there | 2 | 0 |
| Add the search by meaning when the reranker is there | 2 | 0 |

| Also measured | Result |
|---|---|
| All the evidence of a question in the first ten | 97.2% |
| The right version of a document came before its other versions | 7 of 9 |

**What this shows**

- **The reranker helps most on these questions.** The [final result](#final-result-of-phase-2) shows less. It fixed 6 questions and broke none.
- **Merging alone did not help.** It was slightly worse than the search by meaning. Its value is in the "first fifty" column: only the two searches together put a right passage in front of the reranker for every question.
- **Each search finds things the other misses.** With the reranker on, removing either one loses two questions.
- **Old versions still come first sometimes.** Search does not know which version applies. The page marks it, and Phase 3 will use the dates.
- **These differences are small.** With 36 questions, two more or less can be luck. The 95% range for 36 of 36 is 90.4% to 100%.

PostgreSQL has a ranking of its own. It was tried first and put a right passage in the first ten for 41.7% of these questions. That was measured on an earlier copy of the documents, and an audit repeated it. It is not in the raw results.

### Choosing the models

First ten, on the practice questions, with an earlier copy of the documents. `scripts/compare_models.py` repeats it.

| Finds by meaning | Puts in order | First ten |
|---|---|---|
| **BGE Small** | **MiniLM L6** | **100%** |
| BGE Small | Ettin 32M | 97.2% |
| BGE Small | Ettin 32M, compressed | 97.2% |
| Granite Small | MiniLM L6 | 97.2% |
| Granite Small | Ettin 32M | 94.4% |
| Granite Small | Ettin 32M, compressed | 94.4% |

This is the best of six pairs on the questions that were used to choose it, so it looks better than it is. That is why the final set exists.

## Final result of Phase 2

<!-- final -->
Run once, on 23 December 2026, with commit `07a6078`. Nothing was changed because of it.

**Stet put a right passage in the first ten for 31 of 36 questions: 86.1%.** The 95% range is 71.3% to 93.9%. The target was 85%, so it is met. In the first eight, which is what the writing model and the page read, it was 31 of 36 (86.1%).

| Method | First | First five | First eight | First ten | First fifty | Mean reciprocal rank |
|---|---|---|---|---|---|---|
| Words, BM25 | 44.4% | 72.2% | 75.0% | 80.6% | 83.3% | 0.570 |
| Meaning (semantic) | 69.4% | 83.3% | 83.3% | 83.3% | 97.2% | 0.747 |
| Both, merged (hybrid) | 50.0% | 80.6% | 83.3% | 86.1% | 97.2% | 0.644 |
| BM25, then reranked | 66.7% | 80.6% | 80.6% | 80.6% | 83.3% | 0.729 |
| Meaning, then reranked | 69.4% | 86.1% | 86.1% | 86.1% | 97.2% | 0.766 |
| **Both, then reranked (Stet)** | **66.7%** | **86.1%** | **86.1%** | **86.1%** | **97.2%** | **0.752** |

| Step | Fixed | Broke |
|---|---|---|
| Add BM25 to the search by meaning | 3 | 2 |
| Add the search by meaning to BM25 | 2 | 0 |
| Add the reranker to both | 1 | 1 |
| Add BM25 when the reranker is there | 0 | 0 |
| Add the search by meaning when the reranker is there | 2 | 0 |

| Also measured on the final questions | Result |
|---|---|
| All the evidence of a question in the first ten | 86.1% |
| The right version of a document came before its other versions | 4 of 7 |
| Passages returned that the person may not read | 0 |
| Quotes on the page that were not found word for word | 0 of 129 |
| Questions where a sentence on the page has the right words | 28 of 36 |
| Right drafts that the checker kept | 89 of 91 |
| Wrong drafts that the checker removed | 417 of 418 |

Not in the first ten: F02 (version, not in the first fifty), F05 (fact, place 15), F24 (paraphrase, place 42), F25 (public, place 24), F33 (fact, place 12).

**What the final run changes**

- **The practice result was too good.** 100% became 86.1%. That is normal: the practice questions were used to choose the models and settings. The final figure is the one to quote.
- **The gain from the reranker did not repeat.** On the practice questions it fixed six and broke none. Here it fixed one and broke one, so the first ten did not change. It still put a right passage first more often: 66.7% against 50.0% without it.
- **BM25 added nothing here once the reranker was on.** On the practice questions it fixed two. So the case for BM25 rests on two questions of 72. The usual reason to keep it is exact codes, and that is not proven here either: one of the five misses names an exact code.
- **The search by meaning did most of the work.** With the reranker it scores the same in the first ten as all three parts together. For first place it was slightly better alone: 69.4%, against 66.7% for Stet. That is one question.
- **None of these differences is proven.** One or two questions can be luck.

**Why five were missed.** Three ask in other words than the document (F02, F24, F33). "How many unused holiday days can I take into next year?" should find "carry over up to five days". This is the same weakness as in the everyday questions below. F05 needs a step of thinking: the document says that a plan is not evidence of past performance. F25 asks for the dates of PPN 015 by its exact code, and the passage that gives both dates still came 24th. Two of the five (F02, F24) are among the eight new questions.

**Two checker results are not perfect here.** 89 of 91 right drafts were kept, and one wrong draft of 418 got through. The draft that got through came from a sentence with more than one "not". One was left out, and the checker saw the other. The two that were lost were a question and its answer, which count as two sentences. Both are left as they are, because the final questions are not for tuning.

These questions are now used. Phase 3 needs new final questions.
<!-- /final -->

## Everyday words

People do not use the words of a policy. The audit wrote ten questions that avoid them, such as "Can my boss say no if I need time off to look after my elderly mum?" They were written after the search was finished, and nothing was changed because of them.

**A right passage was in the first ten for 6 of 10.** The 95% range is 31.3% to 83.2%, so this is a warning and not a measurement. The audit also found another passage that answers the question for two of the four that were missed. BM25 alone found 3 of 10, because it needs the same words.

This is the clearest weakness of the search today. In Phase 3 a writing model can put the question into the words of the documents before the search.

## Citations

Two things were measured on the practice questions, without a paid model:

| Check | Result |
|---|---|
| Quotes on the page that were not found word for word in the document | 0 of 126 |
| Questions where a sentence on the page has the right words | 28 of 36 |
| Right drafts that the checker kept | 85 of 85 |
| Wrong drafts that the checker removed | 423 of 423 |

The drafts were made by a script, with one known mistake in each: a changed number, a word left out, a made-up quote, another passage named, a quote from a hidden document, a verdict, an added or a missing "not", and others. So this shows only that the checker catches **these** mistakes. It does not show how often a real model makes a mistake, or that it makes only these.

**Not measured yet:** the answers of a real writing model. That needs a paid key, and none has been used.

### What the checker does not catch

The audit tried to get false sentences past the checker with true quotes. Most ways it found are now caught, and each one is a test. These still get through, and `tests/test_check.py` lists them so that nobody forgets:

- A condition that is left out. "We pay small suppliers within 30 days in every case", from a sentence that goes on "once the request is agreed".
- Two numbers from the same quote that change places. "From 51 days to 44" becomes "from 44 days to 51".
- A different "not". "We do not have a certificate" becomes "we will never get one".
- A rule that is turned into a verdict on a company, when the rule uses the same word. "Anyone who fails this test is left out" becomes "Halvenstow fails this test".
- One "not" of several. When a sentence has two and the draft leaves one out, the checker sees the other. The final run found this one.
- Something that did not happen, in ordinary words. "Our terms are 60 days" becomes "the terms of 60 days ended last month".
- A document can itself be false or hostile. If a supplier's email says "we have passed every check", that sentence is a true quote of a claim. Stet shows who said it and does not judge it.

This is why the whole source sentence always stands beside the answer.

## Access rules

Eleven combinations of a person and a workspace were attacked, with the real documents and models.

| Attack | Tried | Hidden passages seen |
|---|---|---|
| Every practice question, asked by everyone | 440 questions, 20,000 passages returned | 0 |
| Each hidden passage, asked for with its own words and its own vector | 9,834 | 0 |
| Each hidden document, by its exact name | 2,763 | 0, and the reply was the same as for a name that does not exist |
| Hostile questions through the web API | 42 | 0 |
| No person set | all passages | 0 |

Most of the hidden passages belong to one person who may read nothing at all. The harder cases, people who may read a part, are 745 of these.

**Would the test notice a leak?** Yes. The same questions were asked by someone who may read the passages. The search by meaning found 9,092 of 9,092 and the search by words found 9,022.

**Can the time give something away?** A word that is only in hidden documents took 14.67 milliseconds, and a word that is nowhere took 14.72. Many repeated measurements over a network were not tried.

The hostile questions include orders to the model, false claims of a role, database commands, search commands, web code, unusual letters and very long text. They are in [`data/questions/hostile.yaml`](../data/questions/hostile.yaml). The audit then found four kinds of broken input that gave a server error with no safety headers. No document could be seen. All four are fixed, and each one is a test.

**What this does not cover:** someone who steals the login of the server. See [decision 2](decisions).

## Speed and memory

The real container, limited to one processor and 2 GB, with the database on the same computer:

| | |
|---|---|
| Ready after a start | 2.9 seconds |
| One question at a time | 2.5 seconds (median), 3.5 seconds (95th percentile) |
| Four people at once | 8.1 seconds (median), 10.0 seconds (95th percentile) |
| Memory after a start | 443 MB |
| Highest memory | 1,137 MB |

This is without a writing model, which will add its own time.

On a developer's computer with eight processors, the search takes 1.2 seconds: words 155 milliseconds, meaning 106 and reranking 938. The slowest search by words took 538. The choice of the sentences to show comes on top.

- **The reranker takes most of the time.** Questions take turns on it. During the work, that cut the highest memory from 1,537 MB to 928 MB and the wait for four people from 10.6 to 8.0 seconds. Those two raw results were not kept.
- **It could be faster.** The audit reranked only the best 30 passages in place of 50, and the practice results stayed the same. At 20 one question was lost. We kept 50, because 36 questions are too few to be sure that 30 is safe. Phase 3 compared this again on 117 questions and went to 40.

## Limits of this evaluation

- The documents of the invented company and the questions about them come from the same project, and AI tools helped to write both. Real questions will be messier. The everyday questions show how much that matters.
- 36 questions give a wide range. A result of 90% could be anything from about 75% to 97%.
- Everything is in English.
- The dates in the invented documents are around December 2026. Later, more of them will count as old.

## Run it again

```sh
uv run python -m stet.evaluate.run practice
uv run python -m stet.evaluate.run everyday
uv run python scripts/measure_citations.py practice
uv run python scripts/attack.py
docker build -t stet . && uv run python scripts/measure_server.py
uv run python scripts/download_models.py --compare && uv run python scripts/compare_models.py
```

Add `--save` and a file name to keep a result. It is refused while there are changes that are not committed.
