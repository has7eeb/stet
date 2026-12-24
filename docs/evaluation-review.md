# A sceptical look at the evaluation

By the agent that worked on the answer checks, on 23 December 2026. It has not seen the sealed set. No label and no target was changed.

## How sure the figures are

| Figure | Result | True share, 95% range | Target |
|---|---|---|---|
| Faulty written sentences removed | 4 of 12 | 14% to 61% | 85% |
| Right written sentences kept | 103 of 114, and 101 after the last review | 84% to 95% | 90% |
| Planted mistakes removed, pairs put aside | 162 of 172 | 90% to 97% | 85% |
| A right passage in the first ten | 103 of 117 | 81% to 93% | 85% |
| The same, everyday words | 6 of 10 | 31% to 83% | 75% |
| Warnings that are right | 20 of 23 | 68% to 95% | 80% |
| Planted disagreements found | 24 of 28 | 69% to 94% | 70% |

Only the first and the third are decided. The others can lie on either side of their target.

## Problems, the most important first

1. **The checker is tested on the wrong mistakes.** The sealed pairs hold planted mistakes, and it finds 94% of those. A writing model mostly leaves out a limit, and there it finds a third. A good sealed result would hide this. *Fix: also save the sentences that were removed, let the judge mark them, and publish that share beside the one for pairs.* Today only their number is saved.
2. **Nobody has tested the judge.** One model decides if 95% is reached. It comes from the same company as the writer. It reads only the quoted passage, so it misses a limit in another section, as in 8 of 32 cases of `limits-tuning.yaml`. *Fix: before step 8 it marks the 126 sentences that two readers have marked, and its agreement is published. That costs at most $0.44, so another step has to shrink.*
3. **"No answer" has too few questions.** Earlier sets had 4 in 40. Even 8 of 8 only shows more than 68%. *Fix: use `no-answer-tuning.yaml` for one of the three rounds in step 5.*
4. **The labels depend on the reader.** Two readers agree on 95% of the sentences, but only on 7 of the 13 that one of them calls incomplete. *Fix: publish the figure for each reader, as [the checks](answer-checks.md) do now.*
5. **Some answer keys are too narrow.** Of the 14 misses in 117 questions, at least two have a right passage in the first ten that the key does not list: Q16 (the same rule on two pages) and E05 (the pricing page of the playbook). *Fix: publish the sealed figure with the key as it is. List such cases after it, under another name.*
6. **Codex has three roles.** It wrote the sealed set and the sentences on which the checks were tuned, and it does the last review. *Fix: say so beside the result.*
7. **Three measures do not match their words.** The writer reads the first eight passages, not ten (102 of 117, not 103). Of 28 planted disagreements 24 are found, but 20 are shown. "Holds the facts" looks for listed words, so other words count as missing. *Fix: the figure of the code comes first, and any other reading gets its own name.*
8. **Most open figures are too kind,** because models, limits and rules were chosen on them. Untouched were the first run on the written sentences (96 of 114) and the first run of the `-aside` files on 24 December, where the search held up and the warnings did not. Still untouched is the sealed set.
9. **Eight old questions without an answer get no mark** (P37 to P40, F37 to F40), because their files do not say "not found". So any answer to them counts as good when two ways are compared. *Fix: leave them out of that comparison.*

**What was done about them by 24 December 2026.** 1: removed sentences are saved and marked. 2: the judge marked the 126 sentences, and agrees with the readers on 88% and 87% of them. 3: 30 questions were asked, and 19 of the 20 without an answer were recognised. 4 and 6: the figures say so. 5 and 7: this will stand beside the sealed figures. 8: nothing more could be done. 9: these questions are left out of the comparison of the two ways.

**What the sealed run showed.** Point 1 came true: 77 of 79 planted mistakes were removed, and only 4 of 20 faulty sentences in real answers. The rules removed 10 sentences whose text is still not saved. Point 3: 7 of 8. Point 5 came true for three questions (H17, H27, N03). They count as failures. [The result](evaluation.md#final-result-of-phase-3).

## The sealed run

The order is sound: open questions first, then nothing changes, then once. Two gaps are left.

- **A repair after the first sealed question** would mean asking again. *Fix, written down now: the first answer to each question counts, and a second run is published as a second run.*
- **No code kept back the $1.40.** It does now: a program needs the word `--sealed` for it.

## The change in `spend.py`

Counting over all databases is right. These three were open. The first and the last are fixed, and no database with paid calls is dropped before the final report:

- **It looks only at the start.** Two scripts at once can each take what is left. *Fix: a lock in the database for the whole run.*
- **It forgets with the database.** When one is dropped, its calls leave the sum. *Fix: the limit at the provider has to be the real stop.*
- **A crashed test counts as spending,** because its database is called `stet_second_`. That is safe, but confusing. *Fix: call it `stet_test_second_`.*
