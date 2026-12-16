"""Prediction engine: hypotheses with tracked accuracy, never facts.

MCC cell: CELL-005 (Prediction)
"""
from __future__ import annotations

import json
import statistics
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class Prediction:
    statement: str
    probability: float
    basis: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    outcome: Optional[bool] = None  # None until observed

    def __post_init__(self) -> None:
        if not 0.0 <= self.probability <= 1.0:
            raise ValueError("probability must be between 0 and 1")


class PredictionEngine:
    def __init__(self) -> None:
        self.predictions: list[Prediction] = []

    def predict(self, statement: str, probability: float, basis: str = "") -> Prediction:
        pred = Prediction(statement, probability, basis)
        self.predictions.append(pred)
        return pred

    def record_outcome(self, prediction_id: str, happened: bool) -> Prediction:
        for pred in self.predictions:
            if pred.id == prediction_id:
                pred.outcome = happened
                return pred
        raise KeyError(f"unknown prediction {prediction_id}")

    def resolved(self) -> list[Prediction]:
        return [p for p in self.predictions if p.outcome is not None]

    def accuracy(self) -> Optional[float]:
        """Share of resolved predictions whose lean (>0.5) matched reality."""
        done = self.resolved()
        if not done:
            return None
        correct = sum(1 for p in done if (p.probability > 0.5) == p.outcome)
        return correct / len(done)

    def brier_score(self) -> Optional[float]:
        """Mean squared probability error; lower is better (0 = perfect)."""
        done = self.resolved()
        if not done:
            return None
        return statistics.fmean(
            (p.probability - (1.0 if p.outcome else 0.0)) ** 2 for p in done)

    # -- pattern prediction ---------------------------------------------------
    def predict_next_number(self, sequence: list[float]) -> Prediction:
        """Explicit pattern rules: constant difference, then constant ratio,
        then mean-reversion fallback with honestly low confidence."""
        if len(sequence) < 2:
            return self.predict("next value", 0.3, "not enough data")
        diffs = [b - a for a, b in zip(sequence, sequence[1:])]
        if len(set(round(d, 9) for d in diffs)) == 1:
            value = sequence[-1] + diffs[0]
            return self.predict(f"next value is {value:g}", 0.9,
                                f"constant difference {diffs[0]:g}")
        if all(v != 0 for v in sequence):
            ratios = [b / a for a, b in zip(sequence, sequence[1:])]
            if len(set(round(r, 9) for r in ratios)) == 1:
                value = sequence[-1] * ratios[0]
                return self.predict(f"next value is {value:g}", 0.85,
                                    f"constant ratio {ratios[0]:g}")
        second = [b - a for a, b in zip(diffs, diffs[1:])]
        if second and len(set(round(d, 9) for d in second)) == 1:
            value = sequence[-1] + diffs[-1] + second[0]
            return self.predict(f"next value is {value:g}", 0.7,
                                "constant second difference (quadratic pattern)")
        value = statistics.fmean(sequence)
        return self.predict(f"next value is near {value:.2f}", 0.35,
                            "no stable pattern found; mean fallback")

    def predict_from_frequency(self, event: str, occurrences: int,
                               opportunities: int) -> Prediction:
        if opportunities <= 0:
            return self.predict(event, 0.5, "no observations yet")
        # Laplace smoothing keeps probabilities away from false certainty.
        probability = (occurrences + 1) / (opportunities + 2)
        return self.predict(event, round(probability, 4),
                            f"observed {occurrences}/{opportunities} times")

    # -- persistence -------------------------------------------------------------
    def save_json(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps([asdict(p) for p in self.predictions],
                                         indent=2), encoding="utf-8")

    def load_json(self, path: str | Path) -> int:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        self.predictions = [Prediction(**item) for item in data]
        return len(self.predictions)
