"""Shared local P1 scanner for the operator API and command line."""

from contextlib import contextmanager
import hashlib
import hmac
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile
from threading import Timer
from time import perf_counter

from backend.ml.hybrid import BLOB_LIMIT, LINE_LIMIT
from backend.ml.workbench_p1 import scan_p1_surfaces
from backend.scanner.history_walker import parse_added_lines

DETECTOR = "re05-deterministic"
MAX_COMMITS = 1000
MAX_METADATA_BYTES = 128 * 1024 * 1024
MAX_METADATA_FILES = 20000
MAX_GIT_OUTPUT = 16 * 1024 * 1024
MAX_HEAD_BYTES = 16 * 1024 * 1024
MAX_CANDIDATES = 10000
MAX_LINES = 100000
GIT_TIMEOUT = 30
OID = re.compile(rb"[0-9a-f]{40}")
MARKER = "__SECRETGUARD_COMMIT__"
ARCHIVES = {".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z"}
LFS = b"version https://git-lfs.github.com/spec/v1"


class ScanRefused(ValueError):
    """A public scanner reason code whose text contains no repository data."""


def identity(key, category, *fields):
    message = "\0".join((category, *fields)).encode("utf-8", errors="surrogateescape")
    return hmac.new(key.encode(), message, hashlib.sha256).hexdigest()


def _regular(path, mode):
    info = path.lstat()
    if not mode(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ScanRefused("unsupported_repository_metadata")
    return info


@contextmanager
def _snapshot(source, temporary_root):
    """Project only Git objects and refs into a disposable checkout-free view."""
    base = source / ".git"
    try:
        _regular(source, stat.S_ISDIR)
        _regular(base, stat.S_ISDIR)
    except FileNotFoundError as exc:
        raise ScanRefused("local_git_repository_required") from exc
    if any(os.path.lexists(base / filename) for filename in (
        "commondir", "objects/info/alternates", "objects/info/http-alternates", "refs/replace",
    )):
        raise ScanRefused("unsupported_repository_metadata")
    total = files = 0
    started = perf_counter()
    with TemporaryDirectory(prefix="p1-", dir=temporary_root) as directory:
        dest = Path(directory) / ".git"
        dest.mkdir()
        (dest / "config").write_text("[core]\nrepositoryformatversion = 0\nbare = false\n", encoding="ascii")
        pending = [Path(name) for name in ("HEAD", "packed-refs", "shallow", "refs", "objects")
                   if os.path.lexists(base / name)]
        while pending:
            relative = pending.pop()
            if relative == Path("objects/info"):
                continue
            original = base / relative
            info = original.lstat()
            mode = info.st_mode
            if getattr(info, "st_file_attributes", 0) & 0x400:
                raise ScanRefused("unsupported_repository_metadata")
            files += 1
            if files + len(pending) > MAX_METADATA_FILES or perf_counter() - started > GIT_TIMEOUT:
                raise ScanRefused("repository_snapshot_limit")
            if stat.S_ISDIR(mode):
                (dest / relative).mkdir()
                for child in original.iterdir():
                    pending.append(relative / child.name)
                    if files + len(pending) > MAX_METADATA_FILES:
                        raise ScanRefused("repository_snapshot_limit")
            else:
                if not stat.S_ISREG(mode) or info.st_nlink != 1 or original.suffix in {".promisor", ".lock"}:
                    raise ScanRefused("unsupported_repository_metadata")
                total += info.st_size
                if total > MAX_METADATA_BYTES:
                    raise ScanRefused("repository_snapshot_limit")
                with original.open("rb") as incoming, (dest / relative).open("xb") as output:
                    remaining = info.st_size
                    while remaining and (block := incoming.read(min(65536, remaining))):
                        output.write(block)
                        remaining -= len(block)
                    if remaining or incoming.read(1):
                        raise ScanRefused("repository_changed_during_snapshot")
        if not all((dest / name).exists() for name in ("HEAD", "refs", "objects")):
            raise ScanRefused("local_git_repository_required")
        packed = dest / "packed-refs"
        if packed.exists():
            with packed.open("rb") as stream:
                if any(b" refs/replace/" in line for line in stream):
                    raise ScanRefused("unsupported_repository_metadata")
        yield dest.parent, total


def _git(repository, args, *, requests=None):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ATTR_NOSYSTEM="1",
               GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    executable = shutil.which("git")
    if executable is None:
        raise ScanRefused("scanner_dependency_unavailable")
    with TemporaryFile(dir=repository) as stdin:
        if requests:
            stdin.write(requests)
            stdin.seek(0)
        try:
            process = subprocess.Popen(
                [executable, "-c", "core.attributesFile=" + os.devnull, "-c", "protocol.allow=never",
                 "-c", "core.hooksPath=" + os.devnull, *args], cwd=repository, env=env,
                stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            )
        except OSError as exc:
            raise ScanRefused("scanner_dependency_unavailable") from exc
        expired = []

        def abort():
            expired.append(True)
            process.kill()

        timer = Timer(GIT_TIMEOUT, abort)
        timer.start()
        with process:
            try:
                output = process.stdout.read(MAX_GIT_OUTPUT + 1)
                if len(output) > MAX_GIT_OUTPUT:
                    process.kill()
                    raise ScanRefused("scanner_output_limit")
                code = process.wait()
                if expired:
                    raise ScanRefused("scanner_timeout")
                if code:
                    raise ScanRefused("git_read_failed")
                return output
            finally:
                timer.cancel()


def _head(repository, head, skipped):
    result = []
    objects = {}
    size = 0
    for row in _git(repository, ["ls-tree", "-rlz", head]).split(b"\0"):
        if not row:
            continue
        meta, raw_path = row.split(b"\t", 1)
        mode, kind, oid, byte_count = meta.split()
        path = os.fsdecode(raw_path)
        if mode not in {b"100644", b"100755"} or kind != b"blob" or not OID.fullmatch(oid):
            skipped.add("non_regular_git_entry")
        elif int(byte_count) > BLOB_LIMIT or Path(path).suffix.lower() in ARCHIVES:
            skipped.add("oversized_or_archive")
        else:
            if oid not in objects:
                size += int(byte_count)
                objects[oid] = None
            if size > MAX_HEAD_BYTES:
                raise ScanRefused("tracked_source_limit")
            result.append((path, oid))
    if objects:
        data = _git(repository, ["cat-file", "--batch"], requests=b"\n".join(objects) + b"\n")
        offset = 0
        for oid in objects:
            end = data.index(b"\n", offset)
            found, kind, size = data[offset:end].split()
            if found != oid or kind != b"blob":
                raise ScanRefused("git_read_failed")
            offset = end + 1 + int(size)
            objects[oid] = data[end + 1:offset]
            offset += 1
    decoded = {}
    emitted = 0
    for path, oid in result:
        raw = objects[oid]
        if oid not in decoded:
            try:
                if raw.startswith(LFS):
                    skipped.add("lfs_pointer")
                    decoded[oid] = None
                elif b"\0" in raw:
                    raise ValueError
                else:
                    decoded[oid] = raw.decode("utf-8").splitlines()
            except ValueError:
                skipped.add("non_utf8_or_binary")
                decoded[oid] = None
        lines = decoded[oid]
        if lines is None:
            continue
        emitted += len(raw)
        if emitted > MAX_HEAD_BYTES:
            raise ScanRefused("tracked_source_limit")
        for number, line in enumerate(lines, 1):
            if len(line) > LINE_LIMIT:
                skipped.add("overlong_line")
            else:
                yield _line(head, path, number, line, current=True)


def _line(commit, path, number, line, *, current=False):
    return {"commit_sha": commit, "file_path": path, "line_number": number,
            "added_line": line, "still_in_head": current}


def _bounded(lines):
    for count, line in enumerate(lines, 1):
        if count > MAX_LINES:
            raise ScanRefused("scan_line_limit")
        yield line


def _history(repository, head, skipped):
    raw = _git(repository, ["log", "--all", head, "--diff-merges=first-parent", "--no-renames", "--unified=0",
                            "--no-ext-diff", "--no-textconv", "--no-color", "--dst-prefix=b/",
                            "--format=" + MARKER + "%H", "--max-count=" + str(MAX_COMMITS + 1), "--"])
    commits = re.findall(rb"(?m)^__SECRETGUARD_COMMIT__([0-9a-f]{40})\r?$", raw)
    if len(commits) > MAX_COMMITS:
        raise ScanRefused("history_commit_limit")
    # Git writes content with a diff prefix. Only unprefixed Git headers split records.
    parts = re.split(r"(?m)^(?=" + MARKER + r"|diff --git )", raw.decode("utf-8", errors="replace"))
    allowed = []
    for part in parts:
        if part.startswith("diff --git "):
            headers = part.partition("\n@@ ")[0]
            if re.search(r"(?m)^(?:Binary files |GIT binary patch|(?:new file |deleted file |old |new )mode (?:120000|160000))", headers) or re.search(r"(?m)^index .+ (?:120000|160000)$", headers):
                skipped.add("binary_or_non_regular_history")
                continue
            if "\n+" + LFS.decode("ascii") in part:
                skipped.add("lfs_pointer")
                continue
        allowed.append(part)

    def rows():
        for commit, path, number, line in parse_added_lines("".join(allowed)):
            if Path(path).suffix.lower() in ARCHIVES or len(line) > LINE_LIMIT or "\ufffd" in line or "\0" in line:
                skipped.add("unsupported_history_text")
            else:
                yield _line(commit, path, number, line)

    return len(commits), rows()


def scan_repository(path, *, key, repository, temporary_root=None, history=True):
    """Run P1 on tracked HEAD and reachable added lines. Return a safe projection."""
    started = perf_counter()
    skipped = set()
    timings = {}
    try:
        with _snapshot(Path(path), temporary_root) as (snapshot, metadata_bytes):
            timings["ingestion_ms"] = (perf_counter() - started) * 1000
            head_bytes = _git(snapshot, ["rev-parse", "--verify", "HEAD^{commit}"]).strip()
            if not OID.fullmatch(head_bytes):
                raise ScanRefused("unsupported_git_object_format")
            head = head_bytes.decode("ascii")
            shallow = (snapshot / ".git" / "shallow").exists()
            current_stats, history_stats = {}, {}
            commits = 0

            def surfaces():
                nonlocal commits
                clock = perf_counter()
                yield _bounded(_head(snapshot, head, skipped)), current_stats
                timings["current_ms"] = (perf_counter() - clock) * 1000
                clock = perf_counter()
                commits, historical = _history(snapshot, head, skipped) if history else (0, ())
                yield _bounded(historical), history_stats
                timings["history_ms"] = (perf_counter() - clock) * 1000

            current, past = scan_p1_surfaces(surfaces(), key=key, limit=MAX_CANDIDATES)
    except OverflowError as exc:
        raise ScanRefused("candidate_limit") from exc
    except (OSError, ValueError) as exc:
        if isinstance(exc, ScanRefused):
            raise
        raise ScanRefused("repository_read_failed") from exc
    if len(current) + len(past) > MAX_CANDIDATES:
        raise ScanRefused("candidate_limit")
    if shallow:
        skipped.add("shallow_history")
    if not history:
        skipped.add("history_not_requested")
    groups = {}
    current_at_path = {(hit.fingerprint, hit.file_path) for hit in current}
    for hits, surface in ((current, "CURRENT"), (past, "HISTORY")):
        for hit in hits:
            finding = identity(key, "finding", repository, hit.fingerprint)
            group = groups.setdefault(finding, {"id": finding, "credential": hit.fingerprint,
                "category": hit.secret_type, "masked": "[REDACTED]", "current": False, "historical": False,
                "occurrences": []})
            group["current" if surface == "CURRENT" else "historical"] = True
            group["occurrences"].append({"surface": surface, "commit": hit.commit_sha,
                "path_locator": identity(key, "path", repository, hit.file_path), "line": hit.line_number,
                "present_at_path_in_head": (hit.fingerprint, hit.file_path) in current_at_path,
                "detector_decision": hit.decision})
    timings.update({name.replace("_seconds", "_ms"): 1000 * (value + history_stats.get(name, 0))
                    for name, value in current_stats.items() if name.endswith("_seconds")})
    timings["candidate_cache_hits"] = history_stats["cache_hits"]
    timings["total_ms"] = (perf_counter() - started) * 1000
    return {"detector": DETECTOR, "filter": "rules-only-review", "head": head,
            "status": "PARTIAL" if skipped else "COMPLETE", "findings": sorted(groups.values(), key=lambda x: x["id"]),
            "coverage": {"current_scope": "tracked HEAD", "history_scope": "reachable added lines" if history else "none",
                         "commits_reachable": commits, "commits_actually_scanned": commits, "shallow": shallow,
                         "limitations": sorted(skipped), "metadata_bytes": metadata_bytes,
                         "outside_scope": ["working-tree changes", "reflogs", "unreachable objects", "submodules",
                                           "binary content", "split or multiline credentials"]}, "timings": timings}
