# Held-back material for Phase 3.1

Written on 24 December 2026 by Codex, a model from another company that did not build Stet. It saw documents and the file format. It did not see the code, the plan or any result. The builders did not open these files before the code was frozen (tag `phase-3.1-frozen`). Then everything here was asked **once, of both versions of the code**: Phase 3 as tagged, and Phase 3.1.

| File | What it holds |
|---|---|
| `questions.yaml` | 30 questions about Halvenstow and the public documents: 9 with a code or a rare name, 7 in everyday words, 5 about a date, 5 that need a sum, 2 about scope, 2 without an answer |
| `sentences.yaml` | 119 written sentences with the words given as their proof: 59 right, 60 wrong |
| `sums.yaml` | 48 sums: two figures with their words, an operation, and the result or "refuse" |
| `org/` | A second invented company in another line of work: 34 documents, 30 questions and 130 pairs of statements with a label |

**What was changed before the first run.** A script did it and printed only ids:

- 2 lines `publisher_status: approved` were removed, because the loader does not know that word.
- A quote that did not stand in its document letter for letter was replaced by the loaded line that matches it best.
- 1 sentence (S038) and 2 sums (K14, K32) were taken out, because their words could not be found.

**What it is not.** One other model wrote the questions, the answers and the labels. No person has checked them all. The same model also stood in for the paid writer in a test that was not finished, so there it answered questions of its own kind. Its sum keys and labels are taken as they are, also where Stet looks right and the key looks wrong. Such cases are told in the results, and the figures are not changed.

The results are in `docs/results/phase-3.1-fresh-*.json`. After this run the material is open, so a good result on it proves nothing any more.
