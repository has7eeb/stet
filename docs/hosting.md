# Putting Stet online

**Status: not done.** Nothing here has been switched on. Each account and each paid service needs the owner's approval first.

## What it would use

| Part | Service | Plan | Expected cost |
|---|---|---|---|
| Server | Google Cloud Run, one instance, London is not in the lowest price group so `europe-west1` | Free monthly allowance | £0 to about £0.75 |
| Database | Neon, PostgreSQL 17, London | Free, no card | £0 |
| Written answers | Claude API, Haiku 5.5 | Prepaid credit, automatic top-up off | About £1.85 at 50 answers a day. Never more than £3.75 |

Prices were checked on 22 December 2026 at £1 = $1.2786, with 20% tax added. Check them again before switching anything on.

## The limits, from the inside out

1. **In the database:** 30 cents a day, 4 dollars a month, 20 questions a day for one visitor, 200 a day in total. The server cannot change the limits. It does report the cost of each call itself, so the next limit matters: it does not trust the server.
2. **In the Claude Console:** a monthly limit of 4 dollars, and no automatic top-up. When the credit is gone, calls fail and people see passages only.
3. **In Google Cloud:** a limit of one instance for the whole service, no minimum instance, and a spend cap. Cloud Run can go above the limit for a short time, and a Google cap can take some time to act and covers only the services it names. It is the last line and not the first.

## Private first

The first version stays private. Cloud Run is started with `--no-allow-unauthenticated`, so only Google accounts with the Cloud Run Invoker permission can open it. Check that list before calling it private: anyone who is an owner or editor of the project is on it. The owner opens the page with `gcloud run services proxy stet`. This is separate from the demo people, who are simulated.

## Steps

1. **Owner:** make a Neon project (PostgreSQL 17, London, free plan) and put its address in `.env` as `STET_OWNER_URL`. Do not paste it into a chat.
2. **Owner:** invent a long password for the read-only login and put a second address in `.env` as `STET_APP_URL`: the same host and database, with the user `stet_app` and that password. Special characters must be written as in a web address, so `@` becomes `%40`.
3. `uv run python -m stet.ingest migrate` creates `stet_app` with that password. Then run `setup` and `load`. The server checks its own login when it starts, and stops if the access rules do not bind it.
4. **Owner:** make a Google Cloud project, set the spend cap, and turn on Cloud Run, Artifact Registry and Secret Manager.
5. **Owner:** make a Claude API key in its own workspace with a monthly limit. Store it in Secret Manager, with `STET_APP_URL` and a long random text as `STET_VISITOR_SECRET`. That text keeps the daily count of each visitor right when the server restarts.
6. Build and send the container, then deploy:

```sh
gcloud run deploy stet --image <image> --region europe-west1 --no-allow-unauthenticated \
  --cpu 1 --memory 2Gi --min-instances 0 --max 1 --concurrency 4 --timeout 60 \
  --set-env-vars STET_PROXIES=1 --set-secrets STET_APP_URL=stet-app-url:latest,STET_ANTHROPIC_KEY=stet-anthropic-key:latest,STET_VISITOR_SECRET=stet-visitor-secret:latest
```

7. Measure memory and speed there, and run `scripts/attack.py` with the hosted addresses. The part that goes through the API is left out on a hosted database, because it needs more questions than the daily limit allows.

## Things to know

- Neon refuses a password that is already hashed, so the migration sends the password of `stet_app` as text over an encrypted connection. Clear it from the statistics afterwards with `SELECT pg_stat_statements_reset();`.
- The free database sleeps after a few minutes. The first question after a rest takes longer.
- The owner's login is used only on the developer's machine. It must never be given to Cloud Run.
- To stop all spending at once, remove the secret `stet-anthropic-key` from the service. Stet then shows passages only.
