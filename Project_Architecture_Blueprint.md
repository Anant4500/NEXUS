# NEXUS: Project Architecture Blueprint

| | |
|---|---|
| **Generated** | 25 December 2026 |
| **Based on** | Commit `011548d` plus the uncommitted working-tree changes (auth, storage, security baseline) |
| **Scope** | `backend/`, `src/`, `scripts/`, `data/`, `docs/` |
| **Method** | Source reading, import-graph analysis, and live requests against an isolated copy of the backend on SQLite |

**How to read this.** The document describes what the code does, not what older docs say it does. Where they disagree, the code wins and the difference is noted. Reasoning that is not written down in the repository is marked *(inferred)*. Problems found along the way are collected in [section 18](#18-verified-issues-and-risks), which is the section to read first if you plan to deploy.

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
18. [Verified issues and risks](#18-verified-issues-and-risks)
19. [Keeping this document current](#19-keeping-this-document-current)

---

## 1. Architecture detection

### Technology stack

| Area | Technology | Where it is declared |
|---|---|---|
| Frontend | React 18, React Router 6, Vite 5, Tailwind 3, Axios | `package.json` |
| Visualisation | React Flow, d3-force, dagre, Recharts, Leaflet | `package.json` |
| Identity | Supabase Auth (`@supabase/supabase-js` in the browser, PyJWT on the server) | `src/lib/supabase.js`, `backend/app/security/supabase_auth.py` |
| Backend | Python, FastAPI, Pydantic 2, SQLAlchemy 2.0 | `backend/requirements.txt` |
| Database | PostgreSQL (Supabase is the intended host); SQLite is a development and test fallback | `backend/app/core/database.py` |
| Migrations | Alembic, applied in-process at startup | `backend/alembic/versions/` |
| Graph analysis | NetworkX, in-process; there is no graph database | `backend/app/services/graph_intelligence/`, `backend/app/graph/` |
| File storage | Local filesystem or any S3-compatible store through boto3 | `backend/app/core/storage.py` |
| Documents and OCR | pypdf, PyMuPDF, Tesseract | `document_processor.py`, `pipeline/ocr.py` |
| Optional LLMs | Gemini (copilot prose); OpenAI-compatible endpoint (extraction, summaries) | `services/copilot/providers/`, `services/entity_extraction.py`, `summarise.py` |

.NET, Java and Angular were not detected.

### Size

| Measure | Count |
|---|---|
| Backend application code | about 23,200 non-blank lines |
| Frontend code | about 27,100 non-blank lines |
| Backend tests | about 6,700 non-blank lines, 18 test files |
| Database tables | 24 |
| API operations | 95 under `/api/v1`, 34 under the older `/api` |

### Pattern

NEXUS is a **modular monolith with a layered backend and a separate single-page frontend**. Within that:

- The platform API follows router, service, repository, model layering.
- Ports and adapters appear wherever an external dependency can vary (storage, extraction, copilot, integrations, graph export).
- Analysis engines are mostly pure functions over in-memory records.
- Document processing is asynchronous through a database-backed job queue.
- An older analysis pipeline, with its own data source, permission model and audit log, runs in the same process.

---

## 2. Architectural overview

NEXUS turns investigation documents into a reviewed, evidence-linked case graph, then runs explainable analysis over it. All shipped data is synthetic.

### The central idea: candidates are not facts

Machine output and confirmed case data live in **different tables**. The extractor writes `entity_candidate`, `relationship_candidate` and `entity_match_suggestion`. Only a human accept action creates `entity`, `relationship`, `evidence`, `timeline_event` and `evidence_claim` rows. The analysis engines load only the confirmed tables, so unreviewed output cannot reach a finding by construction rather than by filtering.

### Guiding principles

| Principle | How the code applies it |
|---|---|
| Confirmed data only | `load_stage4_data` and `build_case_graph` read confirmed tables only |
| Provenance on everything | Candidates carry page, line or row plus a snippet; edges carry source document and evidence ids |
| Determinism first | Engines are rule-based with documented thresholds; LLMs are optional and validated |
| Honest state | No invented progress percentages; missing coordinates stay NULL; stale analysis is labelled |
| Keep history | Rejected candidates and superseded findings are retained |
| Degrade visibly | A missing database, OCR engine or LLM produces an explicit status |
| Server-side authority | Roles come from the database, never from the token or client |

### Three product surfaces

This is the most important thing for a new developer to understand. The interface contains three areas with **three different data sources**.

| Surface | UI routes | Backend | Data source |
|---|---|---|---|
| **Live case workspace** | `/cases/**`, `/copilot`, `/dashboard` | `/api/v1` | PostgreSQL |
| **Corpus analysis** (Operation Meridian) | `/investigations/:id/analysis/**` | `/api` (browser calls `/cna-api`) | Files in `data/raw/`, held in process memory |
| **Investigations area** | `/investigations/**` except `analysis` | None by default | In-browser mock data (`src/mock/`) plus in-browser extraction |

The live case workspace is the strategic core. The other two came earlier and share its shell, login and visual components, but not its data.

### Boundaries and how well they hold

| Boundary | Enforcement |
|---|---|
| Browser to backend | Supabase JWT verified on each protected request |
| Browser to database | Migration `0004` enables row-level security and revokes `anon` and `authenticated` table privileges |
| Case to case | `require_case_access` in each route. **Convention only, with gaps** ([issues 1 and 2](#18-verified-issues-and-risks)) |
| Candidate to confirmed | Separate tables. Strong |
| Router to service to repository | Convention only |

---

## 3. Architecture diagrams

The diagrams follow the C4 levels (context, container, component) and are written as Mermaid flowcharts so they render on GitHub and in most editors.

### 3.1 System context

```mermaid
flowchart LR
    inv["Investigator"]
    ana["Analyst"]
    sup["Supervisor or Admin"]
    nexus["NEXUS<br/>Investigation intelligence platform"]
    auth["Supabase Auth<br/>Identity and sessions"]
    pg[("PostgreSQL<br/>Supabase or other host")]
    obj[("Object storage<br/>Local disk or S3-compatible")]
    llm["Optional LLM services<br/>Gemini, OpenAI-compatible"]
    osm["OpenStreetMap<br/>Map tiles"]
    ext["CCTNS and ICJS<br/>Fixture data today"]

    inv --> nexus
    ana --> nexus
    sup --> nexus
    nexus --> auth
    nexus --> pg
    nexus --> obj
    nexus -.->|"only if configured"| llm
    nexus --> osm
    nexus -.->|"read-only adapters"| ext
```

### 3.2 Containers

```mermaid
flowchart TB
    subgraph browser["Browser"]
        spa["React SPA"]
        mock["In-browser mock store<br/>and extractor"]
        sb["supabase-js client"]
    end

    subgraph proc["FastAPI process"]
        v1["Platform API<br/>/api/v1"]
        old["Corpus analysis API<br/>/api"]
        worker["Document worker thread"]
        state["In-memory corpus graph"]
    end

    standalone["Standalone worker<br/>optional separate process"]
    supa["Supabase Auth"]
    pg[("PostgreSQL")]
    store[("Object storage")]
    raw[("data/raw files")]
    log[("audit_log.jsonl")]

    spa --> mock
    spa --> sb
    sb --> supa
    spa -->|"JSON and JWT"| v1
    spa -->|"JSON and JWT via /cna-api"| old
    v1 --> pg
    v1 --> store
    worker --> pg
    worker --> store
    standalone -.-> pg
    standalone -.-> store
    old --> state
    old --> log
    old -->|"user lookup"| pg
    raw --> state
    v1 -->|"fetch JWKS keys"| supa
```

### 3.3 Platform API components

```mermaid
flowchart TB
    subgraph api["API layer: app/api/v1"]
        rc["cases, resources, search"]
        rd["documents"]
        rw["case_workflow"]
        ri["graph and investigation<br/>intelligence"]
        rp["copilot"]
    end

    subgraph sec["Security"]
        rbac["rbac and supabase_auth"]
        access["case_access"]
    end

    subgraph svc["Service layer: app/services"]
        ds["document_service"]
        pw["processing_worker"]
        cp["case_processing"]
        sm["case_state_machine"]
        ca["case_analysis"]
        ee["entity_extraction"]
        er["entity_resolution"]
        gi["graph_intelligence"]
        ii["investigation_intelligence"]
        co["copilot"]
    end

    subgraph data["Data layer"]
        repo["repositories"]
        models["models"]
        storage["core.storage"]
    end

    api --> rbac
    api --> access
    rc --> repo
    rd --> ds
    rd --> pw
    rw --> cp
    rw --> ca
    ri --> gi
    ri --> ii
    rp --> co
    pw --> ds
    cp --> ds
    cp --> pw
    cp --> sm
    ds --> ee
    ds --> er
    ds --> storage
    ca --> sm
    ca --> ii
    ii --> gi
    co --> ii
    co --> gi
    repo --> models
    svc --> models
```

### 3.4 Data flow: document to finding

```mermaid
sequenceDiagram
    actor U as Investigator
    participant API as documents router
    participant S as document_service
    participant Q as document_processing_job
    participant W as Worker
    participant DB as PostgreSQL
    participant A as Analysis engines

    U->>API: Upload file
    API->>S: Validate, hash, store file
    S->>DB: Document row, status UPLOADED
    API->>Q: Enqueue one job per document
    API-->>U: 201 with job status
    W->>Q: Claim with FOR UPDATE SKIP LOCKED
    W->>S: process_document
    S->>S: Read or OCR, detect language, extract, match
    S->>DB: Candidates and suggestions in one commit
    loop Until terminal
        U->>API: Poll status
    end
    U->>API: Accept or reject each candidate
    API->>DB: Confirmed entity, evidence, claims
    U->>A: Run analysis
    A->>DB: Load confirmed rows only
    A->>DB: Findings stamped with a data version
    A-->>U: Findings with evidence chain
```

### 3.5 Case lifecycle

These are the transitions the table in `case_state_machine.py` permits. Every state can also move to `CLOSED`, which is terminal.

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> UPLOADING
    UPLOADING --> PROCESSING
    UPLOADING --> DRAFT
    PROCESSING --> REVIEW_REQUIRED
    PROCESSING --> READY_FOR_ANALYSIS
    PROCESSING --> DRAFT
    REVIEW_REQUIRED --> READY_FOR_ANALYSIS
    REVIEW_REQUIRED --> PROCESSING
    READY_FOR_ANALYSIS --> ANALYZING
    READY_FOR_ANALYSIS --> PROCESSING
    READY_FOR_ANALYSIS --> STALE
    ANALYZING --> ANALYSIS_COMPLETE
    ANALYZING --> READY_FOR_ANALYSIS
    ANALYSIS_COMPLETE --> STALE
    STALE --> PROCESSING
    STALE --> ANALYZING
```

Some services request transitions that this table forbids ([issue 6](#18-verified-issues-and-risks)).

---

## 4. Core components

### 4.1 Platform API (`backend/app/api/v1`)

- **Purpose:** HTTP surface for cases, documents, review, analysis, search and copilot.
- **Structure:** One router per area, combined in `create_api_router()`. `resources.py` generates ten uniform list endpoints from a table of schema and repository-function pairs.
- **Interaction:** Dependencies supply the session (`get_db_checked`), identity (`get_current_user`) and role floor (`require_roles`). Case access is then checked by a function call inside the handler.
- **Evolution:** Add a router module and register it. Order matters where paths overlap, and API routes must stay ahead of the SPA catch-all.

### 4.2 Document lifecycle (`document_service`, `processing_worker`, `document_processor`)

- **Purpose:** Upload, extraction, review, and promotion of candidates to confirmed data.
- **Structure:** `document_processor` normalises PDF, text, CSV and images into a `DocumentContent`. `document_service` owns persistence and review decisions. `processing_worker` owns the queue.
- **Key guarantees:**
  - Duplicate content in a case is rejected by SHA-256.
  - A unique `document_id` on the job table prevents duplicate jobs.
  - Extraction results are committed atomically.
  - The reconciliation pass recovers jobs left behind by a crashed worker.
- **Evolution:** New file types need a reader, an allowed extension and MIME entry, and a content check in `validate_upload`.

### 4.3 Extraction and resolution (`entity_extraction`, `entity_resolution`, `language`)

- **Purpose:** Find entities, relationships and claims in English, Hindi, Marathi and Urdu text, then suggest matches to existing entities.
- **Structure:** `ExtractionProvider` has a rule-based implementation (default) and an LLM implementation. Resolution returns up to three ranked suggestions, combining name similarity with shared phones, vehicles, accounts, emails and locations.
- **Boundary:** Providers return data only. They hold no database session. Nothing merges automatically.

### 4.4 Graph intelligence (`services/graph_intelligence`)

- **Purpose:** Paths, bridge entities, clusters, connectivity and cross-case links.
- **Structure:** `graph_builder` makes a case graph and a merged graph across all cases. Each algorithm has its own module, and `finding_service` persists results.
- **Limits:** Bounded by constants such as `MAX_PATH_DEPTH = 4` and `MAX_PATHS = 5`.

### 4.5 Investigation intelligence (`services/investigation_intelligence`)

- **Purpose:** Contradictions, competing hypotheses, gaps, evidence impact, timeline and geospatial analysis.
- **Structure:** `data.py` loads confirmed rows into a `Stage4Data` object. Each engine takes that object and returns result dataclasses. `finding_service` orchestrates and stores.
- **Scoring:** Weighted formulas with visible components. For example, a hypothesis score is `0.30 evidence + 0.20 relationships + 0.20 consistency + 0.15 provenance + 0.15 connectivity`.

### 4.6 Case workflow (`case_analysis`, `case_processing`, `case_state_machine`)

- **Purpose:** One set of calls for the workspace: process, review, analyse, recalculate, close.
- **Structure:** An application-service layer over the engines. It adds run records (`case_analysis_run`), status reporting and lifecycle transitions without duplicating algorithms.

### 4.7 Copilot (`services/copilot`)

- **Purpose:** Case-scoped questions answered from confirmed records, with citations.
- **Structure:** Deterministic intent parser, `CaseContext`, then a provider. The deterministic provider always computes the data, citations and confidence. Gemini may only reword the prose.
- **Guardrails:** Gemini output is rejected for unknown evidence ids, unknown capitalised names or non-neutral language, and the deterministic answer is served instead.

### 4.8 Corpus analysis pipeline (`main.py`, `graph/`, `pipeline/`, `intelligence/`)

- **Purpose:** The original analysis engine over a synthetic multi-source corpus: FIRs, call records, transactions, surveillance and social media.
- **Structure:** `load()` builds the graph, analytics, findings and contradictions once and keeps them in a module-level `State` object.
- **Interaction:** Its own `/api` routes, two-role permission map and hash-chained audit file. It shares Supabase identity and the `user` table with the platform.
- **Reuse:** The platform imports only `pipeline.ocr` from it. The seeder also reads its output to create case `CASE-2026-021`.

### 4.9 Frontend (`src/`)

- **Purpose:** Workspace UI for all three surfaces.
- **Structure:** `pages/` (routes), `components/` (grouped by feature plus `ui/` primitives), `services/` (data access), `context/` (auth, theme, toast), `lib/` (helpers and vocabularies), `mock/` (fixtures).
- **Interaction:** Components call service modules, not Axios. There are three clients: `services/v1/client.js`, `services/cnaService.js` and `services/api.js`.

---

## 5. Layers and dependencies

### Intended direction

```text
api/v1  ->  services  ->  repositories  ->  models  ->  core
   |           |
   +-> security (identity, roles)      core: config, database, storage, errors, logging
```

### What the import graph shows

| Check | Result |
|---|---|
| Module-level import cycles | None |
| Cycles including function-level imports | Two: `core.database` with `models`, and `case_processing`, `document_service`, `processing_worker` |
| Routers importing models directly | `cases`, `health`, `search`, `users` |
| Services importing repositories | Only `case_service` and `case_analysis` |
| Services importing models directly | 18 edges |
| Models importing services or API | None |

### Reading of the result

- **The repository layer is partial.** Repositories cover case and document reads. Most services run their own SQLAlchemy queries. In practice, services own data access and repositories hold shared read queries.
- **Lazy imports hide a cycle.** Document processing, job queueing and case settlement call each other through imports inside functions. It works, but the three modules behave as one unit.
- **Service boundaries leak underscored names.** Examples include `document_service._get_candidate` in the router and `finding_service._stage4_findings` in `case_analysis`. These are effectively public and should be renamed or wrapped.
- **`main.py` does several jobs.** At 908 lines it wires the application, defines all 34 older routes, runs seeding and serves the SPA.

### Dependency injection

FastAPI `Depends` injects the session, identity and role checks. Services receive the session as a parameter. Providers and storage come from cached factory functions (`get_storage`, `get_extraction_provider`, `get_settings`), with reset hooks for tests. There is no container.

---

## 6. Data architecture

### 6.1 Core relationships

```mermaid
erDiagram
    USER ||--o{ CASE : creates
    CASE ||--o{ DOCUMENT : contains
    DOCUMENT ||--o| DOCUMENT_EXTRACTION : yields
    DOCUMENT ||--o| DOCUMENT_PROCESSING_JOB : queued_as
    DOCUMENT ||--o{ ENTITY_CANDIDATE : proposes
    DOCUMENT ||--o{ RELATIONSHIP_CANDIDATE : proposes
    ENTITY_CANDIDATE ||--o{ ENTITY_MATCH_SUGGESTION : may_match
    ENTITY ||--o{ ENTITY_MATCH_SUGGESTION : suggested_as
    ENTITY_CANDIDATE }o--o| ENTITY : accepted_as
    CASE ||--o{ ENTITY : confirms
    ENTITY ||--o{ RELATIONSHIP : connects
    CASE ||--o{ EVIDENCE : holds
    DOCUMENT |o--o{ EVIDENCE : supports
    EVIDENCE ||--o{ EVIDENCE_CLAIM : states
    ENTITY |o--o{ EVIDENCE_CLAIM : subject_of
    CASE ||--o{ TIMELINE_EVENT : records
    CASE ||--o{ LOCATION : places
    CASE ||--o{ GRAPH_FINDING : produces
    CASE ||--o{ INVESTIGATION_HYPOTHESIS : weighs
    CASE ||--o{ CASE_ANALYSIS_RUN : logs
    CASE ||--o{ CASE_SNAPSHOT : versions
```

### 6.2 Table groups

| Group | Tables |
|---|---|
| Identity and audit | `user`, `audit_log` |
| Case and documents | `case`, `document`, `document_extraction` |
| Unconfirmed | `entity_candidate`, `relationship_candidate`, `entity_match_suggestion` |
| Confirmed | `entity`, `relationship`, `evidence`, `evidence_claim`, `timeline_event`, `location` |
| Analysis output | `graph_finding`, `investigation_hypothesis`, `case_analysis_run`, `case_snapshot` |
| Jobs | `document_processing_job`, `case_processing_job` |
| Earlier analytical records | `hypothesis`, `contradiction`, `investigation_gap`, `simulation` |

`case` is the aggregate root. Children cascade on delete, except that evidence survives document deletion with `document_id` set to NULL.

The last group overlaps with newer tables: `hypothesis` with `investigation_hypothesis`, and `contradiction` with `graph_finding` rows of type `CONTRADICTION`. Both generations are still served.

### 6.3 Data access

- SQLAlchemy 2.0 typed models, with string statuses and JSON columns for flexible metadata.
- Sessions are per request or per job, with `autoflush=False` and `expire_on_commit=False`. Long-lived sessions can therefore hold stale objects, and the code re-reads columns explicitly where that matters.
- Commits happen inside services and inside `record_audit`, so one operation may span several transactions.

### 6.4 Versioning instead of caching

Analysis freshness uses a content hash. `compute_stage4_version` hashes confirmed entities, relationships, evidence, events, locations and claims. Findings store the hash they were computed from, so a changed hash marks them stale. Re-running on unchanged data returns existing results.

Other caches are small and per process: settings, extraction provider, storage client, JWKS keys, and the corpus graph.

### 6.5 Validation

| Level | Mechanism |
|---|---|
| Request | Pydantic schemas in `schemas/v1.py` |
| Upload | Extension, size, emptiness, magic bytes, CSV header and declared MIME |
| LLM output | Pydantic validation plus an allowed list of relationship types |
| Workflow | State machine and per-action guards |
| Database | Foreign keys and unique constraints; statuses have no check constraints |

---

## 7. Cross-cutting concerns

### 7.1 Authentication

1. The browser signs in with Supabase Auth and holds the session.
2. Axios interceptors attach the access token as a bearer token.
3. `verify_supabase_token` checks signature, issuer, audience, expiry and subject. It supports RS256, ES256 and EdDSA through JWKS, and HS256 with a shared secret.
4. The Supabase user id maps to a `user` row. If none matches, the row is found **by email** and relinked, or a new `ANALYST` is created.
5. The role is read from that row.

If Supabase is not configured, verification fails closed.

### 7.2 Authorization

| Role | Documented intent | Case visibility |
|---|---|---|
| ANALYST | Read everything, no writes | All cases |
| INVESTIGATOR | Create and work cases | Own cases plus shared demo cases |
| SUPERVISOR | Investigator rights plus user directory and closing cases | All cases |
| ADMIN | Everything | All cases |

Checks happen in two steps: a role floor through `require_roles`, then case access through `require_case_access`. Denied cases return **404**, so their existence is not revealed.

The older `/api` surface maps ADMIN to `admin` and every other role to `investigator`, so its permissions differ from this table.

The implementation departs from the documented model in several places. See [issues 1 to 5](#18-verified-issues-and-risks).

### 7.3 Error handling and resilience

- `ApiError` carries a stable code, safe message and status. Every handler returns `{"error": {"code", "message", "details"}}`.
- Unhandled exceptions are logged with a traceback and returned as a generic 500.
- An unavailable database yields 503 on `/api/v1`. The corpus graph still loads, but its routes also need the database to identify the caller.
- LLM failures fall back to deterministic output in the copilot and summariser. A failed LLM extraction marks the document `FAILED`.
- The frontend distinguishes offline, unauthenticated and rejected requests through `V1Error`, and retries a 401 once.
- There are no circuit breakers, and LLM and storage calls have no application-level retry.

### 7.4 Audit

| | Platform | Corpus pipeline |
|---|---|---|
| Store | `audit_log` table | `audit_log.jsonl` file |
| Tamper evidence | None | SHA-256 hash chain, verifiable by endpoint |
| Encryption | None | Optional AES-256-GCM |
| On failure | Logged as a warning; the request continues | The request fails |

The stronger design protects the static corpus, while activity in the live case workspace uses the weaker one.

### 7.5 Logging and monitoring

- Text or JSON logs, with request and job ids carried in context variables.
- `X-Request-ID` is accepted or generated, and echoed in the response.
- `/api/v1/health` reports dependency status and `/api/v1/readyz` gates traffic. Both are unauthenticated.
- There are no metrics, traces or error-reporting integration.

### 7.6 Configuration

- `Settings` (pydantic-settings) reads environment variables and `backend/.env`.
- Some older modules read `os.environ` directly: `CNAS_*`, `NEXUS_*`, `CCTNS_*`, `ICJS_*`. They do not appear in `Settings` or `backend/.env.example`.
- The frontend uses `VITE_*` variables, which are compiled into the bundle and must never contain secrets.
- There is no feature-flag system. Capabilities switch on when their settings are present.

### 7.7 HTTP hardening

Middleware adds a Content-Security-Policy, `nosniff`, frame denial and a no-referrer policy, plus HSTS in production. CORS is open in development and closed in production unless origins are listed. There is no rate limiting.

---

## 8. Service communication

| Path | Protocol | Style |
|---|---|---|
| Browser to platform API | JSON over HTTP, multipart for uploads | Synchronous |
| Browser to Supabase Auth | HTTPS through supabase-js | Synchronous |
| API to worker | Rows in `document_processing_job` | Asynchronous, polled every 0.25 s |
| Case-level processing | FastAPI background task | Asynchronous, in the API process |
| Browser progress updates | HTTP polling every 2.5 to 4 s | No WebSockets or server-sent events |
| Backend to LLMs | HTTPS with timeouts | Synchronous within the request or job |

- **Versioning:** The platform API is versioned by path. The older API is unversioned. Response changes have been additive, for example opt-in pagination that sends totals in `X-Total-Count`.
- **Discovery:** None is needed. Addresses come from configuration.
- **Resilience:** The queue tolerates worker crashes. Case-level jobs do not: they run in the API process with a 120-second bound and have no recovery if it restarts.

---

## 9. Technology-specific patterns

### 9.1 React

| Concern | Pattern |
|---|---|
| Routing | One route tree in `App.jsx`, with nested layouts and guard components |
| Global state | Three contexts: auth, theme, toast. No Redux or query library |
| Server state | `useCnaResource`, which handles loading, errors, reload and stale responses |
| Shared case data | `CaseLayout` loads the case once and shares it through context |
| Composition | Feature components over `components/ui` primitives |
| Derived data | `useMemo` for filtering, graph layout and columns |
| Styling | Tailwind plus CSS variables in `styles/tokens.css` for themes |
| Bundling | Manual vendor chunks. Pages are imported eagerly, so there is no route-level code splitting; pdf.js is loaded on demand |

`useCnaResource` has no cross-page cache, so navigating between tabs refetches. The code is plain JavaScript with no TypeScript or linter, so API contract mismatches appear only at runtime.

### 9.2 Python

| Concern | Pattern |
|---|---|
| Modules | Packages by layer, then by capability |
| Style | Functions for services, dataclasses for engine records, classes for adapters and stateful engines |
| Concurrency | Mostly synchronous handlers on FastAPI's thread pool, with a thread or process for the worker |
| Typing | Type hints throughout; no type checker configured |
| Dependencies | `requirements.txt` with minimum versions only and no lock file |
| Optional features | Imported lazily, with capability reporting |

---

## 10. Implementation patterns

### Interfaces

| Port | Implementations | Selected by |
|---|---|---|
| `ObjectStorage` | Local, S3 | `STORAGE_BACKEND` |
| `ExtractionProvider` | Rule-based, LLM | `LLM_PROVIDER` |
| `CopilotProvider` | Deterministic, Gemini | `GEMINI_API_KEY` |
| `Summariser` | Template, LLM | `CNAS_LLM_ENDPOINT` and `CNAS_LLM_KEY` |
| `SourceAdapter` | CCTNS, ICJS | Registry in `integrations/__init__.py` |
| `GraphStore` | Cypher export, JSON export | Caller |
| `Extractor` (corpus) | Rule and gazetteer, spaCy | `default_extractor()` |

Each port is small and has a working offline default.

### Services

- Functions take `(db, case, current, ...)` and return ORM rows or dictionaries.
- Business failures raise `ApiError`.
- Side concerns such as audit and state settlement are caught, so they cannot undo the main action. The cost is that failures there are visible only in logs.

### Repositories

- `case_repository` eagerly loads ten collections with `selectinload`, and list views count them in Python. This is simple, but it loads every child row of every case to render the case list.
- The queue claim uses `with_for_update(skip_locked=True)`, which is safe for several workers on PostgreSQL. SQLite ignores row locks, so run a single worker there.
- Per-case run versions use `max + 1` without a lock or unique constraint. Snapshot sequences have a unique constraint.

### API handlers

The standard shape is: dependencies, case access, service call, audit, schema. Use `ApiError` for failures and `apply_pagination` for lists.

### Domain model

Models are data containers with little behaviour. Rules live in services, the state machine and engines. There are no domain events; services call each other directly.

---

## 11. Testing architecture

### Layers

| Level | Location | Approach |
|---|---|---|
| Engine unit tests | `test_graph_intelligence`, `test_investigation_intelligence`, `test_extraction` | Synthetic in-memory records |
| API integration | Most `test_*_api` files | FastAPI `TestClient` with a real database |
| End-to-end workflow | `test_stage6_e2e`, `test_stage7_e2e` | Full case flow through HTTP |
| Live smoke | `scripts/stage*-live-smoke.py`, `backend/scripts/verify_*.py` | Against a running stack |
| Frontend render | `scripts/frontend-sanity.mjs` | Server-side render of pages |
| Frontend auth | `scripts/frontend-auth-flow.mjs` | Against live services |

**Test doubles:** Tokens are minted locally with a test secret, S3 is simulated with `moto`, and LLM calls are patched. **Test data:** seeded demo cases, generated fixtures, and one fixed identity per role plus a second investigator for isolation tests.

### Results observed for this report

The suite was run in isolated copies on SQLite with Python 3.14, split into parallel groups. It is documented as targeting PostgreSQL, which was not available, so this is **not** a definitive pass or fail.

| Outcome | Files |
|---|---|
| Passed fully | `test_v1_api` (26), and `test_models`, `test_extraction`, `test_multilingual` together (66) |
| Mostly passed | The five-file group of graph, investigation, claims and copilot tests: 204 passed, 3 failed, 1 skipped |
| Broken on any database | 13 tests in `test_contradiction_api` use `investigator` without requesting the fixture and raise `NameError`; `test_legacy_endpoints_still_work` calls protected routes without a token |
| Failed because of SQLite | Failed-document tests crash subtracting timezone-aware and naive datetimes in `_fail_fresh` |
| Did not finish | `test_production_foundation` stalls at `test_retry_reuses_the_same_job_row`, after the same datetime error |
| Failed, cause not established | Some tests in `test_stage6_e2e`, `test_stage7_e2e`, `test_phase2_intelligence`, `test_phase2_resolution` and `test_copilot_multilingual`, plus one graph metrics test. Several gave different results alone and in a group, so they depend on test order or existing rows |

### Gaps

- Isolation is tested at case level, but not for document routes addressed by id or for persisted cross-case findings. Both have real defects.
- `conftest.py` loads `backend/.env`. **If `DATABASE_URL` there points at a hosted database, running the tests writes to it.**
- There are no component or browser interaction tests, and no coverage measurement.

---

## 12. Deployment architecture

### Topology

| Mode | Frontend | API | Worker |
|---|---|---|---|
| Development (`./start.sh`) | Vite on 5173, proxying to the API | Uvicorn on 127.0.0.1:8001 | Thread in the API process |
| Single node (`./start.sh prod`) | Built to `dist/`, served by FastAPI | Same | Same |
| Scaled (supported by the worker) | Any static host or FastAPI | One or more, `WORKER_ENABLED=false` | `python -m app.workers.document_worker` |

There is no Dockerfile, CI pipeline, process manager or infrastructure code. The README states that not requiring Docker is deliberate.

### Startup sequence

1. Apply Alembic migrations in-process. If that fails, fall back to `create_all` with a warning.
2. Seed demo data if the database is empty, then ensure the demo cases exist.
3. Build the corpus graph from `data/raw/`.
4. Start the worker thread if enabled.

### Consequences to plan for

- **Demo seeding also runs in production.** No setting disables it.
- **Several API nodes migrate concurrently** if started together. Run migrations as a separate release step.
- **The corpus graph is per process.** `/api/reload` and intake refresh only the node that served the request.
- **`run.py` binds to 127.0.0.1**, so a reverse proxy or a changed host is required for outside access.
- **`start.sh` uses `venv/bin`**, so it does not suit a native Windows virtual environment. The README's PowerShell steps do.
- **Production serving has two blocking problems**, described in [issues 7 and 8](#18-verified-issues-and-risks).

### Cloud integration

Supabase supplies Auth, PostgreSQL and optionally Storage through its S3 endpoint. The backend uses standard protocols for the database and storage, so those can move to another provider. Authentication is specific to Supabase claims and URLs.

---

## 13. Extension and evolution

### Where new code belongs

| Adding | Location | Also update |
|---|---|---|
| Endpoint | `api/v1/<area>.py` | `schemas/v1.py`, `src/services/v1/`, tests |
| Business rule | `services/` | Unit tests |
| Analysis engine | `services/investigation_intelligence/<name>_engine.py` | `finding_service`, constants, docs |
| Table or column | `models/models.py` and a new Alembic revision | RLS list for new tables |
| Storage, extractor or copilot provider | New class behind the existing port | Factory, settings, `.env.example` |
| External source | `integrations/<name>.py` | `ADAPTERS` registry, fixture |
| Case tab | `pages/cases/` | `App.jsx`, `v1CaseTabs` |

Put new work in the live case workspace. Avoid adding features to the mock investigations area or the older `/api`.

### Changing existing behaviour safely

- **API:** Prefer additive fields. Keep `error.code` values stable, because clients can branch on them.
- **Schema:** Use additive, idempotent migrations. Row-level security must be enabled explicitly on new tables; `0004` covers only a fixed list.
- **Engines:** Change the method string and version when a rule or weight changes. The data hash does not include engine version, so **unchanged data will keep returning old results** after a rule change.
- **Lifecycle:** Change the transition table and every caller together.

### Integrating external systems

`SourceAdapter` acts as an anti-corruption layer. `FIELD_MAP` translates external field names, `fetch()` refuses to run without an authorisation reference, and access is read-only. CCTNS and ICJS run from fixtures until a URL and key are set.

### Suggested evolution path

1. Fix access control ([issues 1 to 5](#18-verified-issues-and-risks)) and make it hard to omit.
2. Correct the lifecycle table and production serving.
3. Add CI with PostgreSQL.
4. Split `main.py` into application wiring and an `api/legacy` router.
5. Retire or migrate the mock investigations area.
6. Merge the duplicate hypothesis and contradiction tables.
7. Bring hash-chained audit to the platform.

---

## 14. Pattern examples from the code

Excerpts are shortened for clarity.

### Port with interchangeable adapters: `core/storage.py`

```python
class ObjectStorage(ABC):
    """A key -> bytes store. Keys are app-defined (no user input)."""

    @abstractmethod
    def save(self, key: str, data: bytes, content_type: str | None = None) -> int: ...

    @abstractmethod
    def open(self, key: str) -> io.BytesIO: ...
```

`get_storage()` chooses the local or S3 implementation from settings. Callers only ever see keys.

### Role floor plus case access: `api/v1/case_workflow.py`

```python
@router.post("/cases/{case_id}/analysis/run")
def analysis_run(case_id: int,
                 db: Session = Depends(get_db_checked),
                 current: CurrentUser = Depends(
                     require_roles("INVESTIGATOR", "SUPERVISOR"))):
    case = require_case_access(db, case_id, current)
    out = svc.run_full_analysis(db, case, current)
    out["analysis"] = svc.analysis_block(db, case)
    return out
```

This is the reference shape for a case-scoped handler.

### Work claiming without a message broker: `services/processing_worker.py`

```python
jobs = db.execute(
    select(DocumentProcessingJob)
    .where(DocumentProcessingJob.status == QUEUED)
    .order_by(DocumentProcessingJob.id)
    .limit(self.batch_size)
    .with_for_update(skip_locked=True)
).scalars().all()
```

### Validated LLM output with fallback: `copilot/providers/gemini.py`

```python
base = DeterministicProvider().answer(ctx, intent)
...
reason = self._validate(ctx, intent, base, prose)
if reason is not None:
    base.provider = "deterministic"
    base.fallback = True
    return base
```

### Guarding against stale responses: `hooks/useCnaResource.js`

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

These are reconstructed from code, comments and stage reports. Items marked *(inferred)* are not stated in the repository.

### ADR-1: Extend the existing pipeline in place

- **Context:** A working corpus analysis pipeline existed before the case platform.
- **Decision:** Build `/api/v1` beside it in the same application and leave the original routes in place.
- **Alternatives:** Rewrite it, or run a separate service *(inferred)*.
- **Consequences:** Existing demos kept working. The cost is two permission models, two audit logs and two contradiction engines.

### ADR-2: Require human confirmation

- **Context:** Wrong identity merges or links could harm real people.
- **Decision:** Keep candidates in separate tables, and create confirmed data only on acceptance.
- **Consequences:** Strong traceability and defensible analysis. Review effort grows with document volume; explicit bulk review reduces it.

### ADR-3: Analyse graphs in-process with NetworkX

- **Context:** Case graphs are small, and setup needed to stay simple.
- **Decision:** Use PostgreSQL as the source of truth and build graphs on demand. Provide Cypher export for other tools.
- **Alternatives:** Neo4j or another graph database. The code says none is required.
- **Consequences:** Nothing extra to operate, and no synchronisation. The merged graph loads every case per request, which will not scale indefinitely.

### ADR-4: Use the database as the job queue

- **Context:** Processing in the request lifecycle was fragile.
- **Decision:** Use a job table with row locking, rather than Redis or RabbitMQ.
- **Consequences:** Durable and inspectable, with no new infrastructure. Polling adds database load, and correct multi-worker behaviour needs PostgreSQL.

### ADR-5: Delegate identity to Supabase, keep roles local

- **Context:** An earlier version issued its own JWTs and stored password hashes.
- **Decision:** Supabase owns credentials. NEXUS verifies tokens and reads the role from its own database. Migration `0003` drops `password_hash`.
- **Consequences:** No password storage, and clients cannot promote themselves through token claims. Identity mapping becomes security-critical, and the email fallback weakens it.

### ADR-6: Deterministic first, LLM optional

- **Context:** Invented facts are unacceptable here, and offline use matters.
- **Decision:** Rules produce every fact, citation and score. In the copilot and summaries, LLMs may only reword validated content.
- **Consequences:** Reproducible and testable, but with narrower language coverage. LLM **extraction** is different: it proposes candidates directly, with human review as the safeguard.

### ADR-7: Version analysis by content hash

- **Context:** Investigators need to know whether a finding still reflects the case.
- **Decision:** Hash confirmed data, stamp findings, keep superseded ones.
- **Consequences:** Clear staleness and idempotent re-runs. Rule changes do not invalidate results.

### ADR-8: Route all application data through FastAPI

- **Context:** Supabase can expose tables directly to browsers.
- **Decision:** Migration `0004` enables RLS with no policies and revokes client privileges.
- **Consequences:** One enforcement point, with the database as a backstop. Backend authorization bugs are not caught by RLS, because the backend connects with a privileged role *(inferred from the connection setup)*.

---

## 16. Architecture governance

### What exists

- Detailed module docstrings that state rules and limits. This is the project's strongest governance asset.
- Binding design rules in `docs/ARCHITECTURE.md` and topic guides for API, database, workflow, copilot and compliance.
- Stage and phase reports recording what was built and verified.
- Smoke scripts that act as acceptance checks.

### What is missing

- **Automation:** no CI, linter, formatter, type checker, dependency lock for Python or import-boundary check.
- **Review evidence:** there is no pull-request template, `CODEOWNERS` or contribution guide.
- **Doc accuracy:** the README still describes `JWT_SECRET`, bcrypt, shared demo passwords and an offline demo login, all of which predate Supabase Auth. `api/v1/auth.py` says unknown identities are rejected, while the code creates them.
- **Repository hygiene:** `*.db` is ignored, but `nexus_dev.db`, `backend/nexus_dev.db` and `backend/tests/nexus_test.db` are tracked, so test runs create noise. Check their contents before sharing the repository.

### Recommended automated checks

1. Backend tests against a PostgreSQL service on every pull request.
2. `import-linter` contracts for the layer rules in section 5.
3. A test that lists every `/api/v1` route containing an id and asserts that another investigator receives 404.
4. A test that every `(from, to)` transition requested by services exists in the state table.
5. ESLint for the frontend and Ruff for the backend.

---

## 17. Blueprint for new development

### Workflow for a case feature

1. Define the request and response in `schemas/v1.py`.
2. If data changes, update the model and add a migration, including RLS for new tables.
3. Write the logic as a service function. Keep algorithms free of database access where possible.
4. Add a thin route using the template below.
5. Add a function to the matching `src/services/v1` module.
6. Build the page with `useCnaResource`, and handle loading, offline, forbidden and empty states.
7. Test the engine, the endpoint, the role floor and cross-investigator isolation.
8. Update `docs/API.md` and this file if a boundary changed.

### Route template

```python
@router.post("/cases/{case_id}/things", response_model=ThingOut, status_code=201)
def create_thing(case_id: int, body: ThingIn,
                 db: Session = Depends(get_db_checked),
                 current: CurrentUser = Depends(require_roles("INVESTIGATOR"))):
    case = require_case_access(db, case_id, current)      # never skip this
    thing = thing_service.create(db, case, current, body)
    record_audit(db, current, "THING_CREATED", "thing", str(thing.id),
                 {"case_id": case.id})
    return ThingOut.model_validate(thing)
```

For routes addressed by a child id, load the child, then check its case:

```python
def require_document_access(db: Session, doc_id: int, current: CurrentUser) -> Document:
    doc = db.get(Document, doc_id)
    if doc is None:
        not_found("DOCUMENT_NOT_FOUND", f"No document with id {doc_id}.")
    require_case_access(db, doc.case_id, current)
    return doc
```

This helper does **not** exist yet. It is the recommended fix for issue 1.

### Engine template

```python
METHOD = "thing-analysis v1 (documented rule and thresholds)"
MAX_RESULTS = 10

@dataclass
class ThingResult:
    title: str
    explanation: list[str]
    supporting_evidence_ids: list[int]

def analyze_things(d: Stage4Data) -> list[ThingResult]:
    """Pure function over confirmed data. No session, no writes."""
```

### Page template

```jsx
export function CaseThingsPage() {
  const { caseId } = useParams();
  const { data, error, loading, reload } = useCnaResource(
    () => thingService.list(caseId), [caseId]);

  if (loading) return <PageLoader label="Loading…" />;
  if (error) return <ErrorState description={error.message} onRetry={reload} />;
  return <ThingTable rows={data} />;
}
```

`thingService` and `ThingTable` are placeholders for your own service and component.

### Common pitfalls

| Pitfall | Do this instead |
|---|---|
| Checking a role but not the case | Always call `require_case_access` |
| Assuming `require_roles("ANALYST")` restricts writes | It admits every role. Use `INVESTIGATOR` for writes |
| Returning merged-graph data unfiltered | Filter by `accessible_case_ids` when reading, not only when computing |
| Reading candidates in analysis code | Use the confirmed-data loaders |
| Trusting an ORM object in a long session | Re-query the column |
| Adding a table without RLS | Enable RLS and revoke client roles in the migration |
| Testing only on SQLite | Row locks, time zones and cascades differ from PostgreSQL |
| Changing a rule without a new method version | Bump the method and force recomputation |
| Loading full collections to count them | Use SQL aggregates |

---

## 18. Verified issues and risks

**Verified** means reproduced by a request or direct call in an isolated copy. **Code reading** means the conclusion follows from the source but was not executed. No application code was changed.

### Access control

| # | Severity | Issue | Basis |
|---|---|---|---|
| 1 | **Critical** | **Document routes skip the case-access check.** An investigator who receives 404 for another investigator's case could still read its document details, status and extraction results, reject a candidate, and **delete the document**. `_require_document` checks only that the document exists. The other document-id routes (process, accept, defer, match) use the same helper. The download route is protected. `api/v1/documents.py:50` | Verified |
| 2 | **High** | **Stored findings reveal other investigators' cases.** Graph findings are computed from all cases and returned unfiltered. A finding exposed another investigator's case number and an entity name found only in that case. The dedicated cross-case endpoint does filter. `graph_intelligence/finding_service.py:387` and `:444` | Verified |
| 3 | **High** | **Any new sign-up can read every case.** Unknown identities automatically become `ANALYST`, and analysts can read all cases. With the public sign-up page, access depends entirely on whether the Supabase project allows open registration. `security/rbac.py:78` | Verified |
| 4 | **High** | **Email matching can hand over an account.** A token with an unknown user id but a matching email is linked to that user, including an ADMIN. The code does not check email verification, or whether the row is already linked. Risk is highest if Supabase email confirmation is off. `security/rbac.py:63`, `auth.py:180` | Verified for an unlinked ADMIN row |
| 5 | **Medium** | **Analysts can write**, despite the documented read-only role. They can accept candidates into confirmed case data, and add records to the shared corpus through `/api/case/quick-add`. `api/v1/documents.py:277`, `auth.py:206` | Verified |

### Workflow and production

| # | Severity | Issue | Basis |
|---|---|---|---|
| 6 | **High** | **The state table rejects transitions the services need.** (a) "Run analysis" returned 409 for all seven seeded cases that contain data, because they start in `DRAFT` or `REVIEW_REQUIRED`. (b) Processing a case in `ANALYSIS_COMPLETE` returns 200, then the job fails. (c) Rejecting every candidate leaves the case in `REVIEW_REQUIRED` with an empty queue. `case_state_machine.py:66` and `:70` | Verified |
| 7 | **High** | **The default CSP blocks sign-in when FastAPI serves the app.** `connect-src 'self'` does not allow the Supabase origin, and `img-src` does not allow OpenStreetMap tiles. Development is unaffected because Vite serves the page. `core/config.py:131` | Header verified; browser effect from code reading |
| 8 | **High** | **The corpus analysis screens break in production mode.** The browser calls `/cna-api`, which only the Vite proxy rewrites. FastAPI returned the SPA's HTML with status 200 for a GET and 405 for a POST. Setting `VITE_CNA_API_BASE_URL=/api` at build time should avoid it. | Verified; workaround not tested |
| 9 | **Medium** | **Failed documents get stuck on SQLite.** `_fail_fresh` raises a datetime `TypeError`, leaving the document in `PROCESSING`. PostgreSQL returns timezone-aware values, so it should not be affected. `document_service.py:260` | Verified on SQLite |
| 10 | **Medium** | **Demo data is seeded in every environment**, and demo cases are visible to all users. | Code reading |

### Maintainability and scale

| # | Severity | Issue | Basis |
|---|---|---|---|
| 11 | Medium | The case list loads all child rows of all cases, and list pagination happens after loading. | Code reading |
| 12 | Medium | Cross-case analysis loads every entity and relationship on each request. | Code reading |
| 13 | Medium | Two of everything: contradiction engines, impact simulators, audit logs and permission models. | Code reading |
| 14 | Medium | Mock-backed screens sit beside live ones and use the same login, so users may mistake sample data for case data. | Code reading |
| 15 | Low | Interactive API docs (`/docs`, `/openapi.json`) are public. | Verified |
| 16 | Low | When an LLM is configured, case content is sent to that provider. This needs a data-handling decision before real data is used. | Code reading |

### Recommended order

1. Issues 1 and 2, before any use with more than one investigator.
2. Issues 3, 4 and 5, together with a decision on who may register.
3. Issue 6, since it breaks the main workflow on the demo data.
4. Issues 7 and 8, before a production-mode demonstration.
5. CI on PostgreSQL, so these do not return.

---

## 19. Keeping this document current

Update this file in the same change when you:

- add or remove a router, service package, table or external dependency
- change roles, case access or the lifecycle table
- replace a provider or change deployment
- fix an item in section 18; remove it and add the regression test

Regenerate the whole document after a major stage, or roughly once a quarter during active work, with `/architecture-blueprint-generator`. Confirm behaviour by running it rather than relying on earlier reports.
