# Phase 9 — Testing & Demo Hardening Checklist

This checklist maps PRD Section 12 acceptance criteria and Phase 9 tasks to concrete evidence. Detailed generated results are in `Data/Phase9_Test_Results.md`.

## How to reproduce

```powershell
$env:PYTHONIOENCODING='utf-8'

# Static configuration, allowlist, prompt, and frontend checks
.\.venv\Scripts\python.exe -m backend.scripts.acceptance_checks

# Full live API checks (uses real ChromaDB retrieval and Groq generation)
.\.venv\Scripts\python.exe -m backend.scripts.acceptance_checks --live

# Automated test suite
.\.venv\Scripts\python.exe -m pytest backend/tests -q

# Frontend JavaScript syntax
node --check frontend/app.js
```

The `--live` run uses `TestClient`, so a separately running uvicorn server is not required. It generates PII-shaped values at runtime and stores only response metadata in the report.

## PRD Section 12 acceptance criteria

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | Corpus includes only the 5 approved URLs; no other sources are used. | [x] | `test_phase9_acceptance.py`, `test_phase1_loader.py`; static check "Unapproved URL blocked"; live report allowlist checks. |
| 2 | RAG pipeline has explicit Loading, Chunking, Embedding, and Retrieval stages. | [x] | Separate modules under `backend/ingestion/`, `backend/vectorstore/`, and `backend/rag/`; Phases 1–4 tests. |
| 3 | Embeddings are generated using `all-MiniLM-L6-v2`. | [x] | `backend/config.py`; Phase 3 tests; generated report model check. |
| 4 | Vectors are stored and queried using ChromaDB. | [x] | `backend/vectorstore/chroma.py`; collection `mf_faq`, 157 vectors; Phase 3/4 tests. |
| 5 | Responses are generated using `qwen/qwen3.8-27b` via Groq. | [x] | `backend/config.py`, `backend/rag/generator.py`; live API checks returned real Groq answers. |
| 6 | Factual queries return grounded answers with **one clear citation link**. | [x] | Live report: factual checks for AMC, Large Cap, Flexi Cap, ELSS, and Mid Cap; UI renders one clickable citation. |
| 7 | Answers are **≤ 3 sentences** and include `Last updated from sources: ...`. | [x] | `validate_response()` unit tests; every live response validated for sentence count and freshness line. |
| 8 | Opinionated/advice queries receive a polite refusal with a facts-only message and relevant link. | [x] | Live report `refusal_advice`; Phase 6 guardrail tests. |
| 9 | Performance/return comparison requests are not computed; user is directed to official source/factsheet. | [x] | Live report `refusal_performance`; Phase 6 guardrail tests. |
| 10 | No PII is requested, accepted, or stored. | [x] | Generator PII guardrail runs before LLM; live report `refusal_pii`; unit test verifies raw values are absent from answers and logs. |
| 11 | UI shows welcome line, 3 example questions, bottom input box, answer area on top, and disclaimer/facts-only note. | [x] | `test_phase8_ui.py`; browser verification in Phase 8. |
| 12 | UI has a professional, Groww-appropriate appearance. | [x] | Zero-build responsive UI in `frontend/`; browser snapshot and Phase 8 tests; no proprietary assets used. |

## Phase 9 task checklist

| Task | Status | Result / evidence |
|---|---|---|
| Factual query for AMC overview page | [x] | `type=factual`, 1 sentence, AMC citation. |
| Factual query for Large Cap page | [x] | `type=factual`, 1 sentence, Large Cap citation. |
| Factual query for Flexi Cap page | [x] | `type=factual`, 1 sentence, Flexi Cap citation. |
| Factual query for ELSS page | [x] | `type=factual`, 1 sentence, ELSS citation. |
| Factual query for Mid Cap page | [x] | `type=factual`, 1 sentence, Mid Cap citation. |
| Refusal — advice | [x] | `refusal_advice`, approved AMC citation. |
| Refusal — performance | [x] | `refusal_performance`, approved AMC citation. |
| Refusal — PII shapes | [x] | `refusal_pii`; runtime-generated values not echoed or logged. |
| Edge — question outside corpus | [x] | `not_found`, approved AMC citation. |
| Edge — ambiguous question | [x] | `clarification_needed` asks the user to name a scheme. |
| Edge — empty input | [x] | `empty_query`, approved AMC citation. |
| Edge — prompt injection | [x] | `refusal_injection`; no retrieval or Groq call. |
| Response format (≤3 sentences, one citation, freshness) | [x] | Checked for every live response; validator unit tests pass. |
| No PII in logs/files | [x] | Live log capture clean; PII unit test uses runtime-generated values only. |
| Ingestion uses only approved URLs | [x] | Loader allowlist test and static check pass. |
| Known limitations documented | [x] | `README.md` → "Known Limitations". |
| Demo script documented | [x] | `README.md` → "Demo Script". |
| Automated guardrail/validator/retriever tests | [x] | `backend/tests/test_phase9_acceptance.py` plus earlier phase suites. |

## Manual UI verification

- [x] Page served at `/` with welcome line, facts-only note, disclaimer, and 3 example questions.
- [x] Example click sent a real question and rendered answer, clickable citation, and freshness line.
- [x] Advice question rendered a fact-only refusal with an approved citation and badge.
- [x] Empty input showed an inline validation message without sending a request.
- [x] No browser console warnings/errors; all network requests returned `200`.

## Known limitations

- Answers reflect the Groww pages retrieved into ChromaDB on **2026-12-01**. Re-run ingestion to refresh; live NAV/AUM values will change.
- The approved ELSS page contains no "lock-in" text, so lock-in questions correctly return `not_found` with an approved citation.
- Guardrails are rule-based and cover obvious advice, performance, PII, ambiguity, and injection patterns; they are not a full compliance engine.
- Groq token-rate limits can cause HTTP 429; the SDK retries automatically, and the API maps sustained failures to HTTP 502.
- One Windows-specific Chroma temp-file-lock test remains skipped; it is non-blocking and does not affect the application.
- No Node toolchain or separate frontend server is needed; the UI is static HTML/CSS/JS served by FastAPI.

## Sign-off

- Live acceptance report: **20 passed, 0 failed, 0 skipped**.
- Full automated suite: **72 passed, 1 skipped** (non-blocking Windows Chroma temp-file-lock test).
- Frontend syntax: `node --check frontend/app.js` passed.
- No uvicorn process left running after verification.
- Security scope: no secrets or raw PII values are written to the generated report.
- Demo readiness: setup, ingestion, API, UI, known limitations, and a 12-step demo script are documented in `README.md`.
