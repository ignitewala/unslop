import pytest
from fastapi.testclient import TestClient

from server import config
from server.app import create_app
from server.detector import Score

EXT_ID = "abcdefghijklmnopabcdefghijklmnop"
ALLOWED = {"Origin": f"chrome-extension://{EXT_ID}"}
LONG = " ".join(["word"] * config.MIN_WORDS)


class FakeDetector:
    model_id = "fake/model"
    revision = "abc1234"
    device = "cpu"

    def __init__(self, scores):
        self.scores = scores
        self.calls = []

    def score(self, text):
        self.calls.append(text)
        return Score(p_ai=self.scores[text], tokens=len(text.split()) + 2)


@pytest.fixture
def detector():
    return FakeDetector(
        {
            f"{LONG} human": 0.1,
            f"{LONG} middle": 0.5,
            f"{LONG} ai": 0.9,
        }
    )


class FakeSignals:
    def __init__(self):
        self.calls = []

    def loaded(self):
        return {"quality": "fake/quality@1", "clickbait": "fake/clickbait@1"}

    def score(self, text):
        self.calls.append(text)
        return {
            "quality": {"label": "low", "probabilities": {"high": 0.1, "medium": 0.2, "low": 0.7}},
            "clickbait": {"label": "likely", "p_clickbait": 0.8},
        }


@pytest.fixture
def client(detector):
    app = create_app(lambda: detector, allowed_extension_id=EXT_ID)
    with TestClient(app, base_url="http://127.0.0.1:8765") as c:
        yield c


@pytest.fixture
def signals():
    return FakeSignals()


@pytest.fixture
def client_with_signals(detector, signals):
    app = create_app(lambda: detector, allowed_extension_id=EXT_ID, load_signals=lambda: signals)
    with TestClient(app, base_url="http://127.0.0.1:8765") as c:
        yield c


def test_health(client):
    body = client.get("/health", headers=ALLOWED).json()
    assert body["status"] == "ok"
    assert body["model"] == "fake/model"
    assert body["revision"] == "abc1234"
    assert body["device"] == "cpu"
    assert body["bands"] == {
        "human_below": config.HUMAN_BELOW,
        "ai_at_or_above": config.AI_AT_OR_ABOVE,
    }
    assert body["min_words"] == config.MIN_WORDS


def test_score_keeps_order_and_bands(client):
    texts = [f"{LONG} ai", f"{LONG} human", f"{LONG} middle"]
    response = client.post("/score", json={"texts": texts}, headers=ALLOWED)
    assert response.status_code == 200
    body = response.json()
    assert body["model"] == "fake/model"
    assert [r["band"] for r in body["results"]] == ["likely_ai", "likely_human", "unclear"]
    assert [r["p_ai"] for r in body["results"]] == [0.9, 0.1, 0.5]
    assert all(r["words"] == config.MIN_WORDS + 1 for r in body["results"])


def test_short_text_skips_detector(client, detector):
    response = client.post("/score", json={"texts": ["too short"]}, headers=ALLOWED)
    assert response.json()["results"] == [
        {"band": "too_short", "p_ai": None, "words": 2, "tokens": None, "signals": None, "slop": None}
    ]
    assert detector.calls == []


@pytest.mark.parametrize(
    "origin",
    ["chrome-extension://ponmlkjihgfedcbaponmlkjihgfedcba", "https://www.linkedin.com"],
)
def test_wrong_origin_is_rejected(client, origin):
    response = client.post("/score", json={"texts": ["x"]}, headers={"Origin": origin})
    assert response.status_code == 403


def test_missing_origin_is_allowed(client):
    response = client.post("/score", json={"texts": ["x"]})
    assert response.status_code == 200


def test_wrong_host_is_rejected(client):
    response = client.get("/health", headers={"Host": "evil.example"})
    assert response.status_code == 400


@pytest.mark.parametrize(
    "texts",
    [[], ["x"] * (config.MAX_TEXTS + 1), ["x" * (config.MAX_CHARS + 1)]],
    ids=["empty", "too-many", "too-long"],
)
def test_invalid_requests(client, texts):
    response = client.post("/score", json={"texts": texts}, headers=ALLOWED)
    assert response.status_code == 422


def test_slop_is_off_unless_asked(client_with_signals, signals):
    body = client_with_signals.post("/score", json={"texts": [f"{LONG} ai"]}, headers=ALLOWED).json()
    assert body["results"][0]["signals"] is None
    assert body["results"][0]["slop"] is None
    assert signals.calls == []


def test_slop_without_signal_models_uses_rules_only(client):
    text = f"{LONG} ai"
    body = client.post("/score", json={"texts": [text], "slop": True}, headers=ALLOWED).json()
    result = body["results"][0]
    assert result["signals"] is None
    assert result["slop"] == {"verdict": "no_signs", "reasons": [], "counter_reasons": []}
    assert client.get("/health", headers=ALLOWED).json()["signals"] == {}


def test_slop_combines_signals_with_reasons(client_with_signals):
    body = client_with_signals.post(
        "/score", json={"texts": [f"{LONG} ai"], "slop": True}, headers=ALLOWED
    ).json()
    result = body["results"][0]
    assert result["band"] == "likely_ai"
    assert result["signals"]["clickbait"] == {"label": "likely", "p_clickbait": 0.8}
    assert result["slop"]["verdict"] == "likely_slop"
    assert result["slop"]["reasons"] == [
        "quality model rates it low (0.70)",
        "opening reads as clickbait (0.80)",
    ]
    health = client_with_signals.get("/health", headers=ALLOWED).json()
    assert set(health["signals"]) == {"quality", "clickbait"}


def test_short_text_skips_slop(client_with_signals, signals):
    body = client_with_signals.post(
        "/score", json={"texts": ["too short"], "slop": True}, headers=ALLOWED
    ).json()
    assert body["results"][0]["slop"] is None
    assert signals.calls == []
