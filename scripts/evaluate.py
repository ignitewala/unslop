"""Measure the detector on hand-labelled posts.

Input: a JSONL file, one post per line: {"text": "...", "label": "human" | "ai"}
Usage: python scripts/evaluate.py data/labelled.jsonl [--json]
"""

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server import config  # noqa: E402
from server.bands import assign_band, count_words  # noqa: E402

LABELS = ("human", "ai")
BANDS = ("likely_human", "unclear", "likely_ai", "too_short")
MIN_RELIABLE_HUMAN = 300


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion."""
    if n == 0:
        return (0.0, 1.0)
    p = successes / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def read_posts(path: Path) -> tuple[list[dict], list[int]]:
    posts, skipped = [], []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("label") not in LABELS or not isinstance(row.get("text"), str):
            skipped.append(number)
            continue
        posts.append(row)
    return posts, skipped


def rate(successes: int, n: int) -> dict:
    low, high = wilson_interval(successes, n)
    return {"count": successes, "n": n, "rate": successes / n if n else None, "ci95": [low, high]}


def compute_metrics(
    posts: list[dict],
    score: Callable[[str], float],
    human_below: float,
    ai_at_or_above: float,
    min_words: int,
) -> dict:
    scored = []  # (label, band, p_ai or None)
    for post in posts:
        words = count_words(post["text"])
        p_ai = score(post["text"]) if words >= min_words else None
        band = assign_band(p_ai, words, human_below, ai_at_or_above, min_words)
        scored.append((post["label"], band, p_ai))

    counts = Counter(label for label, _, _ in scored)
    band_shares = {
        label: {
            band: sum(1 for lab, b, _ in scored if lab == label and b == band)
            for band in BANDS
        }
        for label in LABELS
    }

    # too_short posts get no verdict, so they are left out of both rates.
    human_p = [p for lab, b, p in scored if lab == "human" and b != "too_short"]
    ai_p = [p for lab, b, p in scored if lab == "ai" and b != "too_short"]

    sweep = []
    for step in range(10):
        cutoff = round(0.50 + 0.05 * step, 2)
        sweep.append(
            {
                "cutoff": cutoff,
                "false_positive": rate(sum(p >= cutoff for p in human_p), len(human_p)),
                "detection": rate(sum(p >= cutoff for p in ai_p), len(ai_p)),
            }
        )

    return {
        "counts": {label: counts.get(label, 0) for label in LABELS},
        "bands_used": {
            "human_below": human_below,
            "ai_at_or_above": ai_at_or_above,
            "min_words": min_words,
        },
        "false_positive": rate(sum(p >= ai_at_or_above for p in human_p), len(human_p)),
        "detection": rate(sum(p >= ai_at_or_above for p in ai_p), len(ai_p)),
        "band_shares": band_shares,
        "sweep": sweep,
        "warning": (
            f"fewer than {MIN_RELIABLE_HUMAN} human posts: the false-positive rate is not reliable"
            if len(human_p) < MIN_RELIABLE_HUMAN
            else None
        ),
    }


def fmt_rate(r: dict) -> str:
    if r["rate"] is None:
        return "n/a (no posts)"
    low, high = r["ci95"]
    return f"{r['rate']:.1%}  ({r['count']}/{r['n']}, 95% CI {low:.1%}–{high:.1%})"


def print_report(metrics: dict, skipped: list[int]) -> None:
    b = metrics["bands_used"]
    print(f"Posts: {metrics['counts']['human']} human, {metrics['counts']['ai']} AI")
    if skipped:
        print(f"Skipped lines with a bad label or text: {skipped}")
    print(
        f"Bands: likely_human < {b['human_below']}, likely_ai >= {b['ai_at_or_above']}, "
        f"min {b['min_words']} words\n"
    )
    print(f"False-positive rate (human posts shown as likely AI): {fmt_rate(metrics['false_positive'])}")
    print(f"Detection rate (AI posts shown as likely AI):        {fmt_rate(metrics['detection'])}\n")

    print("Band shares:")
    for label in LABELS:
        shares = metrics["band_shares"][label]
        total = sum(shares.values()) or 1
        parts = ", ".join(f"{band} {shares[band] / total:.0%}" for band in BANDS)
        print(f"  {label:5}  {parts}")

    print("\nSingle cut-off sweep (p_ai >= cut-off counts as AI):")
    print("  cut-off  false-positive          detection")
    for row in metrics["sweep"]:
        fp, det = row["false_positive"], row["detection"]
        fp_s = f"{fp['rate']:.1%} [{fp['ci95'][0]:.0%}–{fp['ci95'][1]:.0%}]" if fp["rate"] is not None else "n/a"
        det_s = f"{det['rate']:.1%} [{det['ci95'][0]:.0%}–{det['ci95'][1]:.0%}]" if det["rate"] is not None else "n/a"
        print(f"  {row['cutoff']:.2f}     {fp_s:22}  {det_s}")

    if metrics["warning"]:
        print(f"\nWarning: {metrics['warning']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=Path)
    parser.add_argument("--human-below", type=float, default=config.HUMAN_BELOW)
    parser.add_argument("--ai-at-or-above", type=float, default=config.AI_AT_OR_ABOVE)
    parser.add_argument("--min-words", type=int, default=config.MIN_WORDS)
    parser.add_argument("--json", action="store_true", help="print metrics as JSON")
    args = parser.parse_args()

    posts, skipped = read_posts(args.path)

    # Imported here so --help works without torch installed.
    from server.detector import Detector

    detector = Detector.load(config.MODEL_DIR, config.MODEL_ID)
    metrics = compute_metrics(
        posts,
        lambda text: detector.score(text).p_ai,
        args.human_below,
        args.ai_at_or_above,
        args.min_words,
    )
    metrics["model"] = f"{detector.model_id}@{detector.revision}"

    if args.json:
        print(json.dumps(metrics, indent=2))
    else:
        print(f"Model: {metrics['model']} on {detector.device}")
        print_report(metrics, skipped)
    return 0


if __name__ == "__main__":
    sys.exit(main())
