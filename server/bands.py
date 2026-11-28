"""Turn a raw AI probability into a badge band.

Shared by the server and scripts/evaluate.py so the measured error rate
always describes the bands the extension shows.
"""

from typing import Literal

Band = Literal["too_short", "likely_human", "unclear", "likely_ai"]


def count_words(text: str) -> int:
    return len(text.split())


def assign_band(
    p_ai: float | None,
    words: int,
    human_below: float,
    ai_at_or_above: float,
    min_words: int,
) -> Band:
    if words < min_words or p_ai is None:
        return "too_short"
    if p_ai < human_below:
        return "likely_human"
    if p_ai >= ai_at_or_above:
        return "likely_ai"
    return "unclear"
