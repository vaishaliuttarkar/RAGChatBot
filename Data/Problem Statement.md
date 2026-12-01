# Problem Statement — Mutual Fund FAQ Assistant (RAG Demo)

We are picking **Groww app** (https://groww.in/) for this project.

**AMC:** HDFC Mutual Fund

We are building a small FAQ assistant that answers facts about mutual fund schemes — e.g., expense ratio, exit load, minimum SIP, lock-in (ELSS), riskometer, benchmark, and how to download statements — using only official public pages. Every answer must include one source link. No advice.

## Who this helps

- Retail users comparing schemes
- Support/content teams answering repetitive mutual fund questions

## What you must build

### 1. Scope your corpus

Pick one AMC (HDFC Mutual Fund) and 3–5 schemes under it (e.g., one large-cap, one flexi-cap, one ELSS).

| # | Page | URL |
|---|------|-----|
| 1 | AMC overview — HDFC Mutual Fund | https://groww.in/mutual-funds/amc/hdfc-mutual-funds |
| 2 | Large Cap — HDFC Large Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| 3 | Flexi Cap — HDFC Flexi Cap Direct Plan Growth | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| 4 | ELSS — HDFC ELSS Tax Saver Fund Direct Plan Growth | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| 5 | Mid Cap — HDFC Mid Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |

**Note:** Do not scrape internal links or pages. Use only the pages listed above.

### 2. FAQ assistant (working prototype)

- Answers factual queries only (e.g., "Expense ratio of ...?", "ELSS lock-in?", "Minimum SIP?", "Exit load?", "Riskometer/benchmark?", "How to download capital-gains statement?").
- Shows one clear citation link in every answer.
- Refuses opinionated/portfolio questions (e.g., "Should I buy/sell?") with a polite, facts-only message and a relevant educational link.
- Beautiful UI: welcome line + 3 example questions and a note: "Facts-only. No investment advice."
- UI will look like a professional UI that Groww could use. Layout similar to Claude/ChatGPT: question input box at the bottom, answers on top.
- Disclaimer snippet used in the UI (facts-only, no advice).

## Key constraints

- **Public sources only.** No screenshots of app back-end; no third-party blogs as sources.
- **No PII.** Do not accept/store PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers.
- **No performance claims.** Don't compute/compare returns; link to the official factsheet if asked.
- **Clarity & transparency.** Keep answers to ≤3 sentences; add "Last updated from sources: ".

## Notes to LLM agent for the project

This is for a demo project. We want an architecture in which each stage of RAG is explicitly mentioned — **Loading, Chunking, Embedding, Retrieval**. Each stage will be a different implementation phase.

- **Chunking strategy:** coding agent can choose
- **Embedding model:** all-MiniLM-L6-v2
- **Vector DB:** ChromaDB
- **LLM model:** qwen/qwen3.8-27b via Groq (https://console.groq.com/keys)
