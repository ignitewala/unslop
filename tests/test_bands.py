from server.bands import assign_band, count_words

HUMAN_BELOW, AI_AT_OR_ABOVE, MIN_WORDS = 0.30, 0.85, 50


def band(p_ai, words=MIN_WORDS):
    return assign_band(p_ai, words, HUMAN_BELOW, AI_AT_OR_ABOVE, MIN_WORDS)


def test_count_words():
    assert count_words("") == 0
    assert count_words("hello") == 1
    assert count_words("  one\n\ntwo\tthree   ") == 3


def test_word_minimum_boundary():
    assert band(0.99, words=MIN_WORDS - 1) == "too_short"
    assert band(0.99, words=MIN_WORDS) == "likely_ai"


def test_missing_probability_is_too_short():
    assert band(None) == "too_short"


def test_human_boundary():
    assert band(0.2999) == "likely_human"
    assert band(0.30) == "unclear"


def test_ai_boundary():
    assert band(0.8499) == "unclear"
    assert band(0.85) == "likely_ai"
