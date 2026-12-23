# Phase 3: advanced intelligence and agents

**Goal:** when documents disagree, are out of date or cover different cases, Stet finds out which evidence applies to this question, on this date, for this person, and shows why the rest does not.

**Not in this phase:** the finished screens for disagreements, impact and runs (Phase 4), and the public launch (Phase 5). The page gets only what is needed to show the new engine.

**What is assumed**

- "Knowledge graph" means typed links and typed facts in the same PostgreSQL database. A separate graph is a small experiment and stays outside the server until it proves its value.
- Rules that code can apply come first. A paid model is asked only where the rules cannot decide, and code checks what it returns.
- One investigator with a few read-only tools. No team of agents.
- The 40 final questions of Phase 2 are used up. They are practice questions from now on.

## Targets

Fixed on 23 December 2026, before any Phase 3 code was written. They are not changed after a result is seen. If one is missed, the real figure is published.

| Measure, on held-back material | Target |
|---|---|
| A right passage in the first ten, all questions | at least 85% |
| The same, for questions in everyday words (Phase 2: 6 of 10) | at least 75% |
| The right version is used for a question about a date | at least 90% |
| An old rule is given as the rule of today | at most 5% of dated questions |
| The answer holds the facts that it needs | at least 80% |
| Stet says so when the documents have no answer | at least 80% |
| Sentences shown that their source fully supports, judged by a second model | at least 95% |
| The checker removes a wrong sentence | at least 85% |
| The checker keeps a right sentence | at least 90% |
| Warnings about money, dates and numbers that are correct | at least 80% |
| Planted disagreements about money, dates and numbers that are found | at least 70% |
| Tool calls in one investigation | at most 8 |
| Cost of one investigation | at most 1 penny |
| Hidden passages, titles, links or findings shown, through every tool | 0 |
| One simple answer on one processor, median | at most 6 seconds |
| Highest memory of the server | below 2 GB |

The GraphRAG experiment has no target. Its result is published either way.

**The rule for keeping a part of the search.** A part stays only if, over all practice questions, it puts a right passage in the first eight for at least three more questions than it loses, or if it makes the search clearly cheaper without losing any.

## Held-back material

Written by Codex, a different model from another company, which did not build Stet. It gets the existing documents and a description of the file format, and nothing about how the search or the checks work. The builder does not open the files. A script checks them and prints only an id when something is wrong. They are committed before the engine is finished, so anyone can see that they did not change.

1. Forty questions about the documents that exist now.
2. A second invented organisation in another line of work, with its own documents, people, access groups, questions and planted disagreements. It shows whether Stet works outside the example it was built with.
3. Pairs of a source sentence and a claim, for the checker.

## Tasks

| # | Task | Proof |
|---|---|---|
| 1 | Held-back material and more practice questions | The script finds every quoted word, and every asker may read the answer |
| 2 | Everyday words: find out why the search fails, then compare a better model and a rewritten question | Practice questions, with each part added and removed |
| 3 | A stricter checker: conditions, several "not"s, swapped numbers, conclusions | The known gaps of Phase 2 become normal tests. Right sentences are still kept |
| 4 | A date for each question, and the right version for that date | Tests with dates before, between and after versions |
| 5 | Facts: each number, amount, date and duty with its exact words, scope and dates | Every fact stands word for word in its passage |
| 6 | Typed links between documents: replaces, refers to, applies to, repeats | Every link names the sentence that proves it. Nobody sees a link to a hidden document |
| 7 | Disagreements with six labels: same meaning, replaced, different scope, not in force yet, real conflict, unclear | `data/halvenstow/answer-key.yaml`, written before this code |
| 8 | Answers that say which source applies, which lost, why, and what is not known | Scripted model in tests, the real one in the measurements |
| 9 | The investigator: at most eight tool calls, money set aside before each step, every step recorded | Tests for each limit. It must beat the simple path to be used |
| 10 | GraphRAG on 100 documents | A table with recall, cost and time, good or bad |
| 11 | Private deployment, prepared and checked | A list of accounts and permissions. Nothing is switched on without approval |
| 12 | Audits, fixes, one final run, report | Two separate reviewers and Codex |
