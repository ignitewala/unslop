// The only file that knows LinkedIn's markup. When LinkedIn changes its page
// and badges stop appearing, this is the file to fix.
//
// Two layouts are supported:
//
// 1. Server-driven feed (seen on /feed/foryou/, checked 2026-11-28).
//    Class names are generated (e.g. "ekfjq5") and change, so none are used.
//      post text:  span[data-testid="expandable-text-box"]. The full text is in
//                  the page even when collapsed; the "…more" button
//                  ([data-testid="expandable-text-button"]) sits inside it.
//      post root:  closest ancestor of the text that also contains
//                  button[aria-label^="Open control menu for post"].
//      post ID:    no stable attribute on every post. The activity URN only
//                  appears in [data-sdui-anchor-id*="urn:li:activity:"] on
//                  posts with a "X reacted to this" header, so the text's hash
//                  is used otherwise.
//      comments:   [componentkey*="urn:li:comment"], [id*="urn:li:comment"]
//
// 2. Classic feed (not re-checked): posts carry data-urn="urn:li:activity:…".

const SDUI_TEXT = '[data-testid="expandable-text-box"]';
const SDUI_MORE_BUTTON = '[data-testid="expandable-text-button"]';
const SDUI_POST_MENU = 'button[aria-label^="Open control menu for post"]';
const SDUI_ACTIVITY_ANCHOR = '[data-sdui-anchor-id*="urn:li:activity:"]';
const COMMENT_AREAS = '[componentkey*="urn:li:comment"], [id*="urn:li:comment"]';

const CLASSIC_POST = '[data-urn^="urn:li:activity:"], [data-id^="urn:li:activity:"]';
const CLASSIC_TEXT = [
  ".update-components-text",
  ".feed-shared-inline-show-more-text",
  ".feed-shared-update-v2__description",
  ".feed-shared-text",
];
const CLASSIC_EXCLUDED =
  ".update-components-mini-update-v2, .feed-shared-update-v2__reshared-content, " +
  ".comments-comments-list, .comments-comment-item, .comments-comment-entity";

const BLOCK_TAGS = new Set(["P", "DIV", "LI", "UL", "OL", "BR"]);

function isInComment(el) {
  return Boolean(el.closest(COMMENT_AREAS));
}

// Text of an element with line breaks kept and the "…more" button left out.
function readableText(el) {
  let out = "";
  const walk = (node) => {
    if (node.nodeType === Node.TEXT_NODE) {
      out += node.textContent;
      return;
    }
    if (node.nodeType !== Node.ELEMENT_NODE) return;
    if (node.matches(SDUI_MORE_BUTTON) || node.tagName === "BUTTON") return;
    if (BLOCK_TAGS.has(node.tagName)) out += "\n";
    node.childNodes.forEach(walk);
    if (BLOCK_TAGS.has(node.tagName) && node.tagName !== "BR") out += "\n";
  };
  walk(el);
  return out.replace(/[ \t]+\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim();
}

function sduiRootFor(textBox) {
  for (let el = textBox.parentElement; el && el !== document.body; el = el.parentElement) {
    const menus = el.querySelectorAll(SDUI_POST_MENU).length;
    // More than one menu means we climbed past this post into the feed list
    // (e.g. an ad with no menu of its own). Skip it rather than treat the
    // whole feed as one post.
    if (menus > 1) return null;
    if (menus === 1) return el;
  }
  return null;
}

// Top-level posts in either layout.
function findPosts(root) {
  const posts = new Set();
  for (const box of root.querySelectorAll(SDUI_TEXT)) {
    if (isInComment(box)) continue;
    const post = sduiRootFor(box);
    if (post) posts.add(post);
  }
  for (const el of root.querySelectorAll(CLASSIC_POST)) {
    if (!el.parentElement || !el.parentElement.closest(CLASSIC_POST)) posts.add(el);
  }
  // A reshared post can sit inside another; keep only the outermost.
  return [...posts].filter((el) => ![...posts].some((other) => other !== el && other.contains(el)));
}

// The post author's own text container: the first one in the post, which is
// the resharer's comment on a reshare, never a comment below the post.
function getTextContainer(el) {
  for (const box of el.querySelectorAll(SDUI_TEXT)) {
    if (!isInComment(box)) return box;
  }
  for (const selector of CLASSIC_TEXT) {
    for (const candidate of el.querySelectorAll(selector)) {
      const excluded = candidate.closest(CLASSIC_EXCLUDED);
      if (!excluded || !el.contains(excluded)) return candidate;
    }
  }
  return null;
}

function getPostText(el) {
  const container = getTextContainer(el);
  return container ? readableText(container) : "";
}

// 32-bit FNV-1a. Identical text gets an identical score, so caching by the
// text's hash is safe when LinkedIn gives no stable post ID.
function hashText(text) {
  let hash = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) {
    hash ^= text.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193);
  }
  return (hash >>> 0).toString(16);
}

function getPostId(el) {
  const classic = el.getAttribute("data-urn") || el.getAttribute("data-id");
  if (classic) return classic;
  const anchor = el.querySelector(SDUI_ACTIVITY_ANCHOR);
  const urn = anchor && anchor.getAttribute("data-sdui-anchor-id").match(/urn:li:activity:\d+/);
  if (urn) return urn[0];
  const text = getPostText(el);
  return text ? `text:${hashText(text)}:${text.length}` : "";
}

// The badge goes on its own line just above the post text, or at the top of
// the post when there is no text.
function getBadgeAnchor(el) {
  const container = getTextContainer(el);
  if (container) return container.closest("p") || container;
  return el.firstElementChild || el;
}

function isFeedPage(location) {
  return location.pathname.startsWith("/feed");
}
