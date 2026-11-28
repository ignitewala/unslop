// Finds LinkedIn posts, waits until one has been read for a moment, and asks
// the local server (through the service worker) how likely it is AI-written.

const results = new Map(); // post ID -> {band, p_ai, words, tokens, model, revision}
const dwellTimers = new Map(); // post element -> timeout ID
const stats = {
  found: 0,
  scored: 0,
  pending: 0,
  skipped: { too_short: 0, not_english: 0, offline: 0, error: 0 },
};

let queue = []; // [{id, text, el}]
let flushTimer = null;
let inFlight = false;
// The popup's "Check for slop" switch, saved in chrome.storage.local.
let slopCheck = UNSLOP_CONFIG.slopCheckDefault;
// Bumped when the switch changes, so replies to older requests are ignored.
let generation = 0;

const visibility = new IntersectionObserver(onVisibilityChange, {
  threshold: UNSLOP_CONFIG.visibleRatio,
});

function onVisibilityChange(entries) {
  for (const entry of entries) {
    const el = entry.target;
    if (entry.isIntersecting) {
      if (!dwellTimers.has(el)) {
        dwellTimers.set(
          el,
          setTimeout(() => {
            dwellTimers.delete(el);
            enqueue(el);
          }, UNSLOP_CONFIG.dwellMs),
        );
      }
    } else if (dwellTimers.has(el)) {
      clearTimeout(dwellTimers.get(el));
      dwellTimers.delete(el);
    }
  }
}

function registerPosts() {
  for (const el of findPosts(document)) {
    const id = getPostId(el);
    if (!id) continue;
    if (el.dataset.unslopId === id) {
      // LinkedIn re-renders posts and can drop the badge we inserted.
      if (results.has(id) && !el.querySelector("[data-unslop-row]")) {
        renderBadge(el, results.get(id).band, results.get(id));
      }
      continue;
    }
    // LinkedIn can reuse an element for a different post.
    if (el.dataset.unslopId) removeBadge(el);
    else stats.found += 1;
    el.dataset.unslopId = id;
    if (results.has(id)) {
      renderBadge(el, results.get(id).band, results.get(id));
    } else {
      visibility.observe(el);
    }
  }
}

async function isEnglish(text) {
  try {
    const detected = await chrome.i18n.detectLanguage(text);
    const top = detected && detected.languages && detected.languages[0];
    // No answer: let the server decide rather than hiding the post.
    return !top || top.language.startsWith("en");
  } catch {
    return true;
  }
}

async function enqueue(el) {
  const id = el.dataset.unslopId;
  if (!id || !el.isConnected) return;
  if (results.has(id)) {
    renderBadge(el, results.get(id).band, results.get(id));
    return;
  }
  if (queue.some((item) => item.id === id) || el.dataset.unslopState === "pending") return;

  const text = getPostText(el);
  if (!text) {
    setFinal(el, id, { band: "too_short", words: 0 });
    stats.skipped.too_short += 1;
    return;
  }
  if (!(await isEnglish(text))) {
    setFinal(el, id, { band: "not_english" });
    stats.skipped.not_english += 1;
    return;
  }

  el.dataset.unslopState = "pending";
  renderBadge(el, "pending");
  stats.pending += 1;
  queue.push({ id, text, el });
  scheduleFlush();
}

function setFinal(el, id, result) {
  results.set(id, result);
  el.dataset.unslopState = "done";
  visibility.unobserve(el);
  renderBadge(el, result.band, result);
}

function scheduleFlush() {
  if (inFlight) return;
  if (queue.length >= UNSLOP_CONFIG.batchSize) {
    flush();
  } else if (!flushTimer) {
    flushTimer = setTimeout(flush, UNSLOP_CONFIG.flushMs);
  }
}

function flush() {
  clearTimeout(flushTimer);
  flushTimer = null;
  if (inFlight || queue.length === 0) return;

  const batch = queue.splice(0, UNSLOP_CONFIG.batchSize);
  const sentGeneration = generation;
  inFlight = true;
  chrome.runtime.sendMessage(
    { type: "score", items: batch.map(({ id, text }) => ({ id, text })), slop: slopCheck },
    (response) => {
      inFlight = false;
      if (sentGeneration !== generation) {
        // The switch changed while this batch was out; its posts were reset.
        if (queue.length > 0) scheduleFlush();
        return;
      }
      stats.pending -= batch.length;
      // lastError: the extension was reloaded or the service worker failed.
      const failed = chrome.runtime.lastError || !response || response.error;
      if (failed) {
        const state = response && response.error === "offline" ? "offline" : "error";
        for (const { el } of batch) {
          // Not cached, so the post is retried when it next comes into view.
          el.dataset.unslopState = state;
          renderBadge(el, state);
          stats.skipped[state] += 1;
        }
      } else {
        for (const item of batch) {
          const result = response.results[item.id];
          if (!result) continue;
          const full = { ...result, model: response.model, revision: response.revision };
          if (result.band === "too_short") stats.skipped.too_short += 1;
          else stats.scored += 1;
          setFinal(item.el, item.id, full);
        }
      }
      if (queue.length > 0) scheduleFlush();
    },
  );
}

let scanTimer = null;
const mutations = new MutationObserver(() => {
  if (scanTimer) return;
  scanTimer = setTimeout(() => {
    scanTimer = null;
    registerPosts();
  }, 200);
});

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message && message.type === "stats") {
    sendResponse({ ...stats, isFeedPage: isFeedPage(window.location) });
  }
});

// Forget every result and score visible posts again, e.g. after the slop
// switch changes. Re-observing a post makes the IntersectionObserver report
// it again, which restarts its dwell timer.
function rescoreAll() {
  generation += 1;
  results.clear();
  queue = [];
  clearTimeout(flushTimer);
  flushTimer = null;
  stats.scored = 0;
  stats.pending = 0;
  for (const reason of Object.keys(stats.skipped)) stats.skipped[reason] = 0;
  for (const el of document.querySelectorAll("[data-unslop-id]")) {
    clearTimeout(dwellTimers.get(el));
    dwellTimers.delete(el);
    removeBadge(el);
    delete el.dataset.unslopState;
    visibility.unobserve(el);
    visibility.observe(el);
  }
}

chrome.storage.onChanged.addListener((changes, area) => {
  if (area !== "local" || !("slopCheck" in changes)) return;
  slopCheck = Boolean(changes.slopCheck.newValue);
  rescoreAll();
});

chrome.storage.local
  .get({ slopCheck: UNSLOP_CONFIG.slopCheckDefault })
  .catch(() => ({ slopCheck: UNSLOP_CONFIG.slopCheckDefault }))
  .then((saved) => {
    slopCheck = Boolean(saved.slopCheck);
    registerPosts();
    mutations.observe(document.body, { childList: true, subtree: true });
  });
