# 1. One PostgreSQL database holds the text, the vectors and the access rules

**Decision.** Documents, word search, vectors, access rules, spending limits and saved answers all live in one PostgreSQL 17 database with the pgvector extension.

**Why.** Access rules are the reason. If the vectors sit in a separate service, every search needs a second filter there, and the two copies of the rules can drift apart. In one database, one rule protects every kind of search.

**What we gave up.** A search service such as Elasticsearch ranks words better without extra work. We write that ranking (BM25) ourselves, see [bm25.md](../bm25.md). A vector service scales further. Neither matters at 10,000 passages.

**Change this when** one workspace holds more than about a million passages, or when many people search at the same moment.
