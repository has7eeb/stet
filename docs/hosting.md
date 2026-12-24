# Putting Stet online

**Status: prepared, not switched on.** No account, no paid service and no server exists yet. Each one needs the owner's approval first.

## What it would use

| Part | Service | Plan | Expected cost a month |
|---|---|---|---|
| Server | Google Cloud Run in `europe-west1`, one small instance that is off when nobody uses it. London is in a dearer price group | Free monthly allowance | £0. Without the allowance, 6,000 checked answers would cost about £1.14 |
| Image and secrets | Artifact Registry and Secret Manager | 0.5 GB and 6 secret versions are free. With the checking model the image is 845 MB compressed, and only the newest one is kept | £0.03. Without written answers the image is 283 MB and free |
| Database | Neon, PostgreSQL 17, London | Free, no card, 1 GB. The data takes 81 MB | £0 |
| Written answers | Claude API, Haiku 5.5 | Prepaid credit, automatic top-up off | At most £3.75, the limit in our own database |

Highest total: £1.14 + £0.03 + £3.75 = £4.92. The target is under £5.

How the £1.14 was worked out: 200 answers a day is our own limit, so 6,000 a month, at 7 seconds each. That is 42,000 processor seconds at $0.000024 ($1.008) and 84,000 GiB-seconds at $0.0000025 ($0.21). Together $1.22, divided by 1.2786, plus 20% tax. The 7 seconds were a guess for the simple way. With the investigator and the real model one question takes 11 seconds on average. But it also costs $0.002, so the limit of $4 ends the written answers after about 2,000 in a month. The other 4,000 questions show passages only, in about 3 seconds. That is 2,000 x 11 + 4,000 x 3 = 34,000 seconds, less than the 42,000 above. So the highest total stays under £5.

How the £0.03 was worked out: 0.845 GB less the free 0.5 GB is 0.345 GB, at $0.10 a month.

## What the server needs

Measured in the real container with one processor and 2 GB, and a pretend writing model that replies at once. The checked sentences were the longest of their passages, so real ones should take less time.

| | Without the checking model (Phase 2) | With it |
|---|---|---|
| Ready after a start | 2.9 s | 14 s |
| Memory after a start | 443 MB | 1,251 MB |
| Highest memory | 1,137 MB | 1,372 MB |
| One answer at a time, median | 2.5 s | 3.8 s |
| One answer at a time, 95 of 100 are faster than | 3.5 s | 7.5 s |
| Four people at once, median | 8.1 s | 10.6 s |
| Image, compressed | 283 MB | 845 MB |

- **2 GB is enough**, and 1 GB is not.
- **The first visitor after a quiet time waits** about 14 seconds more, because the server is off when nobody uses it.
- **The target of 6 seconds for one simple answer** is met by a small step: 2.9 seconds for everything on the server and 2.8 seconds for the writing model, half of the time (372 calls on 24 December). Together that is 5.7 seconds. The two were not measured in one run.
- The first measurement gave 1,835 MB and 5.2 seconds. Reading the texts one at a time, and not in groups, brought both down. The scores stayed the same.

**With the larger search model** ([decision 13](decisions/0013-a-larger-model-for-the-search-by-meaning.md)) the server with the checking model was measured again on 24 December 2026, and with the old search model in the same way. Other programs used the computer, so the times go up and down.

| | Larger model, three runs | Old model, one run |
|---|---|---|
| Highest memory | 1,330, 1,639 and 2,148 MB | 1,499 MB |
| Of that at the end, without files that can be read again | 1,314, 1,540 and 1,312 MB | 1,346 MB |
| One answer at a time, median | 3.5, 2.9 and 3.9 s | 3.4 s |
| One answer at a time, 95 of 100 are faster than | 6.1, 5.2 and 10.1 s | 5.2 s |
| Four people at once, median | 11.2, 9.0 and 9.2 s | 11.2 s |

- **The model makes no difference that can be seen** in time or memory.
- **One run reached the limit of 2 GB.** It was the first start of a new image. We think that the system kept the model files in memory after it read them, and that it can drop them when it needs the space. No run was stopped for lack of memory. This must be watched on the real server.
- For these runs the new code and model were put into the image of the last measurement.

**The final code, in an image that was built from the start:** 1,338 MB at most, also in its first start. Ready after 7.3 seconds. One answer takes 2.9 seconds (median) and 4.8 seconds (95 of 100 are faster), without the writing model. Four people at once wait 8.8 seconds.

The raw results are in [phase-2-server.json](results/phase-2-server.json), [phase-3-server.json](results/phase-3-server.json) and [phase-3-server-2.json](results/phase-3-server-2.json), which holds the run with the final code.

Prices checked on 23 December 2026: [Cloud Run](https://cloud.google.com/run/pricing), [Artifact Registry](https://cloud.google.com/artifact-registry/pricing), [Secret Manager](https://cloud.google.com/secret-manager/pricing), [Neon](https://neon.com/pricing). Check them again on the day.

## The limits, from the inside out

1. **In the database:** about 1 penny for one question, 30 cents a day, 4 dollars a month, 20 questions a day for one visitor, 200 a day in total. The server cannot change these. It does report the cost of each call itself, so the next limit matters: it does not trust the server.
2. **In the Claude Console:** a monthly limit on the workspace, and no automatic top-up. When the credit is gone, calls fail and people see passages only.
3. **In Google Cloud:** one instance for the whole service, none when it is quiet, and a [spend cap](https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps) of £2 on Cloud Run. A normal budget only sends emails. A cap pauses the service for the rest of the month. It counts the cost before the free allowance is taken off, it can act late, and anything used until then is still charged. So it is the last line and not the first.

## Private first

The first version stays private. Cloud Run is started with `--no-allow-unauthenticated`, so only Google accounts with the Cloud Run Invoker permission can open it. Anyone who is an owner or editor of the project has it, so check that list before calling it private. The owner opens the page with `gcloud run services proxy stet`. This is separate from the demo people, who are simulated.

## Steps

The owner does every step that makes an account, spends money or handles a secret.

1. **Owner, Neon:** make a project called `stet` on the Free plan, PostgreSQL 17, London.
2. **Owner, on the computer:** make a file `.env.hosted` in this folder. Git ignores it. It holds two lines:
   - `STET_OWNER_URL=` and the address that Neon shows.
   - `STET_APP_URL=` and the same address with the user `stet_app` and a long password that you invent. Special characters are written as in a web address, so `@` becomes `%40`.
3. Fill the database from the computer:

   ```sh
   uv run --env-file .env.hosted python -m stet.ingest migrate
   uv run --env-file .env.hosted python -m stet.ingest setup data/halvenstow/workspaces.yaml
   uv run --env-file .env.hosted python -m stet.ingest load bids cache/halvenstow/bids data/public/bids.jsonl.gz
   uv run --env-file .env.hosted python -m stet.ingest load hr cache/halvenstow/hr data/public/hr.jsonl.gz
   uv run --env-file .env.hosted python -m stet.graph.build bids hr
   uv run --env-file .env.hosted python scripts/attack.py
   ```

   The last line tries to read hidden documents on the real database. It leaves out the part that goes through the API, because that needs more questions than the daily limit allows.
4. **Owner, Google Cloud:** make a project, add billing, set the spend cap of £2 on Cloud Run, install the `gcloud` tool and run `gcloud auth login`.
5. **Owner, Secret Manager:** add the secrets `stet-app-url` (the second address of step 2) and `stet-visitor-secret` (a long random text). Add `stet-anthropic-key` only when answers may cost money.
6. Look at what would happen, then do it:

   ```sh
   ./scripts/deploy.ps1 -Project <project id>
   ./scripts/deploy.ps1 -Project <project id> -Go
   ```

   It stops at the first step that fails. At the end it checks that nobody without a sign-in can open the page. Add `-WithModel` to give the server the Claude key.
7. Measure memory and speed there with `scripts/measure_server.py`.

## Rights that the project needs

| Who | Rights |
|---|---|
| The owner's Google account | Owner of this one project. That holds everything the script needs |
| The server's own account, `stet-run` | Reading its two or three secrets. Nothing else |
| The database login of the server, `stet_app` | Reading rows that the access rules allow, and the functions that count money and questions |

## Things to know

- The script was tested with a pretend `gcloud` and a pretend `docker`. It has not run against Google yet.
- Neon refuses a password that is already hashed, so the migration sends the password of `stet_app` as text over an encrypted connection. Clear it from the statistics afterwards with `SELECT pg_stat_statements_reset();`.
- The free database sleeps after a few minutes. The first question after a rest takes longer.
- The owner's database login is used only on the developer's machine. It must never be given to Cloud Run.
- To stop all spending at once, remove the secret `stet-anthropic-key` from the service. Stet then shows passages only.
