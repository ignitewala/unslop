# Unslop: AI-Authorship Badges for LinkedIn Posts

* **Author:** sujoyIITJ
* **Date:** 2026-11-28

## Overview

Unslop is a free, open-source Chrome extension (Manifest V3) that adds a badge to each LinkedIn feed post estimating whether a machine wrote it. It is for a small private group who install it themselves from GitHub. The question it answers is about authorship ("was this text machine-generated?"), not about style or quality.

The default plan runs a ModernBERT-base AI-text detector (`rasbt/ai-text-detector-modernbert`, about 149M parameters) inside the browser, so post text never leaves the user's computer. A hosted classifier (Jev from TypeSafe AI, or a free hosted model) was put forward as an optional mode. The author checks accuracy against posts they label by hand.

Why build it: the author is annoyed by AI-written posts in their feed and wants to spot them at a glance.

## Analysis

Seven independent reviewers looked at the idea, each through one lens: cutting complexity, cost and compute, user experience, breakage, measuring accuracy, long-term maintenance, and resolving trade-offs. Their findings are combined below, most serious first.

### 1. Similar extensions already exist; test them before building

The Chrome Web Store already has several LinkedIn "AI post" badge extensions: *LinkedIn AI Post Detector* (one version says it runs locally and is free), *Slop or Not!* (uses 14 heuristics), *slopstop*, *Litmus*, and Rutgers' *Social AI Feed Detector*. Finding posts on the page, adding a badge, and showing a score is most of the work, and others have done it.

**Implication:** before writing extension code, run two or three of these on your labelled posts. Build only if they all fall short in a way you can name. If you do build, check whether one of the open-source ones can be forked.

### 2. The 99.71% accuracy figure will not hold on LinkedIn, and 50 posts can't measure the real figure

- The 99.71% comes from the model's own validation data (`human-vs-ai-50k`), which is not LinkedIn text. LinkedIn posts are short, use lots of line breaks and emoji, follow templates, and are often AI drafts that a person then edited. AI-text detectors are known to be weakest on exactly this kind of text, and on writing by non-native English speakers.
- **No ground truth.** You can't know for sure who wrote a stranger's post. Usable stand-ins:
  - *Human examples:* posts from before November 2022, when ChatGPT launched, and posts that members of the group confirm they wrote themselves.
  - *AI examples:* posts you generate with several different LLMs from realistic LinkedIn prompts, including versions you then edit lightly.
- **50 posts are too few.** If 25 of them are human-written and the detector wrongly flags 1, the true false-positive rate could plausibly be anywhere from about 1% to 20%. A cut-off picked from 25 human posts is mostly noise. Since wrongly accusing a real person is the worst outcome, aim for **300 or more human-written posts**. Pick the cut-off for a target false-positive rate (for example 2–5%) and publish the margin of error next to it.
- **Base rate matters.** If 10% of the feed is AI-written, a detector that catches 95% of AI posts and wrongly flags 5% of human posts will be wrong about half the time when it says "AI."
- **Decide the stop condition before testing.** Example: if more than 10% of human posts are flagged, or overall accuracy is under 85%, drop ModernBERT or the whole project.

### 3. A percentage badge will be read as a verdict

All seven reviewers raised this. A badge reading "87% AI" looks like a measured probability. It is really an uncalibrated model output: a number that hasn't been checked against real-world rates, so 87% doesn't mean 87 in 100 such posts are AI-written. The model card itself says its score is not proof. In a small group, a badge on a colleague's post becomes an accusation that gets screenshotted.

**Suggested badge design:**
- Three bands: *likely human / unclear / likely AI*. "Unclear" should be the common result.
- No score at all for posts too short to judge (under about 50–80 words), mostly emoji or hashtags, not in English, or mostly an image, carousel, or video.
- A tooltip showing word count, model name and version, and the measured error rate ("wrong on about X% of our test posts").
- Every badge says which engine produced it.

### 4. Running the model in the browser is the hard part

These figures are the reviewers' estimates, not measured; check them in a prototype.

| Item | Estimate |
| --- | --- |
| Model download | ~600 MB full precision, ~150 MB 8-bit, ~90 MB 4-bit |
| Memory once loaded | ~300–600 MB |
| Time per post | ~20–60 ms with WebGPU; ~150–500 ms on a laptop CPU (WASM) |
| Posts per scroll session | 50–200, with bursts of 5–10 per second |

Constraints:
- The rasbt checkpoint probably has no ONNX export, the format browser runtimes need. You'd have to convert and quantize it yourself, and quantizing can shift the scores, so compare the 8-bit and full-precision scores on your test set.
- Chrome shuts down an MV3 service worker after about 30 seconds of inactivity, so it can't keep the model loaded. Run the model in one **offscreen document** (an invisible extension page that can stay open) and free it after a few minutes with no LinkedIn tab open.
- MV3 doesn't allow remotely hosted code. Bundle a pinned runtime version and fetch only the model weights, from a GitHub release, with a checksum check. Cache them in the browser.

**Ways to keep the load down:**
- **Score lazily:** only posts that stay on screen for about 1–1.5 seconds.
- **Cache** each result by LinkedIn's post ID (`urn:li:activity`).
- **One at a time:** score posts in a queue, truncated to 512 tokens.
- **Cascade:** cheap length checks first, the model only on posts that pass. One reviewer also suggested a middle step that measures how predictable the text is to a small language model (the "Binoculars" method). That is unproven here and goes on the list of things to test, not the plan.

Running locally costs each member nothing.

### 5. Hosted mode is a quota trap and a privacy problem

- Hugging Face's free inference tier now comes with small monthly credits, and community models like rasbt's are often not deployed there.
- Free Spaces go to sleep when idle (30–60 seconds to wake up) and serve every user from one shared queue.
- I found no evidence that Jev has a free tier. Coverage suggests it is a general-purpose closed-label classifier, so it probably won't beat a detector built for this one task.
- Every hosted call sends *other people's* posts to a third party.
- Different engines produce scores on different scales, so their results can't be compared directly.

The cost, cutting-complexity, and trade-off reviewers all said to **leave hosted mode out of v1**.

### 6. LinkedIn breakage and account risk

- **Terms of Service:** LinkedIn's User Agreement forbids scraping and extensions that change the site. LinkedIn is reported to detect installed extensions by probing for their files, and it restricts accounts it flags. Each member takes that risk on their own account. To reduce it:
  - Expose no `web_accessible_resources`.
  - Read only posts that are on screen, store nothing, and make no network calls by default.
  - State the risk plainly in the README.
- **Page structure changes:** LinkedIn's class names are generated and change without warning. The feed loads as you scroll and reuses page elements, so a badge can end up on the wrong post. To handle this:
  - Anchor on stable attributes (`data-urn`, ARIA roles) and keep all selectors in one file.
  - Tie each result to the post ID, not the page element.
  - When a selector doesn't match, show nothing rather than a wrong badge.
  - Show a "0 posts detected" warning when the selectors stop matching.
  - Keep saved copies of the feed's HTML as test fixtures.
- **Text extraction:** posts cut off by "see more" give partial text, and reposts mix two authors. Score only the full post text, and score the resharer's note and the original separately. Skip comments.
- **Updates:** extensions installed unpacked from GitHub never update automatically, so members get stuck on broken selectors. Either use an **unlisted Chrome Web Store listing** (which updates automatically), or publish tagged GitHub releases and show an "update available" check in the popup.

### 7. Maintenance: the detector will go stale

- The checkpoint learned from older AI models' writing. Text from newer models will slowly start to pass as human, and nobody will notice unless the test set is re-run.
- **Make the engine swappable from day one.** Use one interface, `score(text) -> {p_ai, model_id, version}`. Keep the model URL, its pinned commit hash, and the band cut-offs in config, not in code.
- **Keep the labelled set in the repo** as a regression test. Re-score it on every release and once a quarter, and show a "last validated" date in the tooltip.
- **Assume you won't retrain the model yourself.** The realistic plan is to swap in someone else's newer checkpoint when this one goes stale.

### 8. Observability without collecting data

- A **local diagnostics panel** in the popup showing:
  - posts seen, scored, and skipped, each with its reason (selector miss, too short, model not loaded, out of memory)
  - model load time
  - typical and slowest time per post (p50 and p95)
- A **"copy diagnostics"** button that copies counts only: no post text, no URLs.
- A **"disagree"** button on each badge that saves the label locally. Post text is saved only if the user agrees. An "export feedback as JSON" option lets members attach their labels to a GitHub issue themselves. Nothing is sent automatically.
- Later, this feedback could feed a shared label set (a GitHub repo or gist), growing the test set and possibly allowing a LinkedIn-specific fine-tune.

### The underlying trade-offs and the target

The design was accepting three trade-offs:

- **Accuracy vs. running locally:** one large model scoring every post.
- **A confident score vs. honesty about uncertainty.**
- **Generic training data vs. LinkedIn's own style of writing.**

Each has a fix in the sections above: lazy scoring plus caching plus a cascade for the first, bands with an "unclear" default for the second, and a group-grown LinkedIn label set for the third.

**The target result:** posts you scroll past cost nothing. Posts you stop to read get a cached or quick answer. The heavy model runs only on posts that pass the cheap checks. Every badge can say "unclear," and the tool gets better on LinkedIn text over time from the group's own corrections, with no server.

## Goals vs. Non-Goals

* **In-Scope Goals:**
  * Estimate whether a LinkedIn feed post was machine-written and show it as a banded badge with its reasons and a measured error rate.
  * Run entirely in the browser by default. Post text never leaves the device, and running it costs nothing.
  * Install from GitHub or an unlisted Web Store listing, with a short setup guide and a visible progress bar while the model downloads.
  * A labelled test set kept in the repo, with a scoring script that reports the false-positive rate and its margin of error.
  * A swappable engine interface; LinkedIn selectors isolated in one file; local diagnostics.
* **Out-of-Scope Non-Goals:**
  * Judging style or quality: human-written "broetry" or engagement bait is not the target.
  * Any claim of proof of authorship.
  * Hosted or third-party scoring in v1, including Jev and free Hugging Face hosting.
  * Scoring comments, non-English posts, or image, carousel, and video posts with little text.
  * Hiding or blurring posts automatically. A possible later option, not v1.
  * Retraining the detector yourself.
  * Collecting any data off the device.

## Alternatives Weighed

* **Detecting style instead of authorship** (rules for short lines, "Here's the thing:", emoji bullets). *Rejected by author as the goal:* the author wants to detect authorship. It may still be useful as a cheap pre-filter or as a baseline that ModernBERT has to beat (open question).
* **Jev (TypeSafe AI) as the main engine.** *Rejected by author:* it is a hosted, third-party service, so it isn't free or local. It's a general-purpose classifier, unlikely to beat a detector built for the task. Its pricing and API could change at any time.
* **Free hosted models (Hugging Face inference or Spaces) as the default.** *Rejected by author:* there are quota and credit limits, Spaces sleep when idle, and post text would leave the device.
* **Hosted engine as an optional mode in v1.** *Recommended for removal by the reviewers; decision pending.* It adds a second code path, a privacy disclosure, and scores that can't be compared with the local engine's.
* **Raw percentage badge.** *Recommended for replacement with three bands by every reviewer; decision pending.*
* **Building from scratch vs. using or forking an existing extension.** *Open:* to be decided after testing existing extensions on the labelled set.

## Existing Extensions Checked (2026-11-28)

None of the nine LinkedIn AI-label extensions found uses `rasbt/ai-text-detector-modernbert`, and none publishes an accuracy figure measured on LinkedIn posts. All but one have fewer than 25 users.

* **Pattern rules:** LinkedIn AI Post Detector, slopstop, Slop or Not!, LinkedLens. Fast and local, but they detect a style, not who wrote the post.
* **Rules first, then a model in the browser:** HumanSignal (open source, `github.com/z26zheng/HumanSignal`). It runs `onnx-community/tmr-ai-text-detector-ONNX`, a RoBERTa model compressed to 4-bit, through `@huggingface/transformers` in an offscreen document. The extension is 199 MB.
* **Online services:** Litmus (GPTZero API, paid key; tracks each author's AI rate), Slopdetector (an LLM of your choice, including LM Studio running locally), and Rutgers' Social AI Feed Detector (Pangram; research participants only).
* **Ideas to borrow:** "too short to score" (Rutgers), showing which signals fired (slopstop), and an AI rate for each author over several posts (Litmus).
* **Other ready-to-use models:** `onnx-community/answerdotai-ModernBERT-base-ai-detector-ONNX` (a ModernBERT detector already converted for transformers.js) and HumanSignal's TMR model. The rasbt model has no ONNX version and its examples are Python only.

## Key Decisions & Staging for Next Steps

**Decided:**
1. Target: machine authorship, not style.
2. Display: one badge per post.
3. Distribution: free, open source, for a private group who install it themselves.
4. Engine: local first; anything hosted only if it's free and the user opts in.
5. **v1 engine: a local FastAPI server on `127.0.0.1`** running `rasbt/ai-text-detector-modernbert` with PyTorch. This avoids converting the model to ONNX and lets the evaluation script and the extension share one scoring path.
6. **The extension's background service worker makes the call to the server** (via `host_permissions` for `http://127.0.0.1:8000/*`). The content script on LinkedIn sends post text to the service worker with `chrome.runtime.sendMessage`. If the content script called the server directly, Chrome's Private Network Access rules and CORS would block it.
7. **The server accepts only requests whose `Origin` header is the extension's own `chrome-extension://<id>`.** It binds to `127.0.0.1`, never `0.0.0.0`.
8. **Engine behind a `score(texts) -> {p_ai[], model}` interface,** so an in-browser ONNX engine (HumanSignal's approach) can be added later without touching the badge code.
9. **When the server is not running, badges show an "offline" state** rather than disappearing.

**Proposed staging (each stage must pass before the next):**

0. **Check what exists (about 1 evening).** Install 2–3 of the existing extensions and note how they behave on your feed.
1. **Build the test set.** At least 300 human-written posts (from before November 2022, plus ones group members confirm they wrote) and a similar number of AI-generated or AI-edited ones. Save the text locally, keep it in the repo, and leave out authors' names.
2. **Test offline (about 20 lines of Python).** Score the set with ModernBERT, the existing extensions, and a simple heuristic baseline. Set the stop condition *before* looking at the results. Choose band cut-offs for a target false-positive rate. Compare the 8-bit and full-precision models.
3. **Prototype the extension (only if step 2 passes):**
   - an offscreen document holding the 8-bit ONNX model
   - lazy, queued, cached scoring
   - three-band badges with reasons
   - all selectors in one file
   - local diagnostics and the "disagree" button
4. **Distribute:** an unlisted Web Store listing or GitHub releases with an update check, plus a README covering the LinkedIn ToS risk and the error rate.

**Open questions for `/egm-draft`:**
* Is three bands with "unclear" as the default acceptable to the author, or do they want a number?
* Does hosted mode stay out of v1?
* What is the minimum word count below which posts get no badge?
* Build from scratch or fork an existing open-source extension?
* Is a Binoculars-style zero-shot check worth testing in step 2?
