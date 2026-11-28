"""Download the pinned detector model to models/ai-text-detector-modernbert/."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from huggingface_hub import snapshot_download  # noqa: E402

from server import config  # noqa: E402
from server.detector import REVISION_FILE  # noqa: E402

REQUIRED_FILES = [
    "detector-config.json",
    "config.json",
    "model.safetensors",
    "tokenizer.json",
    "tokenizer_config.json",
]


def main() -> int:
    print(f"Downloading {config.MODEL_ID}@{config.MODEL_REVISION[:12]} to {config.MODEL_DIR}")
    try:
        snapshot_download(
            repo_id=config.MODEL_ID,
            revision=config.MODEL_REVISION,
            local_dir=config.MODEL_DIR,
            allow_patterns=REQUIRED_FILES + ["LICENSE", "README.md"],
        )
    except Exception as error:  # network errors, missing revision, disk full
        print(f"Download failed: {error}", file=sys.stderr)
        return 1

    missing = [name for name in REQUIRED_FILES if not (config.MODEL_DIR / name).exists()]
    if missing:
        print(f"Download incomplete, missing: {', '.join(missing)}", file=sys.stderr)
        return 1

    (config.MODEL_DIR / REVISION_FILE).write_text(config.MODEL_REVISION + "\n", encoding="utf-8")

    size_mb = sum(p.stat().st_size for p in config.MODEL_DIR.rglob("*") if p.is_file()) / 1e6
    print(f"Done: {size_mb:.0f} MB in {config.MODEL_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
