"""Download the pinned models to models/.

    python scripts/download_model.py                  # AI detector only (~300 MB)
    python scripts/download_model.py --with-signals   # also quality, clickbait, zero-shot (~1.6 GB more)
"""

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from huggingface_hub import hf_hub_download, snapshot_download  # noqa: E402

from server import config  # noqa: E402
from server.detector import REVISION_FILE  # noqa: E402

DETECTOR_FILES = [
    "detector-config.json",
    "config.json",
    "model.safetensors",
    "tokenizer.json",
    "tokenizer_config.json",
]
QUALITY_FILES = [
    "config.json",
    "model.safetensors",
    "tokenizer.json",
    "tokenizer_config.json",
    "spm.model",
    "special_tokens_map.json",
    "added_tokens.json",
]
CLICKBAIT_FILES = [
    "config.json",
    "model.safetensors",
    "tokenizer.json",
    "tokenizer_config.json",
]
ZEROSHOT_FILES = [
    "config.json",
    "model.safetensors",
    "tokenizer.json",
    "tokenizer_config.json",
    "spm.model",
    "special_tokens_map.json",
    "added_tokens.json",
]
EXTRA_FILES = ["LICENSE", "README.md", "training_results.json"]


def download(repo_id: str, revision: str, local_dir: Path, required: list[str]) -> bool:
    print(f"Downloading {repo_id}@{revision[:12]} to {local_dir}")
    try:
        snapshot_download(
            repo_id=repo_id,
            revision=revision,
            local_dir=local_dir,
            allow_patterns=required + EXTRA_FILES,
        )
    except Exception as error:  # network errors, missing revision, disk full
        print(f"Download failed: {error}", file=sys.stderr)
        return False

    missing = [name for name in required if not (local_dir / name).exists()]
    if missing:
        print(f"Download incomplete, missing: {', '.join(missing)}", file=sys.stderr)
        return False

    (local_dir / REVISION_FILE).write_text(revision + "\n", encoding="utf-8")
    size_mb = sum(p.stat().st_size for p in local_dir.rglob("*") if p.is_file()) / 1e6
    print(f"Done: {size_mb:.0f} MB in {local_dir}")
    return True


def download_quality_base_config() -> bool:
    # The quality model is built from the base model's config only; its
    # weights come from the quality model's own model.safetensors.
    from server.signals import BASE_CONFIG_FILE

    try:
        path = hf_hub_download(
            repo_id=config.QUALITY_BASE_MODEL_ID,
            filename="config.json",
            revision=config.QUALITY_BASE_MODEL_REVISION,
        )
    except Exception as error:
        print(f"Download failed: {error}", file=sys.stderr)
        return False
    shutil.copyfile(path, config.QUALITY_MODEL_DIR / BASE_CONFIG_FILE)
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--with-signals",
        action="store_true",
        help="also download the quality, clickbait and zero-shot models",
    )
    args = parser.parse_args()

    ok = download(config.MODEL_ID, config.MODEL_REVISION, config.MODEL_DIR, DETECTOR_FILES)
    if args.with_signals:
        ok = (
            download(
                config.QUALITY_MODEL_ID,
                config.QUALITY_MODEL_REVISION,
                config.QUALITY_MODEL_DIR,
                QUALITY_FILES,
            )
            and download_quality_base_config()
            and ok
        )
        ok = (
            download(
                config.CLICKBAIT_MODEL_ID,
                config.CLICKBAIT_MODEL_REVISION,
                config.CLICKBAIT_MODEL_DIR,
                CLICKBAIT_FILES,
            )
            and ok
        )
        ok = (
            download(
                config.ZEROSHOT_MODEL_ID,
                config.ZEROSHOT_MODEL_REVISION,
                config.ZEROSHOT_MODEL_DIR,
                ZEROSHOT_FILES,
            )
            and ok
        )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
