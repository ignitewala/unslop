"""Optional slop signals that run next to the AI detector.

* Quality: nvidia/quality-classifier-deberta, High / Medium / Low, trained on
  Common Crawl web pages. Its own test set shows it rarely says "High".
* Clickbait: ENTUM-AI/roberta-clickbait-classifier, trained on headlines with
  128-token inputs, so on a post it reads only the opening lines.
* Zero-shot: MoritzLaurer/deberta-v3-base-zeroshot-v2.0, an NLI model that
  checks the post against the hypotheses in config.ZEROSHOT_LABELS.

Neither has been tested on LinkedIn posts. Each model loads only if its
folder exists, so the server runs without them.
"""

import json
import threading
from dataclasses import dataclass
from pathlib import Path

import torch
from safetensors.torch import load_file
from torch import nn
from transformers import (
    AutoModel,
    AutoModelForSequenceClassification,
    AutoTokenizer,
    DebertaV2Config,
)

from server import config
from server.bands import clickbait_label, quality_label
from server.detector import REVISION_FILE, pick_device

BASE_CONFIG_FILE = "base-config.json"


@dataclass(frozen=True)
class QualityScore:
    label: str  # "high" | "medium" | "low"
    probabilities: dict[str, float]


@dataclass(frozen=True)
class ClickbaitScore:
    label: str  # "likely" | "unlikely"
    p_clickbait: float


def _read_revision(model_dir: Path) -> str:
    path = model_dir / REVISION_FILE
    return path.read_text(encoding="utf-8").strip() if path.exists() else "unknown"


class _QualityNetwork(nn.Module):
    """Same layers as the QualityModel class in the model card, built from the
    base config alone so the base model's weights are never downloaded."""

    def __init__(self, base_config: DebertaV2Config, num_labels: int, dropout: float):
        super().__init__()
        self.model = AutoModel.from_config(base_config)
        self.dropout = nn.Dropout(dropout)
        self.fc = nn.Linear(base_config.hidden_size, num_labels)

    def forward(self, input_ids, attention_mask):
        features = self.model(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        return torch.softmax(self.fc(self.dropout(features))[:, 0, :], dim=1)


class QualityClassifier:
    model_id = config.QUALITY_MODEL_ID

    def __init__(self, model_dir: Path, device: str):
        hub_config = json.loads((model_dir / "config.json").read_text(encoding="utf-8"))
        base_config = DebertaV2Config.from_json_file(model_dir / BASE_CONFIG_FILE)
        self._id2label = {int(k): v.lower() for k, v in hub_config["id2label"].items()}

        network = _QualityNetwork(base_config, len(self._id2label), hub_config["fc_dropout"])
        network.load_state_dict(load_file(model_dir / "model.safetensors", device="cpu"))
        self._model = network.to(device).eval()
        self._tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
        self._max_length = self._tokenizer.model_max_length  # 1024 per the model card
        self._lock = threading.Lock()
        self.device = device
        self.revision = _read_revision(model_dir)

    def score(self, text: str) -> QualityScore:
        with self._lock:
            inputs = self._tokenizer(
                text, return_tensors="pt", truncation=True, max_length=self._max_length
            ).to(self.device)
            with torch.inference_mode():
                probs = self._model(inputs["input_ids"], inputs["attention_mask"])[0].float()
            if self.device == "mps":
                torch.mps.synchronize()
        probabilities = {self._id2label[i]: probs[i].item() for i in range(len(self._id2label))}
        return QualityScore(label=quality_label(probabilities), probabilities=probabilities)


class ClickbaitClassifier:
    model_id = config.CLICKBAIT_MODEL_ID

    def __init__(self, model_dir: Path, device: str):
        self._tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
        model = AutoModelForSequenceClassification.from_pretrained(model_dir, local_files_only=True)
        self._model = model.to(device).eval()
        self._clickbait_index = model.config.label2id["Clickbait"]
        self._lock = threading.Lock()
        self.device = device
        self.revision = _read_revision(model_dir)

    def score(self, text: str) -> ClickbaitScore:
        with self._lock:
            inputs = self._tokenizer(
                text,
                return_tensors="pt",
                truncation=True,
                max_length=config.CLICKBAIT_MAX_TOKENS,
            ).to(self.device)
            with torch.inference_mode():
                probs = torch.softmax(self._model(**inputs).logits.float(), dim=-1)
            if self.device == "mps":
                torch.mps.synchronize()
        p = probs[0, self._clickbait_index].item()
        return ClickbaitScore(label=clickbait_label(p, config.CLICKBAIT_AT_OR_ABOVE), p_clickbait=p)


class ZeroShotClassifier:
    """Scores each hypothesis independently: P(entailment) for the pair
    (post, "This LinkedIn post is <hypothesis>.")."""

    model_id = config.ZEROSHOT_MODEL_ID

    def __init__(self, model_dir: Path, device: str):
        self._tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
        model = AutoModelForSequenceClassification.from_pretrained(model_dir, local_files_only=True)
        self._model = model.to(device).eval()
        self._entail_index = model.config.label2id["entailment"]
        self._labels = config.ZEROSHOT_LABELS
        self._hypotheses = [config.ZEROSHOT_TEMPLATE.format(label["hypothesis"]) for label in self._labels]
        self._lock = threading.Lock()
        self.device = device
        self.revision = _read_revision(model_dir)

    def score(self, text: str) -> dict[str, float]:
        with self._lock:
            # One batch: the same post paired with every hypothesis. Only the
            # post is truncated, so each hypothesis is always read in full.
            inputs = self._tokenizer(
                [text] * len(self._hypotheses),
                self._hypotheses,
                return_tensors="pt",
                truncation="only_first",
                max_length=config.ZEROSHOT_MAX_TOKENS,
                padding=True,
            ).to(self.device)
            with torch.inference_mode():
                probs = torch.softmax(self._model(**inputs).logits.float(), dim=-1)
            if self.device == "mps":
                torch.mps.synchronize()
        return {
            label["key"]: probs[i, self._entail_index].item()
            for i, label in enumerate(self._labels)
        }


class Signals:
    """Whichever signal models are downloaded. Any may be None."""

    def __init__(
        self,
        quality: QualityClassifier | None,
        clickbait: ClickbaitClassifier | None,
        zeroshot: ZeroShotClassifier | None = None,
    ):
        self.quality = quality
        self.clickbait = clickbait
        self.zeroshot = zeroshot

    @classmethod
    def load(cls) -> "Signals":
        device = pick_device()
        quality = (
            QualityClassifier(config.QUALITY_MODEL_DIR, device)
            if (config.QUALITY_MODEL_DIR / "model.safetensors").exists()
            else None
        )
        clickbait = (
            ClickbaitClassifier(config.CLICKBAIT_MODEL_DIR, device)
            if (config.CLICKBAIT_MODEL_DIR / "model.safetensors").exists()
            else None
        )
        zeroshot = (
            ZeroShotClassifier(config.ZEROSHOT_MODEL_DIR, device)
            if (config.ZEROSHOT_MODEL_DIR / "model.safetensors").exists()
            else None
        )
        return cls(quality, clickbait, zeroshot)

    def loaded(self) -> dict[str, str]:
        out = {}
        if self.quality:
            out["quality"] = f"{self.quality.model_id}@{self.quality.revision}"
        if self.clickbait:
            out["clickbait"] = f"{self.clickbait.model_id}@{self.clickbait.revision}"
        if self.zeroshot:
            out["zeroshot"] = f"{self.zeroshot.model_id}@{self.zeroshot.revision}"
        return out

    def score(self, text: str) -> dict:
        out = {}
        if self.quality:
            q = self.quality.score(text)
            out["quality"] = {"label": q.label, "probabilities": q.probabilities}
        if self.clickbait:
            c = self.clickbait.score(text)
            out["clickbait"] = {"label": c.label, "p_clickbait": c.p_clickbait}
        if self.zeroshot:
            out["zeroshot"] = self.zeroshot.score(text)
        return out
