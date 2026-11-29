# Unslop: Local AI-Authorship Badges for LinkedIn

*   **Author:** sujoyIITJ
*   **Status:** Proposed
*   **Date:** 2026-11-28

--------------------------------------------------------------------------------

## Overview

Unslop is a Chrome extension (Manifest V3) that adds a small badge to each LinkedIn feed post estimating whether a machine wrote the text. The estimate comes from a ModernBERT-based detector (`rasbt/ai-text-detector-modernbert`) that runs in a small FastAPI server on the user's own computer, at `127.0.0.1`. The extension sends post text only to that local server, so nothing leaves the machine.

The project is free and open source, for a small group who install it themselves from GitHub. Version 1 covers four pieces:

*   the local server
*   the extension
*   a script to measure accuracy on posts you label by hand
*   setup instructions

## The Problem

AI-written posts are now common in LinkedIn feeds. Readers who want to know whether a person wrote what they're reading have no quick way to tell, short of judging each post by gut feel.

Existing extensions each fall short in one of three ways:

*   **Pattern rules** (em-dashes, stock phrases): these flag a writing style, not who wrote the post.
*   **Paid cloud detectors** (GPTZero, Pangram): these cost money and send every post a reader scrolls past to a third party.
*   **The one in-browser model extension** (HumanSignal): a 199 MB install with 3 users and no published accuracy.

None of them publishes a measured error rate on LinkedIn posts.

The detector has limits of its own:

*   Its reported 99.71% accuracy was measured on its own validation data, not on LinkedIn posts.
*   AI-text detectors are least reliable on short text that a person has edited, which describes most LinkedIn posts.

A badge that shows a confident percentage will therefore mislead people and can amount to a false accusation against a real person. The design has to show uncertainty openly and make the error rate measurable.

**Proposed solution:** a local Python server that wraps the existing scoring logic in `ai-detector.py` (model folder, temperature setting, label order) behind one HTTP endpoint. The extension reads posts as they appear on screen, sends their text to the server through its background service worker, and shows a three-band badge: *likely human / unclear / likely AI*. Posts that are too short, and states such as server offline, get their own labels. An evaluation script reports how often the detector wrongly flags human-written posts, so the band cut-offs can be set from data rather than guessed.

## Goals

1.  **A local scoring server.** `POST /score` accepts a list of post texts and returns, for each one, the probability that AI wrote it, plus the model name. It must give the same scores as `ai-detector.py` for the same text: same temperature, same truncation length, same label order.
2.  **Post text stays on the device.** The server listens only on `127.0.0.1` and rejects any request whose `Origin` header isn't the extension's own `chrome-extension://<id>`. The extension makes no other network calls.
3.  **A three-band badge on each scorable feed post:**
    *   *likely human*, *unclear*, or *likely AI*
    *   *too short* for posts under a word minimum (default 50 words)
    *   *not English* when Chrome's built-in language detection doesn't report English
    *   *pending* while a post waits to be scored
    *   *offline* when the server can't be reached
    *   *error* when the server returns a failure

    The band cut-offs and the word minimum live in one config object. A tooltip shows the raw probability, the word count and the model name.
4.  **Light on the browser:**
    *   Score a post only once it has been on screen for about 1 second.
    *   Score each post at most once per page load, keyed by LinkedIn's post ID (`urn:li:activity:…`).
    *   Send posts to the server in small batches, never all at once.
5.  **Breakage is visible.**
    *   All LinkedIn page selectors live in one file.
    *   If the extension finds no posts on a feed page, the popup says so; it doesn't fail silently.
    *   The popup also shows the server's status and counts of posts seen, scored and skipped.
6.  **Measurable accuracy.** `scripts/evaluate.py` scores a JSONL file of hand-labelled posts using the same scoring code as the server. It reports:
    *   the false-positive rate (human posts flagged as AI) and how many AI posts were caught, each with a 95% confidence interval
    *   the share of posts that land in each band
7.  **Setup in under 15 minutes,** following the README: install Python dependencies, download the model, start the server, and load the extension unpacked in Chrome.

## Non-Goals

*   **Judging style or quality in the AI badge.** The AI badge estimates authorship only. Quality is judged separately by the slop check (see "Slop check"), which reports reasons rather than claiming a fact.
*   **Proof of authorship.** The UI never claims a post *is* AI-written. The top band reads "likely AI."
*   **Any hosted or third-party scoring in v1.** That includes Jev, Hugging Face hosting, GPTZero and Pangram.
*   **Running the model inside the browser** (ONNX, transformers.js). This stays possible later behind the same engine interface, but isn't built in v1.
*   **Scoring some kinds of content:** comments; non-English posts; posts that are mostly an image, carousel or video; and the "reshared" original inside a repost (v1 scores only the resharer's own text when there is any).
*   **Hiding or blurring posts.**
*   **Per-author AI rates across posts.**
*   **A "disagree" button or shared labels.**
*   **Chrome Web Store publishing.** v1 is installed unpacked from GitHub.
*   **Retraining or fine-tuning the detector.**
*   **Collecting any data off the device.**

## Open Questions

*   **Band cut-offs:** the starting values are probability below 0.30 for *likely human* and at or above 0.85 for *likely AI*, with everything between *unclear*. These are guesses until `scripts/evaluate.py` runs on enough labelled posts: at least 300 human-written, as the brief recommends.
*   **Word minimum:** the default is 50 words. The brief's reviewers suggested anything from 40 to 80. To be settled with the evaluation data.
*   ~~**"See more" truncation**~~ — answered 2026-11-28: on the server-driven feed the full text is in the page even when collapsed; the "…more" button sits inside `[data-testid="expandable-text-box"]` and is left out of the scored text.
*   **Slop verdict thresholds and model value:** whether the quality and clickbait models add anything over the rules, and whether 2 reasons is the right cut for "Slop". To be settled with `slop`/`fine` labels (see "Measuring the slop check").
*   **Server start-up:** in v1 the user starts the server by hand. Whether to add a macOS launch agent so it starts at login is deferred.

## Critical User Journeys (CUJs)

### CUJ 1: First-time setup

*   **Given**: a macOS or Linux machine with Python 3.10+ and Chrome, and the repo cloned.
*   **When**: the user follows the README:
    1.  Create a virtual environment and install the requirements.
    2.  Run the model download command.
    3.  Start the server.
    4.  Load `extension/` unpacked at `chrome://extensions`.
*   **Then**: the extension's ID is the same fixed value on every install, because it comes from the `key` in `manifest.json`, and the server already allows it, so no ID needs copying. Then: the extension popup shows "Server: connected" and the model name. Opening the LinkedIn feed shows badges on posts within about 2 seconds of each post scrolling into view.

### CUJ 2: Reading the feed

*   **Given**: the server is running and the extension is loaded.
*   **When**: the user scrolls the LinkedIn feed and pauses on posts.
*   **Then**: each post that stays on screen for about 1 second gets a badge, and posts scrolled past quickly are not scored:
    *   *likely human*, *unclear* or *likely AI* for posts at or above the word minimum
    *   *too short* for shorter posts

    Hovering a badge shows the raw probability, word count and model name. Scrolling back to a post that already has a badge doesn't score it again.

### CUJ 3: Server not running

*   **Given**: the extension is loaded but the server is stopped.
*   **When**: the user opens the LinkedIn feed.
*   **Then**: posts show an *offline* badge. The popup shows "Server: not reachable" and the command to start it. No post is shown as human or AI.

### CUJ 4: LinkedIn changes its page

*   **Given**: LinkedIn has changed its markup so the post selectors no longer match.
*   **When**: the user opens the feed.
*   **Then**: no badges appear on the wrong elements. The popup shows "0 posts found on this page — selectors may be out of date." Fixing it means editing only `extension/src/selectors.js`.

### CUJ 5: Measuring accuracy

*   **Given**: a JSONL file of posts, each a line like `{"text": "...", "label": "human" | "ai"}`.
*   **When**: the user runs `python scripts/evaluate.py data/labelled.jsonl`.
*   **Then**: the script prints:
    *   the number of posts of each label
    *   the false-positive rate on human posts with its 95% confidence interval
    *   the detection rate on AI posts with its interval
    *   the share of posts in each band at the current cut-offs

    The scores come from the same detector code the server uses.

## Technical Plan (Architecture)

### Components

```text
 LinkedIn tab (https://www.linkedin.com)            Extension (chrome-extension://<fixed id>)
┌──────────────────────────────────────┐           ┌───────────────────────────────────────┐
│ content script                       │  runtime  │ background service worker             │
│  selectors.js  find posts, ID, text  │  message  │  - forwards each batch to the server  │
│  content.js    observe, dwell, queue ├──────────►│  - fetch() with 10 s timeout          │
│  badge.js      draw badge + tooltip  │◄──────────┤  - maps failures to offline / error   │
└──────────────────────────────────────┘           └──────────────┬────────────────────────┘
                 ▲  stats request                                 │ HTTP POST /score
                 │                                                │      GET  /health
┌────────────────┴─────────────────────┐                          ▼
│ popup: server status, model, counts, │           ┌───────────────────────────────────────┐
│ "0 posts found" warning, start cmd   │           │ FastAPI server on 127.0.0.1:8765      │
└──────────────────────────────────────┘           │  app.py      Origin + Host checks     │
                                                   │  config.py   bands, word minimum, ID  │
                                                   │  detector.py model load + score()     │
                                                   └──────────────┬────────────────────────┘
                                                                  │ reads
                                         models/ai-text-detector-modernbert/ (local files,
                                         incl. detector-config.json: max_length, temperature,
                                         label_mapping)
       scripts/evaluate.py ──── imports server/detector.py + server/config.py (same scores, same bands)
       ai-detector.py ───────── thin CLI over server/detector.py
```

### How a post gets a badge

1.  **Find posts.** `content.js` runs on `https://www.linkedin.com/*`. A `MutationObserver` on the document picks up feed posts as LinkedIn adds them. All page lookups go through `selectors.js`:
    *   `findPosts(root)`: on LinkedIn's newer server-driven feed (checked 2026-11-28), each `span[data-testid="expandable-text-box"]` that is not inside a comment, climbed up to the closest container holding exactly one `button[aria-label^="Open control menu for post"]`. On the classic feed, elements whose `data-urn` starts with `urn:li:activity:`.
    *   `getPostId(el)`: the `data-urn` value on the classic feed. On the newer feed, the activity URN from `[data-sdui-anchor-id*="urn:li:activity:"]` when the post has a "reacted to this" header. Otherwise a hash of the post text: identical text gets an identical score, so it is a safe cache key.
    *   `getPostText(el)`: the post author's own text, excluding comments and the original post inside a reshare

    No other file touches LinkedIn's markup.
2.  **Wait until the post is read.** An `IntersectionObserver` watches each post. When at least half of a post has been on screen for 1 second, the post is queued. A post scrolled past sooner is never scored. A badge in the *pending* state is drawn right away so the user can see the post is waiting.
3.  **Filter locally.** Before sending anything, `content.js` checks two things:
    *   **Language:** `chrome.i18n.detectLanguage(text)`, Chrome's built-in detector, which needs no network. If its top language isn't English, the badge becomes *not English* and nothing is sent. The `isReliable` flag is ignored: Chrome often marks short English text unreliable, and those posts should reach the server's word-count check instead of being labelled *not English*.
    *   **Cache:** results are kept in a `Map` keyed by post ID for the life of the page, so a post is never scored twice.
4.  **Send in small batches.** The queue is flushed every 300 ms, or sooner once it holds 8 posts. Each flush sends one runtime message to the background service worker: `{type: "score", items: [{id, text}]}`. Only one batch is in flight at a time.
5.  **Call the server.** The background service worker runs `fetch("http://127.0.0.1:8765/score", …)`. The manifest's `host_permissions` entry for that address lets the service worker skip CORS. Chrome's Private Network Access rules don't apply to an extension's own pages. If the content script made the request itself, LinkedIn's page origin would be used and both would block it. Failures are mapped to two results:
    *   `{error: "offline"}` for a network failure or the 10-second timeout
    *   `{error: "http", status}` for any response other than 2xx
6.  **Score and band on the server.** For each text:
    *   The server counts words. Below the word minimum, it returns `band: "too_short"` without running the model.
    *   Otherwise it runs the detector and puts the probability into a band using the cut-offs in `server/config.py`.

    Banding lives on the server, not in the extension. That way `scripts/evaluate.py` and the badges always use the same cut-offs, and changing a cut-off needs only a server restart, not an extension reload.
7.  **Draw the badge.** `badge.js` inserts one small element in the post's header area. Its tooltip shows the raw probability, word count, token count and model name. Badge states and colours:

    | State | Colour |
    | --- | --- |
    | `likely_human` | green |
    | `unclear` | grey |
    | `likely_ai` | amber |
    | `too_short` | outline only |
    | `not_english` | outline only |
    | `pending` | outline only |
    | `offline` | red outline |
    | `error` | red outline |

    Red is deliberately not used for *likely AI*, so the badge doesn't look like an accusation.

### Server API

*   `GET /health` returns `{status: "ok", model: str, revision: str, device: "mps" | "cuda" | "cpu", bands: {human_below, ai_at_or_above}, min_words}`.
*   `POST /score`:
    *   **Request:** `{texts: [str]}`, with 1 to 16 texts, each at most 20,000 characters. Anything outside that gets a `422`.
    *   **Response:** `{model, revision, results: [{band, p_ai: float | null, words: int, tokens: int | null}], inference_ms}`.
    *   Results come back in the same order as the request.
    *   `p_ai` and `tokens` are `null` for `too_short`.

### Scoring parity with `ai-detector.py`

The model-loading and scoring logic in `ai-detector.py` moves into `server/detector.py`, as a `Detector` class with `score(text) -> {p_ai, tokens}`. It keeps the script's behaviour exactly:

*   loads from local files only
*   uses the device order MPS, then CUDA, then CPU
*   takes `max_length`, `temperature` and `label_mapping` from `detector-config.json`
*   divides logits by the temperature, then applies softmax in float32

Texts in a request are scored one at a time, not padded into a single batch. With at most 8 posts per request, the speed cost is small. In exchange, the scores match the original script exactly, with no rounding differences from padding. A lock around the model stops two requests from using it at once.

`ai-detector.py` stays as a command-line tool with the same flags and output, now calling `Detector`.

### Recognising the extension

*   **Fixed ID:** `manifest.json` carries a `key`, the public half of a key pair generated once. This gives every unpacked install the same extension ID. The private key is not committed. It is kept outside the repo, in case a Web Store listing is wanted later under the same ID.
*   **Default allowed ID:** `server/config.py` holds that ID as `DEFAULT_EXTENSION_ID`. The environment variable `UNSLOP_EXTENSION_ID` overrides it for forks that use their own key.
*   **Origin check:** if a request carries an `Origin` header that isn't `chrome-extension://<allowed id>`, the server returns `403`. A request with no `Origin` header at all is allowed. Web pages can't send a POST without one, and this lets `curl` work for debugging.
*   **Host check:** requests whose `Host` isn't `127.0.0.1:8765` or `localhost:8765` are rejected. Combined with the Origin check, this blocks DNS-rebinding attacks, where a malicious site points its own domain name at `127.0.0.1`.
*   **Bind address:** the server binds only to `127.0.0.1`.

### Popup

When opened, the popup does two things:

*   **Server status:** it asks the background service worker for `/health`. It shows "Server: connected" with the model, revision and device, or "Server: not reachable" with the exact start command.
*   **Page stats:** it asks the active tab's content script, through `chrome.tabs.sendMessage`, which needs no extra permission, for counts of posts found, scored, skipped (by reason) and pending. If the tab is a LinkedIn feed page and 0 posts were found, it shows "0 posts found on this page — selectors may be out of date."

The popup also has a **Check your draft** box. The user pastes text, and the popup sends it to the background service worker as an ordinary `score` message, then shows the same band label, AI probability and word count a feed post would get. It needs no new endpoint and no new permission, and the draft is not stored. A button inside LinkedIn's own post composer was left for later because the composer's markup has not been checked.

The extension stores one thing in `chrome.storage.local`: the on/off value of the **Check for slop** switch. Counts live in the content script for the life of the page.

### Packaging choices

*   **No build step.** The content script is several plain JavaScript files, listed in order in `manifest.json` and sharing one scope: `config.js`, `selectors.js`, `badge.js`, `content.js`.
    *   ES modules would mean loading files through `web_accessible_resources`. The breakage review warned that LinkedIn probes for those files to detect extensions, so the manifest declares none.
    *   The background service worker is a plain script that loads `config.js` with `importScripts`.
*   **Model files are not committed.** `scripts/download_model.py` downloads them to `models/ai-text-detector-modernbert/` from Hugging Face, pinned to one commit, and checks that `detector-config.json` is there. `models/` is listed in `.gitignore`.
*   **Port 8765**, not 8000, to avoid clashing with other local development servers. It's set in `server/config.py` and `extension/src/config.js`.

### Slop check (added after v1)

Slop and AI authorship are separate questions: people write slop, and AI can help write a useful post. So slop gets its own label, built from **reasons a reader can check**, never a bare score.

#### Behaviour

*   **Switch:** **Check for slop** in the popup, on by default (`slopCheckDefault` in `extension/src/config.js`). The choice is saved in `chrome.storage.local`, the only use of the `storage` permission. Changing it makes the content script forget its results and re-score the posts on screen. A generation counter makes it ignore replies to requests sent before the change.
*   **Request:** when the switch is on, `/score` requests carry `slop: true`. When it's off, the server runs only the AI detector, so the slop models cost nothing.
*   **Response:** for each post at or above the word minimum, the server adds two fields:
    *   `signals`: raw outputs from whichever slop models are downloaded.
    *   `slop`: `{verdict, reasons}` from `server/slop.py`.
*   **Verdict:** each reason counts once. Two or more reasons give **Slop** (`likely_slop`), one gives **Some slop signs**, none gives **No slop signs**.
*   **Display:** a second badge next to the AI badge, with the reasons printed underneath as text. The same applies to **Check your draft**.

#### Sources of reasons

| Source | Reason it can add | Runs on | Status |
| --- | --- | --- | --- |
| Rules in `server/slop.py` | engagement bait ("Agree?", "Repost if…", "Drop a…"); 8+ paragraphs, 60%+ of them a single short line; 3+ emoji bullet points; 12+ hashtags | every post, under 1 ms | built |
| `nvidia/quality-classifier-deberta` (DeBERTa-v3-base, 735 MB, Apache-2.0) | "quality model rates it low" | posts when downloaded | built, optional |
| `ENTUM-AI/roberta-clickbait-classifier` (RoBERTa-base, 500 MB, Apache-2.0; first 128 tokens) | "opening reads as clickbait" | posts when downloaded | built, optional |
| `MoritzLaurer/deberta-v3-base-zeroshot-v2.0` (NLI, 369 MB, MIT; 512 tokens) | one reason per matching label in `config.ZEROSHOT_LABELS`, plus counter-reasons | posts when downloaded | built, optional |

#### Zero-shot labels

Each label is a hypothesis checked on its own, using the template "This LinkedIn post is {hypothesis}." All hypotheses for a post run in one batch. A label matches at P(entailment) of 0.85 or more, a starting guess. "Slop" labels add a reason. A "counter" label cancels one reason and is shown as "but: …". Engagement bait is left to the rule, so it isn't counted twice.

| Key | Hypothesis | Effect | Reason shown |
| --- | --- | --- | --- |
| `lessons_list` | a numbered list of lessons | slop | list of lessons |
| `lesson_story` | a personal story told to deliver a motivational lesson | slop | story told to sell a lesson |
| `humble_brag` | a humble brag about the author's achievement | slop | humble brag |
| `sales_pitch` | a sales pitch or self-promotion | slop | sales pitch |
| `solved_problem` | about a specific problem the author solved and how | counter | describes a specific problem and how it was solved |

**How the wording was chosen:** each wording was tried on six hand-written posts (a first-hand billing story, a generic leadership listicle, a "rejected 47 times" story, a humble brag, a sales pitch and a technical post-mortem).

*   **Dropped:** "generic advice with no specific details", "a list of obvious tips or platitudes", "vague and could have been written by anyone" and "saying something everyone already knows". All scored 0.00–0.05 on the obviously generic post: this model doesn't recognise vagueness.
*   **Kept:** "a numbered list of lessons" scored 0.99 on both listicle-style posts and 0.00 on the brag, pitch and technical posts.
*   **Counter label:** the first wording, "a specific first-hand account with concrete details", scored 0.98 on the generic post and 0.99 on the brag. That would have cancelled real reasons almost everywhere. "About a specific problem the author solved and how" scores 0.98 on the technical post and 0.17 or less on every slop sample. It misses the billing story (0.07), an accepted trade-off: wrongly cancelling a reason is worse than missing a counter-reason.
*   **Not used:** "leadership advice" scored high on the listicles, but it describes a topic, not slop, and would flag good leadership posts too.

**End-to-end result on those six posts:** billing story → no signs; generic listicle → Slop (clickbait opening and list of lessons); rejection story → Slop (6 reasons when the hashtag rule fired at 5; 5 reasons at the current 12-hashtag threshold); humble brag → Slop; sales pitch → some signs; technical post-mortem → no signs, with "but: describes a specific problem…".

**Cost:** all four models together take about 70 ms per post (warm, MPS), and the server uses 1.5 GB of memory.

The two models load only if `python scripts/download_model.py --with-signals` has been run, and `/health` lists which ones are loaded. The quality model is built from `microsoft/deberta-v3-base`'s `config.json` only. Its card's loading code would also download the base model's weights, which the quality model's own file replaces anyway.

**Measured cost** (Apple-silicon MPS, warm): about 36 ms per post with all three models, and 1.4 GB for the server process.

**First observation** (3 hand-made samples only, so it proves nothing):

*   The rules caught the obvious slop post, while the quality model said "medium" and the clickbait model said "unlikely".
*   The quality model rated a generic AI-written leadership post **High** (0.65).

Both models were trained on other kinds of text (web pages, headlines). The working assumption is that **they add little over the rules until measured.**

#### Candidate local models (not built)

Ranked by how likely each is to add a reason the rules can't. All run on the same local server and need no LLM.

| Candidate | Size / licence | What it would add | Main risk |
| --- | --- | --- | --- |
| **`sentence-transformers/all-MiniLM-L6-v2`** (embeddings) | 90 MB, Apache-2.0 | "Seen before": a near-duplicate of a post already scored (copied or recycled templates), by cosine similarity against posts seen this session. | Templated posts that merely look alike will match. Keeping embeddings across sessions would mean storing something derived from post text, which the privacy rules currently forbid, so v1 would keep them in memory only. |
| `HuggingFaceFW/fineweb-edu-classifier` | 438 MB, Apache-2.0 | "Teaches nothing": an educational-value score from 0 to 5. | Most LinkedIn posts, slop or not, will score low, so it probably can't tell them apart. |
| `MoritzLaurer/deberta-v3-large-zeroshot-v2.0` | 870 MB, MIT | The same as the base zero-shot model, usually more accurate. | 2–3× slower. Only worth trying if the base model shows promise. |
| `underscore2/modernbert_base_slop_classifier` | 598 MB, Apache-2.0 | — | Despite its name, its labels are mostly "LLM-written or not", and its card calls them low quality. It duplicates the AI detector. Not recommended. |

**Rule for adding a model:** a model becomes a reason only if, on the labelled set, it improves on the rules alone. That means it either catches slop posts the rules miss, or raises the share of correct "Slop" verdicts, without pushing the false-slop rate on `fine` posts above about 10%. Models that don't pass are removed, not left as optional extras. Each new reason also needs a human-readable sentence, like the existing ones.

#### Measuring the slop check

`scripts/evaluate.py` gains an optional `slop` field per line (`"slop": "slop" | "fine"`), labelled separately from `label` (human/AI). For each reason source, and for the combined verdict, it reports:

*   how often each reason fires on `slop` posts and on `fine` posts
*   the false-slop rate on `fine` posts, with a 95% Wilson interval

The same caution as for the AI badge applies: a few hundred `fine` posts are needed before the false-slop rate means much.

## Alternatives Considered

### Alternative A: Detect writing style instead of authorship

Rules for short one-line paragraphs, stock phrases, em-dash density and emoji bullets, as in slopstop, Slop or Not! and LinkedIn AI Post Detector.

*   **Pros**:
    *   No model and no server.
    *   Instant.
    *   Can explain every score ("7 one-line paragraphs").
*   **Cons**: it measures style, not authorship. It flags people who write in "LinkedIn voice" and misses AI posts that were edited lightly.
*   **Reason for Rejection**: Rejected by author: the goal is to estimate whether a machine wrote the text, which a style rule can't do. A rules baseline may still be added to `scripts/evaluate.py` later, as a comparison that ModernBERT has to beat.

### Alternative B: Jev (TypeSafe AI) as the engine

*   **Pros**:
    *   Hosted, so nothing to install locally.
    *   Returns one of a fixed set of labels.
*   **Cons**:
    *   Every post is sent to a third party.
    *   No free tier was found.
    *   It is a general-purpose classifier, and Raschka's analysis says it is unlikely to beat a model trained for one narrow task.
    *   Its pricing and API can change at any time.
*   **Reason for Rejection**: Rejected by author: it breaks the "free and local" constraint.

### Alternative C: Free hosted model (Hugging Face Inference or a free Space)

*   **Pros**:
    *   No local Python setup.
    *   Could serve the whole group from one place.
*   **Cons**:
    *   Free inference now runs on small monthly credits, and the rasbt model isn't deployed by any provider.
    *   A free Space sleeps when idle, takes 30–60 seconds to wake, and serves everyone from one queue.
    *   Post text leaves the device.
*   **Reason for Rejection**: Rejected by author: quota limits and no privacy guarantee.

### Alternative D: Run the model inside the browser (ONNX + transformers.js, HumanSignal's approach)

*   **Pros**:
    *   Nothing to install but the extension.
    *   Works when no server is running.
    *   Shown to work in MV3 by HumanSignal, using an offscreen document.
*   **Cons**:
    *   The rasbt model has no ONNX export. Converting and quantizing it is extra work and can change its scores, which would then need re-checking.
    *   It adds about 150–200 MB to the extension.
    *   It's slower on CPU-only laptops.
    *   The evaluation script and the extension would no longer share one scoring path.
*   **Reason for Rejection**: Rejected by author for v1: the local server reuses `ai-detector.py` unchanged and keeps evaluation and badges on identical scores. It stays a candidate for later behind the same `score()` interface.

### Alternative E: Each user pastes their extension ID into the server config

*   **Pros**: no key pair to manage.
*   **Cons**:
    *   Unpacked extension IDs depend on the folder path, so the ID differs per person and changes when the folder moves.
    *   An extra setup step, and rejected (403) requests when it goes wrong.
*   **Reason for Rejection**: Rejected by author in favour of a fixed ID from the manifest `key`.

### Alternative F: Shared secret token between server and extension

*   **Pros**: works whatever the extension ID is.
*   **Cons**:
    *   An extra setup step.
    *   A settings field and token storage in the popup.
    *   Any other extension holding the token could call the server.
*   **Reason for Rejection**: Rejected by author in favour of a fixed ID, which needs no setup.

### Alternative G: Put scores into bands in the extension

*   **Pros**: the server stays a pure scorer that returns only probabilities.
*   **Cons**: the cut-offs would live in two places, the JavaScript config and the Python evaluation script, and could drift apart. The measured error rate would then no longer describe what the badges show.
*   **Reason for Rejection**: Rejected during drafting: banding on the server keeps one source of truth for the cut-offs.

### Alternative H: Pad texts into one batch per request

*   **Pros**: somewhat faster per request on a GPU.
*   **Cons**: padding can shift scores slightly compared with `ai-detector.py`, which breaks the parity goal (Goal 1). With 8 posts per request at most, the speed gain is small.
*   **Reason for Rejection**: Rejected during drafting: exact parity with the original script matters more than a small speed-up.

### Alternative I: TypeScript with a bundler, or ES-module content scripts

*   **Pros**:
    *   Type checking.
    *   `import` between files.
    *   A normal toolchain.
*   **Cons**:
    *   A bundler adds a Node toolchain and a build step to a hobby project.
    *   ES-module content scripts have to be loaded through `web_accessible_resources`, and LinkedIn is reported to probe for those files to detect extensions.
*   **Reason for Rejection**: Rejected during drafting: plain scripts listed in the manifest need no build and expose no files LinkedIn can probe for.

### Alternative J: Use an existing extension instead of building

The candidates were HumanSignal, slopstop and Litmus.

*   **Pros**: no code to write.
*   **Cons**:
    *   None uses the rasbt ModernBERT model.
    *   None publishes accuracy on LinkedIn posts.
    *   Litmus needs a paid GPTZero key.
    *   HumanSignal is 199 MB, with 3 users.
*   **Reason for Rejection**: Rejected by author: the goal is to run this specific detector locally and measure it. Their ideas are borrowed: "too short" (Rutgers), the signals tooltip (slopstop), and the offscreen-document pattern for a possible later in-browser engine (HumanSignal).

--------------------------------------------------------------------------------

## Non-Functional Requirements

*   **Privacy:**
    *   Post text goes only from the LinkedIn tab, to the extension's service worker, to `127.0.0.1`.
    *   The server logs request counts and timings, never post text.
    *   The extension stores only the slop switch's on/off value (`chrome.storage.local`).
    *   Labelled evaluation data under `data/` is ignored by git, apart from the format example. It contains other people's posts, and committing them to a public repo would republish them.
*   **Security:**
    *   The server binds to `127.0.0.1` only.
    *   It checks `Origin` and `Host` on every request.
    *   It limits request size: 16 texts, each at most 20,000 characters.
    *   The manifest declares no `web_accessible_resources`. It asks for `host_permissions` on `http://127.0.0.1:8765/*` and the `storage` permission (for the slop switch), and nothing else.
*   **Performance:**
    *   Model load happens once, at server start.
    *   Scoring truncates at the model's own `max_length` from `detector-config.json` (8,192 tokens), the same as `ai-detector.py`. A LinkedIn post is at most 3,000 characters, roughly 700 tokens, so posts are not cut. One post is scored at a time, under a lock.
    *   Measured on Apple-silicon MPS (warm): about 14 ms per post for the AI detector alone, about 36 ms with both slop models. CPU is several times slower. `inference_ms` is returned in every response.
    *   Memory: about 1.4 GB for the server with all three models loaded.
    *   The extension scores only posts that stay on screen for 1 second, and each at most once per page load.
*   **Rollout and rollback:**
    *   Users update with `git pull`, reload the extension at `chrome://extensions`, and restart the server.
    *   Rolling back means checking out the previous tag.
    *   The model is pinned to one Hugging Face commit, so a change upstream can't silently alter scores.

### Additional Resources

*   `concepts_brief.md`: brainstorm brief and the seven reviewer findings. Removed from the repo in commit `054bbb0`; see the git history.
*   [rasbt/ai-text-detector-modernbert](https://huggingface.co/rasbt/ai-text-detector-modernbert): the model card.
*   [HumanSignal](https://github.com/z26zheng/HumanSignal): in-browser model extension that uses an offscreen document.
*   [Transformers.js in a Chrome extension](https://huggingface.co/blog/transformersjs-chrome-extension): reference for a possible later in-browser engine.
*   [nvidia/quality-classifier-deberta](https://huggingface.co/nvidia/quality-classifier-deberta) and [ENTUM-AI/roberta-clickbait-classifier](https://huggingface.co/ENTUM-AI/roberta-clickbait-classifier): the two built slop models.
*   [MoritzLaurer/deberta-v3-base-zeroshot-v2.0](https://huggingface.co/MoritzLaurer/deberta-v3-base-zeroshot-v2.0), [sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), [HuggingFaceFW/fineweb-edu-classifier](https://huggingface.co/HuggingFaceFW/fineweb-edu-classifier): candidate slop models.
*   [arXiv 2509.19163](https://arxiv.org/abs/2509.19163), a study of how people judge slop: finds slop judgements are partly subjective but track coherence and relevance.

### Future Improvements

*   **In-browser engine:** an ONNX version of the model in an offscreen document, behind the same `score()` interface, so no server is needed.
*   **"Disagree" button:** saves a label locally, with an export to JSON that grows the evaluation set.
*   **Per-author AI rate** across several posts, as in Litmus. This makes a single wrong flag matter less.
*   **Rules baseline in `scripts/evaluate.py`,** as a comparison ModernBERT has to beat.
*   **Slop measurement in `scripts/evaluate.py`** (see "Measuring the slop check"), then measure the zero-shot labels and trial the embedding candidate against the rules.
*   **Fine-tuned LinkedIn slop classifier:** ModernBERT-base fine-tuned on about 500–1,000 posts labelled `slop`/`fine`. This is only worth it if the off-the-shelf candidates fail the rule for adding a model.
*   **A launch agent (macOS) or systemd user service (Linux)** that starts the server at login.
*   **Unlisted Chrome Web Store listing,** for automatic updates. This uses the same private key, so the ID stays the same.

--------------------------------------------------------------------------------

## Detailed Implementation Plan

### Target Files to Create/Modify

#### 1. `./.gitignore` (Create)

*   **Type / Scope**: Repository configuration.
*   **Proposed Changes**: ignore the following:
    *   `models/`, which holds the downloaded weights (about 600 MB)
    *   `.venv/`, `__pycache__/`, `.pytest_cache/`
    *   `*.pem`, so the extension's private key can never be committed
    *   `.DS_Store`
    *   `data/*.jsonl` with the exception `!data/example_labelled.jsonl`

    This keeps large files, secrets and other people's posts out of git.

#### 2. `./requirements.txt` (Create)

*   **Type / Scope**: Python dependencies.
*   **Proposed Changes**: list the dependencies with lower bounds. `transformers` must be 4.48 or later, the first version that supports ModernBERT.
    *   **Runtime:** `fastapi`, `uvicorn`, `torch`, `transformers>=4.48`, `huggingface_hub`
    *   **Tests:** `pytest`, `httpx`. `httpx` is needed by FastAPI's `TestClient`.

#### 3. `./server/__init__.py` (Create)

*   **Type / Scope**: Python package marker.
*   **Proposed Changes**: empty file, so `uvicorn server.app:app` and `scripts/*.py` can import the package.

#### 4. `./server/config.py` (Create)

*   **Type / Scope**: Python configuration module.
*   **Proposed Changes**: one place for every tunable value, read by the server, `scripts/evaluate.py` and the tests.
    *   **Model:** `MODEL_ID = "rasbt/ai-text-detector-modernbert"`; `MODEL_REVISION = "<commit sha resolved at implementation time>"`; `MODEL_DIR = <repo>/models/ai-text-detector-modernbert`
    *   **Network:** `HOST = "127.0.0.1"`; `PORT = 8765`
    *   **Bands:** `HUMAN_BELOW = 0.30`; `AI_AT_OR_ABOVE = 0.85`; `MIN_WORDS = 50`
    *   **Request limits:** `MAX_TEXTS = 16`; `MAX_CHARS = 20_000`
    *   **Extension:** `DEFAULT_EXTENSION_ID`, the 32-letter ID derived from the manifest key. `ALLOWED_EXTENSION_ID` reads the `UNSLOP_EXTENSION_ID` environment variable and falls back to the default.

#### 5. `./server/bands.py` (Create)

*   **Type / Scope**: Python module, pure functions.
*   **Proposed Changes**:
    *   `count_words(text) -> int` uses whitespace splitting.
    *   `assign_band(p_ai: float | None, words: int, human_below, ai_at_or_above, min_words) -> Literal["too_short", "likely_human", "unclear", "likely_ai"]`. The order of checks is: `words < min_words` gives `too_short`; then `p_ai < human_below` gives `likely_human`; then `p_ai >= ai_at_or_above` gives `likely_ai`; anything else gives `unclear`.

    These are kept separate from the model, so the server and the evaluation script share them and tests need no model.

#### 6. `./server/detector.py` (Create)

*   **Type / Scope**: Python module; model loading and inference.
*   **Proposed Changes**: move the logic from `ai-detector.py` into a `Detector` class.
    *   **`Detector.load(model_dir: Path) -> Detector`**:
        *   Raises `FileNotFoundError` with the message "run `python scripts/download_model.py`" if `detector-config.json` is missing.
        *   Picks the device in the order `mps`, `cuda`, `cpu`.
        *   Loads the tokenizer and model with `local_files_only=True` and calls `eval()`.
        *   Reads `max_length`, `temperature` and `label_mapping` from `detector-config.json`.
        *   Reads the pinned revision from `model_dir/.unslop-revision`, or `"unknown"` if that file is absent.
    *   **`Detector.score(text: str) -> Score`**:
        *   `Score` is a frozen dataclass of plain Python values, `p_ai: float, tokens: int`. No PyTorch types leak out, so a later in-browser or ONNX engine can return the same shape.
        *   Tokenizes with `truncation=True, max_length=max_length`.
        *   Runs in `torch.inference_mode()`, divides the logits by `temperature`, and applies softmax to the float32 logits.
        *   Returns `p_ai` from index `label_mapping["ai"]`.
        *   Calls `torch.mps.synchronize()` when on MPS.
        *   Holds a `threading.Lock` for the whole call.
    *   **Properties:** `model_id`, `revision`, `device`.

#### 7. `./server/app.py` (Create)

*   **Type / Scope**: FastAPI application.
*   **Proposed Changes**:
    *   **Setup:**
        *   `create_app(load_detector: Callable[[], DetectorLike]) -> FastAPI`. Tests pass in a fake detector.
        *   The module-level `app = create_app(lambda: Detector.load(config.MODEL_DIR))`.
        *   The detector is loaded once in the FastAPI `lifespan` handler.
    *   **Middleware:**
        *   `TrustedHostMiddleware(allowed_hosts=["127.0.0.1", "localhost"])`. Starlette checks the host without the port.
        *   A function middleware that returns `403 {"detail": "origin not allowed"}` when the `Origin` header is present and not equal to `chrome-extension://{ALLOWED_EXTENSION_ID}`.
    *   **Models (Pydantic):**
        *   `ScoreRequest{texts: list[str]}` with `min_length=1, max_length=MAX_TEXTS`. Each item is constrained to `max_length=MAX_CHARS`.
        *   `ScoreResult{band, p_ai: float | None, words: int, tokens: int | None}`
        *   `ScoreResponse{model, revision, results: list[ScoreResult], inference_ms: float}`
    *   **`GET /health`** returns status, model, revision, device, the current bands and `min_words`.
    *   **`POST /score`**: for each text, computes `words`. If `too_short`, it skips the model. Otherwise it calls `detector.score` and puts the result into a band with `assign_band`. It returns results in the request's order. It's a plain `def` endpoint, so FastAPI runs it in a thread pool and the event loop stays free.
    *   **Logging:** one log line per request with the number of texts and the time taken. No post text is logged.

#### 8. `./ai-detector.py` (Modify)

*   **Type / Scope**: Command-line tool.
*   **Proposed Changes**:
    *   Replace the in-file model loading with `Detector.load(config.MODEL_DIR)`, and `detect_ai` with a call to `detector.score`.
    *   Keep the same `--text` / `--file` flags and the same JSON output fields: `classification`, `ai_score`, `human_score`, `tokens`, `inference_seconds`, `device`.
    *   Add a `band` field.
    *   `classification` keeps its 0.5 threshold, for backwards compatibility.

    The aim is one scoring path for the command line, the server and the evaluation script.

#### 9. `./scripts/download_model.py` (Create)

*   **Type / Scope**: Python script.
*   **Proposed Changes**:
    *   Runs `huggingface_hub.snapshot_download(repo_id=MODEL_ID, revision=MODEL_REVISION, local_dir=MODEL_DIR)`.
    *   Checks that `detector-config.json`, the tokenizer files and the weights exist.
    *   Writes `MODEL_REVISION` to `MODEL_DIR/.unslop-revision`.
    *   Prints the folder size and "done".
    *   Exits with a non-zero code and a clear message on a network error.

#### 10. `./scripts/evaluate.py` (Create)

*   **Type / Scope**: Python script; accuracy measurement.
*   **Proposed Changes**:
    *   **Input:** `python scripts/evaluate.py <file.jsonl> [--human-below X] [--ai-at-or-above Y] [--min-words N] [--json]`. Each line is `{"text": str, "label": "human" | "ai"}`. Lines with any other label are reported and skipped.
    *   **Scoring:** uses `Detector` and `assign_band`. It's the same code the server runs.
    *   **Output:**
        *   counts per label
        *   **false-positive rate**: human posts in `likely_ai`, divided by the human posts that weren't `too_short`
        *   **detection rate**: AI posts in `likely_ai`, divided by the AI posts that weren't `too_short`
        *   **band shares**, per label
        *   a **sweep table** of false-positive and detection rates for single cut-offs from 0.50 to 0.95 in steps of 0.05, to help choose `AI_AT_OR_ABOVE`
    *   **Confidence intervals:** each rate comes with a 95% Wilson interval, computed by `wilson_interval(successes, n, z=1.96) -> (low, high)`.
    *   **Warning:** prints "fewer than 300 human posts: the false-positive rate is not reliable" when that applies.

#### 11. `./scripts/extension_id.py` (Create)

*   **Type / Scope**: Python script.
*   **Proposed Changes**:
    *   Reads `key` from `extension/manifest.json` and base64-decodes it.
    *   Takes the first 32 hex characters of its SHA-256 hash and maps `0-f` to `a-p`. This is how Chrome turns a key into an extension ID.
    *   Prints the result.

    Forks use it after generating their own key, and the tests use it to check `DEFAULT_EXTENSION_ID`.

#### 12. `./data/example_labelled.jsonl` (Create)

*   **Type / Scope**: Data format example.
*   **Proposed Changes**: two lines of placeholder text, one `human` and one `ai`, that show the format only. Each text says "replace with a real post". No real or invented posts are included as if they were genuine.

#### 13. `./extension/manifest.json` (Create)

*   **Type / Scope**: Chrome extension manifest (MV3).
*   **Proposed Changes**:
    *   **Identity:** `manifest_version: 3`; name "Unslop"; version `0.1.0`; `key` set to the base64 public key generated once with `openssl` during implementation.
    *   **Permissions:** `host_permissions: ["http://127.0.0.1:8765/*"]`, and no `permissions` entries.
    *   **Scripts:**
        *   `background: {service_worker: "src/background.js"}`
        *   `content_scripts`: one entry with `matches: ["https://www.linkedin.com/*"]`, `js: ["src/config.js", "src/selectors.js", "src/badge.js", "src/content.js"]`, `css: ["src/badge.css"]`, `run_at: "document_idle"`
    *   **Popup:** `action: {default_popup: "popup/popup.html"}`
    *   **No `web_accessible_resources`.**

#### 14. `./extension/src/config.js` (Create)

*   **Type / Scope**: Shared JavaScript constants.
*   **Proposed Changes**:
    *   Defines `const UNSLOP_CONFIG` with `serverUrl: "http://127.0.0.1:8765"`, `dwellMs: 1000`, `visibleRatio: 0.5`, `batchSize: 8`, `flushMs: 300` and `requestTimeoutMs: 10000`.
    *   Loaded by the content scripts through the manifest, and by the service worker through `importScripts`.
    *   Holds no band cut-offs, which live on the server.

#### 15. `./extension/src/selectors.js` (Create)

*   **Type / Scope**: JavaScript; the only file that knows LinkedIn's markup.
*   **Proposed Changes**:
    *   **Functions:**
        *   `findPosts(root) -> Element[]`: elements matching `[data-urn^="urn:li:activity:"]`.
        *   `getPostId(el) -> string`
        *   `getPostText(el) -> string`: the author's own commentary text. It tries an ordered list of container selectors and returns the first match's `innerText`, trimmed. It excludes any nested reshared post and the comments section.
        *   `getBadgeAnchor(el) -> Element`: where the badge is inserted, near the actor or header line. Falls back to the top of the post.
        *   `isFeedPage(location) -> boolean`: true when the path starts with `/feed`.
    *   **Selectors:** the exact selectors are to be confirmed against the live page during implementation, and recorded as a commented list at the top of the file with the date they were checked.

#### 16. `./extension/src/badge.js` (Create)

*   **Type / Scope**: JavaScript; badge rendering.
*   **Proposed Changes**:
    *   `renderBadge(postEl, state, details)` creates or updates one `<span class="unslop-badge unslop-<state>">` per post, found by a `data-unslop` attribute so it's never duplicated.
    *   **Labels:**

        | State | Label |
        | --- | --- |
        | `likely_human` | "Likely human" |
        | `unclear` | "Unclear" |
        | `likely_ai` | "Likely AI" |
        | `too_short` | "Too short" |
        | `not_english` | "Not English" |
        | `pending` | "Checking…" |
        | `offline` | "Unslop offline" |
        | `error` | "Unslop error" |

    *   **Tooltip** (`title`): "AI probability 0.62 · 143 words · 188 tokens · rasbt/ai-text-detector-modernbert@<rev>" where known, otherwise the reason.
    *   **Text only:** badges use `textContent`, never `innerHTML`, so post text can't inject markup.

#### 17. `./extension/src/badge.css` (Create)

*   **Type / Scope**: Stylesheet.
*   **Proposed Changes**:
    *   A small pill style, all rules scoped to `.unslop-badge`, so LinkedIn's own styles aren't affected.
    *   Colours: `likely_human` green, `unclear` grey, `likely_ai` amber, `offline` and `error` with a red outline, and the rest outline only.
    *   Readable in both LinkedIn's light and dark themes.

#### 18. `./extension/src/content.js` (Create)

*   **Type / Scope**: JavaScript content script; orchestration.
*   **Proposed Changes**:
    *   **Discovery:** a `MutationObserver` on `document.body` (`childList, subtree`), debounced to one pass per 200 ms. Each pass calls `findPosts`, and each new post ID is registered once.
    *   **Dwell:** one `IntersectionObserver` with `threshold: visibleRatio`. Entering view starts a `dwellMs` timer for that post, and leaving view clears it. When the timer fires, the post is passed to `enqueue(post)`.
    *   **Local filters in `enqueue`:**
        *   If the post ID is already in the result `Map`, the cached badge is drawn again.
        *   Otherwise the post text is read. Empty text means `too_short`, handled locally.
        *   `chrome.i18n.detectLanguage` is called. If the top detected language isn't English, the post gets `not_english`. If detection returns nothing, the post is sent to the server.
        *   Otherwise the post gets the `pending` badge and is pushed to the queue.
    *   **Batching:** the queue is flushed when it reaches `batchSize` or after `flushMs`, with one batch in flight at a time. It sends `chrome.runtime.sendMessage({type: "score", items})` and then:
        *   On results, it caches each result by ID and draws its badge.
        *   On `offline` or `error`, it draws that badge and does *not* cache it, so the post is retried the next time it comes into view.
    *   **Stats:** counters for found, scored, pending and skipped (`too_short`, `not_english`, `offline`, `error`). It answers `{type: "stats"}` messages from the popup with these counts plus `isFeedPage`.

#### 19. `./extension/src/background.js` (Create)

*   **Type / Scope**: JavaScript service worker.
*   **Proposed Changes**:
    *   Starts with `importScripts("config.js")`.
    *   A `chrome.runtime.onMessage` listener handles two message types:
        *   **`score`**: `POST {serverUrl}/score` with `{texts}`, using an `AbortController` timeout of `requestTimeoutMs`. It returns `{results, model, revision}` mapped back to the item IDs, or `{error: "offline"}` on a network failure or timeout, or `{error: "http", status}` on any response other than 2xx.
        *   **`health`**: `GET {serverUrl}/health`, mapped the same way.
    *   Returns `true` from the listener, so the reply can be sent asynchronously.
    *   No state is kept between messages, since the service worker can be stopped at any time.

#### 20. `./extension/popup/popup.html`, `./extension/popup/popup.js`, `./extension/popup/popup.css` (Create)

*   **Type / Scope**: Extension popup.
*   **Proposed Changes**:
    *   **Server status:** on open, it sends `health` to the background. It shows "Server: connected — model@rev on device, bands <0.30 / ≥0.85, min 50 words", or "Server: not reachable — run `uvicorn server.app:app --host 127.0.0.1 --port 8765`".
    *   **Page stats:** it queries the active tab with `chrome.tabs.query({active: true, currentWindow: true})` and sends it `{type: "stats"}`. It shows the counts. If `isFeedPage` is true and found is 0, it shows the selectors-out-of-date warning. If the tab isn't LinkedIn, so there's no content script to reply, it shows "Open linkedin.com/feed".
    *   Plain HTML and CSS, with no frameworks.

#### 21. `./tests/test_bands.py` (Create)

*   **Type / Scope**: Unit tests (pytest).
*   **Proposed Changes**:
    *   `count_words` on empty, single-word and whitespace-heavy text.
    *   `assign_band` at each boundary: exactly `min_words - 1` and `min_words`; `p_ai` just below and exactly at `HUMAN_BELOW` and `AI_AT_OR_ABOVE`.

#### 22. `./tests/test_app.py` (Create)

*   **Type / Scope**: API tests using FastAPI `TestClient` and a fake detector.
*   **Proposed Changes**: the fake returns `p_ai` from a dict keyed by text. The tests cover:
    *   `/health` fields.
    *   `/score` keeps request order and assigns bands.
    *   Short texts skip the detector: the fake asserts it was never called for them.
    *   An allowed `chrome-extension://<id>` Origin returns `200`. Another extension's origin and `https://www.linkedin.com` both return `403`. A request with no Origin returns `200`.
    *   `Host: evil.example` returns `400`.
    *   0 texts, 17 texts, or a 20,001-character text each return `422`.

#### 23. `./tests/test_evaluate.py` (Create)

*   **Type / Scope**: Unit tests.
*   **Proposed Changes**:
    *   `wilson_interval` checked against known values. For example, 1 of 25 gives about (0.007, 0.195), and 0 of 25 has a lower bound of 0.
    *   The metrics function on a small in-memory list, using a fake scorer: false-positive rate, detection rate and band shares. `too_short` posts must be left out of the denominators.

#### 24. `./tests/test_extension_id.py` (Create)

*   **Type / Scope**: Consistency test.
*   **Proposed Changes**: checks that the ID computed by `scripts/extension_id.py` from the manifest `key` equals `server.config.DEFAULT_EXTENSION_ID`. This catches a key change that wasn't carried through to the server.

#### 25. `./README.md` (Modify)

*   **Type / Scope**: User documentation.
*   **Proposed Changes**: rewrite with these sections:
    1.  **What it does:** authorship estimate, the three bands, and what it isn't (proof).
    2.  **How it works:** the diagram, kept short.
    3.  **Requirements:** Python 3.10+ and Chrome. Apple silicon or a CUDA GPU is optional.
    4.  **Local setup:**
        1.  Create a virtual environment and run `pip install -r requirements.txt`.
        2.  Run `python scripts/download_model.py`.
        3.  Start the server with `uvicorn server.app:app --host 127.0.0.1 --port 8765`.
        4.  Check it with `curl http://127.0.0.1:8765/health`.
    5.  **Install in Chrome:**
        1.  Open `chrome://extensions`.
        2.  Turn on Developer mode.
        3.  Click Load unpacked and pick `extension/`.
        4.  Check that the ID matches the one in the README.
        5.  Pin the extension and open the popup.
    6.  **Using it:** what each badge means, and the tooltip.
    7.  **Measuring accuracy:** the JSONL format, `python scripts/evaluate.py`, and why at least 300 human posts are needed.
    8.  **Troubleshooting:**
        *   offline badges
        *   "0 posts found"
        *   `403` errors: a fork with a different key needs `UNSLOP_EXTENSION_ID`
        *   the model folder is missing
    9.  **Updating:** `git pull`, reload the extension, restart the server.
    10. **For forks:** generate your own key with `openssl`, put the public key in the manifest, run `scripts/extension_id.py`, and set `UNSLOP_EXTENSION_ID`.
    11. **Privacy and LinkedIn risk:** what leaves the browser (nothing beyond `127.0.0.1`), and the fact that LinkedIn's User Agreement forbids extensions that scrape or change the site, so members use it at their own risk.

#### 26. `./specs/designs/unslop.md` (Create, at finalization)

*   **Type / Scope**: Design document.
*   **Proposed Changes**: the finalized copy of this draft, written in Step 6.

### Files added after v1

#### 27. `./extension/src/selectors.js` (Modify)

*   **Type / Scope**: LinkedIn markup.
*   **Proposed Changes**: support the server-driven feed, as described in "How a post gets a badge". Keep the classic `data-urn` selectors as a fallback.

#### 28. `./tests/fixtures/linkedin-sdui-feed.html` (Create)

*   **Type / Scope**: Saved page structure, with placeholder text only, plus in-page checks.
*   **Proposed Changes**: covers posts with and without the activity URN, the "…more" button, a comment, a reshare and an ad with no menu. Opening the file in Chrome runs 8 checks on `selectors.js`.

#### 29. `./extension/popup/*` (Modify)

*   **Type / Scope**: Popup.
*   **Proposed Changes**:
    *   **Check your draft:** a box that scores pasted text through the same `score` message.
    *   **Check for slop:** the switch, saved in `chrome.storage.local`, plus a line saying which slop models the server has loaded.

#### 30. `./server/signals.py` (Create)

*   **Type / Scope**: Optional slop models.
*   **Proposed Changes**:
    *   `QualityClassifier` and `ClickbaitClassifier`, each with its own lock and returning plain Python values.
    *   `Signals.load()` loads whichever model folders exist.
    *   `Signals.loaded()` reports them to `/health`.

#### 31. `./server/slop.py` (Create)

*   **Type / Scope**: Pure functions.
*   **Proposed Changes**:
    *   `rule_reasons(text)` runs the four rules.
    *   `signal_reasons(signals)` turns model outputs into reasons.
    *   `slop_verdict(text, signals)` returns `{verdict, reasons}`.

#### 32. `./server/app.py`, `./server/config.py`, `./server/bands.py` (Modify)

*   **Type / Scope**: Server.
*   **Proposed Changes**:
    *   `ScoreRequest.slop` flag; `ScoreResult.signals` and `ScoreResult.slop`; `/health` lists the loaded signal models.
    *   Model IDs, pinned revisions and folders in `config.py`.
    *   `quality_label` and `clickbait_label` in `bands.py`.

#### 33. `./scripts/download_model.py` (Modify)

*   **Type / Scope**: Downloads.
*   **Proposed Changes**: a `--with-signals` flag downloads both slop models, pinned. It also downloads only `config.json` of `microsoft/deberta-v3-base`, saved as `base-config.json`.

#### 34. `./extension/manifest.json`, `./extension/src/{background,content,badge}.js`, `./extension/src/badge.css` (Modify)

*   **Type / Scope**: Extension.
*   **Proposed Changes**:
    *   the `storage` permission
    *   the `slop` flag passed to the server
    *   re-scoring when the switch changes
    *   the slop badge with its reasons shown as text

#### 35. `./tests/test_slop.py`, `./tests/test_app.py`, `./tests/test_bands.py`, `./tests/test_extension_id.py` (Create / Modify)

*   **Type / Scope**: Tests.
*   **Proposed Changes**:
    *   each rule, and the verdict counts
    *   no slop work unless the request asks for it
    *   rules-only verdicts when no models are downloaded
    *   no slop for short posts
    *   the manifest asks only for `storage`

#### 36. `./scripts/evaluate.py` (Modify, not yet built)

*   **Type / Scope**: Measurement.
*   **Proposed Changes**: an optional `slop` field per line, and per-reason and combined slop rates, as described in "Measuring the slop check". This is the gate for adding any candidate model.

### Implementation steps that are not files

*   **Generate the extension key pair once with `openssl`.**
    *   Put the base64 public key in `manifest.json`.
    *   Move the private `.pem` outside the repo, to `~/.unslop/unslop-extension.pem`.
    *   Compute the ID with `scripts/extension_id.py` and set `DEFAULT_EXTENSION_ID`.
*   **Resolve the current commit SHA** of `rasbt/ai-text-detector-modernbert` with `huggingface_hub.HfApi().model_info(...).sha` and set `MODEL_REVISION`. If a local `models/` folder already exists, record which revision it is.
*   **Confirm the LinkedIn selectors** against a logged-in feed page and record the check date in `selectors.js`.

### Verification Plan

*   **Unit and API tests**: `pytest`. All of `tests/` must pass without the model downloaded, since every test uses a fake detector.
*   **Syntax check (JS)**: `node --check` on every file in `extension/src/` and `extension/popup/`, if Node is installed. Otherwise, loading the extension in Chrome is the check, and errors show on `chrome://extensions`.
*   **Scoring parity**:
    1.  Run `python ai-detector.py --text "<sample>"`.
    2.  Run `curl -s -X POST http://127.0.0.1:8765/score -H 'Content-Type: application/json' -d '{"texts":["<sample>"]}'` with the same text.
    3.  `ai_score / 100` must equal `p_ai` to 4 decimal places.
*   **Security checks** (manual `curl`):
    *   `-H 'Origin: https://www.linkedin.com'` returns `403`.
    *   `-H 'Host: evil.example'` returns `400`.
    *   `lsof -iTCP:8765 -sTCP:LISTEN` shows only `127.0.0.1`.
*   **End-to-end (manual)**: run CUJs 1 to 4 in Chrome on a logged-in LinkedIn feed.
    *   Badges appear after about 1 second of dwell.
    *   Scrolling back doesn't add requests (check the server log count).
    *   Stopping the server gives *offline* badges and the popup warning.
    *   Restarting it lets posts recover when they come back into view.
*   **Evaluation script**: `python scripts/evaluate.py data/example_labelled.jsonl` runs, prints the small-sample warning, and exits with code 0.

--------------------------------------------------------------------------------

*Drafted with EGM*
