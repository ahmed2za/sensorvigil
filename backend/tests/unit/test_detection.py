import random

import pytest

from sensorvigil.domain.detection import RollingZScoreDetector, Verdict

KEY = ("d1", "temperature")


def feed(
    det: RollingZScoreDetector,
    n: int,
    *,
    key: tuple[str, str] = KEY,
    mean: float = 22.0,
    sd: float = 0.3,
    seed: int = 1,
) -> list[Verdict]:
    rng = random.Random(seed)  # noqa: S311 - reproducible noise, not security
    return [det.observe(key, rng.gauss(mean, sd)) for _ in range(n)]


def test_warm_up_never_flags() -> None:
    det = RollingZScoreDetector(window=30, min_samples=10)
    verdicts = [det.observe(KEY, v) for v in (1, 100, -50, 1000, 3, 4, 5, 6, 7)]
    assert verdicts == [Verdict(False, 0.0)] * 9


def test_gaussian_noise_has_few_false_positives() -> None:
    det = RollingZScoreDetector()
    assert sum(v.is_anomaly for v in feed(det, 500)) <= 2


def test_spike_is_flagged_with_high_score() -> None:
    det = RollingZScoreDetector()
    feed(det, 60)
    verdict = det.observe(KEY, 35.0)
    assert verdict.is_anomaly
    assert verdict.score > 10


def test_spike_does_not_poison_the_baseline() -> None:
    det = RollingZScoreDetector()
    feed(det, 60)
    assert det.observe(KEY, 35.0).is_anomaly
    assert det.observe(KEY, 34.0).is_anomaly


def test_regime_shift_resets_and_relearns() -> None:
    det = RollingZScoreDetector(min_samples=5, regime_shift_after=5)
    feed(det, 60)
    assert all(det.observe(KEY, 30.0 + i * 0.01).is_anomaly for i in range(5))
    later = feed(det, 40, mean=30.0, seed=7)
    assert not any(v.is_anomaly for v in later[-20:])


def test_series_are_independent() -> None:
    det = RollingZScoreDetector()
    feed(det, 60, key=("a", "t"))
    feed(det, 60, key=("b", "t"), mean=80.0)
    assert not det.observe(("b", "t"), 80.2).is_anomaly
    assert det.observe(("a", "t"), 80.2).is_anomaly


def test_flat_signal_does_not_divide_by_zero() -> None:
    det = RollingZScoreDetector(window=30, min_samples=10)
    for _ in range(30):
        det.observe(KEY, 5.0)
    assert not det.observe(KEY, 5.0).is_anomaly
    assert det.observe(KEY, 6.0).is_anomaly


@pytest.mark.parametrize(
    "kwargs",
    [
        {"window": 10, "min_samples": 1},
        {"window": 10, "min_samples": 11},
        {"z_threshold": 0},
        {"regime_shift_after": 0},
        {"min_std": 0},
        {"max_series": 0},
    ],
)
def test_rejects_invalid_parameters(kwargs: dict[str, float]) -> None:
    with pytest.raises(ValueError, match=r"."):
        RollingZScoreDetector(**kwargs)  # type: ignore[arg-type]


def test_series_beyond_the_cap_are_not_tracked() -> None:
    det = RollingZScoreDetector(window=30, min_samples=10, max_series=2)
    for key in (("d1", "a"), ("d1", "b"), ("d1", "c")):
        feed(det, 30, key=key)
    assert det.observe(("d1", "b"), 99.0).is_anomaly  # tracked
    assert not det.observe(("d1", "c"), 99.0).is_anomaly  # third series: over the cap, ignored
