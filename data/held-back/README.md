# Held-back material for Phase 3

Written on 23 December 2026 by Codex, a model from another company that did not build Stet. It saw the documents and the file format. It did not see the code, the search or the checks. The builder did not open these files before the final measurement. `scripts/check_material.py` checked them and printed only ids.

| File | What it holds |
|---|---|
| `questions.yaml` | 40 questions about Halvenstow and the public documents |
| `claims.yaml` | 159 pairs of a claim and the words given as its proof. One more was left out, because its words could not be found |
| `org/` | Skellmorrow Ferries, an invented company in another line of work: 44 documents, 40 questions and 206 pairs of statements with a label |

How the pairs in `org/disagreements.yaml` are counted, fixed before the first run:

- The finder reports a pair of sentences with a label. It is **correct** when the list has the same two sentences with the same label.
- A pair in the list is **found** when the finder reports the same two sentences, whatever the label.
- Pairs labelled `same meaning` are not warnings and are counted apart.
- The two targets are about pairs whose `measure` is money, percentage, duration, date or number.
