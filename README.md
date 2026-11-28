# unslop

A Chrome extension that estimates whether a LinkedIn post was written by AI, and puts a small badge on it.

The estimate comes from [`rasbt/ai-text-detector-modernbert`](https://huggingface.co/rasbt/ai-text-detector-modernbert), a ModernBERT classifier. It runs in a small server **on your own computer**. Post text goes from the LinkedIn tab to `127.0.0.1` and nowhere else.

> **A badge is an estimate, not proof.** AI-text detectors are least reliable on short posts and on posts a person has edited. The model's reported 99.7% accuracy was measured on its own test data, not on LinkedIn. See [Measuring accuracy](#measuring-accuracy).

## Badges

| Badge | Meaning |
| --- | --- |
| **Likely human** | AI probability below 0.30 |
| **Unclear** | between 0.30 and 0.85; expect this one often |
| **Likely AI** | AI probability 0.85 or higher |
| **Too short** | under 50 words: too little text to judge |
| **Not English** | the detector was trained on English only |
| **Checking…** | waiting for the server |
| **Unslop offline** | the local server isn't running |
| **Unslop error** | the server returned an error |

Hover a badge to see the raw probability, the word and token counts, and the model version. The cut-offs are starting guesses. You can change them in [`server/config.py`](server/config.py).

## Slop check (optional)

**Check for slop** is on by default; turn it off in the Unslop popup if you only want the AI badge. With it on, each post gets a second label, **Slop**, **Some slop signs** or **No slop signs**, with the reasons printed underneath, for example:

> **Slop** · engagement bait (“Agree?”) · 12 of 14 paragraphs are a single short line · 6 hashtags

The reasons come from two sources:

* **Rules you can check by eye:** engagement bait ("Agree?", "Repost if…", "Drop a…"), mostly one-line paragraphs, emoji bullet points, and 5 or more hashtags.
* **Three optional models**, if you download them:
  * [`MoritzLaurer/deberta-v3-base-zeroshot-v2.0`](https://huggingface.co/MoritzLaurer/deberta-v3-base-zeroshot-v2.0) checks each post against labels written for LinkedIn: **list of lessons**, **story told to sell a lesson**, **humble brag** and **sales pitch**. It also checks one label that counts *against* slop: **describes a specific problem and how it was solved**. A match on that label cancels one reason and is shown as "but: …". The labels are in `ZEROSHOT_LABELS` in [`server/config.py`](server/config.py), and you can rewrite them without retraining.
  * [`nvidia/quality-classifier-deberta`](https://huggingface.co/nvidia/quality-classifier-deberta) rates text High, Medium or Low. A **Low** rating counts as a reason.
  * [`ENTUM-AI/roberta-clickbait-classifier`](https://huggingface.co/ENTUM-AI/roberta-clickbait-classifier) reads the first 128 tokens. If it flags the opening as clickbait, that counts as a reason.

```bash
python scripts/download_model.py --with-signals
```

The models add about 1.6 GB of disk space and bring the server to about 1.5 GB of memory. The server loads each one only if it's downloaded. With everything on, a post takes about 70 ms to score on Apple silicon. Reasons minus "but" reasons: two or more give **Slop**, and one gives **Some slop signs**. The switch also applies to **Check your draft**.

**Be careful with these labels.** Slop is a judgement, not a fact. None of the models was trained on LinkedIn posts. On six hand-written test posts:
* The zero-shot labels picked out the humble brag, the sales pitch and the "lesson" posts. They also recognised the specific technical post as not slop.
* The quality and clickbait models added little: the quality model rated a generic AI-written leadership post **High**.
* Labels about vagueness ("generic advice", "platitudes") scored near zero even on obviously generic text, so they were dropped. "List of lessons" catches the common listicle form instead.

Six posts prove nothing, so treat model reasons as hints until they've been measured on posts you've labelled. If you change a label's wording, check it on a few posts you've labelled first. Small wording changes can swing the scores a lot.

## How it works

```text
LinkedIn tab                     Extension service worker          Your computer
content script  ── post text ──► background.js  ── HTTP ──►  FastAPI on 127.0.0.1:8765
(finds posts, draws badges) ◄──  (only part that calls     ◄──  ModernBERT detector
                                  the server)                    (models/ folder)
```

* **Which posts get scored:** only posts that stay on screen for about 1 second, and each one only once per page load.
* **Who can call the server:** the server listens only on `127.0.0.1`. It accepts requests only from this extension, by checking the `Origin` header against the extension's fixed ID.
* **Where the logic lives:** banding happens on the server, so `scripts/evaluate.py` measures exactly what the badges show.

The full design is in [specs/designs/unslop.md](specs/designs/unslop.md).

## Requirements

* Python 3.10 or newer
* Google Chrome (or another Chromium browser that supports Manifest V3 extensions)
* About 1.5 GB of disk space: about 300 MB for the model, the rest for PyTorch (plus about 1.6 GB more for the optional slop models)
* Optional: Apple silicon (uses the Metal GPU) or an NVIDIA GPU. A CPU also works, just more slowly.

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

**2. Download the model (about 300 MB)**

```bash
python scripts/download_model.py
```

The model is pinned to one Hugging Face commit and saved to `models/ai-text-detector-modernbert/`, which git ignores.

**3. Start the server**

```bash
uvicorn server.app:app --host 127.0.0.1 --port 8765
```

Leave this terminal open. You should see a line like `loaded rasbt/ai-text-detector-modernbert@a6efd4b… on mps`.

**4. Check it's working**

```bash
curl http://127.0.0.1:8765/health
```

You should get `{"status":"ok", ...}`. To score some text yourself:

```bash
curl -s -X POST http://127.0.0.1:8765/score -H 'Content-Type: application/json' -d '{"texts":["Paste a post of at least 50 words here..."]}'
```

The command-line tool gives the same scores:

```bash
python ai-detector.py --text "Paste a post here"
```

## Install in Chrome

1. Open `chrome://extensions`.
2. Turn on **Developer mode** (top right).
3. Click **Load unpacked** and choose the `extension/` folder in this repository.
4. Check that the ID shown under **Unslop** is `ciidmjihkjmbphnihohomidofplelmcp`. Every install has the same ID because it comes from the `key` in `extension/manifest.json`, and the server allows only that ID.
5. Click the puzzle-piece icon in the toolbar and pin **Unslop**.
6. Open [linkedin.com/feed](https://www.linkedin.com/feed/) and scroll. Posts you stop on get a badge after about a second.

Click the Unslop icon to see whether the server is connected and how many posts were found, scored or skipped on the current page.

## Checking your own draft before you post

1. Click the Unslop icon.
2. Paste your draft into **Check your draft**.
3. Click **Check**, or press Cmd+Enter (Ctrl+Enter on Windows/Linux).

You get the badge the post would show in the feed, plus the AI probability and the word count. The draft goes only to the local server and isn't saved, so it's gone when the popup closes. Drafts under 50 words come back **Too short**. Like every badge, it's an estimate: a low score doesn't prove a reader will see the post as human-written, and a high one doesn't prove it reads as AI.

## Measuring accuracy

The detector has never been tested on LinkedIn posts, so measure it yourself before trusting the badges.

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

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| Badges say **Unslop offline** | The server isn't running, or it's on a different port. Start it as in step 3. Posts retry the next time they scroll into view. |
| Badges say **Unslop error** | Look at the server terminal. A `403` means the extension ID doesn't match (see [For forks](#for-forks)). |
| Popup says **0 posts found** on the feed | LinkedIn has probably changed its page. Update the selectors in [`extension/src/selectors.js`](extension/src/selectors.js), the only file that knows LinkedIn's markup. |
| Server fails with `detector-config.json not found` | Run `python scripts/download_model.py`. |
| Server is slow | Check the device in `/health`. `cpu` is slower than `mps` (Apple silicon) or `cuda`. |
| Badges don't appear after you changed the code | Click the reload icon on the Unslop card in `chrome://extensions`, then reload the LinkedIn tab. |

## Running the tests

```bash
pytest
```

The tests use a fake detector, so they don't need the model downloaded.

## Updating

```bash
git pull
```

Then reload the extension in `chrome://extensions`, restart the server, and reload any LinkedIn tabs. Unpacked extensions don't update by themselves.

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

* **What leaves your computer:** nothing. The extension makes no requests anywhere except `127.0.0.1:8765`.
* **What's stored:** only the on/off setting of the **Check for slop** switch, in Chrome's extension storage. The server doesn't log post text.
* **LinkedIn's terms:** LinkedIn's User Agreement forbids browser extensions that scrape or change the site. LinkedIn is reported to detect some extensions and restrict the accounts that use them. This extension exposes no files LinkedIn could probe for, but **you use it at your own risk**.
