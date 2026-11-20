"""Empirical confidence calibration with caller-owned chronological provenance.

Fit only on completed trades from an earlier chronological period.  The
calibrator maps strategy confidence into an observed win probability using
fixed bins and beta-binomial smoothing.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
import json
import math
from decimal import Decimal, localcontext
from research_geometry import real_number
from pathlib import Path
from app_paths import atomic_write_json
from research_statistics import finite_number, integer


@dataclass
class CalibrationBin:
    low: float
    high: float
    wins: int
    total: int
    probability: float


@dataclass(frozen=True)
class CalibrationEstimate:
    probability: float
    lower_bound: float
    upper_bound: float
    wins: int
    total: int
    adequate_sample: bool


def _smoothed_probability(wins, total, prior_wins, prior_total):
    with localcontext() as context:
        context.prec = 3000 + len(str(total))
        probability = ((Decimal(wins) + Decimal.from_float(prior_wins)) /
                       (Decimal(total) + Decimal.from_float(prior_total)))
        return round(float(probability), 6)


def _wilson_bounds(wins, total, prior_wins, prior_total, z):
    """Wilson's existing fractional-prior formula without float intermediates."""
    with localcontext() as context:
        context.prec = 3000 + len(str(total))
        n = Decimal(total) + Decimal.from_float(prior_total)
        successes = Decimal(wins) + Decimal.from_float(prior_wins)
        probability = successes / n
        zz = Decimal.from_float(z) ** 2
        denominator = 1 + zz / n
        centre = (probability + zz / (2 * n)) / denominator
        half = Decimal.from_float(z) * ((probability * (1-probability) + zz / (4*n))/n).sqrt() / denominator
        lower, upper = max(Decimal(0), centre-half), min(Decimal(1), centre+half)
        return round(float(lower), 6), round(float(upper), 6)


class BinnedCalibrator:
    def __init__(self, edges=(0, 60, 70, 75, 80, 85, 90, 101),
                 prior_wins=1.0, prior_total=2.0):
        if isinstance(edges, (str, bytes)):
            raise ValueError("edges must be a numeric sequence")
        raw_edges = tuple(edges)
        if any(isinstance(x, bool) for x in (*raw_edges, prior_wins, prior_total)):
            raise ValueError("Boolean calibration parameters are invalid")
        self.edges = tuple(real_number(x, "calibration edge") for x in raw_edges)
        self.prior_wins = real_number(prior_wins, "prior_wins")
        self.prior_total = real_number(prior_total, "prior_total")
        if (
            len(self.edges) < 2
            or any(not math.isfinite(x) for x in self.edges)
            or any(
                right <= left
                for left, right in zip(self.edges[:-1], self.edges[1:])
            )
        ):
            raise ValueError("Calibration edges must be strictly increasing")
        if (
            not math.isfinite(self.prior_total)
            or self.prior_total <= 0
            or not math.isfinite(self.prior_wins)
            or not 0 <= self.prior_wins <= self.prior_total
        ):
            raise ValueError("Invalid beta-binomial prior")
        self.bins: list[CalibrationBin] = []
        self.fitted_through = None

    def fit(self, rows: list[dict], *, fitted_through=None):
        """Rows require confidence and won. Caller must supply past-only rows."""
        configuration = BinnedCalibrator(self.edges, self.prior_wins, self.prior_total)
        cleaned = []
        for index, row in enumerate(rows):
            try:
                confidence = real_number(row["confidence"], "confidence")
                won = _binary_outcome(row["won"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(
                    f"Invalid calibration row {index}"
                ) from exc
            if isinstance(row["confidence"], bool) or not 0 <= confidence <= 100 or not math.isfinite(confidence):
                raise ValueError(f"Invalid calibration row {index}")
            if not configuration.edges[0] <= confidence < configuration.edges[-1]:
                raise ValueError(
                    f"Calibration confidence at row {index} is outside "
                    f"[{self.edges[0]}, {self.edges[-1]})"
                )
            cleaned.append({**row, "confidence": confidence, "won": won})
        staged_bins = []
        for low, high in zip(configuration.edges[:-1], configuration.edges[1:]):
            selected = [
                r for r in cleaned
                if low <= float(r["confidence"]) < high
            ]
            wins = sum(r["won"] for r in selected)
            total = len(selected)
            probability = _smoothed_probability(wins, total,
                configuration.prior_wins, configuration.prior_total)
            staged_bins.append(CalibrationBin(low, high, wins, total, probability))
        self.edges = configuration.edges
        self.prior_wins = configuration.prior_wins
        self.prior_total = configuration.prior_total
        self.bins = staged_bins
        self.fitted_through = fitted_through
        return self

    def predict(self, confidence: float) -> float:
        return self.predict_estimate(confidence).probability

    def predict_estimate(
        self, confidence: float, *, z: float = 1.644854, min_samples: int = 20
    ) -> CalibrationEstimate:
        """Return the smoothed estimate plus a Wilson uncertainty interval."""
        configuration = self._validate_bins()
        z = real_number(z, "z")
        normalized_samples = integer(min_samples, "min_samples", 0)
        if z <= 0 or not math.isfinite(z * z):
            raise ValueError("z must be positive with finite squared magnitude")
        value = real_number(confidence, "confidence")
        if not 0 <= value <= 100 or not configuration.edges[0] <= value < configuration.edges[-1]:
            raise ValueError("confidence must be in the fitted percentage domain")
        selected = None
        for item in self.bins:
            if item.low <= value < item.high:
                selected = item
                break
        if selected is None:
            selected = self.bins[-1] if value >= self.bins[-1].high else self.bins[0]
        # Use the beta-binomial prior as fractional observations for the
        # interval as well as for the point estimate.
        lower, upper = _wilson_bounds(selected.wins, selected.total,
            configuration.prior_wins, configuration.prior_total, z)
        return CalibrationEstimate(
            probability=round(selected.probability, 6),
            lower_bound=lower,
            upper_bound=upper,
            wins=selected.wins,
            total=selected.total,
            adequate_sample=selected.total >= normalized_samples,
        )

    def _validate_bins(self):
        # Fields are public: recheck configuration if callers mutate a fitted object.
        configuration = BinnedCalibrator(self.edges, self.prior_wins, self.prior_total)
        if len(self.bins) != len(self.edges) - 1:
            raise ValueError("Calibration bins are missing or incomplete")
        for item, low, high in zip(self.bins, self.edges, self.edges[1:]):
            real_number(item.low, "bin low")
            real_number(item.high, "bin high")
            if item.low != low or item.high != high:
                raise ValueError("Calibration bin edges do not match model")
            if (type(item.wins) is not int or type(item.total) is not int
                    or not 0 <= item.wins <= item.total):
                raise ValueError("Invalid calibration evidence counts")
            expected = _smoothed_probability(item.wins, item.total,
                configuration.prior_wins, configuration.prior_total)
            # Bound integer probabilities before math.isfinite converts them
            # to float; out-of-range huge integers must be a controlled refusal.
            if (isinstance(item.probability, bool)
                    or not isinstance(item.probability, (int, float))
                    or not 0 <= item.probability <= 1
                    or not math.isfinite(item.probability)
                    or abs(item.probability - expected) > 0.0000005):
                raise ValueError("Calibration probability contradicts evidence")
        return configuration

    def save(self, path: str | Path) -> None:
        self._validate_bins()
        atomic_write_json(Path(path).resolve(), {
            "edges": self.edges, "prior_wins": self.prior_wins,
            "prior_total": self.prior_total,
            "fitted_through": self.fitted_through,
            "bins": [asdict(x) for x in self.bins],
        })

    @classmethod
    def load(cls, path: str | Path):
        def unique(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("Duplicate calibration JSON key")
                result[key] = value
            return result
        def invalid_constant(value):
            raise ValueError("Non-finite calibration JSON token")
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"),
                              object_pairs_hook=unique, parse_constant=invalid_constant)
        except RecursionError as exc:
            raise ValueError("Calibration JSON nesting exceeds supported depth") from exc
        if not isinstance(data, dict):
            raise ValueError("Calibration model must be an object")
        try:
            obj = cls(data["edges"], data["prior_wins"], data["prior_total"])
            obj.fitted_through = data.get("fitted_through")
            obj.bins = [CalibrationBin(**row) for row in data["bins"]]
        except (KeyError, TypeError) as exc:
            raise ValueError("Invalid calibration model structure") from exc
        obj._validate_bins()
        return obj


class HierarchicalBinnedCalibrator:
    """Use playbook/timeframe calibration when supported, else global.

    Sparse subgroups automatically back off to the global model rather than
    emitting unstable probabilities from a handful of outcomes.
    """

    def __init__(
        self,
        *,
        group_fields=("pattern", "timeframe"),
        min_group_samples=30,
        **calibrator_kwargs,
    ):
        if isinstance(group_fields, (str, bytes)):
            raise ValueError("group_fields must be a sequence of field names")
        self.group_fields = tuple(group_fields)
        if (not self.group_fields or any(not isinstance(x, str) or not x.strip()
                                        for x in self.group_fields)
                or len(set(self.group_fields)) != len(self.group_fields)):
            raise ValueError("group_fields must be unique nonempty field names")
        self.min_group_samples = integer(min_group_samples, "min_group_samples", 1)
        self.calibrator_kwargs = dict(calibrator_kwargs)
        self.global_model = BinnedCalibrator(**calibrator_kwargs)
        self.group_models: dict[str, BinnedCalibrator] = {}
        self.group_samples: dict[str, int] = {}
        self.global_samples = 0
        self.fitted_through = None

    @property
    def bins(self):
        return self.global_model.bins

    def fit(self, rows: list[dict], *, fitted_through=None):
        rows = list(rows)
        global_model = BinnedCalibrator(**self.calibrator_kwargs).fit(rows, fitted_through=fitted_through)
        grouped: dict[str, list[dict]] = {}
        for row in rows:
            key = self._row_key(row)
            grouped.setdefault(key, []).append(row)
        group_models = {}
        group_samples = {
            key: len(values) for key, values in grouped.items()
        }
        for key, values in grouped.items():
            if len(values) >= self.min_group_samples:
                group_models[key] = BinnedCalibrator(
                    **self.calibrator_kwargs
                ).fit(values, fitted_through=fitted_through)
        self.global_model = global_model
        self.global_samples = len(rows)
        self.group_models = group_models
        self.group_samples = group_samples
        self.fitted_through = fitted_through
        return self

    def predict(self, confidence: float) -> float:
        return self.global_model.predict(confidence)

    def predict_estimate(self, confidence: float, **kwargs):
        return self.global_model.predict_estimate(confidence, **kwargs)

    def predict_pattern(self, pattern) -> float:
        model = self.group_models.get(self._pattern_key(pattern))
        return (model or self.global_model).predict(pattern.confidence)

    def predict_pattern_estimate(self, pattern, **kwargs):
        model = self.group_models.get(self._pattern_key(pattern))
        return (model or self.global_model).predict_estimate(
            pattern.confidence, **kwargs
        )

    def model_scope(self, pattern) -> str:
        key = self._pattern_key(pattern)
        return key if key in self.group_models else "GLOBAL"

    def sample_count(self, pattern) -> int:
        """Total model support; admission must use predict_pattern_estimate.total."""
        key = self._pattern_key(pattern)
        return (
            self.group_samples.get(key, 0)
            if key in self.group_models
            else self.global_samples
        )

    def _row_key(self, row: dict) -> str:
        return json.dumps([str(row.get(field, "")) for field in self.group_fields], separators=(",", ":"))

    def _pattern_key(self, pattern) -> str:
        values = {
            "pattern": getattr(pattern, "name", ""),
            "timeframe": getattr(pattern, "timeframe", ""),
        }
        return self._row_key({field: values.get(field, getattr(pattern, field, "")) for field in self.group_fields})


def calibration_metrics(rows: list[dict], *, bins: int = 10) -> dict:
    """Score out-of-sample probabilities with proper scoring rules.

    Rows require ``probability`` in [0, 1] and boolean ``won``.  Brier score
    and log loss reward honest probabilistic forecasts; ECE is descriptive and
    should not be optimized on the same sample. Invalid rows fail explicitly;
    callers must reconcile data rather than silently excluding bad forecasts.
    """
    bins = integer(bins, "bins", 1)
    cleaned = []
    for index, row in enumerate(rows):
        try:
            if not isinstance(row, dict):
                raise ValueError("Forecast row must be an object")
            probability = real_number(row["probability"], "probability")
            if not 0 <= probability <= 1:
                raise ValueError("Forecast probability must be in [0,1]")
            won = _binary_outcome(row["won"])
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"Invalid calibration scoring row {index}: {exc}") from exc
        cleaned.append((probability, float(won)))
    if not cleaned:
        return {
            "samples": 0, "brier_score": None, "log_loss": None,
            "expected_calibration_error": None, "bins": [],
        }
    eps = 1e-12
    brier = sum((p - y) ** 2 for p, y in cleaned) / len(cleaned)
    log_loss = -sum(
        y * math.log(max(eps, min(1 - eps, p)))
        + (1 - y) * math.log(max(eps, min(1 - eps, 1 - p)))
        for p, y in cleaned
    ) / len(cleaned)
    details = []
    ece = 0.0
    for index in range(int(bins)):
        low, high = index / bins, (index + 1) / bins
        selected = [
            (p, y) for p, y in cleaned
            if low <= p < high or (index == bins - 1 and p == 1)
        ]
        if not selected:
            continue
        mean_probability = sum(p for p, _ in selected) / len(selected)
        observed_rate = sum(y for _, y in selected) / len(selected)
        gap = abs(mean_probability - observed_rate)
        ece += len(selected) / len(cleaned) * gap
        details.append({
            "low": low,
            "high": high,
            "samples": len(selected),
            "mean_probability": round(mean_probability, 6),
            "observed_win_rate": round(observed_rate, 6),
            "absolute_gap": round(gap, 6),
        })
    return {
        "samples": len(cleaned),
        "brier_score": round(brier, 6),
        "log_loss": round(log_loss, 6),
        "expected_calibration_error": round(ece, 6),
        "bins": details,
    }


def _binary_outcome(value) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int) and value in (0, 1):
        return value
    if isinstance(value, float) and value in (0.0, 1.0):
        return int(value)
    raise ValueError("Outcome must be boolean or numeric 0/1")