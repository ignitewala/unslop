"""Load the ModernBERT detector and score one text at a time.

This is the scoring logic from ai-detector.py, moved here so the CLI, the
server and scripts/evaluate.py all produce identical scores.
"""

import json
import threading
from dataclasses import dataclass
from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

REVISION_FILE = ".unslop-revision"


@dataclass(frozen=True)
class Score:
    # Plain Python values only, so another engine (e.g. in-browser ONNX)
    # can return the same shape later.
    p_ai: float
    tokens: int


def pick_device() -> str:
    if torch.backends.mps.is_available():
        return "mps"
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


class Detector:
    def __init__(self, tokenizer, model, metadata: dict, device: str, model_id: str, revision: str):
        self._tokenizer = tokenizer
        self._model = model
        self._lock = threading.Lock()
        self.device = device
        self.model_id = model_id
        self.revision = revision
        self.max_length = metadata["max_length"]
        self.temperature = metadata["temperature"]
        self.ai_index = metadata["label_mapping"]["ai"]

    @classmethod
    def load(cls, model_dir: Path, model_id: str = "rasbt/ai-text-detector-modernbert") -> "Detector":
        config_path = model_dir / "detector-config.json"
        if not config_path.exists():
            raise FileNotFoundError(
                f"{config_path} not found. Run `python scripts/download_model.py` first."
            )

        # Load the model's original inference configuration.
        metadata = json.loads(config_path.read_text(encoding="utf-8"))

        revision_path = model_dir / REVISION_FILE
        revision = (
            revision_path.read_text(encoding="utf-8").strip()
            if revision_path.exists()
            else "unknown"
        )

        device = pick_device()
        tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
        model = AutoModelForSequenceClassification.from_pretrained(
            model_dir, local_files_only=True
        )
        model = model.to(device)
        model.eval()

        return cls(tokenizer, model, metadata, device, model_id, revision)

    def score(self, text: str) -> Score:
        with self._lock:
            inputs = self._tokenizer(
                text,
                return_tensors="pt",
                truncation=True,
                max_length=self.max_length,
            )
            token_count = inputs["input_ids"].shape[1]
            inputs = {key: value.to(self.device) for key, value in inputs.items()}

            with torch.inference_mode():
                outputs = self._model(**inputs)
                logits = outputs.logits / self.temperature
                probabilities = torch.softmax(logits.float(), dim=-1)

            # Wait for GPU execution so callers can time the call.
            if self.device == "mps":
                torch.mps.synchronize()

            return Score(p_ai=probabilities[0, self.ai_index].item(), tokens=token_count)
