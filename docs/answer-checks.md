# How an answer is checked

A language model writes a draft. Nobody ever sees the draft. Code takes it apart, sentence by sentence, and shows only what a document in front of it supports.

## The order of the checks

| Step | Who does it | What it does |
|---|---|---|
| 1. The quote | Code | Each sentence names a passage and the words that prove it. The words must stand in that passage, letter for letter. |
| 2. The whole sentence | Code | The quote grows to the full sentence of the document, with the line above it when it is an item of a list. Everything below compares with that. |
| 3. Hard rules | Code | Numbers with their units, dates, names, "not", and verdicts such as "you comply" must be in the source. |
| 4. Soft rules | Code | Conditions, order, "all" and "only", plans told as done, and words with the opposite meaning. |
| 5. The second check | A model, when switched on | Reads each sentence that is left beside its source, and can only remove it. |
| 6. The page | Code | Shows the sentence, its source beside it, and how many sentences were removed and why. |

**No model can bring a sentence back.** The second check gets only what the rules let through. The set `HARD` in `check.py` names the rules that stay absolute whatever model is used later. The others are judgements about words, so a better judge may take their place.

**The page says which checks were made.** The field `second_check` is "off", "done" or "did not run". When it is switched on and does not run, the page says so in red, and the answer is not saved for the next person.

**Words of a model are never shown as a reason.** Each reason comes from a fixed list.

## What the rules catch, and what they miss

The rules were measured on pairs of a sentence and its source, in other subjects than the demonstration company. The pairs were split in two before any rule was changed. One half was used to improve the rules. The other half, put aside, was not.

| 23 December 2026, rules alone | Right sentences kept | Wrong sentences removed |
|---|---|---|
| Target | 90% | 85% |
| Used for tuning, both sets | 179 of 182 (98%) | 190 of 211 (90%) |
| **Put aside, both sets** | **129 of 145 (89%)** | **134 of 172 (78%)** |
| Put aside, rules of Phase 2 | 131 of 145 (90%) | 73 of 172 (42%) |

**Both targets are missed on the half that counts.** The half used for tuning looks better, which is what tuning does. The half put aside is also a little flattered: some rules were taken out because removing them did not lower its result.

By kind of mistake, on the pairs put aside:

| Kind | Removed | |
|---|---|---|
| A "not" added or left out | 13 of 13 | |
| A number changed | 7 of 7 | |
| A time changed | 6 of 6 | |
| A unit changed | 12 of 14 | |
| Two facts exchanged | 16 of 19 | |
| About somebody or something else | 16 of 19 | |
| A limit turned round | 15 of 18 | |
| A condition left out | 25 of 30 | |
| Told as more general than it is | 15 of 20 | Known gap |
| **A conclusion that does not follow** | **9 of 26** | **Known gap, and the largest** |

Rules compare words. A wrong conclusion often uses only words of the source: "The site is open to visitors on weekdays" becomes "The site is closed at the weekend", and the rules keep it. No list of words finds that. That is why there is a place for a second check, and why the rules were frozen instead of made longer.

The figures are in `docs/results/phase-3-checker-*.json`, one file for each half. The files that end in `-before` hold the rules of Phase 2.

## The second check

`SecondCheck` in `second.py` is one function: it gets the sentences with their sources, and gives back for each one whether to keep it, a reason, and what it cost. Anything that fits can take the place. It is off by default (`STET_SECOND_CHECK`).

One such checker is built: `PaidCheck`, one more call to the paid model for each answer. It has not been measured, because no money may be spent yet. A dry run over all 828 pairs gives 220 calls, at most $0.21, and probably about $0.08. The last figure is a guess.

```
uv run python scripts/measure_checker.py data/questions/claims-own.yaml aside --second paid --dry-run
```

## What the checks do not prove

- **They do not prove that the answer is complete.** An exception in a passage that was not found stays unknown. The investigator looks for more, and the page says when it stopped early.
- **They do not prove that the document is right.** A document that says something false, or that itself says "you comply", can be quoted. The page always names the document, so the words are never those of Stet.
- **They do not judge a mistake in the rules of the day.** Which version applies comes from the dates and links in the documents. When those are wrong or missing, the reason next to the source shows what was used.
