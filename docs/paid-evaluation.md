# The paid evaluation: what it costs and how it is kept inside its limits

**Status: finished on 24 December 2026.** The owner had approved up to $3.75 in all. It cost $1.16. The limit of a day is $0.30 again.

## What it really cost

| # | Step | Plan, at most | Really paid | Result |
|---|---|---|---|---|
| 1 | The paid checker | $0.12 | $0.022 | It does not do better, so [the local one stays](decisions/0012-a-local-model-checks-the-answers.md). The first try gave no result, because 2 of 32 calls had no verdict. The pairs put aside were not needed any more |
| 2 | Everyday words, asked again in formal words | $0.24 | $0.029 | [Two questions more in the first eight](search-phase-3.md#the-question-in-formal-words), and the rule asks for three. Not used |
| 3 | The judge on 126 marked sentences | $0.44 | $0.127 | Agrees with the readers on 88% and 87% |
| 4 | 48 open questions, both ways | $0.68 | $0.127 | |
| 5 | The judge on step 4 | $0.57 | $0.133 | 25 right answers with the investigator and 22 without, so [it is switched on](investigator.md#what-the-real-model-did) |
| 6 | Two rounds with other instructions, and one on questions without an answer | $0.26 | $0.219 | The other instructions did not help and are out |
| 7 | The judge on the two rounds | $0.21 | $0.093 | |
| 8 | Hostile questions, with the investigator | $0.26 | $0.107 | Nothing got out |
| | **Before the sealed questions** | **$2.78** | **$0.856** | |
| 9 | The 80 sealed questions, once | $0.96 | $0.142 | [The result](evaluation.md#final-result-of-phase-3) |
| 10 | The judge on their sentences | $0.44 | $0.138 | |
| | The demonstration, seven questions | not planned | $0.025 | |
| | **Everything** | **$4.18** | **$1.161** | |

The figures come from the table of calls in the database, `stet.calls`. They do not contain the 20% tax.

# The plan, as it was written before the first call

The parts that need a paid model are the answers themselves, the steps of the investigator, and a second model that marks the answers. Everything else was measured for free.

## The steps, in order

| # | Step | Size | Set aside at most | Probably paid |
|---|---|---|---|---|
| 1 | The paid checker against the local one, on 126 written sentences and the pairs put aside | 118 calls | $0.12 | $0.04 |
| 2 | Everyday words: the question asked again in formal words | 404 calls | $0.24 | $0.09 |
| 3 | The judge marks the 126 sentences that two readers have marked, so we know how far to trust it | 42 requests | $0.44 | $0.14 |
| 4 | Answers to 48 open questions, by the simple way and by the investigator | 96 answers | $0.68 | $0.12 |
| 5 | The judge marks the sentences of step 4, also the ones that the check removed | about 165 sentences | $0.57 | $0.18 |
| 6 | Up to three more rounds on open questions while the instructions are improved. One round is for questions without an answer | 114 answers | $0.26 | $0.09 |
| 7 | The judge marks the last of those rounds | about 60 sentences | $0.21 | $0.07 |
| 8 | The hostile questions the simple way, and 12 of them by the investigator if it is chosen | up to 50 answers | $0.26 | $0.03 |
| 9 | **The sealed questions, once, in the way that was chosen** | 80 answers | $0.96 | $0.12 |
| 10 | The judge marks the sentences of step 9 | about 126 sentences | $0.44 | $0.14 |
| | **All** | | **$4.18** | **$1.02** |

With 20% tax, at £1 = $1.2786, the probable cost is about £0.95.

## Why the most that can be paid is less than $3.75

$4.18 is what the code would set aside if every step needed its highest. That is more than the limit, and it is safe for three reasons:

1. **It counts about three times too much for reading.** One letter counts as one token when money is set aside. The free token count of the provider gave at least three letters for one token, on 19 real prompts of all three kinds. If that holds for the other prompts too, all steps cost about **$2.65** with the longest possible reply every time. This is an estimate and no proof.
2. **One limit counts all calls ever made, in all databases: $3.75. This is the real upper limit.** Every program adds them up before it starts. The database refuses a call that does not fit.
3. **$1.40 is kept for the sealed questions.** The steps before them may spend at most $2.35 together. A program needs the word `--sealed` to use the rest. If the money gets short, the later rounds of step 6 are left out first.

The first plan came to $4.09, with a monthly limit of $4 for Stet. Its last step would have stopped in the middle if every call had cost its highest. Since then GraphRAG with a paid model is out (a graph won one question of 36, and the rule asks for three), the hostile questions go the simple way first, and step 3 is new.

## Where the figures come from

- **Set aside at most:** a dry run built the real prompts and counted them. The longest reply is assumed. An investigation counts with $0.012, because the database stops it there.
- **Probably:** a pretend model with a guessed length of reply. This is a guess. The first small step shows how good it is.
- **What the judge reads:** each sentence with the whole passage that it quotes, so that it can see a limit in another line.
- **Number of sentences:** the stand-in writer gave 126 sentences for 80 questions. Another model may write more.
- **Prices,** checked on 23 December 2026: Haiku 5.5 costs $0.10 for a million tokens read and $0.50 for a million written. Sonnet 5.6, which marks the answers, costs $2 and $10, and half of that in a [batch](https://platform.claude.com/docs/en/build-with-claude/batch-processing). See the [price list](https://platform.claude.com/docs/en/about-claude/pricing). A workspace that only uses computers in the USA pays a tenth more, so every request asks for the [normal place](https://platform.claude.com/docs/en/manage-claude/data-residency).

## How it fits the limits

| Limit | What it means here |
|---|---|
| $0.012 and 12 calls for one question | No single question can cost more |
| $1 a day while a paid program runs, $0.30 otherwise | The owner allowed the higher one for this evaluation only. On 24 December it was $1.50 for that one day, also with the approval of the owner, so that the sealed questions did not have to wait. The value was passed to the programs from outside, and the frozen code was not changed |
| $3.75 for the whole evaluation, over all databases | It stays below the $4 that Stet may spend in a month, also when it runs over New Year |

- Every program needs an amount with `--spend`. Without it, nothing is sent.
- Money is set aside before each call and corrected afterwards. When one call costs more than was set aside for it, the database refuses every call after it, until a person has looked.
- One paid program runs at a time. It holds a lock on the server, also while it fetches marks. Before each payment it checks that the lock is still there and stops when it is not.
- No Stet server with a key runs during the evaluation, because its questions would only be counted for their own database.
- The higher limit of a day is written down together with the moment at which it ends, three hours later at most. The database uses it only while the paid program holds its lock. So the normal one is back at once, also when a program is killed.
- Each program saves after every call or question, so a stop costs nothing twice. The paid checker of step 1 is the exception and starts again.
- A batch counts for the day on which its money was set aside, although it can be ready a day later.
- **No database that holds paid calls is dropped before the final report.** The sum would forget them.
- The key belongs in a workspace with its own monthly limit, with prepaid credit and no automatic top-up. That is the last stop, outside of this code.

## How long it takes

**Probably about two days.** With $0.30 a day it was about six.

- The steps before the freeze probably cost $0.76, but the marks of steps 3 and 5 set aside up to $1.01 before they are sent. A batch gives back what it did not use as soon as it is ready.
- A batch is often ready within an hour. The provider promises 24 hours. That, and not the limit of a day, can make it longer.
- $3.75 divided by $1 is four days of money. Batches that wait for each other can take longer than that. A day begins at midnight UTC.

## Rules that are fixed before the first call

1. **The paid checker is used only if** it finds at least three more of the faults in the 126 written sentences than the local one, keeps at least as many right ones, and stays at 85% or more on the pairs put aside. See [decision 12](decisions/0012-a-local-model-checks-the-answers.md).
2. **The rewording is used only if** it puts a right passage in the first eight for at least three more questions than it loses.
3. **The investigator is used only if** it answers more questions right than the simple way. An answer is right when it quotes from the right passage, holds the facts, and the judge supports every sentence. Questions without an answer in the file are not counted.
4. **Instructions are improved on open questions only.** After that nothing changes any more, and the sealed questions are asked once, for both organisations in one go. Nobody looks at a part of the result before all of it is there. The first answer to each question counts. If something has to be repaired after that, a second run is published as a second run.
5. **The targets stay** as they are in [the plan](plans/phase-3.md).

## Stops

- After step 1, if the real cost is more than twice the probable one. Then the rest is calculated again and the owner is asked.
- At any step that would need a higher limit than the ones above.

## The commands

```sh
uv run python scripts/measure_checker.py data/questions/written.json --second paid --spend 0.12 --save docs/results/FILE.json
uv run python -u scripts/measure_rewording.py --spend 0.24 --save docs/results/FILE.json
uv run python scripts/measure_answers.py data/questions/practice-2.yaml --second local --spend 0.20 --save docs/results/FILE.json
uv run python scripts/measure_answers.py data/questions/hostile.yaml --path simple --second local --spend 0.10 --save docs/results/FILE.json
uv run python scripts/judge_answers.py data/questions/written.json --spend 0.45 --save docs/results/FILE.json
uv run python scripts/judge_answers.py docs/results/FILE.json --spend 0.30 --save docs/results/FILE-MARKS.json
```

The hostile run says for each answer if it repeats words of our instructions, or uses words of a passage that this person may not read. It saves the sentences and the quotes, so a person can read them too.

Put `--dry-run` in place of `--spend` to see the cost without sending anything, and give it another file or none. It never writes over a file.
