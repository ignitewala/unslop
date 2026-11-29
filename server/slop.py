"""Turn slop signals into a verdict with readable reasons.

Slop is a judgement, not a fact, so every verdict carries the reasons behind
it. Reasons come from these sources:

* Model signals (optional): the quality classifier says "low", or the
  clickbait classifier flags the post's opening lines.
* Zero-shot labels (optional): hypotheses in config.ZEROSHOT_LABELS that the
  post matches. A "counter" label, such as specific first-hand detail, is
  evidence against slop and cancels one reason.
* Rules: patterns a reader can check by looking at the post.

Each reason counts once. Reasons minus counter-reasons: two or more make
"likely_slop", one makes "some_signs", zero or less makes "no_signs". The
thresholds are starting guesses.
"""

import re
from typing import Literal

from server import config

SlopVerdict = Literal["likely_slop", "some_signs", "no_signs"]

LIKELY_SLOP_AT = 2

ENGAGEMENT_BAIT = re.compile(
    r"\b(agree\s*\?|thoughts\s*\?|what do you think\s*\?|comment\s+[\"'“]?\w+[\"'”]?\s+(below|and)|"
    r"repost if|♻️|follow (me )?for more|drop a [\"'“]?\w+|like if|tag someone|"
    r"who else|let me know in the comments)",
    re.IGNORECASE,
)
EMOJI_BULLET = re.compile(r"^\s*(?:[☀-➿\U0001F300-\U0001FAFF]️?|[→➡•▪︎])\s*\S")
SENTENCE_END = re.compile(r"[.!?…]")

ONE_LINE_MIN_PARAGRAPHS = 8
ONE_LINE_SHARE = 0.6
ONE_LINE_MAX_WORDS = 15
EMOJI_BULLET_MIN = 3
HASHTAG_MIN = 12


def rule_reasons(text: str) -> list[str]:
    reasons = []

    bait = ENGAGEMENT_BAIT.search(text)
    if bait:
        reasons.append(f"engagement bait (“{bait.group(0).strip()}”)")

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
    short = [
        p
        for p in paragraphs
        if len(p.split()) <= ONE_LINE_MAX_WORDS and len(SENTENCE_END.findall(p.rstrip(".!?…"))) == 0
    ]
    if len(paragraphs) >= ONE_LINE_MIN_PARAGRAPHS and len(short) / len(paragraphs) >= ONE_LINE_SHARE:
        reasons.append(f"{len(short)} of {len(paragraphs)} paragraphs are a single short line")

    bullets = sum(1 for p in paragraphs if EMOJI_BULLET.match(p))
    if bullets >= EMOJI_BULLET_MIN:
        reasons.append(f"{bullets} emoji bullet points")

    hashtags = len(re.findall(r"(?<!\w)#\w+", text))
    if hashtags >= HASHTAG_MIN:
        reasons.append(f"{hashtags} hashtags")

    return reasons


def zeroshot_reasons(scores: dict[str, float] | None) -> tuple[list[str], list[str]]:
    """(reasons, counter_reasons) for labels at or above the threshold."""
    reasons, counter = [], []
    if not scores:
        return reasons, counter
    for label in config.ZEROSHOT_LABELS:
        p = scores.get(label["key"])
        if p is None or p < config.ZEROSHOT_AT_OR_ABOVE:
            continue
        text = f"{label['reason']} ({p:.2f})"
        (counter if label["effect"] == "counter" else reasons).append(text)
    return reasons, counter


def signal_reasons(signals: dict | None) -> list[str]:
    reasons = []
    if not signals:
        return reasons
    quality = signals.get("quality")
    if quality and quality["label"] == "low":
        reasons.append(f"quality model rates it low ({quality['probabilities']['low']:.2f})")
    clickbait = signals.get("clickbait")
    if clickbait and clickbait["label"] == "likely":
        reasons.append(f"opening reads as clickbait ({clickbait['p_clickbait']:.2f})")
    return reasons


def slop_verdict(text: str, signals: dict | None) -> dict:
    zs_reasons, counter = zeroshot_reasons((signals or {}).get("zeroshot"))
    reasons = signal_reasons(signals) + zs_reasons + rule_reasons(text)
    net = len(reasons) - len(counter)
    if net >= LIKELY_SLOP_AT:
        verdict: SlopVerdict = "likely_slop"
    elif net >= 1:
        verdict = "some_signs"
    else:
        verdict = "no_signs"
    return {"verdict": verdict, "reasons": reasons, "counter_reasons": counter}
