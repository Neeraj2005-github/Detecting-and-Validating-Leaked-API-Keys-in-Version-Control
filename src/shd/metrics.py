from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from backend.evaluation_rates import confusion_metrics

from .dataset import DatasetEntry
from .models import DedupedFinding


def _measure(findings: Sequence[DedupedFinding], planted_count: int | None) -> dict:
    tp = sum(finding.label_ground_truth for finding in findings)
    fp = len(findings) - tp
    if planted_count is not None and tp > planted_count:
        raise ValueError("Matched credential count exceeds the declared oracle population")
    fn = planted_count - tp if planted_count is not None else None
    return {
        "true_positive": tp,
        "false_positive": fp,
        "false_negative": fn,
        "true_negative": None,
        **confusion_metrics(tp, fp, fn, None),
        "fpr": None,
    }


def _manifest_counts(manifest: Any) -> Counter[str]:
    if isinstance(manifest, Mapping):
        if "repos" in manifest:
            manifest = manifest["repos"]
        elif "total_planted_secrets" in manifest:
            return Counter({"__overall__": int(manifest["total_planted_secrets"])})
        elif "eval" in manifest and isinstance(manifest["eval"], Mapping):
            return Counter({"__overall__": int(manifest["eval"].get("total_planted_secrets", 0))})

    entries = list(manifest or [])
    counts: Counter[str] = Counter()
    for entry in entries:
        if isinstance(entry, DatasetEntry):
            secrets = entry.planted_secrets
        else:
            secrets = entry.get("planted_secrets", [])
        for secret in secrets:
            secret_type = secret.secret_type if hasattr(secret, "secret_type") else secret["secret_type"]
            counts[secret_type] += 1
    return counts


def compute_metrics(
    deduped_findings: list[DedupedFinding],
    manifest: Any,
) -> dict[str, Any]:
    """Measure deduplicated credential findings against a credential-count oracle."""
    counts = _manifest_counts(manifest)
    overall_planted = counts.get("__overall__", sum(counts.values()))
    by_type: dict[str, list[DedupedFinding]] = {}
    for finding in deduped_findings:
        by_type.setdefault(finding.secret_type, []).append(finding)

    type_names = sorted(set(counts) - {"__overall__"} | set(by_type))
    return {
        "overall": _measure(deduped_findings, overall_planted),
        "per_type": {
            secret_type: _measure(
                by_type.get(secret_type, []),
                counts.get(secret_type) if "__overall__" in counts else counts[secret_type],
            )
            for secret_type in type_names
        },
        "evaluation_unit": "deduplicated_credential",
        "fpr_definition": "false_positive / (false_positive + true_negative)",
    }