# The investigator

Most questions need one search and one answer. Some need more: the first passages name another document, an old version hides the new one, or two contracts have to be compared. For these there is one small agent that looks further.

It is on by default, and `STET_INVESTIGATIONS=no` switches it off. It had to beat the simple path on the same questions first, and [it did](#what-the-real-model-did).

## What it does

1. The simple path always runs first: one search, one draft, the checks.
2. `needs_more` decides whether to look further. It says yes when the first answer does not cover the question, or when the question is about several documents ("which contracts", "what is the difference"). It is one short function, so it can be measured on its own.
3. In each step the model gets the question, what it kept, and the last result. It replies with one step in a fixed format. Code runs the step.
4. When it ends, the model has chosen passages and nothing else. **It never writes the answer.** The answer is written and checked in the same way as every other one.
5. The second answer is shown only when it covers at least as much as the first. When the first one stays, it still gets every known disagreement that the investigation found about its sentences.

## The six tools

| Tool | What comes back |
|---|---|
| search | Up to 5 passages for some words |
| open | A document from a given place |
| versions | The versions of a document, and which one applies on the day |
| links | Documents that replace it, are replaced by it, refer to it or apply to it, with the sentence that proves it |
| disagreements | Known sentences that do not agree with it |
| facts | Amounts, dates and duties in it, with their sentences |

All six only read. There is no tool that writes, sends, opens a web page or runs code.

## What stops it

| Limit | Value | Who holds it |
|---|---|---|
| Decisions of the model | 8. The last one runs nothing, because nobody would read what it finds | The loop |
| Money for one question, everything included | $0.012 | The database, before each call |
| Calls for one question | 12 | The database |
| Money kept back for the answer and for its paid check | $0.0052 and $0.0019, the highest price of the longest prompt. The local check costs nothing | The database, as part of each step |
| Time | No step starts after 35 seconds, and each one gets at most 8 | The loop |
| The same step again | Counted, and not run | The loop |
| Size of one result | About 5,000 characters | The tools |
| Passages kept | 10 | The loop |

It ends in one of five ways: finished, steps, money, time or stopped. Every way except "finished" puts a sentence on the page that there may be more in the documents. When something breaks while it looks further, the first answer is still given.

## What it cannot do

**It cannot see more than the person.** Each tool opens its own session for the person who asked, so the row rules of the database decide. The model does not choose the person, the workspace, the day or the limits. There is no place for them in a step.

**It cannot name a document that it was not shown.** It uses labels such as "D3" that code gave out. A label that was never given, a document that is hidden by now, and an empty result give the same reply: "Nothing was found."

**It cannot speak to the reader.** The steps are shown in fixed words of the system. The search words are the only words of the model, and they are left out when they look like a link, an address or a verdict, or when they are long.

**A document cannot give it orders that matter.** A text can try to make the model search for something silly. The worst result is a wasted step. The tests in `tests/test_attacks.py` use a pretend model that obeys every such text.

**What moves is gone.** At the end everything is read from the database once more: the passages, the reason beside each one, the known disagreements, and every passage that a step has read. If anything about the answer is different, the person gets the closest passages and nothing of the old answer. If anything that a step read is different, all steps are left out, because a count or a search word can give away a document that no step names.

**The total time of a request is not hidden.** An answer that was thrown away still took its time, and a saved answer is faster than a new one. The person can measure both. This says that something changed, and not what.

## What the reader sees

Under the answer there is a line such as "Looked further in 3 steps". It opens a list: what was done, with which document, and how much was found.

## Known limits

- An investigation is not saved. The final answer is, for the same evidence. The same question by the next person costs the steps again.
- The text of a passage is cut after 700 characters in a step. The answer itself uses the whole passage.
- Its gain is small and rests on few questions. The same 38 questions gave 25, 26 and 22 right answers in three runs, so a difference of three can be chance.
- `needs_more` misses some: 4 of the 38 questions were not right on the simple path, and no investigation started, because the first answer looked complete.

## What the real model did

Measured on 24 December 2026 with Claude Haiku 5.5. Right means that the answer quotes the right passage, holds the facts, and a second model (Sonnet 5.6) found every sentence fully supported.

| 38 open questions (practice 2) | Simple | Investigator |
|---|---|---|
| Right | 22 | **25** |
| Quotes from the passage with the right words, of 35 | 29 | 33 |
| Holds every fact, of 35 | 23 | 28 |
| Says "no answer" although there is one, of 35 | 2 | 0 |
| Sentences that the judge calls fully supported | 37 of 44 | 44 of 50 |
| Cost of one question, mean and highest | $0.0008, $0.0014 | $0.0018, $0.0054 |
| Seconds, median and longest | 5.0, 10.0 | 6.9, 32.5 |

It started for 17 of the 38 questions and took 3 steps on average, 7 at most. Five questions were right only with it, and two only without it.

**Other instructions did not help.** We asked the writer for sentences that are true when read alone, and for no sums. Two runs gave 26 and 22 right answers, with 46 of 52 and 46 of 56 sentences fully supported. That is no better than before, so the old instructions came back. The runs did show a fault: 6 of 182 answers were cut off, because the model thinks in the same room in which it writes. The room is twice as large now.

**When there is no answer.** On 30 other questions it said so for 19 of the 20 that have none, and never for the 10 that have one. That run used the other instructions, which say the same about missing answers.

The raw results are the files `phase-3-answers-*` and `phase-3-marks-*` in [results](results).

## Measuring it

```
uv run python scripts/measure_answers.py data/questions/practice-2.yaml --dry-run
uv run python scripts/measure_answers.py data/questions/practice-2.yaml --spend 0.20 --save docs/results/FILE.json
```

Both paths get the same questions. The result names the questions that are right only with the investigator, those that are right only without it, and those where the rule in `needs_more` did not start one although the first answer was not right.
