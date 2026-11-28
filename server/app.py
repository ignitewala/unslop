"""Local scoring server for the Unslop extension.

Run with:  uvicorn server.app:app --host 127.0.0.1 --port 8765
"""

import logging
import time
from contextlib import asynccontextmanager
from typing import Annotated, Callable, Literal, Protocol

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from server import config
from server.bands import assign_band, count_words
from server.detector import Detector, Score
from server.slop import slop_verdict

# uvicorn configures this logger, so messages show in the server output.
log = logging.getLogger("uvicorn.error")


class DetectorLike(Protocol):
    model_id: str
    revision: str
    device: str

    def score(self, text: str) -> Score: ...


class SignalsLike(Protocol):
    def loaded(self) -> dict[str, str]: ...

    def score(self, text: str) -> dict: ...


class ScoreRequest(BaseModel):
    texts: list[Annotated[str, Field(max_length=config.MAX_CHARS)]] = Field(
        min_length=1, max_length=config.MAX_TEXTS
    )
    # Set when the extension's "Check for slop" switch is on.
    slop: bool = False


class ScoreResult(BaseModel):
    band: Literal["too_short", "likely_human", "unclear", "likely_ai"]
    p_ai: float | None
    words: int
    tokens: int | None
    # {"quality": {...}, "clickbait": {...}} for whichever signal models are
    # loaded; None for too_short posts or when no signal models are present.
    signals: dict | None = None
    # {"verdict": "likely_slop" | "some_signs" | "no_signs", "reasons": [...]}
    # when the request asked for slop and the post is long enough.
    slop: dict | None = None


class ScoreResponse(BaseModel):
    model: str
    revision: str
    results: list[ScoreResult]
    inference_ms: float


def create_app(
    load_detector: Callable[[], DetectorLike],
    allowed_extension_id: str = config.ALLOWED_EXTENSION_ID,
    load_signals: Callable[[], SignalsLike | None] = lambda: None,
) -> FastAPI:
    allowed_origin = f"chrome-extension://{allowed_extension_id}"

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.detector = load_detector()
        log.info(
            "loaded %s@%s on %s",
            app.state.detector.model_id,
            app.state.detector.revision,
            app.state.detector.device,
        )
        app.state.signals = load_signals()
        loaded = app.state.signals.loaded() if app.state.signals else {}
        log.info("signals: %s", ", ".join(loaded.values()) or "none downloaded")
        yield

    app = FastAPI(title="Unslop", lifespan=lifespan)

    # Blocks DNS rebinding: a site pointing its own name at 127.0.0.1 still
    # sends its own Host header.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        # Web pages cannot send a POST without an Origin header, so a missing
        # Origin means a local tool such as curl.
        origin = request.headers.get("origin")
        if origin is not None and origin != allowed_origin:
            return JSONResponse({"detail": "origin not allowed"}, status_code=403)
        return await call_next(request)

    @app.get("/health")
    def health(request: Request):
        detector = request.app.state.detector
        return {
            "status": "ok",
            "model": detector.model_id,
            "revision": detector.revision,
            "device": detector.device,
            "bands": {
                "human_below": config.HUMAN_BELOW,
                "ai_at_or_above": config.AI_AT_OR_ABOVE,
            },
            "min_words": config.MIN_WORDS,
            "signals": request.app.state.signals.loaded() if request.app.state.signals else {},
        }

    def slop_fields(text: str, signals: SignalsLike | None) -> dict:
        scored = (signals.score(text) or None) if signals else None
        return {"signals": scored, "slop": slop_verdict(text, scored)}

    @app.post("/score", response_model=ScoreResponse)
    def score(body: ScoreRequest, request: Request):
        detector = request.app.state.detector
        signals = request.app.state.signals
        start = time.perf_counter()
        results = []
        for text in body.texts:
            words = count_words(text)
            if words < config.MIN_WORDS:
                results.append(ScoreResult(band="too_short", p_ai=None, words=words, tokens=None))
                continue
            scored = detector.score(text)
            band = assign_band(
                scored.p_ai,
                words,
                config.HUMAN_BELOW,
                config.AI_AT_OR_ABOVE,
                config.MIN_WORDS,
            )
            results.append(
                ScoreResult(
                    band=band,
                    p_ai=scored.p_ai,
                    words=words,
                    tokens=scored.tokens,
                    **slop_fields(text, signals) if body.slop else {},
                )
            )
        elapsed_ms = (time.perf_counter() - start) * 1000
        # Never log post text.
        log.info("scored %d texts in %.0f ms", len(body.texts), elapsed_ms)
        return ScoreResponse(
            model=detector.model_id,
            revision=detector.revision,
            results=results,
            inference_ms=round(elapsed_ms, 1),
        )

    return app


def _load_signals():
    # Imported here so the tests, which use fakes, don't need these models.
    from server.signals import Signals

    return Signals.load()


app = create_app(lambda: Detector.load(config.MODEL_DIR, config.MODEL_ID), load_signals=_load_signals)
