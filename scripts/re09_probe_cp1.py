"""Trace misses through archived CP1 using the sealed synthetic fixtures only."""

from argparse import ArgumentParser
from pathlib import Path

from backend.research.corpus_history import git
from backend.research.re05_history import archived_detector
from backend.research.re08 import point
from backend.research.re08_results import parse_stream
from backend.research.re09 import DOCS, preflight, read
from backend.scanner.history_walker import HistoryLine, walk_history
from backend.services.experiment_outputs import write_json_once


def diagnose(source):
    legacy = archived_detector(read(DOCS / "re01/historical-comparison.json"))
    predictions = {row["repository"]: {tuple(c) for c in row["coordinates"]}
                   for row in parse_stream(source / "history-predictions.jsonl")
                   if row["trial"] == 0 and row["surface"] == "history" and row["arm"] == "B1"}
    repos = {row["id"]: row for row in read(source / "repository-inputs.json")}
    results = []
    for fixture in read(source / "history-oracle.json"):
        repository = fixture["id"]
        for slot in fixture["slots"]:
            if slot["surface"] != "history" or not slot["positive"]:
                continue
            position = slot["commit"], slot["path"], slot["line"]
            if tuple(point(repository, "history", *position)) in predictions[repository]:
                continue
            commit, filename, number = position
            repo = source / "git-fixtures" / repos[repository]["path"]
            observed = next((line for line in walk_history(repo)
                             if (line.commit_sha, line.file_path, line.line_number) == position), None)
            if observed is None:
                # Counterfactual only. Test the archived classifier when given this omitted line.
                text = git(repo, "show", f"{commit}:{filename}").splitlines()[number - 1]
                line = HistoryLine(commit_sha=commit, parent_sha=None, file_path=filename, line_number=number,
                                   added_line=text, masked_line="", still_in_head=True, git_lifecycle_state="ACTIVE_HEAD")
            else:
                line = observed
            findings = legacy.detect_lines([line])
            results.append({"fixture":repository, "family":fixture["family"], "walker_reaches_coordinate":observed is not None,
                            "legacy_candidates":len(list(legacy._candidates(line.added_line))),
                            "legacy_retained":sum(not item.is_false_positive for item in findings)})
    return results


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    source, _, _ = preflight()
    write_json_once(args.run / "legacy-miss-diagnostics.json", diagnose(source))
