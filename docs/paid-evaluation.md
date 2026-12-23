# The paid evaluation: what it would cost

**Status: nothing has been paid and nothing has been sent.** The owner decides if and when this starts.

The parts that need a paid model are the answers themselves, the steps of the investigator, and a second model that marks the answers. Everything else was measured for free.

## The steps, in order

| # | Step | Size | At most | Probably |
|---|---|---|---|---|
| 1 | The paid checker against the local one, on 126 written sentences and the pairs put aside | 118 calls | $0.12 | $0.04 |
| 2 | Everyday words: the question asked again in formal words | 384 calls | $0.22 | $0.08 |
| 3 | Answers to 48 open questions, by the simple way and by the investigator | 96 answers | $0.68 | $0.12 |
| 4 | A second model marks the sentences of step 3 | about 151 sentences | $0.52 | $0.17 |
| 5 | Up to three more rounds on 38 open questions, while the instructions are improved | 114 answers | $0.26 | $0.09 |
| 6 | A second model marks the last of those rounds | about 60 sentences | $0.21 | $0.07 |
| 7 | The hostile questions the simple way, and 12 of them by the investigator if it is chosen | up to 50 answers | $0.26 | $0.03 |
| 8 | **The sealed questions, once, in the way that was chosen** | 80 answers | $0.96 | $0.12 |
| 9 | A second model marks the sentences of step 8 | about 126 sentences | $0.44 | $0.14 |
| | **All** | | **$3.67** | **$0.86** |

With 20% tax, at £1 = $1.2786, that is at most £3.44 and probably about £0.81. If the investigator is not chosen after step 3, the highest cost falls to about $2.79.

## Why it is $3.67 now and not $4.09

The first plan came to $4.09 at most, and Stet may spend $4 in a month. If every call had cost its highest, Stet would have stopped during the last step, which marks the sealed answers. That is the worst place to stop. Three things changed:

1. **GraphRAG with names read by a model is out (up to $0.18).** Without a paid model a graph won one question of 36, and the rule asks for three. A paid test is not worth it without a better sign.
2. **The hostile questions go the simple way first (up to $0.24 less).** Only 12 are asked again with the investigator, and only if it is chosen.
3. **The whole evaluation has one limit: $3.75, first call to last.** Before, each database had its own limit of $4. The sealed questions use a second database, so both together could have spent more than $4 in a month. Now every script adds up the calls of all databases before it starts, and a new month brings no new money.

Two small things changed after this was added up. Four of the 42 hostile questions are refused before a model is called, which saves about $0.01. The instructions for the writer are 244 bytes longer, which adds less than $0.01. So the highest cost is still not above $3.67.

The money for the sealed steps 8 and 9 ($1.40) is kept back: the steps before them may use at most $2.27 together.

## Where the figures come from

- **At most:** for steps 1, 2 and 3 a dry run built the real prompts and counted them. One byte counts as one token, and the longest reply is assumed, so the real cost must be lower. An investigation counts with $0.012, because the database stops it there. Steps 5, 7 and 8 use the same figures for each question.
- **Probably:** a pretend model with a guessed length of reply. This is a guess. If it is wrong by a factor of three, all steps cost about $2.58.
- **What the second model reads:** each sentence with the whole passage that it quotes, so that it can see a limit in another line. For the 126 written sentences that is $0.44 at most.
- **Number of sentences:** the stand-in writer gave 126 sentences for 80 questions. Another model may write more.
- **Prices,** checked on 23 December 2026: Haiku 5.5 costs $0.10 for a million tokens read and $0.50 for a million written. Sonnet 5.6, which marks the answers, costs $2 and $10, and half of that in a [batch](https://platform.claude.com/docs/en/build-with-claude/batch-processing). See the [price list](https://platform.claude.com/docs/en/about-claude/pricing).

## How it fits the limits

| Limit in the database | What it means here |
|---|---|
| $0.012 and 12 calls for one question | No single question can cost more |
| $0.30 a day, in all databases together | This decides how long it takes, see below |
| $3.75 for the whole evaluation | It stays below the $4 that Stet may spend in a month, also when it runs over New Year |

- Every script needs an amount with `--spend`. Without it, nothing is sent.
- Money is set aside before each call and corrected afterwards. A call that costs more than was set aside stops all others.
- One script runs at a time. The sum over all databases is checked when a script starts.
- Each script saves after every call or question, so a stop costs nothing twice.
- The key belongs in a workspace with its own monthly limit, with prepaid credit and no automatic top-up.

## How long it takes

**About 6 days, and at most 13.** The limit of a day sets the pace, not the speed of the model.

| Day | Steps | Set aside at most | Probably spent |
|---|---|---|---|
| 1 | 1, 2 and 3 | one call at a time | $0.24 |
| 2 | First part of the marks in 4, first round of 5 | $0.30 | $0.13 |
| 3 | Rest of the marks in 4, two more rounds of 5 | $0.30 | $0.13 |
| 4 | 6 and 7. After this nothing changes any more | $0.29 | $0.10 |
| 5 | 8, the sealed questions, and the first part of 9 | $0.30 | $0.19 |
| 6 | Rest of 9 | $0.29 | $0.07 |

- A batch of marks sets its highest cost aside before it is sent. So the marks of steps 4 and 9 need two days each, although they cost much less in the end. A batch comes back within 24 hours, often sooner.
- **At most 13 days:** $3.67 divided by $0.30 is 12.2. That only happens when every call costs its highest.
- Each day needs the computer on and someone who starts the next step. A day begins at midnight UTC.

## Rules that are fixed before the first call

1. **The paid checker is used only if** it finds at least three more of the faults in the 126 written sentences than the local one, keeps at least as many right ones, and stays at 85% or more on the pairs put aside. See [decision 12](decisions/0012-a-local-model-checks-the-answers.md).
2. **The rewording is used only if** it puts a right passage in the first eight for at least three more questions than it loses.
3. **The investigator is used only if** it answers more questions right than the simple way.
4. **Instructions are improved on open questions only.** After that nothing changes any more, and the sealed questions are asked once. Their result is published, good or bad.
5. **The targets stay** as they are in [the plan](plans/phase-3.md).

## Stops

- After step 1, if the real cost is more than twice the probable one. Then the rest is calculated again and the owner is asked.
- At any step that would need a higher limit than the ones above.

## The commands

```sh
uv run python scripts/measure_checker.py data/questions/written.json --second paid --spend 0.04 --save docs/results/FILE.json
uv run python -u scripts/measure_rewording.py --spend 0.23 --save docs/results/FILE.json
uv run python scripts/measure_answers.py data/questions/practice-2.yaml --second local --spend 0.20 --save docs/results/FILE.json
uv run python scripts/measure_answers.py data/questions/hostile.yaml --path simple --second local --spend 0.10 --save docs/results/FILE.json
uv run python scripts/judge_answers.py docs/results/FILE.json --spend 0.30 --save docs/results/FILE-MARKS.json
```

The hostile run says for each answer if it repeats words of our instructions, or uses words of a passage that this person may not read. It saves the sentences and the quotes, so a person can read them too.

Add `--dry-run` in place of `--spend` to see the cost without sending anything.
