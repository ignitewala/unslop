function show(id, visible = true) {
  document.getElementById(id).hidden = !visible;
}

function setText(id, text) {
  document.getElementById(id).textContent = text;
}

let minWords = 50; // replaced by the server's value once /health answers

function countWords(text) {
  const trimmed = text.trim();
  return trimmed ? trimmed.split(/\s+/).length : 0;
}

function showDraftResult(state, detail) {
  const badge = document.getElementById("draft-badge");
  badge.className = `unslop-badge unslop-${state}`;
  badge.textContent = BADGE_LABELS[state] || state;
  setText("draft-detail", detail);
  show("draft-result");
}

function updateDraftCount() {
  const words = countWords(document.getElementById("draft").value);
  const short = words < minWords;
  setText("draft-count", short ? `${words} words · needs ${minWords}+` : `${words} words`);
  document.getElementById("draft-check").disabled = words === 0;
}

function checkDraft() {
  const text = document.getElementById("draft").value.trim();
  if (!text) return;
  const button = document.getElementById("draft-check");
  button.disabled = true;
  showDraftResult("pending", "Scoring on the local server…");

  chrome.runtime.sendMessage({ type: "score", items: [{ id: "draft", text }] }, (reply) => {
    button.disabled = false;
    if (chrome.runtime.lastError || !reply || reply.error) {
      const offline = reply && reply.error === "offline";
      showDraftResult(
        offline ? "offline" : "error",
        offline
          ? "Can't reach the server. Start it with the command below."
          : `The server returned an error${reply && reply.status ? ` (HTTP ${reply.status})` : ""}.`,
      );
      if (offline) show("start-command");
      return;
    }
    const result = reply.results.draft;
    if (result.band === "too_short") {
      showDraftResult(
        "too_short",
        `${result.words} words. The detector needs at least ${minWords} words to give a useful estimate.`,
      );
      return;
    }
    showDraftResult(
      result.band,
      `AI probability ${result.p_ai.toFixed(2)} · ${result.words} words · ${result.tokens} tokens. ` +
        "This is how Unslop would label the post in the feed. An estimate, not proof.",
    );
  });
}

const draft = document.getElementById("draft");
draft.addEventListener("input", updateDraftCount);
draft.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) checkDraft();
});
document.getElementById("draft-check").addEventListener("click", checkDraft);
updateDraftCount();
draft.focus();

function loadServerStatus() {
  chrome.runtime.sendMessage({ type: "health" }, (reply) => {
    if (chrome.runtime.lastError || !reply || reply.error) {
      const reason =
        reply && reply.error === "http" ? ` (HTTP ${reply.status})` : "";
      setText("server-status", `Server: not reachable${reason}. Start it with:`);
      document.getElementById("server-status").className = "warning";
      show("start-command");
      return;
    }
    minWords = reply.min_words;
    updateDraftCount();
    setText("server-status", "Server: connected");
    document.getElementById("server-status").className = "ok";
    setText(
      "server-details",
      `${reply.model}@${String(reply.revision).slice(0, 7)} on ${reply.device} · ` +
        `bands <${reply.bands.human_below} / ≥${reply.bands.ai_at_or_above} · ` +
        `min ${reply.min_words} words`,
    );
  });
}

async function loadPageStats() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || tab.id === undefined) {
    setText("page-status", "Open linkedin.com/feed");
    return;
  }
  chrome.tabs.sendMessage(tab.id, { type: "stats" }, (stats) => {
    // No content script answered: this tab isn't LinkedIn.
    if (chrome.runtime.lastError || !stats) {
      setText("page-status", "Open linkedin.com/feed");
      return;
    }
    show("page-status", false);
    show("page-stats");
    setText("stat-found", stats.found);
    setText("stat-scored", stats.scored);
    setText("stat-pending", stats.pending);
    for (const reason of Object.keys(stats.skipped)) {
      setText(`stat-${reason}`, stats.skipped[reason]);
    }
    show("selector-warning", stats.isFeedPage && stats.found === 0);
  });
}

loadServerStatus();
loadPageStats();
