"""Create and operate an authorized local synthetic demo workspace."""

import argparse
from contextlib import closing
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import subprocess
from time import time

from backend.services.experiment_outputs import new_run_directory, write_json_once
from backend.services.lifecycle_issuer import LifecycleIssuer
from backend.services.workbench import ISSUER_ID, opaque, open_database
from backend.services.workbench_scan import identity

SCENARIOS = ("rotation", "active", "expired", "invalid", "unsupported", "unknown", "blocked", "current")


def git(repository, *arguments):
    return subprocess.check_output(["git", "-C", str(repository), *arguments], stderr=subprocess.DEVNULL, timeout=20)


def create(directory, *, now=None, commits=2, credentials=0):
    now = int(time()) if now is None else now
    directory.mkdir(exist_ok=True, parents=True)
    repo = directory / "repository"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "secretguard-fixtures@example.invalid")
    git(repo, "config", "user.name", "SecretGuard laboratory")
    git(repo, "config", "core.autocrlf", "false")
    git(repo, "config", "core.hooksPath", os.devnull)
    keys = {key: secrets.token_hex(32) for key in ("identity_key", "signing_key", "operator_token", "assessor_token")}
    markers = {scenario: "SGDemo_" + secrets.token_hex(18) + "!" for scenario in SCENARIOS}
    markers.update({f"extra-{i}": "SGDemo_" + secrets.token_hex(18) + "!" for i in range(credentials)})
    for name, marker in markers.items():
        (repo / f"{name}.conf").write_text(f'api_key="{marker}"\n', encoding="ascii")
    git(repo, "add", "--all")
    git(repo, "commit", "-qm", "Plant local synthetic credentials")
    first = git(repo, "rev-parse", "HEAD").decode().strip()
    if commits > 1:
        (repo / "rotation.conf").unlink()
        if credentials:
            (repo / "duplicate.conf").write_text(f'api_key="{markers["extra-0"]}"\n', encoding="ascii")
        git(repo, "add", "--all")
        git(repo, "commit", "-qm", "Remove the historical fixture")
    for index in range(2, commits):
        (repo / "progress.txt").write_text(f"Synthetic fixture revision {index}\n", encoding="ascii")
        git(repo, "add", "progress.txt")
        git(repo, "commit", "-qm", "Synthetic revision")
    bindings, cases = {}, {}
    with closing(open_database(directory / "issuer.sqlite3", "rwc")) as db:
        db.execute(f"PRAGMA application_id={ISSUER_ID}")
        db.execute("PRAGMA user_version=1")
        issuer = LifecycleIssuer(db, (), {})
        db.execute("CREATE TABLE lab_withdrawals(original TEXT PRIMARY KEY REFERENCES credential(id)) STRICT")
        db.execute("""CREATE TABLE lab_receipts(original TEXT PRIMARY KEY REFERENCES credential(id),
                   replacement TEXT NOT NULL REFERENCES credential(id)) STRICT""")
        for name in SCENARIOS[:-2]:
            marker = markers[name]
            fingerprint = hmac.new(keys["identity_key"].encode(), marker.encode(), hashlib.sha256).hexdigest()
            original, owner, replacement, consumer = (opaque(identity(keys["signing_key"], part, name))
                                                       for part in ("original", "owner", "replacement", "consumer"))
            finding = identity(keys["identity_key"], "finding", "synthetic-demo", fingerprint)
            bindings[finding] = {"original": original, "owner": owner,
                                     "replacement": replacement if name == "rotation" else None}
            cases[name] = {"original": original, "replacement": replacement, "consumer": consumer}
            if name == "invalid":
                issuer.reject_identity(original, owner)
            elif name != "unknown":
                issuer.seed(original, owner, now-100, expires=(now-1 if name == "expired" else None),
                            kind=("unsupported-fixture" if name == "unsupported" else "synthetic"))
            if name == "rotation":
                issuer.associate_consumer(consumer, original)
        db.commit()
    config = {**keys, "repositories": {"synthetic-demo": str(repo)}, "bindings": bindings}
    config_path = directory / "workbench.json"
    fd = os.open(config_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        json.dump(config, file)
    write_json_once(directory / "lab-cases.json", cases)
    return config_path, markers, first


def change(directory, action, *, now=None):
    now = int(time()) if now is None else now
    case = json.loads((directory / "lab-cases.json").read_text(encoding="utf-8"))["rotation"]
    original, replacement, consumer = (case[field] for field in ("original", "replacement", "consumer"))
    with closing(open_database(directory / "issuer.sqlite3")) as db, db:
        issuer = LifecycleIssuer(db, (), {}, initialize=False)
        if action == "retire":
            issuer.retire_permanently(original, now)
        elif action == "rotate":
            issuer.rotate(original, replacement, now)
        elif action == "migrate":
            issuer.migrate_consumer(consumer, replacement)
            db.execute("INSERT OR IGNORE INTO lab_receipts VALUES (?,?)", (original, replacement))
        elif action == "withdraw":
            db.execute("INSERT OR IGNORE INTO lab_withdrawals VALUES (?)", (original,))
        elif action == "restore":
            db.execute("DELETE FROM lab_withdrawals WHERE original=?", (original,))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "retire", "rotate", "migrate", "withdraw", "restore"))
    parser.add_argument("--directory", type=Path)
    args = parser.parse_args()
    if args.action == "create":
        directory = args.directory or new_run_directory("re07-demo")
        config, _, _ = create(directory.resolve())
        print(config)
    else:
        if not args.directory:
            parser.error("--directory is required for issuer actions")
        change(args.directory.resolve(), args.action)


if __name__ == "__main__":
    main()
