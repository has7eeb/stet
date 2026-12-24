# How Stet works

Stet answers a question from the documents that one person is allowed to read. It shows the exact words behind each sentence and says when a source is old.

## The parts

```mermaid
flowchart LR
  subgraph prepare["On a developer's machine"]
    files["Files, pages, emails, chat, wiki, tables"] --> readers["Readers"]
    readers --> passages["Passages of about 160 words"]
    passages --> embed["Embedding model"]
    graph["Graph builder: facts, links and disagreements, by rules"]
  end
  subgraph db["PostgreSQL: one database"]
    rules["Access rules"]
    store[("Documents, versions, passages, vectors, facts, links, disagreements")]
    money["Spending limits"]
  end
  subgraph live["Live server"]
    api["API"] --> search["Search"]
    search --> rerank["Reranking model"]
    rerank --> gateway["Model gateway"]
    gateway --> check["Rules check each sentence"]
    check --> local["Local model checks it again"]
    look["Investigator: six tools that only read"]
    look -- "asks for one step" --> gateway
  end
  embed -- "owner's login" --> store
  store -- "all documents of a group" --> graph
  graph -- "owner's login" --> store
  page["Page in the browser"] --> api
  search -- "read-only login" --> rules --> store
  gateway -- "asks before each call" --> money
  gateway -- "question and 8 passages" --> claude["Claude Haiku 5.5"]
  look -- "read-only login, as the same person" --> rules
  local --> page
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
  A->>D: Search by meaning (vectors), and by words (BM25) for a number or a quotation
  D-->>A: The best 40 of each search, from readable passages only
  A->>A: Merge the two lists by rank
  A->>M: Score the best 40 against the question
  M-->>A: Keep the best 8
  A->>D: Set aside the most this call could cost
  alt Within the limit
    A->>C: Question and 8 passages, as data
    C-->>A: Draft sentences with quotes
    A->>D: Record the real cost
    A->>A: Remove every sentence that a rule refuses
    A->>M: Does the source prove the sentence, and is no condition missing?
    M-->>A: Keep it, or remove it with a reason
    opt The question is not covered, and investigations are switched on
      loop At most eight steps, each with its own money set aside
        A->>C: What to look at next?
        C-->>A: One of six steps in a fixed format
        A->>D: Run it as this person
      end
      A->>C: Write the answer again, from what was kept
      A->>A: The same checks once more
    end
    A->>D: Read everything again, so nothing is shown that has moved
    A-->>P: Checked sentences, quotes, dates, disagreements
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
  PASSAGES ||--o{ FACTS : states
  PASSAGES ||--o{ LINKS : proves
  DOCUMENTS ||--o{ LINKS : "is named in"
  PASSAGES ||--o{ FINDINGS : "one side of"
  QUESTIONS ||--o{ CALLS : "paid for with"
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

Facts, links and findings are made by the graph builder and explained in [knowledge-graph.md](knowledge-graph.md). A link or a finding is about two documents, so it carries two access groups, and a person needs both. Questions and calls hold no text of a question. They only count.

The access group is repeated on versions and passages, and it is part of the foreign keys. PostgreSQL therefore refuses a passage whose group differs from its document.

## Where trust ends

| Boundary | What could go wrong | What stops it |
|---|---|---|
| Browser to server | Someone sends another role or group | The API accepts only a person's name from the demo list. Extra fields are refused |
| Server to database | A query forgets the access rule | The rule is in the database. No person set means no rows. A server with a login that the rules do not bind refuses to start |
| Login of the server | Someone steals the login `stet_app` | It can only read, but it can name any person, so it could read every document. Keep it in the secret store of the host. A company would need sign-in that the database can check for itself |
| Sign-in to server | The server names the wrong person | The database believes the server about who is asking, so this step must be right. In this demonstration it accepts demo people only. Real use needs real sign-in here |
| Document to model | A document contains "ignore your instructions" | The text is sent as data. The writing model has no tools. The investigator has six that only read, and it runs each one as the person who asked. A sentence still needs an exact quote, with its document named beside it |
| Two documents at once | A link or a warning gives away that a hidden document exists | The row needs the access groups of both. What a person sees is worked out only from documents that they may read |
| Model to page | An invented quote, number, name or verdict | Rules in code and then a local model check each sentence, and remove it when one says no. When the second check cannot run, nothing that the model wrote is shown. Some mistakes get through ([what they miss](answer-checks.md)), so the whole source sentence stands beside it. The page shows text only, never HTML or links from the model |
| Visitor to budget | Someone asks thousands of questions | 20 questions a day for one visitor, 200 in total, 30 cents a day and 4 dollars a month, all held in the database |

## The code

| Folder | What it does |
|---|---|
| `migrations/` | Tables, access rules, spending limits |
| `src/stet/ingest/` | Reads files, makes passages, loads them |
| `src/stet/search/` | Word search, vector search, merge, reranking |
| `src/stet/graph/` | Facts, links and disagreements, by rules |
| `src/stet/models/` | The three small models that run on the server |
| `src/stet/answer/` | Prompt, model gateway, dates, both checks |
| `src/stet/agent/` | The investigator and its tools |
| `src/stet/api/` | Web API and safety headers |
| `src/stet/evaluate/` | Test questions and scores |
| `web/` | The page, in React and TypeScript |
| `data/` | Public documents and the invented company. The engine never mentions either, and a test checks this |

The reasons behind the main choices are in [decisions](decisions).
