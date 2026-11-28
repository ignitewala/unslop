
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from server import config  # noqa: E402
from server.bands import assign_band, count_words  # noqa: E402
from server.detector import Detector  # noqa: E402

detector = Detector.load(config.MODEL_DIR, config.MODEL_ID)

print(f"Using device: {detector.device}")


def detect_ai(text: str):
    start = time.perf_counter()
    scored = detector.score(text)
    elapsed = time.perf_counter() - start

    ai_score = scored.p_ai
    human_score = 1.0 - ai_score

    return {
        "classification": (
            "AI-generated" if ai_score >= 0.5
            else "Human-written"
        ),
        "ai_score": round(ai_score * 100, 2),
        "human_score": round(human_score * 100, 2),
        "band": assign_band(
            ai_score,
            count_words(text),
            config.HUMAN_BELOW,
            config.AI_AT_OR_ABOVE,
            config.MIN_WORDS,
        ),
        "tokens": scored.tokens,
        "inference_seconds": round(elapsed, 3),
        "device": detector.device,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--text", type=str)
    source.add_argument("--file", type=Path)

    args = parser.parse_args()

    if args.file:
        text = args.file.read_text(encoding="utf-8")
    else:
        text = args.text

    if not text.strip():
        parser.error("Input text cannot be empty")

    result = detect_ai(text)

    print(json.dumps(result, indent=2))
