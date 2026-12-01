# PRD — Mutual Fund FAQ Assistant (RAG Demo)

## 1. Document Overview

| Field | Details |
|---|---|
| **Product** | Mutual Fund FAQ Assistant |
| **Type** | Demo / Prototype |
| **Target Platform** | Groww-inspired web UI |
| **AMC Scope** | HDFC Mutual Fund |
| **Source Document** | `Data/Problem Statement.md` |
| **Status** | Draft |

## 2. Problem Statement

Retail users and support/content teams frequently need quick, factual answers about mutual fund schemes (expense ratio, exit load, minimum SIP, ELSS lock-in, riskometer, benchmark, statement downloads, etc.). Existing information is spread across official pages, making lookup repetitive and time-consuming.

This project builds a small FAQ assistant that answers factual mutual fund questions using only approved official public pages. Every answer must include a source citation, and the assistant must refuse investment advice or opinionated queries.

## 3. Goals and Objectives

- **Deliver a working RAG prototype** that answers factual mutual fund questions from a fixed, official corpus.
- **Ensure trust and transparency** by including exactly one clear source citation in every answer.
- **Prevent unsafe behavior** by refusing opinionated/portfolio/advice questions and avoiding PII handling.
- **Demonstrate explicit RAG stages**: Loading, Chunking, Embedding, Retrieval, and Generation as clearly separated implementation phases/components.
- **Provide a polished UI** that feels professional and aligned with Groww’s product quality, using a familiar chat layout.

## 4. Target Users

| User | Need |
|---|---|
| **Retail users comparing schemes** | Quickly find factual scheme details from official sources. |
| **Support/content teams** | Answer repetitive mutual fund questions consistently with citations. |

## 5. Scope

### 5.1 In Scope

- Single AMC: **HDFC Mutual Fund**.
- 3–5 selected scheme/pages from the approved corpus.
- Factual Q&A over the approved corpus only.
- RAG pipeline with explicit stages: Loading, Chunking, Embedding, Retrieval.
- Chat-style web UI with citation display and disclaimer.
- Polite refusal for opinionated, advisory, or portfolio-related questions.

### 5.2 Out of Scope

- Investment advice, recommendations, buy/sell guidance, or portfolio analysis.
- Performance comparison, return calculation, or performance claims.
- Crawling/scraping beyond the explicitly listed pages.
- Use of third-party blogs, unofficial sources, or app backend screenshots.
- Collection/storage of PII (PAN, Aadhaar, account numbers, OTPs, emails, phone numbers).
- User authentication, account management, or transaction flows.

## 6. Corpus / Data Sources

**Public sources only.** Do not scrape internal links or pages outside this list.

| # | Page | URL |
|---|------|-----|
| 1 | AMC overview — HDFC Mutual Fund | https://groww.in/mutual-funds/amc/hdfc-mutual-funds |
| 2 | Large Cap — HDFC Large Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| 3 | Flexi Cap — HDFC Flexi Cap Direct Plan Growth | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| 4 | ELSS — HDFC ELSS Tax Saver Fund Direct Plan Growth | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| 5 | Mid Cap — HDFC Mid Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |

**Source policy:**
- Use only the pages listed above.
- If a question cannot be answered from these sources, respond clearly that the information is not available in the approved sources and provide a relevant official link from the corpus when appropriate.
- For performance-related requests, do not compute or compare returns; link to the official factsheet/source page if asked.

## 7. Functional Requirements

### 7.1 FAQ Assistant

| ID | Requirement | Priority |
|---|---|---|
| FR-1 | The system shall answer factual mutual fund queries using only the approved corpus. | Must |
| FR-2 | Supported query types shall include: expense ratio, exit load, minimum SIP, lock-in (ELSS), riskometer, benchmark, and how to download statements/capital gains statement (as available in corpus). | Must |
| FR-3 | Every answer shall include **one clear citation link** to the source page used. | Must |
| FR-4 | Answers shall be concise: **≤ 3 sentences**. | Must |
| FR-5 | Every answer shall include a freshness line: `Last updated from sources: <date/time or source retrieval date>`. | Must |
| FR-6 | The system shall refuse opinionated/portfolio/advice questions (e.g., "Should I buy/sell?") with a polite, facts-only message and a relevant educational/official link. | Must |
| FR-7 | The system shall not compute, compare, or claim performance/returns. If asked, it shall direct the user to the official factsheet/source page. | Must |
| FR-8 | The system shall not accept, request, or store PII (PAN, Aadhaar, account numbers, OTPs, emails, phone numbers). | Must |
| FR-9 | If asked for PII or if user provides PII, the system shall warn/refuse appropriately and avoid storing it. | Should |

### 7.2 User Interface

| ID | Requirement | Priority |
|---|---|---|
| UI-1 | The UI shall have a professional, Groww-appropriate visual design. | Must |
| UI-2 | The layout shall follow a chat pattern similar to Claude/ChatGPT: question input box at the bottom, answers/conversation on top. | Must |
| UI-3 | The UI shall display a welcome line on load. | Must |
| UI-4 | The UI shall display **3 example questions** that users can click or copy. | Must |
| UI-5 | The UI shall display a visible note: `Facts-only. No investment advice.` | Must |
| UI-6 | The UI shall include a disclaimer snippet stating the assistant provides facts only and no investment advice. | Must |
| UI-7 | Citations shall be clearly visible and clickable in answers. | Must |

**Suggested disclaimer snippet (facts-only, no advice):**
> This assistant provides factual information from selected official public sources only. It does not provide investment advice, recommendations, or portfolio guidance. Please verify details on the official source before making decisions.

## 8. Non-Functional Requirements & Constraints

| Category | Requirement |
|---|---|
| **Source integrity** | Public sources only. No app backend screenshots. No third-party blogs as sources. |
| **Privacy** | No PII accepted/stored: PAN, Aadhaar, account numbers, OTPs, emails, phone numbers. |
| **Safety** | No investment advice, recommendations, or opinionated portfolio guidance. |
| **Accuracy transparency** | Answers must be grounded in retrieved corpus content and include one citation. |
| **Response format** | Answers ≤ 3 sentences, plus citation and "Last updated from sources: ..." line. |
| **Scope control** | Only the 5 approved URLs may be used as corpus sources. |
| **Maintainability** | RAG stages must be explicitly separated in architecture and implementation phases. |

## 9. RAG Architecture

The system shall implement RAG with explicit, separated stages. Each stage is a distinct implementation phase/module.

### 9.1 Stage 1 — Loading

- **Responsibility:** Fetch and extract content from the 5 approved URLs only.
- **Inputs:** Approved URL list.
- **Outputs:** Raw/cleaned document content with source metadata (URL, page title, retrieval timestamp).
- **Rules:** No internal link crawling; no sources outside the approved list.

### 9.2 Stage 2 — Chunking

- **Responsibility:** Split loaded documents into retrievable chunks.
- **Strategy:** To be selected by the coding agent (e.g., fixed-size with overlap, semantic/structure-aware). The chosen strategy must be documented in implementation.
- **Outputs:** Chunks with metadata (source URL, page/section, chunk ID).

### 9.3 Stage 3 — Embedding

- **Responsibility:** Convert chunks into vector embeddings.
- **Model:** `all-MiniLM-L6-v2`.
- **Outputs:** Embedding vectors associated with chunk text and metadata.

### 9.4 Stage 4 — Retrieval

- **Responsibility:** Retrieve relevant chunks for a user query.
- **Vector DB:** ChromaDB.
- **Outputs:** Top-k relevant chunks with source metadata for generation.
- **Rules:** Retrieval must support citation traceability to the original source URL.

### 9.5 Stage 5 — Generation (Answering)

- **Responsibility:** Generate factual, grounded responses using retrieved context.
- **LLM:** `qwen/qwen3.8-27b` via Groq (`https://console.groq.com/keys`).
- **Outputs:** User-facing answer with one citation, ≤3 sentences, and last-updated line.
- **Rules:** Refuse advice/opinionated questions; no PII; no performance claims.

## 10. Technology Stack

| Component | Selection |
|---|---|
| **Embedding Model** | `all-MiniLM-L6-v2` |
| **Vector Database** | ChromaDB |
| **LLM** | `qwen/qwen3.8-27b` via Groq |
| **LLM Provider** | Groq API |
| **Chunking Strategy** | Agent-selected; documented during implementation |
| **Frontend** | Web UI (chat-style, Groww-professional look) |
| **Backend/API** | Lightweight API/service for RAG query handling (implementation choice) |

## 11. Example User Interactions

### 11.1 Factual Query — Expected

**User:** "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"

**Assistant:** "The expense ratio for HDFC Large Cap Fund Direct Growth is <value from source>. Source: [HDFC Large Cap Fund Direct Growth](https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth). Last updated from sources: <date>."

### 11.2 Advice Query — Refusal

**User:** "Should I buy HDFC Mid Cap Fund?"

**Assistant:** "I can only share factual information about mutual fund schemes and cannot provide investment advice or buy/sell recommendations. For educational information, please refer to [HDFC Mutual Fund on Groww](https://groww.in/mutual-funds/amc/hdfc-mutual-funds). Last updated from sources: <date>."

### 11.3 Performance Query — Refusal/Redirect

**User:** "Which fund gave better returns over 3 years?"

**Assistant:** "I cannot compute or compare returns or make performance claims. Please check the official scheme pages or factsheets for performance details. Source: [HDFC Mutual Fund on Groww](https://groww.in/mutual-funds/amc/hdfc-mutual-funds). Last updated from sources: <date>."

## 12. Acceptance Criteria

- [x] Corpus includes only the 5 approved URLs; no other sources are used.
- [x] RAG pipeline has explicit, identifiable Loading, Chunking, Embedding, and Retrieval stages.
- [x] Embeddings are generated using `all-MiniLM-L6-v2`.
- [x] Vectors are stored and queried using ChromaDB.
- [x] Responses are generated using `qwen/qwen3.8-27b` via Groq.
- [x] Factual queries return grounded answers with **one clear citation link**.
- [x] Answers are **≤ 3 sentences** and include `Last updated from sources: ...`.
- [x] Opinionated/advice queries receive a polite refusal with a facts-only message and relevant official/educational link.
- [x] Performance/return comparison requests are not computed; user is directed to official source/factsheet.
- [x] No PII is requested, accepted, or stored.
- [x] UI shows welcome line, 3 example questions, bottom input box, answer area on top, and disclaimer/facts-only note.
- [x] UI has a professional, Groww-appropriate appearance.

## 13. Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Source page structure/content changes | Retrieval/answers become stale or incorrect | Store retrieval timestamp; show "Last updated from sources"; keep loader maintainable. |
| LLM hallucination | Incorrect factual answer | Ground generation in retrieved chunks; require citation; constrain prompt to corpus-only. |
| Missing info in corpus | User gets incomplete answer | Respond with clear limitation and link to relevant approved source. |
| PII accidentally provided by user | Privacy/compliance risk | Detect/refuse PII; do not persist; include UI disclaimer. |
| Advice-seeking queries | Unsafe/inappropriate response | Intent/guardrail check; standardized refusal template with official link. |

## 14. Assumptions

- The approved Groww pages are publicly accessible during development and demo.
- Groq API access and key are available for `qwen/qwen3.8-27b`.
- The demo environment has internet access for initial source loading; runtime behavior can be documented as needed.
- "Download capital gains statement" answers should be grounded only if supported by approved corpus content; otherwise the assistant should clearly state the limitation and cite the closest relevant approved source.
