// Draws one badge per post. Uses textContent only, never innerHTML, so post
// text can never inject markup.

const BADGE_LABELS = Object.freeze({
  likely_human: "Likely human",
  unclear: "Unclear",
  likely_ai: "Likely AI",
  too_short: "Too short",
  not_english: "Not English",
  pending: "Checking…",
  offline: "Unslop offline",
  error: "Unslop error",
});

const BADGE_REASONS = Object.freeze({
  too_short: "Too short to judge reliably",
  not_english: "The detector was trained on English text only",
  pending: "Waiting for the local server",
  offline: "Can't reach the Unslop server at 127.0.0.1:8765. Is it running?",
  error: "The Unslop server returned an error",
});

function badgeTooltip(state, details) {
  const parts = [];
  if (details && typeof details.p_ai === "number") {
    parts.push(`AI probability ${details.p_ai.toFixed(2)}`);
  }
  if (details && typeof details.words === "number") parts.push(`${details.words} words`);
  if (details && typeof details.tokens === "number") parts.push(`${details.tokens} tokens`);
  if (details && details.model) {
    const rev = details.revision ? `@${details.revision.slice(0, 7)}` : "";
    parts.push(`${details.model}${rev}`);
  }
  if (parts.length === 0 || BADGE_REASONS[state]) {
    parts.unshift(BADGE_REASONS[state] || "");
  }
  parts.push("An estimate, not proof");
  return parts.filter(Boolean).join(" · ");
}

function renderBadge(postEl, state, details) {
  let row = postEl.querySelector(":scope [data-unslop-row]");
  if (!row) {
    row = document.createElement("div");
    row.className = "unslop-row";
    row.setAttribute("data-unslop-row", "");
    const badge = document.createElement("span");
    badge.setAttribute("data-unslop", "");
    row.appendChild(badge);
    const anchor = getBadgeAnchor(postEl);
    if (anchor === postEl) postEl.prepend(row);
    else anchor.before(row);
  }
  const badge = row.firstElementChild;
  badge.className = `unslop-badge unslop-${state}`;
  badge.textContent = BADGE_LABELS[state] || state;
  badge.title = badgeTooltip(state, details);
}

function removeBadge(postEl) {
  const row = postEl.querySelector(":scope [data-unslop-row]");
  if (row) row.remove();
}
