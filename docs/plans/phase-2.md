# Phase 2: core RAG engine

**Goal:** answer questions from documents in five kinds of source, with citations checked by code, and with access rules enforced by the database.

**Not in this phase:** comparing statements, answering for a past or future date, links between rules, the investigator, and the finished screens. Those are Phases 3 and 4.

**Stack:** Python 3.13, FastAPI, PostgreSQL 17 with pgvector, ONNX Runtime, Claude Haiku 5.5 behind a gateway, React and TypeScript.

## Rules for every task

- The engine knows nothing about any one company or subject. Halvenstow exists only in `data/`. A test enforces this.
- No query runs without a user. No user means no rows.
- No model call happens outside the gateway, which checks the spending limits first.
- Text from the model is never shown as HTML and never becomes a link.
- A statement without a verified quote is removed.
- Stet reports what sources say. It does not declare that a person or company complies with a rule.
- Targets are fixed below. If one is missed, the real figure is published.

## Targets

| Measure | Target |
|---|---|
| A right passage is in the top 10 | at least 85% of answerable questions |
| Quotes shown that exist word for word in the source | 100% |
| Hidden passages shown, for every role and question | 0 |
| Files without an access rule that are accepted | 0 |

## Tasks

| # | Task | Main files | Proof |
|---|---|---|---|
| 1 | Database, roles and row-level security | `src/stet/db/`, `migrations/` | `tests/test_access.py`: every role sees only its own rows, no user sees nothing, and the test fails when a policy is removed |
| 2 | Document model and loader | `src/stet/ingest/model.py`, `load.py` | A document with no access group is refused. Loading twice changes nothing |
| 3 | Readers: web, PDF, Word, wiki, messages, tables | `src/stet/ingest/readers/` | One small real file of each kind |
| 4 | Public documents | `scripts/fetch_public.py` | A manifest with address, licence, date and fingerprint |
| 5 | Halvenstow documents and answer key | `data/halvenstow/` | Every planted fact is found word for word in its file |
| 6 | Passages | `src/stet/ingest/passages.py` | Text is never changed, headings are kept, size limits hold |
| 7 | Embeddings and reranking | `src/stet/models/` | Same text gives the same vector. A related pair scores above an unrelated pair |
| 8 | Search: words, meaning, merge, rerank | `src/stet/search/` | Unit tests for the merge. Real search tests on the small set |
| 9 | Questions, scoring and the first measurements | `data/questions/`, `src/stet/evaluate/` | Scores worked out by hand in the tests |
| 10 | Gateway, limits and cited answers | `src/stet/answer/` | Over the limit, the model is not called. An invented quote is removed |
| 11 | API and preview page | `src/stet/api/`, `web/` | Contract tests, and a check that no score, vector or hidden title is returned |
| 12 | Container, automatic checks and documents | `Dockerfile`, `.github/`, `docs/` | A clean checkout passes |

## Order

1, 2, then 3 to 6 together, then 7, 8, 9. Tasks 10 and 11 follow. The leak test is written with task 1 and grows with every task after it.
