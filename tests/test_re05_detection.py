from pathlib import Path

import joblib
import numpy as np
import pytest
from sklearn.linear_model import LogisticRegression

from backend.ml import hybrid
from backend.research.corpus_history import materialize_history
from backend.research.features import FEATURE_NAMES
from backend.research.re05_training import metrics, sha, threshold_for
from backend.scanner.history_walker import walk_history
from src.shd.cli import main


def test_reachable_walker_counts_rename_and_merge_coordinates(tmp_path):
    for scenario in ("rename", "merge"):
        work = tmp_path / scenario
        work.mkdir()
        _, evidence, fixture = materialize_history(work, scenario, 0, retain=True, revision=2)
        repository = work / fixture["fixture_directory"]
        positions = {(row.commit_sha, row.file_path, row.line_number)
                     for row in walk_history(repository, reachable_only=True)}
        for row in evidence:
            if "current_source" in row["expected"]:
                assert (row["commit_oid"], row["path"], row["line"]) in positions


def test_hybrid_normalizes_literals_and_keeps_review_masked():
    token = "D9mK8wN4Z2qR1P0sX6gY7"
    line = {"commit_sha": "a" * 40, "line_number": 2, "file_path": "config/test.ini",
            "added_line": f'config_value="{token}"; # comment'}
    hits = hybrid.scan_lines([line, line])
    assert len(hits) == 1
    assert hits[0].decision == "review"
    assert hits[0].masked_match == "[REDACTED]" and token not in str(hits[0].as_dict())
    assert not hybrid.candidates(f'build_identifier="{token}"', "config/test.ini")
    assert not hybrid.candidates("access_token=${ACCESS_TOKEN}", "config/test.ini")


def test_verified_model_selection_and_fallback(tmp_path, caplog):
    path = tmp_path / "trusted-test-model.joblib"
    points = np.vstack([np.zeros(14), np.ones(14), np.full(14, 2), np.full(14, 3)])
    fitted = LogisticRegression().fit(points, [0, 0, 1, 1])
    joblib.dump(fitted, path)
    digest = sha(path)
    assert hybrid.model_policy(path, digest, FEATURE_NAMES, .45) is not None
    assert hybrid.model_policy(path, digest, FEATURE_NAMES[:-1], .45) is None
    assert hybrid.model_policy(path, digest, FEATURE_NAMES, float("nan")) is None
    path.write_bytes(b"corrupt input")
    assert hybrid.model_policy(path, digest, FEATURE_NAMES, .45) is None
    assert hybrid.model_policy(path.with_name("missing.joblib"), digest, FEATURE_NAMES, .45) is None
    assert "deterministic candidate review retained" in caplog.text
    assert hybrid.classify(.48, .50) == "review"
    assert hybrid.classify(.35, .50) == "suppressed"
    assert hybrid.classify(.50, .50) == "retained"


def test_tied_threshold_and_false_negative_accounting():
    y = np.array([True, False, True, False])
    scores = np.array([.9, .9, .4, .1])
    cutoff = threshold_for(y, scores, 1.0)
    assert cutoff == .4
    assert metrics(y, scores >= cutoff)["fn"] == 0
    rejected = metrics(y, scores > .4)
    assert (rejected["tp"], rejected["fp"], rejected["tn"], rejected["fn"]) == (1, 1, 1, 1)
    assert metrics(y, np.zeros(len(y), dtype=bool))["false_discovery_rate"] is None


def test_cli_re05_output_keeps_normal_coverage_contract(tmp_path):
    work = tmp_path / "fixture"
    work.mkdir()
    _, _, fixture = materialize_history(work, "current", 0, retain=True, revision=2)
    output = tmp_path / "report.json"
    status = main(["scan", str(work / fixture["fixture_directory"]), "--detector", "re05-deterministic", "--out", str(output)])
    assert status == 0
    import json

    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["coverage"]["commits_reachable"] > 0
    assert payload["findings"]
    assert payload["detection_policy"] == "re05-deterministic"
    assert all(row["masked_value"] == "[REDACTED]" for row in payload["findings"])


def test_feature_observables_ignore_expected_label():
    path = "cfg/settings.conf"
    token = "F38W!9pT1mY17"
    line = f'password="{token}"'
    rows = [{"label": label, "commit_sha": "c" * 40, "file_path": path, "line_number": 4, "added_line": line}
            for label in ("positive", "negative")]
    assert hybrid.scan_lines(rows[:1])[0].features == hybrid.scan_lines(rows[1:])[0].features
