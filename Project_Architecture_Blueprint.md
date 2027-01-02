# NEXUS: Project Architecture Blueprint

| | |
|---|---|
| **Written** | 26 December 2026, for version 0.10.0 (step 10 of the [plan](IMPLEMENTATION_PLAN.md)). Replaces the first edition of 25 December, which described NEXUS with Supabase |
| **Covers** | `backend/`, `src/`, `scripts/`, `data/`, `docs/` |
| **Method** | Reading the source, measuring its imports, and the automated checks |

**How to read this.** For developers: how NEXUS is built, why it is built that way, and how to add to it without breaking its rules. Reasoning that is not written in the code is marked *(inferred)*. What is weak or unfinished is in [section 18](#18-known-weaknesses-and-risks). For using NEXUS see the [user guide](docs/USER_GUIDE.md), for running it [Setup](docs/SETUP.md), and for the rules of the analysis [The analysis](docs/ANALYSIS.md).

## Contents

1. [Architecture detection](#1-architecture-detection)
2. [Architectural overview](#2-architectural-overview)
3. [Architecture diagrams](#3-architecture-diagrams)
4. [Core components](#4-core-components)
5. [Layers and dependencies](#5-layers-and-dependencies)
6. [Data architecture](#6-data-architecture)
7. [Cross-cutting concerns](#7-cross-cutting-concerns)
8. [Service communication](#8-service-communication)
9. [Technology-specific patterns](#9-technology-specific-patterns)
10. [Implementation patterns](#10-implementation-patterns)
11. [Testing architecture](#11-testing-architecture)
12. [Deployment architecture](#12-deployment-architecture)
13. [Extension and evolution](#13-extension-and-evolution)
14. [Pattern examples from the code](#14-pattern-examples-from-the-code)
15. [Architectural decision records](#15-architectural-decision-records)
16. [Architecture governance](#16-architecture-governance)
17. [Blueprint for new development](#17-blueprint-for-new-development)
18. [Known weaknesses and risks](#18-known-weaknesses-and-risks)
19. [Keeping this document current](#19-keeping-this-document-current)

---

## 1. Architecture detection

### Technology stack

| Area | Technology | Where |
|---|---|---|
| Web app | React 18, React Router 6, Vite 5, Tailwind 3, Axios, plain JavaScript | `package.json` |
| Pictures | React Flow with d3-force (graph), Leaflet (map) | `src/components/graph/NetworkGraph.jsx`, `src/components/map/InvestigationMap.jsx` |
| Server | Python 3.10 or newer, FastAPI, Pydantic 2 | `backend/requirements.txt` |
| Database | SQLAlchemy 2.0 over SQLite (default) or PostgreSQL | `backend/app/core/database.py` |
| Schema changes | Alembic, applied inside the program at every start | `backend/alembic/env.py` |
| Sign-in | Built in: bcrypt and sessions in the database | `backend/app/security/sessions.py` |
| Graph analysis | NetworkX, in memory. There is no graph database | `backend/app/services/graph_intelligence/graph_builder.py` |
| Files | A local folder, or an S3-compatible store | `backend/app/core/storage.py` |
| Reading files | pypdf, openpyxl, PyMuPDF, Tesseract | `backend/app/services/document_processor.py` |
| PDF reports | PyMuPDF | `backend/app/services/case_report/layout.py` |
| AI models | None by default. Optional: Gemini (wording), OpenAI-compatible (reading) | `backend/app/services/copilot/providers/gemini.py` |

.NET, Java and Angular were not detected.

### Size

| | |
|---|---|
| Server | about 25,000 lines in 127 files |
| Web app | about 12,000 lines in 117 files |
| Server tests | about 9,000 lines, more than 700 tests |
| Database tables | 27 ([list](docs/DATABASE.md)) |
| Addresses | 108, all under `/api/v1` ([list](docs/API.md)) |

### Pattern

NEXUS is a **modular monolith with a layered backend and a separate single-page web app**. Within it:

- requests pass router, service, model; repositories hold shared read queries;
- everything outside that can vary sits behind a small interface (file store, extraction, Copilot wording);
- the analysis consists of functions over records in memory, apart from the database;
- files are read in the background through a queue that is a database table.

---

## 2. Architectural overview

NEXUS turns evidence files into a reviewed network of people, numbers and places, and applies explainable rules to it. A team works on one case at the same time.

### The central idea: found is not accepted

What the program finds and what belongs to the case live in **different tables**. Reading a file writes only `entity_candidate`, `relationship_candidate` and `entity_match_suggestion`. Only the decision of a person creates rows in `entity`, `relationship`, `evidence`, `timeline_event` and `evidence_claim`. The analysis loads only these. Unreviewed data therefore cannot reach a result, and no filter has to be remembered for that.

### Guiding principles

| Principle | How the code applies it |
|---|---|
| Accepted data only | `load_stage4_data` and `build_case_graph` read the accepted tables and nothing else |
| A source for everything | A candidate has its page, line or rows and the words around it; accepted rows keep them |
| Rules before models | Every fact, number and score comes from fixed rules. A model may reword, never add |
| Say what is unknown | Rows that could not be read are counted, missing coordinates stay empty, old results are labelled |
| Need to know | A case one may not see answers like a case that does not exist |
| Nothing is lost | Rejected items and earlier results are kept. Reports never change |
| The server decides | Roles and rights are read from the database for every request |
| It runs without anything else | One folder of data, no service to sign up for |

### Boundaries

| Boundary | How it is kept | |
|---|---|---|
| Browser to server | A session cookie, looked up for every request | Strong |
| Case to case | `services.case_access`, called by every route of a case. A test lists all routes and tries each as an outsider | Strong |
| Found to accepted | Separate tables | Strong |
| Result to other cases | Stored results use only what the whole team may see (`comparable_case_ids`) | Strong |
| Router to service to model | Convention | [Section 5](#5-layers-and-dependencies) |

---

## 3. Architecture diagrams

They follow the C4 levels (context, container, component) and are written in Mermaid, which GitHub and most editors draw.

### 3.1 System context

```mermaid
flowchart LR
    inv["Investigators<br/>one team per case"]
    ana["Analysts<br/>read only"]
    sup["Supervisors and<br/>administrators"]
    nexus["NEXUS"]
    osm["Map server<br/>OpenStreetMap or your own"]
    llm["AI model<br/>off by default"]

    inv --> nexus
    ana --> nexus
    sup --> nexus
    nexus -.->|"pictures of the streets, loaded by the browser"| osm
    nexus -.->|"only if switched on"| llm
```

There is no connection to CCTNS, ICJS or any other police system.

### 3.2 Containers

```mermaid
flowchart TB
    spa["Web app<br/>React, in the browser"]

    subgraph server["NEXUS server: one Python process"]
        web["Delivers the web app<br/>from dist/"]
        api["Platform API<br/>/api/v1"]
        worker["File reader<br/>background thread"]
    end

    standalone["File reader as a<br/>process of its own, optional"]
    tess["Tesseract<br/>program for scans"]
    db[("Database<br/>SQLite or PostgreSQL")]
    files[("Files and reports<br/>folder or S3")]

    spa -->|"loads"| web
    spa -->|"JSON, session cookie"| api
    api --> db
    api --> files
    worker --> db
    worker --> files
    worker --> tess
    standalone -.-> db
    standalone -.-> files
```

While developing, Vite delivers the web app on port 5173 and passes `/api` on to port 8001. On a live site the server does both, at one address.

### 3.3 Components of the server

```mermaid
flowchart TB
    subgraph api["api/v1: one router per area"]
        r1["cases, team, users, auth"]
        r2["documents"]
        r3["case_workflow"]
        r4["graph and investigation intelligence"]
        r5["copilot, search, reports, alerts"]
    end

    subgraph guard["Guards"]
        rbac["security.rbac<br/>who is it, which role"]
        access["services.case_access<br/>may they see this case"]
    end

    subgraph read["Reading files"]
        pw["processing_worker"]
        dp["document_processor<br/>tables, OCR"]
        ex["entity_extraction<br/>table_extraction"]
        er["entity_resolution"]
        ds["document_service<br/>review decisions"]
    end

    subgraph think["Analysis: accepted data only"]
        ca["case_analysis"]
        gi["graph_intelligence"]
        ii["investigation_intelligence"]
    end

    subgraph show["Results"]
        cr["case_report"]
        co["copilot"]
        al["alerts, search_service"]
    end

    models[("models")]

    api --> rbac
    api --> access
    r2 --> ds
    r2 --> pw
    r3 --> ca
    r4 --> gi
    r4 --> ii
    r5 --> cr
    r5 --> co
    r5 --> al
    pw --> ds
    ds --> dp
    ds --> ex
    ds --> er
    ca --> ii
    ii --> gi
    cr --> ii
    co --> ii
    read --> models
    think --> models
    show --> models
```

### 3.4 From a file to a result

```mermaid
sequenceDiagram
    actor U as Investigator
    participant API as documents router
    participant S as document_service
    participant W as File reader
    participant DB as Database
    participant A as Analysis

    U->>API: Upload a file
    API->>S: Check, fingerprint, store
    S->>DB: Document, and one job in the queue
    API-->>U: 201, at once
    W->>DB: Take the job
    W->>S: Read, find, compare with accepted items
    S->>DB: Candidates, all in one transaction
    U->>API: Accept, reject or defer
    API->>DB: Accepted item, evidence, event, audit entry
    U->>API: Run the analysis
    API->>A: One at a time per case
    A->>DB: Read accepted rows only
    A->>DB: Findings, marked with the version of the data
    API-->>U: Findings with rule and evidence
```

### 3.5 States of a case

The state **describes** a case; it holds nobody back. After every step it is worked out again from what is in the case (`case_processing.settle`). Only `CLOSED` is final.

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> UPLOADING: files arrive
    UPLOADING --> PROCESSING: files are read
    PROCESSING --> REVIEW_REQUIRED: something was found
    REVIEW_REQUIRED --> READY_FOR_ANALYSIS: all decided
    READY_FOR_ANALYSIS --> ANALYZING
    REVIEW_REQUIRED --> ANALYZING: at any time
    ANALYZING --> ANALYSIS_COMPLETE
    ANALYSIS_COMPLETE --> STALE: new data
    STALE --> ANALYZING
    ANALYSIS_COMPLETE --> CLOSED
    CLOSED --> [*]
```

The arrows show the usual way. Every state may move to every other one, except out of `CLOSED`.

---

## 4. Core components

### 4.1 The addresses (`api/v1/`)

- **Purpose.** Everything the web app can do, over HTTP. One router per area, joined in `backend/app/api/v1/__init__.py`.
- **Shape of a route.** Role by `require_roles`, case by `require_case_access`, one call to a service, an answer from `backend/app/schemas/v1.py`.
- **Extending.** Add a router module and register it. Every address of a case is found by the outsider test by itself.

### 4.2 Reading files (`services/`)

| Module | Task |
|---|---|
| `backend/app/services/processing_worker.py` | The queue: takes jobs, retries, recovers after a crash |
| `backend/app/services/document_processor.py` | From PDF, text, list or scan to one plain form |
| `backend/app/services/tables.py` | Cells out of untidy CSV and Excel files |
| `backend/app/services/table_columns.py` | What each column means |
| `backend/app/services/table_extraction.py` | Items and grouped links from rows |
| `backend/app/services/entity_extraction.py` | Items and links from text |
| `backend/app/services/person_names.py` | Which words are the name of a person or place |
| `backend/app/services/identifiers.py` | One form for every phone, vehicle and account number |
| `backend/app/services/entity_resolution.py` | Is it the same as an accepted item? Suggestions only |
| `backend/app/services/language/detect.py`, `backend/app/services/language/transliterate.py` | Hindi, Marathi, Urdu |
| `backend/app/services/document_service.py` | Upload, review decisions, and what accepting creates |

**Guarantees.** The same content is stored once per case. A file has one job. All that was found in a file is saved in one transaction or not at all. A decision is made once; a second person who clicks at the same moment is told so.

**Extending.** A new file type needs a reader in `document_processor`, an entry in the lists of `core/storage.py`, and a check of its first bytes there.

### 4.3 The network (`services/graph_intelligence`)

- **Purpose.** Shortest ways, bridges, groups, connectivity, links to other cases.
- **Structure.** `graph_builder` makes the graph of a case, and a merged one of the cases the reader may see. One module per method; `finding_service` stores the results.
- **Limits.** Constants at the top of `backend/app/services/graph_intelligence/graph_builder.py`.

### 4.4 The rules (`services/investigation_intelligence`)

- **Purpose.** Patterns, contradictions, timeline, places, gaps, hypotheses, impact.
- **Structure.** `backend/app/services/investigation_intelligence/data.py` loads the accepted rows once into `Stage4Data`. Each engine gets this object and returns plain results. `finding_service` runs them in order and stores. `backend/app/services/investigation_intelligence/pattern_engine.py` also reads the grouped rows of lists.
- **Rules.** All limits are named constants, and [The analysis](docs/ANALYSIS.md) explains each. A test compares the two.

### 4.5 The work on a case

`backend/app/services/case_analysis.py` is the one service behind "run the analysis", the status, the graph and the review list. `backend/app/services/case_processing.py` reads all waiting files of a case and works out its state. `backend/app/services/case_team.py` and `backend/app/services/case_access.py` hold the team and the rights. `backend/app/services/case_snapshot.py` saves and compares states of a case.

### 4.6 Reports (`services/case_report`)

`facts.py` gathers what a report needs, `chapters.py` writes it in plain words, `picture.py` draws the network, `layout.py` puts it on pages. The result is stored with number, author, time and SHA-256, and never made again.

### 4.7 Copilot (`services/copilot`)

A question goes through a parser with fixed patterns (`backend/app/services/copilot/intents.py`), then to a provider. The deterministic one always computes data, sources and confidence. Gemini, if switched on, may reword its text, and is thrown away when it brings in names, records or judgements of its own.

### 4.8 Search and alerts

`backend/app/services/search_service.py` finds numbers and names in any spelling, only in cases one may see. `backend/app/services/alerts.py` stores nothing: an alert is a line of the audit log in plain words, for people who are on that case.

### 4.9 The first engine (`graph/`, `pipeline/`, `intelligence/`, `integrations/`)

NEXUS began as an analysis of an invented collection of files. That code still exists and has two uses: `backend/app/seed.py` makes one demonstration case with it, and `backend/app/pipeline/ocr.py` reads scans for everybody. `integrations/` has adapters for CCTNS and ICJS that only know sample files. **Nothing in it touches a real case.** Do not build on it.

### 4.10 The web app (`src/`)

`pages/` has one file per screen, `components/` the parts, `services/v1/` all calls to the server, `context/` sign-in, theme and messages, `hooks/` loading and refreshing. Components call the services, never Axios.

---

## 5. Layers and dependencies

```text
api/v1  ->  services  ->  models  ->  core
   |           |
   |           +->  repositories  ->  models     shared read queries
   +->  security                                 who is it, which role
   +->  schemas/                                 the form of requests and answers

workers/  ->  services                           the file reader as its own process
```

### What the imports show

| Check | Result |
|---|---|
| Services or models that import the API | None |
| Models that import services | None |
| Routers that use models directly | Two: `cases` and `health` |
| Database access in routers | Three places, in the same two |
| Imports inside functions that hide a cycle | `document_service`, `case_processing` and `processing_worker` call each other; `core.database` loads the models |

### Reading of the result

- **Services own the data access.** The repositories are read queries that several services share, not a layer that everything passes. That is fine at this size; new queries belong next to the code that needs them.
- **Three modules behave as one.** Reading files, the queue and the state of a case depend on each other. Change them together.
- **`finding_service._stage4_findings` and `_stage4_hypotheses`** are used by other modules in spite of the underscore.

### Dependency injection

`Depends` supplies session, user and role to routes. Services receive the session as a parameter. The file store, the extractor and the settings come from cached functions (`get_storage`, `get_extraction_provider`, `get_settings`) that tests can reset.

---

## 6. Data architecture

### 6.1 Core relationships

```mermaid
erDiagram
    USER ||--o{ USER_SESSION : signs_in
    USER ||--o{ CASE_MEMBER : is_on
    CASE ||--o{ CASE_MEMBER : has_team
    CASE ||--o{ DOCUMENT : contains
    DOCUMENT ||--o| DOCUMENT_EXTRACTION : was_read_as
    DOCUMENT ||--o| DOCUMENT_PROCESSING_JOB : waits_as
    DOCUMENT ||--o{ ENTITY_CANDIDATE : proposes
    DOCUMENT ||--o{ RELATIONSHIP_CANDIDATE : proposes
    ENTITY_CANDIDATE ||--o{ ENTITY_MATCH_SUGGESTION : may_be
    ENTITY_CANDIDATE }o--o| ENTITY : accepted_as
    CASE ||--o{ ENTITY : knows
    ENTITY ||--o{ RELATIONSHIP : is_linked
    CASE ||--o{ EVIDENCE : rests_on
    DOCUMENT |o--o{ EVIDENCE : supports
    EVIDENCE ||--o{ EVIDENCE_CLAIM : states
    CASE ||--o{ TIMELINE_EVENT : records
    CASE ||--o{ LOCATION : places
    CASE ||--o{ GRAPH_FINDING : results_in
    CASE ||--o{ INVESTIGATION_HYPOTHESIS : weighs
    CASE ||--o{ CASE_ANALYSIS_RUN : was_analysed
    CASE ||--o{ CASE_REPORT : printed_as
    CASE ||--o{ CASE_SNAPSHOT : saved_as
```

### 6.2 Table groups

| Group | Tables |
|---|---|
| People | `user`, `user_session`, `case_member`, `audit_log` |
| A case and its files | `case`, `document`, `document_extraction`, `document_processing_job`, `case_processing_job`, `case_snapshot`, `case_report` |
| Found, waiting for a decision | `entity_candidate`, `relationship_candidate`, `entity_match_suggestion` |
| Accepted | `entity`, `relationship`, `evidence`, `evidence_claim`, `timeline_event`, `location` |
| Results | `case_analysis_run`, `graph_finding`, `investigation_hypothesis` |
| Demonstration cases only | `hypothesis`, `contradiction`, `investigation_gap`, `simulation` |

Everything hangs on `case`. Deleting a file deletes what still waits from it; accepted rows stay, without the link to the file.

### 6.3 Access to the data

- One session per request or job, with `autoflush=False` and `expire_on_commit=False`. A long session can hold old copies; code that depends on the present state reads it again.
- Times are stored in UTC through `UtcDateTime`, so SQLite and PostgreSQL behave alike. Times **from files** are kept as they are written there.
- Numbers of rows are never given out twice (`sqlite_autoincrement`), because they appear in the record of who did what.
- SQLite runs with foreign keys, write-ahead log and 30 seconds of patience for other writers.

### 6.4 Versions instead of a cache

`compute_stage4_version` makes a hash of all accepted data of a case, together with `RULES`, the version of the analysis itself. Every finding carries it. If the hash is another one today, the finding is out of date. A second run over the same data returns the stored results. **Raise `RULES` when the analysis would find or say something else.**

### 6.5 Checks

| Level | How |
|---|---|
| Request | Pydantic, `backend/app/schemas/v1.py` |
| Upload | Extension, size, emptiness, first bytes, unpacked size of Excel files |
| Content | Rows that could not be used are counted and shown |
| Decision | A change is made only if the item still waits (`UPDATE ... WHERE status = 'PENDING'`) |
| Database | Foreign keys, unique constraints |

---

## 7. Cross-cutting concerns

### 7.1 Who is it?

1. `POST /auth/login` compares the password with its bcrypt hash and creates a session: a random token. The browser gets it in a cookie that scripts cannot read; the database keeps only its SHA-256.
2. `get_current_user` looks the session up for every request and reads the role from the database.
3. Signing out, a new password or a switched-off account delete the session, which works at once everywhere.
4. A temporary password opens nothing but the page for choosing a new one.

### 7.2 What may they do?

Two questions for every address of a case: the **role** (`require_roles`, a ladder from analyst to administrator) and the **case** (`require_case_access`: on the team, or supervising, or a demonstration case). A no to the second is a **404**. Managing the team asks a third: `require_manager`.

### 7.3 Errors

- `ApiError` has a stable code, a sentence for people and a status. Every answer that is an error has the same form.
- Unexpected errors are logged in full and answered in general words.
- Without a database the addresses answer 503, and the program keeps running.
- A file that cannot be read is `FAILED` with the reason, and can be tried again. It never holds the other files up.
- The web app tells "no connection", "not signed in" and "refused" apart (`V1Error` in `src/services/v1/client.js`).

### 7.4 The record of who did what

`record_audit` writes to `audit_log`; decisions in the review save their entry in the same transaction as the decision (`audit_row`). It is a normal table: it can be changed by whoever has the database. See [Safeguards](docs/SAFEGUARDS.md#what-is-not-there).

### 7.5 Two people at once

- One analysis at a time per case (`one_at_a_time` in `backend/app/core/case_lock.py`), with PostgreSQL also across servers.
- Requests that are too long, and changes asked for by other websites, are refused before anything else sees them (`backend/app/core/guard.py`).
- PyMuPDF is used by one thread at a time (`backend/app/core/pdf_lock.py`); two would crash the program.
- Screens ask for news every 10 to 30 seconds while they are visible (`src/hooks/useAutoRefresh.js`).

### 7.6 Logging, settings, protection of the web app

- Logs as text or JSON with a request number that is also in the answer (`X-Request-ID`). Passwords, tokens and contents are never logged.
- `Settings` in `backend/app/core/config.py` reads the environment and `backend/.env`. `backend/.env.example` lists every setting; a test compares them.
- Every answer carries a Content-Security-Policy, `nosniff`, no framing and no referrer; case data is `no-store`. HTTPS-only is added on a live site.

---

## 8. Service communication

| From, to | How | |
|---|---|---|
| Web app to server | JSON over HTTP, files as multipart | Answers at once |
| Server to file reader | Rows in `document_processing_job` | Looks four times a second |
| Reading all files of a case | A background task of the server, recorded in `case_processing_job` | |
| News to the web app | It asks again | No WebSockets |
| Browser to the map server | Pictures of the streets | Optional |
| Server to AI models | HTTPS with a time limit | Off by default |

The addresses carry their version in the path. New fields may be added; codes and existing fields keep their meaning.

---

## 9. Technology-specific patterns

### React

| Concern | Pattern |
|---|---|
| Pages | One tree in `src/App.jsx`. `OnePer` starts a page afresh when the address names another case |
| Loading | `useCnaResource`: loading, error, data, reload; a slow old answer never replaces a new one |
| The open case | `CaseLayout` loads it and shares it with its tabs |
| Shared state | Three contexts: sign-in, theme, messages. No state library |
| Rights on the screen | `EditOnly` and `useCanEdit` hide what the server would refuse |
| Style | Tailwind over CSS variables in `src/styles/tokens.css`, light and dark |
| Graph | Positions by d3-force, the same for the same data (`src/components/graph/layout.js`) |

### Python

| Concern | Pattern |
|---|---|
| Modules | By layer, then by task. The docstring says what a module guarantees |
| Style | Functions for services, dataclasses for results, classes for interchangeable parts |
| Concurrency | Ordinary functions on FastAPI's threads, one thread for reading files |
| Optional parts | Imported when needed, with a clear message when missing |
| Packages | Lowest versions in `backend/requirements.txt`, the tested ones in `backend/constraints.txt` for the container |

---

## 10. Implementation patterns

### Interchangeable parts

| Interface | Versions | Chosen by |
|---|---|---|
| `ObjectStorage` | Folder, S3 | `STORAGE_BACKEND` |
| `ExtractionProvider` | Rules, AI model | `LLM_PROVIDER` |
| `CopilotProvider` | Rules, Gemini | `GEMINI_API_KEY` |

Each is small and has a version that needs nothing else.

### Services

- Functions take `(db, case, current, ...)` and return rows or dictionaries.
- What a person did wrong is an `ApiError` with a sentence that helps them.
- What must happen together is saved together. What must not run twice for a case is wrapped in `one_at_a_time`.

### Queries

- Numbers for lists are counted by the database (`counts` in `backend/app/repositories/case_repository.py`).
- Jobs are taken with `with_for_update(skip_locked=True)`: safe for several readers on PostgreSQL. SQLite has no row locks, so use one reader there.

### Words

Results are read by investigators and may end up in court. `backend/app/services/investigation_intelligence/wording.py` keeps internal numbers out of them ("a call on 3 Jul 2026 at 10:37", not "event 51"). Titles never accuse.

---

## 11. Testing architecture

`scripts/check.py` runs everything in two or three minutes, on temporary data.

| Level | Where | What |
|---|---|---|
| Rules | `backend/tests/test_patterns.py`, `backend/tests/test_investigation_intelligence.py`, `backend/tests/test_graph_intelligence.py` | Invented records in memory, with a counterexample for each rule |
| Reading files | `backend/tests/test_evidence_tables.py`, `backend/tests/test_extraction.py`, `backend/tests/test_multilingual.py` | Real layouts of telecom and bank files, four languages |
| Addresses | `backend/tests/test_v1_api.py`, `backend/tests/test_case_team.py`, `backend/tests/test_auth.py` | Every address as an outsider, every role |
| A whole case | `backend/tests/test_case_flow.py`, `backend/tests/test_stage7_e2e.py` | From the file to the result |
| Two at once | `backend/tests/test_two_investigators.py` | The same click at the same moment |
| Same results | `backend/tests/test_same_results.py` | The order of the files does not matter |
| Documents | `backend/tests/test_documents_are_true.py` | Links, settings, limits and lists match the program |
| Pages | `scripts/frontend-sanity.mjs` | Every page and panel is drawn once |
| Live | `scripts/live_check.py` | Several people on a fresh installation with the settings of a live site |

Each run has its own temporary folder (`backend/tests/conftest.py`), so tests cannot touch real data. S3 is imitated by `moto`; no test calls an AI model.

**Not covered:** PostgreSQL (possible with `NEXUS_TEST_DATABASE_URL`, planned for step 11), clicks in a real browser, and how often the patterns are right in real cases.

---

## 12. Deployment architecture

| | Web app | Server | File reader |
|---|---|---|---|
| On your PC (`scripts/start.py`) | Vite, 5173 | Uvicorn, 127.0.0.1:8001 | Thread of the server |
| Live, one server | `npm run build`, delivered by the server | The same | Thread, or a process of its own |
| Live, several servers | The same | Several, `WORKER_ENABLED=false` | `python -m app.workers.document_worker` |

**At every start:** bring the database up to date, add missing demonstration cases, start the file reader.

**To plan for going live**

- The `Dockerfile` builds the web app and puts it with the server and Tesseract into one container. Its data is in `/data`, a volume; on Railway, `backend/run.py` refuses to start without one. See [Hosting](docs/HOSTING.md).
- Elsewhere `backend/run.py` listens only on its own computer; a web server in front of it does HTTPS.
- The first administrator of a hosted site comes from the settings (`FIRST_ADMIN_EMAIL`), once, with a password that only opens the page for choosing another.
- `DEMO_CASES=false` leaves the demonstration cases out.
- Several servers that start together would all try to change the database. Start one first.
- There is no automatic check before a change goes live, and no monitoring yet.

---

## 13. Extension and evolution

### Where new code belongs

| New | Where | Also |
|---|---|---|
| Address | `api/v1/<area>.py` | `schemas/v1.py`, `src/services/v1/`, `python scripts/write_reference.py` |
| Rule of the analysis | `services/investigation_intelligence/` | `RULES`, [The analysis](docs/ANALYSIS.md), a test with a counterexample |
| Table or column | `models/models.py` and a new file in `backend/alembic/versions/` | `scripts/write_reference.py` |
| Kind of list | `table_columns.py` | An example file in `docs/demo/samples/` |
| Setting | `core/config.py` | `backend/.env.example`, [Setup](docs/SETUP.md) |
| Tab of a case | `src/pages/cases/` | `src/App.jsx`, `v1CaseTabs` in `src/lib/navigation.js`, `scripts/frontend-sanity.mjs` |
| Chapter of the report | `services/case_report/chapters.py` | `backend/tests/test_reports.py` |

### Changing what exists

- **Addresses:** add fields, keep codes.
- **Database:** only add, in steps that can run twice. SQLite cannot change a column by itself; `op.batch_alter_table` copies the table (see `backend/alembic/versions/0007_evidence_tables.py`).
- **Rules:** raise `RULES`, or old results are shown as current.

### Connecting other systems

Read, never write. Translate their words at the edge, and let everything arrive as candidates that somebody reviews, like a file. The adapters in `integrations/` show the form.

---

## 14. Pattern examples from the code

Shortened.

### A route: role, case, service (`backend/app/api/v1/reports.py`)

```python
@router.post("", response_model=CaseReportOut, status_code=201, summary="Make a PDF report of the case as it is now")
def create_report(case_id: int, db: Session = Depends(get_db_checked),
                  current: CurrentUser = Depends(require_roles("INVESTIGATOR", "SUPERVISOR"))):
    return case_report.create(db, require_case_access(db, case_id, current), current)
```

### An interchangeable part (`backend/app/core/storage.py`)

```python
class ObjectStorage(ABC):
    """A key -> bytes store. Keys are app-defined (no user input)."""

    @abstractmethod
    def save(self, key: str, data: bytes, content_type: str | None = None) -> int: ...

    @abstractmethod
    def open(self, key: str) -> io.BytesIO: ...
```

### A queue without another program (`backend/app/services/processing_worker.py`)

```python
jobs = db.execute(
    select(DocumentProcessingJob)
    .where(DocumentProcessingJob.status == QUEUED)
    .order_by(DocumentProcessingJob.id)
    .limit(self.batch_size)
    .with_for_update(skip_locked=True)
).scalars().all()
```

### One at a time per case (`backend/app/core/case_lock.py`)

```python
with _LOCKS[case_id % len(_LOCKS)], _across_servers(case_id):
    db.commit()      # from here on, see what the one before us saved
    db.expire_all()
    return work(db, case, *args, **kwargs)
```

### Old answers never win (`src/hooks/useCnaResource.js`)

```js
const id = ++requestId.current;
return loader().then((result) => {
  if (!mounted.current || id !== requestId.current) return null;
  setData(result);
  setLoading(false);
  return result;
});
```

---

## 15. Architectural decision records

### ADR-1: A person confirms everything

- **Context.** A wrong link or a mistaken identity can harm somebody.
- **Decision.** Found items have tables of their own; accepting is the only way into the case.
- **Consequences.** Every result can be traced to a decision. Review takes time; grouping rows and "Accept all" keep it bearable.

### ADR-2: Fixed rules, AI models optional

- **Context.** Invented facts are unacceptable here, and it must work without the internet.
- **Decision.** Rules produce every fact, number and score. A model may word, and may propose candidates, if somebody switches it on.
- **Consequences.** The same data gives the same result, and it can be explained in court. Unusual sentences are missed.

### ADR-3: Graphs in memory, no graph database

- **Context.** The graph of a case is small, and setting NEXUS up must stay easy.
- **Decision.** The relational database is the only truth; NetworkX builds graphs when needed.
- **Consequences.** Nothing to keep in step. Very large cases will need limits or stored graphs one day.

### ADR-4: The database is the queue

- **Context.** Reading files must survive a restart.
- **Decision.** A table of jobs with row locks, instead of Redis or RabbitMQ.
- **Consequences.** No other program to run. Several readers need PostgreSQL.

### ADR-5: Versions by content, not by time

- **Context.** People have to know whether a result still fits the case.
- **Decision.** A hash over accepted data and the version of the rules marks every finding.
- **Consequences.** Nothing is analysed twice, and nothing old looks new.

### ADR-6: Sign-in of its own, instead of Supabase

- **Context.** NEXUS depended on an outside service for sign-in, database and files, and did not run without it. Everybody who registered there could read all cases.
- **Decision.** Passwords with bcrypt and sessions in the database; the first administrator is created on the server; others are approved.
- **Alternatives.** Another provider, or tokens that carry the role *(inferred)*. Sessions in the database can be ended at once, tokens cannot.
- **Consequences.** No outside service, and full responsibility for it. A second factor is still missing.

### ADR-7: SQLite first, PostgreSQL possible

- **Context.** It has to run on one PC today and for many teams later.
- **Decision.** One code for both; SQLite with the settings that make it behave like a server.
- **Consequences.** One folder is the whole backup. What only PostgreSQL does has to be tested before going live.

### ADR-8: A case that one may not see does not exist

- **Context.** Even the fact that somebody is investigated is confidential.
- **Decision.** 404 instead of 403, and results never mention other cases to a team that cannot see them.
- **Consequences.** People who should be on a team see "not available" and have to ask.

### ADR-9: Reports are kept, not made again

- **Context.** Two people must be able to talk about the same report months later.
- **Decision.** The finished PDF is stored with its fingerprint.
- **Consequences.** A new state needs a new report. Files grow slowly.

### ADR-10: One web app, one address

- **Context.** Before, there were three areas with three sources of data, one of them invented in the browser.
- **Decision.** Only the workspace of the real cases stayed; the server delivers it itself.
- **Consequences.** What is on the screen is in the database. One cookie, no exceptions for other websites.

---

## 16. Architecture governance

**What exists:** module docstrings that state guarantees; tests for the rules that matter most (outsiders, two at once, same results, true documents); one command that checks everything; the plan, which records what each step changed.

**What is missing:** an automatic check for every change (CI), a linter and a type checker, exact package versions for Python, and a review by a second person.

**Would pay off first:** the check on PostgreSQL for every change; Ruff and ESLint; a test for the layer rules of [section 5](#5-layers-and-dependencies).

---

## 17. Blueprint for new development

### Steps for a feature of a case

1. Form of the request and answer in `schemas/v1.py`.
2. If data changes: the model and a migration.
3. The logic as a service function. Rules get no database session.
4. A thin route, as below.
5. A function in `src/services/v1/`, and the page with `useCnaResource`: loading, error, empty, no rights.
6. Tests: the rule with a counterexample, the address, the role, two people at once if it writes.
7. `python scripts/write_reference.py`, the guides, and `python scripts/check.py`.

### Route

```python
@router.post("/cases/{case_id}/things", response_model=ThingOut, status_code=201, summary="Add a thing")
def create_thing(case_id: int, body: ThingIn, db: Session = Depends(get_db_checked),
                 current: CurrentUser = Depends(require_roles("INVESTIGATOR"))):
    case = require_case_access(db, case_id, current)      # never skip this
    return thing_service.create(db, case, current, body)  # writes and records in one transaction
```

For an address with the number of a file, `require_document_access` does the same.

### Rule

```python
MOST_THINGS, FEWEST_LINKS = 10, 3        # named limits, also in docs/ANALYSIS.md

def find_things(d: Stage4Data) -> list[Thing]:
    """What it finds, and what it cannot know. No session, nothing written."""
```

### Page

```jsx
export function CaseThingsPage() {
  const { caseId } = useParams();
  const { data, error, loading, reload } = useCnaResource(() => thingService.list(caseId), [caseId]);
  useAutoRefresh(reload, 15);

  if (loading && !data) return <PageLoader label="Loading…" />;
  if (error && !data) return <ErrorState description={error.message} onRetry={reload} />;
  return <ThingTable rows={data} />;
}
```

### Common mistakes

| Mistake | Instead |
|---|---|
| Checking the role but not the case | `require_case_access`, always |
| `require_roles("ANALYST")` for something that writes | `INVESTIGATOR`; analysts only read |
| Reading candidates in a rule | `Stage4Data` |
| Mentioning another case in a stored result | `comparable_case_ids` without a user |
| Comparing only the first few records "to be fast" | Sort, and compare neighbours |
| Trusting a row in a long session | Read it again |
| Changing a rule without `RULES` | Old results look current |
| An internal number or a judgement in a sentence | `wording.py` |
| PyMuPDF without its lock | `with PYMUPDF:` |

---

## 18. Known weaknesses and risks

The first edition listed 16 problems. The serious ones (outsiders could open and delete files, results named other people's cases, every new account could read everything, the analysis refused to run) are fixed, each with a test. These remain:

| # | Weight | What | Plan |
|---|---|---|---|
| 1 | High | Not tested on PostgreSQL, nor under the load of many teams | Step 11 |
| 2 | High | No outside security test, no second factor, no encryption of stored data | [Safeguards](docs/SAFEGUARDS.md) |
| 3 | High | The record of who did what can be changed by whoever has the database, and does not show who only looked | Safeguards |
| 4 | Medium | A hosted site on SQLite is one server with one volume: fine for showing it, not for many teams | PostgreSQL |
| 5 | Medium | How often patterns are right in real cases is unknown | A trial with closed cases |
| 6 | Medium | Failed sign-ins are counted in the memory of one server; several servers count apart | When there are several |
| 7 | Medium | Links to other cases load all visible cases each time | Limit or store when it gets slow |
| 8 | Medium | Contradictions use the first record of a day at a place, not every row of a list | Later |
| 9 | Low | Reading all files of a case is a task inside the server. After a restart it has to be started again | Move it to the queue |
| 10 | Low | The first engine is kept for one demonstration case | Replace the case, remove about 4,000 lines |
| 11 | Low | No button to close a case or to delete one | When teams ask for it |

---

## 19. Keeping this document current

Change it together with the code when you add or remove a router, a service package, a table or an outside service; change roles, rights or states; or solve something in section 18.

`backend/tests/test_documents_are_true.py` fails when a file named here is gone, or when a table or a folder of the server is missing here. It cannot tell whether a sentence is still true. The skill `/architecture-blueprint-generator` writes the whole document anew.
