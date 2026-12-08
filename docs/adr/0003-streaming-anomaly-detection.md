# 3. Rolling z-score as the first detector

Date: 2026-12-08 · Status: accepted

## Context
Devices start sending data the moment they are installed, so the detector cannot depend on a
training phase or a labelled dataset.

## Decision
A per-series rolling z-score (`RollingZScoreDetector`) behind the `AnomalyDetector` protocol:
- warm-up of `min_samples` before scoring;
- anomalous values never enter the window (no baseline poisoning);
- after 5 consecutive anomalies the window resets, treating it as a new normal level;
- a floor on the standard deviation keeps flat signals from producing infinite scores.

## Consequences
- O(window) per reading, no training, explainable scores ("4.2 standard deviations").
- It sees one metric at a time, so it misses faults visible only across metrics (power up while
  temperature stays flat). A multivariate detector can be added behind the same protocol.
