"""Metrics for a declared evaluation population."""

from __future__ import annotations


def confusion_metrics(
    tp: int, fp: int, fn: int | None, tn: int | None,
) -> dict[str, float | None]:
    def ratio(numerator: int, denominator: int) -> float | None:
        return numerator / denominator if denominator else None

    return {
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn) if fn is not None else None,
        "f1": ratio(2 * tp, 2 * tp + fp + fn) if fn is not None else None,
        "false_positive_rate": ratio(fp, fp + tn) if tn is not None else None,
        "false_discovery_rate": ratio(fp, tp + fp),
    }
