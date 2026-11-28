// Shared by the content scripts (listed first in manifest.json), the
// service worker (importScripts) and the popup (<script>).
// Band cut-offs live on the server in server/config.py, not here.
const UNSLOP_CONFIG = Object.freeze({
  serverUrl: "http://127.0.0.1:8765",
  dwellMs: 1000, // a post must stay on screen this long before it is scored
  visibleRatio: 0.5, // ...with at least this share of it visible
  batchSize: 8,
  flushMs: 300,
  requestTimeoutMs: 10000,
  // "Check for slop" is on until the user turns it off in the popup.
  slopCheckDefault: true,
});
