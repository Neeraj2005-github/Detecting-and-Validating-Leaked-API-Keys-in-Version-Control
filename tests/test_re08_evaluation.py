import hashlib
import json
from pathlib import Path

import pytest

from backend.research import re08, re08_corpus, re08_results
from backend.research.corpus_history import git


def test_registered_truth_and_observation_views_are_separate():
    rows, streams, oracle = re08_corpus.lifecycle_packet()
    assert len(rows) == len(streams) == len(oracle) == 320
    assert {step["validity"] for case in oracle for step in case["checkpoints"]} == {
        "ACTIVE", "REVOKED", "EXPIRED", "INVALID", "UNKNOWN", "UNSUPPORTED", "BLOCKED",
    }
    assert {row["id"] for row in rows} == {entry["incident"]["finding"] for entry in streams}
    assert all("truth" not in stream and all("decision" not in row for row in stream["checkpoints"]) for stream in streams)


def test_tag_only_history_is_reachable_while_head_remains_clean(tmp_path):
    sources = tmp_path / "git-fixtures"
    sources.mkdir()
    _, repository, expected = re08_corpus.history_fixture(sources, "tag", 91)
    folder = sources / repository["path"]
    assert git(folder, "branch", "--list").strip() == "* main"
    assert git(folder, "tag", "--list").strip() == "archive"
    assert any(row["positive"] and row["surface"] == "history" for row in expected["slots"])
    assert not any(row["positive"] and row["surface"] == "current" for row in expected["slots"])
    re08.check_repo(tmp_path, repository)
    (folder / "meta/build.conf").write_text("unexpected change", encoding="utf-8")
    with pytest.raises(ValueError, match="Sealed HEAD source differs"):
        re08.check_repo(tmp_path, repository)


def test_protocol_seal_detects_changes(tmp_path, monkeypatch):
    source = tmp_path / "source.py"
    source.write_text("one", encoding="utf-8")
    file = tmp_path / "candidate-inputs.json"
    file.write_text("[]", encoding="utf-8")
    (tmp_path / "configuration.json").write_text(json.dumps({"sources": {"source.py": re08.sha(source)}}))
    (tmp_path / "input-seal.json").write_text(json.dumps({file.name: hashlib.sha256(file.read_bytes()).hexdigest()}))
    monkeypatch.setattr(re08, "ROOT", Path(tmp_path))
    assert re08.validate_seal(tmp_path)
    file.write_text("[1]", encoding="utf-8")
    with pytest.raises(ValueError, match="Sealed input has changed"):
        re08.validate_seal(tmp_path)


def test_confusion_denominators_and_group_pairing():
    counts = re08_results.binary(2, 1, 3, 2)
    assert counts["recall"] == .5 and counts["fpr"] == .25
    assert re08_results.binary(0, 0, 0, 0)["fpr"] is None
    effect = re08_results.paired_interval({str(group): [3, 4, 1, 4] for group in range(8)}, "paired test")
    assert effect["estimate"] == .5 and effect["confidence_95"] == [.5, .5]
