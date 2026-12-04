# Architecture — Mutual Fund FAQ Assistant (RAG Demo)

## 1. Overview

This document describes the architecture for the **Mutual Fund FAQ Assistant**, a demo RAG system that answers factual questions about selected HDFC Mutual Fund schemes using only approved Groww public pages. The design emphasizes **explicit RAG stages**, **source traceability**, **safety guardrails**, and a **Groww-professional chat UI**.

**Primary references:** `Data/PRD.md`, `Data/Problem Statement.md`

## 2. Architecture Goals

| Goal | Architectural Response |
|---|---|
| Explicit RAG stages | Separate modules/services for Loading, Chunking, Embedding, Retrieval, and Generation. |
| Facts-only, cited answers | Retrieval metadata flows end-to-end; generation prompt enforces one citation and corpus grounding. |
| Safety & privacy | Input guardrails block PII/advice/performance requests before or during response generation; no PII persistence. |
| Small, fixed corpus | Static approved URL allowlist; no crawling beyond listed pages. |
| Demo simplicity | Lightweight local/web deployment, file-based/persistent ChromaDB, clear module boundaries. |

## 3. High-Level System Architecture

```mermaid
flowchart LR
    U[User<br/>Browser Chat UI] -->|Question| API[Backend API<br/>/api/chat]
    API --> G[Guardrail & Intent Layer]
    G -->|Blocked: advice/PII/perf| RT[Response Templates]
    G -->|Allowed factual query| R[Retrieval Service]
    R --> V[(ChromaDB<br/>Vector Store)]
    R -->|Top-k chunks + metadata| GEN[Generation Service<br/>Groq LLM]
    GEN -->|Grounded answer| POST[Post-Response Validator]
    RT --> POST
    POST -->|Answer + 1 citation + last updated| U

    subgraph INGEST[Ingestion Pipeline - Offline/On-demand]
        S[Approved Source List<br/>5 URLs] --> L[1. Loading]
        L --> C[2. Chunking]
        C --> E[3. Embedding<br/>all-MiniLM-L6-v2]
        E --> V
    end
```

## 4. Component Architecture

### 4.1 Frontend (Web UI)

**Responsibility:** Provide a professional, Groww-inspired chat experience.

**Key UI elements:**
- Welcome line on initial load.
- Visible note: `Facts-only. No investment advice.`
- Disclaimer snippet (facts-only, no advice).
- 3 clickable example questions.
- Conversation area on top, input box fixed at bottom (Claude/ChatGPT-style layout).
- Answer rendering with clearly visible clickable citation.
- `Last updated from sources: ...` shown in each response.

**Suggested frontend structure:**
- `ChatPage` — layout container.
- `WelcomePanel` — welcome message, disclaimer, example questions.
- `MessageList` — user/assistant messages.
- `MessageItem` — answer text, citation link, freshness line.
- `ChatInput` — text input, submit, disabled/loading state.

**Frontend behavior:**
- Sends user query to backend API.
- Displays loading state while awaiting response.
- Renders refusal/limitation responses same as normal answers.
- Does not collect or transmit PII fields; input is plain question text only.

### 4.2 Backend API

**Responsibility:** Orchestrate guardrails, retrieval, generation, and response formatting.

**Suggested endpoints:**

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/chat` | Accept user question, return grounded/refusal response. |
| `POST` | `/api/ingest` | Optional demo/admin endpoint to run ingestion pipeline. |
| `GET` | `/api/health` | Health check for app, vector DB, config. |

**`POST /api/chat` request:**
```json
{
  "message": "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"
}
```

**`POST /api/chat` response:**
```json
{
  "answer": "The expense ratio for HDFC Large Cap Fund Direct Growth is ...",
  "citation": {
    "title": "HDFC Large Cap Fund Direct Growth",
    "url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
  },
  "last_updated_from_sources": "2026-12-01",
  "type": "factual"
}
```

`type` may be `factual | refusal_advice | refusal_performance | refusal_pii | not_found`.

### 4.3 Guardrail & Intent Layer

**Responsibility:** Enforce PRD safety constraints before generation.

**Checks:**
1. **PII detection/blocking** — detect patterns/keywords for PAN, Aadhaar, account numbers, OTP, email, phone. Do not log raw PII; return safe refusal/warning.
2. **Advice/portfolio intent** — detect buy/sell/should I/invest/recommend/portfolio allocation intent. Return polite facts-only refusal with relevant official/educational link.
3. **Performance intent** — detect return comparison/performance/ranking/which is better returns. Do not compute/compare; direct to official source/factsheet page.
4. **Empty/invalid input** — prompt user to ask a factual mutual fund question.

**Design note:** Guardrails can be rule-based for demo reliability, with optional LLM classifier as secondary signal. Rule-based checks should be authoritative for PII and obvious advice/performance requests.

### 4.4 RAG Pipeline

The RAG pipeline is split into explicit stages. Ingestion stages (1–3) run offline/on-demand; retrieval and generation run per query.

#### Stage 1 — Loading

- **Module:** `ingestion/loader.py`
- **Input:** Approved URL allowlist.
- **Process:** Fetch each URL, extract main textual content, capture metadata.
- **Output:** `Document { page_title, url, content, retrieved_at }`.
- **Rules:** Only the 5 approved URLs; no internal link crawling; ignore non-approved domains.

#### Stage 2 — Chunking

- **Module:** `ingestion/chunker.py`
- **Input:** Loaded documents.
- **Process:** Split content into chunks using an agent-selected strategy (recommended for demo: recursive/character chunking with overlap, tuned for factual lookup).
- **Output:** `Chunk { chunk_id, text, url, page_title, retrieved_at, chunk_index }`.
- **Metadata:** Must retain source URL and retrieval timestamp for citation/freshness.

#### Stage 3 — Embedding

- **Module:** `ingestion/embedder.py`
- **Model:** `all-MiniLM-L6-v2`.
- **Input:** Chunk text.
- **Process:** Generate dense embeddings locally via FastEmbed's ONNX runtime (keeps the Vercel bundle small).
- **Output:** Embedding vectors stored with chunk text and metadata.

#### Stage 4 — Retrieval

- **Module:** `rag/retriever.py`
- **Vector DB:** ChromaDB.
- **Input:** User query.
- **Process:** Embed query with same `all-MiniLM-L6-v2` model; query ChromaDB for top-k chunks.
- **Output:** Retrieved chunks with similarity scores and source metadata.
- **Rules:** Preserve source URL traceability; optionally filter by source/page if query names a scheme.

#### Stage 5 — Generation

- **Module:** `rag/generator.py`
- **LLM:** `qwen/qwen3.8-27b` via Groq.
- **Input:** User query, retrieved chunks, guardrail context.
- **Process:** Build a constrained prompt instructing the model to use only provided context, answer factually, keep answer ≤3 sentences, include no advice, and return citation-ready output.
- **Output:** Draft answer with selected citation source.

### 4.5 Post-Response Validator

**Responsibility:** Ensure final output complies with PRD formatting/safety rules.

**Validation checks:**
- Has exactly one citation URL from approved corpus.
- Answer is ≤3 sentences (excluding citation/freshness line if rendered separately).
- Includes `Last updated from sources: <date>`.
- No advice/performance-claim language in factual responses.
- No PII echoed back.

If validation fails, return a safe fallback: limitation/refusal message with an approved source link.

## 5. Data Flow

### 5.1 Ingestion Flow

```mermaid
sequenceDiagram
    participant A as Admin/Startup
    participant L as Loader
    participant C as Chunker
    participant E as Embedder
    participant DB as ChromaDB

    A->>L: Load approved URLs
    L->>L: Fetch + extract content
    L->>C: Documents + metadata
    C->>C: Split into chunks
    C->>E: Chunks
    E->>E: all-MiniLM-L6-v2 embeddings
    E->>DB: Upsert vectors + text + metadata
    DB-->>A: Ingestion complete
```

### 5.2 Query Flow

```mermaid
sequenceDiagram
    participant U as User
    participant UI as Chat UI
    participant API as Backend API
    participant G as Guardrails
    participant R as Retriever/ChromaDB
    participant LLM as Groq qwen/qwen3.8-27b
    participant V as Validator

    U->>UI: Ask question
    UI->>API: POST /api/chat
    API->>G: Classify/check input
    alt Blocked
        G->>V: Refusal template response
        V->>UI: Safe response + citation
    else Allowed factual
        G->>R: Retrieve top-k chunks
        R->>LLM: Query + grounded context
        LLM->>V: Draft answer
        V->>UI: Validated answer + 1 citation + last updated
    end
    UI->>U: Render response
```

## 6. Data Model

### 6.1 Document

```json
{
  "page_title": "HDFC Large Cap Fund Direct Growth",
  "url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
  "content": "...extracted text...",
  "retrieved_at": "2026-12-01T00:00:00Z"
}
```

### 6.2 Chunk

```json
{
  "chunk_id": "hdfc-large-cap-003",
  "url": "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth",
  "page_title": "HDFC Large Cap Fund Direct Growth",
  "chunk_index": 3,
  "text": "...chunk text...",
  "retrieved_at": "2026-12-01T00:00:00Z"
}
```

### 6.3 Chroma Metadata

| Field | Type | Purpose |
|---|---|---|
| `url` | string | Citation traceability; source allowlist check. |
| `page_title` | string | Citation display. |
| `chunk_index` | int | Ordering/debugging. |
| `retrieved_at` | string | Freshness line. |
| `doc_id` | string | Group chunks by source page. |

## 7. Prompt & Response Contract

### 7.1 System Prompt Constraints

The generation prompt should instruct the model to:
- Use **only** provided context chunks.
- Answer **factual** mutual fund questions only.
- Keep answer to **≤ 3 sentences**.
- Include **exactly one** source citation URL from provided context.
- Include `Last updated from sources: <date>`.
- Refuse buy/sell/recommendation/portfolio advice requests.
- Do not compute/compare returns or make performance claims.
- Do not request or expose PII.
- If context is insufficient, say so clearly and cite the closest relevant approved source.

### 7.2 Citation Rule

- Exactly one citation per answer.
- Citation must map to a URL in the approved corpus.
- Prefer the chunk/source most directly supporting the answer.

## 8. Security, Privacy, and Safety

| Concern | Control |
|---|---|
| PII exposure | Detect/redact/block PII patterns; do not persist raw user input containing PII; avoid logging sensitive values. |
| Prompt injection from web pages | Treat loaded page content as untrusted data; isolate context; system prompt overrides page instructions. |
| Hallucination | Ground on retrieved chunks; low-temperature generation; post-validation; fallback when unsupported. |
| Unapproved sources | URL allowlist enforced in loader and citation validator. |
| Advice/performance misuse | Rule-based intent guardrails + refusal templates. |
| Secrets | Store Groq API key in environment variables (`GROQ_API_KEY`), never in client code. |

## 9. Observability & Evaluation (Demo-Level)

**Logging (non-PII):**
- Request timestamp, response type, latency.
- Retrieved chunk IDs/URLs and similarity scores.
- Guardrail trigger reason (advice/PII/performance).
- Validation pass/fail.

**Basic evaluation checks:**
- Citation present and valid for sample factual questions.
- Refusals trigger correctly for advice/PII/performance prompts.
- Answers remain ≤3 sentences and include freshness line.
- Retrieval returns expected source page for scheme-specific questions.

## 10. Suggested Project Structure

```text
Build with RAG/
├── Data/
│   ├── Problem Statement.md
│   ├── PRD.md
│   └── architecture.md
├── backend/
│   ├── app.py                  # API entrypoint
│   ├── config.py               # env/config, approved URLs
│   ├── ingestion/
│   │   ├── loader.py           # Stage 1: Loading
│   │   ├── chunker.py          # Stage 2: Chunking
│   │   └── embedder.py         # Stage 3: Embedding
│   ├── rag/
│   │   ├── retriever.py        # Stage 4: Retrieval
│   │   ├── generator.py        # Stage 5: Generation
│   │   └── prompts.py          # System/user prompt templates
│   ├── guardrails/
│   │   ├── pii.py
│   │   ├── intent.py
│   │   └── validator.py
│   └── vectorstore/
│       └── chroma.py           # ChromaDB init/query/upsert
├── frontend/
│   └── ...                     # Chat UI
├── scripts/
│   └── ingest.py               # Run ingestion pipeline
├── .env.example
└── requirements.txt
```

## 11. Deployment / Runtime (Demo)

| Area | Recommendation |
|---|---|
| **Frontend** | Static web app or lightweight React/Vite app. |
| **Backend** | Python FastAPI/Flask service exposing `/api/chat`. |
| **Vector DB** | ChromaDB persistent local directory (e.g., `./chroma_db`). |
| **Embeddings** | Local `all-MiniLM-L6-v2` model loaded at startup/ingestion. |
| **LLM** | Groq API over HTTPS; key via `GROQ_API_KEY`. |
| **Ingestion** | Run once at setup or via admin script/button; re-run if sources refresh. |

## 12. Key Tradeoffs

| Decision | Benefit | Tradeoff |
|---|---|---|
| Fixed URL allowlist | High trust, simple compliance | Limited coverage; manual updates needed. |
| Rule-based guardrails | Predictable safety behavior | May miss edge cases; needs refinement. |
| Local MiniLM embeddings | Low cost, fast for demo | Less semantic power than larger models. |
| ChromaDB local persistence | Simple setup | Not a distributed production vector DB. |
| Groq-hosted LLM | Fast generation | External dependency; requires API key/network. |

## 13. Future Enhancements (Out of Current Scope)

- Add citations with highlighted supporting snippet.
- Add automated source freshness checks/re-ingestion schedule.
- Expand corpus to more AMCs/schemes with strict source governance.
- Add evaluation harness for grounding/citation accuracy.
- Add multilingual support and accessibility improvements.
- Add authenticated admin panel for ingestion and monitoring.