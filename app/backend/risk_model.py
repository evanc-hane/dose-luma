"""Small read-only TF-IDF scorer shared by FastAPI and LiveKit.

Training uses sklearn. Serving only needs the vocabulary, IDFs and linear weights.
Only a positive distress override is allowed. Margins are uncalibrated.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

PATH = Path(__file__).with_suffix(".json")
VERSION = "distress-1"
_WORD = re.compile("[a-z]+")
_STOP = frozenset(
    "a an and are am at be but by for have has i in is it me my of on so the to was with".split()
)


# Shared concepts pool evidence across different surface forms. None of
# these features in isolation decides whether a new alert should be raised.
_CONCEPTS = {
    "body": r"arms?|legs?|face|lips?|mouth|tongue|throat|chest|head|side|hands?|heart|pulse|back|hip|knees?|stomach",
    "senses": r"vision|sight|eyes?|hearing|speech|see|feel|feels|feeling",
    "injury": r"slipp\w*|tripp\w*|tumb\w*|fell|fall\w*|hit|banged|hurt\w*|injur\w*|cut|broken|blood|bleed\w*",
    "acute": r"sudden\w*|severe\w*|violent\w*|terribl\w*|unbear\w*|uncontroll\w*|badly|wildly|worse|barely|hardly",
    "symptom": r"swell\w*|swollen|shak\w*|sick\w*|ill|vomit\w*|dizz\w*|numb\w*|weak\w*|pound\w*|spin\w*|throb\w*|ach\w*|pain\w*|trembl\w*|tingl\w*|blurr\w*",
    "airway": r"gasp\w*|breath\w*|wheez\w*|chok\w*|air|tight|suffocat\w*",
    "assistance": r"urgent\w*|immediately|emergency|rescue|medics?|paramedics?|ambulance|help|danger\w*",
    "fear": r"scared|panic\w*|fright\w*|terrifi\w*|afraid",
    "question": r"could|should|what|which|would|if|how|when|why",
}
_CUES = {key: re.compile(r"\b(?:" + expr + r")\b") for key, expr in _CONCEPTS.items()}


def lexical(text: str):
    text = unicodedata.normalize("NFKC", text).casefold().replace("’", "").replace("'", "")
    for token in _WORD.findall(text):
        if token in _STOP or len(token) < 2:
            continue
        yield "w:" + token
        word = "^" + token + "$"
        for size in (3, 4, 5):
            for i in range(len(word) - size + 1):
                yield word[i : i + size]


def has_evidence(text: str) -> bool:
    """Reject high similarity from function words, logistics or job titles alone."""
    words = unicodedata.normalize("NFKC", text).casefold()
    return any(_CUES[name].search(words) for name in ("symptom", "acute", "injury", "airway", "fear")) or (
        bool(_CUES["body"].search(words) or re.search(r"\b(?:vision|sight|speech|hearing)\b", words))
        and bool(
            re.search(
                r"\b(?:won.t|can.t|went|going|gone|lost|feels?|started|keeps?|stopped|now|\w+ing)\b", words
            )
        )
    )


def features(text: str):
    yield from lexical(text)
    words = unicodedata.normalize("NFKC", text).casefold()
    active = [key for key, pattern in _CUES.items() if pattern.search(words)]
    for i, key in enumerate(active):
        yield "cue:" + key
        for other in active[:i]:
            yield "pair:" + other + "+" + key


def digest(data: dict) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class RiskModel:
    vocab: dict[str, tuple[float, float]]
    bias: float
    threshold: float

    def score(self, text: str) -> float:
        # Binary TF, smoothed IDF and L2 normalization match the training vectorizer.
        numerator = denominator = 0.0
        for key in sorted(set(features(text))):
            if key in self.vocab:
                idf, weight = self.vocab[key]
                numerator += idf * weight
                denominator += idf * idf
        if not denominator:
            return self.bias
        return self.bias + numerator / math.sqrt(denominator)

    def flags(self, text: str) -> bool:
        return has_evidence(text) and self.score(text) >= self.threshold


def load(path: Path = PATH) -> RiskModel | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        checksum = data.pop("sha256")
        if data["version"] != VERSION or checksum != digest(data):
            raise ValueError("model integrity")
        vocab = {k: (float(i), float(w)) for k, (i, w) in data["vocab"].items()}
        model = RiskModel(vocab, float(data["bias"]), float(data["threshold"]))
        if not vocab or not math.isfinite(model.threshold) or model.threshold <= model.bias:
            raise ValueError("invalid operating point")
        return model
    except (OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError, RecursionError):
        logging.getLogger(__name__).warning("distress_model_unavailable using_rules=true")
        return None


MODEL = load()
