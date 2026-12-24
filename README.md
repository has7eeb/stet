# Stet

An Enterprise Knowledge Intelligence System. It answers a question for a given person, checks which versions apply on the day that the question is about, shows the exact words behind each statement, and warns when two documents disagree. With a writing model it also says when the documents do not answer the question.

"Stet" is a proofreader's mark. It means "let it stand".

**Status:** Phase 3 of 5, in progress. Everything that needs no paid model is built and measured. Answers by the real writing model are not measured yet. There is no public demo.

## The problem

Companies keep the same rule in many places: a policy, last year's copy of it, a wiki page, an email. Most AI chatbots pick one and sound sure. Stet does five things differently:

1. **It never shows a document that the person may not open.** The database enforces this, not the code around it.
2. **It says when a version stopped applying**, and shows it apart from the current one. A question about last May gets the rule of last May.
3. **It warns when two documents disagree**, and says how: replaced, only for another case, not in force yet, or a real conflict.
4. **It checks every sentence twice.** Ordinary code looks for the quote in the document, word for word, and compares numbers, names and verdicts. Then a small open model on the same server reads the source and the sentence, and removes the sentence when the source does not prove it. Some mistakes still get through ([what the checks miss](docs/answer-checks.md)). So the whole source sentence always stands beside it.
5. **It gives no verdict that no document gives.** It will not say "you comply".

## How it works

A question goes through two searches: by words (BM25) and by meaning (vectors). The results are merged, a second model puts the best 40 in order, and the best 8 go to a writing model. Its draft is then checked by code and by a local model. When the writing model is off, over budget or cannot be checked, the page shows the closest sentences instead.

When one search is not enough, an investigator can look further with six tools that only read. It has the rights of the person who asked, at most eight steps and at most about one penny. It collects evidence and never writes the answer. On 38 open questions it gave 25 right answers, and the simple way 22.

Facts, links between documents and disagreements are found by plain rules after each load. Everything is in one PostgreSQL database with row-level security. The search models and the checking model are small, open and run on the server's processor.

## How well it works

This is the final result of Phase 2. Phase 3 has a new sealed set of questions, which is used once at the end. Until then its figures come from open questions: [Phase 3 so far](docs/evaluation.md#phase-3-so-far).

On 36 questions that were kept apart until the end, Stet put a right passage in the first ten for 31: **86.1%**. With so few questions the true figure could be anywhere from 71% to 94%. No hidden passage was shown in the leak tests, and every quote on the page was found word for word.

It is weaker when people use everyday words that are not in the documents: 6 of 10. The practice questions gave 100%, but they were used to choose the models, so that is not the result to trust. [All results, with what each part adds](docs/evaluation.md).

## Read more

- [Architecture, with diagrams](docs/architecture.md)
- [Search by words: BM25 explained](docs/bm25.md)
- [How it was measured, and the results](docs/evaluation.md)
- [How an answer is checked, and what gets through](docs/answer-checks.md)
- [Facts, links and disagreements, and the GraphRAG experiment](docs/knowledge-graph.md)
- [The investigator and its limits](docs/investigator.md)
- [101 ways to search, compared](docs/search-phase-3.md)
- [What the paid evaluation would cost](docs/paid-evaluation.md)
- [Decisions and their reasons](docs/decisions)
- [The documents and their licences](docs/data.md)
- [Hosting and spending limits](docs/hosting.md)

## What is real and what is not

- The government documents are real and used under the Open Government Licence.
- The company, Halvenstow, its people and its documents are invented.
- Choosing a person is simulated. There is no sign-in. The access rules behind it are real.
- The writing model is off until someone adds a paid key, so answers written by a model have not been measured yet. Without it the page shows the closest sentences. It then cannot say that the documents do not answer a question.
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
