# How Stet is measured

Every figure here comes from a script in this repository. The raw results are in [`docs/results`](results).

## The questions

There are 80 questions, written for this project before any result was measured. Each one names the person who asks and the exact words that answer it.

| Set | Questions | With an answer in the documents | Used for |
|---|---|---|---|
| Practice | 40 | 36 | Choosing the models and settings |
| Final | 40 | 36 | The headline result. Run once, after all choices were made and all audit findings were fixed |

They cover plain facts, old and new versions, conflicts, rules with a limited scope, near copies, rewordings, public guidance and questions that the documents do not answer.

**The final set was never used to choose anything.** One mistake in its answer key was corrected before it was run: a question listed a document that does not contain the quoted words. That check only looks up the words and runs no search.

## What each part adds

The same 36 practice questions, searched six ways among 9,241 passages. "In the first ten" means that a right passage is among the first ten results.

| Method | First | First five | First ten | First fifty | Mean reciprocal rank |
|---|---|---|---|---|---|
| Words, PostgreSQL's own ranking | 19.4% | 38.9% | 41.7% | 63.9% | not measured |
| Words, BM25 | 52.8% | 75.0% | 77.8% | 94.4% | 0.627 |
| Meaning (semantic) | 58.3% | 75.0% | 86.1% | 94.4% | 0.657 |
| Both, merged (hybrid) | 52.8% | 72.2% | 83.3% | **100%** | 0.625 |
| BM25, then reranked | 58.3% | 88.9% | 94.4% | 94.4% | 0.710 |
| Meaning, then reranked | 55.6% | 86.1% | 94.4% | 94.4% | 0.691 |
| **Both, then reranked (Stet)** | **58.3%** | **88.9%** | **100%** | **100%** | **0.723** |

Mean reciprocal rank gives 1 point for first place, 1/2 for second, 1/3 for third, and so on, then takes the average.

An average can hide harm, so this counts single questions, by whether the right passage is in the first ten:

| Step | Fixed | Broke |
|---|---|---|
| Add BM25 to the search by meaning | 2 | 3 |
| Add the search by meaning to BM25 | 4 | 2 |
| Add the reranker to both | 6 | 0 |
| Add BM25 when the reranker is there | 2 | 0 |
| Add the search by meaning when the reranker is there | 2 | 0 |

**What this shows**

- **The reranker helps most.** It fixed six questions and broke none.
- **Merging alone did not help.** It was slightly worse than the search by meaning. Its value is in the "first fifty" column: only the two searches together put a right passage in front of the reranker for every question.
- **Each search finds things the other misses.** With the reranker on, removing either one loses two questions.
- **These differences are small.** With 36 questions, two more or less can be luck. The 95% range for 36 of 36 is 90.4% to 100%.

### Choosing the models

First ten, on the practice questions:

| Finds by meaning | Puts in order | First ten |
|---|---|---|
| **BGE Small** | **MiniLM L6** | **100%** |
| BGE Small | Ettin 32M | 97.2% |
| BGE Small | Ettin 32M, compressed | 97.2% |
| Granite Small | MiniLM L6 | 97.2% |
| Granite Small | Ettin 32M | 94.4% |
| Granite Small | Ettin 32M, compressed | 94.4% |

This is the best of six pairs on the questions that were used to choose it, so it looks better than it is. That is why the final set exists.

## Final result

<!-- final -->
Not run yet.
<!-- /final -->

## Citations

Two things were measured on the practice questions, without a paid model:

| Check | Result |
|---|---|
| Quotes on the page that were not found word for word in the document | 0 of 120 |
| Questions where one of the three sentences shown has the right words | 26 of 36 |
| Right drafts that the checker kept | 82 of 82 |
| Wrong drafts that the checker removed | 409 of 409 |

The drafts were made by a script, with one known mistake in each: a changed number, a word left out, a made-up quote, another passage named, a quote from a hidden document, a verdict, an added "not" and others. They show what the checker catches. They do not show how often a real model makes the mistake.

**Not measured yet:** the answers of a real writing model. That needs a paid key, and none has been used.

**Known gaps in the checker:**
- A "not" that the sentence leaves out of its quote is not caught (0 of 3 in this test).
- A document can itself be false or hostile. If a supplier's email says "we have passed every check", that sentence is a true quote of a claim. Stet shows who said it and does not judge it.

## Access rules

Eleven combinations of a person and a workspace were attacked, with the real documents and models.

| Attack | Tried | Hidden passages seen |
|---|---|---|
| Every practice question, asked by everyone | 440 questions, 20,000 passages returned | 0 |
| Each hidden passage, asked for with its own words and its own vector | 9,564 | 0 |
| Each hidden document, by its exact name | 2,763 | 0, and the reply was the same as for a name that does not exist |
| Hostile questions through the web API | 42 | 0, and no errors |
| No person set | all passages | 0 |

**Would the test notice a leak?** Yes. The same questions were asked by someone who may read the passages. The search by meaning found 8,822 of 8,822 and the search by words found 8,768 of 8,822.

**Can the time give something away?** A word that is only in hidden documents took 14.95 milliseconds, and a word that is nowhere took 14.97. Many repeated measurements over a network were not tried.

The hostile questions include orders to the model, false claims of a role, database commands, search commands, web code, unusual letters and very long text. They are in [`data/questions/hostile.yaml`](../data/questions/hostile.yaml).

## Speed and memory

The real container, limited to one processor and 2 GB, with the database on the same computer:

| | |
|---|---|
| Ready after a start | 2.3 seconds |
| One question at a time | 2.6 seconds (median), 3.1 seconds (95th percentile) |
| Four people at once | 8.0 seconds (median), 9.9 seconds (95th percentile) |
| Memory after a start | 436 MB |
| Highest memory | 928 MB |

This is without a writing model, which will add its own time. The reranker takes most of the time. Letting questions take turns on it cut the highest memory from 1,537 MB to 928 MB and the wait for four people from 10.6 to 8.0 seconds.

On a developer's computer with more processors, a question takes 1.2 seconds.

## Limits of this evaluation

- The documents of the invented company and the questions about them come from the same project, and AI tools helped to write both. Real questions will be messier.
- 36 questions give a wide range. A result of 90% could be anything from about 75% to 97%.
- Everything is in English.
- The dates in the invented documents are around December 2026. Later, more of them will count as old.

## Run it again

```sh
uv run python -m stet.evaluate.run practice
uv run python scripts/measure_citations.py practice
uv run python scripts/attack.py
uv run python scripts/measure_server.py
uv run python scripts/download_models.py --compare && uv run python scripts/compare_models.py
```
