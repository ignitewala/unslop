"""Every tunable value for the server, scripts/evaluate.py and the tests."""

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Model
MODEL_ID = "rasbt/ai-text-detector-modernbert"
MODEL_REVISION = "a6efd4bf6ecd852f332b2569ae0f98cae13b7985"
MODEL_DIR = REPO_ROOT / "models" / "ai-text-detector-modernbert"

# Network
HOST = "127.0.0.1"
PORT = 8765

# Bands. These starting values are guesses until scripts/evaluate.py has run
# on at least 300 hand-labelled human posts.
HUMAN_BELOW = 0.30
AI_AT_OR_ABOVE = 0.85
MIN_WORDS = 50

# Request limits
MAX_TEXTS = 16
MAX_CHARS = 20_000

# Extension. The default ID comes from the `key` in extension/manifest.json
# (see scripts/extension_id.py). Forks with their own key set UNSLOP_EXTENSION_ID.
DEFAULT_EXTENSION_ID = "ciidmjihkjmbphnihohomidofplelmcp"
ALLOWED_EXTENSION_ID = os.environ.get("UNSLOP_EXTENSION_ID", DEFAULT_EXTENSION_ID)
