import pytest

from evaluate import compute_metrics, wilson_interval

LONG = " ".join(["word"] * 50)


def test_wilson_known_values():
    low, high = wilson_interval(1, 25)
    assert low == pytest.approx(0.0071, abs=1e-3)
    assert high == pytest.approx(0.1954, abs=1e-3)


def test_wilson_zero_successes():
    low, high = wilson_interval(0, 25)
    assert low == 0.0
    assert high == pytest.approx(0.1332, abs=1e-3)


def test_wilson_empty():
    assert wilson_interval(0, 0) == (0.0, 1.0)


def test_compute_metrics_excludes_too_short():
    posts = [
        {"text": f"{LONG} h1", "label": "human"},
        {"text": f"{LONG} h2", "label": "human"},
        {"text": "short human", "label": "human"},
        {"text": f"{LONG} a1", "label": "ai"},
        {"text": f"{LONG} a2", "label": "ai"},
        {"text": "short ai", "label": "ai"},
    ]
    scores = {f"{LONG} h1": 0.1, f"{LONG} h2": 0.9, f"{LONG} a1": 0.95, f"{LONG} a2": 0.5}

    def score(text):
        assert text in scores, "too_short posts must not reach the detector"
        return scores[text]

    m = compute_metrics(posts, score, human_below=0.3, ai_at_or_above=0.85, min_words=50)

    assert m["counts"] == {"human": 3, "ai": 3}
    assert m["false_positive"]["count"] == 1
    assert m["false_positive"]["n"] == 2  # the short human post is left out
    assert m["detection"]["count"] == 1
    assert m["detection"]["n"] == 2
    assert m["band_shares"]["human"] == {
        "likely_human": 1,
        "unclear": 0,
        "likely_ai": 1,
        "too_short": 1,
    }
    assert m["band_shares"]["ai"]["unclear"] == 1
    assert len(m["sweep"]) == 10
    assert m["warning"] is not None
