# How Stet works

Stet answers a question from the documents that one person is allowed to read. It shows the exact words behind each sentence and says when a source is old.

## The parts

```mermaid
flowchart LR
  subgraph prepare["On a developer's machine"]
    files["Files, pages, emails, chat, wiki, tables"] --> readers["Readers"]
    readers --> passages["Passages of about 160 words"]
    passages --> embed["Embedding model"]
  end
  subgraph db["PostgreSQL: one database"]
    rules["Access rules"]
    store[("Documents, versions, passages, vectors")]
    money["Spending limits"]
  end
  subgraph live["Live server"]
    api["API"] --> search["Search"]
    search --> rerank["Reranking model"]
    rerank --> gateway["Model gateway"]
    gateway --> check["Citation check"]
  end
  embed -- "owner's login" --> store
  page["Page in the browser"] --> api
  search -- "read-only login" --> rules --> store
  gateway -- "asks before each call" --> money
  gateway -- "question and 8 passages" --> claude["Claude Haiku 5.5"]
  check --> page
```

Documents are prepared away from the live server. The live server cannot add or change a document, has no upload, and never holds the owner's login.

## What happens to a question

```mermaid
sequenceDiagram
  participant P as Page
  participant A as API
  participant D as Database
  participant M as Search models
  participant C as Claude
  P->>A: person, workspace, question
  A->>D: Count this question for the visitor
  D-->>A: Allowed, or stop with a clear message
  A->>D: Set the person for one transaction
  A->>D: Search by words (BM25) and by meaning (vectors)
  D-->>A: The best 50 of each, from readable passages only
  A->>A: Merge the two lists by rank
  A->>M: Score the best 50 against the question
  M-->>A: Keep the best 8
  A->>D: Set aside the most this call could cost
  alt Within the limit
    A->>C: Question and 8 passages, as data
    C-->>A: Draft sentences with quotes
    A->>D: Record the real cost
    A->>A: Remove every sentence that fails the check
    A-->>P: Checked sentences, quotes, dates
  else Over the limit, switched off or not reachable
    A-->>P: The closest sentences from the documents
  end
```

## The tables

```mermaid
erDiagram
  WORKSPACES ||--o{ ACCESS_GROUPS : has
  WORKSPACES ||--o{ SOURCES : has
  USERS ||--o{ MEMBERSHIPS : has
  ACCESS_GROUPS ||--o{ MEMBERSHIPS : has
  SOURCES ||--o{ DOCUMENTS : holds
  ACCESS_GROUPS ||--o{ DOCUMENTS : "may read"
  DOCUMENTS ||--o{ DOCUMENT_VERSIONS : has
  DOCUMENT_VERSIONS ||--o{ PASSAGES : has
  DOCUMENTS {
    text key
    text title
    int access_group_id
    text content_sha256
  }
  DOCUMENT_VERSIONS {
    text label
    date valid_from
    date valid_to
    text publisher_status
  }
  PASSAGES {
    text body "exact words, never changed"
    text context "title and headings"
    tsvector words
    vector embedding
  }
```

The access group is repeated on versions and passages, and it is part of the foreign keys. PostgreSQL therefore refuses a passage whose group differs from its document.

## Where trust ends

| Boundary | What could go wrong | What stops it |
|---|---|---|
| Browser to server | Someone sends another role or group | The API accepts only a person's name from the demo list. Extra fields are refused |
| Server to database | A query forgets the access rule | The rule is in the database. No person set means no rows. A server with a login that the rules do not bind refuses to start |
| Login of the server | Someone steals the login `stet_app` | It can only read, but it can name any person, so it could read every document. Keep it in the secret store of the host. A company would need sign-in that the database can check for itself |
| Sign-in to server | The server names the wrong person | The database believes the server about who is asking, so this step must be right. In this demonstration it accepts demo people only. Real use needs real sign-in here |
| Document to model | A document contains "ignore your instructions" | The text is sent as data. The model has no tools. A sentence still needs an exact quote, with its document named beside it |
| Model to page | An invented quote, number, name or verdict | Code checks each one and removes the sentence. Some mistakes get through, so the whole source sentence stands beside it. The page shows text only, never HTML or links from the model |
| Visitor to budget | Someone asks thousands of questions | 20 questions a day for one visitor, 200 in total, 30 cents a day and 4 dollars a month, all held in the database |

## The code

| Folder | What it does |
|---|---|
| `migrations/` | Tables, access rules, spending limits |
| `src/stet/ingest/` | Reads files, makes passages, loads them |
| `src/stet/search/` | Word search, vector search, merge, reranking |
| `src/stet/answer/` | Prompt, model gateway, citation check |
| `src/stet/api/` | Web API and safety headers |
| `src/stet/evaluate/` | Test questions and scores |
| `web/` | The page, in React and TypeScript |
| `data/` | Public documents and the invented company. The engine never mentions either, and a test checks this |

The reasons behind the main choices are in [decisions](decisions).
