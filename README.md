# unslop

A Chrome extension that puts two labels on LinkedIn posts:

* **Was it written by AI?** An estimate from [`rasbt/ai-text-detector-modernbert`](https://huggingface.co/rasbt/ai-text-detector-modernbert), a ModernBERT classifier. AI-written isn't a problem in itself; the label is there so you know.
* **Is it slop?** A separate check that always shows its reasons, such as "humble brag", "story told to sell a lesson" or "engagement bait (“Agree?”)". People write slop too, so this is judged on its own.

Everything runs in a small server **on your own computer**. Post text goes from the LinkedIn tab to `127.0.0.1` and nowhere else.

> **Labels are estimates, not proof.** AI-text detectors are least reliable on short posts and on posts a person has edited. The model's reported 99.7% accuracy was measured on its own test data, not on LinkedIn. In our own small test, it called four of six AI-written posts "likely human". See [Measuring accuracy](#measuring-accuracy).

## What you see on a post

```text
[Likely AI] [Slop]
list of lessons (0.99) · opening reads as clickbait (0.65) · engagement bait (“Agree?”)
```

### AI badge

| Badge | Meaning |
| --- | --- |
| **Likely human** | AI probability below 0.30 |
| **Unclear** | between 0.30 and 0.85; expect this one often |
| **Likely AI** | AI probability 0.85 or higher |
| **Too short** | under 50 words: too little text to judge |
| **Not English** | the models were trained on English only |
| **Checking…** | waiting for the server |
| **Unslop offline** | the local server isn't running |
| **Unslop error** | the server returned an error |

Hover a badge to see the raw probability, the word and token counts, and the model version. The cut-offs are starting guesses; they're in [`server/config.py`](server/config.py).

### Slop label

**Check for slop** is on by default. You can turn it off in the Unslop popup if you only want the AI badge. The label is **Slop**, **Some slop signs** or **No slop signs**, with the reasons printed underneath. Reasons come from:

* **Rules you can check by eye:** engagement bait ("Agree?", "Repost if…", "Drop a…"), mostly one-line paragraphs, 3+ emoji bullet points, and 12+ hashtags.
* **A zero-shot model,** [`MoritzLaurer/deberta-v3-base-zeroshot-v2.0`](https://huggingface.co/MoritzLaurer/deberta-v3-base-zeroshot-v2.0), which checks each post against labels written for LinkedIn:

  | Label | Counts as |
  | --- | --- |
  | list of lessons | slop |
  | story told to sell a lesson | slop |
  | humble brag | slop |
  | sales pitch | slop |
  | describes a specific problem and how it was solved | **against** slop: cancels one reason, shown as "but: …" |

  The labels are `ZEROSHOT_LABELS` in [`server/config.py`](server/config.py). You can reword them without retraining, but check the new wording on a few posts you've labelled first, because small changes can swing the scores a lot.
* **Two more models:** [`nvidia/quality-classifier-deberta`](https://huggingface.co/nvidia/quality-classifier-deberta) adds a reason when it rates the text **Low**. [`ENTUM-AI/roberta-clickbait-classifier`](https://huggingface.co/ENTUM-AI/roberta-clickbait-classifier) adds one when it flags the post's opening lines as clickbait.

Each model works only if it's downloaded (see [Local setup](#local-setup)). Without them, the slop label uses the rules alone, and the popup says so.

**Verdict:** count the reasons, then subtract the "but" reasons. Two or more gives **Slop**, and one gives **Some slop signs**.

**Be careful with this label.** Slop is a judgement, not a fact, and none of these models was trained on LinkedIn posts. On six hand-written test posts:
* The zero-shot labels picked out the humble brag, the sales pitch and the "lesson" posts, and recognised a specific technical post as not slop.
* The quality and clickbait models added little: the quality model rated a generic AI-written leadership post **High**.
* Labels about vagueness ("generic advice", "platitudes") scored near zero even on obviously generic text, so they were dropped.

Six posts prove nothing, so treat model reasons as hints. The full wording tests are in the [design](specs/designs/unslop.md).

## The popup

Click the Unslop icon in the toolbar. The popup has four parts:

* **Check for slop:** the on/off switch. Changing it re-scores the posts on screen.
* **Check your draft:** paste a post before you publish it to see the labels it would get (see [Checking your own draft](#checking-your-own-draft-before-you-post)).
* **Server:** whether the local server is connected, which models it loaded, and the start command if it isn't running.
* **This page:** how many posts were found, scored or skipped on the current LinkedIn page, and a warning if none were found.

## How it works

```text
LinkedIn tab                      Extension service worker          Your computer
content script ── post text ───►  background.js  ──── HTTP ────►   FastAPI on 127.0.0.1:8765
(finds posts,                     (the only part that                ├─ AI detector (ModernBERT)
 draws labels)  ◄── labels ─────   calls the server)  ◄────────     ├─ rules (server/slop.py)
                                                                     └─ optional slop models
```

* **Which posts get scored:** only posts that stay on screen for about 1 second. Each is scored once per page load, and long posts are scored in full, not just the part above "…more".
* **Which models run:** the server runs the slop models only when the switch is on. AI badge alone: about 15 ms per post on Apple silicon. With all four models: about 70 ms.
* **Who can call the server:** it listens only on `127.0.0.1` and accepts requests only from this extension, by checking the `Origin` header against the extension's fixed ID.
* **Where the logic lives:** cut-offs, rules and verdicts all live on the server, so `scripts/evaluate.py` measures exactly what the labels show.

The full design is in [specs/designs/unslop.md](specs/designs/unslop.md).

### Project layout

| Path | What's there |
| --- | --- |
| `server/` | FastAPI app (`app.py`), AI detector (`detector.py`), slop models (`signals.py`), rules and verdict (`slop.py`), every setting (`config.py`) |
| `extension/` | Chrome extension (Manifest V3): `src/selectors.js` is the only file that knows LinkedIn's page layout |
| `scripts/` | `download_model.py`, `evaluate.py`, `extension_id.py` |
| `ai-detector.py` | Command-line AI detector, with the same scores as the server |
| `tests/` | pytest suite, and `fixtures/linkedin-sdui-feed.html` for checking the selectors |
| `specs/` | The design document |
| `assets/` | Screenshots used in this README |
| `data/` | Your labelled posts (git ignores them; only the format example is committed) |

## Requirements

* Python 3.10 or newer
* Google Chrome (or another Chromium browser that supports Manifest V3 extensions)
* Disk space: about 1.5 GB for PyTorch and the AI detector, plus about 1.6 GB for the slop models
* Memory: about 1.5 GB for the server with every model loaded
* Optional: Apple silicon (uses the Metal GPU) or an NVIDIA GPU. A CPU works too, just more slowly.

## Local setup

All commands run from the repository root.

**1. Create a virtual environment and install the dependencies**

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
pip install -r requirements.txt
```

On Windows, activate with `.venv\Scripts\activate` instead.

**2. Download the models**

Everything, including the slop models (about 1.9 GB):

```bash
python scripts/download_model.py --with-signals
```

Or the AI detector only (about 300 MB). The slop label then uses rules alone:

```bash
python scripts/download_model.py
```

Every model is pinned to one Hugging Face commit and saved under `models/`, which git ignores.

**3. Start the server**

```bash
uvicorn server.app:app --host 127.0.0.1 --port 8765
```

Leave this terminal open. You should see:

```text
loaded rasbt/ai-text-detector-modernbert@a6efd4b… on mps
signals: nvidia/quality-classifier-deberta@…, ENTUM-AI/roberta-clickbait-classifier@…, MoritzLaurer/deberta-v3-base-zeroshot-v2.0@…
```

`signals: none downloaded` means the slop label will use rules only.

**4. Check it's working**

```bash
curl http://127.0.0.1:8765/health
```

You should get `{"status":"ok", ...}` and a list of the loaded `signals`. To score some text yourself, with the slop check:

```bash
curl -s -X POST http://127.0.0.1:8765/score -H 'Content-Type: application/json' -d '{"texts":["Paste a post of at least 50 words here..."], "slop": true}'
```

The command-line tool gives the same AI scores:

```bash
python ai-detector.py --text "Paste a post here"
```

## Install in Chrome

1. Open `chrome://extensions`.
2. Turn on **Developer mode** (top right).
3. Click **Load unpacked** and choose the `extension/` folder in this repository.
4. Check that the ID shown under **Unslop** is `ciidmjihkjmbphnihohomidofplelmcp`. Every install has the same ID because it comes from the `key` in `extension/manifest.json`, and the server allows only that ID.
5. Click the puzzle-piece icon in the toolbar and pin **Unslop**.
6. Open [linkedin.com/feed](https://www.linkedin.com/feed/) and scroll. Posts you stop on get "Checking…" and then their labels after about a second.

The extension asks for two permissions: access to `127.0.0.1:8765`, to reach your server, and `storage`, to remember the slop switch.

## Checking your own draft before you post

1. Click the Unslop icon.
2. Paste your draft into **Check your draft**.
3. Click **Check**, or press Cmd+Enter (Ctrl+Enter on Windows/Linux).

You get the labels the post would show in the feed: the AI badge with its probability and word count, plus the slop label and its reasons if the switch is on. The draft goes only to the local server and isn't saved, so it's gone when the popup closes. Drafts under 50 words come back **Too short**.

A clean result doesn't prove a post is human-written. Text drafted with AI and then edited often scores "likely human".

## Measuring accuracy

Neither label has been tested on real LinkedIn posts, so measure them before trusting them.

1. Collect posts into a file such as `data/labelled.jsonl`, one JSON object per line:

   ```json
   {"text": "the full post text", "label": "human"}
   ```

   Use `"label": "ai"` for AI-written posts. Good sources:
   * **Human:** posts from before November 2022, when ChatGPT launched, and posts that friends confirm they wrote themselves.
   * **AI:** posts you generate with several different LLMs from realistic prompts, including some you then edit lightly.

   `data/*.jsonl` is ignored by git, apart from the format example. These are other people's posts, so don't commit them to a public repository.

2. Run:

   ```bash
   python scripts/evaluate.py data/labelled.jsonl
   ```

   The script uses the same scoring code and cut-offs as the server. It reports:
   * the **false-positive rate**: human posts shown as *Likely AI*
   * the **detection rate**: AI posts shown as *Likely AI*

   Each comes with a 95% confidence interval. It also shows how often each badge appears for each label, and a table of rates across different cut-offs, which helps you choose `AI_AT_OR_ABOVE`.

3. You need **at least 300 human-written posts** for the false-positive rate to mean much. With 25, a single mistake gives a range of roughly 1% to 20%. Try other cut-offs with `--human-below`, `--ai-at-or-above` and `--min-words`. Then put the ones you choose in `server/config.py` and restart the server.

`evaluate.py` doesn't measure the slop label yet. The plan, an extra `"slop": "slop" | "fine"` field per post, is in the [design](specs/designs/unslop.md).

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| Labels say **Unslop offline** | The server isn't running, or it's on a different port. Start it as in step 3. Posts retry the next time they scroll into view. |
| Labels say **Unslop error** | Look at the server terminal. A `403` means the extension ID doesn't match (see [For forks](#for-forks)). |
| AI badge appears but no slop label | Make sure **Check for slop** is on in the popup. If it is, the server may be running older code: stop it and start it again. |
| Popup says "Using rules only" | The slop models aren't downloaded. Run `python scripts/download_model.py --with-signals` and restart the server. |
| Popup says **0 posts found** on the feed | LinkedIn has probably changed its page. Update [`extension/src/selectors.js`](extension/src/selectors.js), the only file that knows LinkedIn's layout. Its header lists what it currently looks for. Check your changes by opening [`tests/fixtures/linkedin-sdui-feed.html`](tests/fixtures/linkedin-sdui-feed.html) in Chrome. |
| Hundreds of `chrome-extension://invalid/` errors in the LinkedIn console | LinkedIn checking for installed extensions, not Unslop. See [LinkedIn's console errors](#linkedins-console-errors). |
| Server fails with `detector-config.json not found` | Run `python scripts/download_model.py`. |
| Server is slow | Check the device in `/health`. `cpu` is slower than `mps` (Apple silicon) or `cuda`. Turning off the slop switch skips the slop models. |
| Labels don't appear after you changed the code | Click the reload icon on the Unslop card in `chrome://extensions`, then reload the LinkedIn tab. |

## LinkedIn's console errors

If you open DevTools on LinkedIn, the console fills with hundreds of red lines like these:

![Console full of "GET chrome-extension://invalid/ net::ERR_FAILED" errors](assets/console-extension-probes.png)

**They don't come from Unslop, and nothing is broken.** LinkedIn's page code checks which extensions you have installed:

1. It tries to load a file from each extension on a long list of known extension IDs, one `fetch` per extension.
2. Chrome blocks every request for a file an extension hasn't made public, and logs the blocked request as `chrome-extension://invalid/` with `net::ERR_FAILED`.
3. If a request succeeded instead, LinkedIn would know that extension is installed.

Expand a line (click ▶) to see where it came from. The call stack shows `window.fetch` in LinkedIn's own bundled scripts (hashed names like `cub1r2m0leeq39spj64ukrqmv`), not in Unslop:

![An expanded error showing window.fetch called from LinkedIn's bundled script](assets/console-probe-source.png)

These errors are a good sign for Unslop. It makes no files public (its manifest has no `web_accessible_resources`), so these checks can't find it.

### Hiding them

You can't stop LinkedIn from making these checks, only stop the console from showing them. Use either:

* **The filter box:** type `-chrome-extension` in the console's filter box. The leading minus hides matching lines, and the count of hidden lines appears on the right:

  ![DevTools console filter set to -chrome-extension, with 138 messages hidden](assets/console-filter-hide.png)

* **By source:** expand one line, right-click LinkedIn's script name in the call stack, and choose **Hide messages from …**.

To check whether Unslop itself has logged anything, use either:

* **The Errors button:** look for one on the Unslop card in `chrome://extensions`. No button means no errors.
* **The filter box:** paste Unslop's ID, `ciidmjihkjmbphnihohomidofplelmcp`, into it to show only Unslop's messages.

## Running the tests

```bash
pytest
```

The tests use fake models, so they don't need anything downloaded.

## Updating

```bash
git pull
```

```bash
python scripts/download_model.py --with-signals
```

The download skips files you already have and fetches any new or re-pinned models. Then restart the server, reload the extension in `chrome://extensions`, and reload any LinkedIn tabs. Unpacked extensions don't update by themselves.

## For forks

If you fork this repository and want your own extension ID:

1. Generate a key pair, and keep the private key outside the repository:

   ```bash
   openssl genrsa -out ~/unslop-extension.pem 2048
   ```

2. Put the base64 public key in the `key` field of `extension/manifest.json`:

   ```bash
   openssl rsa -in ~/unslop-extension.pem -pubout -outform DER | base64 | tr -d '\n'
   ```

3. Print the new ID:

   ```bash
   python scripts/extension_id.py
   ```

4. Either update `DEFAULT_EXTENSION_ID` in `server/config.py`, or start the server with `UNSLOP_EXTENSION_ID=<new id>`.

## Privacy and LinkedIn

* **What leaves your computer:** nothing. The extension makes no requests anywhere except `127.0.0.1:8765`, and every model runs locally.
* **What's stored:** only the on/off setting of the **Check for slop** switch, in Chrome's extension storage. The server doesn't log post text, and drafts you check aren't saved.
* **LinkedIn's terms:** LinkedIn's User Agreement forbids browser extensions that scrape or change the site. LinkedIn is reported to detect some extensions and restrict the accounts that use them. This extension exposes no files LinkedIn could probe for, but **you use it at your own risk**.
