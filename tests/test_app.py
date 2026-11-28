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


@pytest.fixture
def client(detector):
    app = create_app(lambda: detector, allowed_extension_id=EXT_ID)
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
        {"band": "too_short", "p_ai": None, "words": 2, "tokens": None}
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
