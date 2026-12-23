# Stet

An Enterprise Knowledge Intelligence System. It answers a question for a given person, checks which versions apply today, shows the exact words behind each statement, and says so when the evidence is old. With a writing model it also says when the documents do not answer the question.

"Stet" is a proofreader's mark. It means "let it stand".

**Status:** Phase 2 of 5. The core works on a developer's computer. There is no public demo yet.

## The problem

Companies keep the same rule in many places: a policy, last year's copy of it, a wiki page, an email. Most AI chatbots pick one and sound sure. Stet does four things differently:

1. **It never shows a document that the person may not open.** The database enforces this, not the code around it.
2. **It says when a version stopped applying**, and shows it apart from the current one.
3. **It checks every quote.** Ordinary code looks for the quote in the document, word for word. It then compares the numbers, units, names, limits and "not" in the sentence with it, and removes a sentence that fails. The code cannot tell whether a sentence understood its source, and some mistakes get through ([known gaps](docs/evaluation.md#what-the-checker-does-not-catch)). So the whole source sentence always stands beside it.
4. **It gives no verdict that no document gives.** It will not say "you comply".

## How it works

A question goes through two searches: by words (BM25) and by meaning (vectors). The results are merged, a second model puts the best 40 in order, and the best 8 go to a writing model. Its draft is then checked by code. When the writing model is off or over budget, the page shows the closest sentences instead.

Everything is in one PostgreSQL database with row-level security. The search models are small, open and run on the server's processor.

## How well it works

On 36 questions that were kept apart until the end, Stet put a right passage in the first ten for 31: **86.1%**. With so few questions the true figure could be anywhere from 71% to 94%. No hidden passage was shown in the leak tests, and every quote on the page was found word for word.

It is weaker when people use everyday words that are not in the documents: 6 of 10. The practice questions gave 100%, but they were used to choose the models, so that is not the result to trust. [All results, with what each part adds](docs/evaluation.md).

## Read more

- [Architecture, with diagrams](docs/architecture.md)
- [Search by words: BM25 explained](docs/bm25.md)
- [How it was measured, and the results](docs/evaluation.md)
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
cd web && npm ci && npm run build && cd ..
uv run uvicorn --factory stet.api.server:start
```

Then open http://127.0.0.1:8000. The first load turns 9,000 passages into vectors and takes a few minutes. No key and no paid service is needed.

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
