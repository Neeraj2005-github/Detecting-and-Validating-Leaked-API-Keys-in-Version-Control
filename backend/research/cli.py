"""Local-only command adapter for the research catalog."""

import argparse
import json
from pathlib import Path
import sqlite3
import subprocess

from backend.services.experiment_outputs import new_run_directory, write_json_once
from .contracts import COVERAGE
from .db import DEFAULT_DB, ResearchError, connect
from .experiments import evidence, finish_run, register_model, start_run
from .features import registry
from .ingest import import_samples, register, validate
from .partition import freeze, require_training_ready


def add_commands(subparsers):
    parser = subparsers.add_parser("research", help="manage isolated research datasets and runs")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    commands = parser.add_subparsers(dest="research_command", required=True)
    for name in ("init", "register", "import", "validate", "inventory", "freeze",
                 "training-check", "features", "register-model", "start-run", "finish-run", "export"):
        command = commands.add_parser(name)
        if name in {"import", "validate", "freeze", "training-check", "register-model", "start-run"}:
            command.add_argument("family", choices=COVERAGE)
            command.add_argument("version", type=int)
        if name in {"register", "import", "register-model", "start-run", "finish-run"}:
            command.add_argument("input", type=Path)
        if name in {"freeze", "training-check"}:
            command.add_argument("split_version", type=int)
        if name == "freeze":
            command.add_argument("--seed", type=int, required=True)
            command.add_argument("--assignments", type=Path)
        if name in {"export", "finish-run"}:
            command.add_argument("run_id")


def _read(path):
    def unique(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ResearchError("Input JSON contains duplicate field names")
            obj[key] = value
        return obj

    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def _execute(db, args):
    name = args.research_command
    if name == "init":
        return {"schema_version": db.execute("PRAGMA user_version").fetchone()[0]}
    if name == "features":
        return registry()
    if name == "inventory":
        return [validate(db, row["family"], row["version"]) for row in db.execute(
            "SELECT family,version FROM datasets ORDER BY family,version"
        )]
    if name == "register":
        return register(db, _read(args.input))
    if name == "finish-run":
        return finish_run(db, args.run_id, _read(args.input))
    if name == "export":
        report = evidence(db, args.run_id)
        if report["status"] == "running":
            raise ResearchError("Finalize the run before exporting evidence")
        return report
    family, version = args.family, args.version
    if name == "import":
        return import_samples(db, family, version, _read(args.input))
    if name == "validate":
        return validate(db, family, version, verify=True)
    if name == "freeze":
        return freeze(db, family, version, args.split_version, args.seed,
                      _read(args.assignments) if args.assignments else None)
    if name == "training-check":
        data, split = require_training_ready(db, family, version, args.split_version)
        return {"status": "ready", "dataset_hash": data["checksum"], "split_hash": split["digest"]}
    if name == "register-model":
        return register_model(db, family, version, _read(args.input))
    options = _read(args.input)
    if not isinstance(options, dict) or {"git_commit", "git_dirty"} & options.keys():
        raise ResearchError("Experiment metadata must omit operator-supplied Git fields")
    root = Path(__file__).resolve().parents[2]
    options["git_commit"] = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=root, text=True, stderr=subprocess.DEVNULL
    ).strip()
    options["git_dirty"] = bool(subprocess.check_output(
        ["git", "--no-optional-locks", "status", "--porcelain"], cwd=root, stderr=subprocess.DEVNULL
    ))
    return start_run(db, family, version, options)


def run(args):
    import sys

    try:
        with connect(args.db) as db:
            result = _execute(db, args)
        if args.research_command == "export":
            path = new_run_directory("research-export") / "experiment.json"
            write_json_once(path, result)
            result = {"evidence": str(path), "status": result["status"]}
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except ResearchError as error:
        print(f"Research: {error}", file=sys.stderr)
    except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError):
        print("Research: input, Git metadata or database operation failed", file=sys.stderr)
    return 4
