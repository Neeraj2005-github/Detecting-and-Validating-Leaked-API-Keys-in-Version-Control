"""Construct local Git histories and verify authored expectations using Git plumbing."""

import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .corpus_detection import synthetic_value
from .corpus_identity import CATEGORIES, identity, rng_for, sample
from .db import ResearchError

SCENARIOS = ("current", "deleted", "branch", "tag", "rename", "merge",
             "repeated", "multiple", "clean", "shallow")
MAIN = "refs/heads/main"
TOPIC = "refs/heads/topic"
TAG = "refs/tags/archive"
CONTROL = "docs/overview.txt"


def git(repo, *arguments, payload=None, optional=False):
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    environment.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
    result = subprocess.run(["git", "-c", "core.autocrlf=false", *arguments], cwd=repo, input=payload,
                            capture_output=True, env=environment, timeout=60, check=False)
    if result.returncode:
        if optional and result.returncode == 128:
            return None
        raise ResearchError(f"Git fixture command {arguments[0]} failed with exit {result.returncode}")
    return result.stdout.decode("utf-8")


def materialize_history(work, scenario, variant, *, retain=False):
    """Return a verified authored manifest. All Git commands target generated repos."""
    repo = work / "source"
    repo.mkdir()
    git(repo, "init", "-q", "--template=", "--object-format=sha1", "--initial-branch=main")
    layout = rng_for("history layout", scenario, variant)
    category = CATEGORIES[variant % len(CATEGORIES)]
    folder = layout.choice(("config", "infra", "src", "scripts"))
    old = f"{folder}/{layout.choice(('worker', 'client', 'service'))}.txt"
    new = f"{folder}/runtime.txt"
    other = f"{folder}/secondary.txt"
    control = f"fixture role: public metadata\nrevision {variant}\n"
    # Only these generated inert values are written into the temporary source repos.
    values = [synthetic_value(rng_for("history value", scenario, variant, i), category)[0] for i in range(2)]
    exposure_line = 2 + variant % 3

    def planted(index):
        return ("public configuration\n" * (exposure_line - 1)) + f"value={values[index]}\n"

    stream = []
    authored = []

    def commit(ref, number, edits, parent=None, merge=None):
        msg = f"Fixture {scenario} variant {variant} revision {number}"
        stream.append(f"commit {ref}\nmark :{number}\ncommitter Fixture <fixture@example.invalid> "
                      f"{1700000000 + variant * 31 + number} +0000\ndata {len(msg)}\n{msg}\n")
        if parent:
            stream.append(f"from :{parent}\n")
        if merge:
            stream.append(f"merge :{merge}\n")
        for path, content in edits.items():
            if content is None:
                stream.append(f"D {path}\n")
            else:
                stream.append(f"M 100644 inline {path}\ndata {len(content.encode('utf-8'))}\n{content}\n")
        stream.append("\n")

    def expect(mark, path, value_index, scope, *, main=False, topic=False, tag=False, current=False):
        authored.append({"mark": mark, "path": path, "value_index": value_index, "scope": scope,
                         "main_reachable": main, "branch_reachable": topic, "tag_reachable": tag,
                         "current_source": current})

    commit(MAIN, 1, {CONTROL: control})
    main_base = 1
    for index in range(variant % 4):
        added_mark = 10 + index
        commit(MAIN, added_mark, {f"assets/notes-{index}.txt": f"public release note {index}\n"},
               parent=main_base)
        main_base = added_mark
    if scenario in {"branch", "tag", "merge"}:
        commit(TOPIC, 2, {old: planted(0)}, parent=main_base)
        expect(2, old, 0, "branch" if scenario != "tag" else "tag",
               main=scenario == "merge", topic=scenario != "tag", tag=scenario == "tag", current=scenario == "merge")
        if scenario == "tag":
            stream.extend((f"reset {TAG}\nfrom :2\n\n", f"reset {TOPIC}\n\n"))
        commit(MAIN, 3, {CONTROL: control + "main update\n"}, parent=main_base)
        if scenario == "merge":
            commit(MAIN, 4, {old: planted(0)}, parent=3, merge=2)
            expect(4, old, 0, "head", main=True, current=True)
    elif scenario != "clean":
        initial = {old: planted(0)}
        if scenario == "multiple":
            initial[other] = planted(1)
        commit(MAIN, 2, initial, parent=main_base)
        if scenario in {"deleted", "shallow"}:
            commit(MAIN, 3, {old: None}, parent=2)
            expect(2, old, 0, "deleted", main=scenario == "deleted")
        elif scenario == "rename":
            commit(MAIN, 3, {old: None, new: planted(0)}, parent=2)
            expect(2, old, 0, "deleted", main=True)
            expect(3, new, 0, "head", main=True, current=True)
        elif scenario == "repeated":
            commit(MAIN, 3, {other: planted(0)}, parent=2)
            expect(2, old, 0, "head", main=True, current=True)
            expect(3, other, 0, "head", main=True, current=True)
        else:
            expect(2, old, 0, "head", main=True, current=True)
            if scenario == "multiple":
                expect(2, other, 1, "head", main=True, current=True)

    marks_path = work / "marks.txt"
    git(repo, "fast-import", "--quiet", f"--export-marks={marks_path}",
        payload=("".join(stream) + "done\n").encode("utf-8"))
    marks = {int(mark[1:]): oid for mark, oid in (line.split() for line in marks_path.read_text().splitlines())}
    active = repo
    if scenario == "shallow":
        active = work / "shallow"
        git(work, "-c", "protocol.file.allow=always", "clone", "-q", "--no-local", "--no-tags", "--depth=1",
            str(repo), str(active))
        git(active, "remote", "remove", "origin")
    else:
        git(active, "read-tree", "HEAD")
        git(active, "checkout-index", "--all")

    verification = verify_history(repo, active, scenario, authored, values, marks, exposure_line)
    fixture = (scenario, variant)
    # All variants of a topology stay in the same proposed component.
    family = scenario
    rows, records = [], []
    for entry, observed in zip(authored, verification["occurrences"], strict=True):
        mark = entry["mark"]
        coordinate = (fixture, mark, entry["path"], exposure_line)
        row = sample("history", coordinate, (fixture, entry["value_index"]), fixture, family, category,
                     "excluded" if scenario == "shallow" else "exposed")
        row["history"] = {"commit_oid": marks[mark], "line": exposure_line, "scope": entry["scope"]}
        rows.append(row)
        records.append({
            "id": row["id"], "repo_group": row["repo_group"], "credential_id": row["credential_id"],
            "generation_family": row["fixture_family"], "scenario_family": scenario,
            "near_duplicate_group": identity("history recipe", scenario, entry["value_index"]),
            "path": entry["path"], "commit_oid": marks[mark], "line": exposure_line, "category": category,
            "expected": {k: entry[k] for k in ("main_reachable", "branch_reachable", "tag_reachable", "current_source")},
            "reachable_history": any(entry[k] for k in ("main_reachable", "branch_reachable", "tag_reachable")),
            "coverage": "shallow_boundary" if scenario == "shallow" else "complete_local_refs",
            "structural_observation": observed,
        })
    coordinate = (fixture, verification["head"], CONTROL, 1)
    row = sample("history", coordinate, (fixture, "control"), fixture, family, "other", "clean")
    row["history"] = {"commit_oid": verification["head"], "line": 1, "scope": "clean"}
    rows.append(row)
    records.append({"id": row["id"], "repo_group": row["repo_group"], "credential_id": row["credential_id"],
                    "generation_family": row["fixture_family"], "scenario_family": scenario,
                    "near_duplicate_group": identity("history public control", scenario),
                    "path": CONTROL, "commit_oid": verification["head"], "line": 1, "category": "other",
                    "coverage": "shallow_boundary" if scenario == "shallow" else "complete_local_refs",
                    "expected": {"public_control": True}, "structural_observation": {"public_control": True}})
    verification.pop("occurrences")
    verification.update({"fixture_id": identity("history fixture", fixture), "repo_group": row["repo_group"],
                         "scenario_family": scenario, "variant": variant,
                         "fixture_directory": active.name if retain else None,
                         "planted_occurrences": len(authored)})
    return rows, records, verification


def verify_history(source, active, scenario, authored, values, marks, exposure_line):
    head = git(active, "rev-parse", "HEAD").strip()
    shallow = git(active, "rev-parse", "--is-shallow-repository").strip() == "true"
    if shallow != (scenario == "shallow"):
        raise ResearchError("Unexpected shallow boundary")
    if not git(active, "show", f"HEAD:{CONTROL}").startswith("fixture role: public metadata\n"):
        raise ResearchError("Missing Git negative control")
    listed = git(active, "for-each-ref", "--format=%(refname)", "refs/heads", "refs/tags").splitlines()
    expected_refs = {MAIN}
    if scenario in {"branch", "merge"}:
        expected_refs.add(TOPIC)
    if scenario == "tag":
        expected_refs.add(TAG)
    if set(listed) != expected_refs:
        raise ResearchError("Unexpected branch or tag refs in the fixture")
    reach = {ref: set(git(active, "rev-list", ref).splitlines()) for ref in listed}
    head_tree = {p: git(active, "show", f"HEAD:{p}")
                 for p in git(active, "ls-tree", "-r", "--name-only", "HEAD").splitlines()}
    checkout = {path.relative_to(active).as_posix(): path.read_bytes().decode("utf-8")
                for path in active.glob("**/*.txt") if ".git" not in path.relative_to(active).parts}
    if checkout != head_tree:
        raise ResearchError("Current-source fixture does not match the checked-out HEAD")
    observations = []
    for entry in authored:
        oid, path, value = marks[entry["mark"]], entry["path"], values[entry["value_index"]]
        original = git(source, "show", f"{oid}:{path}").splitlines()
        present = git(active, "show", f"{oid}:{path}", optional=True)
        observed = {"main_reachable": oid in reach.get(MAIN, ()), "branch_reachable": oid in reach.get(TOPIC, ()),
                    "tag_reachable": oid in reach.get(TAG, ()), "current_source": f"value={value}" in head_tree.get(path, "").splitlines()}
        if original[exposure_line - 1] != f"value={value}" or any(entry[key] != result for key, result in observed.items()):
            raise ResearchError("Git fixture does not match authored exposure scope or coordinates")
        if (present is None) != shallow or (present and present.splitlines()[exposure_line - 1] != f"value={value}"):
            raise ResearchError("Incorrect Git occurrence at coverage boundary")
        observed["occurrence_available"] = present is not None
        observations.append(observed)
    expected_head = {(entry["path"], values[entry["value_index"]]) for entry in authored if entry["current_source"]}
    actual_head = {(path, value) for path, content in head_tree.items()
                   for value in values if f"value={value}" in content.splitlines()}
    if actual_head != expected_head:
        raise ResearchError("Unexpected Git exposure in HEAD tree")
    if scenario == "merge" and len(git(active, "rev-list", "--parents", "-n", "1", head).split()) != 3:
        raise ResearchError("Git merge is missing a parent")
    if scenario == "rename":
        changes = git(active, "diff-tree", "--no-commit-id", "--name-status", "-M", "-r", "HEAD^", "HEAD")
        if not changes.startswith("R100\t"):
            raise ResearchError("Git rename fixture was not recognized")
    return {"head": head, "shallow": shallow, "refs": listed,
            "reachable_commit_count": len(set().union(*reach.values())), "occurrences": observations}


def generate_history(work, per_scenario=10):
    rows, records, fixtures = [], [], []
    for scenario in SCENARIOS:
        for variant in range(per_scenario):
            with TemporaryDirectory(prefix="history-", dir=work) as raw:
                current, truth, fixture = materialize_history(Path(raw), scenario, variant)
            rows.extend(current)
            records.extend(truth)
            fixtures.append(fixture)
    return rows, records, fixtures
