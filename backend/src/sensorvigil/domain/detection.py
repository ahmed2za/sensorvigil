"""Streaming anomaly detection.

`AnomalyDetector` is the interface the ingestion service depends on, so a
different model (EWMA, Isolation Forest, ...) can be swapped in without
touching the service.
"""

from __future__ import annotations

import math
import threading
from collections import deque
from dataclasses import dataclass
from typing import Protocol

SeriesKey = tuple[str, str]  # (device_id, metric)


@dataclass(frozen=True, slots=True)
class Verdict:
    is_anomaly: bool
    score: float  # 0.0 while the detector is still warming up


class AnomalyDetector(Protocol):
    def observe(self, series: SeriesKey, value: float) -> Verdict: ...


class _Series:
    __slots__ = ("consecutive_anomalies", "values")

    def __init__(self, window: int) -> None:
        self.values: deque[float] = deque(maxlen=window)
        self.consecutive_anomalies = 0


class RollingZScoreDetector:
    """Flags values far from the recent mean of their own series.

    - Anomalous values stay out of the window, so one spike cannot inflate
      the baseline and hide the next one.
    - After `regime_shift_after` anomalies in a row the signal has most
      likely moved to a new normal level (a heater switched on, a sensor
      moved), so the window resets and the detector re-learns.
    - The standard deviation has a floor, so a flat signal cannot produce
      an infinite score.
    """

    def __init__(
        self,
        *,
        window: int = 60,
        min_samples: int = 20,
        z_threshold: float = 3.5,
        regime_shift_after: int = 5,
        min_std: float = 1e-3,
        max_series: int = 10_000,
    ) -> None:
        if not 2 <= min_samples <= window:
            raise ValueError("need 2 <= min_samples <= window")
        if z_threshold <= 0 or regime_shift_after < 1 or min_std <= 0 or max_series < 1:
            raise ValueError("thresholds must be positive")
        self._window = window
        self._min_samples = min_samples
        self._z_threshold = z_threshold
        self._regime_shift_after = regime_shift_after
        self._min_std = min_std
        self._max_series = max_series
        self._series: dict[SeriesKey, _Series] = {}
        # Called from the MQTT thread and from HTTP worker threads.
        self._lock = threading.Lock()

    def observe(self, series: SeriesKey, value: float) -> Verdict:
        with self._lock:
            state = self._series.get(series)
            if state is None:
                # Metric names come from devices; a faulty one inventing names must not exhaust memory.
                # shortcut: new series past the cap are simply not scored, add eviction if fleets grow that big.
                if len(self._series) >= self._max_series:
                    return Verdict(is_anomaly=False, score=0.0)
                state = self._series[series] = _Series(self._window)
            history = state.values

            if len(history) < self._min_samples:
                history.append(value)
                return Verdict(is_anomaly=False, score=0.0)

            score = self._z_score(history, value)
            if score <= self._z_threshold:
                state.consecutive_anomalies = 0
                history.append(value)
                return Verdict(is_anomaly=False, score=score)

            state.consecutive_anomalies += 1
            if state.consecutive_anomalies >= self._regime_shift_after:
                history.clear()
                history.append(value)
                state.consecutive_anomalies = 0
            return Verdict(is_anomaly=True, score=score)

    def _z_score(self, history: deque[float], value: float) -> float:
        mean = math.fsum(history) / len(history)
        variance = math.fsum((x - mean) ** 2 for x in history) / (len(history) - 1)
        return abs(value - mean) / max(math.sqrt(variance), self._min_std)
