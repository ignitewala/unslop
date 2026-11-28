"""Every tunable value for the server, scripts/evaluate.py and the tests."""

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Model
MODEL_ID = "rasbt/ai-text-detector-modernbert"
MODEL_REVISION = "a6efd4bf6ecd852f332b2569ae0f98cae13b7985"
MODEL_DIR = REPO_ROOT / "models" / "ai-text-detector-modernbert"

# Optional slop signals. The server loads each one only if its folder exists
# (python scripts/download_model.py --with-signals). Both were trained on
# other kinds of text (web pages, headlines); their value on LinkedIn posts
# is unmeasured.
QUALITY_MODEL_ID = "nvidia/quality-classifier-deberta"
QUALITY_MODEL_REVISION = "401824e175e89d3243bc376dc4ba262516615d81"
QUALITY_MODEL_DIR = REPO_ROOT / "models" / "quality-classifier-deberta"
# The quality model's code builds its network from this base model's config.
# Only the small config.json is downloaded, not the base model's weights.
QUALITY_BASE_MODEL_ID = "microsoft/deberta-v3-base"
QUALITY_BASE_MODEL_REVISION = "8ccc9b6f36199bec6961081d44eb72fb3f7353f3"

CLICKBAIT_MODEL_ID = "ENTUM-AI/roberta-clickbait-classifier"
CLICKBAIT_MODEL_REVISION = "a1459dce74ee3cf799fd5c2fd715094e02131325"
CLICKBAIT_MODEL_DIR = REPO_ROOT / "models" / "roberta-clickbait-classifier"
# Trained on headlines with 128-token inputs, so on a post it reads the
# opening lines only.
CLICKBAIT_MAX_TOKENS = 128
CLICKBAIT_AT_OR_ABOVE = 0.5

# Zero-shot classifier: checks each post against the hypotheses below with a
# natural-language-inference model, so the labels can be tuned to LinkedIn
# without retraining. Each label is scored on its own (multi-label).
ZEROSHOT_MODEL_ID = "MoritzLaurer/deberta-v3-base-zeroshot-v2.0"
ZEROSHOT_MODEL_REVISION = "8e7e5af5983a0ddb1a5b45a38b129ab69e2258e8"
ZEROSHOT_MODEL_DIR = REPO_ROOT / "models" / "deberta-v3-base-zeroshot-v2.0"
ZEROSHOT_MAX_TOKENS = 512
ZEROSHOT_AT_OR_ABOVE = 0.85  # starting guess; tune with scripts/evaluate.py
ZEROSHOT_TEMPLATE = "This LinkedIn post is {}."
# effect "slop" adds a reason; "counter" cancels one reason. Engagement bait is
# left to the rule in server/slop.py so it isn't counted twice.
#
# Wording was chosen by testing on 6 hand-written posts (2026-11-28). Phrases
# about vagueness ("generic advice with no specific details", "platitudes",
# "could have been written by anyone") scored ~0 on an obviously generic post,
# so they were dropped. "A specific first-hand account with concrete details"
# scored 0.98 on that same generic post, so the counter label was reworded to
# the narrower "a specific problem the author solved", which scored <= 0.17 on
# every slop sample. Re-test any wording change the same way.
ZEROSHOT_LABELS = [
    {
        "key": "lessons_list",
        "hypothesis": "a numbered list of lessons",
        "reason": "list of lessons",
        "effect": "slop",
    },
    {
        "key": "lesson_story",
        "hypothesis": "a personal story told to deliver a motivational lesson",
        "reason": "story told to sell a lesson",
        "effect": "slop",
    },
    {
        "key": "humble_brag",
        "hypothesis": "a humble brag about the author's achievement",
        "reason": "humble brag",
        "effect": "slop",
    },
    {
        "key": "sales_pitch",
        "hypothesis": "a sales pitch or self-promotion",
        "reason": "sales pitch",
        "effect": "slop",
    },
    {
        "key": "solved_problem",
        "hypothesis": "about a specific problem the author solved and how",
        "reason": "describes a specific problem and how it was solved",
        "effect": "counter",
    },
]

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
