// Makes every call to the local server. The content script can't: its
// requests count as coming from linkedin.com, so Chrome's Private Network
// Access rules and CORS would block them. host_permissions in manifest.json
// let this service worker reach 127.0.0.1:8765 directly.
//
// No state is kept here: Chrome can stop the service worker at any time.

importScripts("config.js");

async function callServer(path, options) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), UNSLOP_CONFIG.requestTimeoutMs);
  try {
    const response = await fetch(`${UNSLOP_CONFIG.serverUrl}${path}`, {
      ...options,
      signal: controller.signal,
    });
    if (!response.ok) return { error: "http", status: response.status };
    return { ok: true, body: await response.json() };
  } catch {
    // Connection refused, or the timeout fired.
    return { error: "offline" };
  } finally {
    clearTimeout(timer);
  }
}

async function score(items, slop) {
  const reply = await callServer("/score", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ texts: items.map((item) => item.text), slop: Boolean(slop) }),
  });
  if (!reply.ok) return reply;
  // The server keeps request order; map results back to post IDs.
  const results = {};
  items.forEach((item, index) => {
    results[item.id] = reply.body.results[index];
  });
  return { results, model: reply.body.model, revision: reply.body.revision };
}

async function health() {
  const reply = await callServer("/health", { method: "GET" });
  return reply.ok ? reply.body : reply;
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (!message) return;
  if (message.type === "score") {
    score(message.items, message.slop).then(sendResponse);
    return true; // keep the channel open for the async reply
  }
  if (message.type === "health") {
    health().then(sendResponse);
    return true;
  }
});
