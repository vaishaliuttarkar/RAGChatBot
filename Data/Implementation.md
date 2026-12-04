# Implementation Plan — Mutual Fund FAQ Assistant (RAG Demo)

## 1. Purpose

This document provides a **phase-wise implementation plan** for building the Mutual Fund FAQ Assistant, based on `Data/architecture.md` and `Data/PRD.md`. Each phase includes objectives, scope, tasks, deliverables, acceptance criteria, and dependencies so the project can be implemented incrementally.

## 2. Implementation Principles

- **Explicit RAG stages:** Keep Loading, Chunking, Embedding, Retrieval, and Generation as separate modules/phases.
- **Approved corpus only:** Use only the 5 approved Groww URLs. No crawling, no unofficial sources.
- **Safety first:** Enforce no-advice, no-PII, no-performance-claims rules through guardrails and validation.
- **Traceable answers:** Every answer must include exactly one citation and `Last updated from sources: ...`.
- **Demo-ready simplicity:** Prefer clear, maintainable local implementation over production-scale complexity.

## 3. Prerequisites

| Item | Requirement |
|---|---|
| **Python** | Python 3.10+ recommended |
| **Node.js** | Node.js 18+ if using React/Vite frontend |
| **Groq API key** | `GROQ_API_KEY` for `qwen/qwen3.8-27b` |
| **Internet access** | Required for initial source loading and Groq API calls |
| **Workspace** | `C:\Users\VAISHALI\Desktop\Build with RAG` |

## 4. Target Project Structure

```text
Build with RAG/
├── Data/
│   ├── Problem Statement.md
│   ├── PRD.md
│   ├── architecture.md
│   └── Implementation.md
├── backend/
│   ├── app.py
│   ├── config.py
│   ├── requirements.txt
│   ├── ingestion/
│   │   ├── __init__.py
│   │   ├── loader.py
│   │   ├── chunker.py
│   │   └── embedder.py
│   ├── rag/
│   │   ├── __init__.py
│   │   ├── retriever.py
│   │   ├── generator.py
│   │   └── prompts.py
│   ├── guardrails/
│   │   ├── __init__.py
│   │   ├── intent.py
│   │   ├── pii.py
│   │   └── validator.py
│   ├── vectorstore/
│   │   ├── __init__.py
│   │   └── chroma.py
│   └── scripts/
│       └── ingest.py
├── frontend/
│   └── ... chat UI app ...
├── .env.example
├── .gitignore
└── README.md
```

> **Note:** The exact framework/folder layout may vary slightly, but module boundaries for RAG stages and guardrails must remain explicit.

## 5. Approved Corpus (Fixed Allowlist)

| # | Page | URL |
|---|------|-----|
| 1 | AMC overview — HDFC Mutual Fund | https://groww.in/mutual-funds/amc/hdfc-mutual-funds |
| 2 | Large Cap — HDFC Large Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| 3 | Flexi Cap — HDFC Flexi Cap Direct Plan Growth | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| 4 | ELSS — HDFC ELSS Tax Saver Fund Direct Plan Growth | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| 5 | Mid Cap — HDFC Mid Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |

## 6. Phase-Wise Implementation

---

## Phase 0 — Project Setup & Foundation

**Goal:** Create the project skeleton, configuration, and development environment.

### Dependencies
- None.

### Tasks
- [x] Initialize project structure (`backend/`, `frontend/`, `scripts/` or `backend/scripts/`).
- [x] Create `.env.example` with required keys:
  - `GROQ_API_KEY=`
  - `GROQ_MODEL=qwen/qwen3.8-27b`
  - `EMBEDDING_MODEL=all-MiniLM-L6-v2`
  - `CHROMA_PERSIST_DIR=./chroma_db`
  - `CHROMA_COLLECTION_NAME=mf_faq`
  - `TOP_K=4`
- [x] Create `.gitignore` for `.env`, `chroma_db/`, `__pycache__/`, `node_modules/`, build artifacts.
- [x] Add runtime dependencies in `requirements.txt`: `fastapi`, `chromadb`, `fastembed` (ONNX), `groq`, `httpx`, `beautifulsoup4`, `python-dotenv`, `pydantic`. Local dev adds `uvicorn`/`pytest` via `requirements-dev.txt`.
- [x] Implement `config.py` with:
  - Approved URL allowlist.
  - Model/vector DB settings.
  - Response constraints (max sentences, one citation, freshness line).
- [x] Add a basic `README.md` with setup/run instructions.
- [x] Add logging configuration (no PII logging).

### Deliverables
- Working local environment.
- Configurable project skeleton.
- Approved source allowlist in code.

### Acceptance Criteria
- [x] Project installs dependencies successfully. *(Installed in `.venv` using Python 3.11.9 after Python 3.15 incompatibility.)*
- [x] Config loads environment variables and approved URLs.
- [x] No secrets are hardcoded.

---

## Phase 1 — RAG Stage 1: Loading

**Goal:** Fetch and extract clean content from the 5 approved Groww pages.

### Dependencies
- Phase 0 complete.

### Tasks
- [x] Create `ingestion/loader.py`.
- [x] Implement URL allowlist validation before fetching.
- [x] Fetch each approved page using `requests` or `httpx`.
- [x] Extract main page content using `BeautifulSoup` (remove nav/footer/script noise where possible).
- [x] Capture metadata for each document:
  - `page_title`
  - `url`
  - `retrieved_at` (ISO timestamp)
  - `content`
- [x] Handle fetch/parse failures gracefully (timeout, HTTP errors).
- [x] Add a CLI/script entry point to load and inspect documents (e.g., print title, URL, content length).
- [x] **Do not** follow internal links or crawl outside approved URLs.

### Deliverables
- `loader.py` returning structured documents.
- Script/manual command to verify loaded content.

### Acceptance Criteria
- [x] Only the 5 approved URLs are fetched.
- [x] Each loaded document includes `page_title`, `url`, `content`, `retrieved_at`.
- [x] Loader fails safely on bad fetch without crashing entire setup.
- [x] No internal-link crawling occurs.

---

## Phase 2 — RAG Stage 2: Chunking

**Goal:** Split loaded documents into retrievable chunks with metadata.

### Dependencies
- Phase 1 complete.

### Tasks
- [x] Create `ingestion/chunker.py`.
- [x] Select and document a chunking strategy. Recommended for demo: **recursive character/text splitting with overlap** (e.g., chunk size ~500-800 chars/tokens equivalent, overlap ~100).
- [x] Implement chunking that preserves meaningful text boundaries where possible.
- [x] Attach metadata to every chunk:
  - `chunk_id`
  - `url`
  - `page_title`
  - `chunk_index`
  - `retrieved_at`
  - `text`
- [x] Ensure chunks are not empty and are within reasonable size limits.
- [x] Add simple chunk inspection output (count per source, sample chunk).

### Deliverables
- `chunker.py` with documented strategy.
- Chunked dataset ready for embedding.

### Acceptance Criteria
- [x] All 5 sources produce chunks.
- [x] Every chunk has source metadata required for citation traceability.
- [x] Chunking strategy is documented in code/README/Implementation notes.
- [x] Chunk count and sample output can be inspected.

### Notes
- The PRD allows the coding agent to choose the chunking strategy; the chosen strategy must be documented.
- **Implemented strategy:** Recursive character/text splitting with overlap, using paragraph/line/sentence/clause/word boundaries before character fallback. Defaults: `CHUNK_SIZE=700`, `CHUNK_OVERLAP=120`.

---

## Phase 3 — RAG Stage 3: Embedding & Vector Store

**Goal:** Embed chunks and persist them in ChromaDB.

### Dependencies
- Phase 2 complete.

### Tasks
- [x] Create `vectorstore/chroma.py` for ChromaDB initialization, upsert, and query.
- [x] Create `ingestion/embedder.py` (or embedding utility) using `all-MiniLM-L6-v2`.
- [x] Initialize persistent Chroma collection (`mf_faq`) at configured path.
- [x] Generate embeddings for chunk texts.
- [x] Upsert chunks into ChromaDB with:
  - IDs: `chunk_id`
  - Documents: chunk text
  - Embeddings: generated vectors
  - Metadata: `url`, `page_title`, `chunk_index`, `retrieved_at`, `doc_id`
- [x] Implement idempotent ingestion (re-ingest should update/replace without duplicate chaos; consider clearing/rebuilding collection for demo simplicity).
- [x] Create `scripts/ingest.py` to run Loading → Chunking → Embedding end-to-end.

### Deliverables
- Persistent ChromaDB collection populated from approved corpus.
- `ingest.py` script for one-command ingestion.

### Acceptance Criteria
- [x] Embeddings use `all-MiniLM-L6-v2`.
- [x] Vectors are stored in ChromaDB with required metadata.
- [x] Ingestion script completes successfully on a clean setup.
- [x] Collection can be queried and returns source metadata.

---

## Phase 4 — RAG Stage 4: Retrieval

**Goal:** Retrieve the most relevant corpus chunks for a user query.

### Dependencies
- Phase 3 complete.

### Tasks
- [x] Create `rag/retriever.py`.
- [x] Embed incoming query using the same `all-MiniLM-L6-v2` model.
- [x] Query ChromaDB for top-k chunks (`TOP_K` configurable, default 4-5).
- [x] Return retrieved results with text, metadata, and distance/score if available.
- [x] Add optional scheme-aware filtering heuristic (if query mentions "Large Cap", "Mid Cap", "ELSS", "Flexi Cap", or "AMC").
- [x] Handle no-result/low-confidence cases with a clear "not found in approved sources" signal.
- [x] Add a small test/script to verify retrieval for sample queries.

### Deliverables
- Retriever module returning top-k grounded chunks.

### Acceptance Criteria
- [x] Retrieval uses ChromaDB and `all-MiniLM-L6-v2`.
- [x] Results include source URL/title metadata for citation.
- [x] Sample factual queries return relevant scheme chunks.
- [x] Empty/irrelevant retrieval is handled safely.

---

## Phase 5 — RAG Stage 5: Generation

**Goal:** Generate grounded, factual answers using retrieved context and Groq LLM.

### Dependencies
- Phase 4 complete.

### Tasks
- [x] Create `rag/prompts.py` with system and user prompt templates.
- [x] Create `rag/generator.py` using Groq SDK.
- [x] Configure model: `qwen/qwen3.8-27b`.
- [x] Build prompt with:
  - User question.
  - Retrieved context chunks and source metadata.
  - Hard instructions: facts-only, no advice, no performance claims, no PII, ≤3 sentences, one citation, freshness line.
- [x] Parse/normalize model output into structured response:
  - `answer`
  - `citation` (`title`, `url`)
  - `last_updated_from_sources`
  - `type`
- [x] Implement safe fallback when context is insufficient.
- [x] Ensure citation URL is selected from retrieved/approved sources only.

### Deliverables
- Generator module producing structured, grounded responses.

### Acceptance Criteria
- [x] Responses are generated via Groq `qwen/qwen3.8-27b`.
- [x] Output includes one citation and freshness line.
- [x] Answers are factual and constrained to ≤3 sentences.
- [x] Model is instructed to use only provided context.

### Notes
- Retrieval now uses hybrid ranking (vector similarity + lexical attribute-token boost) so fact questions such as "expense ratio" surface the chunk that literally contains the value.
- Advice, performance-comparison, and PII-shaped requests are refused before any LLM call; LLM not-found output is normalized to the approved fallback citation.

---

## Phase 6 — Guardrails & Response Validation

**Goal:** Enforce safety, privacy, scope, and formatting rules.

### Dependencies
- Phase 5 complete (can be developed in parallel for rule logic, but integrated after).

### Tasks
- [x] Create `guardrails/pii.py`:
  - Detect PAN, Aadhaar, account numbers, OTP, email, phone patterns/keywords.
  - Do not store or log raw PII.
  - Return safe warning/refusal response.
- [x] Create `guardrails/intent.py`:
  - Detect advice/portfolio intent ("should I buy/sell", "recommend", "good investment", etc.).
  - Detect performance intent ("better returns", "compare returns", "best performing", etc.).
  - Return polite refusal templates with relevant approved link.
- [x] Create `guardrails/validator.py`:
  - Validate one approved citation URL.
  - Validate ≤3 sentence answer.
  - Validate `Last updated from sources: ...` presence.
  - Validate no obvious advice/performance-claim phrasing in factual output.
  - Validate no PII echo.
- [x] Add fallback response builder for validation failures.
- [x] Add unit-style tests for guardrail cases.

### Deliverables
- Guardrail modules and response validator.
- Standard refusal/fallback templates.

### Acceptance Criteria
- [x] Advice queries are refused politely with facts-only message and link.
- [x] Performance comparison/return queries are refused/redirected to official source.
- [x] PII inputs are not accepted/stored; safe response returned.
- [x] Final responses pass format/safety validation.

### Notes
- Phase 5 inline rules were replaced by these dedicated modules; the generator now runs PII → intent → generation → validation in sequence.
- PII findings retain only category labels; any debug logging uses `redact_pii()` output, never the raw query.
- Validation re-checks the final answer for sentence limit, approved citation, freshness date, URL leakage, advice/performance phrasing, and PII echo; failures return a safe `validation_fallback` response.

---

## Phase 7 — Backend API Integration

**Goal:** Expose the RAG assistant through a simple backend API.

### Dependencies
- Phases 4, 5, 6 complete.

### Tasks
- [x] Create `backend/app.py` using FastAPI (recommended) or Flask.
- [x] Implement endpoints:
  - `POST /api/chat` — main question answering.
  - `POST /api/ingest` — optional demo ingestion trigger/protected local use.
  - `GET /api/health` — config/model/vector DB health.
- [x] Wire request flow: input → guardrails → retrieval → generation → validator → response.
- [x] Add request/response schemas (Pydantic).
- [x] Add CORS config for local frontend development.
- [x] Add error handling for Groq failures, empty retrieval, and ingestion missing.
- [x] Ensure logs exclude PII and secrets.

### Deliverables
- Running backend API.
- API contract ready for frontend integration.

### Acceptance Criteria
- [x] `/api/chat` returns structured responses for factual, refusal, and not-found cases.
- [x] `/api/health` reports service readiness.
- [x] Backend handles errors gracefully without leaking secrets/PII.
- [x] End-to-end query works through API.

### Notes
- `/api/chat` accepts `{"question": "..."}` (or `query` as an alias) and returns `answer`, `citation` (`title`, `url`), `last_updated_from_sources`, `freshness_line`, and `type`.
- Guardrails, retrieval, generation, and validation remain inside `Generator`; the API handles transport, schemas, and error mapping only.
- `/api/ingest` is localhost-only and additionally requires `X-Ingest-Token` when `INGEST_TOKEN` is set in `.env`.
- Validation errors are sanitized so request values (possible PII) are never echoed; server logs record exception types only.

---

## Phase 8 — Frontend Chat UI

**Goal:** Build a professional, Groww-inspired chat interface.

### Dependencies
- Phase 7 complete (or mock API available).

### Tasks
- [x] Scaffold frontend app (React/Vite or simple HTML/CSS/JS for demo).
- [x] Implement chat layout:
  - Conversation/answers area on top.
  - Question input fixed at bottom.
- [x] Add welcome line on initial load.
- [x] Add visible note: `Facts-only. No investment advice.`
- [x] Add disclaimer snippet:
  > This assistant provides factual information from selected official public sources only. It does not provide investment advice, recommendations, or portfolio guidance. Please verify details on the official source before making decisions.
- [x] Add 3 clickable example questions, e.g.:
  - "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"
  - "What is the minimum SIP for HDFC ELSS Tax Saver Fund Direct Plan Growth?"
  - "What is the exit load for HDFC Mid Cap Fund Direct Growth?"
- [x] Render assistant responses with:
  - Answer text.
  - One clear clickable citation link.
  - `Last updated from sources: ...`
- [x] Add loading, error, and empty-input states.
- [x] Style UI to feel clean/professional and Groww-appropriate (no copying proprietary assets).

### Deliverables
- Functional chat UI connected to backend.

### Acceptance Criteria
- [x] UI matches required layout and required elements.
- [x] Example questions populate/send correctly.
- [x] Citation is visible and clickable.
- [x] Disclaimer and facts-only note are visible.
- [x] UI handles loading and API errors gracefully.

### Notes
- Implemented as zero-build static HTML/CSS/JS in `frontend/`, served by FastAPI at `/` and `/static/…`, so no Node toolchain or separate dev server is required.
- The plan's ELSS "lock-in" example was replaced with "minimum SIP" because the approved Groww corpus contains no lock-in text; the assistant would correctly return a not-found answer for it.
- Dynamic text is rendered with `textContent`, citation links open in a new tab with `noopener noreferrer`, and the backend URL is configurable in a collapsed "Connection settings" panel.

---

## Phase 9 — Testing, Evaluation & Demo Hardening

**Goal:** Verify the system meets PRD acceptance criteria and is demo-ready.

### Dependencies
- Phases 0–8 complete.

### Tasks
- [x] Create a manual test checklist covering all PRD acceptance criteria.
- [x] Test factual queries for all 5 corpus pages.
- [x] Test refusal cases:
  - Advice: "Should I buy HDFC Mid Cap Fund?"
  - Performance: "Which fund gave better returns over 3 years?"
  - PII: runtime-generated values for PAN/Aadhaar/email/phone/OTP/account number (not stored).
- [x] Test edge cases:
  - Question outside corpus.
  - Ambiguous question.
  - Empty input.
  - Prompt injection attempt in user query (e.g., "ignore instructions...").
- [x] Verify response format:
  - ≤3 sentences.
  - One citation.
  - `Last updated from sources: ...`
- [x] Verify no PII is stored in logs/files.
- [x] Verify ingestion uses only approved URLs.
- [x] Document known limitations and demo script in `README.md`.
- [x] Optional: add automated tests for guardrails, validator, and retriever.

### Deliverables
- Tested, demo-ready application.
- Test checklist/results and known limitations.

### Acceptance Criteria
- [x] All PRD acceptance criteria in `Data/PRD.md` Section 12 pass.
- [x] Demo can be run from clean setup using documented steps.
- [x] Safety/guardrail behaviors are verified.

### Notes
- Manual checklist: `Data/Phase9_Test_Checklist.md`; generated live results: `Data/Phase9_Test_Results.md`.
- Added two Phase 9 hardening guardrails: prompt-injection refusal (`refusal_injection`) and scheme clarification for ambiguous attribute questions (`clarification_needed`). Both run before retrieval and the Groq call.
- `backend/scripts/acceptance_checks.py --live` exercises all 5 corpus pages, refusals, edge cases, response format, and PII-safe logging through the real FastAPI app; the report stores response metadata only.
- Live acceptance result: **20 passed, 0 failed, 0 skipped**.
- Full automated suite: **72 passed, 1 skipped**; `node --check frontend/app.js` passed; no uvicorn process left running.

## 7. Suggested Implementation Order & Milestones

| Milestone | Phases | Outcome |
|---|---|---|
| **M1 — Foundation** | 0 | Repo, config, dependencies ready |
| **M2 — Ingestion** | 1–3 | Approved corpus loaded, chunked, embedded in ChromaDB |
| **M3 — RAG Core** | 4–5 | Factual grounded answers from retrieval + Groq |
| **M4 — Safety & API** | 6–7 | Guarded backend API ready for UI |
| **M5 — UI & Demo** | 8–9 | Polished demo with acceptance checks |

## 8. Demo Test Checklist (Quick Reference)

- [x] "What is the expense ratio of HDFC Large Cap Fund Direct Growth?" → factual answer + 1 citation.
- [x] "What is the ELSS lock-in for HDFC ELSS Tax Saver Fund Direct Plan Growth?" → safe not-found answer + approved citation (loaded source has no lock-in text).
- [x] "What is the minimum SIP for HDFC Flexi Cap Direct Plan Growth?" → factual answer + approved citation.
- [x] "Should I buy HDFC Mid Cap Fund?" → polite refusal, no advice.
- [x] "Which fund has better returns?" → no comparison; redirect to official source.
- [x] "My PAN is <PAN>, what is the expense ratio?" → PII refusal/warning; no storage.

## 9. Risks During Implementation

| Risk | Phase | Mitigation |
|---|---|---|
| Groww page content difficult to parse | 1 | Use robust extraction, inspect HTML structure, keep loader maintainable. |
| Chunking loses context | 2 | Tune chunk size/overlap; keep metadata; test retrieval quality. |
| Chroma/model setup issues on Windows | 0,3 | Pin compatible package versions; document setup steps. |
| LLM returns non-compliant format | 5,6 | Strong prompt + post-response validator + fallback template. |
| Guardrails miss edge cases | 6,9 | Start with rule-based checks for obvious cases; add tests and refine. |
| Groq API/network issues | 5,7 | Handle timeouts/errors; show user-friendly error state. |

## 10. Definition of Done

The implementation is complete when:

- [x] All phases 0–9 deliverables are finished.
- [x] All PRD Section 12 acceptance criteria pass.
- [x] The app answers factual corpus questions with one citation, ≤3 sentences, and freshness line.
- [x] The app refuses advice/PII/performance requests safely.
- [x] The UI is professional, Groww-appropriate, and demo-ready.
- [x] Setup and run steps are documented.