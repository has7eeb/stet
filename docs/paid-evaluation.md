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
| 7 | GraphRAG with names that a model has read | 107 calls | $0.18 | $0.07 |
| 8 | The hostile questions | 42 answers | $0.50 | $0.06 |
| 9 | **The sealed questions, once, in the way that was chosen** | 80 answers | $0.96 | $0.12 |
| 10 | A second model marks the sentences of step 9 | about 126 sentences | $0.44 | $0.14 |
| | **All** | | **$4.09** | **$0.98** |

With 20% tax, at £1 = $1.2786, that is at most £3.84 and probably about £0.92.

## Where the figures come from

- **At most:** for steps 1, 2, 3 and 7 a dry run built the real prompts and counted them. One byte counts as one token, and the longest reply is assumed, so the real cost must be lower. An investigation counts with $0.012, because the database stops it there. Steps 5, 8 and 9 use the same figures for each question.
- **Probably:** a pretend model with a guessed length of reply. This is a guess. If it is wrong by a factor of three, all steps cost about $2.93.
- **What the second model reads:** each sentence with the whole passage that it quotes, so that it can see a limit in another line. For the 126 written sentences that is $0.44 at most.
- **Number of sentences:** the stand-in writer gave 126 sentences for 80 questions. Another model may write more.
- **Prices,** checked on 23 December 2026: Haiku 5.5 costs $0.10 for a million tokens read and $0.50 for a million written. Sonnet 5.6, which marks the answers, costs $2 and $10, and half of that in a [batch](https://platform.claude.com/docs/en/build-with-claude/batch-processing). See the [price list](https://platform.claude.com/docs/en/about-claude/pricing).

## How it fits the limits

| Limit in the database | What it means here |
|---|---|
| $0.012 and 12 calls for one question | No single question can cost more |
| $0.30 a day | At the probable cost the money lasts 4 days. The marks of step 10 need 2 parts, because the highest cost is set aside before a batch is sent. **Plan about 6 days** |
| $4 a month | The probable cost is a quarter of it. If the costs were at their highest, the database would stop the last step, and it would go on in the next month |

- Every script needs an amount with `--spend`. Without it, nothing is sent.
- Money is set aside before each call and corrected afterwards. A call that costs more than was set aside stops all others.
- Each script saves after every call or question, so a stop costs nothing twice.
- The key belongs in a workspace with its own monthly limit, with prepaid credit and no automatic top-up.

## Rules that are fixed before the first call

1. **The paid checker is used only if** it finds at least three more of the faults in the 126 written sentences than the local one, keeps at least as many right ones, and stays at 85% or more on the pairs put aside. See [decision 12](decisions/0012-a-local-model-checks-the-answers.md).
2. **The rewording is used only if** it puts a right passage in the first eight for at least three more questions than it loses.
3. **The investigator is used only if** it answers more questions right than the simple way.
4. **A graph is used only if** it wins at least three questions more in the first eight.
5. **Instructions are improved on open questions only.** After that nothing changes any more, and the sealed questions are asked once. Their result is published, good or bad.
6. **The targets stay** as they are in [the plan](plans/phase-3.md).

## Stops

- After step 1, if the real cost is more than twice the probable one. Then the rest is calculated again and the owner is asked.
- At any step that would need a higher limit than the ones above.

## The commands

```sh
uv run python scripts/measure_checker.py data/questions/written.json --second paid --spend 0.04 --save docs/results/FILE.json
uv run python -u scripts/measure_rewording.py --spend 0.23 --save docs/results/FILE.json
uv run python scripts/measure_answers.py data/questions/practice-2.yaml --second local --spend 0.20 --save docs/results/FILE.json
uv run python scripts/judge_answers.py docs/results/FILE.json --spend 0.30 --save docs/results/FILE-MARKS.json
uv run python scripts/extract_graph.py --spend 0.18
```

Add `--dry-run` in place of `--spend` to see the cost without sending anything.
