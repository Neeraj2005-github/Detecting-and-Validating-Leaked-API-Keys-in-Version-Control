from __future__ import annotations

from pathlib import Path

from backend.ml.detector import FEATURE_NAMES, detect_lines, extract_14_features
from backend.scanner.history_walker import walk_history
from backend.services.fixture_generator import generate_fixture


def test_fixture_walker_and_detector_cover_o2_lifecycles(tmp_path: Path) -> None:
    fixture_path = tmp_path / "synthetic_repo_v1"
    oracle_path = tmp_path / "ground_truth_oracle.json"
    oracle = generate_fixture(fixture_path, oracle_path)
    assert oracle["expected_labels"] == {"TP": 6, "FP_DECOY": 4}
    assert len({entry["commit_sha"] for entry in oracle["entries"]}) >= 4

    lines = list(walk_history(fixture_path))
    assert lines
    assert {"ACTIVE_HEAD", "DELETED_HISTORY", "BRANCH_TAG", "REWRITTEN"} <= {
        line.git_lifecycle_state for line in lines
    }
    findings = detect_lines(lines)
    assert findings
    assert any(item.still_in_head for item in findings)
    assert any(not item.still_in_head for item in findings)
    assert all(len(item.feature_vector) == 14 for item in findings)
    assert all("added_line" not in item.as_dict() for item in lines)


def test_feature_math_and_safe_oracle_shape(tmp_path: Path) -> None:
    features = extract_14_features(
        "AKIAIOSFODNN7EXAMPLE",
        "config/prod.env",
        "AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE",
    )
    assert list(features) == FEATURE_NAMES
    assert features["entropy"] > 0
    assert 0 <= features["normalized_entropy"] <= 1
    assert features["positive_keyword_proximity"] > 0
    assert features["assignment_operator_present"] == 1

def test_rules_detect_generic_token_literals_on_quoted_git_paths(tmp_path):
    import hashlib

    import git

    from backend.ml.detector import detect_lines
    from backend.scanner.history_walker import walk_history

    token = "sg_" + hashlib.sha256(b"independent-inert-re01-control").hexdigest()[:32]
    relative = "config/caf" + chr(233) + " settings.env"
    path = tmp_path / relative
    path.parent.mkdir()
    path.write_text(
        f"SERVICE_TOKEN={token}\nBACKUP_TOKEN=FAKE_EXAMPLE_ROTATION_TOKEN\nTOKEN=${{TOKEN_FROM_VAULT}}\n",
        encoding="utf-8",
    )
    actor = git.Actor("RE01", "synthetic@example.test")
    with git.Repo.init(tmp_path) as repo:
        repo.index.add([relative])
        commit = repo.index.commit("Add inert controls", author=actor, committer=actor)
    findings = detect_lines(walk_history(tmp_path), rules_only=True)
    accepted = [finding for finding in findings if not finding.is_false_positive]
    assert [(item.commit_sha, item.file_path, item.line_number) for item in accepted] == [
        (commit.hexsha, relative, 1),
    ]
    assert token not in accepted[0].masked_match
    assert len(findings) == 3
