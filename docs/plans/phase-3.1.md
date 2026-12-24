# Phase 3.1: repair what the sealed questions showed

**Goal:** fewer right sentences lost, small sums that can be checked, warnings that a reader needs, and dates that are read as people mean them.

**Not in this phase:** new screens, new models, hosting, and anything of Phase 4.

**The result of Phase 3 stays as it is.** 6 of 11 quality targets were met and 5 were missed. The files `docs/results/phase-3-sealed-*.json` are locked by a test, and the commit has the tag `phase-3-sealed`. The sealed questions of Phase 3 are open now, so they can show a cause, but a good result on them proves nothing.

**What is assumed**

- No paid call is made without a new approval. So everything that can be measured for free is measured first, and the written answers wait.
- The checks may become stricter or softer only where a measurement shows it. No target is lowered.
- Written on 24 December 2026, before any code of this phase.

**Where it stands, 24 December 2026.** Built, reviewed twice by Codex, frozen and measured. 6 of the 10 free targets are met: [results](../evaluation.md#phase-31-on-fresh-material). The five targets that need the paid model are not measured and wait for an approval. A free try with a stand-in writer was [stopped before its end](../evaluation.md#whole-answers-started-and-not-finished). Everything below this line is as it was written before the work, except for this note.

## What is built

| # | Part | Why |
|---|---|---|
| 1 | **Sums by code.** The model names two figures, the quotes that hold them, and one operation. Code works out the result and shows the working. The model never writes a result | 7 of 23 failed answers needed a sum or a conclusion |
| 2 | **No right sentence is lost in silence.** When the checks remove a sentence and its quote is real, the reader gets the sentence of the document itself, word for word | 9 of 23 failed answers |
| 3 | **Fewer faulty sentences.** The 20 faulty sentences of the sealed run and the marked open ones show which rule is missing | 4 of 20 were caught |
| 4 | **The page says what is missing** | 16 of 22 answers "in part" did not |
| 5 | **The simplest search that is good enough** becomes the standard one | The search by meaning alone found 71 of 72, and the whole pipeline 70 |
| 6 | **Only warnings that a reader needs** | 9 of 40 were useful |
| 7 | **Dates as people mean them.** "The end of September" is not the 15th, and a report is not a rule that starts on its day of publication | False notes in the demonstration and in H19 |

### The shape of a sum

A statement of the draft can carry one sum. It names the operation and two inputs:

- `do`: `plus`, `minus`, `times`, `percent of`, `less percent`, `before` or `after`. "Less percent" is a price with a discount. "Before" and "after" are a time of day and a duration.
- `first` and `second`: the figure as it stands in the text, and the passage and the exact words that hold it. A figure can also come from the question itself, and then the page says so.

Code refuses a sum when a figure is not in its words, when the units do not fit, or when a word in front of the figure makes it something else, such as "up to". It is exact decimal arithmetic. The page shows both figures with their sources, the operation and the result. **What code cannot see:** whether the model chose the right two rows. That is why the working is always shown.

## The rule for the search

Written before the comparison. All open questions with an answer are asked, and the sealed ones of Phase 3 with them, because they are open now. Also the documents that are asked for by their code. Ways to compare: Stet as it is, meaning only, meaning and then the second model, and each of the last two with the search by words only when the question holds a code or a document number.

**The simplest way becomes the standard one if** it loses at most two more questions than it wins in the first eight, **and** loses no document that is asked for by its code. "Simplest" is the one with the fewest models and searches. If none passes, everything stays as it is. The fresh questions then confirm or refute the choice, and the result is published either way.

## The fresh evaluation

Codex writes new material, as in Phase 3. It sees documents and the file format, and not the code, the plan or the results. The builders do not open it. It is asked once, after the code is frozen, of **both** versions of the code: Phase 3 as tagged, and Phase 3.1.

| File in `data/held-back-3.1` | What it holds |
|---|---|
| `org/` | A second invented company in another line of work, with pairs of statements and questions |
| `questions.yaml` | Questions about Halvenstow and the public documents: codes and rare names, everyday words, dates, sums, no answer |
| `sentences.yaml` | A question, a quote and a sentence, right or wrong. Many repeat a name or a number of the question |
| `sums.yaml` | Two figures with their words, an operation, and the result or "refuse" |

### Targets

| Measure, on fresh material | Target | Paid? |
|---|---|---|
| A right passage in the first ten | at least 85% | no |
| The same for everyday words | at least 75% | no |
| The right version stands before the others in the search | at least 90% | no |
| The checks remove a wrong sentence | at least 85% | no |
| The checks keep a right sentence | at least 90% | no |
| A sum that is shown is right | all of them | no |
| A sum that can be worked out is shown | at least 90% | no |
| Warnings, drawn by lot, that a reader calls useful | at least 75% | no |
| Pairs that matter (real conflict, replaced, not in force yet) shown with the right label | at least 70% | no |
| Hidden passages shown | 0 | no |
| The answer holds the facts that it needs | at least 80% | yes |
| Shown sentences that their source fully supports | at least 95% | yes |
| The right version is used, and an old rule given as today's | at least 90%, at most 5% | yes |
| Says so when there is no answer | at least 80% | yes |
| Cost of one answer | at most 1 penny | yes |

- A sentence of the document that takes the place of a removed one is counted apart, as "shown in the words of the document". It is not a kept sentence.
- The usefulness of a warning is judged by Codex, which gets the two sentences and their documents in mixed order, without the label and without knowing which version of the code made the warning.
- The old measure "disagreements found", 43%, is also given again, so that both phases can be compared by it.

## Who does what

Two agents work side by side, each in its own copy of the project. One has the answers (parts 1 to 4), the other the search, the warnings and the dates (parts 5 to 7). Codex reviews the joined code. The time limit for building is two hours.
