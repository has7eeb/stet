# Putting Stet online

**Status: prepared, not switched on.** No account, no paid service and no server exists yet. Each one needs the owner's approval first.

## What it would use

| Part | Service | Plan | Expected cost a month |
|---|---|---|---|
| Server | Google Cloud Run in `europe-west1`, one small instance that is off when nobody uses it. London is in a dearer price group | Free monthly allowance | £0. Without the allowance, 6,000 simple answers would cost about £0.98 |
| Image and secrets | Artifact Registry and Secret Manager | 0.5 GB and 6 secret versions are free. The image is 283 MB compressed, and only the newest one is kept | £0 |
| Database | Neon, PostgreSQL 17, London | Free, no card, 1 GB. The data takes 74 MB | £0 |
| Written answers | Claude API, Haiku 5.5 | Prepaid credit, automatic top-up off | At most £3.75, the limit in our own database |

Highest total: £0.98 + £3.75 = £4.73. The target is under £5.

How the £0.98 was worked out: 200 answers a day is our own limit, so 6,000 a month, at 6 seconds each. That is 36,000 processor seconds at $0.000024 ($0.864) and 72,000 GiB-seconds at $0.0000025 ($0.18). Together $1.04, divided by 1.2786, plus 20% tax.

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
