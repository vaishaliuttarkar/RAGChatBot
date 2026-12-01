/* Phase 8: chat UI behaviour. No build step or external dependencies. */

(() => {
  "use strict";

  const form = document.getElementById("chat-form");
  const input = document.getElementById("question");
  const sendButton = document.getElementById("send");
  const messagesEl = document.getElementById("messages");
  const chatEl = document.getElementById("chat");
  const errorEl = document.getElementById("input-error");
  const apiBaseInput = document.getElementById("api-base");
  const exampleButtons = document.querySelectorAll("[data-question]");

  const defaultBase =
    location.protocol === "http:" || location.protocol === "https:"
      ? location.origin
      : "http://localhost:8000";

  apiBaseInput.value = defaultBase;

  const BADGES = {
    factual: "",
    refusal_advice: "Facts only",
    refusal_performance: "No performance claims",
    refusal_pii: "No personal information",
    refusal_injection: "Instructions ignored",
    clarification_needed: "Please specify a scheme",
    not_found: "Not in approved sources",
    validation_fallback: "Answer withheld",
    empty_query: "Empty question",
  };

  let busy = false;

  function apiBase() {
    return apiBaseInput.value.trim().replace(/\/+$/, "") || defaultBase;
  }

  function node(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined && text !== null) element.textContent = String(text);
    return element;
  }

  function safeUrl(value) {
    if (!value) return "";
    try {
      const parsed = new URL(String(value), location.href);
      return parsed.protocol === "http:" || parsed.protocol === "https:" ? parsed.href : "";
    } catch (_error) {
      return "";
    }
  }

  function scrollToBottom() {
    chatEl.scrollTop = chatEl.scrollHeight;
  }

  function resizeInput() {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 140) + "px";
  }

  function showInputError(message) {
    errorEl.textContent = message || "";
    errorEl.hidden = !message;
  }

  function setBusy(value) {
    busy = value;
    input.disabled = value;
    sendButton.disabled = value;
  }

  function addMessage(options) {
    const { role, text, citation, freshness, type, isError } = options;
    const wrapper = node("div", `message from-${role}`);
    const bubble = node("div", isError ? "bubble is-error" : "bubble");

    bubble.appendChild(node("p", "answer", text));

    if (!isError && role === "assistant" && type && BADGES[type]) {
      bubble.appendChild(node("span", "badge", BADGES[type]));
    }

    if (!isError && citation) {
      const href = safeUrl(citation.url);
      if (href) {
        const link = node("a", "citation", `Source: ${citation.title || "Approved Groww page"}`);
        link.href = href;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        bubble.appendChild(link);
      }
    }

    if (!isError && freshness) {
      bubble.appendChild(node("p", "freshness", freshness));
    }

    wrapper.appendChild(bubble);
    messagesEl.appendChild(wrapper);
    scrollToBottom();
  }

  function addTypingIndicator() {
    const wrapper = node("div", "message from-assistant");
    wrapper.id = "typing-indicator";
    const bubble = node("div", "bubble typing");
    bubble.setAttribute("aria-label", "Assistant is thinking");
    for (let i = 0; i < 3; i += 1) bubble.appendChild(node("span", "dot"));
    wrapper.appendChild(bubble);
    messagesEl.appendChild(wrapper);
    scrollToBottom();
  }

  function removeTypingIndicator() {
    const indicator = document.getElementById("typing-indicator");
    if (indicator) indicator.remove();
  }

  async function ask(question) {
    if (busy) return;

    const trimmed = String(question || "").trim();
    if (!trimmed) {
      showInputError("Please enter a question.");
      input.focus();
      return;
    }

    showInputError("");
    addMessage({ role: "user", text: trimmed });

    input.value = "";
    resizeInput();
    setBusy(true);
    addTypingIndicator();

    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 60000);

    try {
      const response = await fetch(`${apiBase()}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: trimmed }),
        signal: controller.signal,
      });

      if (!response.ok) {
        let detail = `Request failed (${response.status}).`;
        try {
          const payload = await response.json();
          if (payload && typeof payload.detail === "string") detail = payload.detail;
        } catch (_parseError) {
          /* Keep the generic status message. */
        }
        throw new Error(detail);
      }

      const data = await response.json();
      const freshness =
        data.freshness_line ||
        (data.last_updated_from_sources
          ? `Last updated from sources: ${data.last_updated_from_sources}`
          : "");

      addMessage({
        role: "assistant",
        text: data.answer || "",
        citation: data.citation,
        freshness,
        type: data.type,
      });
    } catch (error) {
      const timedOut = error && error.name === "AbortError";
      const detail = timedOut ? "The request timed out." : error && error.message ? error.message : "";
      addMessage({
        role: "assistant",
        isError: true,
        text: `Unable to get an answer right now. ${detail} Please check that the backend is running.`,
      });
    } finally {
      clearTimeout(timeoutId);
      removeTypingIndicator();
      setBusy(false);
      input.focus();
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    ask(input.value);
  });

  input.addEventListener("input", () => {
    resizeInput();
    if (!errorEl.hidden) showInputError("");
  });

  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      form.requestSubmit();
    }
  });

  exampleButtons.forEach((button) => {
    button.addEventListener("click", () => {
      input.value = button.dataset.question || "";
      resizeInput();
      ask(input.value);
    });
  });

  resizeInput();
})();
