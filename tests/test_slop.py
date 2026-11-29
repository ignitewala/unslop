from server import config
from server.slop import rule_reasons, signal_reasons, slop_verdict, zeroshot_reasons


def test_plain_paragraphs_have_no_reasons():
    text = (
        "We moved our billing service to a new queue last month. The old one dropped about "
        "one message in ten thousand under load, which mattered for refunds.\n\n"
        "The fix took two weeks, mostly spent writing a replay tool for the messages we lost."
    )
    assert rule_reasons(text) == []
    assert slop_verdict(text, None) == {"verdict": "no_signs", "reasons": [], "counter_reasons": []}


def test_engagement_bait():
    reasons = rule_reasons("Some opinion about leadership.\n\nAgree?")
    assert reasons == ["engagement bait (“Agree?”)"]


def test_one_line_paragraphs():
    text = "\n\n".join(["I got rejected", "Then again", "And again", "I kept going",
                        "Today I lead a team", "Never give up", "Keep pushing", "That's it"])
    assert any("single short line" in r for r in rule_reasons(text))


def test_few_one_line_paragraphs_is_fine():
    assert rule_reasons("One line\n\nAnother line\n\nThird line") == []


def test_emoji_bullets_and_hashtags():
    tags = " ".join(f"#tag{i}" for i in range(12))
    text = f"Lessons:\n✅ Be kind\n✅ Ship fast\n👉 Learn daily\n{tags}"
    reasons = rule_reasons(text)
    assert "3 emoji bullet points" in reasons
    assert "12 hashtags" in reasons


def test_eleven_hashtags_is_fine():
    tags = " ".join(f"#tag{i}" for i in range(11))
    assert rule_reasons(f"A normal sentence about work.\n{tags}") == []


def test_signal_reasons_only_for_low_and_likely():
    assert signal_reasons(None) == []
    assert signal_reasons({
        "quality": {"label": "medium", "probabilities": {"high": 0.1, "medium": 0.6, "low": 0.3}},
        "clickbait": {"label": "unlikely", "p_clickbait": 0.2},
    }) == []


def test_one_reason_is_some_signs():
    assert slop_verdict("Short take.\n\nThoughts?", None)["verdict"] == "some_signs"


def zs(**scores):
    base = {label["key"]: 0.0 for label in config.ZEROSHOT_LABELS}
    base.update(scores)
    return {"zeroshot": base}


def test_zeroshot_label_at_threshold_adds_reason():
    at = config.ZEROSHOT_AT_OR_ABOVE
    reasons, counter = zeroshot_reasons(zs(humble_brag=at, sales_pitch=at - 0.01)["zeroshot"])
    assert reasons == [f"humble brag ({at:.2f})"]
    assert counter == []


def test_counter_label_cancels_one_reason():
    plain = "A plain paragraph about work. Nothing else here at all."
    two = slop_verdict(plain, zs(humble_brag=0.99, sales_pitch=0.95))
    assert two["verdict"] == "likely_slop"
    cancelled = slop_verdict(plain, zs(humble_brag=0.99, sales_pitch=0.95, solved_problem=0.97))
    assert cancelled["verdict"] == "some_signs"
    assert cancelled["counter_reasons"] == ["describes a specific problem and how it was solved (0.97)"]


def test_counter_alone_is_no_signs():
    verdict = slop_verdict("A plain paragraph.", zs(solved_problem=0.99))
    assert verdict["verdict"] == "no_signs"
    assert verdict["reasons"] == []


def test_every_label_has_reason_and_known_effect():
    keys = [label["key"] for label in config.ZEROSHOT_LABELS]
    assert len(keys) == len(set(keys))
    for label in config.ZEROSHOT_LABELS:
        assert label["reason"] and label["hypothesis"]
        assert label["effect"] in ("slop", "counter")
