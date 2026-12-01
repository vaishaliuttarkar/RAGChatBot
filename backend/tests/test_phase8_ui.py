"""Phase 8 tests for the static chat UI and its backend serving."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app import app
from backend.config import PROJECT_ROOT

FRONTEND_DIR = PROJECT_ROOT / "frontend"


def make_client() -> TestClient:
    return TestClient(app, client=("127.0.0.1", 51234))


def read_asset(name: str) -> str:
    return (FRONTEND_DIR / name).read_text(encoding="utf-8")


def test_index_is_served_with_required_elements() -> None:
    response = make_client().get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    html = response.text
    assert "Mutual Fund FAQ Assistant" in html
    assert "Facts-only. No investment advice." in html
    assert "Hello there" in html
    assert "This assistant provides factual information from selected official public sources only." in html
    assert "does not provide investment advice, recommendations, or portfolio guidance" in html
    assert len(re.findall(r"data-question=", html)) >= 3
    assert 'id="chat-form"' in html
    assert 'id="question"' in html
    assert 'id="input-error"' in html
    assert "welcome-card" in html


def test_static_assets_are_served() -> None:
    client = make_client()

    css = client.get("/static/styles.css")
    js = client.get("/static/app.js")

    assert css.status_code == 200
    assert css.headers["content-type"].startswith("text/css")
    assert js.status_code == 200
    assert "javascript" in js.headers["content-type"]


def test_example_questions_are_specific_and_clickable() -> None:
    html = read_asset("index.html")
    examples = re.findall(r'data-question="([^"]+)"', html)

    assert len(examples) == 3
    assert any("expense ratio of HDFC Large Cap Fund" in item for item in examples)
    assert any("minimum SIP for HDFC ELSS" in item for item in examples)
    assert any("exit load for HDFC Mid Cap Fund" in item for item in examples)


def test_frontend_wires_api_citation_and_freshness() -> None:
    script = read_asset("app.js")

    assert "/api/chat" in script
    assert "JSON.stringify({ question: trimmed })" in script
    assert "target = \"_blank\"" in script
    assert 'rel = "noopener noreferrer"' in script
    assert "Source: ${citation.title" in script
    assert "Last updated from sources:" in script
    assert "data.freshness_line" in script
    assert "refusal_injection: \"Instructions ignored\"" in script
    assert "clarification_needed: \"Please specify a scheme\"" in script


def test_frontend_handles_loading_error_and_empty_states() -> None:
    script = read_asset("app.js")

    assert "addTypingIndicator" in script and "removeTypingIndicator" in script
    assert "isError: true" in script
    assert "Please enter a question." in script
    assert "setBusy(true)" in script and "setBusy(false)" in script
    assert "AbortError" in script


def test_frontend_files_exist() -> None:
    assert (FRONTEND_DIR / "index.html").is_file()
    assert (FRONTEND_DIR / "styles.css").is_file()
    assert (FRONTEND_DIR / "app.js").is_file()


def test_no_secrets_or_external_asset_links_in_frontend() -> None:
    sources = [read_asset("index.html"), read_asset("styles.css"), read_asset("app.js")]

    for source in sources:
        assert "gsk_" not in source
        assert "GROQ_API_KEY" not in source
    html = sources[0]
    assert "<script src=\"http" not in html
    assert "rel=\"stylesheet\" href=\"http" not in html
