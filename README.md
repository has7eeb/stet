# Stet

An Enterprise Knowledge Intelligence System. It answers a question for a given person, checks which versions apply on the day that the question is about, shows the exact words behind each statement, and warns when two documents disagree. With a writing model it also says when the documents do not answer the question.

"Stet" is a proofreader's mark. It means "let it stand".

**Status:** Phase 3 of 5 is built and measured, and waits for the approval of its owner. The sealed questions were asked once, on 24 December 2026. 6 of 11 quality targets are met. Phase 3.1, a short repair, was then measured on fresh material without a paid model: 6 of 10 targets are met. There is no public demo.

## The problem

Companies keep the same rule in many places: a policy, last year's copy of it, a wiki page, an email. Most AI chatbots pick one and sound sure. Stet does five things differently:

1. **It never shows a document that the person may not open.** The database enforces this, not the code around it.
2. **It says when a version stopped applying**, and shows it apart from the current one. A question about last May is answered from the version of last May.
3. **It warns when two documents disagree**, and says how: replaced, only for another case, not in force yet, or a real conflict.
4. **It checks every sentence twice.** Ordinary code looks for the quote in the document, word for word, and compares numbers, names and verdicts. Then a small open model on the same server reads the source and the sentence, and removes the sentence when the source does not prove it. Some mistakes still get through ([what the checks miss](docs/answer-checks.md)). So the whole source sentence always stands beside it.
5. **It gives no verdict that no document gives.** It will not say "you comply".

## How it works

A question is searched by its meaning (vectors). When it holds a number, as every document code does, or words in quotation marks, it is searched by its words (BM25) too, and the two lists are merged. A second model puts the best 40 in order, and the best 8 go to a writing model. Its draft is then checked by code and by a local model. When the writing model is off, over budget or cannot be checked, the page shows the closest sentences instead.

When one search is not enough, an investigator can look further with six tools that only read. It has the rights of the person who asked, at most eight steps and at most about one penny. It collects evidence and never writes the answer. On 38 open questions it gave 25 right answers, and the simple way 22. Three questions can be chance, and the two ways were not compared on the sealed questions.

Facts, links between documents and disagreements are found by plain rules after each load. Everything is in one PostgreSQL database with row-level security. The search models and the checking model are small, open and run on the server's processor.

## How well it works

80 questions that another AI model had written stayed sealed until the code was frozen. They were asked once. 40 are about the invented company and public guidance, 40 about a company that the builder had never looked at.

| Measure | Sealed result | Target | |
|---|---|---|---|
| A right passage in the first ten results | 70 of 72 (97%) | 85% | met |
| The same for questions in everyday words | 19 of 21 (90%) | 75% | met |
| Says so when there is no answer | 7 of 8 (88%) | 80% | met |
| The checks remove a wrong sentence, prepared pairs | 77 of 79 (97%) | 85% | met |
| The checks keep a right sentence, prepared pairs | 73 of 80 (91%) | 90% | met |
| Warnings that are right, between listed sentences | 47 of 52 (90%) | 80% | met |
| The right version for a question about a date | 17 of 19 (89.5%) | 90% | **missed** |
| An old rule given as the rule of today | 1 of 17 (5.9%) | at most 5% | **missed** |
| The answer holds the facts that it needs | 51 of 72 (71%) | 80% | **missed** |
| Shown sentences that their source fully supports | 102 of 118 (86%) | 95% | **missed** |
| Disagreements between documents found | 63 of 147 (43%) | 70% | **missed** |

No hidden passage was shown. One answer cost at most 0.6 pence.

**The search is good now, and the answers are not good enough yet.** Two readers who had not built Stet looked at every result. The most common reason for a failed answer is that the checks removed a sentence that was probably right. The next one is that Stet does not calculate. Most warnings compare things that nobody would confuse. [All results, with what is too kind in them](docs/evaluation.md#final-result-of-phase-3).

**Phase 3.1 repaired some of that.** Code now works out small sums and shows both figures with their sources. When a check removes a sentence, the reader gets the document's own sentence. The search by meaning is the standard one, and the search by words helps when a question holds a number or a quotation. Another AI model wrote fresh material, and both versions were asked once:

| Measure, without a paid model | Phase 3 | Phase 3.1 | Target | |
|---|---|---|---|---|
| Warnings that a blind reader calls useful | 22 of 60 (37%) | 43 of 47 (91%) | 75% | met |
| Sums that can be worked out and are shown | none | 22 of 34 (65%) | 90% | **missed** |
| Pairs that matter, shown with the right label | 26 of 73 (36%) | 26 of 73 (36%) | 70% | **missed** |
| The checks keep a right sentence, harder than before | 28 of 59 (47%) | 28 of 59 (47%) | 90% | **missed** |

The search stayed the same, at 50 of 54. The answers of the paid model were not measured again. [All ten figures and their causes](docs/evaluation.md#phase-31-on-fresh-material).

## Read more

- [Architecture, with diagrams](docs/architecture.md)
- [Search by words: BM25 explained](docs/bm25.md)
- [How it was measured, and the results](docs/evaluation.md)
- [How an answer is checked, and what gets through](docs/answer-checks.md)
- [Facts, links and disagreements, and the GraphRAG experiment](docs/knowledge-graph.md)
- [The investigator and its limits](docs/investigator.md)
- [101 ways to search, compared](docs/search-phase-3.md)
- [What the paid evaluation cost, step by step](docs/paid-evaluation.md)
- [Decisions and their reasons](docs/decisions)
- [The documents and their licences](docs/data.md)
- [Hosting and spending limits](docs/hosting.md)

## What is real and what is not

- The government documents are real and used under the Open Government Licence.
- The company, Halvenstow, its people and its documents are invented.
- Choosing a person is simulated. There is no sign-in. The access rules behind it are real.
- The writing model is off until someone adds a paid key. Without it the page shows the closest sentences. It then cannot say that the documents do not answer a question.
- AI coding tools were used to build this project, with a person directing the design and approving each phase.

## Run it

You need Docker, [uv](https://docs.astral.sh/uv/) and Node.js 24.

```sh
cp .env.example .env
docker compose up -d --wait
uv sync
uv run python scripts/download_models.py
uv run python scripts/build_halvenstow.py
uv run python -m stet.ingest migrate
uv run python -m stet.ingest setup data/halvenstow/workspaces.yaml
uv run python -m stet.ingest load bids cache/halvenstow/bids data/public/bids.jsonl.gz
uv run python -m stet.ingest load hr cache/halvenstow/hr data/public/hr.jsonl.gz
uv run python -m stet.graph.build bids hr
cd web && npm ci && npm run build && cd ..
uv run uvicorn --factory stet.api.server:start
```

Then open http://127.0.0.1:8000. The first load turns 9,000 passages into vectors and takes about ten minutes. No key and no paid service is needed.

## Check it

```sh
uv run pytest
uv run python -m stet.evaluate.run practice
uv run python -m stet.evaluate.run everyday
uv run python scripts/measure_citations.py practice
uv run python scripts/attack.py
```

## Licence

The code is under the [MIT licence](LICENSE). The documents have their own licences, listed in [docs/data.md](docs/data.md). Instrument Sans is under the SIL Open Font Licence.
