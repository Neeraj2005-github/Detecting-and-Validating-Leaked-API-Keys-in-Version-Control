"""Differential Git history walker for added-line secret detection."""

from __future__ import annotations

import hashlib
from ast import literal_eval
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterator

import git

EMPTY_TREE_SHA = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


@dataclass(frozen=True)
class HistoryLine:
    commit_sha: str
    parent_sha: str | None
    file_path: str
    line_number: int
    added_line: str
    masked_line: str
    still_in_head: bool
    git_lifecycle_state: str

    def as_dict(self) -> dict[str, object]:
        payload = asdict(self)
        payload.pop("added_line", None)
        return payload


def _mask_line(line: str) -> str:
    """Redact common credential assignments in any externally persisted line."""
    return re.sub(
        r"(?i)((?:password|secret|token|key|uri|url)\s*[:=]\s*)[^\s#]+",
        r"\1[REDACTED]",
        line,
    )


def _head_line_hashes(repo: git.Repo) -> dict[str, set[str]]:
    hashes: dict[str, set[str]] = {}
    if not repo.head.is_valid():
        return hashes
    for item in repo.head.commit.tree.traverse():
        if not isinstance(item, git.Blob):
            continue
        try:
            text = item.data_stream.read().decode("utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        hashes[item.path] = {hashlib.sha256(line.strip().encode("utf-8")).hexdigest() for line in text.splitlines() if line.strip()}
    return hashes


def _reachable_head(repo: git.Repo) -> set[str]:
    try:
        return {line.strip() for line in repo.git.rev_list("HEAD").splitlines() if line.strip()}
    except git.GitCommandError:
        return set()


def _ref_commits(repo: git.Repo) -> set[str]:
    try:
        return {line.strip() for line in repo.git.rev_list("--all").splitlines() if line.strip()}
    except git.GitCommandError:
        return set()


def _reflog_only_commits(repo: git.Repo) -> set[str]:
    try:
        all_commits = {line.strip() for line in repo.git.rev_list("--all", "--reflog").splitlines() if line.strip()}
        refs = {line.strip() for line in repo.git.rev_list("--all").splitlines() if line.strip()}
        return all_commits - refs
    except git.GitCommandError:
        return set()


def _commit_ids(repo: git.Repo) -> list[str]:
    if not repo.head.is_valid():
        try:
            output = repo.git.rev_list("--all", "--reflog")
        except git.GitCommandError:
            return []
    else:
        output = repo.git.rev_list("--all", "--reflog")
    return [line.strip() for line in output.splitlines() if line.strip()]


def _diff_added_lines(repo_path: str, parent: str, commit: str) -> Iterator[tuple[str, int, str]]:
    try:
        diff = subprocess.run(
            ["git", "diff", "--unified=0", "--no-ext-diff", parent, commit, "--"],
            cwd=repo_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise RuntimeError(f"Unable to diff commit {commit}") from exc
    current_file = ""
    next_line = 0
    for raw in diff.splitlines():
        if raw.startswith("+++ b/"):
            current_file = raw[6:]
            continue
        hunk = _HUNK_RE.match(raw)
        if hunk:
            next_line = int(hunk.group(1))
            continue
        if raw.startswith("+") and not raw.startswith("+++"):
            yield current_file, next_line, raw[1:]
            next_line += 1
        elif not raw.startswith("-") and current_file:
            next_line += 1


def _batched_added_lines(repo_path: str, *, reachable_only: bool = False) -> Iterator[tuple[str, str, int, str]]:
    """Read all reachable added lines with one git log subprocess."""
    try:
        diff = subprocess.run(
            [
                "git",
                "-c",
                "core.quotePath=true",
                "log",
                "--all",
                *(("--diff-merges=first-parent", "--no-renames") if reachable_only else ("--reflog",)),
                "--unified=0",
                "--no-ext-diff",
                "--no-textconv",
                "--no-color",
                "--dst-prefix=b/",
                "--format=__SECRETGUARD_COMMIT__%H",
                "--",
            ],
            cwd=repo_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
            timeout=30,
        ).stdout
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("Unable to walk repository history") from exc

    yield from parse_added_lines(diff)


def parse_added_lines(diff: str) -> Iterator[tuple[str, str, int, str]]:
    """Decode the shared P1 patch format."""
    commit_sha = ""
    current_file = ""
    next_line = 0
    remaining = 0
    for raw in diff.splitlines():
        if raw.startswith("__SECRETGUARD_COMMIT__"):
            commit_sha = raw[len("__SECRETGUARD_COMMIT__"):].strip()
            current_file = ""
            remaining = 0
            continue
        if raw.startswith("diff --git "):
            current_file = ""
            remaining = 0
        if not remaining and raw.startswith("+++ "):
            path = raw[4:].split("\t", 1)[0]
            if path.startswith('"'):
                path = literal_eval("b" + path).decode("utf-8", errors="replace")
            current_file = path.removeprefix("b/") if path.startswith("b/") else ""
            continue
        hunk = _HUNK_RE.match(raw)
        if hunk:
            next_line = int(hunk.group(1))
            remaining = int(hunk.group(2) or 1)
            continue
        if remaining and raw.startswith("+"):
            if commit_sha and current_file:
                yield commit_sha, current_file, next_line, raw[1:]
            next_line += 1
            remaining -= 1
        elif remaining and raw.startswith(" "):
            next_line += 1
            remaining -= 1


def walk_history(repo_path: str | Path, *, reachable_only: bool = False) -> Iterator[HistoryLine]:
    """Yield only added lines from all refs and reflog-visible commits."""
    path = Path(repo_path).resolve()
    try:
        repo = git.Repo(path)
    except (git.InvalidGitRepositoryError, ValueError) as exc:
        raise ValueError(f"Not a Git repository: {path}") from exc
    with repo:
        head_hashes = _head_line_hashes(repo)
        head_commits = _reachable_head(repo)
        ref_commits = _ref_commits(repo)
        reflog_only = set() if reachable_only else _reflog_only_commits(repo)
    for commit_sha, file_path, line_number, added_line in _batched_added_lines(str(path), reachable_only=reachable_only):
        normalized = added_line.strip()
        still = hashlib.sha256(normalized.encode("utf-8")).hexdigest() in head_hashes.get(file_path, set())
        if commit_sha in reflog_only:
            lifecycle = "REWRITTEN"
        elif commit_sha not in head_commits and commit_sha in ref_commits:
            lifecycle = "BRANCH_TAG"
        elif still:
            lifecycle = "ACTIVE_HEAD"
        else:
            lifecycle = "DELETED_HISTORY"
        yield HistoryLine(
            commit_sha=commit_sha,
            parent_sha=None,
            file_path=file_path,
            line_number=line_number,
            added_line=added_line,
            masked_line=_mask_line(added_line),
            still_in_head=still,
            git_lifecycle_state=lifecycle,
        )


HistoryFinding = HistoryLine
walk_all_history = walk_history

__all__ = ["EMPTY_TREE_SHA", "HistoryFinding", "HistoryLine", "walk_all_history", "walk_history"]
